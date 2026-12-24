"""Build props from the geometry in the plan and attach them to bones. RUNS INSIDE BLENDER.

Props attach to a BONE SLOT, not to some nearby pixel region: the "basket flying across the face" bug of the 2D
version came from Voronoi partitioning assigning the basket to the forearm bone by distance. Here the basket
BELONGS to the hand by construction (bone-parenting, the same technique `figure_builder`/`mouth` already use for
other body blocks), so it cannot stray.

BONE ANCHORING: follows EXACTLY the convention of the two sibling modules `figure_builder._bone_tail_matrix` and
`mouth._rest_tail_matrix`: the bone's TAIL matrix (Blender anchors `parent_type = 'BONE'` at the tip, not the
head), built from `armature.data.bones[...]` (Bone, REST pose, not `armature.pose.bones[...]`: a PoseBone may
still hold leftover rotation from when `figure_builder._make_action` baked an action and then set
`animation_data.action = None`, which does NOT return the pose to rest). The earlier version of this file read
`pose.bones` and dropped the `bone.length` translation entirely: the two bugs together meant
`matrix_parent_inverse` cancelled only the bone's HEAD part and left the head→tail offset uncancelled: every prop
drifted out by exactly that bone's length (measured on the placeholder at height_m=1.2: the conical hat drifted
down to hip level z≈0.25 m, through the thigh; the rattan basket drifted below the floor z≈−0.12 m). Fixed with
the same formula as the other two modules: `matrix_parent_inverse` cancels the TAIL matrix, then `ob.location`
places the anchor point ABSOLUTELY in armature space (the same coordinates as `bone.head`/`bone.tail`), without
reading `armature.matrix_world` (the prop anchors correctly however far `motion_root` has moved/rotated; calling
before or after `key_path()` gives the same result).

ANCHOR OFFSET (`_mount_offset`): a bone's TAIL point is not always where the mesh origin should go: the rattan
basket (`props_geometry._rattan_basket`) is built from the bottom (z=0) up to the rim with the handle arching further
up, so anchoring straight at the tail (fingertip) would leave the basket GROWING UPWARDS through the fingers
instead of hanging down; the round glasses (`props_geometry._round_glasses`) are built symmetrically about the
origin, so anchoring straight at the head bone's tail (top of the skull) would leave them floating on top of the
head instead of across the face. One offset per SLOT is not possible because one slot ("head") holds both
hats/scarves (base at z=0, exactly right to sit on top of the head, no offset needed) and glasses (which need to
drop down and forward): offsets are per prop NAME, computed from the bounding box of its own geometry (no
hard-coded absolute metres) so they automatically follow whatever `scale_m` `props_geometry.build` has
multiplied by the character height, see `_mount_offset`.

Imports nothing from `storyforge`.
"""

import bpy
from mathutils import Matrix, Vector


def _rest_tail_matrix(armature, bone_name):
    """Matrix of a bone's TIP (tail), in REST POSE, in armature space.

    An exact copy of `mouth._rest_tail_matrix` (reads `armature.data.bones`, does not multiply
    `armature.matrix_world`): see the docstring there and at `figure_builder._bone_tail_matrix` for the full
    explanation. The reasoning is not rewritten here to avoid two explanations drifting apart.
    """
    bone = armature.data.bones[bone_name]
    return bone.matrix_local @ Matrix.Translation((0.0, bone.length, 0.0))


def _mount_offset(name: str, verts: list) -> tuple:
    """Offset (dx, dy, dz), armature space, added to the TAIL anchor point for each prop.

    Computed from the bounding box of the prop's OWN geometry (not an absolute constant in metres) so it
    automatically follows the `scale_m` that `props_geometry.build` multiplied by the character height: this
    module does not import `storyforge` so it cannot re-read `height_m`/`PROP_SCALE`, it only has the built
    vertex array.
    """
    zs = [v[2] for v in verts]
    z_lo, z_hi = min(zs), max(zs)
    xs = [v[0] for v in verts]
    half_w = (max(xs) - min(xs)) / 2.0

    if name == "rattan-basket":
        # The basket is built from the bottom z=0 up to the rim with the handle arching further up (props_geometry._rattan_basket):
        # offset DOWN by the full basket height (handle included, z_hi) so that the TOP OF THE HANDLE, where the hand holds,
        # coincides with the anchor point (tail of bone hand_r), with the basket hanging below the hand as if carried,
        # rather than the basket bottom rising up through the fingers.
        return (0.0, 0.0, -z_hi)
    if name == "round-glasses":
        # The glasses are built symmetrically about the origin, z from −r to +r (props_geometry._round_glasses): anchoring straight at the
        # head bone tail (top of the skull, see figure.BONES["head"]) would leave the glasses centre floating on top of the head.
        # Offset DOWN by one glasses diameter (from the top of the head down to eye level) and FORWARD (−y, the convention that
        # the face points to −y, see the docstring at the top of figure.py) by one radius, so the glasses stand out in front of the face
        # instead of being buried in the middle of the skull.
        diameter = z_hi - z_lo
        return (0.0, -half_w, -diameter)
    # Hats/scarves (conical-hat, crow-beak-scarf, triangle-scarf) are built from the base/front edge at z=0 then grow up or drape
    # down: that base is ALREADY where it sits on top of the head (tip of the head bone). The cloth bag (cloth-bag) is built
    # symmetrically about the origin, but the "back" bone is only a nearly invisible anchor point (PARTS["back"] = 1 cm, see
    # figure.py) so the bag centre coinciding with the anchor is reasonable. No prop in this group needs an extra offset.
    return (0.0, 0.0, 0.0)


def build(armature, cp, flat_material, hex_to_rgba):
    """Return the list of attached prop objects. `cp["prop_meshes"]` is prebuilt by the plan (props_geometry.build,
    called from storyforge.stage.cast.resolve_cast: this script only reads the geometry back, it does not compute it).

    Does not call `add_outline` here: the ink outline is `build_scene.py`'s decision (it already has
    `outline_thickness`/`ink_mat` for this character), called right after `build()` returns, the same way it
    outlines the body/mouth meshes.
    """
    out = []
    prop_meshes = cp.get("prop_meshes") or []
    if armature is None:
        if prop_meshes:
            # Previously `armature.pose.bones` below threw an obscure AttributeError when armature was
            # None: genuinely reachable, since `resolve_cast` now builds `prop_meshes` for glTF archetypes too
            # (not only builtin:), and a glTF file may have no ARMATURE object at all (measured in
            # `build_scene.py`: `next((o for o in added if o.type == "ARMATURE"), None)` can yield
            # None). Name the character clearly instead of leaving an obscure technical error.
            raise SystemExit(
                f"props_builder: character {cp['char']!r} has {len(prop_meshes)} props but no "
                "armature to attach them to"
            )
        return out

    bones_map = cp.get("bones") or {}
    for p in prop_meshes:
        bone = bones_map.get(p["slot"])
        if bone is None or bone not in armature.data.bones:
            raise SystemExit(
                f"props_builder: prop {p['name']!r} needs slot {p['slot']!r} → bone {bone!r}, "
                f"but the armature has no such bone; available: {sorted(b.name for b in armature.data.bones)}"
            )
        m = p["mesh"]
        me = bpy.data.meshes.new(f"{cp['char']}_{p['name']}")
        me.from_pydata([tuple(v) for v in m["verts"]], [], [tuple(f) for f in m["faces"]])
        me.validate()
        me.update()
        ob = bpy.data.objects.new(f"{cp['char']}_{p['name']}", me)
        bpy.context.collection.objects.link(ob)
        hexa = m.get("color") or cp["materials"].get(m["material"]) or next(iter(cp["materials"].values()))
        ob.data.materials.append(flat_material(f"{cp['char']}_{p['name']}_mat", hex_to_rgba(hexa)))
        ob.parent = armature
        ob.parent_type = "BONE"
        ob.parent_bone = bone
        tail_matrix = _rest_tail_matrix(armature, bone)
        ob.matrix_parent_inverse = tail_matrix.inverted()
        ob.location = tail_matrix.translation + Vector(_mount_offset(p["name"], m["verts"]))
        out.append(ob)
    return out
