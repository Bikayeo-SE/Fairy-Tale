"""Lip-sync: six flat blocks attached to the head bone, showing exactly one per frame. RUNS INSIDE BLENDER.

Why geometry and not a pasted sprite: the "lip-sync comes detached" bug of the old 2D version was precisely from
pasting a mouth sprite onto a face that ALREADY HAD a painted mouth. Here the mouth is geometry of the head, so
it can no longer come detached: it turns, tilts and is occluded with the head.

REST STATE CONTRACT: `A` (closed) IS the default mouth shape, not "everything hidden". `config/animate.yaml
viseme_map` deliberately maps Rhubarb `A` (bilabials p/b/m) and `X` (rest) to `null`, and
`storyforge/animate/lipsync.py` DROPS cues with `sprite is None` altogether: meaning `CharPlan.mouth` has no
cue at all that selects block `A`, nor any cue covering those silent gaps. In the old 2D version "no
overlay" was harmless because the closed mouth was already PAINTED on the pose face; the 3D box here paints
nothing onto the face, so if everything stayed hidden during those gaps the character would have a FACE WITHOUT A MOUTH
and then the other block would pop back: every word with a bilabial ("mẹ", "bà", "bố") would lose the mouth midway. So `apply()` shows `A`
at frame 1 and whenever no other cue is active (including before/between/after the whole cue
list), only HIDING `A` for exactly the span another cue is showing. Do not "optimise" away showing `A` at frame
1: that is not redundant code, it is the rest state.

The bone anchor is computed exactly as `figure_builder._add_part` computes it for the other body blocks: the bone's TAIL
matrix in ARMATURE SPACE (not further multiplied by `armature.matrix_world`), from `armature.data.bones[...]`
(Bone, REST pose: not `armature.pose.bones[...]`, which may still hold leftover rotation from baking an
action, see `_rest_tail_matrix`). Since it does not read `armature.matrix_world`, the computation does NOT depend on
how far `motion_root` has moved/rotated: calling `apply()` before or after `key_path()` (build_scene.py) gives
the same `matrix_parent_inverse`, exactly the property of the other body blocks.

MATERIAL: `mouth_material` must be a FLAT ink material (two-sided Emission), NOT
`build_scene.ink_material`. The two serve opposite purposes: the outline shell material is deliberately transparent on the
FRONT face (to show the character body inside the shell) and only inks the back face, while the mouth plane faces
STRAIGHT at the camera (rotated 90° about X → normal −y, measured (0,−1,0) in world) so it is always the FRONT face.
Using the shell material here by mistake makes the mouth INVISIBLE: the character comes out with a blank face
although the right mouth block is showing, and no error raises the alarm.

FIXED (formerly a KNOWN LIMITATION): a character that had just walked used to stay locked at `facing_deg = 90°`/
`270°` (SIDE-ON to the camera) until the end of the scene, so any character that had walked in a scene also rendered
MUTE for the rest of it, not only while "walking and talking" as the old note said.
`storyforge/stage/plan.py::char_path` now turns the face to the camera (0°) over `FACE_CAMERA_RAMP_S` seconds right
after the walking segment ends: this module needs no change, because the bone anchor here already did not depend on
`facing_deg`/`motion_root` (see the paragraph above).

Imports nothing from `storyforge`.
"""

import bpy
from mathutils import Matrix, Vector


def _rest_tail_matrix(armature, bone_name):
    """Matrix of a bone's TIP (tail), in REST POSE, in armature space.

    `parent_type = "BONE"` anchors at the bone's TAIL, not its HEAD (Blender docs, Relations >
    Parent > Bone): the same pitfall `figure_builder._bone_tail_matrix` recorded. Here
    `armature.data.bones[...]` is used (Bone, rest pose, fixed by the geometry at edit-bone build time) instead of
    `armature.pose.bones[...]` (PoseBone, the CURRENT pose: may still hold leftover rotation from baking an action,
    see the docstring at the top of the file) so the result does not depend on when it is called.

    Do NOT multiply by `armature.matrix_world`: Blender itself multiplies `matrix_parent_inverse` with the
    CURRENT `armature.matrix_world` (every frame, dynamically) when computing `child.matrix_world` through bone
    parenting: baking a `matrix_world` (static, at call time) in here would apply it TWICE.
    `figure_builder._add_part` does not have this bug because its `_bone_tail_matrix` also just returns
    `pose_bone.matrix` (armature space, not world) times the translation to the tail: this function
    keeps that same invariant for the mouth block.
    """
    bone = armature.data.bones[bone_name]
    return bone.matrix_local @ Matrix.Translation((0.0, bone.length, 0.0))


def apply(armature, cp, fps, mouth_material):
    """Build the six mouth blocks and key show/hide from `cp["mouth"]`.

    CONTRACT: as long as there is both `figure` AND `mouth_slot`, build six blocks and key `A` (rest) at frame 1, EVEN
    with no cue at all. This function used to return early when `cues` was empty, so a character with no line
    in the scene (e.g. a narrator-only scene) rendered with NO MOUTH AT ALL: unlike "mute because
    closed" (block `A` is still there, it just does not open), this is a face with no mouth geometry whatsoever. In the spirit of
    "A is the rest state, not something to optimise away" stated by the REST STATE CONTRACT in the docstring at the top of the
    file: rest still has to be BUILT, even if the whole scene has not a single cue.

    `A` is the rest state: shown at frame 1 and whenever no other cue is running; the remaining
    blocks only show for the `[start_s, end_s)` span of the cue that selects them.

    Without `figure`/`mouth_slot` (archetype has not declared them) or without an armature NOTHING can be built:
    only print a warning when there really ARE cues being missed (with no cues, silence is still correct, not an error).
    """
    cues = cp.get("mouth") or []
    fig = cp.get("figure")
    slot = cp.get("mouth_slot")
    if not fig or not slot:
        if cues:
            print(f"build_scene: WARNING character {cp['char']!r} has {len(cues)} lip-sync cues "
                  f"but the archetype declares no mouth_slot/figure — it will render MUTE")
        return []
    if armature is None:
        if cues:
            print(f"build_scene: WARNING character {cp['char']!r} has {len(cues)} lip-sync cues "
                  f"but no armature — it will render MUTE")
        return []
    if slot not in armature.data.bones:
        raise SystemExit(
            f"build_scene: character {cp['char']!r} declares mouth_slot={slot!r} but the armature has no "
            f"such bone; available: {sorted(b.name for b in armature.data.bones)}"
        )

    m = fig["mouth"]
    tail_matrix = _rest_tail_matrix(armature, slot)
    objs = {}
    for name, (w, h) in m["shapes"].items():
        bpy.ops.mesh.primitive_plane_add(size=1.0)
        ob = bpy.context.active_object
        ob.name = f"{cp['char']}_mouth_{name}"
        # The default plane lies in local X–Y (Z=0 on every vertex); after rotating 90° about X, the local Y
        # axis becomes the world Z axis (displayed height) while the local X axis remains the world
        # X axis (width). Scaling by local Z (which is always 0 on a flat plane) has no
        # effect: the displayed height can only be changed by scaling local Y.
        ob.scale = Vector((w, h, 1.0))
        ob.rotation_euler = (1.5708, 0.0, 0.0)  # stand it up, facing the front (−y)
        ob.location = Vector(m["center"])
        ob.data.materials.append(mouth_material)
        ob.parent = armature
        ob.parent_type = "BONE"
        ob.parent_bone = slot
        ob.matrix_parent_inverse = tail_matrix.inverted()
        objs[name] = ob

    rest = objs.get("A")
    # Default: A (rest) shown at frame 1, every other block hidden.
    if rest is not None:
        _key_visible(rest, 1, True)
    for name, ob in objs.items():
        if name != "A":
            _key_visible(ob, 1, False)

    if not cues:
        # No line at all in the scene: A is still built and keyed at frame 1 (per the CONTRACT above): there is just
        # nothing to open/close over time, so stop here instead of running an empty loop.
        return list(objs.values())

    cues_sorted = sorted(cues, key=lambda c: c["start_s"])
    for i, c in enumerate(cues_sorted):
        ob = objs.get(c["viseme"])
        if ob is None:
            print(f"build_scene: WARNING character {cp['char']!r} has a lip-sync cue viseme="
                  f"{c['viseme']!r} that matches no mouth shape (available: {sorted(objs)}) — skipping this cue")
            continue
        f0 = 1 + round(c["start_s"] * fps)
        f1 = 1 + round(c["end_s"] * fps)
        # Hide `A` at EXACTLY `f0`, not `f0 - 1`. Show/hide is keyed with CONSTANT interpolation (see
        # `_key_visible`), so a "hide" key at `f0 - 1` takes effect FROM that very frame, while the new
        # viseme block only shows from `f0`. Frame `f0 - 1` would then have no mouth block at all: the character loses
        # its mouth for exactly one frame then the other block pops back, the very "face without a mouth" that the REST STATE
        # CONTRACT at the top of the file forbids. Counted on the Step 0-bis render 2026-09-25 (scene 02): 6 such frames
        # for `co-be`, 13 for `soi`: exactly the `f0 - 1` frames of each cue that follows a gap.
        if rest is not None:
            _key_visible(rest, f0, False)
        # Do not key a preliminary "hide" for `ob`: every block other than `A` was already hidden at frame 1 above, and every time
        # it shows there is a hide key at that cue's own `f1`, so before `f0` this block is CERTAINLY hidden.
        # That redundant key is also harmful: two ADJACENT cues sharing one viseme (`f1` of the earlier equals
        # `f0` of the later) would put it at `f1 - 1`, i.e. in the MIDDLE of the earlier cue, and punch a blank frame right
        # while that block should be showing.
        _key_visible(ob, f0, True)
        _key_visible(ob, f1, False)
        # Only return A to rest if the NEXT cue does not start right at this cue's end frame: with two
        # adjacent cues (no gap) the next block must take that frame immediately, A must not
        # flash up in between.
        next_f0 = 1 + round(cues_sorted[i + 1]["start_s"] * fps) if i + 1 < len(cues_sorted) else None
        if rest is not None and (next_f0 is None or next_f0 > f1):
            _key_visible(rest, f1, True)
    return list(objs.values())


def _key_visible(ob, frame, visible):
    ob.hide_viewport = not visible
    ob.hide_render = not visible
    ob.keyframe_insert("hide_viewport", frame=frame)
    ob.keyframe_insert("hide_render", frame=frame)
    # Show/hide is a DISCRETE property: linear interpolation would give a meaningless "half shown" half frame.
    if ob.animation_data and ob.animation_data.action:
        for fc in ob.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"
