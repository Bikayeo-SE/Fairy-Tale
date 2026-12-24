"""Refining a coarse rig (storyforge/stage/blender/rig_refine.py) — runs outside Blender."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "storyforge" / "stage" / "blender"))
import rig_refine

# The REAL rig of assets/cast/base/child_girl.glb (Kenney Mini Characters), measured in Step 1 of the
# GPU checklist on 2026-09-28. Seven bones, one bone per limb.
COARSE_RIG = frozenset({"root", "leg-left", "leg-right", "torso", "arm-left", "arm-right", "head"})

BONES = {
    "root": "root", "head": "head", "back": "torso",
    "foot_r": "foot-right", "foot_l": "foot-left",
    "hand_r": "hand-right", "hand_l": "hand-left",
}
REFINE = {
    "foot_r": {"parent": "leg-right", "at": "min_z"},
    "foot_l": {"parent": "leg-left", "at": "min_z"},
    "hand_r": {"parent": "arm-right", "at": "min_z"},
    "hand_l": {"parent": "arm-left", "at": "min_z"},
}


def test_generates_all_four_bones_for_kenney_rig():
    row_list = rig_refine.planned(COARSE_RIG, BONES, REFINE)
    assert row_list == [
        ("foot-right", "leg-right", "min_z"),
        ("foot-left", "leg-left", "min_z"),
        ("hand-right", "arm-right", "min_z"),
        ("hand-left", "arm-left", "min_z"),
    ]


def test_does_not_generate_bones_that_really_exist():
    """IDEMPOTENT: after switching to a more finely rigged mesh, `refine_bones` must become a no-op by itself.

    Otherwise the refinement step would create a bone with the SAME NAME as a real bone of the mesh —
    Blender renames it to `foot-right.001`, `bones.foot_r` still points to `foot-right` (the real bone),
    and the measurement silently measures the mesh's original bone instead of the one we just created.
    No error is raised.
    """
    rig_min = COARSE_RIG | {"foot-right", "foot-left", "hand-right", "hand-left"}
    assert rig_refine.planned(rig_min, BONES, REFINE) == []


def test_partly_refined_rig_only_generates_missing_bones():
    rig = COARSE_RIG | {"foot-right", "hand-right"}
    assert rig_refine.planned(rig, BONES, REFINE) == [
        ("foot-left", "leg-left", "min_z"),
        ("hand-left", "arm-left", "min_z"),
    ]


def test_missing_bones_declaration_raises():
    """`refine_bones` declares a slot that `bones` does not → there is no name for the new bone."""
    with pytest.raises(rig_refine.RigRefineError, match="bones does not declare"):
        rig_refine.planned(COARSE_RIG, {"root": "root"}, {"foot_r": {"parent": "leg-right"}})


def test_nonexistent_parent_bone_raises():
    """HARD BLOCK: a mistyped parent bone name must raise, never create a bone hanging at the origin.

    If a wrong parent bone is silently accepted, the new bone drops to the armature origin —
    `foot_slide_px` would measure a fixed point and read 0.000, "passing" the threshold entirely falsely.
    """
    with pytest.raises(rig_refine.RigRefineError, match="not in the armature"):
        rig_refine.planned(COARSE_RIG, BONES, {"foot_r": {"parent": "leg-rihgt"}})


def test_multi_level_chain_can_be_generated():
    """A bone created earlier parents a bone created later — the declaration order in `refine` is kept."""
    bones = {"foot_r": "foot-right", "toe_r": "toe-right"}
    refine = {
        "foot_r": {"parent": "leg-right", "at": "min_z"},
        "toe_r": {"parent": "foot-right", "at": "min_z"},
    }
    assert rig_refine.planned(COARSE_RIG, bones, refine) == [
        ("foot-right", "leg-right", "min_z"),
        ("toe-right", "foot-right", "min_z"),
    ]


def test_parent_and_child_with_same_name_raise():
    """A later slot takes ITSELF as parent — a real typo when copy-pasting a refine slot.

    Only reachable when that name is a bone ABOUT TO BE CREATED: if it is a real bone, the idempotent
    branch stops it first (nothing to create), and if it exists nowhere, the "parent does not exist"
    branch stops it first.
    """
    bones = {"foot_r": "foot-right", "toe_r": "foot-right"}
    refine = {
        "foot_r": {"parent": "leg-right", "at": "min_z"},
        "toe_r": {"parent": "foot-right", "at": "min_z"},
    }
    with pytest.raises(rig_refine.RigRefineError, match="loop"):
        rig_refine.planned(COARSE_RIG, bones, refine)


def test_empty_refine_does_nothing():
    assert rig_refine.planned(COARSE_RIG, BONES, {}) == []


def test_unknown_rule_raises():
    """An unknown `at` must raise in the planning layer, not leave build_scene to pick a rule at random."""
    with pytest.raises(rig_refine.RigRefineError, match="rule"):
        rig_refine.planned(COARSE_RIG, BONES, {"foot_r": {"parent": "leg-right", "at": "max_y"}})


def test_missing_parent_raises():
    with pytest.raises(rig_refine.RigRefineError, match="parent"):
        rig_refine.planned(COARSE_RIG, BONES, {"foot_r": {"at": "min_z"}})


def test_old_string_form_raises():
    """The old form `foot_r: leg-right` (a string) must fail clearly, not be silently misread."""
    with pytest.raises(rig_refine.RigRefineError, match="parent"):
        rig_refine.planned(COARSE_RIG, BONES, {"foot_r": "leg-right"})


# --- stray_objects: junk objects packed into the same .glb -----------------------------------------

# The REAL structure of assets/cast/base/child_girl.glb, measured 2026-09-28.
GLB_KENNEY = [
    ("character-female-a", None),
    ("body-mesh", "character-female-a"),
    ("head-mesh", "character-female-a"),
    ("Icosphere", None),
]


def test_catches_the_kenney_icosphere():
    """Real case: a 2 m sphere made the height measurement read 2.0 instead of 0.7755 → scaled wrong by 2.6x."""
    assert rig_refine.stray_objects(GLB_KENNEY, "character-female-a") == ["Icosphere"]


def test_excludes_nothing_when_file_is_clean():
    cleaned = [o for o in GLB_KENNEY if o[0] != "Icosphere"]
    assert rig_refine.stray_objects(cleaned, "character-female-a") == []


def test_deep_descendants_still_belong_to_character():
    """A mesh that is a child of a mesh that is a child of the armature STILL belongs to the character — must not be removed."""
    scene_objects = [
        ("arm", "character-female-a"),
        ("character-female-a", None),
        ("hand", "arm"),        # grandchild
        ("finger", "hand"),   # great-grandchild
        ("Cube", None),
    ]
    assert rig_refine.stray_objects(scene_objects, "character-female-a") == ["Cube"]


def test_declaration_order_does_not_matter():
    """glTF does not guarantee parents come before children — reversing the list must give the same result."""
    scene_objects = [
        ("great_grandchild", "grandchild"), ("grandchild", "child"), ("child", "arm"), ("arm", None), ("junk", None),
    ]
    assert rig_refine.stray_objects(scene_objects, "arm") == ["junk"]
    assert rig_refine.stray_objects(list(reversed(scene_objects)), "arm") == ["junk"]


def test_armature_missing_from_list_excludes_everything():
    """If the armature is not found, everything "does not belong" — build_scene must handle this case,
    not silently remove the whole character."""
    assert rig_refine.stray_objects(GLB_KENNEY, "does-not-exist") == [
        "character-female-a", "body-mesh", "head-mesh", "Icosphere",
    ]
