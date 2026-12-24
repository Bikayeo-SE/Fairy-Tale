"""Completing glTF actions into full poses (storyforge/stage/blender/full_action.py) — outside Blender."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "storyforge" / "stage" / "blender"))
import full_action

RIG_BONE_NAMES = ["root", "leg-left", "leg-right", "torso", "arm-left", "arm-right", "head"]


def _channels_of(item_name, channel, n):
    return [(full_action.route(item_name, channel), i) for i in range(n)]


# The REAL channels of `idle` in Kenney Mini Characters, measured 2026-09-28: only arm, head and torso rotation.
IDLE = [k for b in ("arm-left", "arm-right", "head", "torso") for k in _channels_of(b, "rotation_quaternion", 4)]


def test_kenney_idle_gets_legs_and_root_filled_in():
    """Original bug: after `walk`, the character stood with one leg bent throughout `idle` because idle does not key the legs."""
    missing_items = {(p, i) for p, i, _ in full_action.missing_channels(RIG_BONE_NAMES, IDLE)}
    for footing in ("leg-left", "leg-right"):
        assert all((full_action.route(footing, "rotation_quaternion"), i) in missing_items for i in range(4))
    assert all((full_action.route("root", "location"), i) in missing_items for i in range(3))
    assert (full_action.route("head", "rotation_quaternion"), 0) not in missing_items


def test_filled_value_is_rest():
    filled_channels = {(p, i): v for p, i, v in full_action.missing_channels(["leg-left"], [])}
    q = [filled_channels[(full_action.route("leg-left", "rotation_quaternion"), i)] for i in range(4)]
    assert q == [1.0, 0.0, 0.0, 0.0]
    assert [filled_channels[(full_action.route("leg-left", "scale"), i)] for i in range(3)] == [1.0, 1.0, 1.0]
    assert [filled_channels[(full_action.route("leg-left", "location"), i)] for i in range(3)] == [0.0, 0.0, 0.0]


def test_fill_is_computed_per_component():
    """An action that keys `location[2]` (bounce) but lacks `location[0]` must still have `location[0]` filled in."""
    missing_items = {(p, i) for p, i, _ in full_action.missing_channels(["root"], [(full_action.route("root", "location"), 2)])}
    assert (full_action.route("root", "location"), 0) in missing_items
    assert (full_action.route("root", "location"), 2) not in missing_items


def test_complete_action_needs_no_fill():
    complete = [k for b in RIG_BONE_NAMES for channel, n in (("location", 3), ("rotation_quaternion", 4), ("scale", 3))
          for k in _channels_of(b, channel, n)]
    assert full_action.missing_channels(RIG_BONE_NAMES, complete) == []


def test_data_path_escapes_double_quotes():
    assert full_action.route('a"b', "location") == 'pose.bones["a\\"b"].location'
