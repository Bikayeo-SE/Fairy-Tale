"""Compare the measurements of `blender/measure_stage.py` with the acceptance thresholds (spec §6.4).

Pure Python, separate from Blender, so tests run on any machine. A missing measurement key counts as a
VIOLATION, not a "pass": a broken measuring tool reporting a pass is exactly the kind of bug that let a broken
render through last time (characters not walking, arms in a single pose, lip-sync detached from the face),
cleanly through four rounds of fixes without anyone noticing, because a green test suite does not tell us what
the video looks like.
"""

from __future__ import annotations

# (key, description, threshold, True = must be GREATER THAN OR EQUAL to the threshold, False = must be LESS than the threshold)
THRESHOLDS: tuple[tuple[str, str, float, bool], ...] = (
    ("foot_slide_px", "stance foot slide", 2.0, False),
    ("stride_ratio", "stride / height", 0.35, True),
    # 0.015 is a MEASURED number, not hand-typed: see `WRIST_CALIB` just below.
    ("wrist_std_ratio", "wrist standard deviation / height", 0.015, True),
    # 0.8 is MEASURED, see `WALK_TRACK_CALIB` below. None of the three metrics above sees a character marching on
    # the spot then teleporting (D-058); this one measures whether the root FOLLOWS the planned path during `walk`.
    ("walk_track_ratio", "deviation from planned path / height", 0.8, False),
)

# Calibration data for `walk_track_ratio` (D-059), measured 2026-09-29 with `blender/walk_path.py`:
#
#   CORRECT (really walks) → must PASS                   REAL BUG → must FAIL
#     tier B scene 2 `co-be` mesh, piston legs    0.1959    tier B scene 2 `co-be` pendulum legs  2.4499
#     tier B scene 2 `soi` mannequin              0.2587    (marches on the spot ~50 frames then jumps 0.27 m,
#     placeholder scene 2 `co-be`/`soi`           0.2587     exactly the state that was rendered in D-057)
#     every character without `walk`              0.0000
#
# Threshold = GEOMETRIC mean of the two boundary cases (0.2587 and 2.4499) = 0.796 → 0.8; safety margin ~3.1× on
# each side. The ~0.2–0.26 deviation of the CORRECT cases is almost entirely at the off-frame STARTING point:
# `pin_stance_foot` pushes the difference between the distance the foot geometry covers and the planned distance
# there (see that function's docstring).
#
# Known LIMIT: a stride about 30% off the plan still only gives ~0.6 × distance / height, which passes. That is
# deliberate: that deviation is pushed off frame where nobody sees it; the metric targets "not moving forward".
WALK_TRACK_CALIB: dict[str, float] = {
    "tierB_scene2_co-be_piston": 0.1959,
    "tierB_scene2_soi_mannequin": 0.2587,
    "placeholder_scene2_co-be": 0.2587,
    "placeholder_scene2_soi": 0.2587,
    "tierB_scene2_co-be_pendulum_marching_on_the_spot": 2.4499,
}

# Calibration data for `wrist_std_ratio`, measured 2026-09-27 on all three scenes of
# `examples/stage3d-placeholder.json` after fixing the measurement (local frame + both wrists):
#
#   NO gesture → must FAIL                            HAS gesture → must PASS
#     scene 1 `co-be` motionless             0.0000     scene 2 `co-be` 2 gestures  0.0234
#     scene 2 `co-be` gestures removed       0.0094     scene 3 `co-be` 1 gesture   0.0265
#     (walking + turning, no gestures)                  scene 3 `ba`    1 gesture   0.0279
#                                                       scene 2 `soi`   3 gestures  0.0320
#
# Threshold = GEOMETRIC mean of the two boundary cases (0.0094 and 0.0234) = 0.0148 → 0.015. The safety margin is
# symmetric: 1.60× above the worst no-gesture case, 1.56× below the weakest has-gesture case.
#
# Why NOT keep 0.04: that number was set while the measurement still subtracted the wrist–root vector in WORLD
# space, so it inflated everything: a MOTIONLESS character with no gesture at all still read 0.0717 thanks to
# the body turn. So 0.04 was never calibrated on a real measurement.
#
# Known LIMIT: this is a variance, so it depends on both the AMPLITUDE and the FRACTION OF TIME the gestures
# occupy in the scene. A long scene with exactly one short gesture reads low even though the arm amplitude is
# right. This calibration holds for 13–19 s scenes with 1–3 gestures; if you change `TALK_GESTURES` (amplitude)
# or change the script pacing altogether, re-measure the table above; do not tune the threshold by feel.
WRIST_CALIB: dict[str, float] = {
    "scene1_co-be_motionless": 0.0000,
    "scene2_co-be_gestures_removed": 0.0094,
    "scene2_co-be_2_gestures": 0.0234,
    "scene3_co-be_1_gesture": 0.0265,
    "scene3_ba_1_gesture": 0.0279,
    "scene2_soi_3_gestures": 0.0320,
}


def check_thresholds(data: dict) -> list[str]:
    """List of violations; empty means everything passed.

    Empty `data` (no character could be measured) is itself a violation: an empty scene and a broken measuring
    tool are equally suspicious, and there is no reason to default to "pass" when there is nothing to judge.
    """
    import math

    if not data:
        return ["no character could be measured — broken measuring tool or empty scene"]
    viol: list[str] = []
    for char, m in sorted(data.items()):
        for key, label, limit, at_least in THRESHOLDS:
            if key not in m:
                viol.append(f"{char}: measurement {key} is missing — broken measuring tool")
                continue
            try:
                v = float(m[key])
            except (ValueError, TypeError):
                viol.append(f"{char}: {key} is not a number — broken measuring tool")
                continue
            if not math.isfinite(v):
                viol.append(f"{char}: {key} = {v} (not a finite number) — broken measuring tool")
                continue
            if (v < limit) if at_least else (v >= limit):
                op = "≥" if at_least else "<"
                viol.append(f"{char}: {label} ({key}) = {v:.3f}, needs {op} {limit}")
    return viol
