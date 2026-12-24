"""Build a placeholder character from the description in the plan. RUNS INSIDE BLENDER.

Imports nothing from `storyforge` and does not read `config/`: everything needed is already in
`CharPlan.figure` and `CharPlan.actions` (see storyforge/stage/figure.py).

Parts are attached to bones by BONE PARENTING (each box is a child of one bone), not skinning: the story style
is flat colour areas with thin outlines, rigid jointed pieces suit it better than deforming skin, and it removes
a whole class of weighting bugs.
"""

import math

import bpy
from mathutils import Matrix, Vector


def _add_armature(name, bones):
    arm_data = bpy.data.armatures.new(f"{name}_arm")
    arm = bpy.data.objects.new(f"{name}_arm", arm_data)
    bpy.context.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for b in bones:
        eb = arm_data.edit_bones.new(b["name"])
        eb.head, eb.tail = Vector(b["head"]), Vector(b["tail"])
    for b in bones:
        if b["parent"]:
            arm_data.edit_bones[b["name"]].parent = arm_data.edit_bones[b["parent"]]
    bpy.ops.object.mode_set(mode="OBJECT")
    # `pose.bones[x].matrix` (used in `_bone_tail_matrix` below) derives from the armature data just built
    # in EDIT mode: the same CACHED matrix_world worry met in build_scene.py (reading right after changing
    # structure/parent can give the OLD value if the depsgraph has not updated). Force an update right here,
    # once, so every later read of `arm.pose.bones[...].matrix` in `build()` is trustworthy.
    bpy.context.view_layer.update()
    return arm


def _bone_tail_matrix(pose_bone):
    """World matrix of a bone's TIP (tail) in the current pose.

    Blender anchors `parent_type = 'BONE'` at the bone's TIP, not its head (Blender docs, section
    Relations > Parent > Bone: "as for object but using the tip position of the specified
    bone"): the first draft of the brief used `pose_bone.matrix` directly (the matrix at the bone HEAD) as the
    parent matrix to invert, missing exactly this translation. With the limb skeleton here (thigh, forearm...) head
    and tip are tens of cm apart, so the box wrapping a bone would DRIFT by exactly that bone's length
    as soon as the first frame with a pose other than rest pose: a silent bug because the first frame (rest pose,
    all bones at angle 0) still looks right, and it only shows when the first action runs.

    `pose_bone.matrix` maps the bone's local space (origin at the HEAD, Y axis along the
    bone) into world space; translating a further `bone.length` along the local Y axis BEFORE changing
    frame gives the correct anchor point at the tail.
    """
    return pose_bone.matrix @ Matrix.Translation((0.0, pose_bone.bone.length, 0.0))


def _add_part(name, bone, size, mat):
    """A box wrapping a bone, centred at the head–tail midpoint, attached as a child of that bone.

    The size is BAKED INTO the mesh vertices (transform by a scaling matrix then leave `ob.scale` at the
    default 1.0), not set through `ob.scale` as in the earlier version. Reason: `Solidify` (used to draw the ink outline in
    `build_scene.add_outline`) reads `thickness` in the object's LOCAL units: if the box size
    lived in `ob.scale`, the rendered outline thickness would be MULTIPLIED by exactly that scale (different on
    every box because each part has its own size), and no layer above compensates because `build_scene`
    only compensates for the scale of `motion_root`: with a `builtin:` character that scale is always 1.0 so there is
    nothing to compensate. Baking the size into the mesh keeps `ob.scale` always (1, 1, 1): the outline is exactly
    `outline_m` metres thick on every box, and it also removes the hazard of NON-UNIFORM scale (X/Y/Z different) making every
    other modifier read the wrong local size.
    """
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    ob = bpy.context.active_object
    ob.name = f"{name}_{bone['name']}"
    ob.data.transform(Matrix.Diagonal((*size, 1.0)))
    ob.location = (Vector(bone["head"]) + Vector(bone["tail"])) / 2.0
    ob.data.materials.append(mat)
    return ob


def build(cp, flat_material, hex_to_rgba):
    """Return `(added_objects, armature, action_names)`. `flat_material`/`hex_to_rgba` are passed in by
    build_scene so that the two paths (builtin and glTF) create materials THE SAME way, without diverging.

    `action_names` is {our clip name → ACTUAL action name in `bpy.data.actions`}: see
    `_make_action` for why the ACTUAL name may differ from the requested clip name.
    """
    fig, acts = cp["figure"], cp["actions"]
    if fig is None or acts is None:
        raise SystemExit(f"figure_builder: character {cp['char']!r} declares builtin: but the plan has no figure/actions")
    name = cp["char"]
    arm = _add_armature(name, fig["bones"])
    # Only build materials for slots that some bone REALLY uses (each bone's `b["material"]` in
    # `fig["bones"]`), do not loop over all of `cp["materials"]`: an archetype may declare more slots than
    # `figure.MATERIAL_OF` actually references (e.g. `config/cast/placeholder.yaml` declares "hair" but
    # no bone of figure.py uses that slot). Building extras would create an ORPHAN material datablock for each
    # builtin character: nothing references it, yet it still costs RAM and clutters `bpy.data.materials`.
    used_slots = {b["material"] for b in fig["bones"]}
    mats = {
        slot: flat_material(f"{name}_{slot}", hex_to_rgba(h))
        for slot, h in cp["materials"].items()
        if slot in used_slots
    }
    added = [arm]
    for b in fig["bones"]:
        mat = mats.get(b["material"]) or next(iter(mats.values()))
        ob = _add_part(name, b, b["part"], mat)
        ob.parent = arm
        ob.parent_type = "BONE"
        ob.parent_bone = b["name"]
        ob.matrix_parent_inverse = _bone_tail_matrix(arm.pose.bones[b["name"]]).inverted()
        added.append(ob)
    action_names = {item_name: _make_action(arm, item_name, act) for item_name, act in acts.items()}
    return added, arm, action_names


def _make_action(arm, item_name, act):
    """Create action `item_name` on `arm`, return its ACTUAL NAME after creation.

    `bpy.data.actions.new(item_name)` only REQUESTS the name `item_name`: `bpy.data.actions` is a GLOBAL namespace
    (shared by every character in the scene), so if that name is already taken (a second builtin character
    also requests "walk", or some CC0 action happens to be called "walk"), Blender silently renames it
    to "walk.001" without reporting an error. `apply_clips` (build_scene.py) looks actions up with
    `bpy.data.actions.get(name)`, a GLOBAL lookup, so if we kept handing it the originally requested name `item_name`
    instead of the actual name, it would grab ANOTHER character's action and the puppet would stand in T-pose with no
    error raising the alarm. Return `action.name` (the name Blender really gave) so the caller uses that name and does not
    reuse `item_name`.

    GUARD against an empty action: `build_actions` (storyforge/stage/figure.py) documents that "a static pose still
    produces a two-frame action, so that every clip takes the same path through `apply_clips`", but if
    `act["keys"]` is empty (exactly today's `POSES["idle"] = {}` case: no bone rotates in the "idle" pose,
    so `_pose_keys({}, ...)` produces no key for any bone), the loop below never calls
    `keyframe_insert` and the resulting action has EXACTLY 0 keyframes. `action.frame_range` on an
    empty action is degenerate, and how it interacts with `strips.new`/`repeat`/`frame_end` in
    `build_scene.apply_clips` has not been verified: better an early `SystemExit` naming the clip than
    letting an empty action slip silently into the NLA. The ROOT of the bug is in `figure.py` (POSES["idle"] empty), it
    cannot be fixed here (that file is out of scope for this round): see the attached report.
    """
    action = bpy.data.actions.new(item_name)
    action.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = action
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
    n_keys = 0
    for k in act["keys"]:
        pb = arm.pose.bones[k["bone"]]
        pb.rotation_euler = [math.radians(a) for a in k["rot_deg"]]
        pb.keyframe_insert("rotation_euler", frame=k["frame"])
        n_keys += 1
    arm.animation_data.action = None
    # Put the rig back to REST after authoring. The loop above writes `pb.rotation_euler` directly so that
    # `keyframe_insert` can capture it, and those values STAY on the pose bone after the action is removed:
    # they become the armature's BASE POSE. An NLA strip in REPLACE mode only overwrites the channels
    # the action HAS, so every bone a clip does not key would show in that base pose instead of at rest.
    # Observed 2026-09-25 (examples/stage3d-placeholder.json scene 1, clip `idle` keys only `root` so it
    # has only 3 fcurves): the character stood frozen for 282 frames in a HYBRID pose of `sitting` (thighs −85°,
    # feet +85° → legs stretched out towards the camera, the character looking suspended 0.49 m above the floor),
    # `talk_b` (hand_r −55°), `talk_c` (hand_l −32°), `talk_d` (torso −5°, both shoulders −30°) and
    # `surprised` (head −8°): exactly the last value each bone received during authoring.
    # Zero `matrix_basis`, not only `rotation_euler`, to clear loc/scale too in case some clip
    # touches those two channels later.
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    if n_keys == 0:
        raise SystemExit(
            f"figure_builder: action {item_name!r} has no keyframes at all (act['keys'] is empty) — an empty action "
            "does not go through apply_clips/strips.new like every other action, do not let it reach "
            "Blender; the root cause is in storyforge/stage/figure.py (the matching POSES entry is empty), fix it there"
        )
    return action.name
