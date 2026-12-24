"""Complete glTF actions into FULL POSES. PURE, no `bpy` import, so it can be tested outside Blender.

WHY IT IS NEEDED (D-056). D-044 already recorded the rule: an NLA strip in REPLACE mode overwrites only the
CHANNELS the action has, so a bone without keys keeps the pose of the PREVIOUS strip. The rule was applied to
the actions WE build (`figure_builder`, `build_talk_actions`), but nobody completes the actions that ship in a
glTF file. The Kenney Mini Characters clips are missing a great many channels (measured 2026-09-28):

    idle       only keys rotation on arm-left, arm-right, head, torso: NO legs, NO root.location
    walk       rotates arms, head, torso, BOTH LEGS, root.location (the bob)
    emote-yes  like idle
    sit        arms, legs, root.location: NO head, torso

So after `walk`, for the whole of `idle` the character STANDS WITH ONE LEG PULLED UP (the leg pose of the last
`walk` frame) and also keeps the root's bob. Observed on the tier B render (`examples/stage3d-mesh-3scenes.json`,
scene 2, `co-be`): leg pulled up from t = 2.5 s to the end of the 10.5 s idle phase; every §6.4 metric still
PASSED: `foot_slide_px` is only measured inside the `walk` window, `wrist_std_ratio` only looks at the arms.

HOW. A missing channel is keyed CONSTANT at its REST value, which is exactly what the clip implicitly assumes
for the bones it does not touch (an unkeyed bone in an action standing alone sits at rest). Once completed,
every strip is a full pose and strip order no longer leaks poses from one into another.
"""

from __future__ import annotations

# Pose bone channels and the rest value of each component. `scale` is included too: Kenney's `static` keys scale,
# so a strip placed after it without scale would inherit `static`'s scale.
CHANNEL_REST: dict[str, tuple[float, ...]] = {
    "location": (0.0, 0.0, 0.0),
    "rotation_quaternion": (1.0, 0.0, 0.0, 0.0),
    "scale": (1.0, 1.0, 1.0),
}


def route(rig_bone_name: str, channel: str) -> str:
    """`data_path` of a pose bone channel, escaping double quotes/backslashes as Blender does."""
    item_name = rig_bone_name.replace("\\", "\\\\").replace('"', '\\"')
    return f'pose.bones["{item_name}"].{channel}'


def missing_channels(rig_bone_name: list[str], co: list[tuple[str, int]]) -> list[tuple[str, int, float]]:
    """The `(data_path, array_index, rest value)` entries the action has NOT keyed yet, for every bone in `rig_bone_name`.

    `co` is the `(data_path, array_index)` of every fcurve the action already has. Computed PER component, not
    per whole channel: an action that keys `location[2]` (bob) but lacks `location[0]` still leaks `location[0]`.
    """
    already_keyed = {(p, int(i)) for p, i in co}
    out = []
    for item_name in rig_bone_name:
        for channel, rest in CHANNEL_REST.items():
            p = route(item_name, channel)
            for i, v in enumerate(rest):
                if (p, i) not in already_keyed:
                    out.append((p, i, v))
    return out
