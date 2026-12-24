"""Splitting ground-contact runs (storyforge/stage/blender/stance.py) — runs outside Blender."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "storyforge" / "stage" / "blender"))
import stance


def _max_slide(runs):
    """Largest slide on the X axis within one run — exactly the quantity measure_stage takes."""
    return max((max(p[0] for p in r) - min(p[0] for p in r) for r in runs if len(r) > 1), default=0.0)


def _on_floor(xs, z=0.0):
    return [(x, 0.0, z) for x in xs]


def test_real_slide_in_stance_is_still_caught():
    """HARD BLOCK: tightening the detection must NOT blind the measurement.

    Every rule in `contact_stints` is derived from geometry/pose, not from the quantity being measured —
    deliberately so. A condition like "small horizontal speed" would drop exactly the hard frames, but it
    would also drop a stance foot that SLIDES FAST, so the metric would be blind to the very thing it
    exists to catch. Measured on the Step 0-bis render: with `pin_stance_foot` off the metric reports
    17.07 px, with it on 1.45 px — still a 12x difference, so it remains sensitive.
    """
    feet = _on_floor([0.0, 0.1, 0.2, 0.3, 0.4, 0.5])
    runs = stance.contact_stints(feet, [0.0] * 6)
    assert _max_slide(runs) == pytest.approx(0.4), "real slide was swallowed"


def test_landing_frame_is_dropped():
    """The FIRST frame of each run is a landing frame, not a stance frame.

    Measured on the Step 0-bis render, right ankle of `co-be`: frames 20→23 fly from x = −2.584 to
    −2.201, then from frame 24 it stands still at −2.11 (8 mm jitter). The step 23→24 alone is 0.089 m —
    exactly the entire residual `foot_slide_px` at the time.
    """
    feet = _on_floor([0.0, 0.0, 0.0], z=0.5) + _on_floor([1.0, 1.008, 1.006, 1.007])
    runs = stance.contact_stints(feet, [0.0] * 7)
    assert _max_slide(runs) == pytest.approx(0.002), "the landing frame is still counted"


def test_foot_is_not_stance_when_other_foot_is_lower():
    """The weight-bearing foot is the LOWER one — the same rule `build_scene.pin_stance_foot` uses."""
    feet = _on_floor([0.0, 0.2, 0.4, 0.6])
    other_foot = [(0.0, 0.0, -0.10)] * 4          # the other foot is clearly lower throughout
    assert _max_slide(stance.contact_stints(feet, [0.0] * 4, other_foot)) == 0.0
    # same data with the other foot up high → now this is the stance foot, the slide must show
    upper_part = [(0.0, 0.0, 0.30)] * 4
    assert _max_slide(stance.contact_stints(feet, [0.0] * 4, upper_part)) == pytest.approx(0.4)


def test_turning_on_the_spot_does_not_count_as_sliding():
    """Turning on the spot sweeps the foot in world space, but it is NOT the foot sliding on the floor.

    The foot sits 0.169 m off the turn axis on the mannequin, so a 90° turn sweeps it up to 0.24 m even
    though the root stays still — measured on the Step 0-bis render: the root stays at x = −1.300 while
    `foot_r` drifts 0.21 m throughout the turn to face the camera (D-045).
    """
    feet = _on_floor([0.0, 0.07, 0.14, 0.21, 0.28])
    assert _max_slide(stance.contact_stints(feet, [0.0, 0.4, 0.8, 1.2, 1.6])) == 0.0
    # same foot data, facing held still → a real slide, must show (minus the landing frame)
    assert _max_slide(stance.contact_stints(feet, [0.0] * 5)) == pytest.approx(0.21)


def test_run_is_split_when_foot_leaves_floor():
    """A foot that leaves the floor and lands at a very different X must be TWO runs, not merged into one big slide."""
    feet = _on_floor([0.0, 0.0, 0.0]) + _on_floor([0.5], z=0.30) + _on_floor([1.0, 1.0, 1.0])
    runs = stance.contact_stints(feet, [0.0] * 7)
    assert len(runs) == 2
    assert _max_slide(runs) == 0.0


def test_turn_threshold_does_not_cut_on_floating_point_error():
    """A still facing that is off by a few millionths of a radian must NOT be treated as turning."""
    feet = _on_floor([0.0, 0.04, 0.09])
    yaws = [1.5708, 1.5708 + 1e-7, 1.5708 - 2e-7]
    assert _max_slide(stance.contact_stints(feet, yaws)) == pytest.approx(0.05)


def test_empty_input_returns_empty():
    assert stance.contact_stints([], []) == []


# --- stride_and_step: stride from an IN-PLACE walk clip ------------------------------------------------

def test_stride_is_twice_the_largest_separation():
    """A full cycle has two steps, so stride = 2 × step length."""
    a = [(0, +0.10, 0), (0, 0.0, 0), (0, -0.10, 0), (0, 0.0, 0)]
    b = [(0, -0.10, 0), (0, 0.0, 0), (0, +0.10, 0), (0, 0.0, 0)]
    wrong_feet, step_size = stance.stride_and_step(a, b)
    assert step_size == pytest.approx(0.20)
    assert wrong_feet == pytest.approx(0.40)


def test_stride_does_not_depend_on_foot_lift_height():
    """This is the difference from `contact_stints`: however high a foot lifts, the separation is unchanged.

    Kenney's `walk` clip lifts the foot 0.17 m on a leg 0.176 m long, so every measurement based on
    "floor contact" is blind. The separation between the two feet is not.
    """
    a = [(0, +0.10, 0.00), (0, -0.10, 0.90)]
    b = [(0, -0.10, 0.90), (0, +0.10, 0.00)]
    assert stance.stride_and_step(a, b)[0] == pytest.approx(0.40)


def test_stride_axis_can_be_changed():
    a = [(+0.3, 0, 0)]
    b = [(-0.3, 0, 0)]
    assert stance.stride_and_step(a, b, axis_dir=0)[0] == pytest.approx(1.2)
    assert stance.stride_and_step(a, b, axis_dir=1)[0] == pytest.approx(0.0)


def test_stride_with_mismatched_frame_counts_raises():
    with pytest.raises(ValueError, match="same number of frames"):
        stance.stride_and_step([(0, 0, 0)], [(0, 0, 0), (0, 0, 0)])


def test_stride_of_empty_input_raises():
    with pytest.raises(ValueError, match="non-empty"):
        stance.stride_and_step([], [])
