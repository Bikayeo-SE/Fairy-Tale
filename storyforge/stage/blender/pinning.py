"""Stance foot pinning math. PURE, no `bpy` import, so it can be tested outside Blender.

`build_scene.pin_stance_foot` handles the Blender part (reading the evaluated pose, writing keyframes); all the
computation lives here. It is split out because `storyforge/stage/blender/` cannot import `storyforge` (see the
docstring at the top of `build_scene.py`), so a sibling module that does not touch `bpy` is the only way for the
test suite to reach this math without Blender.
"""

from itertools import pairwise


def root_positions(deviation):
    """Root coordinates per frame such that the stance foot STAYS STILL and touches the floor z = 0.

    `deviation`: a list per frame, each element being `[(x, y, z) right foot, (x, y, z) left foot]`: foot positions
    RELATIVE to the root. The feet are rigidly attached to the root, so this offset depends only on the pose, not
    on where the root is: hence setting `root = target − offset` finishes in one pass, no iteration needed.

    The stance foot is the LOWER one. On a foot change, wherever the new foot lands becomes the new target, so
    the root does not jump, and the distance the root travels is decided by the leg geometry itself and not by a
    hand-typed speed constant (exactly the `stride_m` pitfall recorded in CLAUDE.md).

    Returns a list of `(x, y, z)` of the same length as `deviation`, with the root starting at (0, 0, ·): the caller
    shifts the whole path to match the planned position.
    """
    out, previous_stance, pin_shift = [], None, (0.0, 0.0)
    # Typical per-frame root step: median over the frames where the stance foot does NOT change (the piston gait moves back uniformly).
    stance_foot = [0 if c[0][2] <= c[1][2] else 1 for c in deviation]
    swatch = sorted(
        ((a[i][0] - b[i][0], a[i][1] - b[i][1]) for a, b, i, j in zip(deviation, deviation[1:], stance_foot, stance_foot[1:]) if i == j),
        key=lambda v: v[0] ** 2 + v[1] ** 2,
    )
    step_size = swatch[len(swatch) // 2] if swatch else None
    for foot_pair in deviation:
        i = 0 if foot_pair[0][2] <= foot_pair[1][2] else 1
        off = foot_pair[i]
        if previous_stance is None:
            pin_shift, previous_stance = (off[0], off[1]), i
        elif i != previous_stance:
            # FOOT CHANGE frame: this frame's root is still decided by the OLD stance foot (it had not left the floor on the previous frame),
            # then the new foot takes the spot where it stands, relative to THAT SAME root, as the target (D-058). The earlier version took
            # the PREVIOUS FRAME's root plus this frame's offset: the root froze for exactly one frame at every foot change, and the foot
            # that had just left stance was dragged back by one frame of velocity. Measured on tier B scene 2: 1.8 cm.
            old_foot = foot_pair[previous_stance]
            root_xy = (pin_shift[0] - old_foot[0], pin_shift[1] - old_foot[1])
            # The two feet swap roles BETWEEN two frames: the old foot has left the floor and turned around before this frame arrives, so letting it
            # decide loses nearly one frame of velocity at every foot change (the wolf, 7 frames/cycle: 22 % of the distance lost, some frames
            # walking backwards). The change frame uses the typical step: the body moves evenly through the foot change (D-070).
            if step_size is not None:
                root_xy = (out[-1][0] + step_size[0], out[-1][1] + step_size[1])
            pin_shift, previous_stance = (root_xy[0] + off[0], root_xy[1] + off[1]), i
            out.append((root_xy[0], root_xy[1], -off[2]))
            continue
        out.append((pin_shift[0] - off[0], pin_shift[1] - off[1], -off[2]))
    return out


def spread_ratios(root_track):
    """A 0→1 ratio at each frame for spreading the distance error: a frame that stepped short of the typical step carries more.

    The short steps are at the two ends of the leg, where the `walk` clip blends with the standing pose; mid-leg the steps are even so it is
    barely shifted at all and the stance foot still stays put. If there is no short frame, spread evenly.
    """
    step_size = [((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in pairwise(root_track)]
    if not step_size:
        return [0.0]
    typical_step = sorted(step_size)[len(step_size) // 2]
    shortfall = [max(0.0, typical_step - b - 0.05 * typical_step) for b in step_size]
    if sum(shortfall) < 0.25 * typical_step:
        shortfall = [1.0] * len(step_size)
    out, sum_total = [0.0], 0.0
    for h in shortfall:
        sum_total += h
        out.append(sum_total / sum(shortfall))
    return out


def floor_contact_end(logical_name: str, refine_bones: dict) -> str:
    """Which end of the foot bone is the FLOOR CONTACT POINT: "tail" or "head". That is the point to pin (D-054).

    Two conventions coexist in the project, and pinning the wrong end means real foot slide:
    - Prebuilt bones (mannequin, `figure.BONES`) run from the ANKLE (head, z = 0.05) to the TOE touching the
      floor (tail, z = 0) → pin `tail`. This is the convention `root_positions` was written for.
    - Bones CREATED in `refine_bones` (`rig_refine`, `at: min_z`) have their HEAD placed exactly at the lowest
      point measured from skin weights, i.e. the floor contact point, while the tail points UP along the parent
      bone direction (+Z on the Kenney rig), 0.25 × parent length. Pinning `tail` here pins a point hovering
      7.4 cm above the floor (Kenney, 1.20 m), and the real contact point sweeps an arc around it every time the
      shin rotates during stance. Measured on scene 2 of `examples/stage3d-mesh-3scenes.json`: `foot_slide_px`
      15.1 against a threshold of 2.0.

    `refine_bones` is `CharPlan.refine_bones` (logical name → spec); a logical bone present there is a created
    bone. Every existing `at` rule (`min_z`) places the head at the contact point; an unknown rule blows up
    instead of guessing, because a wrong guess means a sliding foot with no error raised at all.
    """
    spec = (refine_bones or {}).get(logical_name)
    if spec is None:
        return "tail"
    if spec.get("at") == "min_z":
        return "head"
    raise ValueError(f"refine_bones.{logical_name}.at={spec.get('at')!r}: no known floor contact point for this rule")
