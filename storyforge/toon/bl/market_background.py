"""The river market, one corner at two times: scene 9 (c28–c31) and scene 22 (c68, c69). Runs in Blender.

The origin is at the foot of scene 9's pole. On the left (x < 0) is the farmer's stall in roof shade, on the right the ogre's stall in the sun, the camera
side (negative y) is the market ground, the far side is the riverbank with a few boat prows. Scene 22 is the same corner: the shared stall stands exactly
in the empty ground in front of the ogre's stall of the earlier day, the farmer's old roof gets one more, higher fresh leaf sheet to fit the ogre's horns.
Customers and the goat are not in this file: their spots are at the anchors `guest`, `goat`.
"""

import itertools
import math
import random

from solids import V, ellipsoid
from village import (
    MeshBatch,
    ShotFrame,
    _cloud,
    build_once,
    distant_treeline,
    flat_color,
    flat_patch,
    grass_tufts,
    ground_slab,
    ground_spots,
    place_camera,
    scene_lights,
    sky_band,
    thatch_slope,
)

SHADOW_COLOR, SUNLIT_GROUND, EARTH = "#B5AE9E", "#EFE8D2", "#DDD6C2"
BAMBOO = ("#CDB47E", "#A48C5C")
OLD_ROOF, NEW_ROOF = ("#C9BC9A", "#A3977C"), ("#B9BE7A", "#939B5C")
STALL_TOP = 4.6  # stall counter
LOW_PLATFORM = 1.05  # the bamboo platform the ogre sits on behind the leaf stall, so its face clears the leaf hill
SHOW_POLE = (0.0, .8)
FARMER_STALL = {"x": (-21.5, -8.5), "y": (-2.6, 1.0)}
OGRE_STALL = {"x": (7.0, 20.5), "y": (-1.8, 2.2)}
SHARED_STALL = {"x": (-7.5, 13.5), "y": (-9.6, -6.0)}
SHARED_SHOW_POLE = (17.4, -8.6)


# ───────────────────────── market goods
def radish(item_name, ds, outline=.05, leaf=True, swatch=("#F6F3EA", "#D8D3C6")):
    """White radishes: ds = [(center of the bulb shoulder, direction from shoulder to tip, length)]. `leaf`: leaves still on. Returns nothing;
    the whole basket is one mesh."""
    g, h = MeshBatch(), MeshBatch()
    for i, (p, d, L) in enumerate(ds):
        p, d = V(p), V(d).normalized()
        R = L * .2
        g.add_post([p - d * L * .05, p, p + d * L * .12, p + d * L * .4, p + d * L * .7, p + d * L * .9, p + d * L], [R * .3, R * .75, R, R * .93, R * .55, R * .22, R * .05], n=12)
        if leaf:
            u = V((1, 0, 0)) if abs(d.x) < .7 else V((0, 0, 1))
            u = (u - d * u.dot(d)).normalized()
            for k in range(5):
                a = (k - 2) * .42 + .06 * math.sin(i * 3 + k)
                e = -d * math.cos(a) + u * math.sin(a)
                m = d.cross(e) if abs(a) < .01 else e.cross(d).normalized()
                w = e.cross(V((0, 1, 0)) if abs(e.y) < .9 else m).normalized()
                q = p - d * L * .04 + V((0, -.02 * k, 0))
                M = L * (.72 - .07 * abs(k - 2))
                B = [(0, .02), (.25, .035), (.42, .11), (.55, .09), (.7, .15), (.85, .1), (1, .0)]
                h.add_panel([tuple(q + e * M * s + w * M * c) for s, c in B] + [tuple(q + e * M * s - w * M * c) for s, c in B[-2::-1]])
    g.build(item_name, flat_color(*swatch), outline, True)
    if leaf:
        h.build(item_name + "·leaf", flat_color("#7FA85A"), outline * .7)


def woven_basket(item_name, x, y, z, r, height, outline=.05, swatch=("#CDB07A", "#A2875A")):
    """Woven bamboo basket with a flared mouth."""
    n, g = 22, MeshBatch()
    loop = lambda ds: [[(x + q * math.cos(2 * math.pi * j / n), y + q * math.sin(2 * math.pi * j / n), z + h) for j in range(n)] for h, q in ds]
    g.add_loops(loop(((0, r * .74), (height * .5, r * .9), (height * .86, r), (height, r * 1.04), (height, r * .92), (height * .8, r * .86))))
    g.build(item_name, flat_color(*swatch), outline, True)
    g = MeshBatch()
    for h in (.34, .66, .9):
        g.add_loops(loop(((height * h, r * (.74 + .3 * h) + .03), (height * h + .1, r * (.75 + .3 * h) + .03))))
    g.build(item_name + "·slat", flat_color(swatch[1]))


def stall_table(item_name, x, y, outline=.07, z=STALL_TOP, swatch=BAMBOO, batten="#8C7350"):
    """Bamboo stall table: woven top, thick edge, crossed legs. x, y: two ranges."""
    (a, b), (c, d) = x, y
    MeshBatch().add_box((a, b), (c, d), (z - .42, z)).build(item_name + "·face", flat_color("#DCC690", "#B79E67"), outline)
    g, h = MeshBatch(), MeshBatch()
    n = max(2, round((b - a) / 5.5))
    for i in range(n + 1):
        q = a + .55 + (b - a - 1.1) * i / n
        for e in (c + .35, d - .35):
            g.add_post([(q, e, 0), (q, e, z - .4)], [.24, .22], n=8)
    for e in (c + .3, d - .3):
        g.add_post([(a + .3, e, 1.5), (b - .3, e, 1.5)], [.16, .16], n=8)
    g.build(item_name + "·leg", flat_color(*swatch), outline, True)
    for i in range(round((b - a) / .85)):  # bamboo battens on the top and the front edge
        q = a + .45 + .85 * i
        h.add_panel([(q, c - .02, z - .4), (q + .07, c - .02, z - .4), (q + .07, c - .02, z - .02), (q, c - .02, z - .02)])
    h.build(item_name + "·trim", flat_color(batten))


def roof(item_name, x, y, z, height, swatch=OLD_ROOF, outline=.07, grain=2, layer_no=3):
    """Two-slope thatch roof (ridge running along x): x, y are the covered ranges, z the low eave, `height` how much higher the ridge is than the eave."""
    (a, b), (c, d) = x, y
    g, m = MeshBatch(), (c + d) / 2
    thatch_slope(g, a, b, d, z, m, z + height, .55, layer_no, grain + 1)
    thatch_slope(g, a, b, c, z, m, z + height, .55, layer_no, grain)
    g.build(item_name, flat_color(*swatch), outline)
    r, g = random.Random(grain), MeshBatch()
    L = math.hypot(m - c, height)
    ny, nz = -height / L, (m - c) / L
    q = lambda u, v, e: (u, c + (m - c) * v + ny * e, z + height * v + nz * e)
    for i in range(1, layer_no):
        for k in range(round((b - a) * 3.2)):
            u, e = a + .1 + k / 3.2, r.uniform(.02, .09)
            g.add_panel([q(u, i / layer_no + .01, .64), q(u + .25, i / layer_no + .01, .64), q(u + .14, i / layer_no - e, .64)])
    for _ in range(round((b - a) * 2)):
        u, v, e = r.uniform(a + .2, b - .3), r.uniform(.03, .85), r.uniform(.06, .14)
        g.add_panel([q(u, v, .64), q(u + .1, v, .64), q(u + .08, v + e, .64), q(u + .02, v + e, .64)])
    g.build(item_name + "·stalk", flat_color(swatch[1]))
    MeshBatch().add_post([(a - .2, m, z + height + .3), ((a + b) / 2, m, z + height + .2), (b + .2, m, z + height + .3)], [.36, .32, .36], n=10, step_size=3).build(item_name + "·ridgepole", flat_color(*swatch), outline, True)


def column(item_name, ds, outline=.07, swatch=("#B79B6C", "#8C7350"), r=.27):
    """Bamboo posts: ds = [(x, y, height)]."""
    g, h = MeshBatch(), MeshBatch()
    for x, y, z in ds:
        g.add_post([(x, y, -.1), (x, y, z)], [r, r * .88], n=10)
        for k in range(1, int(z / 2.6) + 1):
            h.add_post([(x, y, k * 2.6), (x, y, k * 2.6 + .1)], [r * 1.06, r * 1.06], n=10)
    g.build(item_name, flat_color(*swatch), outline, True)
    h.build(item_name + "·eye", flat_color(swatch[1]), 0, True)


def radish_pile(item_name, x, y, z, layer_tier, grain=1, L=2.1, outline=.05):
    """Radishes stacked on the stall: `layer_tier` = number per layer from the bottom up, tips toward the camera."""
    r, ds = random.Random(grain), []
    for i, n in enumerate(layer_tier):
        for k in range(n):
            ds.append(((x + (k - (n - 1) / 2) * .86 * L / 2.1 + r.uniform(-.06, .06), y + .5 * L - r.uniform(0, .15), z + .42 + .66 * i * L / 2.1), (r.uniform(-.1, .1), -1, -.06), L * r.uniform(.92, 1.06)))
    radish(item_name, ds, outline, False)


def leaf_hill(item_name, x, y, z, width, height, grain=1, outline=.06, swatch=("#86AF5E", "#648E47"), dark_leaf="#5D8743", num=54):
    """Radish-leaf hill: a round many-humped mass, covered outside with long leaves sticking out."""
    r = random.Random(grain)
    n, m, loop = 40, 12, []
    for i in range(m + 1):
        a = math.pi / 2 * i / m
        loop.append([])
        for j in range(n):
            b = 2 * math.pi * j / n
            q = 1 + .07 * math.sin(5 * b + 2 * a) + .05 * math.sin(3 * b - 5 * a + 1)
            loop[-1].append((x + width / 2 * q * math.cos(a) * math.cos(b), y + width * .22 * q * math.cos(a) * math.sin(b), z + height * q * max(math.sin(a), .0) ** .85))
    MeshBatch().add_loops(loop).build(item_name, flat_color(*swatch), outline, True)
    g, h, s = MeshBatch(), MeshBatch(), MeshBatch()
    for i in range(num):
        a, b = r.uniform(.05, 1.35), r.uniform(math.pi * 1.05, math.pi * 1.95)
        p = V((x + width / 2 * .94 * math.cos(a) * math.cos(b), y + width * .22 * math.cos(a) * math.sin(b) - .12, z + height * .92 * math.sin(a) ** .85))
        ng = V((math.cos(b) * math.cos(a) * 1.2, 0, .25 + math.sin(a) + r.uniform(-.5, .2))).normalized()
        L = r.uniform(1.5, 2.4)
        w = V((-ng.z, 0, ng.x)) * L
        t = ng * L
        B = [(0, .03), (.2, .04), (.34, .13), (.46, .1), (.62, .19), (.78, .14), (1, 0)]
        q = V((0, -.012 * i, 0))
        (g if i % 3 else h).add_panel([tuple(p + q + t * u + w * v) for u, v in B] + [tuple(p + q + t * u - w * v) for u, v in B[-2::-1]])
        s.add_panel([tuple(p + q + V((0, -.004, 0)) + t * u + w * v) for u, v in ((.02, .012), (.85, .006), (.85, -.006), (.02, -.012))])
    g.build(item_name + "·leaf", flat_color("#97BE6B"), outline * .7)
    h.build(item_name + "·leaf deep", flat_color(dark_leaf), outline * .7)
    s.build(item_name + "·vein", flat_color("#D3E2A6"))


def show_pole(item_name, x, y, height, hanging="leaf", lean=1, outline=.07, t=0.0):
    """Show pole: a bamboo pole planted in the ground, with a crossbar at the top reaching toward `lean`; hangs one leaf, or one radish with its leaves.
    Returns the hanging point.

    The hanging object sways very gently with t."""
    q = 2.3 * lean
    MeshBatch().add_post([(x, y, -.2), (x + .05, y, height * .5), (x, y, height)], [.24, .21, .17], n=10, step_size=3).add_post([(x - .5 * lean, y, height - .75), (x + q, y, height - .35)], [.13, .1], n=8).build(item_name, flat_color(*BAMBOO), outline, True)
    g = MeshBatch()
    for k in range(1, int(height / 2.8) + 1):
        g.add_post([(x + .03, y, k * 2.8), (x + .03, y, k * 2.8 + .11)], [.255, .255], n=10)
    g.add_post([(x, y, height - .82), (x, y, height - .45)], [.25, .25], n=10)
    g.build(item_name + "·eye", flat_color("#8C7350"), 0, True)
    p = V((x + q * .92, y, height - .38))
    a = .05 * math.sin(1.9 * t) + (.3 * lean if hanging == "leaf" else .05 * lean)
    d = V((math.sin(a), 0, -math.cos(a)))
    MeshBatch().add_post([p, p + d * .7], [.05, .05], n=6).build(item_name + "·string", flat_color("#6C5E4C"))
    p1 = p + d * .7
    if hanging == "leaf":  # one big radish leaf, tipped toward the ogre's stall
        w, L = V((d.z, 0, -d.x)), 3.0
        B = [(0, .03), (.16, .04), (.26, .12), (.36, .09), (.5, .2), (.6, .16), (.74, .22), (.9, .13), (1, 0)]
        MeshBatch().add_panel([tuple(p1 + d * L * u + w * L * v + V((0, -.05, 0))) for u, v in B] + [tuple(p1 + d * L * u - w * L * v + V((0, -.05, 0))) for u, v in B[-2::-1]]).build(item_name + "·leaf", flat_color("#7FA85A"), outline)
        MeshBatch().add_panel([tuple(p1 + d * L * u + w * L * v + V((0, -.12, 0))) for u, v in ((0, .014), (.9, .006), (.9, -.006), (0, -.014))]).build(item_name + "·vein", flat_color("#D3E2A6"))
    else:
        radish(item_name + "·radish", [(p1 + d * 1.9, d, 2.9)], outline, True)
    return p1


def shoulder_pole_set(item_name, x, y, outline=.05, grain=1):
    """A shoulder-pole set someone put down to rest: two baskets, rope slings, the carrying pole laid across."""
    for i, q in enumerate((-2.3, 2.3)):
        woven_basket(f"{item_name}·basket{i}", x + q, y, 0, 1.35, 1.0, outline)
        g = MeshBatch()
        for a in (.6, 2.2, 3.8, 5.4):
            g.add_post([(x + q + 1.35 * math.cos(a), y + 1.35 * math.sin(a), .95), (x + q, y, 3.5)], [.05, .05], n=6)
        g.build(f"{item_name}·strap{i}", flat_color("#8C7350"))
        ellipsoid(f"{item_name}·row{i}", V((x + q, y, .95)), (1.15, 1.15, .7), flat_color(*(("#C97F4B", "#9F5E34") if (i + grain) % 2 else ("#9DB673", "#769053"))), outline=outline)
    MeshBatch().add_post([(x - 3.3, y - .1, 3.35), (x, y - .1, 3.75), (x + 3.3, y - .1, 3.35)], [.12, .17, .12], n=8, step_size=4).build(item_name + "·pole", flat_color(*BAMBOO), outline, True)


def boat(item_name, x, y, z, length, bright=1, outline=.05, swatch=("#8E6B4C", "#6C4F39"), awning=True):
    """Moored boat, upturned prow, with painted boat eyes."""
    loop, N = [], 16
    for i in range(N + 1):
        u = i / N
        w, h = length * .12 * math.sin(math.pi * min(1, .08 + .84 * u)) ** .6, .05 * length + length * .17 * max(0, u - .55) ** 2 * 5 + length * .1 * max(0, .25 - u) ** 1.5 * 4
        c = x + bright * (u - .5) * length
        loop.append([(c, y - w, z + h), (c, y - w * .7, z + h * .35 - .02 * length), (c, y + w * .7, z + h * .35 - .02 * length), (c, y + w, z + h)])
    MeshBatch().add_loops(loop).build(item_name, flat_color(*swatch), outline)
    p = V((x + bright * length * .36, y - length * .115, z + length * .085))
    MeshBatch().add_panel([(p.x + length * .032 * math.cos(a), p.y, p.z + length * .02 * math.sin(a)) for a in [k * math.pi / 8 for k in range(16)]]).build(item_name + "·eye", flat_color("#F4EFE2"))
    MeshBatch().add_panel([(p.x + length * .014 * math.cos(a), p.y - .03, p.z + length * .014 * math.sin(a)) for a in [k * math.pi / 6 for k in range(12)]]).build(item_name + "·pupil", flat_color("#3A3028"))
    if awning:
        g, n = MeshBatch(), 9
        for a, b in ((-.26, .1),):
            A = lambda c, k: (x + bright * c * length, y - length * .11 * math.cos(math.pi * k / n), z + length * .05 + length * .15 * math.sin(math.pi * k / n))
            g.add_strip([A(a, k) for k in range(n + 1)], [A(b, k) for k in range(n + 1)])
            g.add_panel([A(b, k) for k in range(n + 1)])
            g.add_panel([A(a, k) for k in range(n + 1)])
        g.build(item_name + "·snout", flat_color(*OLD_ROOF), outline)


def footprints(item_name, D, swatch="#C2B99F", z=.09, scale=1.0):
    """Human footprints: D = [lists of points (x, y)], each list one path; left and right feet alternate, toes pointing along the direction of travel."""
    g = MeshBatch()
    for P in D:
        P = [V((*p, 0)) for p in P]
        length = [0.0]
        for a, b in itertools.pairwise(P):
            length.append(length[-1] + (b - a).length)
        for k in range(int(length[-1] / (1.75 * scale))):
            s = (k + .5) * 1.75 * scale
            i = max(j for j in range(len(P) - 1) if length[j] <= s)
            t = (P[i + 1] - P[i]).normalized()
            w = V((-t.y, t.x, 0))
            c = P[i] + t * (s - length[i]) + w * (.42 if k % 2 else -.42) * scale
            g.add_panel([tuple(c + (t * .62 * math.cos(a) + w * (.27 + .05 * math.cos(a)) * math.sin(a)) * scale + V((0, 0, z))) for a in [2 * math.pi * q / 14 for q in range(14)]])
            g.add_panel([tuple(c + (t * (.86 + .13 * math.cos(a)) + w * .24 * math.sin(a)) * scale + V((0, 0, z))) for a in [2 * math.pi * q / 10 for q in range(10)]])
    g.build(item_name, flat_color(swatch))


# ───────────────────────── common scenery for both times
def _riverside(k, clouds=((.1, .1, .2, .035), (.55, .07, .24, .04), (.9, .17, .18, .03)), with_boats=True):
    """Market ground, riverbank, moored boats, two distant stalls, nipa palms on the far bank."""
    sky_band("sky low", 900, -60, 70, "#F6F6EA", 2600, 5)
    if clouds:
        _cloud(k, "cloud", clouds, "#F5FAF7")
    distant_treeline("bank opposite far", 330, -420, 420, 24, "#D2E3E2", 3, 10, animatic=.45, leg=-30)
    distant_treeline("bank opposite", 215, -300, 300, 13, "#B9D1D0", 7, 6, animatic=.5, leg=-30)
    ground_slab("ground market", -160, 160, -70, 46, EARTH, 0, None, 10)
    MeshBatch().add_strip([(x, 46 + 1.2 * math.sin(x * .12), 0) for x in range(-160, 161, 5)], [(x, 49 + 1.2 * math.sin(x * .12), -2.2) for x in range(-160, 161, 5)]).build("edge landing", flat_color("#BDB08E"))
    ground_slab("river", -500, 500, 47, 222, "#A9CDC8", -2.0, None, 4)
    r, g = random.Random(5), MeshBatch()
    for _ in range(46):
        x, y, L = r.uniform(-110, 110), 52 + 140 * r.random() ** 1.5, r.uniform(2, 7)
        g.add_panel([(x - L, y, -1.95), (x, y - .35, -1.95), (x + L, y, -1.95), (x, y + .35, -1.95)])
    g.build("wave", flat_color("#D3E8E3"))
    if with_boats:
        boat("ghe 1", -26, 57, -2.0, 25, 1)
    boat("ghe 2", 47, 63, -2.0, 23, -1, swatch=("#7C8C86", "#5E6E69"))
    boat("ghe 3", 82, 60, -2.0, 24, 1)
    boat("ghe 4", -50, 68, -2.0, 24, -1, swatch=("#A57A4F", "#7F5B3A"))
    for i, (x, y, m) in enumerate(((-39, 26, OLD_ROOF), (43, 30, OLD_ROOF))):  # neighbor stall
        column(f"stake far{i}", [(x + a, y + b, 11) for a in (-6, 6) for b in (-3.4, 3.4)], .04, r=.24)
        roof(f"roof far{i}", (x - 7.5, x + 7.5), (y - 5, y + 5), 11, 3.4, m, .045, 4 + i)
        stall_table(f"stall far{i}", (x - 6, x + 6), (y - 2.5, y + 1), .04)
        for j, (a, swatch) in enumerate(((-4, ("#E0A24A", "#B77C32")), (-.6, ("#8FAF62", "#6B8A48")), (3, ("#C9704A", "#9C5034")))):
            ellipsoid(f"row far{i}{j}", V((x + a, y - 1, STALL_TOP + .2)), (1.4, .9, 1.0), flat_color(*swatch), outline=.04)
    grass_tufts("grass landing", [(V((r.uniform(-90, 90), r.uniform(43.5, 46), 0)), r.uniform(1.2, 2.4)) for _ in range(44)], "#8DAA83", 3)


def _leaf_pole(t):
    return show_pole("pole", *SHOW_POLE, 15.2, "leaf", 1, t=t)


def _farmer_stall(deserted=False):
    (a, b), (c, d) = FARMER_STALL["x"], FARMER_STALL["y"]
    column("stake farmer", [(a - 1.2, c - 1.6, 13.4), (b + 1.2, c - 1.6, 13.4), (a - 1.2, d + 5.4, 13.4), (b + 1.2, d + 5.4, 13.4)])
    roof("roof farmer", (a - 2.8, b + 2.8), (c - 3.8, d + 7.4), 13.0, 4.4)
    stall_table("stall farmer", (a, b), (c, d))
    flat_patch("shade roof", [(a - 3.5, -6.6, .04), (a - 1, -8.2, .04), (b + 5.6, -7.6, .04), (-.3, -5.2, .04), (-.1, 2, .04), (-1.2, 9.4, .04), (a - 3, 9.6, .04)], flat_color(SHADOW_COLOR))
    if deserted:  # the market is over: the stall has only two empty baskets
        woven_basket("basket empty 1", a + 3.2, -.8, STALL_TOP, 1.5, 1.1)
        woven_basket("basket empty 2", a + 8.4, -.6, STALL_TOP, 1.35, 1.0)
        return
    radish_pile("pile radish 1", a + 2.6, -1.0, STALL_TOP, (4, 3, 2), 3)
    radish_pile("pile radish 2", b - 2.4, -1.0, STALL_TOP, (4, 3), 5)
    woven_basket("basket radish", a - 2.2, -4.4, 0, 1.7, 1.6)
    radish("radish inside basket", [((a - 2.9 + .75 * i, -4.6 + .35 * (i % 2), 2.75), (.12 * (i - 1), .1, -1), 2.2) for i in range(3)], .05, False)


def _ogre_stall(leaf=1.0):
    (a, b), (c, d) = OGRE_STALL["x"], OGRE_STALL["y"]
    stall_table("stall ogre", (a, b), (c, d))
    ground_spots("patch sun", [(13.0, -13.5, 14.5, 9.6)], SUNLIT_GROUND, .05, 44, 4)
    flat_patch("shade stall ogre", [(a + .4, c + .2, .07), (b + 2.6, c + .2, .07), (b + 3.6, d + .8, .07), (a + 1.6, d + .8, .07)], flat_color(SHADOW_COLOR))
    leaf_hill("hill leaf", (a + b) / 2, .3, STALL_TOP - .05, (b - a - 1.0) * leaf, 2.3 * leaf, 4)
    MeshBatch().add_box((a + .6, b - .6), (d + .5, d + 8.6), (.62, LOW_PLATFORM)).add_box((a + 1.2, a + 1.9), (d + .8, d + 8.2), (0, .62)).add_box((b - 1.9, b - 1.2), (d + .8, d + 8.2), (0, .62)).build("platform low", flat_color("#CDB47E", "#A48C5C"), .07)


FOOTPATHS = [  # footpaths: everyone comes near the ogre's stall and then veers left
    [(26, -21), (20, -16.5), (13, -14), (5, -12.8), (-3, -11.6), (-10, -10)],
    [(14, -22), (11.5, -17.5), (7, -15.3), (0, -14.6), (-7, -13)],
    [(3, -23), (-1, -18.5), (-7, -16), (-13, -13)],
]


# ───────────────────────── background per shot
def _wide_camera(S):
    return place_camera(S, 18, 62, 30, .70, -.4)


def background_c28(S, t):
    """Morning river market, wide shot, camera height 18. Left: the farmer's stall in roof shade; right: the ogre's stall in the sun, empty ground in front.

    Anchors: `farmer`, `ogre` (sitting behind the stall), `guest` (list of (point, heading, cluster 0..2)), `goat_line` (the goat's way at the left edge),
    `star` (leaf hanging point), `table` (counter height), `leaf` (top of the leaf hill)."""
    scene_lights(S, 9)
    k = _wide_camera(S)

    def construct():
        _riverside(k)
        _farmer_stall()
        _ogre_stall()
        footprints("print leg", FOOTPATHS, "#B9AE92", scale=1.4)
        shoulder_pole_set("yoke", -33.5, 7, grain=1)

    build_once("c28", construct)
    guest = [(V((-19.4, -6.4, 0)), 165, 0), (V((-16.6, -7.2, 0)), 190, 0), (V((-10.3, -6.2, 0)), 200, 1), (V((-7.2, -7.4, 0)), 215, 1), (V((-13.4, -11.4, 0)), -70, 2), (V((-3.2, -10.4, 0)), -100, 2)]
    return {"camera": k, "farmer": V((-14.6, 3.0, 0)), "ogre": V((13.8, 6.8, LOW_PLATFORM)), "guest": guest, "goat_line": V((-27, -9, 0)), "star": _leaf_pole(t), "table": STALL_TOP, "leaf": V((13.8, 0, STALL_TOP + 2.4)),
            "empty": V((13, -13, 0)), "scene": 9, "heading": {"farmer": 0, "ogre": 0}}


def _stall_camera(S, x):
    """Camera of c29 and c69: height 8, the ogre at 71% of the frame, left half empty for the goat."""
    return place_camera(S, 8, 44, 21.5, .80, x)


def background_c29(S, t):
    """The ogre's stall, camera height 8, left half of the frame empty for the goat to walk out. Anchors: `ogre`, `goat` (where the goat stands chewing),
    `goat_out` (past the left edge), `leaf_falling` (where the leaf is spat out), `table`, `leaf`."""
    scene_lights(S, 9)
    k = _stall_camera(S, 6.0)

    def construct():
        _riverside(k, ((.16, .16, .22, .035), (.52, .07, .2, .03)))
        _farmer_stall()
        _ogre_stall()
        footprints("print leg", [[(24, -7), (15, -5.6), (7, -5.2), (-2, -5.6), (-12, -6.2)]])

    build_once("c29", construct)
    return {"camera": k, "ogre": V((13.8, 6.8, LOW_PLATFORM)), "goat": V((1.6, -3.4, 0)), "goat_out": V((k.point_val(-.1, .5, y=-3.4).x, -3.4, 0)), "leaf_falling": V((4.8, -3.6, .1)), "star": _leaf_pole(t), "table": STALL_TOP,
            "leaf": V((13.8, 0, STALL_TOP + 2.4)), "scene": 9, "heading": {"ogre": -12, "goat": 90}}


def background_c30(S, t):
    """Over the ogre's shoulder at the farmer standing at the end of the stall, behind him his own closed-down stall, dim and soft. No pole.
    Anchors: `farmer`, `ogre`, `shot` (center of the radish the farmer holds out), `eye_ogre`."""
    scene_lights(S, 9)
    k = ShotFrame(S, (12.6, -20.5, 10.4), (6.9, 1.2, 7.6), 27)

    def construct():
        _riverside(k, (), False)  # a boat eye right next to the radish competes for the eye
        _farmer_stall(True)
        _ogre_stall(.78)

    build_once("c30", construct)
    return {"camera": k, "farmer": V((2.9, 1.0, 0)), "ogre": V((14.6, 3.6, 0)), "shot": V((6.8, -.9, 6.35)), "eye_ogre": V((11.6, 2, 10.6)), "table": STALL_TOP, "scene": 9, "heading": {"farmer": 72, "ogre": -62}}


def background_c31(S, t):
    """Camera angled from the farmer's side: the farmer on the left near the camera, the ogre on the right behind the leaf pile, the ogre's eyes and the
    radish on one diagonal. Anchors: `farmer`, `ogre`, `shot` (the radish), `table`, `leaf`."""
    scene_lights(S, 9)
    k = ShotFrame(S, (-1.5, -33, 9.4), (8.2, 0, 7.0), 30.5)

    def construct():
        _riverside(k, ((.3, .1, .2, .035), (.75, .16, .2, .03)))
        _ogre_stall(.92)
        footprints("print leg", [[(24, -7.6), (16, -6.4), (8, -6.6), (0, -8), (-10, -10)]])

    build_once("c31", construct)
    return {"camera": k, "farmer": V((1.6, -2.4, 0)), "ogre": V((13.8, 6.8, LOW_PLATFORM)), "shot": V((5.9, -2.6, 7.2)), "table": STALL_TOP, "leaf": V((13.8, 0, STALL_TOP + 2.4)), "scene": 9, "heading": {"farmer": 75, "ogre": -30}}


def _shared_stall(handle=True):
    """The shared stall stands in the empty ground of the earlier day: left half the farmer's old roof, right half a new, higher leaf sheet to fit
    the ogre's horns."""
    (a, b), (c, d) = SHARED_STALL["x"], SHARED_STALL["y"]
    g = 2.4  # where the two roofs meet
    column("stake old", [(a - .9, c - 1.4, 13.2), (a - .9, d + 6.6, 13.2), (g, d + 6.6, 13.2)])
    column("stake new", [(b + .9, c - 1.4, 16.3), (b + .9, d + 6.6, 16.3)], swatch=("#C5C083", "#97955A"))
    roof("roof old", (a - 2.4, g + .9), (c - 3.2, d + 8.2), 12.8, 4.0, OLD_ROOF)
    roof("roof new", (g - .3, b + 2.6), (c - 3.4, d + 8.4), 15.9, 3.4, NEW_ROOF, grain=7)
    stall_table("stall shared", (a, b), (c, d))
    flat_patch("shade roof", [(a - 2.6, -13.6, .06), (b + 3.6, -13.8, .06), (b + 6.4, -10, .06), (b + 6.6, 4.6, .06), (a - 1, 4.4, .06)], flat_color(SHADOW_COLOR))
    n = 30
    loop = lambda x, y, ds: [[(x + q * math.cos(2 * math.pi * j / n), y + q * math.sin(2 * math.pi * j / n), z) for j in range(n)] for z, q in ds]
    x, y = PORRIDGE_POT
    MeshBatch().add_loops(loop(x, y, ((STALL_TOP, 1.3), (STALL_TOP + .5, 1.85), (STALL_TOP + 1.6, 2.0), (STALL_TOP + 2.3, 1.75), (STALL_TOP + 2.45, 1.95), (STALL_TOP + 2.6, 1.95), (STALL_TOP + 2.6, 1.65), (STALL_TOP + 2.2, 1.6)))).build("pot", flat_color("#66756B", "#4C5F55"), .07, True)
    MeshBatch().add_panel([(x + 1.62 * math.cos(2 * math.pi * j / n), y + 1.62 * math.sin(2 * math.pi * j / n), STALL_TOP + 2.42) for j in range(n)]).build("porridge", flat_color("#F3EAD2"))
    for i in (-1, 1):
        MeshBatch().add_post([(x + i * 1.85, y - .5, STALL_TOP + 1.7), (x + i * 2.5, y - .3, STALL_TOP + 1.95), (x + i * 1.85, y + .4, STALL_TOP + 1.7)], [.14, .14, .14], n=8, step_size=4).build(f"strap{i}", flat_color("#4C5F55"), .06, True)
    if handle:
        radish_pile("pile radish", a + 2.3, (c + d) / 2 - .2, STALL_TOP, (3, 2), 5, 2.0)
        for i in range(2):  # stacked bowls
            for j in range(3 - i):
                MeshBatch().add_loops(loop(a + 5.6 + i * 1.7, (c + d) / 2 - .4, ((STALL_TOP + .32 * j, .35), (STALL_TOP + .32 * j + .3, .62), (STALL_TOP + .32 * j + .5, .72), (STALL_TOP + .32 * j + .5, .62), (STALL_TOP + .32 * j + .3, .5)))).build(f"bowl{i}{j}", flat_color("#EDE6D6", "#CFC4AE"), .05, True)


PORRIDGE_POT = (10.8, -7.8)  # off to frame right to make room for the empty goat bowl holder


def _ground_c68():
    _shared_stall()
    ground_spots("sun", [(4, -19, 20, 5.2)], SUNLIT_GROUND, .05, 44, 4)
    # where the farmer's old stall stood: four post holes and a patch of trodden earth remain
    ground_spots("ground old", [(-15, -.6, 8.2, 4.2)], "#D3CBB4", .04, 40, 2)
    ground_spots("hole stake", [(x, y, .42, .3) for x in (-22.6, -7.4) for y in (-4.2, 6.4)], "#A79C83", .06)


def background_c68(S, t):
    """Exactly c28's corner and camera: the shared stall in the empty ground of the earlier day, the farmer and the ogre under one roof shade, the radish
    pole out on the right.

    Anchors: `farmer`, `ogre` (sitting behind the stall), `guest` (point, heading, cluster; cluster 1 is the one that can shift in c69), `goat_line`,
    `pot` (pot mouth), `star`, `table`."""
    scene_lights(S, 22)
    k = _wide_camera(S)

    def construct():
        _riverside(k)
        _ground_c68()
        shoulder_pole_set("yoke", -33.5, 7, grain=1)

    build_once("c68", construct)
    p = show_pole("pole", *SHARED_SHOW_POLE, 14.2, "shot", 1, t=t)
    guest = [(V((-12.4, -9.6, 0)), 118, 0), (V((-15.4, -10.8, 0)), 105, 0), (V((-9.8, -12.6, 0)), 140, 0), (V((-.3, -13.4, 0)), 172, 1), (V((2.1, -14.2, 0)), 186, 1), (V((13.4, -13.4, 0)), 215, 2), (V((16.6, -12.8, 0)), 232, 2)]
    return {"camera": k, "farmer": V((-2.4, -3.9, 0)), "ogre": V((8.4, -2.0, 0)), "guest": guest, "goat_line": V((-22, -13, 0)), "pot": V((*PORRIDGE_POT, STALL_TOP + 2.5)), "star": p, "table": STALL_TOP, "scene": 22,
            "heading": {"farmer": -20, "ogre": 0}}


def background_c69(S, t):
    """Same size and camera as c29, but with the shared stall. Anchors: `ogre`, `pot`, `goat` (queuing with a bowl in its mouth), `guest` (the cluster
    hiding the goat at first), `guest_goal` (where the right-hand person of the shifting cluster moves to), `table`."""
    scene_lights(S, 22)
    k = ShotFrame(S, (2.6, -52.0, 8.6), (2.6, -8.0, 7.5), 25.5)

    def construct():
        _riverside(k, ((.16, .12, .22, .035),))
        _ground_c68()

    build_once("c69", construct)
    p = show_pole("pole", *SHARED_SHOW_POLE, 14.2, "shot", 1, t=t)
    guest = [(V((-1.5, -14.3, 0)), 170, 1), (V((1.0, -15.0, 0)), 184, 1), (V((3.4, -14.5, 0)), 194, 1)]
    return {"camera": k, "ogre": V((8.4, -2.0, 0)), "farmer": V((-3.4, -3.9, 0)), "pot": V((*PORRIDGE_POT, STALL_TOP + 2.5)), "goat": V((.2, -11.5, 0)), "leaf_yard": V((13.0, -8.8, STALL_TOP + .3)), "guest": guest, "guest_goal": V((-13.6, -14.6, 0)), "star": p,
            "table": STALL_TOP, "scene": 22, "heading": {"ogre": -14, "farmer": 20, "goat": 90}}


__all__ = ["background_c28", "background_c29", "background_c30", "background_c31", "background_c68", "background_c69", "boat", "footprints", "leaf_hill", "radish", "roof", "shoulder_pole_set", "show_pole", "stall_table", "woven_basket"]
