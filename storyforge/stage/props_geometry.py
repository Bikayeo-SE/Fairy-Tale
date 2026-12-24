"""Geometry of Vietnamese props, generated in pure Python: no `bpy` here.

The CC0 character library has no crow-beak scarf, conical hat or rattan basket; that is the price of choosing
CC0 (spec §4.2). Building them parametrically is deterministic, costs 0 USD, and is MEASURABLE by tests without
Blender: which is exactly why the geometry lives in the pure Python layer and not in a Blender script.

Shapes are deliberately simple: the story style is flat colour areas with thin outlines, and fine detail is not
readable at release size.

Units: metres. `scale_m` is the nominal width of the prop.
"""

from __future__ import annotations

import math

_TAU = 2.0 * math.pi


def _ring(n: int, r: float, z: float) -> list[list[float]]:
    return [[r * math.cos(_TAU * i / n), r * math.sin(_TAU * i / n), z] for i in range(n)]


def _side_faces(n: int, lo: int, hi: int) -> list[list[int]]:
    return [[lo + i, lo + (i + 1) % n, hi + (i + 1) % n, hi + i] for i in range(n)]


def _cone(scale_m: float, prop_height: float, n: int = 16) -> tuple[list, list]:
    r = scale_m / 2.0
    verts = _ring(n, r, 0.0) + [[0.0, 0.0, prop_height]]
    vertex = n
    faces = [[i, (i + 1) % n, vertex] for i in range(n)]
    # Base at z=0, apex at z=prop_height>0: `_ring` generates vertices with increasing angle, i.e. counter-clockwise
    # seen from +z looking down → the Newell normal of that order points +z, i.e. INTO the body of the cone.
    # Reverse the order so the base normal points outwards (-z).
    faces.append(list(reversed(range(n))))  # base
    return verts, faces


def _cylinder(scale_m: float, prop_height: float, n: int = 12) -> tuple[list, list]:
    r = scale_m / 2.0
    verts = _ring(n, r, 0.0) + _ring(n, r, prop_height)
    # The bottom rim (z=0) for the same reason as `_cone`: increasing angle order gives a +z normal, i.e. into
    # the cylinder body: it must be reversed to point outwards (-z). For the top rim (z=prop_height) +z is already
    # outwards, keep it.
    faces = _side_faces(n, 0, n) + [list(reversed(range(n))), list(range(n, 2 * n))]
    return verts, faces


def _conical_hat(scale_m: float) -> dict:
    """Conical palm-leaf hat: a cone with a wide brim."""
    v, f = _cone(scale_m, scale_m * 0.55)
    return {"verts": v, "faces": f, "material": "garment_accent"}


def _beaked_headscarf(scale_m: float) -> dict:
    """Crow-beak headscarf: a cone lower than the hat, hugging the head: same shape but flatter and darker."""
    v, f = _cone(scale_m, scale_m * 0.30)
    return {"verts": v, "faces": f, "material": "garment_main"}


def _triangle_scarf(scale_m: float) -> dict:
    """Triangular scarf tied on the head: a piece of cloth with thickness, not a degenerate flat plane.

    The first version had only 3 vertices (a lone triangle face), short of the 4 vertices that
    `test_every_prop_builds_and_is_watertight` demands (the same class of bug the `_rattan_basket` handle already
    avoided: a real piece of cloth always has thickness). Fixed by splitting the tip hanging behind the neck
    into two layers offset along the y axis (front/back face of the scarf), making a thin closed tetrahedron
    instead of a flat plane.
    """
    r = scale_m / 2.0
    thickness = scale_m * 0.03  # cloth thickness along the y axis
    verts = [
        [-r, 0.0, 0.0],
        [r, 0.0, 0.0],
        [0.0, -r * 0.4 - thickness, -r * 1.1],
        [0.0, -r * 0.4 + thickness, -r * 1.1],
    ]
    # [0,1,2] and [0,2,3], computed with Newell, give normals pointing INTO the tetrahedron centre (measured by
    # hand, see the review report): reverse these two faces so the normals point out; [0,1,3] and [1,2,3] were already right.
    faces = [[2, 1, 0], [0, 1, 3], [3, 2, 0], [1, 2, 3]]
    return {"verts": verts, "faces": faces, "material": "garment_main"}


def _rattan_basket(scale_m: float) -> dict:
    """Rattan basket: a cylinder body plus a handle that is a STRIP of faces with thickness.

    The handle must be a real strip (two arcs offset along the y axis then joined), not a line: a "face" with
    repeated vertex indices is a degenerate face: Blender silently swallows it and the handle vanishes from the frame.
    """
    v, f = _cylinder(scale_m, scale_m * 0.8)
    r = scale_m / 2.0
    thickness = scale_m * 0.05          # handle thickness along the y axis
    n = 7                          # number of points on the arc
    n0 = len(v)
    for i in range(n):
        a = math.pi * i / (n - 1)
        x, z = r * math.cos(a), scale_m * 0.8 + r * 0.55 * math.sin(a)
        v.append([x, -thickness, z])
        v.append([x, +thickness, z])
    for i in range(n - 1):
        a0, a1 = n0 + 2 * i, n0 + 2 * (i + 1)
        f.append([a0, a0 + 1, a1 + 1, a1])
    # Its own rattan colour: with `garment_accent` the basket is the same white as the girl's trousers and looks like a detached limb (G1 blocked it, D-070).
    return {"verts": v, "faces": f, "material": "garment_accent", "color": "#C8973E"}


def _round_glasses(scale_m: float) -> dict:
    """Round glasses: two thin rings side by side."""
    r = scale_m / 4.0
    verts, faces = [], []
    for ring_x in (-r * 1.1, r * 1.1):
        base = len(verts)
        verts += [[ring_x + r * math.cos(_TAU * i / 10), 0.0, r * math.sin(_TAU * i / 10)]
                  for i in range(10)]
        faces.append([base + i for i in range(10)])
    return {"verts": verts, "faces": faces, "material": "shoes"}


def _cloth_bag(scale_m: float) -> dict:
    """Cloth bag worn on the back: a flat box."""
    x, y, z = scale_m / 2.0, scale_m * 0.12, scale_m * 0.6
    verts = [[sx * x, sy * y, sz * z] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    # 3/6 faces had reversed winding (measured by hand, see the review report): face x=+x ([4,5,7,6]), face y=-y
    # ([0,1,5,4]) and face z=+z ([1,3,7,5]) gave normals matching the opposite face instead of the opposite sign.
    # Reverse the vertex order of exactly those three faces; the other three are kept since they were already right.
    faces = [[0, 1, 3, 2], [6, 7, 5, 4], [4, 5, 1, 0], [2, 3, 7, 6], [0, 2, 6, 4], [5, 7, 3, 1]]
    return {"verts": verts, "faces": faces, "material": "garment_main"}


BUILDERS = {
    "conical-hat": _conical_hat,
    "crow-beak-scarf": _beaked_headscarf,
    "triangle-scarf": _triangle_scarf,
    "rattan-basket": _rattan_basket,
    "round-glasses": _round_glasses,
    "cloth-bag": _cloth_bag,
}


def build(name: str, scale_m: float) -> dict:
    fn = BUILDERS.get(name)
    if fn is None:
        raise ValueError(f"prop {name!r} has no builder function in props_geometry.BUILDERS yet")
    if scale_m <= 0:
        raise ValueError(f"scale_m must be positive, got {scale_m}")
    return fn(scale_m)
