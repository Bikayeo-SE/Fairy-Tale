"""Talk gestures composed onto the `idle` base (storyforge/stage/blender/talk_pose.py) — runs outside Blender."""

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "storyforge" / "stage" / "blender"))
import talk_pose

RIG_BONE_NAMES = ["root", "leg-left", "leg-right", "torso", "arm-left", "arm-right", "head", "hand-left"]


def _is_close(a, b, tol=1e-9):
    # q and −q are the same rotation
    return all(abs(x - y) < tol for x, y in zip(a, b)) or all(abs(x + y) < tol for x, y in zip(a, b))


def _quat_z(deg):
    h = math.radians(deg) / 2
    return (math.cos(h), 0.0, 0.0, math.sin(h))


# The REAL first `idle` frame of child_girl.glb, measured 2026-09-28: both arms lowered ±45° around Z from A-pose.
IDLE_SAMPLE = {
    'pose.bones["arm-left"].rotation_quaternion': dict(enumerate(_quat_z(-45.0))),
    'pose.bones["arm-right"].rotation_quaternion': dict(enumerate(_quat_z(45.0))),
    'pose.bones["root"].location': {0: 0.0, 1: 0.0, 2: 0.01},
    'pose.bones["root"].scale': {0: 1.0, 1: 1.0, 2: 1.0},
}


def test_bones_outside_gesture_keep_idle_pose_instead_of_snapping_to_a_pose():
    """The original bug: `talk_c` only rotates the LEFT arm, and the RIGHT arm snapped back to A-pose (identity)."""
    base_layer = talk_pose.idle_base(IDLE_SAMPLE)
    pose_args = talk_pose.gesture_pose(RIG_BONE_NAMES, base_layer, {"arm-left": (-38.0, 0.0, 0.0)})
    assert _is_close(pose_args["arm-right"][0], _quat_z(45.0))
    assert not _is_close(pose_args["arm-right"][0], talk_pose.IDENTITY_QUAT)


def test_gesture_composes_onto_idle_instead_of_replacing_it():
    base_layer = talk_pose.idle_base(IDLE_SAMPLE)
    q = talk_pose.gesture_pose(RIG_BONE_NAMES, base_layer, {"arm-left": (-38.0, 0.0, 0.0)})["arm-left"][0]
    expected_quat = talk_pose.quat_multiply(_quat_z(-45.0), talk_pose.euler_xyz_deg((-38.0, 0.0, 0.0)))
    assert _is_close(q, expected_quat)
    assert not _is_close(q, talk_pose.euler_xyz_deg((-38.0, 0.0, 0.0)))


def test_keys_every_bone_and_takes_location_from_idle():
    """D-044: the pose is COMPLETE — bones with no idle key take rest, location is not inherited from walk."""
    base_layer = talk_pose.idle_base(IDLE_SAMPLE)
    pose_args = talk_pose.gesture_pose(RIG_BONE_NAMES, base_layer, {})
    assert set(pose_args) == set(RIG_BONE_NAMES)
    assert pose_args["head"] == (talk_pose.IDENTITY_QUAT, talk_pose.ORIGIN)
    assert pose_args["root"][1] == (0.0, 0.0, 0.01)


def test_idle_base_normalises_string_keys_from_json():
    swatch = {'pose.bones["arm-left"].rotation_quaternion': {str(i): v for i, v in enumerate(_quat_z(-45.0))}}
    assert _is_close(talk_pose.idle_base(swatch)["arm-left"][0], _quat_z(-45.0))


def test_idle_base_skips_channels_other_than_rotation_or_translation():
    base_layer = talk_pose.idle_base({'pose.bones["root"].scale': {0: 2.0}, "location": {0: 1.0}})
    assert base_layer == {}


def test_euler_matches_blender_xyz_convention():
    """'XYZ' applies X first, Z last: quaternion = qz @ qx (cross-checked with mathutils in a quick render pass)."""
    q = talk_pose.euler_xyz_deg((90.0, 0.0, 90.0))
    expected_quat = talk_pose.quat_multiply(_quat_z(90.0), (math.cos(math.pi / 4), math.sin(math.pi / 4), 0.0, 0.0))
    assert _is_close(q, expected_quat)


def test_gesture_pointing_to_unknown_bone_raises():
    with pytest.raises(talk_pose.TalkPoseError, match="not in the armature"):
        talk_pose.gesture_pose(RIG_BONE_NAMES, {}, {"arm-lef": (1.0, 0.0, 0.0)})


def test_seated_character_uses_the_sitting_pose_as_base():
    """D-068: composing gestures onto idle made a seated character spring to its feet every time it spoke."""
    assert talk_pose.base_clip([{"name": "sitting"}, {"name": "talk_a"}, {"name": "sitting"}]) == "sitting"
    assert talk_pose.base_clip([{"name": "walk"}, {"name": "talk_a"}]) == "idle"
