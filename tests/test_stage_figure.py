"""figure: the placeholder character described as pure data — proportions, bone names, connectivity."""

import json
import math

import pytest

from storyforge.stage import figure


def test_every_bone_except_root_has_an_existing_parent():
    names = {b[0] for b in figure.BONES}
    for name, parent, _head, _tail in figure.BONES:
        if parent is None:
            assert name == "root", f"only `root` may have no parent, {name} may not"
        else:
            assert parent in names, f"bone {name} has parent {parent} which does not exist"


def test_has_every_bone_other_systems_need():
    from storyforge.stage.cast import ACCESSORY_SLOTS

    can = {"root", "head", "hand_r", "hand_l", "foot_r", "foot_l"} | set(ACCESSORY_SLOTS.values())
    assert can <= figure.BONE_NAMES


def test_every_bone_has_a_geometry_block_and_material_slot():
    for name in figure.BONE_NAMES:
        assert name in figure.PARTS, f"bone {name} has no geometry block"
        assert name in figure.MATERIAL_OF, f"bone {name} has no material slot"


def test_material_slots_are_within_archetype_slots():
    valid_names = {"skin", "hair", "garment_main", "garment_accent", "shoes"}
    assert set(figure.MATERIAL_OF.values()) <= valid_names


@pytest.mark.parametrize("h", [0.9, 1.2, 1.75])
def test_height_equals_height_m(h):
    fig = figure.build_figure(h)
    zs = [c for b in fig["bones"] for c in (b["head"][2], b["tail"][2])]
    assert max(zs) == pytest.approx(h, rel=1e-9)
    assert min(zs) == pytest.approx(0.0, abs=1e-9)


def test_feet_touch_the_ground():
    fig = figure.build_figure(1.2)
    by = {b["name"]: b for b in fig["bones"]}
    assert by["foot_r"]["tail"][2] == pytest.approx(0.0, abs=1e-9)
    assert by["foot_l"]["tail"][2] == pytest.approx(0.0, abs=1e-9)


def test_legs_are_apart_along_x_axis():
    """Legs stuck together is exactly the flaw of the old 2D rig — here they must be clearly apart."""
    fig = figure.build_figure(1.2)
    by = {b["name"]: b for b in fig["bones"]}
    assert abs(by["foot_r"]["head"][0] - by["foot_l"]["head"][0]) > 0.05


def test_scales_linearly_with_height():
    a, b = figure.build_figure(1.0), figure.build_figure(2.0)
    for ba, bb in zip(a["bones"], b["bones"]):
        for i in range(3):
            assert bb["tail"][i] == pytest.approx(ba["tail"][i] * 2.0)


def test_is_json_serialisable():
    json.dumps(figure.build_figure(1.2))  # passes if it does not raise


def test_mouth_anchor_is_on_the_head():
    fig = figure.build_figure(1.2)
    by = {b["name"]: b for b in fig["bones"]}
    mz = fig["mouth"]["center"][2]
    assert by["head"]["head"][2] < mz < by["head"]["tail"][2]
    assert fig["mouth"]["width"] > 0


def test_six_mouth_shapes_match_existing_key_set():
    from storyforge.core.config import MOUTH_SPRITE_KEYS

    assert set(figure.MOUTH_SHAPES) == set(MOUTH_SPRITE_KEYS)


def test_closed_mouth_shape_is_lowest_and_E_is_most_open():
    height = {k: v[1] for k, v in figure.MOUTH_SHAPES.items()}
    assert height["A"] == min(height.values()), "A is the closed mouth so it must be the lowest"
    assert height["E"] == max(height.values()), "E is the wide-open one so it must be the tallest"


def test_every_mouth_shape_has_positive_size():
    for k, (w, h) in figure.MOUTH_SHAPES.items():
        assert w > 0 and h > 0, f"mouth shape {k} has a non-positive size"


def test_build_mouth_scales_with_height():
    a, b = figure.build_mouth(1.0), figure.build_mouth(2.0)
    assert b["center"][2] == pytest.approx(a["center"][2] * 2.0)
    assert set(b["shapes"]) == set(figure.MOUTH_SHAPES)


def test_mouth_shape_A_is_the_rest_state_and_must_exist():
    """`config/animate.yaml viseme_map` deliberately maps Rhubarb A/X to null, and
    `storyforge/animate/lipsync.py` drops cues with a null sprite altogether — so no cue in
    `CharPlan.mouth` picks block "A". `storyforge/stage/blender/mouth.py` (not importable outside
    Blender, so not tested directly here) uses "A" as the DEFAULT mouth shape to fill exactly those
    gaps — if someone removes "A" from MOUTH_SHAPES (e.g. thinking "no cue uses it, so it is surplus"),
    the resting mouth block in Blender breaks at once. This test only keeps the invariant that "A" must
    exist; the actual per-frame show/hide behaviour has to be checked by eye in Blender (not available on
    CI/dev machines without Blender)."""
    assert "A" in figure.MOUTH_SHAPES


def test_generates_every_declared_clip():
    """CLIP_NAMES is figure.py's contract; Task 3 cross-checks it against config/cast/placeholder.yaml."""
    acts = figure.build_actions(1.2, 25)
    assert set(acts) == set(figure.CLIP_NAMES)


def test_only_real_bones_are_rotated():
    acts = figure.build_actions(1.2, 25)
    for item_name, act in acts.items():
        for k in act["keys"]:
            assert k["bone"] in figure.BONE_NAMES, f"{item_name} rotates unknown bone {k['bone']}"


def test_walk_loops_with_first_frame_equal_to_last():
    """A cycle that does not close jerks once on every loop."""
    act = figure.build_actions(1.2, 25)["walk"]
    assert act["loop"] is True
    first = {k["bone"]: k["rot_deg"] for k in act["keys"] if k["frame"] == 1}
    last = {k["bone"]: k["rot_deg"] for k in act["keys"] if k["frame"] == act["frames"]}
    assert first and first.keys() == last.keys()
    for b, start_angle in first.items():
        assert start_angle == pytest.approx(last[b], abs=1e-9), f"bone {b} does not close the cycle"


# ---------------------------------------------------------------------------
# Independent FK simulation of the walk cycle — reuses EXACTLY what measure_stage.py measures.
#
# Deliberately does NOT call figure.py's private functions (_rotate_yz, _leg_toe_y, ...): if the test called
# the very computation under test, a bug in that computation would never show (exactly why the old
# `test_stride_meets_acceptance_threshold` let the old rig through — it compared `stride_m/h`, an ENTIRELY
# DIFFERENT EXPRESSION from what measure_stage.py actually measures, see the function below). The test here
# only uses PUBLIC data (`figure.BONES` via `build_figure`, and `figure.build_actions()["walk"]["keys"]`),
# and redoes flat FK from scratch with the standard 2D rotation formula — in the Y–Z plane, the walking
# plane of the 3D rig (D-043).
# ---------------------------------------------------------------------------

def _rotate_yz(v: tuple[float, float], deg: float) -> tuple[float, float]:
    th = math.radians(deg)
    c, s = math.cos(th), math.sin(th)
    y, z = v
    return (y * c - z * s, y * s + z * c)


def _rot_deg_at(acts: dict, frame: int, bone: str) -> float:
    for k in acts["walk"]["keys"]:
        if k["frame"] == frame and k["bone"] == bone:
            return k["rot_deg"][0]
    return 0.0


def _chain_tail_positions(fig: dict, acts: dict, frame: int, chain: tuple[str, ...]) -> dict[str, tuple[float, float]]:
    """(y, z) of the TIP of each bone in `chain` (root → tip) at `frame` of the "walk" clip.

    General FK: a child bone inherits the parent's ACCUMULATED rotation (just as Blender applies pose bones),
    applied to the rest vector (tail − head) taken straight from `build_figure` — no hand-typed geometry.
    The chain's start point (`chain[0]`) does not rotate itself, it is only a fixed translation mark (the hip joint).
    """
    by = {b["name"]: b for b in fig["bones"]}
    pos = (by[chain[0]]["head"][1], by[chain[0]]["head"][2])
    cum_deg = 0.0
    out: dict[str, tuple[float, float]] = {}
    for name in chain:
        b = by[name]
        local = (b["tail"][1] - b["head"][1], b["tail"][2] - b["head"][2])
        cum_deg += _rot_deg_at(acts, frame, name)
        dy, dz = _rotate_yz(local, cum_deg)
        pos = (pos[0] + dy, pos[1] + dz)
        out[name] = pos  # TAIL position of bone `name` after rotation (shin_r → ankle, foot_r → toe)
    return out


_WALK_FPS = 25
_WALK_CHAIN_R = ("thigh_r", "shin_r", "foot_r")


def _walk_stance_and_swing_frames(n: int = _WALK_FPS) -> tuple[int, int, int, int]:
    """The four marks of `_walk_keys`: heel strike, mid-stance, toe off, mid-swing — right leg."""
    return (1, 1 + n // 4, 1 + n // 2, 1 + 3 * n // 4)


def test_stride_ratio_meets_section_6_4_threshold():
    """Simulate EXACTLY the quantity measure_stage.py computes for `stride_ratio`: the amplitude along the TRAVEL
    axis (y, see D-043) of the ANKLE (head of bone
    `bones.foot_r`, i.e. `shin_r`.tail in the FK above — see
    `config/cast/placeholder.yaml`) relative to the hip, divided by height. Spec §6.4 requires >= 0.35.

    The old test (deleted) compared `stride_m / h` with 0.35 — that is the DISTANCE THE DUMMY COVERS OVER A WHOLE
    CYCLE, very different from the one-way peak-to-peak amplitude that measure_stage.py actually computes
    (`stride_ratio`); by coincidence both exceed the threshold, so two consecutive reviews did not notice that
    the two quantities are not the same.
    """
    h = 1.2
    fig = figure.build_figure(h)
    acts = figure.build_actions(h, _WALK_FPS)
    ankle_y = [
        _chain_tail_positions(fig, acts, f, _WALK_CHAIN_R)["shin_r"][0]
        for f in _walk_stance_and_swing_frames()
    ]
    stride_ratio = (max(ankle_y) - min(ankle_y)) / h
    assert stride_ratio >= 0.35


def test_foot_does_not_slide_in_stance():
    """Simulate `foot_slide_px`: during the right leg's STANCE PHASE (first three marks — FLAT foot, see
    `figure._walk_leg_schedule`), the ankle must stay nearly still in world space while the root translates
    uniformly by exactly the `stride_m` that `walk_stride_m()` returns — this is the "match root speed to
    step pace" mechanism described in the `walk_stride_m` docstring. A `stride_m` with the wrong radius (the
    previous version used thigh length alone instead of thigh + shin, off by 2.08×) makes the root move
    faster/slower than the real feet, showing up here as a large slide — the magnitude of `foot_slide_px`
    ≈ 67 px that the previous review measured.
    """
    h = 1.2
    fig = figure.build_figure(h)
    acts = figure.build_actions(h, _WALK_FPS)
    stride_m = acts["walk"]["stride_m"]
    stance_frames = _walk_stance_and_swing_frames()[:3]  # heel strike → mid-stance → toe off
    world_ankle_y = []
    for idx, f in enumerate(stance_frames):
        ankle_rel_y = _chain_tail_positions(fig, acts, f, _WALK_CHAIN_R)["shin_r"][0]
        # The root moves UNIFORMLY FORWARD, i.e. −y (D-043): each 1/4 cycle translates a further stride_m / 4.
        root_y = -stride_m * idx / 4.0
        world_ankle_y.append(root_y + ankle_rel_y)
    slide_m = max(world_ankle_y) - min(world_ankle_y)

    # Convert metres → pixels at RELEASE resolution with exactly measure_stage.py's `_px_per_m_at_depth` formula,
    # using the stage's real camera parameters (config/stage.yaml: focal_mm/sensor_mm/camera_height_m,
    # depth_m.mid) and an illustrative pitch angle (the real pitch comes from each scene's horizon, it is not
    # a constant) — the slide measured here is an order of magnitude below the threshold, so the conclusion does
    # not change even if the real pitch differs by a few degrees from the illustrative figure used here.
    focal_px = 40.0 / 36.0 * 1080  # focal_mm / sensor_mm * release_width
    pitch_rad = math.radians(15.0)
    depth_y, camera_height_m = 3.20, 1.55  # depth_m.mid, camera_height_m — config/stage.yaml
    fwd = depth_y * math.cos(pitch_rad) + camera_height_m * math.sin(pitch_rad)
    slide_px = slide_m * (focal_px / fwd)
    assert slide_px < 2.0


def test_ankle_rises_enough_not_to_break_stance_detection():
    """`measure_stage.py` counts a frame as "in stance" if the ankle is no more than 0.020 m above the lowest
    point observed. A stiff stick leg (no knee) keeps the ankle at almost the same height all cycle, so that
    threshold swallows the SWINGING frames too — counting the airborne foot as "in stance" and destroying the
    meaning of the measurement (the previous review measured 0.030 m, SMALLER THAN the 0.020 m tolerance).
    Require the ankle height to change far more than that tolerance over the cycle — thanks to the knee bending
    during the swing (`WALK_KNEE_SWING_DEG`, see `figure._walk_leg_schedule`).
    """
    h = 1.2
    fig = figure.build_figure(h)
    acts = figure.build_actions(h, _WALK_FPS)
    ankle_z = [
        _chain_tail_positions(fig, acts, f, _WALK_CHAIN_R)["shin_r"][1]
        for f in _walk_stance_and_swing_frames()
    ]
    travel = max(ankle_z) - min(ankle_z)
    assert travel > 3 * 0.020, "the range must be clearly larger than measure_stage's 0.020 m 'standing still' tolerance"


def test_stride_matches_simulated_distance_per_cycle():
    """`stride_m` must equal exactly the distance the toe (tail of bone `foot_r`) travels from the heel strike
    mark to the toe off mark (one step, see `walk_stride_m`), doubled for the two steps of a cycle — re-simulated
    with the independent FK above, without calling private functions, so the formula can never drift from the
    real geometry without a test complaining.
    """
    h = 1.2
    fig = figure.build_figure(h)
    acts = figure.build_actions(h, _WALK_FPS)
    frames = _walk_stance_and_swing_frames()
    toe_heel_strike = _chain_tail_positions(fig, acts, frames[0], _WALK_CHAIN_R)["foot_r"][0]
    toe_toe_off = _chain_tail_positions(fig, acts, frames[2], _WALK_CHAIN_R)["foot_r"][0]
    step_m = abs(toe_heel_strike - toe_toe_off)
    assert acts["walk"]["stride_m"] == pytest.approx(2.0 * step_m, rel=1e-6)


def test_stride_scales_with_height():
    a = figure.build_actions(1.0, 25)["walk"]["stride_m"]
    b = figure.build_actions(2.0, 25)["walk"]["stride_m"]
    assert b == pytest.approx(a * 2.0)


def test_four_talk_gestures_differ_from_each_other():
    """Spec §6.4 requires >= 4 distinct gesture clips; if they are identical you count 4 but see one."""
    acts = figure.build_actions(1.2, 25)
    signatures = [tuple(sorted((k["bone"], tuple(k["rot_deg"])) for k in acts[n]["keys"]))
              for n in ("talk_a", "talk_b", "talk_c", "talk_d")]
    assert len(set(signatures)) == 4


def test_action_is_json_serialisable():
    json.dumps(figure.build_actions(1.2, 25))


def test_every_action_has_at_least_one_keyframe():
    """Every action must have at least one keyframe. figure_builder.py rejects an empty action with
    SystemExit, which blocks the whole placeholder path (bug of 2026-09-25: idle = {} produced an action
    with no fcurves and locked up the placeholder). This test catches any static pose with empty angles."""
    acts = figure.build_actions(1.2, 25)
    for name, act in acts.items():
        assert len(act["keys"]) > 0, f"action '{name}' has no keyframes — figure_builder will reject it"


def test_every_action_keys_every_bone_at_every_mark():
    """Every action must key EVERY bone at EVERY frame mark — D-044.

    An NLA strip in REPLACE mode only overwrites the CHANNELS the action has, so an action missing a bone lets
    that bone fall through to the track below, where the PREVIOUS strip still HOLD_FORWARDs its last pose.
    Measured on the Step 0-bis render: `idle` keyed only `root`, so `soi` kept `upper_arm_r/l = −30°` and
    `torso = −5°` from `talk_d` for the rest of the scene — the character never had a single frame in a true
    rest pose after finishing its walk. No error is raised: the action is valid, the strip is valid, only the
    pose is not fully defined.

    Check every MARK, not just every action: an action that keys all bones at frame 1 but misses some at frame 2
    still leaks in exactly this way for the second half of the strip.
    """
    acts = figure.build_actions(1.2, _WALK_FPS)
    missing_items = {}
    for item_name, act in acts.items():
        bones_by_frame: dict[int, set[str]] = {}
        for k in act["keys"]:
            bones_by_frame.setdefault(k["frame"], set()).add(k["bone"])
        for time_marks, bones in sorted(bones_by_frame.items()):
            if bones != set(figure.BONE_NAMES):
                missing_items[f"{item_name}@{time_marks}"] = sorted(set(figure.BONE_NAMES) - bones)
    assert not missing_items, f"actions missing bones: {missing_items}"


def test_idle_is_a_true_rest_pose_with_every_bone_at_zero():
    """`idle` must be a true REST pose: every bone at 0°, not only `root`.

    This is the concrete case where the bug above showed most clearly — `idle` is the base clip covering most of
    every scene, so any bone it misses keeps the previous clip's pose for almost the whole scene.
    """
    keys = figure.build_actions(1.2, _WALK_FPS)["idle"]["keys"]
    nonzero_keys = [k for k in keys if any(abs(v) > 1e-9 for v in k["rot_deg"])]
    assert not nonzero_keys, f"idle has bones not at 0°: {nonzero_keys}"
    assert {k["bone"] for k in keys} == set(figure.BONE_NAMES)
