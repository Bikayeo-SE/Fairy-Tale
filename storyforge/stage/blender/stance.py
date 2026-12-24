"""Split the GROUND CONTACT stints of a foot. PURE, no `bpy` import, so it can be tested outside Blender.

`measure_stage.py` handles the Blender part (reading bone positions frame by frame); the splitting rules live
here. It is split out because `storyforge/stage/blender/` cannot import `storyforge` (see the docstring at the
top of `build_scene.py`), so a sibling module that does not touch `bpy` is the only way for the test suite to
reach this part.
"""

# Tolerance for "touching the ground": Z within this range of the lowest point observed, metres.
GROUND_CONTACT_TOLERANCE_M = 0.02

# Threshold for "is turning", radians per frame. 0.001 rad ≈ 0.06°: small enough not to miss a real turn (the
# `plan.FACE_CAMERA_RAMP_S` ramp = 0.4 s for 90° gives ~0.063 rad/frame, 63 times the threshold), large enough
# not to cut wrongly on floating point error while the facing direction is still.
TURN_THRESHOLD_RAD = 0.001


def contact_stints(feet, yaws, other_feet=None):
    """Contiguous ground contact stints, each a list of foot positions `(x, y, z)`.

    Three cutting rules, each removing something that is NOT "a stance foot sliding on the floor":

    1. **Off the floor** (Z beyond `GROUND_CONTACT_TOLERANCE_M` from the lowest point). A foot between two steps leaves
       the floor then touches down at a completely different X while still meeting the Z condition both times, so
       merging them would compute exactly the distance the character WALKED rather than the slide of one stance.

    2. **Turning** (`yaw` changes by more than `TURN_THRESHOLD_RAD`). The foot is offset from the rotation axis
       (measured on the mannequin: 0.169 m), so a 90° turn on the spot sweeps it up to 0.24 m in world space
       EVEN THOUGH THE ROOT STAYS STILL. Measured on the Step 0-bis render: the root stayed at x = −1.300 while
       `foot_r` still drifted 0.21 m throughout the turn to face the camera. Rotating a rigid body moves every
       point off the axis; a real person turning on the spot ALSO moves their feet, unless they lift and replace
       them (D-045).

    3. **The OTHER foot is lower** (`other_feet`, optional). The weight-bearing foot is the LOWER one: exactly the
       rule `build_scene.pin_stance_foot` uses to pin feet, so the measurement and the pinning are consistent by
       construction. Without `other_feet` (the archetype has not declared `bones.foot_l`) this rule is skipped.

    Also, **the FIRST frame of each stint is dropped**: it is the LANDING frame, not a stance frame. Measured on
    the Step 0-bis render, right ankle of `co-be`: frames 20→23 fly from x = −2.584 to −2.201, then from frame 24
    it stays at −2.11 (8 mm jitter). Step 23→24 alone is 0.089 m, exactly the whole residual measured. Dropping
    one frame loses 1/N of the slide of an N-frame stint (N ≈ 12 at normal walking pace), negligible compared
    with counting the whole touchdown as slide.

    Do NOT use a "small horizontal velocity" condition to detect the stance phase, although it would remove
    exactly these frames: a stance foot that SLIDES FAST would be removed too, so the metric would be blind to
    the very thing it exists to catch. All three rules above derive from geometry/pose, not from the quantity
    being measured.
    """
    if not feet:
        return []
    lowest = min(p[2] for p in feet)
    turning = [False] + [
        abs(yaws[i] - yaws[i - 1]) > TURN_THRESHOLD_RAD for i in range(1, len(yaws))
    ]
    out, cur = [], []
    for i, (p, rotate) in enumerate(zip(feet, turning)):
        touching = p[2] <= lowest + GROUND_CONTACT_TOLERANCE_M and not rotate
        if touching and other_feet is not None:
            touching = p[2] <= other_feet[i][2] + GROUND_CONTACT_TOLERANCE_M
        if touching:
            cur.append(p)
        else:
            if len(cur) > 1:
                out.append(cur[1:])   # drop the landing frame
            cur = []
    if len(cur) > 1:
        out.append(cur[1:])
    return out


# The WALKING axis of the 3D rig is Y (the forward axis is −Y, see D-043). Declared as a constant so `stride_and_step` does
# not have to guess, and so that a change of axis convention is made in exactly one place.
WALK_AXIS = 1


def stride_and_step(foot_a, foot_b, axis_dir=WALK_AXIS):
    """Stride of one cycle of an IN-PLACE `walk` clip, measured on the clip's own geometry.

    `foot_a`/`foot_b`: positions `(x, y, z)` of the two feet per frame, RELATIVE to the character root, exactly
    one full cycle. Returns `(stride, step)` in the input units.

    HOW IT IS MEASURED: step = the LARGEST separation between the two feet along the walking axis over the whole
    cycle (when the legs are widest apart). A full cycle has two steps, so stride = 2 × step.

    WHY NOT `pinning.root_positions`: that function picks the stance foot as the LOWER one, which is right for
    PINNING during render but wrong for MEASURING. The Kenney Mini Characters `walk` clip has a phase with both
    feet off the floor: at frame 4 the right foot is at z = 0.085 while its own lowest point is 0.045: it is
    merely "lower", not touching the ground. Pinning to a foot that is swinging FORWARD pulls the root back and
    cancels the real travel: it measured 0.017 m for one cycle, i.e. nearly standing still.

    WHY NOT `contact_stints` above: it cuts by `GROUND_CONTACT_TOLERANCE_M` = 2 cm, which suits a normal gait but not a
    clip with high foot lifts. Same clip: the foot rises to 0.17 m on a leg only 0.176 m long, so the longest
    "ground contact" stint is only 2 frames and the total measured distance is 0.069 m, also nearly standing
    still. The separation between the feet does not depend on how high they are lifted.

    A built-in CROSS-CHECK: `stride / cycle_duration` must be close to `plan.WALK_SPEED_MPS`. The two numbers are
    independent (one chosen by the clip's author, one by the project), so agreement is strong evidence. Measured
    on child_girl.glb: 1.009 m/s against 1.1 m/s, 8.3% off.
    """
    if not foot_a or len(foot_a) != len(foot_b):
        raise ValueError(f"both feet must have the same number of frames and be non-empty: {len(foot_a)} vs {len(foot_b)}")
    step_size = max(abs(a[axis_dir] - b[axis_dir]) for a, b in zip(foot_a, foot_b))
    return 2.0 * step_size, step_size
