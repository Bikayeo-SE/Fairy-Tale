"""Limb movement amplitude, measured in the character's LOCAL frame. PURE, no `bpy` import.

`measure_stage.py` handles the Blender part (reading bone positions frame by frame); the computation lives here.
It is split out because `storyforge/stage/blender/` cannot import `storyforge` (see the docstring at the top of
`build_scene.py`).
"""

import math


def local_variance(point_val, root_pos, yaws):
    """3D variance of `point_val` relative to `root_pos`, after UNDOING the body rotation (yaw).

    Why it has to be undone: subtracting `point − root` directly in WORLD space means a body turn sweeps that
    vector along, producing variance unrelated to limb movement. Measured on the Step 0-bis render:
    `wrist_std_ratio` of `co-be` came out 0.0717 with 2 gestures and **exactly 0.0717 as well** with all
    gestures removed: the metric did not respond at all to the thing it exists to certify. Splitting by interval
    showed that the `idle` interval (every bone at 0°, character motionless) had an amplitude of 0.0295, LARGER
    than while walking (0.0265): that was the turn to face the camera, not the arms.

    Same root cause as `foot_slide_px` counting the turn as foot slide (D-045), only on a different limb.

    Rotating about Z by `−yaw` brings the vector into the character's local frame; Z stays unchanged because yaw
    does not touch it.
    """
    if not point_val:
        return 0.0
    is_local = []
    for p, g, yaw in zip(point_val, root_pos, yaws):
        dx, dy = p[0] - g[0], p[1] - g[1]
        c, s = math.cos(-yaw), math.sin(-yaw)
        is_local.append((dx * c - dy * s, dx * s + dy * c, p[2] - g[2]))
    n = len(is_local)
    mean = [sum(p[i] for p in is_local) / n for i in range(3)]
    return sum(sum((p[i] - mean[i]) ** 2 for i in range(3)) for p in is_local) / n


def largest_local_variance(point_lists, root_pos, yaws):
    """Largest variance among the `point_lists` series (each series is one wrist).

    Measure BOTH wrists then take the larger: `TALK_GESTURES` has gestures that move only one side (`talk_c`
    rotates only `upper_arm_l`), so tracking only the RIGHT wrist makes a character with a real gesture read 0,
    indistinguishable from a motionless one. Measured on the Step 0-bis render: `co-be` in scene 3 was assigned
    exactly one gesture, `talk_c`, and read 0.0000. And since `gesture_index` is a HASH, whether a character
    lands on a one-sided or two-sided gesture is random by name and line number, i.e. passing or failing the
    threshold becomes a lottery and does not reflect animation quality.

    Take the MAX rather than the sum: the §6.4 threshold asks "does any wrist reach this amplitude", a question
    about the largest amplitude; adding both sides would reward symmetric gestures twice over without adding any
    information about amplitude.
    """
    return max(
        (local_variance(point_val, root_pos, yaws) for point_val in point_lists if point_val),
        default=0.0,
    )
