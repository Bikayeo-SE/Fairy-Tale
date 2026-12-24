"""Mouth for glTF meshes with a PAINTED mouth: measure the smile in the mesh, erase it, build lip-sync there.

Runs outside Blender (no `bpy` import) so tests can lock it down. The `bpy` part is in
`build_scene.attach_painted_mouth`, same pattern as `atlas.py`/`talk_pose.py`.

WHY IT IS NEEDED. `mouth.apply` only builds the mouth block when `figure["mouth"]` exists, which only builtin
characters have, so every mesh character rendered MUTE. Tier A run on 2026-09-28: viseme B and C frames differed
by exactly 0 pixels; what looked like a mouth was the smile painted into the Kenney mesh.

WHY ERASE the painted smile instead of laying the mouth block over it: the docstring at the top of `mouth.py`
records the root bug of the 2D version: "the lip-sync comes detached" precisely because a mouth was pasted onto a
face that ALREADY HAD a mouth. So the smile faces are repainted skin colour, and the mouth block takes their place,
at the measured position and size.

HOW THE SMILE IS RECOGNISED, measured on all three meshes `character-female-a/b/c` of Kenney Mini Characters
(atlas of 16 strips × 4 bands): the eyes and mouth are ISLANDS of connected faces on the same atlas cell, flat on
the front of the head (y = −0.160). The mouth is centred (x ∈ ±0.045); the two eyes mirror each other
(|x| ∈ [0.044; 0.118]). Hair shares THE SAME cell on `female-a` and has flat centred islands (the fringe,
y = −0.208), so the face plane has to be found through the EYE PAIR first, see `pick_mouth_island`. No z threshold
("lower than the eyes") is used because it assumes face proportions; mirror symmetry + centring does not.

ATLAS SYSTEM. The Kenney atlas is NOT 8 columns as `atlas_grid: 8` suggests: it is 16 vertical STRIPS × 4
horizontal BANDS, each colour family being two adjacent strips (see `atlas.py`). Cells here count rows from the
TOP of the image (as when you open the image to look); Blender UV has v = 0 at the BOTTOM, so
row = int((1 − v) × rows).
"""

from __future__ import annotations

import atlas

# "Flat front face" tolerance: thickness along y of a decal island. Decals measure exactly 0 m thick; 1 mm
# leaves room for glTF float error while still rejecting every block with volume (hair is about 0.1 m thick).
FLAT_Y_M = 1e-3
# An island whose centre is no further from the middle axis than this × its own width counts as centred. The measured
# mouth is off by 0; an eye is off by 1.1 times its own width: the 0.25 margin is generous on both sides.
CENTRED_RATIO = 0.25
# How far the mouth block sits IN FRONT of the face plane, as a fraction of mouth width. Far enough not to z-fight
# with the face painted as skin (Cycles still resolves 1/10 of the width ≈ 9 mm at original mesh size), close enough
# that in side view the mouth does not visibly float off the face.
PROTRUSION_RATIO = 0.10


class MouthDecalError(ValueError):
    pass


def o_atlas(u: float, v: float, cols: int, rows: int) -> tuple[int, int]:
    """Atlas cell `(column, row counted from the TOP of the image)`: a single definition, in `atlas.cell_at`."""
    try:
        return atlas.cell_at(u, v, cols, rows)
    except atlas.AtlasError as e:
        raise MouthDecalError(str(e)) from e


def _is_close(a: float, b: float) -> bool:
    return abs(a - b) <= FLAT_Y_M


def analyse_face(islands: list[dict]) -> tuple[int, tuple[int, int]]:
    """`(index of the MOUTH island, (indices of the two EYE islands))` in `islands`, each element `{"min": (x,y,z), "max": (x,y,z)}`.

    `islands` are face islands ALREADY FILTERED to the atlas cell declared in `mouth_decal.cell`.

    TWO STEPS, because "flat + centred" alone is NOT enough: on `female-a` the hair shares the cell with the
    eyes/mouth, and the fringe has 2-face islands that are flat in y and centred (y = −0.208 and −0.168). So:
    1. The FACE plane is the y plane containing an EYE PAIR: two flat islands, same y, same z range, x centres
       mirrored about the middle axis. The face declares its own position by its eyes.
    2. The mouth is the flat, centred island lying on EXACTLY that plane.
    Blow up rather than guess when candidates are missing or surplus: picking wrong erases a patch of hair or an
    eye, while the run still "succeeds".

    Returns both eyes too, because `build_scene` paints them INK colour: the painted eyes share a cell with the
    hair on some characters (female-a), so left as they are the eyes take the HAIR colour: Grandma's silver hair
    would give silver eyes (D-052).
    """
    flat_color = []
    for i, d in enumerate(islands):
        (x0, y0, z0), (x1, y1, z1) = d["min"], d["max"]
        if y1 - y0 <= FLAT_Y_M and x1 > x0:
            flat_color.append((i, (x0 + x1) / 2.0, x1 - x0, y0, z0, z1))

    eye_pairs: dict[float, tuple[int, int]] = {}
    for a in flat_color:
        for b in flat_color:
            off_centre_pair = a[0] < b[0] and a[1] * b[1] < 0 and abs(a[1]) > CENTRED_RATIO * a[2]
            if off_centre_pair and _is_close(a[1], -b[1]) and _is_close(a[3], b[3]) and _is_close(a[4], b[4]) and _is_close(a[5], b[5]):
                eye_pairs[a[3]] = (a[0], b[0])
    if len(eye_pairs) != 1:
        raise MouthDecalError(
            f"exactly ONE face plane is required (a symmetric pair of eyes in the same cell), found {len(eye_pairs)} "
            f"among {len(islands)} islands — check the archetype's `mouth_decal.cell`"
        )
    face_y, two_eyes = next(iter(eye_pairs.items()))
    mouth_candidates = [p[0] for p in flat_color if _is_close(p[3], face_y) and abs(p[1]) <= CENTRED_RATIO * p[2]]
    if len(mouth_candidates) != 1:
        raise MouthDecalError(
            f"exactly ONE centred island on the face plane y={face_y:.3f} is required to make the mouth, found "
            f"{len(mouth_candidates)} — check the archetype's `mouth_decal.cell`"
        )
    return mouth_candidates[0], two_eyes


def pick_mouth_island(islands: list[dict]) -> int:
    """Index of the MOUTH island, see `analyse_face`."""
    return analyse_face(islands)[0]


def mouth_layout(islands: dict, size_ratio: dict[str, list[float] | tuple[float, float]]) -> dict:
    """The `figure["mouth"]` that `mouth.apply` reads, built from the measured smile island (armature space coordinates).

    Nominal width = width of the painted smile, so the mouth block takes EXACTLY the place of what was erased.
    `size_ratio` is `figure.MOUTH_SHAPES` (width, height as fractions of the width): the same set of six mouth shapes as
    the mannequin path, so `viseme_map` applies identically. The front face is −y (D-043), so protruding = subtract y.
    """
    (x0, y0, z0), (x1, y1, z1) = islands["min"], islands["max"]
    w = x1 - x0
    if w <= 0:
        raise MouthDecalError(f"mouth island width {w} is not positive")
    return {
        "center": [(x0 + x1) / 2.0, min(y0, y1) - PROTRUSION_RATIO * w, (z0 + z1) / 2.0],
        "width": w,
        "shapes": {k: [w * float(fw), w * float(fh)] for k, (fw, fh) in size_ratio.items()},
    }


# ---------------------------------------------------------------- "below the nose" style (D-060)
#
# The Kenney Cube Pets fox (playing `soi`) has NO painted mouth: below the eye pair (two 10-face islands, flat at
# y = −0.635) is a 3D SNOUT protruding to y = −0.935, with a grey nose at its tip. There is nothing to "replace"; the
# mouth must be PLACED NEW just below the nose, on the front of the snout, and the nose KEPT: erase it and the wolf loses its nose.


def analyse_nose(islands: list[dict]) -> tuple[int, tuple[int, int]]:
    """`(index of the NOSE island, (two EYE islands))`: the face plane is found through the eye pair as in `analyse_face`;
    the nose is a centred island FLAT in y, lying IN FRONT of that plane (smaller y) and furthest forward."""
    flat_color = []
    for i, d in enumerate(islands):
        (x0, y0, z0), (x1, y1, z1) = d["min"], d["max"]
        if y1 - y0 <= FLAT_Y_M and x1 > x0:
            flat_color.append((i, (x0 + x1) / 2.0, x1 - x0, y0, z0, z1))
    eye_pairs: dict[float, tuple[int, int]] = {}
    for a in flat_color:
        for b in flat_color:
            off_centre_pair = a[0] < b[0] and a[1] * b[1] < 0 and abs(a[1]) > CENTRED_RATIO * a[2]
            if off_centre_pair and _is_close(a[1], -b[1]) and _is_close(a[3], b[3]) and _is_close(a[4], b[4]) and _is_close(a[5], b[5]):
                eye_pairs[a[3]] = (a[0], b[0])
    if len(eye_pairs) != 1:
        raise MouthDecalError(f"exactly ONE face plane is required (a symmetric pair of eyes in the same cell), found {len(eye_pairs)}")
    face_y, two_eyes = next(iter(eye_pairs.items()))
    fore = [p for p in flat_color if p[3] < face_y - FLAT_Y_M and abs(p[1]) <= CENTRED_RATIO * p[2]]
    if not fore:
        raise MouthDecalError(f"no centred island in front of the face plane y={face_y:.3f} to use as the nose")
    return min(fore, key=lambda p: p[3])[0], two_eyes


# Mouth shape width relative to NOSE width. Equal to the nose (first version), the shapes nearly vanish in a fast
# render (0.114 on a body block 1.5 tall); the fox snout is twice as wide as the nose (0.228), so 1.6× still fits
# within the snout width while reading as a mouth.
MOUTH_BELOW_NOSE_RATIO = 1.6


def mouth_layout_below_nose(nose: dict, size_ratio: dict[str, list[float] | tuple[float, float]]) -> dict:
    """`figure["mouth"]` placed JUST BELOW the nose, on the same front plane as the nose, `MOUTH_BELOW_NOSE_RATIO` × nose wide.

    The centre is lowered from the bottom of the nose by 0.35 × width: the rest shape `A` (0.10 × width tall) sits
    right under the nose, and the widest open shape `E` (0.80 ×) opens downwards like a lower jaw: the right direction for a snout gaping.
    """
    (x0, y0, z0), (x1, _y1, _z1) = nose["min"], nose["max"]
    w = (x1 - x0) * MOUTH_BELOW_NOSE_RATIO
    if w <= 0:
        raise MouthDecalError(f"nose island width {x1 - x0} is not positive")
    return {
        "center": [(x0 + x1) / 2.0, y0 - PROTRUSION_RATIO * w, z0 - 0.35 * w],
        "width": w,
        "shapes": {k: [w * float(fw), w * float(fh)] for k, (fw, fh) in size_ratio.items()},
    }
