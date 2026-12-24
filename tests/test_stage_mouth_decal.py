"""Mouth for meshes with a pre-drawn mouth (storyforge/stage/blender/mouth_decal.py): runs outside Blender."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "storyforge" / "stage" / "blender"))
import mouth_decal


def _d(mn, mx):
    return {"min": mn, "max": mx}


# REAL islands in cell (1,3) of the `character-female-a` head mesh (Kenney Mini Characters), measured 2026-09-28.
# Includes the HAIR islands of the same cell: notably two centred y-flat fringe islands, which are exactly the trap.
MOUTH_ISLAND = _d((-0.045, -0.16, 0.402), (0.045, -0.16, 0.435))
FEMALE_A_ISLANDS = [
    _d((0.17, -0.128, 0.357), (0.17, 0.132, 0.624)),     # side locks (flat in x)
    _d((-0.13, -0.168, 0.671), (0.13, -0.098, 0.671)),   # top of the hair (flat in z)
    _d((0.044, -0.16, 0.462), (0.118, -0.16, 0.511)),    # left eye
    MOUTH_ISLAND,
    _d((-0.118, -0.16, 0.462), (-0.044, -0.16, 0.511)),  # right eye
    _d((-0.13, -0.208, 0.554), (0.13, -0.208, 0.624)),   # fringe: flat in y, CENTRED
    _d((-0.13, -0.168, 0.564), (0.13, -0.168, 0.624)),   # inner fringe layer: flat in y, CENTRED
]


def test_picks_the_mouth_not_the_fringe():
    assert mouth_decal.pick_mouth_island(FEMALE_A_ISLANDS) == 3


def test_missing_eye_pair_raises_instead_of_guessing():
    """Without eyes there is no telling where the face plane is: a centred fringe would be picked if guessed."""
    islands_without_eyes = [d for i, d in enumerate(FEMALE_A_ISLANDS) if i not in (2, 4)]
    with pytest.raises(mouth_decal.MouthDecalError, match="face plane"):
        mouth_decal.pick_mouth_island(islands_without_eyes)


def test_no_mouth_on_face_plane_raises():
    with pytest.raises(mouth_decal.MouthDecalError, match="centred island"):
        mouth_decal.pick_mouth_island([d for i, d in enumerate(FEMALE_A_ISLANDS) if i != 3])


def test_mouth_shapes_have_right_place_and_size():
    m = mouth_decal.mouth_layout(MOUTH_ISLAND, {"A": (1.0, 0.1), "C": (0.9, 0.52)})
    assert m["width"] == pytest.approx(0.09)
    x, y, z = m["center"]
    assert x == pytest.approx(0.0) and z == pytest.approx(0.4185)
    # Protrudes IN FRONT of the face (−y, D-043) by exactly 1/10 of the width, so it does not z-fight with the skin-painted face.
    assert y == pytest.approx(-0.16 - 0.009)
    assert m["shapes"]["C"] == pytest.approx([0.081, 0.0468])


def test_atlas_cell_counts_rows_from_image_top():
    """Blender UV has v = 0 at the BOTTOM of the image; rows are counted from the TOP (as when viewing the image): the skin band is row 3."""
    assert mouth_decal.o_atlas(0.07, 0.10, 16, 4) == (1, 3)
    assert mouth_decal.o_atlas(0.07, 0.90, 16, 4) == (1, 0)
    assert mouth_decal.o_atlas(1.0, 0.0, 16, 4) == (15, 3)


def test_returns_both_eyes_for_inking():
    """The eyes share a cell with the HAIR on female-a: without painting them separately, silver hair gives silver eyes (D-052)."""
    mouth_part, face_part = mouth_decal.analyse_face(FEMALE_A_ISLANDS)
    assert mouth_part == 3
    assert sorted(face_part) == [2, 4]


# REAL islands in cell (15,3) of the `animal-fox.glb` body (Kenney Cube Pets 2.0), measured 2026-09-29: a 3D muzzle, no
# pre-drawn mouth. The flat eye pair is at y = −0.635; the flat centred nose at the muzzle tip y = −0.935.
FOX_ISLANDS = [
    _d((-0.303, -0.635, 0.592), (-0.062, -0.635, 0.833)),  # eye
    _d((0.063, -0.635, 0.592), (0.303, -0.635, 0.833)),    # eye
    _d((-0.057, -0.935, 0.626), (0.057, -0.935, 0.691)),   # nose: muzzle tip
    _d((-0.114, -0.779, 0.576), (0.114, -0.779, 0.726)),   # back face of the muzzle block: centred but further back
    _d((0.04, -0.935, 0.676), (0.114, -0.896, 0.726)),     # bevelled edge of the muzzle: not flat
]


def test_fox_without_painted_mouth_raises_in_replace_mode():
    with pytest.raises(mouth_decal.MouthDecalError):
        mouth_decal.analyse_face(FOX_ISLANDS)


def test_fox_nose_is_found_at_muzzle_tip_with_eye_pair():
    nose, face_part = mouth_decal.analyse_nose(FOX_ISLANDS)
    assert nose == 2
    assert sorted(face_part) == [0, 1]


def test_mouth_shapes_under_nose_sit_below_and_in_front():
    m = mouth_decal.mouth_layout_below_nose(FOX_ISLANDS[2], {"A": (1.0, 0.1), "E": (1.05, 0.8)})
    x, y, z = m["center"]
    assert x == pytest.approx(0.0)
    assert y < -0.935  # protrudes in front of the muzzle face
    assert z < 0.626   # below the underside of the nose
    assert m["width"] == pytest.approx(0.114 * mouth_decal.MOUTH_BELOW_NOSE_RATIO)
    assert m["width"] <= 0.228  # still within the muzzle width (0.228)
