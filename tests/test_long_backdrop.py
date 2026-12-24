"""Long sets: characters walk several legs, the camera follows, the background scrolls (D-070). No Blender or ffmpeg needed."""

import hashlib
import json
import sys
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from storyforge.animate import compose
from storyforge.core.config import ConfigError
from storyforge.ingest.script_parser import Scene
from storyforge.stage import plan as P

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "storyforge" / "stage" / "blender"))
import pinning

DRAW_BACKGROUNDS = Path(__file__).resolve().parents[1] / "scripts/draw_worlds_co_be.py"
CUE_TIMES = {"line:0": 0.4, "line:1": 3.0, "end": 5.0}


def _make_scene(**kw):
    d = {
        "idx": 1, "background": "x", "world_m": 8.0,
        "lines": [{"vi": "a", "en": "a"}, {"speaker": "be", "vi": "b", "en": "b"}],
        "chars": [{"id": "be", "start": 0.0, "moves": [{"at": 0.0, "to": 3.0, "speed": 1.5}, {"at": "line:1", "to": 1.0, "speed": 1.5, "face": "right"}]}],
        "follow": [{"at": 0.0, "who": ["be"]}],
    }
    return Scene.model_validate(d | kw)


@pytest.mark.parametrize("edits, lines", [
    ({"world_m": None}, "world_m"),
    ({"chars": [{"id": "be"}], "follow": []}, "start"),
    ({"chars": [{"id": "be", "start": 0, "depth": "far"}]}, "mid"),
    ({"follow": [{"who": ["somebody"]}]}, "somebody"),
    ({"follow": [{"who": ["be"], "x": 1.0}]}, "exactly one"),
    ({"follow": [{"at": "line:9", "who": ["be"]}]}, "2 lines"),
])
def test_bad_script_fails_early(edits, lines):
    with pytest.raises(ValueError, match=lines):
        _make_scene(**edits)


def test_route_covers_the_scene_with_correct_phase():
    sc = _make_scene()
    path, track, _ = P.plan_route(sc.chars[0], sc, CUE_TIMES, [P.TalkWindow(2.0, 4.9, 1)], 6.0, 3.2, 0.76)
    assert track[0].start_s == 0 and track[-1].end_s == 6.0
    assert all(a.end_s == b.start_s and a.end_s > a.start_s for a, b in pairwise(track))
    walk_clips = [c for c in track if c.name == "walk"]
    assert len(walk_clips) == 2 and all(c.cycles % 1 == pytest.approx(P.WALK_END_PHASE, abs=1e-3) for c in walk_clips)
    # walks right then left, and no talk gesture overlaps the walking
    assert P.path_x_at(path, walk_clips[0].end_s) > 2.5 > P.path_x_at(path, walk_clips[1].end_s)
    assert path[-1].facing_deg == P.STANDING_ANGLE_DEG


def test_overlapping_legs_raise_but_scene_end_truncates():
    sc = _make_scene(chars=[{"id": "be", "start": 0.0, "moves": [{"at": 0.0, "to": 7.0, "speed": 1.0}, {"at": "line:1", "to": 1.0}]}])
    with pytest.raises(ValueError, match="before the previous leg has finished"):
        P.plan_route(sc.chars[0], sc, CUE_TIMES, [], 6.0, 3.2, 0.76)
    sc = _make_scene(chars=[{"id": "be", "start": 0.0, "moves": [{"at": 0.0, "to": 20.0, "speed": 2.0}]}])
    path, track, _ = P.plan_route(sc.chars[0], sc, CUE_TIMES, [], 6.0, 3.2, 0.76)
    assert track[-1].name == "walk" and path[-1].t == 6.0 and path[-1].xy[0] == pytest.approx(12.0, abs=0.01)


def test_camera_follows_without_leaving_the_background():
    sc = _make_scene(chars=[{"id": "be", "start": 0.0, "moves": [{"at": 0.0, "to": 20.0, "speed": 2.0}]}])
    path, _, _ = P.plan_route(sc.chars[0], sc, CUE_TIMES, [], 6.0, 3.2, 0.76)
    xs = P.camera_track(sc, CUE_TIMES, {"be": path}, 6.0, 24)
    assert len(xs) == 144 and min(xs) >= 0 and max(xs) == 8.0
    assert xs[48] == pytest.approx(4.0, abs=0.1)
    assert max(abs(b - a) for a, b in pairwise(xs)) < 0.1  # no jerks


def test_foot_pinning_loses_no_step_on_foot_change():
    # both feet move back a steady 0.1 m/frame, swapping roles between two frames: at the swap the old foot has already reversed
    deviation = []
    for k in range(40):
        u = (k / 7.3) % 1.0
        foot_pair = []
        for v in (u, (u + 0.5) % 1.0):
            foot_pair.append((0.18 - 0.73 * v, 0.0, 0.0) if v < 0.5 else (-0.18 + 0.73 * (v - 0.5), 0.0, 0.05))
        deviation.append(foot_pair)
    roots = pinning.root_positions(deviation)
    assert roots[-1][0] == pytest.approx(39 * 0.1, rel=0.02)
    assert all(b[0] > a[0] for a, b in pairwise(roots))


def test_drift_is_spread_into_the_short_frames():
    roots = [(x, 0, 0) for x in (0.0, 0.02, 0.05, 0.15, 0.25, 0.35, 0.45)]
    t = pinning.spread_ratios(roots)
    assert t[0] == 0 and t[-1] == pytest.approx(1) and t[2] == pytest.approx(1)
    assert pinning.spread_ratios([(0, 0, 0), (1, 0, 0), (2, 0, 0)]) == [0, 0.5, 1]


def _base(tmp: Path, width=400):
    bg, layer_no = tmp / "bg_01.png", tmp / "bg_01.main.png"
    Image.new("RGB", (width, 100)).save(bg)
    Image.new("RGBA", (width, 100)).save(layer_no)
    sha = lambda p: hashlib.sha1(p.read_bytes()).hexdigest()
    (tmp / "bg_01.layers.json").write_text(json.dumps({"bg_sha1": sha(bg), "layers": [{"file": layer_no.name, "rate": 1.0, "front": False, "sha1": sha(layer_no)}]}))
    return bg, layer_no


def test_background_layer_changed_after_screening_is_rejected(tmp_path):
    bg, layer_no = _base(tmp_path)
    assert compose.load_plates(bg)[0].path == layer_no
    Image.new("RGBA", (400, 100), "red").save(layer_no)
    with pytest.raises(ConfigError, match="screen it again"):
        compose.load_plates(bg)


def test_background_shorter_than_camera_path_raises(tmp_path):
    bg, _ = _base(tmp_path)
    job = SimpleNamespace(idx=1, canvas=(100, 100), scroll=[0, 300], plates=compose.load_plates(bg), fps=24, out_path=tmp_path / "01.mp4")
    compose._write_scroll_cmds(job)
    assert "crop@p0 x 300;" in (tmp_path / "01.p0.cmd").read_text()
    job.scroll = [0, 301 + 5]
    with pytest.raises(ConfigError, match="draw a longer background"):
        compose._write_scroll_cmds(job)


@pytest.mark.skipif(not DRAW_BACKGROUNDS.exists(), reason="the film's background drawing code exists only on the builder's machine (D-081)")
def test_background_drawing_scale_matches_camera():
    """A background drawn at a scale that does not match the 3D camera means foot slide along the whole path — change camera/depth and the background must be redrawn."""
    import re
    from dataclasses import replace

    from storyforge.animate import layout
    from storyforge.animate.ground import validate_ground
    from storyforge.core.config import load_animate, load_stage, load_style

    source_code = DRAW_BACKGROUNDS.read_text(encoding="utf-8")
    m = float(re.search(r"^M = ([\d.]+)", source_code, re.MULTILINE).group(1))
    ground = validate_ground({"horizon_y": 0.36, "floor": [[0.02, 1], [0.02, 0.515], [0.5, 0.51], [0.98, 0.515], [0.98, 1]], "surfaces": []})
    cfg, canvas = load_stage(), layout.canvas_size(tuple(sorted(load_style().render.output)), load_animate().canvas_scale)
    cam = P.solve_camera(ground, canvas, cfg)
    cam = replace(cam, height_m=P.camera_height_for_floor(cam, ground, cfg.depth_m["mid"], canvas[1], 1))
    # the longest set is 14 m: the whole path is off by at most 1 canvas px
    assert P.world_px_per_m(cam, cfg.depth_m["mid"]) * 14 == pytest.approx(m * 1.2 * 14, abs=1.0)


def test_walking_sideways_turns_toward_audience():
    """G1 once blocked because a character walking sideways turned its face fully to the side, so no eyes were visible (D-070)."""
    from storyforge.stage.acting import look_back

    right_side, left_side, upright, rotate = look_back([90.0, -90.0, 40.0, 65.0])
    assert right_side < -40 and left_side == -right_side and upright == 0
    assert right_side < rotate < 0  # while the body is turning, the face turns back gradually, no jerk
    route = [P.PathKey(0.0, (0.0, 3.2), 0.0), P.PathKey(1.0, (0.0, 3.2), 90.0)]
    assert [P.facing_at(route, t) for t in (-1, 0.5, 9)] == [0.0, 45.0, 90.0]
