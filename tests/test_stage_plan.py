"""plan: the scene_plan.json schema: lossless round trip, stable float rounding.

And `clip_track`: picking the sequence of motion clips from the timeline (walk/idle base + gestures while talking)."""

import json
import re
from itertools import pairwise
from typing import ClassVar

import pytest

from storyforge.animate.ground import Ground
from storyforge.animate.lipsync import MouthCue
from storyforge.animate.motion import TalkWindow
from storyforge.core.config import load_stage
from storyforge.ingest.script_parser import Line
from storyforge.produce.timeline import Cue, SceneSpan, SentenceClip, Timeline
from storyforge.stage import geometry
from storyforge.stage import plan as P

SCFG = load_stage()
CAM = geometry.solve_camera(Ground.default(), (1080, 1920), SCFG)


def _plan():
    return P.ScenePlan3D(
        plan_version=P.PLAN_VERSION, story_id="s-01", lang="vi", fmt="vertical",
        scene_idx=3, fps=25, duration_s=12.4, output=(1080, 1920),
        camera_move="hold", focal_mm=40.0,
        engine=SCFG.engine, samples=SCFG.samples, outline_m=SCFG.outline_m, sensor_mm=SCFG.sensor_mm,
        device=SCFG.device, release_width=1080,
        camera=[P.CameraKey(0.0, (0.0, 0.0, 1.55), (1.2, 0.0, 0.0))],
        backdrop=[{"image": "bg_03.png", "y": -6.0, "size_m": [7.4, 13.2]}],
        cast=[P.CharPlan(
            char="co-be", archetype="child_girl", mesh="child_girl.glb", height_m=1.2,
            materials={"skin": "#E8C49A"}, accessories=[("rattan-basket", "hand_r")],
            clip_actions={"walk": "Walk", "idle": "Idle"},
            bones={"foot_r": "RightFoot", "hand_r": "RightHand"},
            path=[P.PathKey(0.0, (-4.2, 4.6), 90.0), P.PathKey(3.4, (-0.6, 4.6), 90.0)],
            clips=[P.ClipRef("walk", 0.0, 3.4, 0.3, 1.0)],
            mouth=[P.MouthKey(4.08, 4.23, "B")],
        )],
        provenance={"plan_version": P.PLAN_VERSION},
    )


def test_round_trip_is_lossless(tmp_path):
    p = tmp_path / "scene_plan.json"
    _plan().to_json(p)
    back = P.ScenePlan3D.from_json(p)
    assert back == _plan()


def test_json_is_unescaped_utf8(tmp_path):
    p = tmp_path / "scene_plan.json"
    pl = _plan()
    pl.cast[0].char = "cô-bé"
    pl.to_json(p)
    assert "cô-bé" in p.read_text(encoding="utf-8")


def test_accessory_in_json_is_a_two_element_array(tmp_path):
    """Python tuples become lists in JSON; the round trip must turn them back into tuples, not leave the two mixed."""
    p = tmp_path / "scene_plan.json"
    _plan().to_json(p)
    raw = json.loads(p.read_text(encoding="utf-8"))
    assert raw["cast"][0]["accessories"][0] == ["rattan-basket", "hand_r"]
    assert P.ScenePlan3D.from_json(p).cast[0].accessories[0] == ("rattan-basket", "hand_r")


def test_wrong_plan_version_raises(tmp_path):
    p = tmp_path / "scene_plan.json"
    _plan().to_json(p)
    raw = json.loads(p.read_text(encoding="utf-8"))
    raw["plan_version"] = 99
    p.write_text(json.dumps(raw), encoding="utf-8")
    try:
        P.ScenePlan3D.from_json(p)
    except ValueError as e:
        assert "plan_version" in str(e)
    else:
        raise AssertionError("an unknown plan_version must raise ValueError")


# ---------------------------------------------------------------- clip_track

GEST = ("talk_a", "talk_b", "talk_c")


def test_no_talk_and_no_walk_gives_only_idle():
    track = P.clip_track("co-be", "standing", [], 0.0, 8.0, 0.3, GEST)
    assert [c.name for c in track] == ["idle"]
    assert track[0].start_s == 0.0 and track[0].end_s == 8.0


def test_walk_then_stop_gives_walk_before_idle():
    track = P.clip_track("co-be", "standing", [], 3.4, 8.0, 0.3, GEST)
    assert [c.name for c in track] == ["walk", "idle"]
    assert track[0].end_s == 3.4 and track[1].start_s == 3.4


def test_long_talk_window_gets_a_gesture():
    talk = [TalkWindow(2.0, 5.0, 0)]
    track = P.clip_track("co-be", "standing", talk, 0.0, 8.0, 0.3, GEST)
    gest = [c for c in track if c.name in GEST]
    assert len(gest) == 1
    assert gest[0].start_s == 2.0 and gest[0].end_s == 5.0


def test_short_talk_window_gets_no_gesture():
    talk = [TalkWindow(2.0, 3.0, 0)]
    track = P.clip_track("co-be", "standing", talk, 0.0, 8.0, 0.3, GEST)
    assert not [c for c in track if c.name in GEST]


def test_two_consecutive_lines_use_different_gestures():
    """gesture_index("co-be", 0, 3) == gesture_index("co-be", 1, 3) == 0: measured by hand, a pure
    hash (crc32 % n) does not guarantee that two consecutive lines give different indices. Uses exactly this
    colliding pair of line_idx 0 and 1 (the original intent of the test, not dodged with another pair) to prove
    that clip_track ITSELF moves to the next index when it detects a repeat of the previous gesture: if
    clip_track did not do that (only looked up gesture_index directly as before), this test goes red."""
    talk = [TalkWindow(1.0, 4.0, 0), TalkWindow(4.5, 7.5, 1)]
    track = P.clip_track("co-be", "standing", talk, 0.0, 9.0, 0.3, GEST)
    gest = [c.name for c in track if c.name in GEST]
    assert len(gest) == 2 and gest[0] != gest[1]


def test_sitting_uses_sitting_base_not_idle():
    track = P.clip_track("ba", "sitting", [], 0.0, 6.0, 0.3, GEST)
    assert [c.name for c in track] == ["sitting"]


def test_clips_do_not_overlap_and_cover_the_scene():
    talk = [TalkWindow(2.0, 5.0, 0)]
    track = sorted(P.clip_track("co-be", "standing", talk, 1.5, 8.0, 0.3, GEST), key=lambda c: c.start_s)
    assert track[0].start_s == 0.0 and track[-1].end_s == 8.0
    for a, b in pairwise(track):
        assert a.end_s == b.start_s, "clips must join up, with no gaps and no overlaps"


def test_gesture_spanning_walk_stop_boundary_is_not_split():
    """A gesture that starts while still walking and carries on into standing still must be ONE continuous clip,
    not cut into two clips of the same name on either side of the walk/idle boundary: cutting it makes the
    animation jump back to the first frame mid-gesture (the sample code in the brief has this bug: it cuts the
    gesture by each base span separately before inserting, so a gesture across a boundary becomes two adjacent
    ClipRefs with the same name)."""
    talk = [TalkWindow(1.0, 4.0, 0)]
    track = P.clip_track("co-be", "standing", talk, 2.0, 8.0, 0.3, GEST)
    gest = [c for c in track if c.name in GEST]
    assert len(gest) == 1
    assert gest[0].start_s == 1.0 and gest[0].end_s == 4.0


def test_talk_window_past_scene_is_filtered_by_clamped_length():
    """A talk window that is long RAW (before clamping) but very short once clamped to [0, vlen]: a real
    timeline can produce this at a scene edge (video_start shifted by the xfade). The filter must use the length
    AFTER clamping, not the raw length: inserting a gesture when only 0.1 s is left after clamping is exactly
    the jolt MIN_GESTURE_S was introduced to avoid."""
    talk = [TalkWindow(7.9, 10.0, 0)]
    track = P.clip_track("co-be", "standing", talk, 0.0, 8.0, 0.3, GEST)
    assert not [c for c in track if c.name in GEST]


def test_empty_gestures_insert_nothing_and_do_not_raise():
    """A config with no gestures (`gestures=()`) must not bring down the whole render with a ZeroDivisionError
    in gesture_index: it must count as having no gesture to insert, with the base track covering the scene just
    as when every talk window is too short."""
    talk = [TalkWindow(2.0, 5.0, 0)]
    track = P.clip_track("co-be", "standing", talk, 0.0, 8.0, 0.3, ())
    assert [c.name for c in track] == ["idle"]
    assert track[0].start_s == 0.0 and track[0].end_s == 8.0


def test_unknown_pose_falls_back_to_idle():
    """A pose not in POSE_CLIP (e.g. "dancing") falls back to the "idle" base: the behaviour was already
    right, it just had no test of its own."""
    track = P.clip_track("ba", "dancing", [], 0.0, 6.0, 0.3, GEST)
    assert [c.name for c in track] == ["idle"]


# ---------------------------------------------------------------- char_path


def test_standing_still_gives_one_point_and_no_walk():
    path, walk_end = P.char_path(None, "center", "mid", 8.0, CAM, SCFG, 1.1, 0.3)
    assert walk_end == 0.0
    assert len(path) == 1
    assert path[0].xy == (SCFG.columns["center"], SCFG.depth_m["mid"])


def test_standing_still_without_facing_looks_at_camera():
    """Standing still used to always give facing_deg=90.0, the SAME value as "walking to the right", so every
    standing dialogue scene came out entirely in SIDE CLOSE-UP (side profile). With no `facing` declared it must
    turn to the camera (0.0), not to some walking direction."""
    for motion in (None, "idle", "bob", "lean", "shake", "hop"):
        path, _ = P.char_path(motion, "center", "mid", 8.0, CAM, SCFG, 1.1, 0.3)
        assert path[0].facing_deg == 0.0, motion


def test_standing_still_with_facing_follows_facing():
    left_path, _ = P.char_path(None, "center", "mid", 8.0, CAM, SCFG, 1.1, 0.3, facing="left")
    right_side, _ = P.char_path(None, "center", "mid", 8.0, CAM, SCFG, 1.1, 0.3, facing="right")
    assert left_path[0].facing_deg == 270.0
    assert right_side[0].facing_deg == 90.0


@pytest.mark.parametrize("motion", ["walk_to_center", "walk_to_left", "walk_to_right", "fly_in_left", "fly_out_right"])
def test_unimplemented_motion_gives_clear_error(motion):
    """`walk_to_*`/`fly_*` are REAL motions in vocab.MOTIONS but char_path (Phase 1) does not build paths
    for them yet: they used to fall into the standing branch just like None, rendering a character that did not
    move at all with nothing raising the alarm (last task before the GPU handover, item F)."""
    with pytest.raises(ValueError, match=re.escape(repr(motion))):
        P.char_path(motion, "center", "mid", 8.0, CAM, SCFG, 1.1, 0.3)


@pytest.mark.parametrize("depth", ["near", "mid", "far"])
def test_enter_left_starts_outside_frame_on_the_left(depth):
    path, walk_end = P.char_path("enter_left", "center", depth, 8.0, CAM, SCFG, 1.1, 0.3)
    assert walk_end > 0.0
    x0, y0 = path[0].xy
    # project the start point onto the image: it must lie beyond the left edge
    px, _ = geometry.project(CAM, x0, y0)
    assert px < 0.0
    assert path[-1].xy == (SCFG.columns["center"], SCFG.depth_m[depth])


@pytest.mark.parametrize("depth", ["near", "mid", "far"])
def test_enter_right_starts_outside_frame_on_the_right(depth):
    path, _ = P.char_path("enter_right", "center", depth, 8.0, CAM, SCFG, 1.1, 0.3)
    px, _ = geometry.project(CAM, *path[0].xy)
    assert px > 1080.0


def test_facing_follows_walk_direction():
    left_path, _ = P.char_path("enter_left", "center", "mid", 8.0, CAM, SCFG, 1.1, 0.3)
    right_side, _ = P.char_path("enter_right", "center", "mid", 8.0, CAM, SCFG, 1.1, 0.3)
    assert left_path[0].facing_deg == 90.0    # left to right
    assert right_side[0].facing_deg == 270.0   # right to left


@pytest.mark.parametrize("depth", ["near", "mid", "far"])
def test_exit_left_ends_outside_frame(depth):
    path, walk_end = P.char_path("exit_left", "center", depth, 8.0, CAM, SCFG, 1.1, 0.3)
    px, _ = geometry.project(CAM, *path[-1].xy)
    assert px < 0.0
    assert walk_end > 0.0


def test_face_turns_back_to_camera_after_walking():
    """Fixed bug: `facing_deg` used to stay at 90°/270° (side-on to the camera) from the end of the walk to
    the end of the scene: the mouth plane (mouth.py) is then edge-on to the camera, and past 90° the backfacing
    branch of `ink_material` makes it transparent, so any character that had walked in a scene rendered MUTE
    for the rest of it. The keyframe RIGHT AS the walk ends (`walk_end`) must still face the walking direction
    (linear interpolation from that keyframe back must give the direction walked); the LAST keyframe of the
    scene must have turned back to the camera (0°)."""
    path, walk_end = P.char_path("enter_left", "center", "mid", 8.0, CAM, SCFG, 1.1, 0.3)
    assert walk_end > 0.0
    walk_end_key = next(k for k in path if k.t == pytest.approx(walk_end))
    assert walk_end_key.facing_deg == 90.0  # left to right: still facing the walking direction
    assert path[-1].t == pytest.approx(8.0)
    assert path[-1].facing_deg == 0.0  # back to facing the camera before the scene ends


def test_not_enough_time_to_walk_gives_clear_error():
    with pytest.raises(ValueError, match="not enough time"):
        P.char_path("enter_left", "center", "mid", 0.4, CAM, SCFG, 1.1, 0.3)


def test_walk_time_matches_speed():
    path, walk_end = P.char_path("enter_left", "center", "mid", 20.0, CAM, SCFG, 1.1, 0.3)
    d = abs(path[-1].xy[0] - path[0].xy[0])
    # ramps up and down, so longer than distance / speed, but by no more than one ramp beat
    assert d / 1.1 <= walk_end <= d / 1.1 + 0.3


# ---------------------------------------------------------------- walk_cycles


def test_walk_cycle_count_is_distance_over_stride():
    ref = P.walk_cycles(distance_m=3.6, stride_m=0.45)
    assert ref == pytest.approx(8.0)


def test_invalid_stride_does_not_force_cycles():
    """stride_m None (mesh not measured) or <= 0 → returns None, Blender keeps the old behaviour."""
    assert P.walk_cycles(3.6, None) is None
    assert P.walk_cycles(3.6, 0.0) is None


def test_standing_still_has_no_cycles():
    assert P.walk_cycles(0.0, 0.45) is None


# ---------------------------------------------------------------- path_x_at


def test_path_x_at_interpolates_linearly_between_two_keys():
    path = [P.PathKey(0.0, (-4.2, 4.6), 90.0), P.PathKey(4.0, (3.8, 4.6), 90.0)]
    assert P.path_x_at(path, 2.0) == pytest.approx(-0.2)  # exactly halfway


def test_path_x_at_exact_first_and_last_keys():
    path = [P.PathKey(0.0, (-4.2, 4.6), 90.0), P.PathKey(4.0, (3.8, 4.6), 90.0)]
    assert P.path_x_at(path, 0.0) == pytest.approx(-4.2)
    assert P.path_x_at(path, 4.0) == pytest.approx(3.8)


def test_path_x_at_out_of_range_clamps_to_both_ends():
    path = [P.PathKey(0.0, (-4.2, 4.6), 90.0), P.PathKey(4.0, (3.8, 4.6), 90.0)]
    assert P.path_x_at(path, -1.0) == pytest.approx(-4.2)
    assert P.path_x_at(path, 9.0) == pytest.approx(3.8)


def test_path_x_at_three_keys_uses_segment_containing_t():
    """A path with a hold after the walk ends (path[-1] repeats the X of path[-2], as char_path emits when
    dur < vlen): t falling in the hold must return that X, not interpolate wrongly into the walking segment."""
    path = [
        P.PathKey(0.0, (-4.2, 4.6), 90.0), P.PathKey(10.0, (3.8, 4.6), 90.0),
        P.PathKey(15.0, (3.8, 4.6), 90.0),
    ]
    assert P.path_x_at(path, 12.0) == pytest.approx(3.8)
    assert P.path_x_at(path, 5.0) == pytest.approx(-0.2)


def test_path_x_at_single_key():
    assert P.path_x_at([P.PathKey(0.0, (1.5, 4.6), 90.0)], 3.0) == pytest.approx(1.5)


# ---------------------------------------------------------------- walk split in two by a gesture (Fix 1)


def test_walk_split_by_gesture_gives_each_segment_its_own_distance():
    """Fixed bug: `clip_track` legitimately cuts "walk" into TWO segments when a long enough talk window
    inserts a gesture in the middle of walking (gesture on top, "walk" base split either side): the example
    reproduces the bug report EXACTLY: TalkWindow(3.0, 5.2) in a journey that ends at second 10, in a 15 s scene.

    Before the fix: both "walk" segments were given cyc = distance of the WHOLE JOURNEY / stride_m, adding up
    to nearly double the right number of cycles, so the feet stepped at twice the speed of the actual movement.

    After the fix (using `path_x_at` to get each segment's OWN correct distance from [start_s, end_s]):
    NO segment is given the cycle count of the WHOLE JOURNEY any more.

    Note: the two segments do NOT add up to the cycle count of the whole journey (unlike the first guess in the
    bug report): `path` advances CONTINUOUSLY over [0, walk_end_s] wherever `clip_track` inserts gestures (path
    knows nothing about the gesture track), so the distance covered while a gesture sits on the base (here
    [3.0, 5.2]) is counted by no "walk" segment: the test below confirms it by conservation of distance:
    (segment 1) + (gesture span) + (segment 2) = the whole journey.
    """
    stride_m = 0.45
    walk_end_s, vlen = 10.0, 15.0
    # A straight path matching walk_end_s=10.0, then held to the end of the scene (dur < vlen, as char_path
    # emits): the distance of the WHOLE JOURNEY is 11.0 m.
    path = [
        P.PathKey(0.0, (-4.2, 4.6), 90.0), P.PathKey(walk_end_s, (6.8, 4.6), 90.0),
        P.PathKey(vlen, (6.8, 4.6), 90.0),
    ]
    track = P.clip_track("co-be", "standing", [TalkWindow(3.0, 5.2, 0)], walk_end_s, vlen, 0.3, GEST)
    walks = [r for r in track if r.name == "walk"]
    assert len(walks) == 2  # exactly the "walk split in two" effect described in the bug report

    whole_d = abs(P.path_x_at(path, walk_end_s) - P.path_x_at(path, 0.0))
    whole_cyc = P.walk_cycles(whole_d, stride_m)

    frag_d = [abs(P.path_x_at(path, r.end_s) - P.path_x_at(path, r.start_s)) for r in walks]
    frag_cycles = [P.walk_cycles(d, stride_m) for d in frag_d]

    gesture = next(r for r in track if r.name not in ("walk", "idle"))
    gesture_d = abs(P.path_x_at(path, gesture.end_s) - P.path_x_at(path, gesture.start_s))
    assert sum(frag_d) + gesture_d == pytest.approx(whole_d)  # distance is conserved

    assert all(c != pytest.approx(whole_cyc) for c in frag_cycles)  # exactly the fixed bug
    assert sum(frag_cycles) < whole_cyc  # short by exactly the part the gesture takes between the two segments


# ---------------------------------------------------------------- build_scene_plan


class _Char:
    def __init__(self, cid, pos="center", depth="mid", pose="standing", motion=None, facing=None, x=None):
        self.id, self.pos, self.depth, self.pose, self.motion = cid, pos, depth, pose, motion
        self.actions, self.x, self.facing = [], x, facing


class _Scene:
    def __init__(self, idx, chars):
        self.idx, self.chars, self.camera = idx, chars, None
        self.world_m, self.follow = None, []
        self.effective_lines = [Line(speaker="co-be", vi="chào bà", en="hi grandma", emotion="happy")]


class _CharDef:
    archetype = "child_girl"
    palette: ClassVar[dict] = {}
    accessories: ClassVar[list] = []


class _Script:
    story_id = "s-01"
    # gems-cutout / warm-ochre are real keys in config/style.yaml (checked by hand before use
    # here): the brief lacks these two attributes while build_scene_plan needs them to get the palette.
    style_key = "gems-cutout"
    palette_key = "warm-ochre"
    characters: ClassVar[dict] = {"co-be": _CharDef()}


def _timeline():
    return Timeline(
        cues=[Cue(1, 0, "chào bà", 1.0, 4.0, "co-be")],
        scenes=[SceneSpan(1, 0.0, 8.0)], total_s=8.0,
    )


def _clips(tmp_path):
    return [SentenceClip(1, 0, "chào bà", 3.0, tmp_path / "a.wav", "co-be", 0)]


def test_builds_a_full_plan(tmp_path):
    from storyforge.core.config import load_animate, load_style
    style = load_style()
    sp = P.build_scene_plan(
        0, _Scene(1, [_Char("co-be", motion="enter_left")]), SceneSpan(1, 0.0, 8.0), 8.0, _timeline(),
        _clips(tmp_path), [MouthCue(1, "co-be", 1.2, 1.35, "B")], _Script(), Ground.default(),
        SCFG, style, load_animate(), "vi", {"blender": "test"},
    )
    assert sp.plan_version == P.PLAN_VERSION
    assert sp.scene_idx == 1 and sp.lang == "vi"
    assert sp.camera_move == "hold" and len(sp.camera) == 1
    assert len(sp.cast) == 1
    c = sp.cast[0]
    assert c.char == "co-be" and c.archetype == "child_girl"
    assert c.materials and c.path and c.clips
    assert [m.viseme for m in c.mouth] == ["B"]
    # bones must reach CharPlan (Task 11): measure_stage.py reads straight from here, no guessing names
    assert c.bones["foot_r"] and c.bones["hand_r"]


def test_all_times_are_relative_to_scene_start(tmp_path):
    """A cue at 1.2 s absolute in a scene starting at 0.0 → 1.2 s in the plan. Move the scene start and it moves too."""
    from storyforge.core.config import load_animate, load_style
    sp = P.build_scene_plan(
        0, _Scene(1, [_Char("co-be")]), SceneSpan(1, 2.0, 10.0), 8.0, _timeline(), _clips(tmp_path),
        [MouthCue(1, "co-be", 3.2, 3.35, "B")], _Script(), Ground.default(), SCFG, load_style(),
        load_animate(), "vi", {},
    )
    assert sp.cast[0].mouth[0].start_s == pytest.approx(1.2)
    assert sp.duration_s == pytest.approx(8.0)


def test_padded_video_len_s_and_shifted_start_for_middle_scene(tmp_path):
    """Fix 1 (task-10): the plan's `duration_s` must match the `video_len_s` PASSED IN (already padded for the
    crossfade by `assemble.plan_scenes`), not the bare `span.duration_s`: without this the Blender frame
    sequence is shorter than the assembled video, the last frame repeats (`eof_action=repeat`) right in the
    transition window and the character freezes there (see task-10-report.md, section "Fix 1"). Scene k>0 (here
    k=1, the second and last scene) also moves its video start back half of `xfade_s` from the audio mark, the
    SAME convention as `motion.scene_specs` on the 2D path, so absolute cues must be converted against that
    MOVED mark, not the bare `span.start_s`, or lip-sync/gestures drift out of phase with the audio even though
    the total length is right."""
    from storyforge.core.config import load_animate, load_style
    style = load_style()
    xfade = style.ken_burns.xfade_s
    timeline = Timeline(cues=[], scenes=[SceneSpan(1, 0.0, 5.0), SceneSpan(2, 5.0, 10.0)], total_s=10.0)
    video_len_s = 5.0 + xfade / 2  # last scene: padded by half of xfade_s (offsets the crossfade with the previous scene)
    sp = P.build_scene_plan(
        1, _Scene(2, [_Char("co-be")]), timeline.scenes[1], video_len_s, timeline, [],
        [MouthCue(2, "co-be", 5.55, 5.7, "B")], _Script(), Ground.default(), SCFG, style,
        load_animate(), "vi", {},
    )
    assert sp.duration_s == pytest.approx(video_len_s)
    video_start = 5.0 - xfade / 2
    assert sp.cast[0].mouth[0].start_s == pytest.approx(5.55 - video_start)


def test_no_characters_still_gives_a_valid_plan(tmp_path):
    from storyforge.core.config import load_animate, load_style
    sp = P.build_scene_plan(
        0, _Scene(1, []), SceneSpan(1, 0.0, 5.0), 5.0, _timeline(), _clips(tmp_path), [], _Script(),
        Ground.default(), SCFG, load_style(), load_animate(), "vi", {},
    )
    assert sp.cast == [] and sp.duration_s == pytest.approx(5.0)


def test_walk_time_error_names_character_and_scene(tmp_path):
    """char_path only names the motion in its error (e.g. "'enter_left': ... not enough time"), not which
    character or which scene. build_scene_plan must re-wrap the error with `char.id` and `scene.idx`, or a
    story with many characters/scenes gives no clue where to fix it when this error appears."""
    from storyforge.core.config import load_animate, load_style
    with pytest.raises(ValueError) as exc_info:
        P.build_scene_plan(
            0, _Scene(1, [_Char("co-be", motion="enter_left")]), SceneSpan(1, 0.0, 0.4), 0.4,
            _timeline(), [], [], _Script(), Ground.default(), SCFG, load_style(), load_animate(),
            "vi", {},
        )
    msg = str(exc_info.value)
    # Check that the wrapper really puts the scene NUMBER in, not k (=0). The "scene 1," prefix is what shows
    # it is scene.idx, not k or some other number. If the wrapper used k instead of scene.idx it would say
    # "scene 0,": the code would hit scene 1 but the error would talk about scene 0, which does not match.
    assert "scene 1, character 'co-be':" in msg
    assert "scene 0" not in msg


def test_plan_carries_figure_when_using_placeholder_archetype(tmp_path):
    """`characters.co-be.archetype = "placeholder"` must get all the way through resolve_cast → CharPlan
    without declaring any mesh file: the purpose of Tasks 1–3 (running --stage3d needs no CC0 mesh)."""
    from storyforge.core.config import load_animate, load_style

    class _CD:
        archetype = "placeholder"
        palette: ClassVar[dict] = {}
        accessories: ClassVar[list] = []

    class _S:
        story_id = "s-01"
        style_key = "gems-cutout"
        palette_key = "warm-ochre"
        characters: ClassVar[dict] = {"co-be": _CD()}

    sp = P.build_scene_plan(
        0, _Scene(1, [_Char("co-be")]), SceneSpan(1, 0.0, 8.0), 8.0, _timeline(), _clips(tmp_path),
        [], _S(), Ground.default(), SCFG, load_style(), load_animate(), "vi", {},
    )
    c = sp.cast[0]
    assert c.figure is not None and c.actions is not None
    assert "walk" in c.actions


def test_walk_clip_in_plan_carries_cycle_count(tmp_path):
    from storyforge.core.config import load_animate, load_style

    class _CD:
        archetype = "placeholder"
        palette: ClassVar[dict] = {}
        accessories: ClassVar[list] = []

    class _S:
        story_id = "s-01"
        style_key = "gems-cutout"
        palette_key = "warm-ochre"
        characters: ClassVar[dict] = {"co-be": _CD()}

    sp = P.build_scene_plan(
        0, _Scene(1, [_Char("co-be", motion="enter_left")]), SceneSpan(1, 0.0, 12.0), 12.0, _timeline(),
        _clips(tmp_path), [], _S(), Ground.default(), SCFG, load_style(), load_animate(), "vi", {},
    )
    c = sp.cast[0]
    walk = next(r for r in c.clips if r.name == "walk")
    # Fix 1 (task-4-report.md): the cycle count must be computed on the distance of THIS "walk" segment alone
    # ([walk.start_s, walk.end_s], interpolated through `path_x_at`), not the distance of the WHOLE journey
    # (`c.path[-1].xy[0] - c.path[0].xy[0]`, wrong when a gesture inserted mid-walk means "walk" no longer
    # spans all of `path`, which is the case here: talk runs 1.0-4.0 s while the walk only reaches ~1.0 s).
    d = abs(P.path_x_at(c.path, walk.end_s) - P.path_x_at(c.path, walk.start_s))
    assert walk.cycles == pytest.approx(d / c.stride_m, rel=1e-6)
    # a clip other than walk gets no forced cycle count
    assert all(r.cycles is None for r in c.clips if r.name != "walk")


def test_unimplemented_x_override_raises(tmp_path):
    """`ch.x` (overriding the column with a normalised coordinate) used to be SILENTLY ignored by
    build_scene_plan: a script that deliberately put a character off-column rendered in the default column unnoticed."""
    from storyforge.core.config import load_animate, load_style
    with pytest.raises(ValueError, match="x=0.8"):
        P.build_scene_plan(
            0, _Scene(1, [_Char("co-be", x=0.8)]), SceneSpan(1, 0.0, 8.0), 8.0, _timeline(),
            _clips(tmp_path), [], _Script(), Ground.default(), SCFG, load_style(), load_animate(),
            "vi", {},
        )


# Half the body width of a stand-in character including outstretched arms and props, metres: measured on a
# 1.20 m figure (`figure.PARTS`: shoulder to fingertips ~0.19 m each side, the wicker basket sticks out further).
# Used as a safety margin when checking that a character is FULLY inside the released frame, not just its origin.
_HALF_BODY_M = 0.20


def _half_release_frame_m(Y: float) -> float:
    """Half the width of the RELEASED frame (cropped from the canvas) at depth `Y`, metres."""
    import math

    half_angle = math.atan(SCFG.sensor_mm / (2 * SCFG.focal_mm))
    half_canvas = Y * math.tan(half_angle)
    return half_canvas * 1080 / 1296  # release_width / canvas_width, see build_scene_plan


@pytest.mark.parametrize("pos", ["left", "center", "right"])
@pytest.mark.parametrize("depth", ["near", "mid", "far"])
def test_every_column_is_fully_in_frame_at_every_depth(pos, depth):
    """A character at ANY (pos, depth) must be fully inside the released frame.

    Bug of 2026-09-25, seen on the Step 0-bis render: `config/stage.yaml` declared columns in fixed METRES
    (±1.30) while the frame widens with depth: half the released frame is only ±1.200 m at `near`
    (3.20 m) against ±1.725 m at `mid`. `soi`, standing at `pos: right, depth: near`, was therefore cut off by
    0.30 m: on screen the character was just a thin strip at the right edge, and it was the only character
    in the whole episode with a gesture clip assigned: the gesture ran and nobody could see it.
    """
    Y = SCFG.depth_m[depth]
    x = P.column_x(SCFG, pos, Y)
    assert abs(x) + _HALF_BODY_M <= _half_release_frame_m(Y), (
        f"column {pos!r} at depth {depth!r}: x={x:.3f} m, released frame ±"
        f"{_half_release_frame_m(Y):.3f} m: character is cut off"
    )


def test_column_keeps_screen_position_at_every_depth():
    """`pos` must mean A POSITION IN THE FRAME, not a number of metres.

    Before the fix, `pos: left` sat near the middle of the frame at `far` (1.30 / 2.550 = 0.51) and fell
    outside it at `near` (1.30 / 1.200 = 1.08): the same config key gave three different compositions. The ratio
    to the half-frame must be equal at every depth.
    """
    size_ratio = {
        d: abs(P.column_x(SCFG, "right", SCFG.depth_m[d])) / _half_release_frame_m(SCFG.depth_m[d])
        for d in ("near", "mid", "far")
    }
    assert max(size_ratio.values()) - min(size_ratio.values()) < 1e-9, f"ratio differs between depths: {size_ratio}"
    assert 0.0 < size_ratio["mid"] < 1.0


@pytest.mark.parametrize("d", [0.2, 0.5, 1.0, 1.419, 2.6, 5.0])
def test_adjusted_walk_distance_always_ends_at_mid_stance(d):
    """An adjusted walking distance must end exactly at phase `WALK_END_PHASE`, and NEVER get shorter.

    Shortening is dangerous: the start point is only `OFF_STAGE_M` (0.6 m) outside the frame, while one
    adjustment can be close to a full stride (~0.99 m), so shortening could pull the character into the frame on
    the very first frame: a visible bug, traded for an adjustment that only exists to make the stop look nicer.
    """
    stride = figure_walk_stride()
    snapped_distance = P._snap_walk_distance(d, stride)
    assert snapped_distance >= d - 1e-12, f"the adjustment SHORTENED the walk: {d} → {snapped_distance}"
    phase_mix = (snapped_distance / stride) % 1.0
    assert abs(phase_mix - P.WALK_END_PHASE) < 1e-9, f"ends at phase {phase_mix:.4f}, need {P.WALK_END_PHASE}"
    assert snapped_distance - d < stride + 1e-12, "the adjustment extended by more than one stride: too much"


def figure_walk_stride() -> float:
    from storyforge.stage import figure

    return figure.walk_stride_m(1.2)


def test_enter_ends_at_mid_stance_but_exit_does_not():
    """`enter_*` has its phase adjusted; `exit_*` does not: its last pose is OUTSIDE the frame, nobody sees it.

    Bug of 2026-09-26: the walk-in ended at an arbitrary phase (co-be: 1.4349 cycles), so the last pose was in
    mid-stride; blending into `idle` (legs together) DRAGGED the grounded foot: measured, the root stopped dead
    at t = 1.64 s but `foot_r` kept sliding on the floor until t = 2.04 s, covering 0.21 m.
    """
    stride = figure_walk_stride()
    entry, _ = P.char_path("enter_left", "left", "mid", 18.7, CAM, SCFG,
                         P.WALK_SPEED_MPS, P.WALK_RAMP_S, None, stride_m=stride)
    d_enter = abs(entry[-1].xy[0] - entry[0].xy[0])
    assert abs((d_enter / stride) % 1.0 - P.WALK_END_PHASE) < 1e-9

    out, _ = P.char_path("exit_right", "left", "mid", 18.7, CAM, SCFG,
                        P.WALK_SPEED_MPS, P.WALK_RAMP_S, None, stride_m=stride)
    unadjusted_path, _ = P.char_path("exit_right", "left", "mid", 18.7, CAM, SCFG,
                                P.WALK_SPEED_MPS, P.WALK_RAMP_S, None)
    assert out[0].xy == unadjusted_path[0].xy and out[-1].xy == unadjusted_path[-1].xy


def test_not_enough_duration_keeps_the_old_walk_distance():
    """A scene too short for the extended distance → keep the old distance, do NOT raise `ValueError`.

    Better one slightly sliding transition than blocking the whole scene over an adjustment that only makes the stop look nicer.
    """
    stride = figure_walk_stride()
    # `vlen` is DERIVED FROM THE GEOMETRY, not typed by hand: it must be enough for the original distance but not
    # the extended one. A fixed number here rots silently when `columns`/`depth_m` in config/stage.yaml change:
    # a narrower FOV shortens the walk-in, until the old `vlen` covers EVEN the extended distance and the test
    # no longer measures what it was written to measure (happened when depth_m shrank 4.60 → 3.20 on 2026-09-27).
    Y = SCFG.depth_m["mid"]
    d_base = abs(P.column_x(SCFG, "left", Y) - P._edge_x(CAM, Y, P.ENTER["enter_left"]))
    d_extended = P._snap_walk_distance(d_base, stride)
    t_base = P.segment_time(d_base, P.WALK_SPEED_MPS, P.WALK_RAMP_S)[0]
    t_extended = P.segment_time(d_extended, P.WALK_SPEED_MPS, P.WALK_RAMP_S)[0]
    assert t_base < t_extended, "the extended distance must be longer than the original, or this test is meaningless"
    vlen = (t_base + t_extended) / 2.0

    snapped, _ = P.char_path("enter_left", "left", "mid", vlen, CAM, SCFG,
                          P.WALK_SPEED_MPS, P.WALK_RAMP_S, None, stride_m=stride)
    plain, _ = P.char_path("enter_left", "left", "mid", vlen, CAM, SCFG,
                           P.WALK_SPEED_MPS, P.WALK_RAMP_S, None)
    assert snapped[0].xy == plain[0].xy


def test_gesture_threshold_derives_from_blend_not_a_constant():
    """The threshold must follow `blend_s`: a gesture needs to blend IN, HOLD, then blend OUT.

    A longer blend needs a longer window to leave room for holding the pose: a fixed constant cannot
    express that.
    """
    assert P.min_gesture_s(0.1) == pytest.approx(0.7)
    assert P.min_gesture_s(0.3) == pytest.approx(1.1)
    assert P.min_gesture_s(0.3) > P.min_gesture_s(0.1)
    # the HOLD part is always exactly MIN_GESTURE_HOLD_S, whatever the blend
    for b in (0.05, 0.1, 0.3):
        assert P.min_gesture_s(b) - 2 * b == pytest.approx(P.MIN_GESTURE_HOLD_S)


def test_real_children_line_lengths_all_get_gestures():
    """The threshold must be BELOW real line lengths, or nobody in the whole episode changes arm pose.

    Measured on `examples/stage3d-placeholder.json` (mouth cues grouped into lines at silences > 0.3 s):
    8 lines, 0.75–1.92 s long, median 1.20 s. The old threshold of 1.5 s was ABOVE the median, so it rejected
    5/8 lines and two of the three characters entirely: exactly the "hands stuck in one pose" complaint that
    started the 3D rewrite. `blend_s` = 0.1 is the value real plans use.
    """
    real_line_lengths = [0.75, 0.99, 1.06, 1.20, 1.20, 1.56, 1.65, 1.92]
    threshold = P.min_gesture_s(0.1)
    rejected_lengths = [d for d in real_line_lengths if d < threshold]
    assert not rejected_lengths, f"threshold {threshold:.2f}s still rejects lines {rejected_lengths}"


def test_too_short_window_is_still_rejected():
    """Lowering the threshold must NOT let in jerky gestures: a window shorter than the hold is still rejected."""
    short_duration = P.MIN_GESTURE_HOLD_S / 2
    talk = [TalkWindow(2.0, 2.0 + short_duration, 0)]
    track = P.clip_track("co-be", "standing", talk, 0.0, 8.0, 0.1, GEST)
    assert not [c for c in track if c.name in GEST]


# ---------------------------------------------------------------- characters inside the frame (D-057)


def test_undeclared_half_width_keeps_the_column():
    """The stand-in figure (half_width None) keeps exactly the calibrated column from D-048."""
    Y = SCFG.depth_m["mid"]
    assert P.x_in_frame(-0.9, CAM, Y, None) == -0.9


def test_wide_character_is_pulled_inside_the_frame():
    """Original bug: co-be (Kenney, half-width 0.637 m) in the `left` column had nearly half its face cut by the frame edge."""
    Y = SCFG.depth_m["mid"]
    edge_line = abs(P._edge_x(CAM, Y, -1) + P.OFF_STAGE_M)
    x = P.x_in_frame(P.column_x(SCFG, "left", Y), CAM, Y, 0.637)
    assert abs(x) + 0.637 <= edge_line - P.FRAME_MARGIN_M + 1e-9
    assert x < 0  # still on the left, just moved inwards


def test_character_with_enough_room_is_not_moved():
    Y = SCFG.depth_m["mid"]
    assert P.x_in_frame(0.0, CAM, Y, 0.637) == 0.0


def test_frame_narrower_than_character_centres_it():
    Y = SCFG.depth_m["mid"]
    assert P.x_in_frame(-0.9, CAM, Y, 99.0) == 0.0


def test_char_path_applies_clamp_to_rest_position():
    Y = SCFG.depth_m["mid"]
    path, _ = P.char_path(None, "left", "mid", 8.0, CAM, SCFG, 1.1, 0.3, half_width_m=0.637)
    assert path[0].xy[0] == P.x_in_frame(P.column_x(SCFG, "left", Y), CAM, Y, 0.637)


def test_clamps_to_visible_area_not_canvas_edge():
    """Canvas = frame × 1.2 and push_in zooms to 1.15: clamping to the canvas edge would still cut the character."""
    Y = SCFG.depth_m["mid"]
    canvas = P.x_in_frame(-0.9, CAM, Y, 0.531)
    seen_value = P.x_in_frame(-0.9, CAM, Y, 0.531, 1 / (1.2 * 1.15))
    assert abs(seen_value) < abs(canvas)
    visible_edge = abs(P._edge_x(CAM, Y, -1) + P.OFF_STAGE_M) / (1.2 * 1.15)
    assert abs(seen_value) + 0.531 <= visible_edge - P.FRAME_MARGIN_M + 1e-9


# ---------------------------------------------------------------- feet inside the floor region (D-066)


def _camera_for(ground):
    from storyforge.stage.geometry import solve_camera

    return solve_camera(ground, (1296, 2304), SCFG)


def test_stub_background_keeps_camera_height():
    """The stub background (Ground.default), on which every tier A/B measurement is built, must not change."""
    from storyforge.animate.ground import Ground

    g = Ground.default()
    cam = _camera_for(g)
    assert P.camera_height_for_floor(cam, g, SCFG.depth_m["mid"], 2304, 1) == cam.height_m


def test_high_horizon_background_raises_camera_just_past_far_edge():
    """A REAL tier C case, scene 1: horizon 0.199, floor 0.425–1.0 → at 1.55 m the feet are 13% into the floor region (floating)."""
    from storyforge.animate.ground import Ground
    from storyforge.stage.geometry import project

    g = Ground(0.199, [(0.0, 1.0), (1.0, 1.0), (1.0, 0.425), (0.0, 0.425)], [])
    cam = _camera_for(g)
    h = P.camera_height_for_floor(cam, g, SCFG.depth_m["mid"], 2304, 1)
    assert P.GOOD_CAMERA_HEIGHT_M[0] <= h <= P.GOOD_CAMERA_HEIGHT_M[1] and h > cam.height_m
    y = project(cam.__class__(cam.focal_px, cam.cx, cam.cy, cam.pitch_rad, h, cam.output), 0.0, SCFG.depth_m["mid"])[1] / 2304
    frac = (y - 0.425) / (1.0 - 0.425)
    assert frac == pytest.approx(P.FEET_IN_FLOOR_BAND[0], abs=0.01)


def test_camera_needing_too_much_height_is_clamped_to_eye_level():
    from storyforge.animate.ground import Ground

    g = Ground(0.05, [(0.0, 1.0), (1.0, 1.0), (1.0, 0.06), (0.0, 0.06)], [])  # floor spans nearly the whole frame
    cam = _camera_for(g)
    h = P.camera_height_for_floor(cam, g, SCFG.depth_m["mid"], 2304, 1)
    assert h <= P.GOOD_CAMERA_HEIGHT_M[1]
