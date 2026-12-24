"""Rig of LOOSE BLOCKS (no armature) → armature plan. PURE, no `bpy` import, tested outside Blender (D-060).

WHY. Kenney Cube Pets (the fox playing `soi`) have no armature: each animal is a set of separate mesh blocks
(`body`, four `leg-*`, `tail`) hung under an Empty `root`, and each clip is ONE multi-slot action (`OBbody`,
`OBleg-front-right`, …) animating each object's transform directly. Our whole mesh path (NLA on an armature,
talk gestures, the bone-attached mouth block, stance foot pinning, the piston gait, `measure_stage`) relies on
bones. So at import time we BUILD an armature from the object tree (one bone per block, rooted at that block's
own pivot), BAKE each clip from object transforms into bone poses, then rigidly attach the meshes to the
bones. Everything downstream is reused unchanged.

This module only decides the STRUCTURE (which bones, who parents whom, build order, the extra foot bones); the
matrix and `bpy` part is in `build_scene.convert_object_rig`.
"""

from __future__ import annotations


class ObjectRigError(ValueError):
    pass


def planned(
    objs: list[tuple[str, str | None]], root_name: str, foot_sole: dict[str, str]
) -> tuple[list[tuple[str, str | None]], list[tuple[str, str]]]:
    """`(bones in parent-before-child order, extra foot bones)`.

    `objs`: `(object name, parent name or None)` for EVERY object the import just created (ORIGINAL names, with
    the `.NNN` suffix stripped, see `action_base_names`). `root_name`: root object of the tree to rig (the Cube Pets Empty
    `root`); all its descendants become bones, with the same names and the same parent-child relations; `root_name` is
    the root bone (parent None). Objects OUTSIDE the tree (e.g. the file's outermost wrapper Empty) do not
    become bones.

    `foot_sole`: `{leg bone: foot bone name}`: each entry creates a child bone of the leg, placed at the sole of
    the leg block (the floor contact point). A leg that is not in the tree blows up: declaring a wrong name
    means the stance foot gets pinned in the wrong place with no error raised at all.
    """
    children: dict[str | None, list[str]] = {}
    item_name = {n for n, _ in objs}
    for n, p in objs:
        children.setdefault(p, []).append(n)
    if root_name not in item_name:
        raise ObjectRigError(f"no root object {root_name!r} in this import; available: {sorted(item_name)}")
    bones: list[tuple[str, str | None]] = []
    to_visit = [(root_name, None)]
    while to_visit:
        n, p = to_visit.pop(0)
        bones.append((n, p))
        to_visit.extend((c, n) for c in sorted(children.get(n, [])))
    in_tree = {n for n, _ in bones}
    unknown = sorted(set(foot_sole) - in_tree)
    if unknown:
        raise ObjectRigError(f"foot_sole points to legs {unknown} that are not in the tree of {root_name!r}: {sorted(in_tree)}")
    clashing = sorted(set(foot_sole.values()) & in_tree)
    if clashing:
        raise ObjectRigError(f"foot bone names {clashing} clash with existing object names")
    return bones, sorted(foot_sole.items(), key=lambda kv: kv[1])
