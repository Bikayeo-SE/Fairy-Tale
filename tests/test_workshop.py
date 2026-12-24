"""3D workshop: the pure computation parts (no Blender needed)."""

import importlib.util

import pytest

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


def test_code_inside_blender_does_not_import_storyforge():
    for p in [*workshop.BL.glob("*.py"), *workshop.SHOTS_DIR.glob("*.py")]:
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


def test_hung_blender_is_cut_early():
    import subprocess
    import sys

    from storyforge.toon.workshop import wait_until_done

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
