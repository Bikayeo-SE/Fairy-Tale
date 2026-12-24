"""Refine a coarse rig: create child bones at the TAIL of limb bones. PURE, no `bpy` import.

`build_scene.py` handles the Blender part (edit-bone surgery); deciding which bones to create and whose children
they are lives here. It is split out because `storyforge/stage/blender/` cannot import `storyforge` (see the
docstring at the top of `build_scene.py`), so a sibling module that does not touch `bpy` is the only way for the
test suite to reach it.

WHY IT IS NEEDED: real CC0 meshes may be rigged very coarsely. Measured on `assets/cast/base/child_girl.glb`
(Kenney Mini Characters, Step 1 of the GPU checklist, 2026-09-28), the armature has only SEVEN bones:

    root · leg-left · leg-right · torso · arm-left · arm-right · head

One bone for a whole limb: no feet, no hands, no elbows or knees. But `measure_stage.py` REQUIRES
`bones.foot_r` and `bones.hand_r` (line 121), and the meaning of the measurement lies exactly there:
`foot_slide_px` must measure the ANKLE, `wrist_std_ratio` must measure the WRIST.

The stopgap mapping `foot_r → leg-right` is a trap: the head of bone `leg-right` is at the HIP, so the metric
would measure hip drift and still produce a plausible number. That is exactly the "the metric does not measure
what it claims" class of bug that had to be fixed three times in this round (D-045 body turn counted as foot
slide, D-046 stance phase by velocity, D-047 wrist measured in world space).

HOW: create a child bone of the limb bone, with its HEAD at the anatomical point measured FROM THE MESH ITSELF.
The new bone has NO fcurve in any action, so at every frame it rides rigidly on its parent: its head always
follows the true ankle / wrist point as the limb rotates. No action is modified, nothing is retargeted, no asset
file is touched. Every consumer (`props_builder.py`, `mouth.py`, `measure_stage.py`) looks bones up by NAME, so
nothing needs changing.

WHERE TO PLACE IT, AND WHY NOT "THE PARENT BONE'S TAIL": the first version of this module placed the new bone
head at the parent's tail. WRONG, and wrong in a way that only shows when measured on a real rig. The Kenney rig
has EVERY bone pointing straight up +Z at rest: bone direction carries no anatomical meaning, only the bone HEAD
is a real joint:

    root       head z=0.000  tail z=0.179     leg-right  head z=0.176  tail z=0.355
    torso      head z=0.176  tail z=0.326     arm-right  head z=0.288  tail z=0.438

`leg-right.head` is the HIP joint (z=0.176) and the rig has NO ankle joint at all. Placing by the tail puts
`foot-right` at z=0.355: inside the BODY, higher than the hip. `foot_slide_px` then measures a point in the belly
and still produces a plausible number.

The right point follows from the SKIN WEIGHTS of the mesh itself (measured 2026-09-28, threshold weight > 0.5):

    leg-right   180 vertices, z ∈ [0.0000, 0.1762]   → the foot is at z ≈ 0, the LOWEST VERTEX
    arm-right   302 vertices, z ∈ [0.1855, 0.3900]   → the wrist is at z ≈ 0.186, the LOWEST VERTEX
    head        524 vertices, z ∈ [0.3432, 0.7755]   → top of head 0.7755 = the character's true height

So the rule is `min_z`: the new bone head goes at the LOWEST vertex among those assigned to the parent bone.
Right for both feet and wrists on this rig because the arms hang down. Another rig may need another rule, hence
the rule is DECLARED in the cast config, not assumed in code.

IDEMPOTENT by design: if the target bone already exists in the armature it is skipped. So switching to a more
finely rigged mesh later does NOT require editing `refine_bones` in the cast config: it becomes a no-op by itself.
"""


class RigRefineError(Exception):
    """Wrong rig refinement spec: wrong configuration, not a wrong mesh."""


# Rules for placing the new bone head. See the docstring at the top of the file for why `min_z` is the right rule for the Kenney rig,
# and why the rule must be DECLARED in config rather than assumed in code.
PLACEMENT_RULES = ("min_z",)


def planned(
    actual_bones: set[str] | frozenset[str],
    bones_map: dict[str, str],
    refine: dict[str, dict[str, str]],
) -> list[tuple[str, str, str]]:
    """List of `(new_bone_name, parent_bone_name, rule)` to create; empty means the rig is already sufficient.

    `bones_map` is `CharPlan.bones` (our logical name → real bone name). `refine` is
    `CharPlan.refine_bones`: logical name → `{"parent": <real bone>, "at": <rule>}`.

    The returned order keeps the declaration order of `refine`: build_scene creates bones in this order, so a
    created bone can parent one created later (multi-level chains still work).

    Errors (fail loud, no silent skip: wrong configuration here yields measurements at the wrong place):
      * a logical key in `refine` that `bones_map` does not declare → no way to know what to name the new bone;
      * missing `parent`, or `at` not in `PLACEMENT_RULES`;
      * the parent bone does not exist in the armature AND is not a bone that will be created before it.
    """
    row_list: list[tuple[str, str, str]] = []
    to_be_created: set[str] = set()
    for key_id, bone_spec in refine.items():
        if not isinstance(bone_spec, dict) or "parent" not in bone_spec:
            raise RigRefineError(
                f"refine_bones.{key_id} must be an object with a `parent` key (and `at`), got {bone_spec!r}"
            )
        parent_name = bone_spec["parent"]
        placement_rule = bone_spec.get("at", "min_z")
        if placement_rule not in PLACEMENT_RULES:
            raise RigRefineError(
                f"refine_bones.{key_id}: unknown `at` rule {placement_rule!r} — known: {list(PLACEMENT_RULES)}"
            )
        if key_id not in bones_map:
            raise RigRefineError(
                f"refine_bones declares {key_id!r} but bones does not declare {key_id!r} — no way to know what to name "
                f"the new bone; add bones.{key_id} to the cast config"
            )
        new_name = bones_map[key_id]
        if new_name in actual_bones:
            # The rig is already fine enough for this slot (e.g. switched to a mesh with foot bones of its own): no-op.
            continue
        if parent_name not in actual_bones and parent_name not in to_be_created:
            raise RigRefineError(
                f"refine_bones.{key_id}: parent bone {parent_name!r} is not in the armature — actual bones: "
                f"{sorted(actual_bones)}"
            )
        if new_name == parent_name:
            raise RigRefineError(
                f"refine_bones.{key_id}: new bone and parent bone share the name {new_name!r} — that is a loop"
            )
        row_list.append((new_name, parent_name, placement_rule))
        to_be_created.add(new_name)
    return row_list


def stray_objects(
    scene_objects: list[tuple[str, str | None]],
    armature_name: str,
) -> list[str]:
    """Names of the objects NOT belonging to the character: not the armature and not descendants of it.

    `scene_objects` is `[(name, parent_name_or_None), ...]` of every object ONE glTF import just added.

    WHY IT IS NEEDED: a CC0 mesh file may carry junk. `assets/cast/base/child_girl.glb` (Kenney Mini
    Characters) contains a 42-vertex `Icosphere`, `parent=None`, spanning z ∈ [−1, +1]: not skinned to the
    armature, not part of the character. `build_scene` measures height over EVERY mesh just imported, so it read
    2.0 m instead of the true 0.7755 m, and scaled the character by 1.2/2.0 = 0.6× instead of ~1.55×: the
    character came out 2.6 TIMES SMALLER in frame than the declared `height_m`, while the 2 m sphere was still
    in the scene.

    A scale of 0.6 sits inside the "healthy" band that item 5 of the Step 1 checklist says to be suspicious
    outside of (>3× or <0.3×), so it slipped through in exactly the "the frame looks reasonable but is wrong"
    way. The existing comment in `build_scene` had foreseen this case ("a floor/prop accidentally packed into the
    .glb ... inflates `measured`") and mitigated it by PRINTING the height of each mesh: enough for a person
    reading the log to catch, not enough for the machine to reject it itself. This function is the self-rejection.

    Descendants follow the FULL parent chain, not one level only: a mesh that is a child of another mesh which is
    a child of the armature still belongs to the character.
    """
    parent_ref = dict(scene_objects)
    belonging = {armature_name}
    # Loop until nothing more can be added: the order in `scene_objects` does not guarantee parents come before children.
    has_changed = True
    while has_changed:
        has_changed = False
        for item_name, _ in scene_objects:
            if item_name in belonging:
                continue
            c = parent_ref.get(item_name)
            if c is not None and c in belonging:
                belonging.add(item_name)
                has_changed = True
    return [item_name for item_name, _ in scene_objects if item_name not in belonging]
