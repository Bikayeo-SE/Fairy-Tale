"""3D workshop: the pure computation parts (no Blender needed)."""

import importlib.util
import os

import pytest

from storyforge.core import gpu_watch
from storyforge.toon import workshop


@pytest.fixture(scope="module")
def timing():
    sp = importlib.util.spec_from_file_location("timing", workshop.BL / "timing.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def test_keyframes_stop_at_both_ends_and_hold(timing):
    ds = [(0, 1.0), (1, 5.0, "dash"), (2, 5.0), (3, 2.0)]
    assert [timing.time_marks(t, ds) for t in (-1, 0, 1, 1.5, 3, 9)] == [1.0, 1.0, 5.0, 5.0, 2.0, 2.0]
    assert timing.time_marks(.5, [(0, (0, 0)), (1, (2, 4))]) == (1.0, 2.0)


@pytest.mark.parametrize("item_name", ["smooth", "dash", "falling", "bounce", "windup"])
def test_every_easing_curve_goes_from_zero_to_one(timing, item_name):
    assert timing.EASINGS[item_name](0) == pytest.approx(0, abs=1e-9)
    assert timing.EASINGS[item_name](1) == pytest.approx(1, abs=1e-9)


def test_stance_foot_stays_still_on_ground(timing):
    """Stance phase: the foot moves back relative to the hips exactly as far as the body moves forward, so its world position is unchanged."""
    stride = 6.0
    spots = [s + timing.foot_step(s, stride)[0] for s in (0.1, 1.0, 2.0, 3.2)]
    assert max(spots) - min(spots) < 1e-9
    assert timing.foot_step(4.6, stride)[1] > .5  # lifts during the swing phase


def test_code_change_expires_old_frames(tmp_path):
    f = tmp_path / "x.py"
    f.write_text("a = 1")
    a = workshop._code_stamp(f, {"length": 1})
    f.write_text("a = 2")
    assert workshop._code_stamp(f, {"length": 1}) != a != workshop._code_stamp(f, {"length": 2})


def test_each_film_has_its_own_folder(tmp_path, monkeypatch):
    """Two films both have a c1: the second must not read or overwrite the first one's code and frames."""
    monkeypatch.setattr(workshop, "FILM_CONFIG", tmp_path / "workshop.json")
    assert workshop.film_dirs() == (workshop.SHOTS_DIR, workshop.OUTPUT_DIR)
    workshop.FILM_CONFIG.write_text('{"script": "examples/x.json", "dir": "film-two"}')
    assert workshop.film_dirs() == (workshop.SHOTS_DIR / "film-two", workshop.OUTPUT_DIR / "film-two")
    job = workshop.full_quality_job({"id": "c1", "timing": 1.0, "length": 1.0, "lines": []})
    assert "/scripts/shots/film-two/c1.py" in job["file"] and "/out/workshop/film-two/c1/" in job["out"]
    workshop.FILM_CONFIG.write_text('{"script": "examples/x.json", "dir": "../x"}')
    with pytest.raises(workshop.ConfigError):
        workshop.film_dirs()


def test_modules_prefer_the_film_own_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(workshop, "SHOTS_DIR", tmp_path)
    (tmp_path / "two").mkdir()
    for p in ("_yard.py", "two/_yard.py"):
        (tmp_path / p).write_text("a = 1")
    (tmp_path / "two/c1.py").write_text("import _yard")
    ds = workshop.module_files(tmp_path / "two/c1.py")
    assert tmp_path / "two/_yard.py" in ds and tmp_path / "_yard.py" not in ds


def test_code_inside_blender_does_not_import_storyforge():
    inside_blender = [p for p in workshop.SHOTS_DIR.rglob("*.py") if p.name.startswith("_") or "def perform(" in p.read_text(encoding="utf-8")]  # the rest are sheet builders run outside Blender
    for p in [*workshop.BL.glob("*.py"), *inside_blender]:
        assert not any(d.strip().startswith(("import storyforge", "from storyforge")) for d in p.read_text(encoding="utf-8").splitlines()), p


def test_odd_frame_check_catches_broken_frame(tmp_path):
    """A slowly moving object makes no frame odd; a patch painted black in exactly one frame exposes that frame."""
    from PIL import Image, ImageDraw

    for i in range(7):
        im = Image.new("RGB", (960, 540), "#88AACC")
        ImageDraw.Draw(im).ellipse((40 + i * 6, 200, 200 + i * 6, 400), fill="#AA3322")
        im.save(tmp_path / f"{i:05d}.png")
    assert workshop.odd_frames(tmp_path, 7) == []
    with Image.open(tmp_path / "00003.png") as im:
        ImageDraw.Draw(im).rectangle((600, 20, 760, 140), fill="black")
        im.save(tmp_path / "00003.png")
    assert workshop.odd_frames(tmp_path, 7) == [3]


def test_odd_frames_catches_a_run_of_frames_and_lost_transparency(tmp_path):
    """Two broken frames in a row, and a frame that only lost its transparency, are both exposed."""
    from PIL import Image, ImageDraw

    for i in range(12):
        im = Image.new("RGBA", (960, 540), "#88AACC")
        ImageDraw.Draw(im).ellipse((40 + i * 6, 200, 200 + i * 6, 400), fill="#AA3322")
        if i in (3, 4):  # washed out
            im = Image.blend(im, Image.new("RGBA", im.size, "white"), .5)
        if i in (5, 6):  # a small shape out and back within two frames is real motion
            ImageDraw.Draw(im).rectangle((600, 20, 760, 140), fill="black")
        if i == 8:
            im.putalpha(Image.new("L", im.size, 120))
        im.save(tmp_path / f"{i:05d}.png")
    assert workshop.odd_frames(tmp_path, 12) == [3, 4, 8]


def test_gpu_resets_slow_down_then_stop(tmp_path, monkeypatch):
    """No recent reset: as asked. One: a single process. Two: refuse to render. Old reports do not count."""
    monkeypatch.setattr(gpu_watch, "GPU_RESET_DIR", tmp_path)
    (tmp_path / "old.gpuRestart").touch()
    os.utime(tmp_path / "old.gpuRestart", (0, 0))
    assert gpu_watch.blender_count(2) == 2
    (tmp_path / "a.gpuRestart").touch()
    assert gpu_watch.blender_count(2) == 1
    (tmp_path / "b.gpuRestart").touch()
    with pytest.raises(RuntimeError, match="reset 2 times"):
        gpu_watch.blender_count(2)


def test_modules_follow_the_import_path(tmp_path):
    """A shot expires only with the files it imports, indirect imports included; unrelated files do not count."""
    f = tmp_path / "c.py"
    f.write_text("from solids import *\nimport farmer, village\n\ndef perform(S, t):\n    import ogre\n")
    item_name = {p.name for p in workshop.module_files(f)}
    assert {"c.py", "solids.py", "farmer.py", "village.py", "ogre.py", "run_shot.py"} <= item_name
    f.write_text("from solids import *\n")
    assert "ogre.py" not in {p.name for p in workshop.module_files(f)}


def test_gpu_queue_lets_short_turns_go_first(tmp_path):
    """One turn at a time; a turn previewing a few frames overtakes a whole-shot render; a dead process's ticket blocks nobody."""
    import threading
    import time

    (tmp_path / ".queue").mkdir()
    (tmp_path / ".queue" / "00000000000001-99999999-1").touch()
    ordering, empty = [], []

    def work_on(item_name, frame):
        with workshop._gpu_turn(frame, tmp_path):
            empty.append(item_name)
            assert len(empty) == 1
            ordering.append(item_name)
            time.sleep(.4)
            empty.remove(item_name)

    ds = []
    for item_name, frame in (("holder", 40), ("long", 40), ("short", 4)):
        ds.append(threading.Thread(target=work_on, args=(item_name, frame)))
        ds[-1].start()
        time.sleep(.12)
    for d in ds:
        d.join(10)
    assert ordering == ["holder", "short", "long"]
    assert not list((tmp_path / ".queue").iterdir())


def test_dissolve_does_not_change_length(tmp_path):
    import numpy as np
    from PIL import Image

    from storyforge.toon import workshop

    def ds(item_name, swatch):
        out = []
        for i in range(12):
            out.append(tmp_path / f"{item_name}{i}.png")
            Image.new("RGB", (8, 8), (swatch,) * 3).save(out[-1])
        return out

    def ink(p):
        with Image.open(p) as im:
            return int(np.asarray(im)[0, 0, 0])

    black, white = ds("a", 0), ds("b", 200)
    a, b = workshop.dissolve(black, white, 4, "head", tmp_path / "t1")
    assert (len(a), len(b)) == (12, 12) and a == black
    assert 0 < ink(b[0]) < ink(b[3]) < 200 == ink(b[4])
    a, b = workshop.dissolve(black, white, 4, "tail", tmp_path / "t2")
    assert (len(a), len(b)) == (12, 12) and b == white
    assert ink(a[7]) == 0 < ink(a[8]) < ink(a[11]) < 200


def test_wipe_and_iris_keep_the_frame_count(tmp_path):
    import numpy as np
    from PIL import Image

    def frames(name, shade):
        out = [tmp_path / f"{name}{i}.png" for i in range(12)]
        for p in out:
            Image.new("RGBA", (64, 36), (shade, shade, shade, 255)).save(p)
        return out

    def pixels(p):
        with Image.open(p) as im:
            assert im.mode == "RGBA"  # a mode change mid-sequence makes ffmpeg truncate the film
            return np.asarray(im)[..., 0].astype(int)

    dark, light = frames("a", 0), frames("b", 200)
    b = workshop.wipe(dark[-1], light, 4, tmp_path / "q")
    covered = [(pixels(p) > 100).mean() for p in b[:5]]
    assert len(b) == 12 and 0 < covered[0] < covered[1] < covered[3] < covered[4] == 1
    assert pixels(b[1])[18, 0] == 200 and pixels(b[1])[18, -1] == 0  # left to right
    opening, closing = workshop.iris(light, 5, True, tmp_path / "m"), workshop.iris(light, 5, False, tmp_path / "m")
    ink = workshop.IRIS_COLOR[0]
    assert (len(opening), len(closing)) == (12, 12) and opening[5:] == light[5:] and closing[:7] == light[:7]
    assert (pixels(opening[0]) == ink).all() and (pixels(closing[-1]) == ink).all()
    assert pixels(opening[3])[18, 32] == 200 and pixels(opening[3])[0, 0] == ink
    off_center = workshop.iris(light, 5, False, tmp_path / "l", (.1, .5))
    assert pixels(off_center[-3])[18, 6] == 200 and pixels(off_center[-3])[18, 60] == ink


def test_hung_blender_is_cut_early():
    import subprocess
    import sys

    from storyforge.core.gpu_watch import wait_until_done

    r = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    assert not wait_until_done(r, lambda: 0, startup_timeout=.5) and r.returncode is not None
    r = subprocess.Popen([sys.executable, "-c", "pass"])
    assert wait_until_done(r, lambda: 0) and r.returncode == 0


def test_timing_changes_screen_time_not_acting_time():
    """Sped-up shot: the shot code still sees the correct acting second; the voice is not time-scaled, so mouth timings stretch by the same factor."""
    from storyforge.toon.animatic import build_timeline
    from storyforge.toon.workshop import performance_job

    v = performance_job({"id": "c1", "length": 4.0, "timing": 1.25, "lines": [{"a": 1.0, "b": 2.0, "vis": [[0.0, .4, "D"]]}]})
    assert v["length"] == 5.0 and v["lines"][0] == {"a": 1.25, "b": 2.5, "vis": [[0.0, .5, "D"]]}
    assert build_timeline.__defaults__ == (None,)


def test_editing_comments_does_not_expire_frames(tmp_path):
    p = tmp_path / "c1.py"
    p.write_text('"""a"""\ndef perform(S, t):\n    return 1  # x\n')
    old = workshop._code_only(p)
    p.write_text('"""b"""\n# y\ndef perform(S, t):\n    """doc"""\n    return 1\n'.replace('    """doc"""\n', ""))
    assert workshop._code_only(p) == old
    p.write_text("def perform(S, t):\n    return 2\n")
    assert workshop._code_only(p) != old


def test_module_files_are_case_sensitive(tmp_path, monkeypatch):
    """macOS ignores case in file names: `import _scene5 as C5` must not make shot 15 depend on c5.py."""
    monkeypatch.setattr(workshop, "SHOTS_DIR", tmp_path)
    (tmp_path / "film").mkdir()
    (tmp_path / "film/_scene5.py").write_text("X = 1\n")
    (tmp_path / "film/c5.py").write_text("Y = 1\n")
    (tmp_path / "film/c15.py").write_text("import _scene5 as C5\n")
    names = {p.name for p in workshop.module_files(tmp_path / "film/c15.py")}
    assert "_scene5.py" in names and not {"c5.py", "C5.py"} & names


def test_grid_without_frames(tmp_path):
    """A film of twelve scenes or fewer has no second sheet of large frames: no file, no crash."""
    from storyforge.toon.reference_material import _contact_sheet

    _contact_sheet([], 3, 640, tmp_path / "x.png")
    assert not (tmp_path / "x.png").exists()


def test_a_reset_during_a_render_stops_blender(tmp_path, monkeypatch):
    """Three resets in 80 seconds happened under a render that was already running: checking only before the start is too late."""
    import subprocess
    import sys
    import threading

    monkeypatch.setattr(gpu_watch, "GPU_RESET_DIR", tmp_path)
    (tmp_path / "earlier.gpuRestart").touch()
    os.utime(tmp_path / "earlier.gpuRestart", (0, 0))
    sleeper = [sys.executable, "-c", "import time; time.sleep(30)"]
    for start in (lambda: gpu_watch.run(sleeper), lambda: gpu_watch.wait_until_done(subprocess.Popen(sleeper), lambda: 0)):
        t = threading.Timer(.5, (tmp_path / "new.gpuRestart").touch)
        t.start()
        with pytest.raises(gpu_watch.GpuReset, match="while rendering"):
            start()
        t.join()
        (tmp_path / "new.gpuRestart").unlink()
    r = gpu_watch.run([sys.executable, "-c", "print('ok')"])
    assert (r.returncode, r.stdout) == (0, "ok\n")


def test_one_blender_at_a_time_unless_asked():
    import inspect

    from storyforge.toon import solids3d

    assert gpu_watch.WORKERS == 1
    assert {inspect.signature(f).parameters["worker_count"].default for f in (workshop.construct, solids3d.construct)} == {1}


def test_a_flagged_shot_is_not_rendered_in_full_without_a_reason(tmp_path):
    from storyforge.comply.frame_filter import Seen, cleared

    asked, store = [], tmp_path / "early-check.json"

    def looker(paths, bad=True):
        asked.append(paths)
        return [Seen("a.png", bad, "violence", .85 if bad else .2)]

    assert not cleared(store, "v1", [], looker=looker)[0]
    ok, text = cleared(store, "v1", [], "it is a plough", looker=looker)
    assert ok and "it is a plough" in text and len(asked) == 1  # the same version is not asked about twice
    ok, text = cleared(store, "v2", [], looker=looker)  # new code: the old excuse does not carry over
    assert not ok and "0.85" in text
    assert cleared(store, "v3", [], looker=lambda p: looker(p, False))[0]
