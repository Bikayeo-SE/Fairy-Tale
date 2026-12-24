"""Assemble a 3D character: CC0 archetype + story palette + accessories → `CastSpec`.

No API calls. Characters are no longer AI-generated content, so the G1 screening of characters moves from
"once per story" to "once for each archetype and each accessory" (spec §6.1).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from storyforge.core.config import ArchetypeConfig, PaletteDef, load_archetype
from storyforge.stage import props_geometry

# Accessory → bone slot it attaches to. To add a new accessory, add a line here AND a mesh builder
# function at assets/cast/props/<name>.py (Phase 2). This table is the source of truth for the validator.
ACCESSORY_SLOTS: dict[str, str] = {
    "rattan-basket": "hand_r",
    "crow-beak-scarf": "head",
    "triangle-scarf": "head",
    "conical-hat": "head",
    "round-glasses": "head",
    "cloth-bag": "back",
}

# Props are built bigger/smaller by a RATIO of the character height (height_m), not an absolute number of
# metres: a rattan basket on a child's arm must be smaller than the same basket on an adult's. Bone slot →
# ratio; a slot not listed here is one no accessory in ACCESSORY_SLOTS points to (every slot of
# ACCESSORY_SLOTS is present here, guarded by a test in test_stage_props.py).
PROP_SCALE: dict[str, float] = {
    "head": 0.18,
    "hand_r": 0.16,
    "hand_l": 0.16,
    "back": 0.22,
}

# A `mesh` prefix that marks a PLACEHOLDER character built by storyforge/stage/figure.py, not a CC0 mesh file.
BUILTIN_PREFIX = "builtin:"
# FPS used to generate the placeholder character's actions (figure.build_actions): MUST match style.render.fps because
# actions are baked in frames at this fps; with a mismatch `apply_clips` (build_scene.py) derives the repeat count
# (`repeat`) from the action's frame_range in SCENE FRAMES (scene frames, i.e. style.render.fps), so
# an action baked at another fps would play fast/slow by exactly that ratio (sliding feet, with no error
# raising the alarm). A test checks it against style.yaml: test_stage_cast.py::test_builtin_fps_matches_render_fps.
BUILTIN_FPS = 24


log = logging.getLogger(__name__)


@dataclass(frozen=True)
class CastSpec:
    char: str
    archetype: str
    mesh: str  # file name in assets/cast/base/, or "builtin:<name>" for a placeholder character
    height_m: float
    materials: dict[str, str]  # material slot → hex code
    accessories: list[tuple[str, str]]  # (accessory name, bone slot)
    prop_meshes: list[dict]  # built prop geometry (props_geometry.build), in the same order as accessories
    clip_actions: dict[str, str]  # our clip name → action name in the mesh file
    bones: dict[str, str]  # our bone name (root/head/hand_r/...) → real bone name in the mesh file
    stride_m: float | None  # distance of one walk clip cycle, metres: None if the mesh has not been measured
    refine_bones: dict[str, dict[str, str]]  # see ArchetypeConfig.refine_bones / rig_refine.py
    atlas_grid: int | tuple[int, int] | None  # column count, or [columns, rows] (D-052); None = match by name
    atlas_columns: dict[int, str]  # atlas column → material slot; see blender/atlas.py
    # Talk gestures ALREADY MAPPED to the mesh's REAL bone names; empty = the mesh has its own talk actions.
    gestures: list[dict[str, tuple[float, float, float]]]
    figure: dict | None  # figure.build_figure(height_m): only for builtin: meshes
    actions: dict | None  # figure.build_actions(height_m, fps): only for builtin: meshes
    mouth_slot: str | None  # name of the bone carrying the mouth block: None = the archetype has no mouth yet
    # Painted mouth of a glTF mesh: {mesh, grid, cell, shapes}; `shapes` is `figure.MOUTH_SHAPES` (ratios),
    # embedded here because build_scene.py cannot import storyforge. None = none. See blender/mouth_decal.py.
    mouth_decal: dict | None = None
    atlas_cells: dict[str, str] = field(default_factory=dict)  # "column,row" → slot (D-052)
    half_width_m: float | None = None  # furthest horizontal reach, metres at height_m: clamp into frame (D-057)
    walk_piston: dict | None = None  # {amplitude, lift[, legs]} ratios of height: piston gait (D-058)
    object_rig: dict | None = None  # loose block rig → armature at import time (D-060)


def map_gestures(
    gesture_list: tuple[dict[str, tuple[float, float, float]], ...],
    bones: dict[str, str],
) -> tuple[list[dict[str, tuple[float, float, float]]], set[str]]:
    """`(gestures renamed to REAL bone names, set of logical bone names dropped)`.

    `gesture_list` is `ArchetypeConfig.gesture_angles` if the archetype declares it, else `figure.TALK_GESTURES`.
    A separate table exists because the arm swing axis is specific to EACH rig (D-050): the same angle about X is a
    sideways swing on the mannequin rig but a forward/back swing towards the camera on the Kenney rig. `measure.WRIST_CALIB` (D-047) was measured
    on the shared table; the 0.015 threshold remains the shared threshold, a separate table has to prove by itself that it exceeds it.

    `bones` is `ArchetypeConfig.bones` (logical name → real bone name in the mesh file).

    SKIP rather than blow up when `bones` does not declare a logical bone: a coarse CC0 rig lacking joints is
    common: Kenney Mini Characters have no wrist joint that deforms the mesh (the hand is inside the
    `arm-*` block), so the `hand_r`/`hand_l` component of a gesture has no bone to apply to. The gesture still
    reads through the shoulder bone, only with a smaller amplitude than designed. The caller WARNS with the returned set:
    skip silently and the arm amplitude shrinks while `wrist_std_ratio` still "passes" thanks to the shoulder bone, and nobody
    knows the gesture lost half of itself.

    A gesture in which NO bone can be mapped is removed from the list entirely, not returned as an empty
    dict: `build_talk_actions` pairs this list with `talk_a`..`talk_d` in ORDER, so an empty element
    would become an action with no gesture that still occupies a clip name.
    """
    out: list[dict[str, tuple[float, float, float]]] = []
    missing_items: set[str] = set()
    for g in gesture_list:
        mapped_gesture: dict[str, tuple[float, float, float]] = {}
        for logic, angles in g.items():
            real_item = bones.get(logic)
            if real_item is None:
                missing_items.add(logic)
                continue
            mapped_gesture[real_item] = tuple(angles)
        if mapped_gesture:
            out.append(mapped_gesture)
    return out, missing_items


def resolve_cast(
    char_id: str, archetype: str, palette_idx: dict[str, int], accessories: list[str], palette: PaletteDef
) -> CastSpec:
    """Resolve archetype + colour indices + accessories into a complete `CastSpec`, with nothing left to look up later.

    `palette_idx` is material slot → INDEX into `palette.colors`. `PaletteDef` is only a list of
    5–6 hex codes, with no name key per colour, so the index is the only way to point at a colour while letting its
    per-story palette rotation do its job. A slot not mentioned takes the archetype's `defaults`: the character
    always has a colour for every slot and never falls back to Blender's default grey.
    """
    a: ArchetypeConfig = load_archetype(archetype)
    mats = dict(a.defaults)
    for slot, i in palette_idx.items():
        if slot not in a.materials:
            raise ValueError(f"{char_id}: material slot {slot!r} does not exist in archetype {archetype!r}")
        if not 0 <= i < len(palette.colors):
            raise ValueError(
                f"{char_id}: colour index {i} is outside palette {palette.key!r} (it has {len(palette.colors)} colours)"
            )
        mats[slot] = palette.colors[i]
    accs: list[tuple[str, str]] = []
    props: list[dict] = []
    for name in accessories:
        slot = ACCESSORY_SLOTS.get(name)
        if slot is None:
            raise ValueError(f"{char_id}: accessory {name!r} is not in ACCESSORY_SLOTS yet")
        if slot not in a.slots:
            raise ValueError(f"{char_id}: archetype {archetype!r} has no slot {slot!r} for {name!r}")
        if slot not in a.bones:
            # `slots` declares which slots can take accessories, but if `bones` has no real bone name for that
            # slot then Python still passes cleanly while Blender dies midway (SystemExit) looking for a
            # bone that does not exist: block it here, cheaper than tens of minutes of rendering.
            raise ValueError(
                f"{char_id}: archetype {archetype!r} has slot {slot!r} for {name!r} but is missing "
                f"bone {slot!r} in bones:"
            )
        accs.append((name, slot))
        # Build the geometry RIGHT HERE (without waiting for Blender): deterministic, 0 USD, and measurable by tests
        # without Blender (see the docstring of props_geometry.py). The ratio is PROP_SCALE[slot] × character
        # height (resolution 4 of the brief): a prop on a child's arm must be smaller than on an adult's.
        size_ratio = PROP_SCALE.get(slot)
        if size_ratio is None:
            raise ValueError(f"{char_id}: slot {slot!r} (accessory {name!r}) has no ratio in PROP_SCALE yet")
        mesh = props_geometry.build(name, a.height_m * size_ratio)
        props.append({"name": name, "slot": slot, "mesh": mesh})

    fig = acts = None
    stride = a.stride_m
    if a.walk_piston is not None:
        # Piston gait: stride is correct BY DEFINITION, not measured (D-058). Same formula as the Blender side.
        stride = 4.0 * a.walk_piston["amplitude"] * a.height_m

    # Talk gestures: map the LOGICAL bone names of `gesture_angles` (or `figure.TALK_GESTURES`) to the mesh's REAL bone names through
    # `bones`. Done here (pure Python, with config) rather than in Blender: `build_scene.py` cannot
    # import `storyforge`, so it only receives the already resolved list: see CLAUDE.md "Everything
    # Blender needs must be in scene_plan.json".
    gestures: list[dict[str, tuple[float, float, float]]] = []
    if a.talk_gestures == "build":
        from storyforge.stage import figure as fig_mod

        # The archetype's own table if it has one (the arm swing axis is per rig, D-050), else the shared table.
        table = tuple(a.gesture_angles) or fig_mod.TALK_GESTURES
        gestures, missing_items = map_gestures(table, a.bones)
        if missing_items:
            # Do not blow up: a coarse rig lacking joints is common (Kenney Mini has no deforming wrist),
            # and the gesture still reads through the shoulder bone. But it must be SAID, because reduced arm amplitude is what
            # `wrist_std_ratio` judges.
            log.warning(
                "%s: talk gestures skip bones %s (not in the `bones` of archetype %s) — "
                "arm amplitude will be smaller than designed",
                char_id, sorted(missing_items), archetype,
            )
    if a.mesh.startswith(BUILTIN_PREFIX):
        # Placeholder character: there is no mesh file to measure, `figure.py` BUILDS the skeleton/actions in code
        # and knows the stride in advance: `stride_m` declared in the YAML is always null for this case (see
        # config/cast/placeholder.yaml), derived straight from the `walk` action just generated instead of read.
        from storyforge.stage import figure as fig_mod

        fig = fig_mod.build_figure(a.height_m)
        acts = fig_mod.build_actions(a.height_m, BUILTIN_FPS)
        stride = acts["walk"]["stride_m"]

    mouth_part = None
    if a.mouth_decal is not None:
        from storyforge.stage import figure as fig_mod

        mouth_part = {
            "mesh": a.mouth_decal.mesh, "grid": list(a.mouth_decal.grid), "cell": list(a.mouth_decal.cell),
            "kind": a.mouth_decal.kind,
            "shapes": {k: list(v) for k, v in fig_mod.MOUTH_SHAPES.items()},
        }

    return CastSpec(
        char_id, archetype, a.mesh, a.height_m, mats, accs, props, dict(a.clips), dict(a.bones),
        stride, dict(a.refine_bones), a.atlas_grid, dict(a.atlas_columns), gestures,
        fig, acts, a.mouth_slot, mouth_part, dict(a.atlas_cells), a.half_width_m,
        dict(a.walk_piston) if a.walk_piston else None,
        dict(a.object_rig) if a.object_rig else None,
    )
