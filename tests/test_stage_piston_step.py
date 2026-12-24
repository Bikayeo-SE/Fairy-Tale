"""Piston gait for kneeless chibis (storyforge/stage/blender/piston_step.py) — runs outside Blender."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "storyforge" / "stage" / "blender"))
import piston_step

N, A, H = 16, 0.19, 0.08


def test_stance_phase_moves_back_evenly_on_floor():
    """First half of the cycle: the foot moves back at CONSTANT speed on the floor — that is what drives the root forward evenly."""
    trajectory = piston_step.foot_trajectory(N, A, H)
    stance = trajectory[: N // 2 + 1]
    assert all(z == 0.0 for _, z in stance)
    step_size = [stance[i + 1][0] - stance[i][0] for i in range(len(stance) - 1)]
    assert step_size == pytest.approx([-4 * A / N] * len(step_size))


def test_swing_phase_lifts_and_returns_forward():
    trajectory = piston_step.foot_trajectory(N, A, H)
    swing = trajectory[N // 2 + 1 : N]
    assert all(z > 0 for _, z in swing)
    assert trajectory[3 * N // 4][1] == pytest.approx(H)  # top of the arc, mid swing phase
    assert trajectory[N] == pytest.approx(trajectory[0])  # the clip loops seamlessly


def test_two_opposite_phase_feet_always_leave_one_in_stance():
    right_side, left_side = piston_step.foot_trajectory(N, A, H, 0.0), piston_step.foot_trajectory(N, A, H, 0.5)
    assert all(zp == 0.0 or zt == 0.0 for (_, zp), (_, zt) in zip(right_side, left_side))


def test_stride_equals_its_definition():
    """The stance foot moves back 2A per half cycle → the root travels 4A per cycle. Same formula as cast.py."""
    assert piston_step.stride_from(A, 1.0) == pytest.approx(0.76)
    assert piston_step.stride_from(A, 1.25) == pytest.approx(0.95)


def test_too_short_cycle_raises():
    with pytest.raises(ValueError, match="at least 2 frames"):
        piston_step.foot_trajectory(1, A, H)
