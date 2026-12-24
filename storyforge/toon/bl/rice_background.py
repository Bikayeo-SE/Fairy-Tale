"""Backgrounds of scene 11 (the seedling corner as a mirror, then a ripe rice field, ONE locked frame) and scene 13 (the harvested crescent tip, far
from the house).

`c35` and `c36` share `_fixed_backdrop`: sky, distant treeline, palmyras, house, bank are the same meshes; only water turns to grass and seedlings to rice.
"""

import math
import random

import solids
from rain_background import INK_COLOR, distant_house
from solids import V, cr
from village import (
    HOUSE_COLORS,
    SCENE_LOOKS,
    MeshBatch,
    _cloud,
    build_once,
    distant_treeline,
    flat_color,
    grass_tufts,
    ground_slab,
    ground_spots,
    palmyra,
    place_camera,
    scene_lights,
    sky_band,
)

RICE, RICE_DARK, STUBBLE_COLOR = "#E3C24F", "#CFA93C", "#C9AE62"
HOUSE_COLORS["spring"] = {"wall": "#DDD2AE", "wall_dark": "#C6BC96", "wood": "#8E8468", "wood_dark": "#776E56", "roof": "#BDB896", "roof_dark": "#9D997B", "porch": "#C6BFA4", "porch_dark": "#A8A189", "empty": "#75786A", "shutter": "#C9BC8C", "shutter_dark": "#A79C70"}


# ───────────────────────── rice
def rice_ear(g, P, thick, grain_size=1.0, n=9, head=.55, y=0.0, puff=0.0):
    """Grains on both sides of the top part (from `head` to 1) of the curved stem `P`, into mesh `g`. `puff`: extra swell on each side, for the ink layer."""
    for i in range(n * 2):
        u = head + (1 - head) * (i // 2) / (n - 1)
        p, t = cr(P, u), (cr(P, min(1, u + .02)) - cr(P, u - .02)).normalized()
        side_dir, L, w = (1 if i % 2 else -1), thick * 2.3 * grain_size, thick * .62 * grain_size
        m = V((-t.z, 0, t.x)) * side_dir
        d = (t * .85 + m * .6).normalized()
        e, c = V((-d.z, 0, d.x)), p + m * thick * .4 - d * puff
        L, w = L + 2 * puff, w + puff * 1.15
        g.add_panel([(q.x, p.y + y - .002 * i, q.z) for q in (c, c + d * L * .3 + e * w, c + d * L * .72 + e * w * .8, c + d * L, c + d * L * .72 - e * w * .8, c + d * L * .3 - e * w)])


def _curved_stem(g, P, w0, w1, n=10):
    C = [cr(P, k / n) for k in range(n + 1)]
    A, B = [], []
    for k, c in enumerate(C):
        t = (C[min(n, k + 1)] - C[max(0, k - 1)]).normalized()
        m = V((-t.z, 0, t.x)) * (w0 + (w1 - w0) * k / n)
        A.append(tuple(c + m))
        B.append(tuple(c - m))
    g.add_strip(A, B)


def rice_patch(item_name, x0, x1, y0, y1, height, swatch=(RICE, RICE_DARK, "#B9A24A"), thick=1.0, grain=1, z=0.0, clump_spacing=1.35, edge_only=False):
    """Ripe rice patch: the inside is one golden block, the outer row is heavy-eared clumps with each branch distinct. Front face at y0, running to y1."""
    r = random.Random(grain)
    k, X = max(8, round((x1 - x0) / clump_spacing)), []
    # inner block: rippled top face, upright face in front
    m = round((x1 - x0) / 1.1)
    X = [x0 + (x1 - x0) * i / m for i in range(m + 1)]
    wave = [height * (.8 + .05 * math.sin(x * .9 + grain) + .05 * math.sin(x * 2.3 + 1)) for x in X]
    if not edge_only:
        MeshBatch().add_strip([(x, y0 + 1.2, z) for x in X], [(x, y0 + 1.2, z + h) for x, h in zip(X, wave)]).build(item_name + "·upright", flat_color(swatch[2]))
        MeshBatch().add_strip([(x, y0 + 1.2, z + h) for x, h in zip(X, wave)], [(x, y1, z + height * .86) for x in X]).build(item_name + "·face", flat_color(swatch[0]))
    leaf, rice_ears, dark, stripe = MeshBatch(), MeshBatch(), MeshBatch(), MeshBatch()
    if not edge_only:  # straw stripes on the upright face, so the patch does not become a wall
        for i in range(round((x1 - x0) * 1.3)):
            x, h, e = r.uniform(x0, x1), height * r.uniform(.35, .78), r.uniform(-.35, .35)
            stripe.add_panel([(x - .07, y0 + 1.15, z), (x + .07, y0 + 1.15, z), (x + e, y0 + 1.15, z + h)])
        stripe.build(item_name + "·stripe", flat_color(swatch[1]))
    for layer_no in range(3):
        for i in range(k):
            if r.random() > thick:
                continue
            x, y = x0 + (x1 - x0) * (i + r.uniform(.1, .9)) / k, y0 + 1.1 - .5 * layer_no + r.uniform(-.1, .1)
            h, s = height * r.uniform(.84, 1.06) * (1 - .07 * layer_no), r.choice((-1, 1, 1))
            P = [V((x, y, z)), V((x + s * h * .03, y, z + h * .55)), V((x + s * h * .13, y, z + h * .96)), V((x + s * h * .34, y, z + h * .8))]
            _curved_stem(leaf, P, .075, .04)
            rice_ear(rice_ears if (i + layer_no) % 3 else dark, P, .16, 1, 7, .62)
            for q in (-1, 1):  # upright leaves
                e = h * r.uniform(.55, .8)
                leaf.add_panel([(x - .1, y + .02, z), (x + q * e * .1, y + .02, z + e * .6), (x + q * e * .3, y + .02, z + e), (x + q * e * .1 + .13, y + .02, z + e * .55), (x + .1, y + .02, z)])
    leaf.build(item_name + "·leaf", flat_color(swatch[2]))
    dark.build(item_name + "·blossom dark", flat_color(swatch[1]))
    rice_ears.build(item_name + "·blossom", flat_color(swatch[0]))


def rice_clump(item_name, base, fingertips, sway=0.0, size=1.0, branches=3, outline=.04, swatch=("#F6CF45", "#E0AE2E", "#A8A24C")):
    """A single clump of rice on its own: grows at `base`, the main ear bowed down with its tip at `fingertips`. `sway` (units): the ear tip swaying.
    Returns {"tip", "head": the bird's perch, top of the arc, "grain": the first grain of the ear, within reach of the bird's beak}."""
    base, fingertips = V(base), V(fingertips) + V((sway, 0, -.12 * abs(sway)))
    s = 1 if fingertips.x > base.x else -1
    leaf, rice_ears, dark, ink, stroke, out = MeshBatch(), MeshBatch(), MeshBatch(), MeshBatch(), outline * solids.LINE_THICKNESS[0] * 1.3, {}
    for i in range(branches):
        q = i / max(1, branches - 1)
        n = fingertips + V((-s * 2.0 * q * size, .25 * i, (1.5 * q - 2.0 * q * q) * size))
        g = base + V((s * (.25 - .3 * q), .25 * i, 0))
        height = n.z + (2.9 - .7 * q) * size
        length = abs(n.x - g.x)
        P = [g, V((g.x + s * length * .04, g.y, base.z + (height - base.z) * .55)), V((g.x + s * length * .42 + sway * .3, g.y, height)), V((g.x + s * length * .84 + sway * .7, g.y, n.z + 1.6 * size)), n]
        beyond = [q + V((0, .06, 0)) for q in P]
        _curved_stem(ink, beyond, .13 * size + stroke, .06 * size + stroke, 24)
        rice_ear(ink, beyond, .27 * size, 1, 9, .62, puff=stroke)
        _curved_stem(leaf, P, .13 * size, .06 * size, 24)
        rice_ear(dark if i == 1 else rice_ears, P, .27 * size, 1, 9, .62, -.02)
        if i == 0:
            out = {"tip": n, "head": cr(P, .5) + V((0, 0, .1)), "grain": cr(P, .605)}
    for q, h in ((-1, .5), (1, .42), (-1, .32)):
        e = (fingertips.z - base.z + 2) * h
        leaf.add_panel([tuple(base + V(p)) for p in ((-.16, .6, 0), (q * e * .14 - .14, .6, e * .62), (q * e * .42, .6, e), (q * e * .16 + .16, .6, e * .55), (.16, .6, 0))])
    ink.build(item_name + "·level", flat_color(INK_COLOR))
    leaf.build(item_name + "·trunk", flat_color(swatch[2]))
    dark.build(item_name + "·blossom dark", flat_color(swatch[1]))
    rice_ears.build(item_name + "·blossom", flat_color(swatch[0]))
    return out


def stubble(item_name, ds, swatch=STUBBLE_COLOR, grain=1, outline=0.0, leaf=5):
    """Harvested stubble: short flat-cut stalks. ds = [(x, y, height)]."""
    r, g = random.Random(grain), MeshBatch()
    for x, y, h in ds:
        for i in range(leaf):
            u = (i - (leaf - 1) / 2) * .16
            c, d = h * r.uniform(.75, 1), u * 1.6 + r.uniform(-.05, .05)
            g.add_panel([(x + u - .06, y - .01 * i, 0), (x + u + .06, y - .01 * i, 0), (x + d + .06, y - .01 * i, c), (x + d - .06, y - .01 * i, c + .05)])
    g.build(item_name, flat_color(swatch), outline)


# ───────────────────────── scene 11
def _fixed_backdrop(k):
    """The part that does NOT change between c35 and c36: sky, distant treeline, palmyras, house, bank. Returns where the bank starts (x)."""
    sky_band("sky low", 900, -40, 70, "#E8F4EE", 2600, 4)
    _cloud(k, "cloud", [(.05, .12, .22, .035), (.33, .2, .13, .024)], "#F6FBF6")
    distant_treeline("treeline far", 420, -520, 520, 15, "#C4DFD6", 4, 10, animatic=.4)
    distant_treeline("treeline near", 240, -300, 300, 10, "#A9CDBE", 7, 6, animatic=.45)
    for i, (fx, h) in enumerate(((.042, 34), (.068, 28), (.096, 37))):
        palmyra(f"palmyra nut {i}", V((k.point_val(fx, .5, y=170).x, 170, 0)), h, "#8A9A82", "#86A97E", "#6F9169", (0, .06, -.02)[i], i + 2, .7)
    distant_house(k, .163, .07, "spring", y=210, z=0)
    distant_treeline("bush around house", 205, k.point_val(.108, .5, y=205).x, k.point_val(.128, .5, y=205).x, 7, "#8FB48A", 3, 3.4, animatic=.3)


def _dry_bank(k):
    """Dry crescent bank, taking the right two thirds; the front edge straight, sloping down to the water surface at y = 0."""
    x0 = k.point_val(.355, .5, y=0).x
    X = [x0 + (44 - x0) * (i / 40) ** 1.5 for i in range(41)]
    beyond = lambda x: 7.4 * (1 - max(0, 1 - (x - x0) / 9) ** 2) ** .5  # rounded tapering end of the bank
    MeshBatch().add_strip([(x, 0, -.05) for x in X], [(x, min(.45, beyond(x)), .3 * min(1, beyond(x))) for x in X]).build("bank·side", flat_color("#A89A72"))
    MeshBatch().add_strip([(x, min(.45, beyond(x)), .3 * min(1, beyond(x))) for x in X], [(x, beyond(x) + .01, .32 * min(1, beyond(x))) for x in X]).build("bank·face", flat_color("#C9BC93"))
    MeshBatch().add_strip([(x, 1.3 + .3 * math.sin(x), .34) for x in X[8:]], [(x, 4.6 + .4 * math.sin(x * .7), .34) for x in X[8:]]).build("bank·path", flat_color("#D8CCA6"))
    r = random.Random(3)
    grass_tufts("grass bank", [(V((x, 6.4 + r.uniform(-.5, .7), .3)), r.uniform(.7, 1.2)) for x in [x0 + 5 + r.uniform(0, 34) for _ in range(34)]], "#8FAE72", 3)
    return x0


def _frame_scene11(S):
    scene_lights(S, 11)
    return place_camera(S, 7.0, 46, 23.0, .775)  # the ogre walking stooped fits the frame, with 5 units of water left below the heels for the reflection


def background_c35(S, t):
    """Flooded spring field. `ogre`: center of the path on the bank (z of the bank top; walk within `ogre_x`), heels close to the water's edge; `farmer`: where the
    first clump is planted, each next clump `farmer_lui` back; `cheek`: clumps already planted (the middle row left empty from `farmer` rightward).

    Mirror: the water surface is the plane z = `water_z`, the bank edge is the line y = `edge_y`, from x = `edge_x` rightward; water covers everything from
    that edge to the bottom of the frame.
    """
    k = _frame_scene11(S)
    x0 = k.point_val(.355, .5, y=0).x

    def construct():
        _fixed_backdrop(k)
        ground_slab("water", -300, 300, -60, 200, "#CDE6E2", 0)
        ground_slab("field behind", -300, 300, 120, 240, "#B9D8B4", .05)
        for i, y in enumerate((16, 34, 62)):  # thin plot bank at the back
            MeshBatch().add_strip([(-200, y, .05), (200, y + 3, .05)], [(-200, y + .9 + i * .5, .5), (200, y + 3.9 + i * .5, .5)]).build(f"bank plot {i}", flat_color("#9FC58A"))
        ground_spots("sky inside water", [(-13, 24, 8, 2.4), (20, 26, 12, 2.6), (-30, 45, 12, 5)], "#E3F3EF", .03, 40, 5)
        r = random.Random(6)
        grass_tufts("seedling behind", [(V((x + r.uniform(-.3, .3), y, 0)), r.uniform(1.0, 1.4)) for y in (9.5, 12.5, 19, 22.5, 26, 30) for x in [q * (2.0 + y * .02) - 40 for q in range(40)] if y > 15 or x < x0 - 1 or x > x0 + 3], "#8FBF6E", 6, leaves=4)
        _dry_bank(k)
        for i, (x, y, L) in enumerate(((x0 + 3, -9, 5), (x0 - 9, -12, 6), (17, -7, 4.5), (9, -14, 6), (-21, -5, 4))):
            MeshBatch().add_panel(_glint(x, y, L)).build(f"ripple{i}", flat_color("#E6F5F2"))

    build_once("c35", construct)
    bx = k.point_val(.3, .5, y=-3).x
    seedlings = [V((bx - 2.9 - 1.75 * i, y, 0)) for y in (-1.9, -6.0) for i in range(-1, 6)] + [V((bx - 2.9 - 1.75 * i, -3.95, 0)) for i in range(6)]
    r = random.Random(9)
    grass_tufts("seedling front", [(p + V((r.uniform(-.2, .2), 0, 0)), r.uniform(1.3, 1.6)) for p in seedlings], "#7DB25A", 9, .035, 5)
    return {"camera": k, "ogre": V((k.point_val(.7, .5, y=.9).x, 2.6, .32)), "ogre_x": (x0 + 7.5, 16.5), "farmer": V((bx, -3.4, -.5)), "farmer_lui": V((1.75, 0, 0)), "cheek": seedlings, "water_z": 0.0, "edge_y": 0.0, "edge_x": x0, "scene": 11,
            "heading": {"ogre": -90, "farmer": -75}}


def _glint(x, y, L):
    n = 14
    return [(x + L * math.cos(a) / 2, y + .11 * math.sin(a), .04) for a in [2 * math.pi * i / n for i in range(n)]]


def background_c36(S, t, sway=None):
    """Same frame as c35, the rice now ripe. `ogre`: base of the ogre lying flat on the bank, head to the left; `ear`: where its ear presses the ground;
    `shade`: tip of the rice ear over its head; `farmer`: where he stands to poke; `farmer_lui`: where he tiptoes back to."""
    k = _frame_scene11(S)
    sway = .22 * math.sin(t * 1.9) if sway is None else sway

    def construct():
        _fixed_backdrop(k)
        ground_slab("ground dry", -300, 300, -60, 240, "#B9BE84", 0)
        ground_spots("grass low", [(-14, -6, 9, 2.6), (6, -9, 13, 3.4), (22, -5, 9, 2.2), (-26, -11, 8, 3)], "#A6B473", .03, 44, 5)
        rice_patch("rice behind far", -110, 110, 60, 200, 5.6, ("#E9CF6B", "#DDBB52", "#C9B25C"), .8, 4, clump_spacing=2.6)
        rice_patch("rice behind", -46, 48, 17, 58, 5.2, grain=2)
        _dry_bank(k)
        r = random.Random(4)
        grass_tufts("grass front", [(V((r.uniform(-26, 26), r.uniform(-15, -1.5), 0)), r.uniform(.5, .9)) for _ in range(46)], "#8FA35E", 8, leaves=4)
        ground_spots("mark cracked", [(q, y, 1.6, .1) for q, y in ((-8, -4), (12, -6.5), (-19, -8), (1.5, -12), (20, -11))], "#9CA06C", .05, 12, 6)

        # the farmer's rice in the plot right in front of the camera: exactly where c35's water was, filling the lower half without hiding anyone's feet
        rice_patch("rice front", -16, 16, -23.5, -21.5, 2.45, ("#D9B345", "#C49A35", "#A98E3C"), .95, 7, clump_spacing=.62)

    build_once("c36", construct)
    xt = k.point_val(.475, .5, y=3).x
    fingertips = V((xt - .6, 3.0, 8.5))
    K = rice_clump("clump rice", (xt + 5.6, 7.4, .3), fingertips, sway, 1.5)
    return {"camera": k, "ogre": V((xt + 7.6, 3.0, .32)), "ear": V((xt, 3.0, .5)), "shade": K["tip"], "farmer": V((xt - 7.0, .8, 0)), "farmer_lui": V((xt - 12.8, .8, 0)), "scene": 11, "heading": {"ogre": -90, "farmer": 80}}


def background_c37(S, t, sway=0.0):
    """Close on the ogre's cheek on the dry bank. `ogre`: base of the ogre lying flat (pose "prone"), head left; `shade`: ear tip beside its ear;
    `head`, `grain`: where the bird perches, the grain it pecks (dipping with `sway`)."""
    scene_lights(S, 11)
    k = place_camera(S, 3.6, 40, 12.4, .935)

    def construct():
        sky_band("sky low", 900, -40, 46, "#E8F4EE", 2600, 4)
        distant_treeline("treeline far", 420, -520, 520, 13, "#C4DFD6", 4, 10, animatic=.4)
        ground_slab("field far", -300, 300, 9, 400, "#E3CC76", 0)
        rice_patch("rice behind", -34, 34, 34, 70, 3.6, ("#EBD57C", "#DFC263", "#CDB766"), .9, 3, clump_spacing=1.8)
        ground_slab("bank dry", -40, 40, -20, 10, "#C9BC93", 0)
        ground_spots("bank bright", [(0, 0, 14, 4.2)], "#D8CCA6", .05, 50, 3)
        r = random.Random(4)
        grass_tufts("grass behind", [(V((r.uniform(-16, 16), r.uniform(7.5, 10), 0)), r.uniform(.7, 1.2)) for _ in range(30)], "#8FAE72", 5)
        grass_tufts("grass near", [(V((x, -5.4, 0)), r.uniform(.6, .9)) for x in (-10.6, -9.7, -8.8, 9.4, 10.4)], "#8FA35E", 8, leaves=4)

    build_once("c37", construct)
    q = V((k.point_val(.55, .5, y=0).x + 6.0, 0, 0))
    K = rice_clump("clump rice", (q.x - 13.3, -5.0, 0), (q.x - 5.4, -3.4, 6.25), sway, .74)
    return {"camera": k, "ogre": q, "shade": K["tip"], "head": K["head"], "grain": K["grain"], "scene": 11, "heading": {"ogre": -70}}


# ───────────────────────── scene 13
def _last_standing_rice(k, rice_distance, rice_height=6.0, grain=2):
    """Field end far from home: the harvested stretch in front, a patch of rice still standing at y = `rice_distance`, tiny palmyras at the left edge,
    no house in sight."""
    sky_band("sky low", 900, -40, 70, "#FDFAEE", 2600, 4)
    distant_treeline("treeline far", 420, -520, 520, 16, "#EFE4B4", 4, 10, animatic=.4)
    distant_treeline("treeline near", 240, -300, 300, 10.5, "#E3D7A0", 7, 6, animatic=.45)
    for i, (fx, h) in enumerate(((.035, 30), (.058, 25))):
        palmyra(f"palmyra nut {i}", V((k.point_val(fx, .5, y=200).x, 200, 0)), h, "#C6B98A", "#C3BC82", "#ADA76E", (0, .06)[i], i + 2, .7)
    ground_slab("field harvested", -300, 300, -60, 300, "#D9C07A", 0)
    rice_patch("rice upright", -60, 60, rice_distance, rice_distance + 90, rice_height, grain=grain)


def _harvested_ground(bright, r0, keep_clear, grain=5, y=(-14, 13), n=130, x=26):
    """Smooth light earth around the pulling spot, stubble in rows elsewhere. `keep_clear`: (x, y, radius) with no stubble."""
    ground_spots("ground bright", [(*bright, *r0)], "#EBD9A0", .04, 56, 2)
    r, ds = random.Random(grain), []
    for i in range(n):
        p = (r.uniform(-x, x), round(r.uniform(*y) / 2.2) * 2.2)
        if all(((p[0] - a) / c) ** 2 + ((p[1] - b) / c) ** 2 > 1 for a, b, c in keep_clear):
            ds.append((*p, r.uniform(.7, 1.05)))
    stubble("stub stubble", ds, "#C2A24E", grain)
    ground_spots("straw scrap", [(r.uniform(-x, x), r.uniform(y[0], 6), r.uniform(.4, .8), .06) for _ in range(40)], "#CBAE62", .07, 8, 7)


def root_hole(item_name, x, y, r=.42):
    """The little hole left by the root tuft: earth rim, dark inside, so it still reads as a clear dot from a high camera."""
    ground_spots(item_name + "·rim", [(x, y, r * 1.9, r * 1.8)], "#C9A765", .08, 24, 3)
    MeshBatch().add_panel([(x + r * math.cos(a), y + r * .95 * math.sin(a), .11) for a in [2 * math.pi * i / 26 for i in range(26)]]).build(item_name, flat_color("#5E4430"))


def background_c40(S, t, keep_stubble=True):
    """Ripe field, the ogre winding up. `ogre`: where it stands; `angle`: the stubble it pinches (ground point; top 1.5 high); `farmer`: where he takes shelter;
    the ogre's right side left empty for the fall."""
    scene_lights(S, 13)
    k = place_camera(S, 4.2, 44, 22.5, .87)
    base = V((k.point_val(.47, .5, y=-1.2).x, -1.2, 0))

    def construct():
        _last_standing_rice(k, 15, 6.2)
        _harvested_ground((base.x + 2, -.6), (13, 4.6), [(base.x + 3, -.6, 11.5)])

    build_once("c40", construct)
    if keep_stubble:
        stubble("stub pulled", [(base.x, base.y, 2.3), (base.x + .15, base.y - .1, 2.0)], "#E0BA4A", 3, .035, 8)
    return {"camera": k, "ogre": V((base.x + 6.2, 0, 0)), "angle": base, "farmer": V((k.point_val(.17, .5, y=0).x, 0, 0)), "scene": 13, "heading": {"ogre": -70, "farmer": 60}}


def background_c41(S, t):
    """Camera pulled well back, high. `ogre`: where it flops down (about 40% of the frame height); `hole`: the little hole in the empty ground; `farmer`: where he
    stands on the left; `root`: where the root tuft is held up, right against the sky."""
    scene_lights(S, 13)
    k = place_camera(S, 10.0, 62, 33.0, .8)
    hole = V((k.point_val(.5, .5, y=-3).x, -3.0, 0))

    def construct():
        _last_standing_rice(k, 34, 5.4)
        _harvested_ground((hole.x + 2, -1), (21, 11.5), [(hole.x + 2, -1, 20)], y=(-24, 31), n=300, x=42)
        root_hole("hole", hole.x, hole.y, .8)

    build_once("c41", construct)
    return {"camera": k, "ogre": V((hole.x + 10.5, 0, 0)), "hole": hole, "farmer": V((k.point_val(.22, .5, y=0).x, 0, 0)), "root": V((hole.x + 6.6, -2.0, 13.4)), "scene": 13, "heading": {"ogre": -40, "farmer": 70}}


def background_c42(S, t):
    """Close on the sitting ogre. `ogre`: where it sits; `root`: where the root tuft is held against the sky, left of the face; `hole`: the little hole at the lower
    left corner, visible when the ogre bends."""
    scene_lights(S, 13)
    k = place_camera(S, 8.4, 36, 14.6, .95)
    hole = V((k.point_val(.2, .8, z=0).x, k.point_val(.2, .8, z=0).y, 0))

    def construct():
        _last_standing_rice(k, 44, 4.4)
        _harvested_ground((hole.x + 6, hole.y + 2), (16, 7.5), [(hole.x + 6, hole.y + 2, 14)], y=(-10, 40), n=200, x=30)
        root_hole("hole", hole.x, hole.y, .75)

    build_once("c42", construct)
    return {"camera": k, "ogre": V((k.point_val(.66, .5, y=0).x, 0, 0)), "root": k.point_val(.37, .3, y=-3.0), "hole": hole, "scene": 13, "sky": SCENE_LOOKS[13]["sky"], "heading": {"ogre": -30}}
