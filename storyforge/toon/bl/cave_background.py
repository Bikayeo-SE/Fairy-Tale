"""The ogre's cave (scene 12, c39). Runs in Blender.

From left to right: the cave mouth with slanting sun and a straw nest hollowed for exactly one sleeper, the empty jar, the ogre, the ogre's shadow on
the wall, then the radishes drawn in chalk. All the rocks are rounded masses stacked up; the middle of the cave is a smooth wall more than 22 units tall.
The chalk lines are a separate layer, growing with a 0..1 parameter.
"""

import math
import random

from solids import V, _ob, _present, cr, ellipsoid
from stream_background import _clear_material, ogre_jar
from timing import time_marks
from village import (
    MeshBatch,
    bamboo_clump,
    build_once,
    flat_color,
    flat_patch,
    grass_tufts,
    ground_slab,
    ground_spots,
    place_camera,
    scene_lights,
)

WALL_COLOR, WALL_DARK, SHADOW_COLOR, CHALK = "#8E86A3", "#766D8D", "#5C5474", "#F3EFE6"
CAVE_FLOOR, SUNLIT_FLOOR = "#857799", "#CDBFC4"
WALL_Y = 7.0
DOOR = {"x": -19.0, "width": 11.5, "height": 17.0}  # center of the cave mouth on the wall, width, height
RADISH_COLOR = {"x": 15.7, 1: (2.7, 13.2, 2.9), 2: (.55, 20.0, 4.35)}  # centers of the two radishes; each: root tip above the floor, height with leaves, half width


# ───────────────────────── chalk
def _radish_strokes(num):
    """Strokes of radish `num` (1 small, 2 the big outer one), in drawing order: three leaves from right to left (so the hand need not jump), then the
    body going from the left shoulder round to the right, down to the tip, back to the left shoulder."""
    z0, H, w = RADISH_COLOR[num]
    x, b = RADISH_COLOR["x"], H * .775
    P = lambda a, c: (x + a * w, z0 + c * b)
    leaf = lambda a0, a1, dx, dz, r: [P(a0, 1.0), (x + dx * w - r * .55, z0 + b + dz * .55), (x + dx * w, z0 + b + dz), (x + dx * w + r * .45, z0 + b + dz * .5), P(a1, 1.0)]
    q = H * .225
    return [
        leaf(.3, .14, .62, q * .82, -w * .42), leaf(.1, -.1, 0, q, -w * .46), leaf(-.14, -.3, -.62, q * .8, -w * .42),
        *([[P(.95, .66), P(.6, .64), P(.3, .65)], [P(-.86, .42), P(-.55, .4), P(-.3, .41)]] if num == 1 else []),
        [P(-.36, .99), P(0, 1.0), P(.4, .985), P(.82, .92), P(1.0, .78), P(.99, .6), P(.88, .4), P(.62, .21), P(.24, .08), P(.1, -.03), P(-.1, .07), P(-.56, .2), P(-.86, .4), P(-.98, .6), P(-1.0, .78), P(-.8, .92), P(-.36, .99)],
    ]


def _resample_strokes(num, n=46):
    """Spreads each stroke into evenly spaced points; with the cumulative 0..1 distance over the whole figure."""
    ds, length = [], 0.0
    for N in _radish_strokes(num):
        m = n * (3 if len(N) > 6 else 1)
        C = [cr([V((a, 0, c)) for a, c in N], i / m) for i in range(m + 1)]
        L = [0.0]
        for i in range(m):
            L.append(L[-1] + (C[i + 1] - C[i]).length)
        ds.append((C, [length + v for v in L]))
        length += L[-1]
    return [(C, [v / length for v in L]) for C, L in ds]


_stroke_cache = {}


def chalk_tip(num, u):
    """The point on the wall the chalk stub is touching when radish `num` has been drawn to fraction `u` (0..1)."""
    if num not in _stroke_cache:
        _stroke_cache[num] = _resample_strokes(num)
    for C, L in _stroke_cache[num]:
        if u <= L[-1] + 1e-9:
            i = max(0, next((k for k, v in enumerate(L) if v >= u), len(L) - 1) - 1)
            h = max(1e-9, L[i + 1] - L[i])
            p = C[i] + (C[i + 1] - C[i]) * max(0, min(1, (u - L[i]) / h))
            return V((p.x, WALL_Y - .25, p.z))
    p = _stroke_cache[num][-1][0][-1]
    return V((p.x, WALL_Y - .25, p.z))


def chalk_radish(item_name, num, u, swatch=CHALK, thick=.2):
    """Chalk radish on the wall, drawn to fraction `u`. Line width uneven like a child's hand; the vertex count is fixed so it can grow frame by frame."""
    chalk_tip(num, 0)
    g, r = MeshBatch(), random.Random(num * 7)
    for C, L in _stroke_cache[num]:
        p, q = r.uniform(0, 6), r.uniform(0, 6)
        A, B = [], []
        smile = chalk_tip(num, max(L[0], min(L[-1], u)))
        for i, c in enumerate(C):
            t = (C[min(len(C) - 1, i + 1)] - C[max(0, i - 1)]).normalized()
            c = V((c.x, 0, c.z)) if L[i] <= u else V((smile.x, 0, smile.z))
            w = thick * (1 + .22 * math.sin(i * .37 + p) + .16 * math.sin(i * .9 + q)) * (L[i] <= u or L[0] < u)
            m, e = V((-t.z, 0, t.x)), .035 * math.sin(i * .23 + q)
            A.append((c.x + m.x * (w * .5 + e), WALL_Y - .2, c.z + m.z * (w * .5 + e)))
            B.append((c.x - m.x * (w * .5 - e), WALL_Y - .2, c.z - m.z * (w * .5 - e)))
        g.add_strip(A, B)
    g.build(item_name, flat_color(swatch))


# ───────────────────────── the ogre's shadow on the wall
def wall_shadow(item_name, x, height=17.0, lean=0.0, across=0.0, swatch=SHADOW_COLOR):
    """The ogre's soft round shadow on the wall, centered at `x`, horn tips at height `height`. `lean`: lean (units, measured at the head),
    `across`: head shift, to follow the ogre's pose."""
    k = height / 17.0
    trunk = [(-2.3, 0), (-3.4, 1.4), (-3.95, 3.8), (-3.8, 6.2), (-3.2, 8.4), (-2.35, 9.9), (-2.5, 10.9), (-3.9, 11.5), (-3.7, 12.1), (-2.35, 12.2), (-2.4, 13.0), (-3.2, 14.3), (-3.1, 15.6), (-2.45, 15.4), (-1.9, 14.2), (-1.0, 14.1),
            (0, 14.25), (1.0, 14.1), (1.95, 14.4), (2.75, 15.7), (2.5, 16.9), (3.1, 16.8), (3.6, 15.5), (3.1, 13.9), (2.4, 12.9), (2.35, 12.2), (3.7, 12.1), (3.9, 11.5), (2.5, 10.9), (2.35, 9.9), (3.2, 8.4), (3.8, 6.2), (3.95, 3.8), (3.4, 1.4), (2.3, 0)]
    P = [V((a, 0, z)) for a, z in trunk]
    n, R = 150, []
    for i in range(n + 1):
        p = cr(P, i / n)
        z = max(0.0, p.z) * k
        R.append((x + p.x * k + (lean * (z / 14) ** 1.5) + across * max(0, min(1, (z - 9) / 3)), WALL_Y - .1, z))
    flat_patch(item_name, R, flat_color(swatch))


# ───────────────────────── cave
def _stacked_rocks(item_name, ds, swatch, outline=.09):
    """Stacked round rocks: ds = [(x, y, z, rx, rz)]."""
    for i, (x, y, z, a, c) in enumerate(ds):
        ellipsoid(f"{item_name}{i}", V((x, y, z)), (a, min(a, c) * .55, c), flat_color(*swatch), outline=outline, n=36)


def _cave_mouth():
    """The cave mouth looking out: bright sky, rice hills, a bamboo clump. Every patch is clipped to the arch of the opening."""
    x0, r, h, n = DOOR["x"], DOOR["width"] / 2, DOOR["height"], 60
    arch = lambda x: h * max(0.0, 1 - abs((x - x0) / r) ** 2.6) ** (1 / 2.6)
    X = [x0 - r + 2 * r * i / n for i in range(n + 1)]
    y = WALL_Y - .1
    for i, (item_name, swatch, f) in enumerate((
        ("sky outside", "#FBF3DC", lambda x: 99), ("hill outside far", "#D9DDB8", lambda x: 7.4 + 1.3 * math.sin(x * .5 + 1)),
        ("hill outside", "#B9CB8E", lambda x: 5.0 + .7 * math.sin(x * .42 + 3.4)), ("path outside", "#E9DDBB", lambda x: 2.2 + .25 * math.sin(x * .9)),
    )):
        MeshBatch().add_strip([(x, y - .05 * i, 0) for x in X], [(x, y - .05 * i, min(arch(x), f(x))) for x in X]).build(item_name, flat_color(swatch))
    bamboo_clump("bamboo outside", x0 - 1.4, y - .5, 7.4, "#93AD6A", "#7C9258", 4, 6, 3.0, .7)


def _straw_nest(x, y):
    """Straw nest hollowed for exactly one sleeper."""
    r, n = random.Random(8), 44
    rim_height = lambda t: 1.5 + 1.15 * math.sin(t) + .16 * math.sin(3 * t + 1)  # high rim at the back, the front rim pressed low by lying on it
    loop = lambda ds: [[(x + a * (1 + .03 * math.sin(5 * t)) * math.cos(t), y + a * .5 * math.sin(t), h * rim_height(t)) for t in [2 * math.pi * j / n for j in range(n)]] for h, a in ds]
    MeshBatch().add_loops(loop(((0, 5.0), (.45, 5.3), (.85, 4.95), (1.0, 4.3), (.94, 3.8)))).build("nest straw", flat_color("#D9BE82", "#B39760"), .08, True)
    v = loop(((.95, 3.85), (.7, 3.3), (.35, 2.6)))
    MeshBatch().add_strip(v[0] + v[0][:1], v[1] + v[1][:1]).add_panel(v[1]).build("inner nest", flat_color("#94784A"))
    g, h = MeshBatch(), MeshBatch()
    for i in range(110):
        t, a = r.uniform(math.pi * .98, math.pi * 2.02), r.uniform(4.2, 5.3)
        p = V((x + a * math.cos(t), y + a * .5 * math.sin(t) - .3, r.uniform(.1, .95) * rim_height(t)))
        q = r.uniform(-.5, .5) + (0 if r.random() < .5 else math.pi)
        d, L = V((math.cos(q), 0, math.sin(q))), r.uniform(.7, 1.5)
        w = V((-d.z, 0, d.x)) * .055
        (g if i % 2 else h).add_panel([tuple(p - w), tuple(p + d * L), tuple(p + w)])
    g.build("straw bright", flat_color("#F0DCA6"))
    h.build("straw dark", flat_color("#A98B55"))


def background_c39(S, t, drawn1=None, drawn2=None, shadow_x=5.9, shadow_lean=0.0, shadow_shift=0.0, shadow_height=17.0):
    """In the cave, camera level with the ogre's chest, square to the wall. `drawn1`, `drawn2` (0..1) is how far the small and big radishes are drawn;
    if omitted they follow the shot's time.

    Anchors: `ogre` (where it stands to measure its head), `ogre_gohome` (where it stands to draw, right hand reaching the radish), `chalk1`, `chalk2` (points
    where the chalk touches the wall), `gohome1`, `gohome2` (how far each radish is drawn), `shot1_peak`, `shot2_peak` (tops of the two radishes), `wall_y`,
    `jar`, `spot_straw` (straw nest), `shade_x` (the shadow)."""
    scene_lights(S, 12)
    if drawn1 is None:
        drawn1 = time_marks(t, [(0, .93), (.45, 1.0)])
    if drawn2 is None:
        drawn2 = time_marks(t, [(3.1, 0.0), (4.1, .42), (5.1, 1.0)])
    k = place_camera(S, 9.2, 56, 24.2, .875, .3)
    xlu = -11.4

    def construct():
        flat_patch("wall", [(-60, WALL_Y, -1), (60, WALL_Y, -1), (60, WALL_Y, 60), (-60, WALL_Y, 60)], flat_color(WALL_COLOR))
        # big rocks all around, the middle left smooth
        for i, (x, z, a, c) in enumerate(((-7.5, 24, 9.5, 5.5), (6, 26.5, 11, 5.2), (21, 25, 9, 5.6), (28.5, 14, 6.6, 8), (28, 2, 7.5, 7), (-28, 17, 7, 9))):
            ground_spots(f"stone wall{i}", [(x, z, a, c)], "#837A99", 0, 40, i + 3)
            P = [(q.co.x, WALL_Y - .02 - .003 * i, q.co.y) for q in _ob[f"stone wall{i}"].data.vertices]
            flat_patch(f"stone patch{i}", P, flat_color("#837A99"))
            _present.discard(f"stone wall{i}")
        ground_slab("floor", -70, 70, -40, WALL_Y, CAVE_FLOOR, 0, None, 4)
        MeshBatch().add_strip([(x, WALL_Y - .4 - .35 * math.sin(x * .4), .02) for x in range(-50, 51)], [(x, WALL_Y - .05, .25 + .15 * math.sin(x * .7 + 1)) for x in range(-50, 51)]).build("leg wall", flat_color(WALL_DARK))
        _cave_mouth()
        # large and small rocks hugging the cave mouth, then rocks along the top and right edges
        _stacked_rocks("stone door behind ", [(-11.6, 5.9, 9.2, 3.0, 4.2), (-13.4, 5.9, 17.6, 4.4, 3.4), (-21.5, 5.9, 21.4, 6.0, 3.4)], ("#8F85A8", "#6F6688"))
        _stacked_rocks("stone door ", [(-12.2, 5.2, 2.3, 2.5, 3.6), (-13.2, 5.0, 7.0, 1.9, 2.3), (-12.7, 4.8, 11.6, 2.5, 3.1), (-14.9, 4.9, 16.2, 2.9, 2.2), (-19.6, 4.7, 18.6, 3.9, 2.7), (-24.8, 4.9, 15.6, 3.0, 3.4)], ("#A79DBB", "#7A7092"))
        r = random.Random(3)
        upper_part = [(x, WALL_Y - 1.6, 24.6 + r.uniform(-.5, .6) - .9 * abs(x - 5) / 20, r.uniform(3.4, 4.6), r.uniform(1.8, 2.5)) for x in range(-8, 28, 6)]
        _stacked_rocks("stone ceiling ", upper_part, ("#7E7596", "#665D7E"))
        _stacked_rocks("stone right ", [(24.6, 4.4, 1.8, 3.2, 2.5), (25.6, 5, 7.4, 3.0, 3.7), (24.9, 4.8, 13.2, 2.3, 2.6), (25.6, 5, 19.2, 3.4, 4.1)], ("#7E7596", "#665D7E"))
        # slanting sun from the mouth: a streak on the floor, around the jar
        flat_patch("streak sun", [(-24, 6.8, .04), (-13.6, 6.8, .04), (-3.9, -4.6, .04), (-17, -4.6, .04)], flat_color(SUNLIT_FLOOR))
        flat_patch("ray sun", [(-40, 2.5, 18), (-15.4, 2.5, 13.8), (-4.6, 2.5, .1), (-40, 2.5, .1)], _clear_material("#FFF0D2", .13))
        flat_patch("shade jar", [(xlu + 3.1 * math.cos(a) + (2.6 if math.cos(a) > 0 else 0), 1.6 + 1.25 * math.sin(a) - .1, .08) for a in [2 * math.pi * i / 40 for i in range(40)]], flat_color("#6F6386"))
        ogre_jar("jar", (xlu, 1.6, 0))
        flat_patch("shade nest", [(-18.0 + 5.6 * math.cos(a) + .5, .4 + 2.5 * math.sin(a), .07) for a in [2 * math.pi * i / 40 for i in range(40)]], flat_color("#6F6386"))
        _straw_nest(-18.0, .4)
        ground_spots("gravel", [(r.uniform(-8, 21), r.uniform(-7, 5), r.uniform(.25, .6), r.uniform(.12, .25)) for _ in range(26)], "#9489A9", .06, 12, 4)
        grass_tufts("grass door", [(V((x, 5.2, 0)), h) for x, h in ((-13.0, 1.6), (-12.3, 1.1), (-24.0, 1.8))], "#8FA873", 3)

    build_once("c39", construct)
    wall_shadow("shade ogre wall", shadow_x, shadow_height, shadow_lean, shadow_shift)
    chalk_radish("chalk 1", 1, drawn1)
    chalk_radish("chalk 2", 2, drawn2)
    d = lambda num: V((RADISH_COLOR["x"], WALL_Y - .2, RADISH_COLOR[num][0] + RADISH_COLOR[num][1]))
    return {"camera": k, "ogre": V((-2.2, 1.4, 0)), "ogre_gohome": V((6.0, 2.6, 0)), "chalk1": chalk_tip(1, drawn1), "chalk2": chalk_tip(2, drawn2), "gohome1": drawn1, "gohome2": drawn2, "shot1_peak": d(1), "shot2_peak": d(2),
            "wall_y": WALL_Y, "jar": V((xlu, 1.6, 0)), "spot_straw": V((-18.0, .4, 0)), "shade_x": shadow_x, "scene": 12, "heading": {"ogre": 40, "ogre_gohome": 130}}


__all__ = ["background_c39", "chalk_radish", "chalk_tip", "wall_shadow"]
