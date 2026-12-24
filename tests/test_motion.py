"""motion: path + distance-driven phase, pose tweens, breath/talk/listen layers, actions, visemes."""

import math
from dataclasses import replace
from itertools import pairwise

import pytest

from storyforge.animate import motion
from storyforge.core.config import load_rig
from storyforge.ingest.script_parser import SceneChar

RCFG = load_rig()
HUM = RCFG.bodies["humanoid"]
# height_rig, feet_dy_rig, left/right ext from the pivot, then the bone geometry for FK to pin the stance foot.
# Fake rig: hip (0, 0) is the root pivot, knees ±40 px sideways and 200 px down, ankles another 200 px down — when
# standing straight the lowest limb tip is at y=400 (rig), so feet_dy_rig (alpha bbox bottom − root pivot) MUST be 400
# for the bbox to really wrap down to the feet (the earlier feet_dy_rig=350 put the "feet" 56 px below the ground).
GEOM = motion.PuppetGeom(
    height_rig=800.0, feet_dy_rig=400.0, ext_left_rig=200.0, ext_right_rig=200.0,
    root="torso", flipped=False,
    parents={"torso": None, "head": "torso", "thigh_near": "torso", "shin_near": "thigh_near",
             "thigh_far": "torso", "shin_far": "thigh_far", "upper_arm_near": "torso",
             "forearm_near": "upper_arm_near", "upper_arm_far": "torso", "forearm_far": "upper_arm_far"},
    pivots={"torso": (0.0, 0.0), "head": (0.0, -150.0), "thigh_near": (0.0, 0.0), "shin_near": (40.0, 200.0),
            "thigh_far": (0.0, 0.0), "shin_far": (-40.0, 200.0), "upper_arm_near": (30.0, -120.0),
            "forearm_near": (60.0, -20.0), "upper_arm_far": (-30.0, -120.0), "forearm_far": (-60.0, -20.0)},
    tips={"torso": (0.0, -150.0), "head": (0.0, -250.0), "thigh_near": (40.0, 200.0), "shin_near": (40.0, 400.0),
          "thigh_far": (-40.0, 200.0), "shin_far": (-40.0, 400.0), "upper_arm_near": (60.0, -20.0),
          "forearm_near": (90.0, 60.0), "upper_arm_far": (-60.0, -20.0), "forearm_far": (-90.0, 60.0)},
    # A1: leg bone chain (foot_bones + the bones between them and root) — torso_sy (breath) does not reach it.
    no_scale_bones=frozenset({"thigh_near", "shin_near", "thigh_far", "shin_far"}),
)
CW = 1296.0

# Fake rig for body "bird" (test_bird_flies...): body (0, 0) is the root pivot = body_center, the legs
# also come "from" body_center (like the humanoid thigh sharing a pivot with torso), so the feet touch the ground at
# exactly feet_dy_rig, matching the old geometry (400, 150, 100, 100) this test used before Task 4.
BIRD_GEOM = motion.PuppetGeom(
    height_rig=400.0, feet_dy_rig=150.0, ext_left_rig=100.0, ext_right_rig=100.0,
    root="body", flipped=False,
    parents={"body": None, "head": "body", "wing": "body", "tail": "body", "legs": "body"},
    pivots={"body": (0.0, 0.0), "head": (0.0, -80.0), "wing": (20.0, -40.0), "tail": (-20.0, -40.0), "legs": (0.0, 0.0)},
    tips={"body": (0.0, -80.0), "head": (0.0, -140.0), "wing": (80.0, -40.0), "tail": (-80.0, -40.0), "legs": (0.0, 150.0)},
    no_scale_bones=frozenset({"legs"}),  # A1: foot_bones = [legs], direct child of root ("body")
)

# Fake rig for body "humanoid_robe": arms/head/torso copied as-is from GEOM (same pivots), the lower body is a
# single `skirt` piece (pivot = hip = root pivot, like the humanoid thigh), then two feet as children of `skirt`.
ROBE_GEOM = motion.PuppetGeom(
    height_rig=800.0, feet_dy_rig=400.0, ext_left_rig=200.0, ext_right_rig=200.0,
    root="torso", flipped=False,
    parents={"torso": None, "head": "torso", "upper_arm_near": "torso", "forearm_near": "upper_arm_near",
             "upper_arm_far": "torso", "forearm_far": "upper_arm_far", "skirt": "torso",
             "foot_near": "skirt", "foot_far": "skirt"},
    pivots={"torso": (0.0, 0.0), "head": (0.0, -150.0), "upper_arm_near": (30.0, -120.0),
            "forearm_near": (60.0, -20.0), "upper_arm_far": (-30.0, -120.0), "forearm_far": (-60.0, -20.0),
            "skirt": (0.0, 0.0), "foot_near": (0.0, 200.0), "foot_far": (0.0, 200.0)},
    tips={"torso": (0.0, -150.0), "head": (0.0, -250.0), "upper_arm_near": (60.0, -20.0),
          "forearm_near": (90.0, 60.0), "upper_arm_far": (-60.0, -20.0), "forearm_far": (-90.0, 60.0),
          "skirt": (0.0, 200.0), "foot_near": (30.0, 400.0), "foot_far": (-30.0, 400.0)},
    # A1: foot_bones = [foot_near, foot_far], children of skirt (child of root) — all three are exempt from scale.
    no_scale_bones=frozenset({"skirt", "foot_near", "foot_far"}),
)

# Fake rig for body "quadruped" (used by the dead-window test on all four bodies, item 2 of the idle review
# 2026-09-23): the "body" bone (0, 0) is the root pivot = SHOULDER (the "shoulder" point of gems_assets.py/stubs.py),
# head/tail/four legs are all direct children of "body" (no intermediate joints). The body LIES HORIZONTAL (shoulder →
# hip along the x axis, unlike the vertical shoulder → hip axis of GEOM/ROBE_GEOM): the "body" tip is at the hip
# (−200, 0), different from the (0, 0) of the pivot — before 2026-09-23 (review round 2, item 5) these two values were
# IDENTICAL (zero-length root bone), unlike the other three fixtures. The four legs do NOT share one pivot like
# thigh_near/thigh_far of GEOM: each leg has its OWN pivot (following the four keypoints front_near_root/
# front_far_root/back_near_root/back_far_root of the real rig, not a shared "hip"), then
# reaches the ground straight down at feet_dy_rig=150 FROM that own pivot — near is offset forward/back (along
# the walking direction) from far within the same front/back pair, so the four legs/two legs of a pair are clearly
# separated instead of coinciding in both pivot AND tip as before.
QUAD_GEOM = motion.PuppetGeom(
    height_rig=400.0, feet_dy_rig=150.0, ext_left_rig=180.0, ext_right_rig=180.0,
    root="body", flipped=False,
    parents={"body": None, "head": "body", "tail": "body",
             "front_far": "body", "back_far": "body", "front_near": "body", "back_near": "body"},
    pivots={"body": (0.0, 0.0), "head": (30.0, -20.0), "tail": (-220.0, -10.0),
            "front_near": (60.0, 40.0), "front_far": (0.0, 40.0),
            "back_near": (-140.0, 40.0), "back_far": (-200.0, 40.0)},
    tips={"body": (-200.0, 0.0), "head": (140.0, -70.0), "tail": (-360.0, -80.0),
          "front_near": (60.0, 190.0), "front_far": (0.0, 190.0),
          "back_near": (-140.0, 190.0), "back_far": (-200.0, 190.0)},
    # A1: all four legs are foot_bones, direct children of root ("body").
    no_scale_bones=frozenset({"front_near", "front_far", "back_near", "back_far"}),
)


def flat_ground(x):
    return (2000.0, 900.0)  # feet_y px, height px — independent of x


def spec(**kw):
    base = {
        "char": "a", "body": "humanoid", "pose": "standing", "motion": None, "actions": [], "pos": "left", "x_rest": 388.8,
        "columns": {"left": 388.8, "center": 648.0, "right": 907.2}, "facing_left": False, "talk": [], "others_talk": [], "visemes": [], "vlen": 4.0,
    }
    base.update(kw)
    return motion.CharSpec(**base)


def test_ramp_profile_preserves_full_distance():
    """Cosine ramps at both ends: covers exactly 1 unit of distance, symmetric, monotonically increasing."""
    for r in (0.0, 0.1, 0.5):
        assert motion.ramp_profile(0.0, r) == pytest.approx(0.0)
        assert motion.ramp_profile(1.0, r) == pytest.approx(1.0)
        assert motion.ramp_profile(0.5, r) == pytest.approx(0.5)
        vals = [motion.ramp_profile(i / 50, r) for i in range(51)]
        assert all(b >= a - 1e-9 for a, b in pairwise(vals))


def test_segment_time_preserves_distance():
    """T = d/v + ra when the ramp fits; if the segment is shorter than the ramp, the ramp is only half the segment."""
    assert motion.segment_time(1000.0, 500.0, 0.3) == (pytest.approx(2.3), pytest.approx(0.3))
    assert motion.segment_time(50.0, 500.0, 0.3) == (pytest.approx(0.2), pytest.approx(0.1))
    assert motion.segment_time(0.0, 500.0, 0.3) == (0.0, 0.0)


def test_velocity_starts_and_ends_at_zero():
    """No jump to top speed within one frame: the speed difference between adjacent frames is bounded by
    2 × v_max × dt / ramp (the upper bound of the cosine ramp derivative is π/2; take 2 for slack)."""
    s = spec(pose="walking", motion="enter_left", vlen=8.0)
    frames = motion.plan_char(s, HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    dt = 1.0 / RCFG.fps
    vel = [abs(b.x - a.x) / dt for a, b in pairwise(frames)]
    vmax = max(vel)
    assert vel[0] < vmax * 0.25
    bound = 2 * vmax * dt / RCFG.move_ramp_s
    assert max(abs(b - a) for a, b in pairwise(vel)) <= bound


def test_velocity_starts_and_ends_at_zero_mid_scene():
    """The invariant of the test above applies to EVERY movement segment, not just walk_in at scene start — the task
    requires cosine ramps at both ends of EVERY segment. A walk_to_* segment starting mid-scene (from actions) goes
    through the `moves` loop branch of `_path`, unlike the `in_` branch of walk_in — it needs its own check because
    the two branches call `segment_time`/build `_Segment` independently of each other."""
    s = spec(actions=[motion.ActionAt(1.0, "walk_to_right")], vlen=4.0)
    frames = motion.plan_char(s, HUM, RCFG, GEOM, flat_ground, CW)
    dt = 1.0 / RCFG.fps
    vel = [abs(b.x - a.x) / dt for a, b in pairwise(frames)]
    vmax = max(vel)
    bound = 2 * vmax * dt / RCFG.move_ramp_s
    assert max(abs(b - a) for a, b in pairwise(vel)) <= bound


def test_eval_keys_periodic_cosine():
    keys = [(0.0, 10.0), (0.5, -10.0), (1.0, 10.0)]
    assert motion.eval_keys(keys, 0.0) == 10 and motion.eval_keys(keys, 0.5) == -10 and motion.eval_keys(keys, 1.0) == 10
    assert motion.eval_keys(keys, 0.25) == pytest.approx(0.0) and motion.eval_keys(keys, 1.25) == pytest.approx(0.0)
    assert motion.cosine(0) == 0 and motion.cosine(1) == 1 and motion.cosine(0.5) == pytest.approx(0.5)


def test_off_x_is_anchored_on_camera_window():
    """A character starts outside the edge of the CAMERA WINDOW, not outside the canvas edge: the canvas is wider
    than the frame only so the camera can pan/zoom; anchoring on the canvas would put half the walk out of view."""
    canvas_w, view_w, half_w, height = 1200.0, 1000.0, 200.0, 800.0
    off = RCFG.off_canvas_frac * height + half_w
    assert motion._off_x("left", RCFG, height, canvas_w, view_w, half_w) == pytest.approx(100.0 - off)
    assert motion._off_x("right", RCFG, height, canvas_w, view_w, half_w) == pytest.approx(1100.0 + off)


@pytest.mark.parametrize("fmt", ["horizontal", "vertical"])
@pytest.mark.parametrize("pos", ["left", "center", "right"])
def test_walk_in_reaches_at_least_92_percent_for_every_format_and_column(fmt, pos):
    """≥ 92 % of the distance of a walk_in must lie inside the camera window, measured on REAL geometry (not
    the fake GEOM/CW used by the other tests in this file) — BOTH formats, ALL THREE columns, not just one column
    of horizontal as in the previous version.

    B3 (final branch review): the previous version pinned `700.0` as the "REAL height in this column" of horizontal,
    but the real `h_near` is 777.6 px (= output[1] × layout.height.near = 1080 × 0.72, config/animate.yaml)
    — a made-up number, not measured from config. Fixed to take ALL the geometry (`layout.column_x`, `layout.height`,
    `camera.zoom_min`, `canvas_scale`) from the config itself via `layout`/`load_animate`/`load_style`. This is
    NOT "reading back the same source the code under test reads": the code under test (`_off_x`/`_path`) only receives
    precomputed px, whereas this is LAYOUT GEOMETRY (layout/camera/canvas) — an entirely different source, not
    checking itself.

    After A2 (`off_canvas_frac` 0.1 → 0.04) every format × column combination must reach ≥ 92 % (real measurement:
    the worst is vertical left/right ≈ 93.1 %, see config/rig.yaml). Enter from the SAME SIDE as the target column
    (left→from the left, right→from the right) because that is the SHORTEST distance — the worst visible ratio."""
    from storyforge.animate import layout
    from storyforge.core.config import load_animate, load_style

    acfg = load_animate()
    st = load_style().for_format(fmt)
    output = tuple(st.render.output)
    canvas_w, _ = layout.canvas_size(output, acfg.canvas_scale)
    view_w = output[0] / acfg.camera.zoom_min
    h = output[1] * acfg.layout_for(fmt).height["near"]  # near depth, humanoid height_mult=1.0
    x_rest = layout.column_x(pos, fmt, output, acfg)
    columns = {p: layout.column_x(p, fmt, output, acfg) for p in ("left", "center", "right")}
    side = "right" if pos == "right" else "left"  # same side as the target column = shortest distance (worst case)

    def ground(x: float) -> tuple[float, float]:
        return 2000.0, h

    lo, hi = (canvas_w - view_w) / 2, (canvas_w + view_w) / 2
    half_w = (GEOM.ext_left_rig + GEOM.ext_right_rig) / 2 * h / GEOM.height_rig
    s = spec(pose="walking", motion=f"enter_{side}", vlen=8.0, x_rest=x_rest, columns=columns)
    frames = motion.plan_char(s, HUM, RCFG, GEOM, ground, canvas_w, view_w)
    xs = [f.x for f in frames]
    total = sum(abs(b - a) for a, b in pairwise(xs))
    seen = sum(
        abs(b - a) for a, b in pairwise(xs)
        if (max(a, b) + half_w > lo if side == "left" else min(a, b) - half_w < hi)
    )
    assert total > 0 and seen / total >= 0.92, f"{fmt}/{pos}: only {seen / total * 100:.2f}% of the walk is visible"


def test_off_x_adds_pan_amplitude_when_camera_does_not_hold():
    """Item 1 of the final branch review: `_off_x` used to anchor on the STATIC window at zoom_min — but the camera
    `pan_left`/`pan_right` also drifts the window ±pan_frac·(CW−W)/2 around that centre (`presets._pan_x`), and the
    character layer is further shifted by the layer's own parallax (`compose.py` adds −(parallax−1)·offset(t)).
    The correct anchor is the WIDEST window the scene ever sweeps: widen by `pan_margin = pan_amp · parallax / 2`
    (see `presets.pan_amplitude_px`, `puppet_render.render_scene`).

    Real numbers (config/animate.yaml, config/style.yaml, vertical format, `pan_left`, depth `mid`) match exactly
    the case the reviewer built: drop `pan_margin` and the line art intrudes ~26.4 px into the fully panned window —
    production code (after the fix) no longer intrudes; setting `pan_margin=0` by hand (simulating the code BEFORE
    the fix) must intrude by exactly that much again.

    Mutation check: call `_off_x` with `pan_margin=0` even though the scene is panning → the assert below must go RED."""
    from storyforge.animate import layout, presets
    from storyforge.core.config import load_animate, load_style

    acfg = load_animate()
    fmt = "vertical"
    st = load_style().for_format(fmt)
    output = tuple(st.render.output)
    canvas = layout.canvas_size(output, acfg.canvas_scale)
    canvas_w, _ = canvas
    view_w = output[0] / acfg.camera.zoom_min
    h = output[1] * acfg.layout_for(fmt).height["near"]
    half_w = (GEOM.ext_left_rig + GEOM.ext_right_rig) / 2 * h / GEOM.height_rig

    amp = presets.pan_amplitude_px("pan_left", output, canvas, acfg.camera)
    assert amp > 0  # a really panning scene must have amplitude > 0, otherwise this test is meaningless
    depth = "mid"
    pan_margin = amp * acfg.parallax[depth] / 2

    xc = (canvas_w - view_w) / 2
    window_left_after_full_left_pan = xc - amp / 2  # left window edge at t = vlen (pan_left), see _pan_x

    edge_after_fix = motion._off_x("left", RCFG, h, canvas_w, view_w, half_w, pan_margin) + half_w
    assert edge_after_fix == pytest.approx(window_left_after_full_left_pan - RCFG.off_canvas_frac * h)
    assert edge_after_fix <= window_left_after_full_left_pan, "the line art edge still intrudes into the panned window despite adding pan_margin"

    edge_before_fix = motion._off_x("left", RCFG, h, canvas_w, view_w, half_w, 0.0) + half_w
    assert edge_before_fix > window_left_after_full_left_pan, "meaningless test: cannot tell with/without pan_margin apart"
    # how far it intrudes (code BEFORE the fix, STATIC anchor at xc): amp/2 (the window has drifted that much) minus the
    # off_canvas_frac·h padding already there — NOT pan_margin (pan_margin is further multiplied by parallax).
    assert edge_before_fix - window_left_after_full_left_pan == pytest.approx(amp / 2 - RCFG.off_canvas_frac * h)

    # Wiring through to plan_char: walk_out_left ends exactly at off_x with pan_margin added (measured over a long vlen
    # so the movement segment reaches its target before the scene ends — the tolerance is the distance in ONE frame,
    # both for the character (cosine ramp not quite at the target) and the window (not fully panned right at t = vlen)).
    x_rest = layout.column_x("left", fmt, output, acfg)
    columns = {p: layout.column_x(p, fmt, output, acfg) for p in ("left", "center", "right")}

    def ground(x: float) -> tuple[float, float]:
        return 2000.0, h

    s = spec(pose="walking", motion="walk_out_left", vlen=8.0, x_rest=x_rest, columns=columns)
    frames = motion.plan_char(s, HUM, RCFG, GEOM, ground, canvas_w, view_w, pan_margin)
    cyc = HUM.cycles[HUM.locomotion]
    v = cyc.stride_frac * h / cyc.cycle_s
    tol = v / RCFG.fps + amp * (1.0 / RCFG.fps) / s.vlen  # 1 frame: neither character nor window has quite reached the extreme
    assert frames[-1].x == pytest.approx(motion._off_x("left", RCFG, h, canvas_w, view_w, half_w, pan_margin), abs=tol)


def test_walk_in_invisible_part_is_off_canvas_frac_times_height():
    """The invariant `_off_x` really guarantees (not a percentage, which depends on geometry):
    the invisible distance of walk_in always equals off_canvas_frac × height — half_w and all other
    geometry cancel out algebraically (see the `_off_x` docstring). Measured as the sum of the NOT visible steps
    (line art edge + half_w not yet past the window edge); the tolerance is one frame step because of discrete sampling
    at `fps`. Extra comparison: doubling off_canvas_frac must double the invisible distance too — otherwise some
    compensating constant could match the first measurement by chance."""
    view_w = 1080.0
    lo = (CW - view_w) / 2
    h = flat_ground(0.0)[1]
    half_w = (GEOM.ext_left_rig + GEOM.ext_right_rig) / 2 * h / GEOM.height_rig
    cyc = HUM.cycles[HUM.locomotion]
    frame_step = cyc.stride_frac * h / cyc.cycle_s / RCFG.fps  # distance walked in one frame, used as the tolerance

    def invisible_dist(rcfg) -> float:
        fr = motion.plan_char(spec(pose="walking", motion="enter_left"), HUM, rcfg, GEOM, flat_ground, CW, view_w)
        xs = [f.x for f in fr]
        total = sum(abs(b - a) for a, b in pairwise(xs))
        seen = sum(abs(b - a) for a, b in pairwise(xs) if max(a, b) + half_w > lo)
        return total - seen

    inv = invisible_dist(RCFG)
    assert inv == pytest.approx(RCFG.off_canvas_frac * h, abs=frame_step)

    rcfg2 = RCFG.model_copy(update={"off_canvas_frac": RCFG.off_canvas_frac * 2})
    inv2 = invisible_dist(rcfg2)
    assert inv2 == pytest.approx(2 * inv, abs=2 * frame_step)  # double off_canvas_frac → double invisible distance


def test_resolve_at():
    ls = {0: 0.4, 1: 1.7}
    assert motion.resolve_at(1.2, ls, 4.0, 0.4) == 1.2 and motion.resolve_at("line:1", ls, 4.0, 0.4) == 1.7
    assert motion.resolve_at("end", ls, 4.0, 0.4) == pytest.approx(4.0 - 0.4 - 0.6)
    with pytest.raises(ValueError, match="line:2"):
        motion.resolve_at("line:2", ls, 4.0, 0.4)
    with pytest.raises(ValueError, match="exceeds"):
        motion.resolve_at(5.0, ls, 4.0, 0.4)


def test_stance_foot_stays_grounded_through_walk_cycle():
    """Foot pinning must cancel EXACTLY the part by which the walk cycle (thigh swinging ±25°) lifts the limb tip —
    no more, no less. Since Task 1 (docs/superpowers/specs/2026-09-23-motion-grounding-design.md §2.5): the baseline
    term uses the SAME torso_sy as the current term, so breath is NO LONGER cancelled by foot pinning — the limb tip
    is allowed to bob slightly with the breath (as before stance foot pinning existed) and that amplitude SHOWS UP in
    the measured limb tip. So one cannot compare "limb tip in this frame with that frame" (the pre-fix version) — one
    must compare the MEASURED limb tip (using `f.angles`, with the walk cycle) against a limb tip COMPUTED
    INDEPENDENTLY by the baseline formula at the SAME breath phase of that frame (using the baseline pose angles —
    here the "walking" pose never changes, so the baseline is always empty — with the SAME `f.torso_sy`, and the same
    `const_y`, unchanged because flat floor/root_dy=0/no hop). By the algebra of `plan_char`, the two MUST coincide
    exactly at every frame — a nonzero difference means the walk cycle compensation does not match what it just lifted
    (the ±25° thigh rotation lifts the foot and the character looks like it is skiing)."""
    from storyforge.animate import rig as rig_mod

    s = spec(pose="walking", motion="enter_left", vlen=6.0)
    frames = motion.plan_char(s, HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    feet = HUM.foot_bones

    def low(angles, torso_sy):
        m = rig_mod.fk_matrices(GEOM.parents, GEOM.pivots, angles, GEOM.flipped, GEOM.root, torso_sy, GEOM.no_scale_bones)
        return max(rig_mod.apply(m[b], *GEOM.tips[b])[1] for b in feet)

    feet_y, h = flat_ground(0.0)
    scale0 = h / GEOM.height_rig
    const_y = feet_y - GEOM.feet_dy_rig * scale0  # root_dy = 0 (pose "walking"), no hop/shake
    pivot = GEOM.pivots[GEOM.root][1]
    diffs = []
    for f in frames:
        actual = f.y + (low(f.angles, f.torso_sy) - pivot) * f.scale  # real limb tip, using angles WITH the walk cycle
        expected = const_y + (low({}, f.torso_sy) - pivot) * f.scale  # baseline limb tip at the same breath phase
        diffs.append(actual - expected)
    # "ABSOLUTELY coincide" means every difference is near 0, not a small spread around a nonzero constant
    # (`max − min` would miss that case). Measured: differences ~±2.3e-13 (float rounding noise),
    # so `max(abs(d))` is tighter than `max − min` at no cost.
    assert max(abs(d) for d in diffs) < 1e-6


def test_walk_root_bob_characterises_current_state_not_visually_confirmed():
    """CHARACTERISATION OF CURRENT STATE, NOT A CLAIM THAT THIS NUMBER LOOKS GOOD. `cycles.walk.keys.shin_*` does
    not bend the shin in the stance phase (stays at 0° for most of the cycle, bending only briefly around the swing
    phase), so the hip traces the arc of a "stiff leg" ~400 rig px rotating ±25° around the hip pivot — the result is
    a root bob of ~64.39 px (≈ 8.05 % of `GEOM.height_rig` = 800, NOT % of the 900 canvas height) per walk cycle,
    ~5× the removed `root_bob_frac` constant (0.015 → 13.5 px)
    (docs/superpowers/specs/2026-09-23-motion-grounding-design.md §2.5). This number IS IN the code now, measured
    directly with FK (not through `plan_char`, to avoid mixing in cosine ramps/breath/discrete sampling at fps) — it
    has NOT been confirmed by eye on a real render (this machine has no ffmpeg).

    The range 60.0 < bob < 70.0 ONLY guards the THIGH amplitude: the root bob amplitude is set by the STANCE leg
    (thigh at ≈0°, i.e. upright), which decides the `max` limb tip, and the range is quite sensitive to it — measured:
    adding ±1.5° to the thigh amplitude (±25° originally) already pushes bob out of 60–70 (e.g. +1.5° → 70.16 px).
    This range does NOT guard `shin_*`: direct measurement shows that multiplying ALL `shin_near`/`shin_far` keys by
    0 (removing the knee bend altogether) gives bob = 63.42 px, and multiplying by 2 also gives 63.42 px — both still
    inside the range, because in this cycle whenever one leg has a bent knee the other is straight (thigh ≈ 0°) and is
    the one deciding `max` (lowest limb tip), so `shin_*` has no chance to show through this `bob` measurement. The
    second assert below makes up for it by checking `_lowest_tip_y` directly at two fixed phases (0.125 and 0.625)
    where the shin is clearly bent (~17.5°) — there both ×0 and ×2 are off by ~9 px from the original measurement,
    enough for `shin_*` to turn the test red too when changed."""
    from storyforge.animate import rig as rig_mod

    cyc = HUM.cycles["walk"]
    h = flat_ground(0.0)[1]
    scale = h / GEOM.height_rig

    def low(angles):
        m = rig_mod.fk_matrices(GEOM.parents, GEOM.pivots, angles, GEOM.flipped, GEOM.root, 1.0)
        return max(rig_mod.apply(m[b], *GEOM.tips[b])[1] for b in HUM.foot_bones)

    base = low({})
    n = 1000
    ys = []
    for i in range(n):
        phase = i / n
        angles = {bone: motion.eval_keys(keys, phase) for bone, keys in cyc.keys.items()}
        ys.append(-(low(angles) - base) * scale)  # same sign as production: y -= (low − baseline_low) × scale
    bob = max(ys) - min(ys)
    assert 60.0 < bob < 70.0, f"root bob amplitude while walking = {bob:.2f} px — outside the current-state range 60-70 px, cycles.walk.keys just changed (a human must look at a real render again before updating the range)"

    # Make up for `bob` above only being sensitive to the thigh amplitude (see docstring): check the lowest limb tip
    # directly (`_lowest_tip_y`, not through the `max − min` of `bob`) at two phases where `shin_*` is clearly bent
    # (~17.5°), so that mutations of the knee bend amplitude/phase offset are caught too. `expected` was measured
    # directly with `_lowest_tip_y(GEOM, angles, 1.0, HUM.foot_bones)` with the current `cycles.walk.keys`.
    for phase, expected in ((0.125, 402.7014888873943), (0.625, 378.4085491003299)):
        angles = {bone: motion.eval_keys(keys, phase) for bone, keys in cyc.keys.items()}
        got = motion._lowest_tip_y(GEOM, angles, 1.0, HUM.foot_bones)
        assert got == pytest.approx(expected, abs=0.05), (
            f"lowest limb tip (rig) at phase {phase} = {got:.4f} px — differs from the measured {expected} px, "
            "cycles.walk.keys.shin_* just changed"
        )


def test_sitting_is_not_dragged_down_by_foot_pinning():
    """Foot pinning takes the DIFFERENCE against the baseline pose, so the root_dy of sitting BASICALLY keeps its effect.
    Since Task 1 (docs/superpowers/specs/2026-09-23-motion-grounding-design.md §2.5): the baseline term uses the SAME
    torso_sy as the current term (no longer forced to 1.0), so when `angles` is identical to `base_angles` the foot
    pinning difference cancels to exactly 0. But since Task 5, at the first frame (t=0, standing still so w_idle=1) the
    idle layer has already tilted `torso` — and `torso` is both the root and the lean_bone of humanoid, so that angle
    rotates BOTH legs around the SAME root pivot (0,0); straight legs (standing, thigh=0°) and bent legs (sitting,
    thigh=-80°) react differently to the same tilt → a small amount is left over BEYOND the pure root_dy × height
    (no longer absolutely 0 as before Task 5). Measured at t=0 (default char "a", fixed bphase): difference
    274.5787563404938 px = 270.0 px (root_dy × height) + ~4.58 px idle residual. Anchored absolutely on the measured
    number (deterministic via crc32); the upper bound for the residual comes from a physical estimate: rotating the
    ~402 px limb tip radius (measured on the standard GEOM geometry) by sway_deg=2° → ~14 px (radians × radius),
    taking 15 px as a meaningful bound — far below any big bug (e.g. a forgotten root_dy would be off by ~270 px).

    A1 (2026-09-24): re-measured after torso_sy (breath) no longer propagates down the legs — the residual now comes
    only from the idle body tilt, without breath stretching the thighs (before A1: 274.5787563404938; ~2e-3 px off)."""
    stand = motion.plan_char(spec(pose="standing", vlen=2.0), HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    sit = motion.plan_char(spec(pose="sitting", vlen=2.0), HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    dy = HUM.poses["sitting"].root_dy * flat_ground(0.0)[1]
    assert sit[0].y - stand[0].y == pytest.approx(274.57853778381946, abs=1e-6)
    assert abs(sit[0].y - stand[0].y - dy) < 15.0  # residual from the idle body tilt, not a wrong root_dy


def test_frame_has_contact_y():
    """contact_y = GROUND at the x column of that frame (Task 4: do NOT add the `dy` of the hop/shake effect — the
    ground does not bounce with the character). The old test used `flat_ground` (independent of x) and no spec had a
    "hop" motion, so removing `+ dy` in production still stayed green, guarding nothing. Guard it properly from two
    sides: (1) a SLOPED floor (depends on x) to check contact_y follows the right x column every frame; (2) a spec
    with motion="hop" to check contact_y stays put while f.y (root) bounces with the effect.

    IMPORTANT for drawing the shadow in a later task: production computes `contact_y = ground_at(x)[0]` where `x` is
    the CENTRE OF THE LINE ART (the column used to look up `ground_at`), while `f.x` is the PIVOT shifted by
    `centre_dx_rig * scale` (`f.x = x + dx − centre_dx_rig * scale`). `contact_y` follows the LINE ART CENTRE, NOT
    the pivot. With `GEOM` (ext_left_rig == ext_right_rig) the two coincide because `centre_dx_rig == 0`, so comparing
    directly with `sloped_ground(f.x)` used to slip through without guarding anything — add a side with OFF-CENTRE
    geometry (wolf-like: `ext_left_rig=100, ext_right_rig=300`) to pin the invariant: compare with `sloped_ground` at
    the line art centre recovered from `f.x + centre_dx_rig * f.scale` (not at `f.x`) — comparing wrongly at `f.x`
    was measured to be off by up to 56.25 px."""

    def sloped_ground(x):
        return (2000.0 - 0.5 * x, 900.0)  # sloped floor: the larger x, the higher the ground (feet_y)

    frames = motion.plan_char(spec(motion="walk_in_right", vlen=6.0), HUM, RCFG, GEOM, sloped_ground, CW, 1080.0)
    # centre_dx_rig == 0 in GEOM (ext_left_rig == ext_right_rig) so line art centre == pivot == f.x here.
    assert all(f.contact_y == pytest.approx(sloped_ground(f.x)[0]) for f in frames)
    assert len({round(f.x, 1) for f in frames}) > 5  # really passes through many different x columns in the scene

    # OFF-CENTRE geometry (like the wolf): centre_dx_rig = (300 − 100) / 2 = 100 ≠ 0, so f.x (pivot) is off
    # the line art centre — contact_y must follow the LINE ART CENTRE (recovered as f.x + centre_dx_rig * f.scale),
    # not f.x.
    off_centre = replace(GEOM, ext_left_rig=100.0, ext_right_rig=300.0)
    centre_dx_rig = (off_centre.ext_right_rig - off_centre.ext_left_rig) / 2
    off_frames = motion.plan_char(spec(motion="walk_in_right", vlen=6.0), HUM, RCFG, off_centre, sloped_ground, CW, 1080.0)
    for f in off_frames:
        stroke_centre_x = f.x + centre_dx_rig * f.scale
        assert f.contact_y == pytest.approx(sloped_ground(stroke_centre_x)[0])
    # If one mistakenly compares at the pivot (f.x) instead of the line art centre: clearly off, not rounding error.
    assert any(abs(f.contact_y - sloped_ground(f.x)[0]) > 10 for f in off_frames)

    hop_frames = motion.plan_char(spec(motion="hop", vlen=2.0), HUM, RCFG, GEOM, flat_ground, CW)
    assert all(f.contact_y == pytest.approx(flat_ground(f.x)[0]) for f in hop_frames)  # the ground stays still...
    assert max(f.y for f in hop_frames) - min(f.y for f in hop_frames) > 10  # ...while the root bounces


def test_standing_idle_root_barely_bobs_with_idle_sway():
    """Task 1 (docs/superpowers/specs/2026-09-23-motion-grounding-design.md §2.5): the "foot pinning" anchor uses the
    SAME torso_sy on both sides of the difference, so with a STATIC pose and `angles == base_angles` the foot pinning
    difference cancels to exactly 0 regardless of breath (breath does not change `angles`, only `torso_sy` — applied
    identically to both sides). But Task 5 adds an idle layer that ONLY adds to `angles` (not to `base_angles`, which
    is captured before idle) when standing still (w_idle=1), so `angles != base_angles` and a small residual slips
    through foot pinning — the ROOT (`f.y`) is no longer absolutely motionless as before Task 5, but it is still VERY
    small compared with the original 13.5 px peak-to-peak bug at Task 4
    (docs/superpowers/specs/2026-09-23-motion-grounding-design.md §2.5, before stance foot pinning existed). Measured
    (default char "a", deterministic via crc32): f.y at the first frame = 1549.216266517765 (close to but no longer
    exactly 1550.0 = 2000 − 400×900/800); the peak-to-peak amplitude over a full sway cycle (vlen=10s, covering 2
    cycles of 5.0s) saturates at ~1.287 px — take 2.0 px as a meaningful upper bound: clearly nonzero (no more
    pretending "absolutely motionless") but still far below the 13.5 px of the old bug.

    Idle review 2026-09-23 (item 4): the previous version pinned only `fr[0].y` and left the rest of the scene to
    `max − min < 2.0` (the SPREAD, not the values) — tripling `sway_period_s` (a completely different period) does not
    change `fr[0].y` (t=0 does not depend on the period, only on `bphase`) and the spread over the same 4 s is still
    < 2.0, so the old test stayed green with a completely wrong period. Additionally pin BOTH `min(ys)` and `max(ys)`
    with real measurements at vlen=4.0 (re-measured after adding talk_env task 1 — unchanged because spec() has no
    `talk`).

    A1 (2026-09-24): re-measured AFTER `rig.fk_matrices` stopped torso_sy (breath) from propagating down the legs
    (`no_scale_bones`) — the residual here now comes ONLY from idle sway ROTATING `torso` (root), with no leg
    stretching from breath mixed in (before A1: fr[0].y = 1549.216266517765; the new number is very close, ~7e-4 px
    off — showing breath contributed very little compared with rotation, but it is now removed entirely, no longer
    "acceptable" but exactly 0 by design). Re-measured min/max: 1548.7036863412193 /
    1549.9868599224344."""
    fr = motion.plan_char(spec(), HUM, RCFG, GEOM, flat_ground, CW)
    assert len(fr) == math.ceil(4.0 * RCFG.fps)
    assert all(f.x == pytest.approx(388.8) for f in fr)
    assert all(f.scale == pytest.approx(900 / 800) for f in fr)
    ys = [f.y for f in fr]
    # Pin the ABSOLUTE measured values at the first frame AND at the scene-wide min/max, not just the spread.
    assert fr[0].y == pytest.approx(1549.2169568468937, abs=1e-6)
    assert min(ys) == pytest.approx(1548.7036863412193, abs=1e-6)
    assert max(ys) == pytest.approx(1549.9868599224344, abs=1e-6)
    assert max(ys) - min(ys) < 2.0  # slight bobbing from idle, far below the 13.5 px of the old Task 4 bug
    sy = [f.torso_sy for f in fr]
    assert max(sy) > 1.0 > min(sy) and all(abs(f.angles.get("thigh_near", 0)) < 1e-9 for f in fr)
    assert {k for f in fr for k in f.angles} <= {"head", "torso", "upper_arm_near", "upper_arm_far"}  # breath + idle


@pytest.mark.parametrize("body_name, geom", [
    ("humanoid", GEOM),
    ("humanoid_robe", ROBE_GEOM),
    ("quadruped", QUAD_GEOM),
    ("bird", BIRD_GEOM),
])
def test_idle_never_leaves_character_motionless(body_name, geom):
    """A 12 s scene without movement: there must be no 1 s window in which all limb angles are 0, on ALL FOUR
    bodies — not only humanoid. Before 2026-09-23, a character stood like a statue for 8.9 s out of 12 s.

    Idle review 2026-09-23: the first version ran this test only for humanoid and so missed a gap —
    `bird.idle` had no `arm_bones` (the plan assumed `flap` took care of the wings), but `flap` only runs when
    `env > 0` (flying); a PERCHED bird (`env = 0`, this scene) was absolutely motionless in 275/275 1 s windows.
    Parametrised over all four fake `PuppetGeom` (`GEOM`/`ROBE_GEOM`/`QUAD_GEOM`/`BIRD_GEOM`) so a
    body lacking its own idle (like bird before) no longer slips through."""
    body = RCFG.bodies[body_name]
    frames = motion.plan_char(spec(body=body_name, vlen=12.0), body, RCFG, geom, flat_ground, CW, 1080.0)
    limbs = [b for b in body.bones if b not in (body.root, body.head_bone)]
    n = RCFG.fps  # 1 s window
    dead = [i for i in range(len(frames) - n)
            if all(abs(frames[j].angles.get(b, 0.0)) < 1e-6 for j in range(i, i + n) for b in limbs)]
    assert not dead


def test_idle_is_off_while_walking_and_phase_shifted_between_characters():
    """env = 1 while walking means idle is 0; two chars with different names have different phases.

    Deviation from task-5-brief.md (reported in concerns): the brief picks
    `mid = walking[len(walking) // 6]` and asserts that the lean_bone (torso) angle of MID is > 0 with the comment
    "walk cycle still running". Measured: with this test suite's fixed parameters (CW=1296, view_w=1080, height=900,
    move_ramp_s=0.3, walk.stride_frac=0.45/cycle_s=0.7), the entry segment lasts exactly ~1.3298 s — and
    len(walking)//6 at vlen=8.0 lands exactly at t=1.32 s, ALMOST ON the end edge of the walk segment (env is exactly
    1.0 in that frame, in the next one env has already started to fall). This is an arithmetic coincidence between 1/6
    of the total scene length and the true walk segment length (8.0/6 ≈ 1.333 s ≈ 1.3298 s), not "mid walk"
    as the comment describes — and at that very frame torso == 0.0 (idle has not kicked in because env is still = 1.0),
    so the brief's `> 0` assert goes red even though `plan_char` matches the spec. Picked a frame that is TRULY mid walk
    (t=0.56 s, far from both edges of the ~1.33 s segment) and FIXED the assert direction to match the docstring "env =
    1 while walking means idle is 0": torso must be 0 (not > 0) while thigh_near (from the walk cycle, not
    idle) is still clearly nonzero — the invariant the function name describes."""
    walking = motion.plan_char(spec(pose="walking", motion="enter_left", vlen=8.0), HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    mid = next(f for f in walking if 0.55 < f.t < 0.65)  # well in the middle of the walk (~1.33 s), env saturated = 1
    assert abs(mid.angles.get("thigh_near", 0.0)) > 10  # walk cycle still running
    assert mid.angles.get(HUM.lean_bone, 0.0) == 0.0  # env = 1 → idle fully off, torso not tilted further
    a = motion.plan_char(spec(char="a", vlen=4.0), HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    b = motion.plan_char(spec(char="zzz", vlen=4.0), HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    assert any(abs(x.angles[HUM.head_bone] - y.angles[HUM.head_bone]) > 0.1 for x, y in zip(a, b))


def _breath_head(char: str, t: float, body=HUM) -> float:
    """INDEPENDENTLY reproduce the contribution of breath to head_bone (without calling motion.py's idle formula)
    to subtract it from f.angles["head"], isolating the part produced by idle alone. `body` defaults to
    HUM (all old tests use humanoid); pass `body=bird` when isolating the bird's idle head_turn — the breath
    of each body has its own head_deg/period_s (bird: 3°/1.8s; humanoid: 2°/3.0s), using HUM's breath
    for bird would subtract the wrong amount."""
    br = body.layers.breath
    bphase = motion._breath_phase(char)
    return br.head_deg * math.sin(2 * math.pi * (t / br.period_s + bphase))


def test_talk_damp_is_a_cosine_ramp_around_talk_window():
    """Item 1 (idle review 2026-09-23): `w_idle` must fall along a COSINE RAMP (talk_env) around the edges of the
    talk window, not as an instant step. In the middle of a long enough talk window (≥ LISTEN_EASE_S from the edge on
    both ends), talk_env is saturated = 1.0 so the idle amplitude (measured via head_bone — the cleanest channel, no
    other channel in (4)/(4b) touches head_bone mid-window except the NOD_S at sentence start) must be EXACTLY
    `talk_damp` times the amplitude when fully silent (no `talk` window at all) at the SAME time t (same breath
    phase, same phase of the three idle channels). Measured (char "a", t=1.48, mid window (0.5, 3.0)):
    idle while talking = −1.3727646809772964°, idle while silent = −3.922184802792275°, ratio =
    0.35000000000000003 = talk_damp (0.35, config/rig.yaml). Required mutation: set the damping factor
    to 1.0 (removing talk_damp) makes the measured ratio 1.0 ≠ 0.35 → the assert below must go RED."""
    tw = [motion.TalkWindow(0.5, 3.0, 0)]
    fr_talk = motion.plan_char(spec(talk=tw), HUM, RCFG, GEOM, flat_ground, CW)
    fr_silent = motion.plan_char(spec(talk=[]), HUM, RCFG, GEOM, flat_ground, CW)
    idx = min(range(len(fr_talk)), key=lambda i: abs(fr_talk[i].t - 1.5))
    t = fr_talk[idx].t
    assert 0.5 + motion.LISTEN_EASE_S < t < 3.0 - motion.LISTEN_EASE_S  # mid window, far from both ramp edges
    b = _breath_head("a", t)
    idle_talk = fr_talk[idx].angles["head"] - b
    idle_silent = fr_silent[idx].angles["head"] - b
    assert abs(idle_silent) > 1.0  # sanity: the idle channel really is nonzero while silent, not an empty check
    assert idle_talk == pytest.approx(HUM.layers.idle.talk_damp * idle_silent, rel=1e-6)


def test_talk_damp_has_no_instant_jump_at_window_edges():
    """Item 1 (review round 2, idle 2026-09-23): the previous version measured `max Δtorso` of the WHOLE layer stack —
    that quantity is dominated by the ramp of `layers.talk.gestures` itself (torso_lean_deg=3° over
    rise_s=0.3s, ≈0.63°/frame at 25 fps), NOT by the idle fade ramp (≈0.27°/frame at its steepest).
    Measured: making the idle ramp 3× steeper (`LISTEN_EASE_S / 3`) only changes the number from 0.6555 to
    0.6552 (unchanged, both < 0.7) — the old test was blind to the very thing it had to guard; conversely setting
    `talk_damp: 1.0` (valid, produces NO step at all) turned the old test RED because the talk gesture was still just
    as steep — the old test went red on something harmless.

    Fix: isolate the idle channel by running `plan_char` twice on the SAME spec with dialogue —
    once with the real idle config, once with idle amplitude 0 (`sway_deg=arm_deg=
    head_turn_deg=0`, deep `model_copy` through `layers`/`idle`) — then take the DIFFERENCE of the `torso` angle
    between the two runs at each frame. That difference is the idle contribution ALONE (the part from
    `layers.talk.gestures` is identical in both runs and cancels in the subtraction). Guard the largest jump of that
    DIFFERENCE SERIES, not of the total.

    Measured (char "a", two talk windows 0.5–1.5s and 2.0–3.0s): max Δ(idle-only torso) = 0.2687183602°
    (fixed version, cosine ramp). Three mutation/inverse checks re-measured on the DIFFERENCE SERIES (not the total):
    (a) ramp 3× steeper (`ease = min(LISTEN_EASE_S / 3, …)`): 0.7134561277° → RED (> 0.35).
    (b) ramp removed altogether, back to the instant step (`w_idle = (1.0 - env) * (talk_damp if talking else
    1.0)`, no `talk_env`): 1.2705547569° → RED (matches the ~1.25° the reviewer reported on the old total measurement).
    (c) INVERSE — `talk_damp: 1.0` (no step, only the damping turned off): 0.1005183976° → GREEN.
    The threshold 0.35° cleanly separates the fixed/inverse versions (< 0.35) from both mutations (> 0.35), close to
    the measured values."""
    tw = [motion.TalkWindow(0.5, 1.5, 0), motion.TalkWindow(2.0, 3.0, 1)]
    s = spec(talk=tw, vlen=4.0)
    fr = motion.plan_char(s, HUM, RCFG, GEOM, flat_ground, CW)
    idle_zero = HUM.layers.idle.model_copy(update={"sway_deg": 0.0, "arm_deg": 0.0, "head_turn_deg": 0.0})
    hum_no_idle = HUM.model_copy(update={"layers": HUM.layers.model_copy(update={"idle": idle_zero})})
    fr_no_idle = motion.plan_char(s, hum_no_idle, RCFG, GEOM, flat_ground, CW)
    idle_only_torso = [a.angles.get("torso", 0.0) - b.angles.get("torso", 0.0) for a, b in zip(fr, fr_no_idle)]
    max_idle_jump = max(abs(y - x) for x, y in pairwise(idle_only_torso))
    assert max_idle_jump < 0.35


def test_idle_head_turn_amplitude_is_tied_to_head_turn_deg():
    """Item 3 (idle review 2026-09-23): the reviewer doubled `head_turn_deg` and 42/42 old tests stayed green
    because the phase offset test (`test_idle_is_off_while_walking_and_phase_shifted_between_characters`) only uses the threshold
    `> 0.1`, blind to amplitude. Measure the head_bone amplitude produced by idle ALONE (breath subtracted via
    `_breath_head`) over more than one full head_turn cycle (vlen = head_turn_period_s + 1s, no
    talk/no movement): measured positive peak 3.9998753083096057°, negative peak −3.9999912270215177°,
    both close to the theoretical ceiling head_turn_deg=4.0° (the error comes from discrete 24 fps sampling —
    re-measured at D-069). Pin the exact measured values — doubling head_turn_deg would push both peaks to ~±8° and
    turn the assert below RED."""
    fr = motion.plan_char(spec(vlen=HUM.layers.idle.head_turn_period_s + 1.0), HUM, RCFG, GEOM, flat_ground, CW)
    idle_heads = [f.angles["head"] - _breath_head("a", f.t) for f in fr]
    assert max(idle_heads) == pytest.approx(3.9998753083096057, abs=1e-6)
    assert min(idle_heads) == pytest.approx(-3.9998753083096026, abs=1e-6)


def test_idle_arm_bones_opposite_phase_have_opposite_sign():
    """Item 6 (cleanup, idle review 2026-09-23): `sgn = 1.0 if j % 2 == 0 else -1.0` (motion.py ~line
    453) had no test guarding it — the mutation `sgn = 1.0` (both arms swinging the SAME way) stayed 42/42 green
    because no test compared `upper_arm_near` with `upper_arm_far`. The two bones use the SAME idle cycle/phase, only
    with opposite sign, so at every standing frame (not walking/not talking) they must be exactly opposite."""
    fr = motion.plan_char(spec(), HUM, RCFG, GEOM, flat_ground, CW)
    assert abs(fr[0].angles["upper_arm_near"]) > 0.5  # sanity: clearly nonzero, not both ~0
    for f in fr:
        assert f.angles["upper_arm_near"] == pytest.approx(-f.angles["upper_arm_far"], abs=1e-9)


def test_idle_three_channels_do_not_peak_together():
    """Original item 6 (cleanup, idle review 2026-09-23): the two phase offset constants 0.37/0.71 between the three
    idle channels (motion.py ~lines 454–455) had no test guarding them — the mutation setting both to 0.0 stayed green.
    The first test only sampled at t=0 (angle/own-amplitude ratio of the three channels), so it caught the "set to 0"
    mutation and the 0.37 → 0.71 mutation (the head_turn constant) BUT missed a mutation changing ONE constant to a
    DIFFERENT nonzero, non-coinciding value (e.g. 0.37 → 0.5): at any t (including t=0) the three ratios still differ
    by > 0.05 even though the invariant "no coinciding peaks" itself (meaning over the WHOLE SCENE, not one frame) is
    already broken.

    Review round 2 (item 4): rewritten to check over the WHOLE SCENE using the PEAK position (the time at which
    angle/own-amplitude reaches its max) of the three series instead of a single-frame snapshot — the three periods
    differ (sway_period_s=5.0, arm_period_s=6.5, head_turn_period_s=9.0), so run 3 times the longest period
    (vlen=27s) for every series to have at least one full peak, then require the three peak times to be far enough
    apart — that is the exact form of "no coinciding peaks" that the `plan_char` docstring (4b) describes.
    Measured (char "a"): sway peak t=1.72s, arm peak t=6.32s, head peak t=5.68s — apart by 4.60s / 0.64s / 3.96s
    respectively, the closest pair being arm–head (0.64s). Required mutation: changing the arm offset constant
    0.37 → 0.5 (nonzero, not the old mutation) moves the arm peak to t=5.48s — the arm–head gap shrinks to 0.20s.
    The threshold 0.3s cleanly separates the real version (0.64s > 0.3) from the mutation
    (0.20s < 0.3), close to the measurements."""
    idl = HUM.layers.idle
    vlen = 3 * max(idl.sway_period_s, idl.arm_period_s, idl.head_turn_period_s)
    fr = motion.plan_char(spec(vlen=vlen), HUM, RCFG, GEOM, flat_ground, CW)
    r_sway = [f.angles.get("torso", 0.0) / idl.sway_deg for f in fr]
    r_arm = [f.angles.get("upper_arm_near", 0.0) / idl.arm_deg for f in fr]
    r_head = [(f.angles.get("head", 0.0) - _breath_head("a", f.t)) / idl.head_turn_deg for f in fr]

    def peak_t(series: list[float]) -> float:
        return fr[max(range(len(series)), key=lambda i: series[i])].t

    t_sway, t_arm, t_head = peak_t(r_sway), peak_t(r_arm), peak_t(r_head)
    MIN_PEAK_GAP_S = 0.3
    assert abs(t_sway - t_arm) > MIN_PEAK_GAP_S
    assert abs(t_arm - t_head) > MIN_PEAK_GAP_S
    assert abs(t_sway - t_head) > MIN_PEAK_GAP_S


def test_walk_in_phase_follows_distance_and_settles():
    fr = motion.plan_char(spec(motion="walk_in_right", vlen=6.0), HUM, RCFG, GEOM, flat_ground, CW)
    xs = [f.x for f in fr]
    assert xs[0] > CW and xs[-1] == pytest.approx(388.8)  # from outside the right edge into the left column
    assert all(b <= a for a, b in pairwise(xs))  # moves steadily left, never back
    stride = HUM.cycles["walk"].stride_frac * 900
    v = stride / HUM.cycles["walk"].cycle_s
    # Since Task 3: both ends of the walk_in segment have a cosine ramp move_ramp_s long, so xs[0] → xs[1] no longer
    # reflects the peak speed (that is the point of the ramp: no jump straight to v_max). Take a pair of frames AFTER
    # the rising ramp is over (segment_time gives the real ramp length, clamped to half the segment) to check the
    # steady speed in the middle of the segment.
    d = abs(388.8 - xs[0])
    _, ramp = motion.segment_time(d, v, RCFG.move_ramp_s)
    i = math.ceil(ramp * RCFG.fps) + 1
    assert abs(xs[i] - xs[i + 1]) == pytest.approx(v / RCFG.fps, rel=0.05)  # constant speed mid segment
    # walking: thighs swing; stopped ≥ move_ramp_s: back to rest pose
    moving = [f for f in fr if f.t < 0.5]
    assert max(abs(f.angles["thigh_near"]) for f in moving) > 15
    assert abs(fr[-1].angles.get("thigh_near", 0.0)) < 1e-6
    # phase ∝ distance: the two thighs are always in antiphase
    for f in moving:
        assert f.angles["thigh_near"] == pytest.approx(-f.angles["thigh_far"], abs=1e-6)


def test_walk_out_and_walk_to_from_action():
    fr = motion.plan_char(spec(motion="walk_out_left"), HUM, RCFG, GEOM, flat_ground, CW)
    assert fr[0].x == pytest.approx(388.8) and fr[-1].x < 0
    fr = motion.plan_char(spec(actions=[motion.ActionAt(1.0, "walk_to_right")]), HUM, RCFG, GEOM, flat_ground, CW)
    assert fr[0].x == pytest.approx(388.8) and fr[-1].x == pytest.approx(907.2)
    assert all(f.x == pytest.approx(388.8) for f in fr if f.t < 1.0)


def test_pose_action_tweens_and_sitting_lowers_root():
    """`before` (standing, not yet tweening, t=0) and `after` (fully seated, tween done, t≈1.52s) are both STATIC poses
    at sampling time — no cycle (no movement), no talk — so `angles` is identical to `base_angles` at both points as far
    as cycle/talk are concerned. Since Task 1
    (docs/superpowers/specs/2026-09-23-motion-grounding-design.md §2.5), the foot pinning baseline term uses the SAME
    torso_sy, so the difference at EACH point cancels to exactly 0 against the `base_angles` OF THAT POINT. But Task 5
    adds idle (standing still so w_idle=1) into `angles` at BOTH points — they are ~1.52s apart, so they fall in two
    different sway/arm/head phases AND two different leg geometries (straight at before, bent at after) — the idle
    effects at the two points do NOT cancel each other, leaving a residual beyond root_dy × height. Measured (default
    char "a", deterministic via crc32): after.y − before.y = 264.38570141063246 = 270.0 (root_dy × 900) − 5.61 idle
    residual. Anchored absolutely on the measurement; the upper bound for the residual is 15 px (same physical estimate
    as in the sit-vs-stand test above: sway_deg=2° around a ~402 px limb tip radius ≈ 14 px).

    A1 (2026-09-24): re-measured after torso_sy (breath) no longer propagates down the legs (before A1:
    264.3877570367995; ~5e-3 px off — breath contributed very little, now removed entirely)."""
    fr = motion.plan_char(spec(actions=[motion.ActionAt(1.0, "sitting")]), HUM, RCFG, GEOM, flat_ground, CW)
    before = next(f for f in fr if f.t < 1.0)
    mid = next(f for f in fr if 1.15 < f.t < 1.25)
    after = next(f for f in fr if f.t > 1.0 + RCFG.tween_s + 0.1)
    assert before.angles.get("thigh_near", 0) == 0 and after.angles["thigh_near"] == pytest.approx(-80)
    assert -80 < mid.angles["thigh_near"] < 0
    expected = HUM.poses["sitting"].root_dy * 900
    assert after.y - before.y == pytest.approx(264.34567881021917, abs=1e-6)
    assert abs(after.y - before.y - expected) < 15.0  # residual from idle in two different phases, not a wrong root_dy


def test_talk_layer_gestures_nods_and_listen():
    """`silent` (1.7 s < t < 1.95 s) lies between two talk windows (0.5–1.5 s and 2.0–3.0 s): no
    `talk.gestures` gesture is active. Before Task 5, standing without talking the arms were completely still (< 1e-6).
    Since Task 5, idle still moves the arms slightly when not talking (w_idle=1) — the two arm bones are in opposite
    phase (`sgn = ±1`) so the mathematical maximum of the summed |angle| is 2 × arm_deg = 6.0° (arm_deg=3.0 so the
    theoretical ceiling is 6.0°, impossible to exceed because |sin| ≤ 1). Measured in the silent window: max 2.6357°.
    The former upper bound was 6.5° (2.5× the measurement) — too wide, hiding any change of arm amplitude
    (doubling arm_deg to an effective 6.0° still passed under 6.5°). Tightened to 3.0° (close to the measured
    2.6357° while still keeping a safe distance from the real `talking` branch (> 10° right above)) — the two states
    cannot be confused, and doubling arm_deg now certainly exceeds the threshold."""
    tw = [motion.TalkWindow(0.5, 1.5, 0), motion.TalkWindow(2.0, 3.0, 1)]
    fr = motion.plan_char(spec(talk=tw, others_talk=[(3.2, 3.9)]), HUM, RCFG, GEOM, flat_ground, CW)
    talking = [f for f in fr if 0.9 < f.t < 1.2]
    silent = [f for f in fr if 1.7 < f.t < 1.95]
    assert any(abs(f.angles.get("upper_arm_near", 0)) + abs(f.angles.get("upper_arm_far", 0)) > 10 for f in talking)
    assert all(abs(f.angles.get("upper_arm_near", 0)) + abs(f.angles.get("upper_arm_far", 0)) < 3.0 for f in silent)
    # nod at sentence start: head angle more negative right after 0.5 s than with breath alone
    nod = next(f for f in fr if 0.6 < f.t < 0.7)
    assert nod.angles["head"] < -1.0  # 5° nod overrides the ±2° breath
    # listening: head turns while someone else talks
    listen = next(f for f in fr if 3.5 < f.t < 3.6)
    assert listen.angles["head"] > 2.0


def test_gesture_choice_is_deterministic_and_varies_by_line():
    a = motion.plan_char(spec(talk=[motion.TalkWindow(0.5, 1.5, 0)]), HUM, RCFG, GEOM, flat_ground, CW)
    b = motion.plan_char(spec(talk=[motion.TalkWindow(0.5, 1.5, 0)]), HUM, RCFG, GEOM, flat_ground, CW)
    assert [f.angles for f in a] == [f.angles for f in b]
    picks = {motion.gesture_index("a", i, 3) for i in range(20)}
    assert len(picks) == 3 and motion.gesture_index("a", 0, 3) == motion.gesture_index("a", 0, 3)


def test_breath_phase_differs_between_characters():
    a = motion.plan_char(spec(char="a"), HUM, RCFG, GEOM, flat_ground, CW)
    b = motion.plan_char(spec(char="b"), HUM, RCFG, GEOM, flat_ground, CW)
    assert a[3].torso_sy != pytest.approx(b[3].torso_sy)


def test_visemes_half_open_windows():
    # Check the half-open boundary [start, end) precisely at the rig's real dt — no
    # tolerance, because a ±0.1 s tolerance (~2.5 frames at 25 fps) could stay green even if the window
    # is off by a whole frame or most of the middle frames are assigned wrongly.
    dt = 1.0 / load_rig().fps
    windows = [(0.5, 1.0, "B"), (1.0, 1.5, "C")]
    fr = motion.plan_char(spec(visemes=windows), HUM, RCFG, GEOM, flat_ground, CW)
    assert dt < 0.5  # sanity: more than 1 frame in each 0.5 s window

    for start, end, viseme in windows:
        in_window = [f for f in fr if start <= f.t < end]
        assert in_window, f"There must be frames in [{start}, {end})"
        wrong = [(f.t, f.viseme) for f in in_window if f.viseme != viseme]
        assert not wrong, f"Every frame t in [{start}, {end}) must carry viseme {viseme}, wrong: {wrong}"

        after = next((f for f in fr if f.t >= end), None)
        assert after is not None and after.viseme != viseme, (
            f"The first frame with t >= {end} must no longer carry viseme {viseme}, got {after}"
        )

    # Outside every window (before 0.5 or from 1.5 on) there must be no viseme
    outside = [f for f in fr if f.t < windows[0][0] or f.t >= windows[-1][1]]
    assert outside and all(f.viseme is None for f in outside), "Outside the windows no frame may carry any viseme"


def test_bird_flies_with_flying_pose_and_time_phase():
    bird = RCFG.bodies["bird"]
    fr = motion.plan_char(spec(body="bird", motion="fly_in_left", x_rest=648.0, pos="center"), bird, RCFG, BIRD_GEOM, flat_ground, CW)
    flying = [f for f in fr if f.t < 0.3]
    assert max(abs(f.angles["wing"]) for f in flying) > 20
    assert flying[0].y < fr[-1].y  # flies higher while airborne (negative root_dy)
    # the flying pose blends in gradually OVER TIME within tween_s: "legs" is only affected by fly_w
    # (not in cycles.flap.keys — not mixed with the wing beat) so it is a clean quantity to measure. Compare
    # several consecutive time points instead of pinning a specific angle: pinning an angle, as before, breaks whenever
    # off_canvas_frac/geometry changes (shorter fly-in duration) although the blending is still correct.
    # Since Task 3: the fly-in segment now has cosine ramps, so segment_time adds move_ramp_s to the duration
    # (T = d/v + ramp) — the fly-in is therefore LONGER than before (dur = d/v alone), enough time for "legs" to
    # blend FULLY within tween_s instead of being cut off midway as before. Saturated frames (within
    # 1e-6) are excluded from the "rising" run to measure the per-frame increase without rounding saturation values.
    full_legs = bird.poses["flying"].angles["legs"]
    dt = 1.0 / RCFG.fps
    ramp = full_legs * dt / RCFG.tween_s  # each frame still flying & not fully blended, legs rises by exactly this much
    rising = [fr[0]]
    for f in fr[1:]:
        legs = f.angles.get("legs", 0.0)
        if legs >= full_legs - 1e-6 or legs <= rising[-1].angles.get("legs", 0.0):
            break  # saturated, or the first rising run is over (then comes landing, the angle decreases)
        rising.append(f)
    assert len(rising) >= 3, "need several blending frames to measure a slope, not a single point"
    for prev, cur in pairwise(rising):
        assert cur.angles["legs"] - prev.angles["legs"] == pytest.approx(ramp)
    # the fly-in is long enough (Task 3) so "legs" saturates right around tween_s, no more than one frame later
    saturated = next(f for f in fr if f.angles.get("legs", 0.0) >= full_legs - 1e-6)
    assert saturated.t <= RCFG.tween_s + dt
    # take-off/landing blend gradually: no frame jumps in y by more than 15 % of the height
    assert max(abs(b.y - a.y) for a, b in pairwise(fr)) < 0.15 * 900
    # at scene end fully back to the perched pose: flight angles = 0, root back on the ground close to the baseline
    # formula — since Task 1 (docs/superpowers/specs/2026-09-23-motion-grounding-design.md §2.5), the foot pinning
    # baseline term uses the SAME torso_sy, so for a static perched pose (no cycle since stopped) the CYCLE/TALK
    # difference cancels to exactly 0. "legs" is not in bird's layers.idle.arm_bones, so it is still absolutely 0.
    # "wing" IS (task review 2026-09-23: a perched bird has env=0 so `flap` does not run — without its own idle the
    # wings were absolutely still in 275/275 windows; D-040/rig.yaml gives bird `arm_bones: [wing]`, arm_deg=2.5°,
    # small because the bird is tiny). "body" (= lean_bone) too: idle still tilts the body when standing
    # (w_idle=1), amplitude sway_deg=1.5° (bird, config/rig.yaml).
    #
    # Review round 2 (item 2): the old bounds `abs(...) < arm_deg + 1e-6` / `< sway_deg + 1e-6` took the bound
    # STRAIGHT from the very config it had to guard, so changing the amplitude changed the bound too and it never went
    # red — measured: changing `bird.idle.arm_deg` 2.5 → 5.0 and `head_turn_deg` 5.0 → 10.0 AT THE SAME TIME was still
    # 442 passed. Pin REAL MEASUREMENTS (not derived from config) with `abs=1e-6`, like every other anchor in the file.
    # "head" also has idle head_turn PLUS breath.head_deg=3 (bird) — subtract the breath part via
    # `_breath_head(..., body=bird)` (bird has its own breath.head_deg/period_s, unlike HUM) to isolate
    # the head_turn channel before pinning, since this channel had no anchor guarding it before.
    # Measured at the last frame: body 0.3586718103°, wing −1.6387285680°, idle-only head 4.9282229757°.
    last = fr[-1]
    assert abs(last.angles.get("legs", 0.0)) < 1e-9
    assert last.angles.get("wing", 0.0) == pytest.approx(-1.6417681566165432, abs=1e-6)
    assert last.angles.get("body", 0.0) == pytest.approx(0.354312412361493, abs=1e-6)
    idle_head = last.angles.get("head", 0.0) - _breath_head("a", last.t, body=bird)
    assert idle_head == pytest.approx(4.929691562296477, abs=1e-6)
    # the "legs" pivot coincides with the root pivot of "body" (both from body_center) so the idle body tilt still
    # rotates the legs around that SAME point — leaving a tiny residual against the pure baseline formula. Measured:
    # 1662.5064531218627 ≈ 1662.5 (2000 − 150×900/400) + 0.0066 px idle residual (bird sway_deg=1.5° is small).
    # A1 (2026-09-24): re-measured after torso_sy no longer propagates down to "legs" (before A1: 1662.5066952630043;
    # ~8e-5 px off — bird height_mult/scale_y are small so the breath part was already tiny, now removed entirely).
    assert last.y == pytest.approx(1662.5064531218627, abs=1e-6)


def test_bird_base_angles_captured_after_flying_blend_not_before():
    """`base_angles` (the foot pinning anchor) MUST be captured AFTER the `flying` pose has been blended in (`fly_w`),
    not before the `if is_bird:` block. Captured before, "legs" (35°, present only in `flying.angles`) would count
    as a cycle/idle angle just LIFTED against the standing baseline (straight legs, legs=0) — foot pinning would drag
    the whole flying bird down until its "feet" reach the standing anchor, although it is hovering in mid-air. 41/41
    old tests (including test_bird_flies_with_flying_pose_and_time_phase above) stayed green with this bug because
    they only check frames after LANDING (fly_w = 0, base = standing = flying = {}) — blind to exactly the flying
    part. Guard the part where `fly_w` is FULLY blended (angles["legs"] == flying.angles["legs"]): the root must be at
    the height given by `flying.root_dy`, not off by more than 1 px from foot pinning dragging it down."""
    bird = RCFG.bodies["bird"]
    fr = motion.plan_char(spec(body="bird", motion="fly_in_left", x_rest=648.0, pos="center", vlen=6.0), bird, RCFG, BIRD_GEOM, flat_ground, CW)
    full_legs = bird.poses["flying"].angles["legs"]
    flying_full = [f for f in fr if abs(f.angles.get("legs", 0.0) - full_legs) < 1e-6]
    assert len(flying_full) >= 3, "need several frames FULLY blended into flying to check foot pinning does not drag it down"
    expected_y = flat_ground(0.0)[0] - BIRD_GEOM.feet_dy_rig * flying_full[0].scale + bird.poses["flying"].root_dy * flat_ground(0.0)[1]
    assert all(abs(f.y - expected_y) < 1.0 for f in flying_full), (
        "foot pinning drags the flying bird off the flying root_dy anchor — base_angles was probably captured"
        " before the flying pose was blended in"
    )


def test_humanoid_robe_walks_by_swaying_the_skirt():
    """Long skirts have no thigh/shin bones: the `walk` cycle sways `skirt` + the two feet in antiphase (D-040).
    `plan_char` needs to know nothing about the body — it only uses `body.cycles[body.locomotion].keys`."""
    robe = RCFG.bodies["humanoid_robe"]
    fr = motion.plan_char(spec(body="humanoid_robe", motion="walk_in_right", vlen=6.0), robe, RCFG, ROBE_GEOM, flat_ground, CW)
    moving = [f for f in fr if f.t < 0.5]
    assert max(abs(f.angles["skirt"]) for f in moving) > 3
    assert max(abs(f.angles["foot_near"]) for f in moving) > 6
    for f in moving:
        assert f.angles["foot_near"] == pytest.approx(-f.angles["foot_far"], abs=1e-6)
    assert not any(k.startswith(("thigh", "shin")) for f in fr for k in f.angles)
    # talking still waves the arms like humanoid (talk layer copied as-is)
    talk = motion.plan_char(spec(body="humanoid_robe", talk=[motion.TalkWindow(0.5, 1.5, 0)]), robe, RCFG, ROBE_GEOM, flat_ground, CW)
    assert any(abs(f.angles.get("upper_arm_near", 0)) + abs(f.angles.get("upper_arm_far", 0)) > 10 for f in talk)


def test_shake_is_visible_at_rig_fps():
    fr = motion.plan_char(spec(motion="shake", talk=[motion.TalkWindow(0.5, 1.5, 0)]), HUM, RCFG, GEOM, flat_ground, CW)
    assert any(abs(f.x - 388.8) > 1 for f in fr if 0.5 <= f.t < 1.0)


def test_facing_left_for_follows_travel_then_centre():
    cols = {"left": 388.8, "center": 648.0, "right": 907.2}
    ch = SceneChar(id="a", pos="left")
    assert motion.facing_left_for(ch, "walk_in_right", 388.8, cols) is True  # entering from the right edge → look left
    assert motion.facing_left_for(ch, "fly_out_left", 388.8, cols) is True
    assert motion.facing_left_for(ch, "walk_in_left", 388.8, cols) is False
    assert motion.facing_left_for(ch, "walk_out_right", 388.8, cols) is False
    assert motion.facing_left_for(ch, "walk_to_right", 388.8, cols) is False  # target is on the right
    assert motion.facing_left_for(SceneChar(id="a", pos="right"), "walk_to_left", 907.2, cols) is True
    # no motion (or a non-moving motion): turn towards the frame centre
    assert motion.facing_left_for(ch, None, 388.8, cols) is False
    assert motion.facing_left_for(SceneChar(id="a", pos="right"), "hop", 907.2, cols) is True
    # explicit facing always wins
    assert motion.facing_left_for(SceneChar(id="a", pos="left", facing="left"), "walk_in_left", 388.8, cols) is True
    assert motion.facing_left_for(SceneChar(id="a", pos="right", facing="right"), "walk_in_right", 907.2, cols) is False


def test_legacy_motions_map_to_layers():
    fr = motion.plan_char(spec(motion="enter_left"), HUM, RCFG, GEOM, flat_ground, CW)
    assert fr[0].x < 0 and fr[-1].x == pytest.approx(388.8)
    fr = motion.plan_char(spec(motion="hop"), HUM, RCFG, GEOM, flat_ground, CW)
    ys = [f.y for f in fr]
    assert max(ys) - min(ys) > 10
    fr = motion.plan_char(spec(motion="lean"), HUM, RCFG, GEOM, flat_ground, CW)
    assert max(f.angles["torso"] for f in fr) > 2


def _world():
    """Scene 2 of gems-script (co-be pointing at line:2; soi enter_right) on a small timeline."""
    from pathlib import Path

    from storyforge.core.config import load_animate, load_style
    from storyforge.ingest.script_parser import load_script
    from storyforge.produce import assemble
    from storyforge.produce.timeline import Cue, SceneSpan, SentenceClip, Timeline

    root = Path(__file__).resolve().parents[1]
    script = load_script(root / "tests" / "fixtures" / "gems-script.json")
    style = load_style().for_format("vertical")
    cues = [Cue(1, 0, "a.", 0.5, 1.5), Cue(2, 0, "c.", 3.65, 4.65), Cue(2, 1, "d?", 5.1, 6.1, "soi"), Cue(2, 2, "e.", 6.5, 7.5, "co-be"), Cue(3, 0, "g.", 9.7, 11.7, "ba")]
    clips = [SentenceClip(c.scene_idx, c.sent_idx, c.text, c.end_s - c.start_s, Path("x.wav"), c.speaker, c.sent_idx) for c in cues]
    tl = Timeline(cues=cues, scenes=[SceneSpan(1, 0, 3.25), SceneSpan(2, 3.25, 9.3), SceneSpan(3, 9.3, 12.7)], total_s=12.7)
    plans = assemble.plan_scenes(tl, style)
    return script, style, load_animate(), tl, clips, plans


def test_scene_specs_uses_passed_rig_config_not_disk():
    """rcfg is a parameter (one source of truth with the pipeline): different tween_s → different 'end' mark."""
    script, style, acfg, tl, clips, plans = _world()
    k, sc = 1, script.scenes[1]
    sc2 = sc.model_copy(update={"chars": [sc.chars[0].model_copy(update={"actions": [sc.chars[0].actions[0].model_copy(update={"at": "end"})]})]})
    a, _ = motion.scene_specs(k, sc2, plans[k], tl.scenes[k], tl, clips, [], script, acfg, style, RCFG)
    b, _ = motion.scene_specs(k, sc2, plans[k], tl.scenes[k], tl, clips, [], script, acfg, style, RCFG.model_copy(update={"tween_s": RCFG.tween_s + 1.0}))
    assert a[0].actions[0].at == pytest.approx(plans[k].video_len_s - RCFG.tween_s - motion.END_MARGIN_S)
    assert b[0].actions[0].at == pytest.approx(a[0].actions[0].at - 1.0)
    # line:2 (co-be speaks the third sentence) → exactly the sentence start in the scene video's local time
    specs, video_start = motion.scene_specs(k, sc, plans[k], tl.scenes[k], tl, clips, [], script, acfg, style, RCFG)
    cobe = next(s for s in specs if s.char == "co-be")
    assert cobe.actions[0].at == pytest.approx(6.5 - video_start) and cobe.body == "humanoid"
    wolf = next(s for s in specs if s.char == "soi")
    assert wolf.facing_left is True and wolf.talk and wolf.body == "quadruped"


def test_x_is_visual_centre_and_puppet_is_kept_inside_canvas():
    """`x`/column is the CENTRE of the line art, not the root pivot (wolf: pivot at the shoulder → body shifted 2/3 to
    one side); and the rest centre/target column are clamped so the art does not overflow the canvas (a near wolf is
    ≈ 1.5 × as wide as tall)."""
    off = replace(GEOM, ext_left_rig=100.0, ext_right_rig=300.0)  # pivot shifted left: 100 px left, 300 px right (rig)
    s = 900 / 800
    fr = motion.plan_char(spec(), HUM, RCFG, off, flat_ground, CW)
    assert all(f.x == pytest.approx(388.8 - (300 - 100) / 2 * s) for f in fr)  # pivot = centre − offset
    # rest centre near the right edge → clamped: right art edge = canvas − margin
    fr = motion.plan_char(spec(x_rest=1200.0, pos="right"), HUM, RCFG, off, flat_ground, CW)
    assert all(f.x + 300 * s == pytest.approx(CW - motion.EDGE_MARGIN_PX) for f in fr)
    # the walk_to_right target column is clamped too; walk_in still starts outside the canvas
    cols = {"left": 388.8, "center": 648.0, "right": 1290.0}
    fr = motion.plan_char(spec(columns=cols, actions=[motion.ActionAt(0.5, "walk_to_right")], vlen=8.0), HUM, RCFG, off, flat_ground, CW)
    assert fr[-1].x + 300 * s == pytest.approx(CW - motion.EDGE_MARGIN_PX)
    fr = motion.plan_char(spec(motion="walk_in_right", vlen=6.0), HUM, RCFG, off, flat_ground, CW)
    assert fr[0].x - 100 * s == pytest.approx(CW + RCFG.off_canvas_frac * 900)  # left LINE ART edge (not the pivot) outside the canvas by exactly off_canvas_frac × h
    fr = motion.plan_char(spec(motion="walk_out_left"), HUM, RCFG, off, flat_ground, CW)
    v = HUM.cycles["walk"].stride_frac * 900 / HUM.cycles["walk"].cycle_s
    assert fr[-1].x + 300 * s == pytest.approx(-RCFG.off_canvas_frac * 900, abs=v / RCFG.fps + 1)  # right art edge outside the left canvas edge (last frame is one step before vlen)
    # centre smaller than half the width → clamped to the left edge
    fr = motion.plan_char(spec(x_rest=10.0), HUM, RCFG, off, flat_ground, CW)
    assert all(f.x - 100 * s == pytest.approx(motion.EDGE_MARGIN_PX) for f in fr)
    # view_w: clamp to the camera window at rest (1080 centred in canvas 1296 → [108, 1188]), not the whole canvas
    fr = motion.plan_char(spec(x_rest=1200.0, pos="right"), HUM, RCFG, off, flat_ground, CW, 1080.0)
    assert all(f.x + 300 * s == pytest.approx(1188 - motion.EDGE_MARGIN_PX) for f in fr)
    fr = motion.plan_char(spec(x_rest=10.0), HUM, RCFG, off, flat_ground, CW, 1080.0)
    assert all(f.x - 100 * s == pytest.approx(108 + motion.EDGE_MARGIN_PX) for f in fr)


def test_clamp_is_logged_at_info(caplog):
    import logging

    off = replace(GEOM, ext_left_rig=100.0, ext_right_rig=300.0)
    with caplog.at_level(logging.INFO, logger="storyforge.animate.motion"):
        motion.plan_char(spec(x_rest=1200.0, columns={"left": 388.8, "center": 648.0, "right": 1290.0}), HUM, RCFG, off, flat_ground, CW, 1080.0)
    msgs = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
    assert any(m.startswith("a: rest centre 1200 → ") and "clamped to camera window 1080 px, margin 16" in m for m in msgs)
    assert any(m.startswith("a: column right 1290 → ") for m in msgs) and not any("column left" in m for m in msgs)
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="storyforge.animate.motion"):
        motion.plan_char(spec(), HUM, RCFG, off, flat_ground, CW, 1080.0)  # no clamp → no log
    assert not [r for r in caplog.records if r.levelno == logging.INFO]
