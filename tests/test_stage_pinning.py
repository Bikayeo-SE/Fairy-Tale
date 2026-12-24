"""Stance-foot pinning math (storyforge/stage/blender/pinning.py): runs outside Blender."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "storyforge" / "stage" / "blender"))
import pinning


def _feet_in_world(body_position, deviation):
    """Foot position in world = root + offset, for each frame."""
    return [
        [(v[0] + c[0], v[1] + c[1], v[2] + c[2]) for c in foot_pair]
        for v, foot_pair in zip(body_position, deviation)
    ]


def test_stance_foot_stays_still_and_touches_floor():
    """The LOWER foot must stay still in world and have z = 0 on every frame of a stance.

    This is the invariant the whole function exists to keep. Before it, matching `cycles` to the distance only made the
    AVERAGE right: within one stance the root moves evenly in time while the foot follows
    `L·sin(θ)`: measured on the Step 0-bis render, every stance already slid ~0.10 m even though `cycles` was exact.
    """
    # right foot in stance (z=0, moving back), left foot swinging (z>0)
    deviation = [
        [(0.20, 0.0, 0.00), (-0.20, 0.0, 0.10)],
        [(0.10, 0.0, 0.00), (-0.05, 0.0, 0.12)],
        [(0.00, 0.0, 0.00), (0.10, 0.0, 0.08)],
        [(-0.10, 0.0, 0.00), (0.20, 0.0, 0.01)],
    ]
    body_position = pinning.root_positions(deviation)
    tg = _feet_in_world(body_position, deviation)
    right_foot_x = [frame[0][0] for frame in tg]
    assert max(right_foot_x) - min(right_foot_x) < 1e-12, f"stance foot slides: {right_foot_x}"
    assert all(abs(frame[0][2]) < 1e-12 for frame in tg), "stance foot does not touch the floor z=0"


def test_root_does_not_jump_on_foot_change():
    """When the stance foot changes, the root must be CONTINUOUS: wherever the new foot lands becomes the target."""
    deviation = [
        [(0.00, 0.0, 0.00), (0.30, 0.0, 0.05)],
        [(-0.15, 0.0, 0.00), (0.15, 0.0, 0.01)],
        [(-0.30, 0.0, 0.02), (0.00, 0.0, 0.00)],   # switch to the left foot
        [(-0.15, 0.0, 0.06), (-0.15, 0.0, 0.00)],
    ]
    body_position = pinning.root_positions(deviation)
    step_size = [
        abs(body_position[i + 1][0] - body_position[i][0]) for i in range(len(body_position) - 1)
    ]
    assert max(step_size) < 0.2, f"root jumps on the foot change: {step_size}"
    # and the left foot stays still during its own stance
    tg = _feet_in_world(body_position, deviation)
    assert abs(tg[2][1][0] - tg[3][1][0]) < 1e-12


def test_root_dips_when_foot_lifts_from_root():
    """The root must BOB with it: the rig has no spare knee bend, so the foot would have to lift at both ends of the stride.

    In the rest pose, hip-to-ankle is exactly thigh + shin (leg fully straight), so to put the
    ankle out in front while still touching the floor the leg would have to be LONGER than itself. Dropping the root is the only way
    to keep the foot on the floor: measured on the real rig: amplitude 0.0585 m, 4.9 % of height.
    """
    deviation = [[(0.0, 0.0, 0.00), (0.0, 0.0, 0.5)], [(0.0, 0.0, 0.06), (0.0, 0.0, 0.5)]]
    body_position = pinning.root_positions(deviation)
    assert body_position[0][2] == pytest.approx(0.0)
    assert body_position[1][2] == pytest.approx(-0.06), "root does not bob when the foot lifts away from the root"


def test_empty_list_returns_empty():
    assert pinning.root_positions([]) == []


# ---------------------------------------------------------------- floor contact point (D-054)


def test_prebuilt_foot_bone_pins_tail_as_toe():
    """Stand-in figure: foot runs from the ankle (z 0.05) to the toe touching the floor (z 0): pin the tail as before."""
    assert pinning.floor_contact_end("foot_r", {}) == "tail"


def test_bone_generated_by_refine_bones_pins_head():
    """Kenney: the head of foot-right sits EXACTLY on the floor contact point measured from the skin; the tail floats 7.4 cm above.
    Pinning the tail makes the contact point sweep an arc as the shin rotates: foot_slide_px 15.1 on a real scene."""
    refine = {"foot_r": {"parent": "leg-right", "at": "min_z"}, "hand_r": {"parent": "arm-right", "at": "min_z"}}
    assert pinning.floor_contact_end("foot_r", refine) == "head"
    assert pinning.floor_contact_end("foot_l", refine) == "tail"  # not generated → follow the built-in convention


def test_unknown_at_rule_raises_instead_of_guessing():
    with pytest.raises(ValueError, match="no known floor contact point"):
        pinning.floor_contact_end("foot_r", {"foot_r": {"parent": "leg-right", "at": "max_y"}})


def test_root_keeps_advancing_on_foot_change_frame():
    """D-058: on a foot-change frame the root is decided by the OLD stance foot: it is still on the floor. The old version took the root of the
    PREVIOUS frame, so the root stalled for one frame and the old foot got dragged back (1.8 cm on tier B scene 2)."""
    v = 0.1  # the stance foot moves back 0.1 m per frame relative to the root → the root must advance 0.1 m per frame
    deviation = [
        [(0.2, 0.0, 0.00), (-0.2, 0.0, 0.05)],
        [(0.1, 0.0, 0.00), (-0.1, 0.0, 0.05)],
        [(0.0, 0.0, 0.00), (0.0, 0.0, 0.05)],
        [(-0.1, 0.0, 0.01), (0.2, 0.0, 0.00)],   # switch to the left foot: the right foot starts lifting
        [(-0.1, 0.0, 0.05), (0.1, 0.0, 0.00)],
    ]
    body_position = pinning.root_positions(deviation)
    step_size = [body_position[i + 1][0] - body_position[i][0] for i in range(len(body_position) - 1)]
    assert step_size == pytest.approx([v] * 4), f"root does not advance evenly across the foot-change frame: {step_size}"
    tg = _feet_in_world(body_position, deviation)
    # the right foot stays still throughout its stance, INCLUDING the change frame (frame 3, already lifted 1 cm)
    assert tg[0][0][0] == pytest.approx(tg[3][0][0])
