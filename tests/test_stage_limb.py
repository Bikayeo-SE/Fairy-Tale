"""Limb motion amplitude (storyforge/stage/blender/limb.py) — runs outside Blender."""

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "storyforge" / "stage" / "blender"))
import limb


def _rotation(v, yaw):
    """Rotate a vector about Z — simulates the character's body turning while the limb does NOT move at all."""
    c, s = math.cos(yaw), math.sin(yaw)
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c, v[2])


def test_body_turn_is_not_limb_motion():
    """HARD BLOCK: if the body turns while the arm holds its pose, the variance must be 0.

    The previous version subtracted `wrist − root` in WORLD space, so a body turn swept that vector
    around and produced variance that had nothing to do with the arm. Measured on the Step 0-bis
    render: `wrist_std_ratio` of `co-be` came out 0.0717 with 2 gestures and ALSO exactly 0.0717 with
    all gestures removed — the metric did not respond at all to what it exists to certify.
    """
    is_local = (0.18, -0.05, 1.0)                      # arm still in the character's frame
    yaws = [i * math.pi / 8 for i in range(9)]       # body turns 180°
    root_pos = [(0.0, 0.0, 0.0)] * len(yaws)
    point_val = [_rotation(is_local, y) for y in yaws]
    assert limb.local_variance(point_val, root_pos, yaws) == pytest.approx(0.0, abs=1e-18)


def test_real_arm_motion_still_shows():
    """Tightening the measurement must NOT blind it: if the arm really changes pose, the variance must be > 0."""
    root_pos = [(0.0, 0.0, 0.0)] * 4
    point_val = [(0.18, 0.0, 1.0), (0.18, 0.0, 1.0), (0.10, 0.0, 1.12), (0.10, 0.0, 1.12)]
    assert limb.local_variance(point_val, root_pos, [0.0] * 4) > 1e-4


def test_result_is_the_same_whether_or_not_the_body_turns():
    """The same arm motion measures the same number whether the body is still or turning."""
    root_pos = [(0.0, 0.0, 0.0)] * 4
    is_local = [(0.18, 0.0, 1.0), (0.18, 0.0, 1.0), (0.10, 0.0, 1.12), (0.10, 0.0, 1.12)]
    standstill = limb.local_variance(is_local, root_pos, [0.0] * 4)
    yaws = [0.0, 0.5, 1.0, 1.5]
    turning = limb.local_variance([_rotation(v, y) for v, y in zip(is_local, yaws)], root_pos, yaws)
    assert turning == pytest.approx(standstill)


def test_moving_root_does_not_count_as_arm_motion():
    """Character walking while the arm holds its pose: variance is still 0 — already made root-relative in the old version."""
    root_pos = [(x, 0.0, 0.0) for x in (0.0, 0.5, 1.0, 1.5)]
    point_val = [(g[0] + 0.18, 0.0, 1.0) for g in root_pos]
    assert limb.local_variance(point_val, root_pos, [0.0] * 4) == pytest.approx(0.0, abs=1e-18)


def test_empty_input_returns_zero():
    assert limb.local_variance([], [], []) == 0.0
