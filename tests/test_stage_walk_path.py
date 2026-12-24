"""The root follows the planned path (storyforge/stage/blender/walk_path.py) — runs outside Blender."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "storyforge" / "stage" / "blender"))
import walk_path

FPS = 25
# Walk in from x = −2.5 to −0.5 over 2 s (frames 1..51), then stand still.
PATH = [{"t": 0.0, "xy": [-2.5, 3.2]}, {"t": 2.0, "xy": [-0.5, 3.2]}, {"t": 8.0, "xy": [-0.5, 3.2]}]
CLIPS = [{"name": "walk", "start_s": 0.0, "end_s": 2.0}, {"name": "idle", "start_s": 2.0, "end_s": 8.0}]


def _planned_track(n):
    return [walk_path.planned_position(PATH, (f - 1) / FPS) for f in range(1, n + 1)]


def test_interpolates_and_clamps_at_both_ends():
    assert walk_path.planned_position(PATH, -1.0) == (-2.5, 3.2)
    assert walk_path.planned_position(PATH, 1.0) == pytest.approx((-1.5, 3.2))
    assert walk_path.planned_position(PATH, 99.0) == (-0.5, 3.2)


def test_following_planned_path_gives_zero_deviation():
    assert walk_path.largest_deviation(_planned_track(200), PATH, CLIPS, FPS) == pytest.approx(0.0)


def test_marching_in_place_then_jumping_deviates_by_nearly_full_distance():
    """The REAL case of D-058: the root stays stuck near the destination for the whole walk, then jumps to the right place at the end."""
    root_track = [(-0.5, 3.2)] * 200
    assert walk_path.largest_deviation(root_track, PATH, CLIPS, FPS) == pytest.approx(2.0)


def test_measures_only_inside_walk_window():
    """A deviation OUTSIDE the walk window (e.g. while standing and talking) does not count — that is not this metric's job."""
    root_track = _planned_track(200)
    root_track[150] = (9.0, 9.0)
    assert walk_path.largest_deviation(root_track, PATH, CLIPS, FPS) == pytest.approx(0.0)


def test_without_walk_the_deviation_is_zero():
    assert walk_path.largest_deviation([(0.0, 0.0)] * 10, PATH, [CLIPS[1]], FPS) == 0.0


def test_empty_path_raises():
    with pytest.raises(ValueError, match="empty path"):
        walk_path.planned_position([], 0.0)
