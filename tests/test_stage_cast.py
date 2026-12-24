"""cast: assemble a character from a CC0 archetype + the story palette + accessories."""

import pytest
from pydantic import ValidationError

from storyforge.core.config import ArchetypeConfig, ConfigError, load_archetype
from storyforge.stage import cast


def _palette():
    from storyforge.core.config import load_style
    return load_style().gems("gems-cutout").palette("warm-ochre")


def test_loads_archetype():
    a = load_archetype("child_girl")
    assert a.mesh.endswith(".glb")
    assert a.height_m > 0
    assert "head" in a.slots and "hand_r" in a.slots
    assert "walk" in a.clips and "idle" in a.clips


def test_missing_archetype_raises():
    with pytest.raises(ConfigError):
        load_archetype("does-not-exist")


def test_assembled_character_takes_colours_from_palette():
    p = _palette()
    spec = cast.resolve_cast("co-be", "child_girl", {"garment_main": 1}, ["rattan-basket"], p)
    assert spec.char == "co-be"
    assert spec.materials["garment_main"] == p.colors[1]
    # an unnamed slot still needs a colour, taken from the archetype's defaults
    assert spec.materials["skin"].startswith("#")


def test_clip_actions_travel_with_spec():
    """The Blender script cannot read config/cast/*.yaml, so the clip mapping has to travel with the spec."""
    spec = cast.resolve_cast("co-be", "child_girl", {}, [], _palette())
    assert spec.clip_actions["walk"] == load_archetype("child_girl").clips["walk"]


def test_bones_carry_over_from_archetype():
    """measure_stage.py (Task 11) needs the mesh's REAL bone names to measure; CastSpec must carry the
    archetype's whole `bones` table down, not guess (e.g. "RightFoot") like the first draft of the brief."""
    spec = cast.resolve_cast("co-be", "child_girl", {}, [], _palette())
    assert spec.bones == load_archetype("child_girl").bones
    assert spec.bones["foot_r"] and spec.bones["hand_r"]


def test_accessory_is_attached_to_the_right_slot():
    spec = cast.resolve_cast("co-be", "child_girl", {}, ["rattan-basket"], _palette())
    assert spec.accessories == [("rattan-basket", "hand_r")]


def test_accessory_geometry_is_built_to_character_height():
    """Task 6: every accessory must carry pre-built geometry (props_geometry.build), scaled by
    height_m × PROP_SCALE[slot] — not an absolute size in metres, so that a child and an adult can both wear a
    conical hat without the hats being the same size."""
    from storyforge.stage import props_geometry as pg

    a = load_archetype("child_girl")
    spec = cast.resolve_cast("co-be", "child_girl", {}, ["rattan-basket"], _palette())
    assert spec.prop_meshes == [{
        "name": "rattan-basket",
        "slot": "hand_r",
        "mesh": pg.build("rattan-basket", a.height_m * cast.PROP_SCALE["hand_r"]),
    }]


def test_no_accessories_means_no_geometry():
    spec = cast.resolve_cast("co-be", "child_girl", {}, [], _palette())
    assert spec.prop_meshes == []


def test_unknown_accessory_is_rejected():
    with pytest.raises(ValueError, match="accessory"):
        cast.resolve_cast("co-be", "child_girl", {}, ["no-such-thing"], _palette())


def test_out_of_range_colour_index_is_rejected():
    p = _palette()
    with pytest.raises(ValueError, match="colour index"):
        cast.resolve_cast("co-be", "child_girl", {"garment_main": len(p.colors)}, [], p)


def test_unknown_material_slot_is_rejected():
    with pytest.raises(ValueError, match="material slot"):
        cast.resolve_cast("co-be", "child_girl", {"no-such-slot": 0}, [], _palette())


def test_archetype_missing_default_colours_is_rejected():
    """defaults must cover every slot listed in materials, otherwise the character falls back to Blender's
    default grey on a slot nobody expects."""
    with pytest.raises(ValidationError, match="defaults is missing colours"):
        ArchetypeConfig(
            mesh="child_girl.glb",
            height_m=1.2,
            bones={"root": "Hips"},
            materials=["skin", "hair"],
            defaults={"skin": "#E8C49A"},  # "hair" missing
            slots=["head"],
            clips={"idle": "Idle"},
        )


def test_non_positive_height_m_is_rejected():
    """build_scene.py computes scale = height_m / measured and then scales motion_root by it — height_m
    <= 0 gives scale <= 0 (character invisible or mirrored left-right) and Blender reports no error at all,
    because every scale value is "valid" to the engine. Block it at the config layer, as StageConfig already
    does for its fields measured in metres."""
    for bad in (0.0, -1.2):
        with pytest.raises(ValidationError, match="height_m"):
            ArchetypeConfig(
                mesh="child_girl.glb",
                height_m=bad,
                bones={"root": "Hips"},
                materials=["skin"],
                defaults={"skin": "#E8C49A"},
                slots=["head"],
                clips={"idle": "Idle"},
            )


def test_placeholder_archetype_carries_figure_and_actions():
    p = _palette()
    spec = cast.resolve_cast("mannequin", "placeholder", {}, [], p)
    assert spec.mesh.startswith("builtin:")
    assert spec.figure is not None and spec.actions is not None
    assert spec.stride_m is not None and spec.stride_m > 0
    # the figure must match the archetype's declared height
    zs = [c for b in spec.figure["bones"] for c in (b["head"][2], b["tail"][2])]
    assert max(zs) == pytest.approx(spec.height_m)


def test_real_mesh_archetype_carries_no_figure():
    p = _palette()
    spec = cast.resolve_cast("co-be", "child_girl", {}, [], p)
    assert not spec.mesh.startswith("builtin:")
    assert spec.figure is None and spec.actions is None


def test_placeholder_declares_every_bone_measure_stage_needs():
    from storyforge.core.config import load_archetype

    bones = load_archetype("placeholder").bones
    assert "foot_r" in bones and "hand_r" in bones


def test_clips_in_yaml_match_figure_exactly():
    """One mismatched name means `apply_clips` raises SystemExit halfway through on the GPU machine, not here."""
    from storyforge.core.config import load_archetype
    from storyforge.stage import figure

    assert set(load_archetype("placeholder").clips) == set(figure.CLIP_NAMES)


def test_builtin_fps_matches_render_fps():
    """`cast.BUILTIN_FPS` pre-bakes the frames of the placeholder character's actions (figure.build_actions).

    If `style.yaml` changes `render.fps` and this constant does not follow, the actions are still baked at the
    OLD fps while `apply_clips` (build_scene.py) derives the repeat count (`repeat`) from the action's
    frame_range counted in SCENE frames (scene frames = the new render.fps) — the walk cycle then plays fast/slow
    by exactly the ratio between the two fps (foot slide), and no error/warning is raised because Blender treats
    every frame_range as "valid". This test is the direct guard for the invariant described in the comment next
    to BUILTIN_FPS."""
    from storyforge.core.config import load_style

    assert cast.BUILTIN_FPS == load_style().render.fps


def test_material_of_is_within_placeholder_archetype_slots():
    """`figure_builder.build` assigns materials with `mats.get(b["material"]) or next(iter(mats.values()))`
    — if `figure.MATERIAL_OF` points at a slot the archetype does NOT declare in `materials`, that line
    silently substitutes an arbitrary colour (the first value in the dict) instead of raising, and a limb (arm,
    leg, hair...) shows up in the wrong colour with nobody knowing until it is spotted in a published video.
    This test needs no Blender — it only statically cross-checks two pure Python data tables."""
    from storyforge.core.config import load_archetype
    from storyforge.stage import figure

    assert set(figure.MATERIAL_OF.values()) <= set(load_archetype("placeholder").materials)


def test_defaults_hex_is_normalised_to_uppercase():
    """Hex codes in defaults must be normalised to upper case to avoid mismatches with palette colours."""
    cfg = ArchetypeConfig(
        mesh="child_girl.glb",
        height_m=1.2,
        bones={"root": "Hips"},
        materials=["skin"],
        defaults={"skin": "#e8c49a"},  # lower case
        slots=["head"],
        clips={"idle": "Idle"},
    )
    # Verify the value has been converted to upper case
    assert cfg.defaults["skin"] == "#E8C49A"


# --- map_gestures: logical talk gestures -> the mesh's real bone names -------------------------

# The REAL rig of assets/cast/base/child_girl.glb after refinement (Kenney Mini Characters + bones generated
# in `refine_bones`), measured at Step 1 of the GPU checklist on 2026-09-28.
BONES_KENNEY = {
    "root": "root", "head": "head", "back": "torso",
    "upper_arm_r": "arm-right", "upper_arm_l": "arm-left", "torso": "torso",
    "hand_r": "hand-right", "hand_l": "hand-left",
    "foot_r": "foot-right", "foot_l": "foot-left",
}


def test_maps_all_four_gestures_for_kenney_rig():
    from storyforge.stage import figure

    ges, missing_items = cast.map_gestures(figure.TALK_GESTURES, BONES_KENNEY)
    assert len(ges) == len(figure.TALK_GESTURES)
    assert missing_items == set()
    assert ges[0] == {"arm-right": (-42.0, 0.0, 0.0), "hand-right": (-28.0, 0.0, 0.0)}
    assert ges[3] == {
        "arm-right": (-30.0, 0.0, 0.0),
        "arm-left": (-30.0, 0.0, 0.0),
        "torso": (-5.0, 0.0, 0.0),
    }


def test_real_config_and_TALK_GESTURES_agree():
    """The contract between the two sides: an archetype with `talk_gestures: build` must declare all the bones
    that `figure.TALK_GESTURES` needs, otherwise gestures shrink away with only a log line to say so.

    This is the COUPLING lock test, in the same spirit as the test cross-checking `figure.CLIP_NAMES` against
    `config/cast/placeholder.yaml`: change one side and forget the other and it turns red here.
    """
    from storyforge.stage import figure

    a = load_archetype("child_girl")
    assert a.talk_gestures == "build"
    _, missing_items = cast.map_gestures(figure.TALK_GESTURES, a.bones)
    assert missing_items == set(), f"config/cast/child_girl.yaml lacks bones for talk gestures: {sorted(missing_items)}"


def test_undeclared_bone_is_skipped_and_reported():
    """A rig without a wrist joint: drop that component, KEEP the shoulder part, and return the dropped names
    so the caller can warn.

    Silently skipping is what must be avoided — arm amplitude shrinks while `wrist_std_ratio` still "passes"
    thanks to the shoulder bone, so nobody knows the gesture lost half of itself.
    """
    bones = {k: v for k, v in BONES_KENNEY.items() if k not in ("hand_r", "hand_l")}
    ges, missing_items = cast.map_gestures(
        ({"upper_arm_r": (-42.0, 0.0, 0.0), "hand_r": (-28.0, 0.0, 0.0)},), bones
    )
    assert ges == [{"arm-right": (-42.0, 0.0, 0.0)}]
    assert missing_items == {"hand_r"}


def test_gesture_with_no_mapped_bone_is_DROPPED():
    """Do not return an empty dict: `build_talk_actions` pairs this list with talk_a..talk_d BY ORDER,
    so an empty element would become an action with no gesture at all that still takes a clip name."""
    ges, missing_items = cast.map_gestures(
        (
            {"upper_arm_r": (-42.0, 0.0, 0.0)},
            {"index_finger": (-10.0, 0.0, 0.0)},  # not in the rig
            {"upper_arm_l": (-38.0, 0.0, 0.0)},
        ),
        BONES_KENNEY,
    )
    assert ges == [{"arm-right": (-42.0, 0.0, 0.0)}, {"arm-left": (-38.0, 0.0, 0.0)}]
    assert missing_items == {"index_finger"}


def test_empty_bones_leave_no_gestures():
    from storyforge.stage import figure

    ges, missing_items = cast.map_gestures(figure.TALK_GESTURES, {})
    assert ges == []
    assert missing_items == {"upper_arm_r", "upper_arm_l", "hand_r", "hand_l", "torso"}


def test_two_logical_names_for_one_real_bone_are_merged():
    """`back` and `torso` both point to `torso` in the real config — the later component overwrites the earlier
    one on the SAME bone, it does not produce two keys."""
    ges, _ = cast.map_gestures(
        ({"torso": (-5.0, 0.0, 0.0), "back": (-9.0, 0.0, 0.0)},),
        {"torso": "torso", "back": "torso"},
    )
    assert list(ges[0]) == ["torso"]


def test_angles_and_order_are_kept():
    gestures = ({"upper_arm_r": (-1.5, 2.5, -3.5)},)
    ges, _ = cast.map_gestures(gestures, BONES_KENNEY)
    assert ges[0]["arm-right"] == (-1.5, 2.5, -3.5)


def test_child_girl_uses_its_own_angle_table_around_Z():
    """D-050: the Kenney rig raises/lowers its arms around local Z, so its own table must have a Z component in
    every arm gesture — falling back to the shared table (all X axis) only swings the arms toward/away from the
    camera, which does not read as talking."""
    a = load_archetype("child_girl")
    assert len(a.gesture_angles) == 4
    ges, missing_items = cast.map_gestures(tuple(a.gesture_angles), a.bones)
    assert missing_items == set() and len(ges) == 4
    for g in ges:
        arms = {b: v for b, v in g.items() if b.startswith("arm-")}
        assert arms and all(abs(v[2]) >= 20.0 for v in arms.values())
    # Sign: idle lowers `arm-right` with POSITIVE Z, so raising the right arm is NEGATIVE Z (reversed for the left).
    assert ges[0]["arm-right"][2] < 0 and ges[2]["arm-left"][2] > 0


def _arche(**kw):
    base = {
        "mesh": "x.glb", "height_m": 1.2, "bones": BONES_KENNEY, "materials": ["skin"],
        "defaults": {"skin": "#FFFFFF"}, "slots": [], "clips": {}, "talk_gestures": "build",
    }
    base.update(kw)
    return ArchetypeConfig(**base)


def test_gesture_angles_must_have_4_gestures():
    with pytest.raises(ValueError, match="exactly 4 gestures"):
        _arche(gesture_angles=[{"upper_arm_r": (0, 0, -30)}] * 3)


def test_gesture_angles_unknown_bone_raises_instead_of_skipping():
    with pytest.raises(ValueError, match="not in bones"):
        _arche(gesture_angles=[{"upper_arm_rr": (0, 0, -30)}] + [{"upper_arm_r": (0, 0, -30)}] * 3)


def test_gesture_angles_need_talk_gestures_build():
    with pytest.raises(ValueError, match="talk_gestures: build"):
        _arche(talk_gestures=None, gesture_angles=[{"upper_arm_r": (0, 0, -30)}] * 4)


def test_atlas_cells_need_2d_grid():
    with pytest.raises(ValueError, match="atlas_cells needs atlas_grid"):
        _arche(talk_gestures=None, atlas_grid=16, atlas_cells={"15,3": "skin"})


def test_atlas_cells_and_columns_do_not_mix():
    with pytest.raises(ValueError, match="not both"):
        _arche(talk_gestures=None, atlas_grid=(16, 4), atlas_cells={"15,3": "skin"}, atlas_columns={7: "skin"})


def test_atlas_cells_outside_grid_raise():
    with pytest.raises(ValueError, match="outside grid"):
        _arche(talk_gestures=None, atlas_grid=(16, 4), atlas_cells={"16,3": "skin"})


def test_piston_stride_in_cast_matches_blender_side_formula():
    """D-058: `cast.py` and `blender/piston_step.stride_from` must give the same stride — cast cannot import a
    Blender module so it re-implements the formula; this test keeps the two copies from drifting apart."""
    import sys
    from pathlib import Path

    from storyforge.core.config import PaletteDef

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "storyforge" / "stage" / "blender"))
    import piston_step

    pal = PaletteDef(key="t", name="t", colors=["#A6462E", "#F2EAD8", "#1A1A1A", "#E8C49A", "#556B2F"])
    for item_name in ("child_girl", "elder_woman", "adult_man", "wolf"):
        a = load_archetype(item_name)
        assert a.stride_m is None and a.walk_piston is not None
        s = cast.resolve_cast("x", item_name, {}, [], pal)
        assert s.stride_m == pytest.approx(piston_step.stride_from(a.walk_piston["amplitude"], a.height_m))


def test_wolf_uses_separate_block_rig_and_pace_gait():
    """D-060: the wolf is a separate-block rig (Cube Pets) — object_rig declares all four feet; `bones` points
    at the names of the bones that WILL BE BUILT (object names or the extra foot bones); PACE gait (both legs
    on the same side in phase) so the front and hind legs on one side do not collide."""
    a = load_archetype("wolf")
    feet = a.object_rig["feet"]
    assert set(feet) == {"leg-front-right", "leg-front-left", "leg-back-right", "leg-back-left"}
    bones_to_build = {"root", "body", "tail", *feet, *feet.values()}
    assert set(a.bones.values()) <= bones_to_build
    footing = a.walk_piston["legs"]
    assert footing["leg-front-right"] == footing["leg-back-right"]
    assert footing["leg-front-left"] == footing["leg-back-left"]
    assert footing["leg-front-right"] != footing["leg-front-left"]
    assert a.mouth_decal.kind == "under_nose"
