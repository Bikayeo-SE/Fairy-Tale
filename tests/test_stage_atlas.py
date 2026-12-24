"""Splitting material slots by atlas column (storyforge/stage/blender/atlas.py) — runs outside Blender."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "storyforge" / "stage" / "blender"))
import atlas

# The REAL mapping of assets/cast/base/child_girl.glb, measured in Step 1 on 2026-09-28.
COLUMN_SLOTS = {0: "hair", 3: "shoes", 4: "garment_accent", 5: "garment_main", 6: "skin", 7: "garment_accent"}


def test_columns_split_evenly_and_clamp_at_both_ends():
    assert atlas.column(0.0, 8) == 0
    assert atlas.column(0.124, 8) == 0
    assert atlas.column(0.126, 8) == 1
    assert atlas.column(0.69, 8) == 5
    # u == 1.0 is the right edge of the atlas, VALID — without clamping it gives 8, an out-of-range index.
    assert atlas.column(1.0, 8) == 7
    # UV outside [0,1]: the atlas repeats; clamping is the closest reading, no blow-up.
    assert atlas.column(-0.3, 8) == 0
    assert atlas.column(1.7, 8) == 7


def test_non_positive_grid_raises():
    with pytest.raises(atlas.AtlasError, match="grid"):
        atlas.column(0.5, 0)


def test_slots_are_assigned_by_real_column():
    """Six faces, each in the middle of a declared column — must yield that column's slot."""
    middle = [(c + 0.5) / 8 for c in (0, 3, 4, 5, 6, 7)]
    slot, missing_items = atlas.assign_slots(middle, 8, COLUMN_SLOTS)
    assert slot == ["hair", "shoes", "garment_accent", "garment_main", "skin", "garment_accent"]
    assert missing_items == {}


def test_undeclared_column_returns_None_and_counts_faces():
    """Unknown columns must count FACES: 2 faces are a negligible detail, 268 faces are a whole shirt in the wrong colour."""
    u = [1.5 / 8] * 2 + [2.5 / 8] * 268 + [5.5 / 8]
    slot, missing_items = atlas.assign_slots(u, 8, COLUMN_SLOTS)
    assert slot[-1] == "garment_main"
    assert slot[0] is None and slot[2] is None
    assert missing_items == {1: 2, 2: 268}


def test_empty_column_slots_raise():
    with pytest.raises(atlas.AtlasError, match="is empty"):
        atlas.assign_slots([0.5], 8, {})


def test_uses_face_centre_not_vertices():
    """A face whose centre is inside a cell belongs to it; a VERTEX exactly on a column boundary falls at random.

    This constraint is why `assign_slots` takes the u of the CENTRE. A face spanning boundary 4/8 to boundary
    5/8 has its centre at 4.5/8 → column 4, even though both of its vertices sit exactly on column boundaries.
    """
    left_boundary, right_boundary = 4 / 8, 5 / 8
    centre = (left_boundary + right_boundary) / 2
    assert atlas.column(centre, 8) == 4
    # Two vertices on the boundaries fall into two DIFFERENT columns — that is what must be avoided.
    assert atlas.column(left_boundary, 8) != atlas.column(right_boundary, 8)


def test_face_count_out_equals_face_count_in():
    u = [i / 100 for i in range(100)]
    slot, _ = atlas.assign_slots(u, 8, COLUMN_SLOTS)
    assert len(slot) == 100


def test_string_keys_from_json_can_still_be_looked_up():
    """JSON has no numeric keys: a plan that goes through `json.dumps` becomes `{"5": ...}`.

    `build_scene.py` reads the plan with its own `json.loads` (not through `plan.from_json`), so it gets
    exactly that string form. Without normalising, `column_slots.get(5)` returns None for EVERY column — "no
    column declared" while the config declares them all, and the mesh comes out in one fallback colour,
    exactly as before the feature existed.
    Actually happened 2026-09-28.
    """
    json_like = {str(k): v for k, v in COLUMN_SLOTS.items()}
    slot, missing_items = atlas.assign_slots([(c + 0.5) / 8 for c in (0, 5, 6)], 8, json_like)
    assert slot == ["hair", "garment_main", "skin"]
    assert missing_items == {}


def test_non_numeric_key_raises():
    with pytest.raises(atlas.AtlasError, match="column numbers"):
        atlas.assign_slots([0.5], 8, {"right-arm": "skin"})


# ---------------------------------------------------------------- CELL grid (D-052)


def test_cell_counts_rows_from_image_top():
    """Blender UV has v = 0 at the BOTTOM of the image; rows are counted from the TOP — the skin band of the Kenney atlas is row 3."""
    assert atlas.cell_at(0.97, 0.10, 16, 4) == (15, 3)
    assert atlas.cell_at(0.97, 0.30, 16, 4) == (15, 2)
    assert atlas.cell_at(1.0, 0.0, 16, 4) == (15, 3)


def test_cells_separate_two_bands_the_old_column_merged():
    """Original bug: "column 7" of the 8-column grid = band 14–15, merging the PURPLE skirt (row 2) with HAND skin (row 3)."""
    fin_phase, hand = (0.97, 0.30), (0.97, 0.10)
    slots_by_column, _ = atlas.assign_slots([fin_phase[0], hand[0]], 8, {7: "garment_accent"})
    assert slots_by_column[0] == slots_by_column[1]
    slots_by_cell, missing_items = atlas.assign_cell_slots([fin_phase, hand], 16, 4, {"15,2": "garment_accent", "15,3": "skin"})
    assert slots_by_cell == ["garment_accent", "skin"] and missing_items == {}


def test_undeclared_cell_returns_None_and_counts_faces():
    slot, missing_items = atlas.assign_cell_slots([(0.97, 0.10), (0.03, 0.10), (0.03, 0.10)], 16, 4, {"15,3": "skin"})
    assert slot == ["skin", None, None]
    assert missing_items == {(0, 3): 2}


def test_cell_key_accepts_every_form_from_yaml_and_json():
    assert atlas.cell_key("15,3") == atlas.cell_key([15, 3]) == atlas.cell_key((15, 3)) == (15, 3)
    with pytest.raises(atlas.AtlasError, match="col,row"):
        atlas.cell_key("15")


def test_cell_outside_grid_raises():
    with pytest.raises(atlas.AtlasError, match="outside the grid"):
        atlas.assign_cell_slots([(0.5, 0.5)], 16, 4, {"16,0": "skin"})
