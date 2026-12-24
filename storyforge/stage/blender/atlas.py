"""Split material slots by texture atlas COLUMN. PURE, no `bpy` import.

`build_scene.py` handles the Blender part (reading each face's UV, assigning `material_index`); deciding which
face belongs to which slot lives here. It is split out because `storyforge/stage/blender/` cannot import
`storyforge` (see the docstring at the top of `build_scene.py`), so a sibling module that does not touch `bpy`
is the only way for the test suite to reach it.

WHY IT IS NEEDED: `build_scene` assigns palette colours by the ORIGINAL material NAME, substring-matching
against the slots `skin/hair/garment_main/garment_accent/shoes`. Real CC0 meshes (Kenney Mini Characters) have
EXACTLY ONE material named `colormap`: it matches no slot, so the whole character comes out in ONE fallback
colour and the story's `spot_color` has no effect at all. Measured at Step 1 of the GPU checklist, 2026-09-28.

ATLAS STRUCTURE (measured on `assets/cast/base/Textures/colormap.png`, 512×512): a grid of colour cells, where
each COLUMN is a STRIP of one colour family and the row is the shade. So pixel colour is NOT a discrete label:
a character samples 49 distinct values on `body-mesh` alone, from the shading baked into the cells. But the
COLUMN INDEX is discrete and clean:

    head-mesh  column 0  174 faces  #86868D  → hair
    head-mesh  column 6  124 faces  #CB9F89  → face skin
    body-mesh  column 3   36 faces  #CBD0E1  → shoes
    body-mesh  column 4   50 faces  #EDEDF4  → light trim
    body-mesh  column 5  268 faces  #A9B1DD  → main top
    body-mesh  column 6   61 faces  #CA9E89  → arm/leg skin
    body-mesh  column 7  163 faces  #CDAED6  → trousers

Seven columns, matching exactly the project's five slots. So the mapping is DECLARED in the cast config by column
index, and this module only does the quantisation + table lookup: no colour guessing, no clustering.

WHY NOT cluster by colour: the colour families really do overlap. Light skin `#EFCEB5` is 66 away from skin
`#D4A289` in RGB, but only 75 from near-white `#F1F1F7`: the margin is so thin that another mesh on the same
atlas could fall on the wrong side with nothing to report it. A column index has no margin to fall across.
"""


class AtlasError(Exception):
    """Wrong atlas spec: wrong configuration, not a wrong mesh."""


def column(u: float, grid: int) -> int:
    """Atlas column index of a u coordinate, clamped to [0, grid-1].

    Clamp rather than blow up: u == 1.0 (right edge of the atlas, valid) would give `grid` without clamping. For
    UVs outside [0,1] the atlas repeats, and clamping is the closest reading: `assign_slots` still reports an
    undeclared column if it is unfamiliar.
    """
    if grid <= 0:
        raise AtlasError(f"grid must be > 0, got {grid}")
    return min(grid - 1, max(0, int(u * grid)))


def assign_slots(
    u_centres: list[float],
    grid: int,
    column_slots: dict[int, str],
) -> tuple[list[str | None], dict[int, int]]:
    """`(slot name for each face, None if the column is undeclared, {undeclared column: face count})`.

    `u_centres` is the u coordinate of each face's CENTRE (mean u of its loops). The centre is used rather than a
    vertex: a vertex sitting exactly on the border between two columns would fall randomly into the neighbour,
    while the centre of a face lying inside a cell always belongs to that cell.

    Undeclared columns are returned with their FACE COUNT so that `build_scene` can print a warning with weight:
    a stray column with 2 faces is a negligible detail, with 268 faces the whole shirt is the wrong colour.
    """
    if not column_slots:
        raise AtlasError("column_slots is empty — with no column declared no slot can be split off")
    # Normalise keys to int RIGHT HERE, do not trust the caller: JSON has no numeric keys, so a plan passed through
    # `json.dumps` becomes `{"5": "garment_main"}`. `build_scene.py` reads the plan with its own `json.loads` (not
    # through `plan.from_json`), so it receives exactly that string form, and `column_slots.get(5)` on a string-keyed dict
    # returns None for EVERY column, i.e. "no column declared" while the config declares them all. Hit for real on
    # 2026-09-28: all 7 columns reported undeclared, the mesh came out in one fallback colour just as before this
    # feature existed: a perfect silent failure, since the run still "succeeds".
    try:
        column_slots = {int(k): v for k, v in column_slots.items()}
    except (TypeError, ValueError) as e:
        raise AtlasError(f"column_slots keys must be column numbers: {sorted(column_slots)!r}") from e
    out: list[str | None] = []
    missing_items: dict[int, int] = {}
    for u in u_centres:
        c = column(u, grid)
        slot = column_slots.get(c)
        out.append(slot)
        if slot is None:
            missing_items[c] = missing_items.get(c, 0) + 1
    return out, missing_items


# ---------------------------------------------------------------- CELL grid (column × row), D-052
#
# The REAL Kenney atlas is 16 vertical strips × 4 horizontal bands (512×512, 32 px strips, 128 px bands; each
# colour family is two adjacent strips). The "8 column" grid above only happens to separate `character-female-a`,
# and even there it is partly WRONG: its columns 5 and 7 merge the top/trouser band (row 2) with the SKIN band
# (row 3), so 86 leg skin faces were painted shirt/trouser colour. For `female-b`/`female-c` it breaks completely
# (dress purple and arm skin share one "column"). Splitting by CELL makes each label one colour family at one
# shade: as clean as the column index, merging nothing.


def cell_at(u: float, v: float, cols: int, rows: int) -> tuple[int, int]:
    """Cell `(column, row counted from the TOP of the image)` of a UV coordinate, clamped to the grid.

    Blender UV has v = 0 at the BOTTOM of the image; rows are counted from the top to match what a person reads when opening the image.
    """
    if cols <= 0 or rows <= 0:
        raise AtlasError(f"grid dimensions must be positive, got {cols}×{rows}")
    return min(cols - 1, max(0, int(u * cols))), min(rows - 1, max(0, int((1.0 - v) * rows)))


def cell_key(k) -> tuple[int, int]:
    """Normalise a cell key to `(column, row)`: accepts "c,r" (YAML/JSON), [c, r] or (c, r).

    Normalise RIGHT HERE rather than trusting the caller: the same "JSON has no numeric keys" lesson as `assign_slots`.
    """
    try:
        if isinstance(k, str):
            c, r = (int(x) for x in k.split(","))
        else:
            c, r = (int(x) for x in k)
    except (TypeError, ValueError) as e:
        raise AtlasError(f"cell key must have the form \"col,row\", got {k!r}") from e
    return c, r


def assign_cell_slots(
    uv_centres: list[tuple[float, float]],
    cols: int,
    rows: int,
    cell_slots: dict,
) -> tuple[list[str | None], dict[tuple[int, int], int]]:
    """Like `assign_slots` but by CELL: `(slot per face, None if the cell is undeclared, {undeclared cell: face count})`.

    `uv_centres` is the (u, v) of each face's CENTRE: the centre is used for the same reason as in `assign_slots`.
    """
    if not cell_slots:
        raise AtlasError("cell_slots is empty — with no cell declared no slot can be split off")
    table = {cell_key(k): v for k, v in cell_slots.items()}
    outer = sorted(k for k in table if not (0 <= k[0] < cols and 0 <= k[1] < rows))
    if outer:
        raise AtlasError(f"cell {outer} is outside the grid {cols}×{rows}")
    out: list[str | None] = []
    missing_items: dict[tuple[int, int], int] = {}
    for u, v in uv_centres:
        c = cell_at(u, v, cols, rows)
        slot = table.get(c)
        out.append(slot)
        if slot is None:
            missing_items[c] = missing_items.get(c, 0) + 1
    return out, missing_items
