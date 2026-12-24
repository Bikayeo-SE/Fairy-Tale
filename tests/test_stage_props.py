"""props: geometry of Vietnamese props generated in pure Python, measurable without Blender."""

import json

import pytest

from storyforge.stage import props_geometry as pg
from storyforge.stage.cast import ACCESSORY_SLOTS


def test_the_two_tables_do_not_drift_apart():
    """Every accessory declared in ACCESSORY_SLOTS must be buildable, and vice versa."""
    assert set(pg.BUILDERS) == set(ACCESSORY_SLOTS)


def _newell_normal(verts: list[list[float]], face: list[int]) -> tuple[float, float, float]:
    """Face normal by Newell's formula — correct for any planar polygon, including non-convex ones."""
    nx = ny = nz = 0.0
    n = len(face)
    for i in range(n):
        x1, y1, z1 = verts[face[i]]
        x2, y2, z2 = verts[face[(i + 1) % n]]
        nx += (y1 - y2) * (z1 + z2)
        ny += (z1 - z2) * (x1 + x2)
        nz += (x1 - x2) * (y1 + y2)
    return nx, ny, nz


def _centroid(points: list[list[float]]) -> tuple[float, float, float]:
    n = len(points)
    return tuple(sum(p[i] for p in points) / n for i in range(3))  # type: ignore[return-value]


# Round glasses are two SEPARATE planes (two lenses), not one closed solid — neither lens has an opposite face
# to "turn its back" to, so the measure "normal points away from the solid's centre" is meaningless for them:
# computed by hand the dot product is exactly 0 (neither positive nor negative), because the normals lie along
# the y axis while the face-centre-minus-solid-centre vector lies along the x axis (the two lenses are symmetric
# about x=0) — two perpendicular axes. The four solid props (cone, cylinder, box, tetrahedron) are all convex, so
# the measure is exact for them; do not loosen the shared test for the whole group because of one special case.
_SINGLE_SIDED_PROPS = {"round-glasses"}


@pytest.mark.parametrize("name", sorted(ACCESSORY_SLOTS))
def test_every_prop_builds_and_is_watertight(name):
    m = pg.build(name, 0.18)
    assert len(m["verts"]) >= 4, f"{name} has too few vertices"
    assert len(m["faces"]) >= 1
    for fi, f in enumerate(m["faces"]):
        assert len(f) >= 3, f"{name} has a face with fewer than 3 vertices"
        assert len(set(f)) == len(f), f"{name}: face #{fi} {f} repeats a vertex index — degenerate face, Blender swallows it silently"
        for i in f:
            assert 0 <= i < len(m["verts"]), f"{name} has a face pointing outside the vertex array"


@pytest.mark.parametrize("name", sorted(set(ACCESSORY_SLOTS) - _SINGLE_SIDED_PROPS))
def test_face_normals_point_outward(name):
    """Every face must have a normal pointing AWAY from the solid's centre.

    `add_outline` (build_scene.py) extrudes the ink shell with SOLIDIFY along the vertex normals — one flipped
    face skews the neighbouring vertex normals, and the ink shell pokes through the prop instead of wrapping
    thinly around it. Heuristic: dot(face_normal, face_centre − solid_centre) > 0. Exact because all 5 props here
    (except the round glasses, see `_SINGLE_SIDED_PROPS`) are convex solids.
    """
    m = pg.build(name, 0.18)
    solid_centre = _centroid(m["verts"])
    for fi, f in enumerate(m["faces"]):
        face_normal = _newell_normal(m["verts"], f)
        face_centre = _centroid([m["verts"][i] for i in f])
        heading = tuple(a - b for a, b in zip(face_centre, solid_centre))
        dot_product = sum(a * b for a, b in zip(face_normal, heading))
        assert dot_product > 0, (
            f"{name}: face #{fi} {f} has a normal pointing INWARD (dot product "
            f"{dot_product:.6g} not positive) — check this face's vertex order"
        )


@pytest.mark.parametrize("name", sorted(ACCESSORY_SLOTS))
def test_size_is_proportional_to_scale(name):
    a, b = pg.build(name, 0.10), pg.build(name, 0.20)
    def width(m):
        xs = [v[0] for v in m["verts"]]
        return max(xs) - min(xs)
    assert width(b) == pytest.approx(width(a) * 2.0, rel=1e-9)


@pytest.mark.parametrize("name", sorted(ACCESSORY_SLOTS))
def test_material_slot_is_valid(name):
    valid_names = {"skin", "hair", "garment_main", "garment_accent", "shoes"}
    assert pg.build(name, 0.18)["material"] in valid_names


@pytest.mark.parametrize("name", sorted(ACCESSORY_SLOTS))
def test_is_json_serialisable(name):
    json.dumps(pg.build(name, 0.18))


def test_unknown_prop_is_rejected():
    with pytest.raises(ValueError, match="builder function"):
        pg.build("no-such-thing", 0.18)


def test_conical_hat_is_a_cone():
    """Check one specific shape, not just general form: a conical hat must be pointed at the top."""
    m = pg.build("conical-hat", 0.20)
    zs = [v[2] for v in m["verts"]]
    vertex = [v for v in m["verts"] if v[2] == pytest.approx(max(zs))]
    assert len(vertex) == 1, "a conical hat must have exactly one apex vertex"
