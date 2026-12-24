"""Backgrounds of scene 6 (rainy field), 7 (night field), 8 (radish bed at dawn): the very field plot of c7, three entirely different skies.
And the rain used throughout the film.

The radish plants, the dry ring of earth, the hoe and the radishes belong to the background; actors change droop and height through the background
function's parameters. Frame percentages are from the left and from the top.
"""

import math
import random

import solids
from solids import V, cr
from village import (
    HOUSE_COLORS,
    WINDOW,
    MeshBatch,
    Placement,
    _cloud,
    bamboo_clump,
    build_once,
    crescent_field,
    distant_treeline,
    ellipse_points,
    field_rim,
    flat_color,
    grass_tufts,
    ground_slab,
    ground_spots,
    house,
    place_camera,
    scene_lights,
    sky_band,
)

INK_COLOR = "#1C130F"  # same ink color as the outlines in solids.py
STORE_DIR, WET = "#D8C39E", "#6B665A"
HOUSE_COLORS["rain"] = {"wall": "#A9AB98", "wall_dark": "#959886", "wood": "#6B7468", "wood_dark": "#5A6359", "roof": "#8B9688", "roof_dark": "#76827A", "porch": "#8F968A", "porch_dark": "#7C847A", "empty": "#4F5A54", "shutter": "#969A84", "shutter_dark": "#7D836F"}


# ───────────────────────── shared rain
def rain(item_name, k, t, swatch, count=110, y=(6, 60), thick=1.0, length=.05, breadth=.0013, fall_speed=1.7, tilt=.1, is_covered=None, keep_clear=(), grain=1):
    """Rain streaks in front of camera `k`, at depths `y`. `day` 0..1: density, may vary with t (rain easing). `length`, `breadth`: streak size relative to
    frame height; `fall_speed`: frame heights per second; `tilt`: streaks slanting left. Where `is_covered(p)` is true the drop is blocked (world point); `keep_clear`:
    frame boxes (x0, y0, x1, y1) the rain may not cross.
    """
    g = MeshBatch()
    for i in range(count):
        r = random.Random(grain * 7919 + i)
        yy, v, ph, ink = r.uniform(*y), fall_speed * r.uniform(.85, 1.15), r.uniform(0, 1.3), r.random()
        n, u = divmod(ph + t * v, 1.3)
        fy, rn = u - .15, random.Random(grain * 104729 + i * 613 + int(n))
        width = 2 * k.f.dot(V((k.o.x, yy, k.o.z)) - k.o) * k.t * k.aspect
        # anchored to the ground: when the camera drifts, the rain drifts the opposite way
        fx = (rn.random() * 1.2 - k.o.x / max(1, width)) % 1.2 - .1 - tilt * fy / k.aspect
        a, b = k.point_val(fx, fy, y=yy), k.point_val(fx + tilt * length / k.aspect, fy - length, y=yy)
        w = k.r * (breadth * width / k.aspect * (.75 + .5 * ink))
        if ink > thick or a.z < 0 or (is_covered and (is_covered(a) or is_covered(b))) or any(x0 < fx < x1 and y0 < fy and fy - length < y1 for x0, y0, x1, y1 in keep_clear):
            b, w = a, V((0, 0, 0))
        g.add_panel([tuple(a - w * .4), tuple(a + w * .4), tuple(b + w), tuple(b - w)])
    g.build(item_name, flat_color(swatch))


def rain_rings(item_name, t, region, swatch, count=26, thick=1.0, r=.8, is_covered=None, grain=1, z=.1, time_span=.42):
    """Drops hitting ground or water: a thin ring spreading and fading. `region`: (x0, x1, y0, y1)."""
    g, N = MeshBatch(), 16
    for i in range(count):
        q = random.Random(grain * 6151 + i)
        ph, ink = q.random(), q.random()
        n, u = divmod(t / time_span * q.uniform(.8, 1.1) + ph, 1)
        q = random.Random(grain * 3571 + i * 389 + int(n))
        x, y = q.uniform(*region[:2]), q.uniform(*region[2:])
        R = r * (.25 + .75 * u) * (0 if ink > thick or (is_covered and is_covered(V((x, y, 0)))) else 1)
        e = R * (1 - .28 * (1 - u))
        V1 = [(x + R * math.cos(2 * math.pi * j / N), y + R * math.sin(2 * math.pi * j / N), z) for j in range(N + 1)]
        V2 = [(x + e * math.cos(2 * math.pi * j / N), y + e * math.sin(2 * math.pi * j / N), z) for j in range(N + 1)]
        g.add_strip(V1, V2)
    g.build(item_name, flat_color(swatch))


# ───────────────────────── radish bed, radish, hoe
def _mix_values(a, b, k):
    x, y = ([int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in (a, b))
    return "#" + "".join(f"{round(p + (q - p) * k):02X}" for p, q in zip(x, y))


def _radish_leaf(g, s, k, p, a, height, droop, y, stroke, breadth=.2):
    """One radish leaf from `p`: `a` splay direction (−1..1), `droop` 0 upright .. 1 flattened. A flat patch gets no `build_mesh` outline, so ink layer `k` is the
    leaf itself swollen by `stroke`, sitting right behind."""
    c, d = height * (1 - .12 * abs(a)), a + droop * .55 * (1 if a >= 0 else -1)
    # fresh: upright then slightly splayed; drooping: the stalk still stands a short way, the blade folds over and the tip dives to the ground
    P = [p, p + V((d * c * .16, 0, c * (.42 - .1 * droop))), p + V((d * c * (.42 + .06 * droop), 0, c * (.82 - .4 * droop))), p + V((d * c * (.62 + .22 * droop), 0, c * (1.02 - .96 * droop)))]
    breadth *= 1 - .32 * droop
    A, B, C, D, E, F, n = [], [], [], [], [], [], 12
    for i in range(n + 1):
        u = i / n
        q, t = cr(P, u), (cr(P, min(1, u + .03)) - cr(P, max(0, u - .03))).normalized()
        m = V((-t.z, 0, t.x)) * height * (.035 + breadth * max(0, math.sin(math.pi * min(1, max(0, u - .2) / .8)) ** .75) * (1.12 if i % 3 == 1 else .95))
        d = m.normalized() * height * .022 * (1 - .7 * u)
        w, z = m.normalized() * stroke, t * stroke * ((i == n) - (i == 0))
        for L, e, dy in ((A, m, 0), (B, -m, 0), (C, d, -.02), (D, -d, -.02), (E, m + w + z, .02), (F, -m - w + z, .02)):
            L.append((q.x + e.x, y + dy, q.z + e.z))
    k.add_strip(E, F)
    g.add_strip(A, B)
    s.add_strip(C, D)


def radish_plant(item_name, p, height=2.4, droop=0.0, swatch=("#6FA04B", "#5B8A42"), near="#B9D08F", grain=1, outline=.045, n=7, shot=0.0):
    """Radish plant at `p`: `n` splayed leaves. `droop` 0..1, may vary with t. `shot` > 0: the white bulb shoulder sticks out of the soil that many units."""
    r, a, b, s, k = random.Random(grain), MeshBatch(), MeshBatch(), MeshBatch(), MeshBatch()
    p, wilt = V(p) + V((0, 0, shot)), round(max(0, min(1, droop)) * 8) / 8 * .7
    swatch, near = [_mix_values(m, "#A3A56A", wilt) for m in swatch], _mix_values(near, "#C9C79B", wilt)
    for i in sorted(range(n), key=lambda i: -abs(i - (n - 1) / 2)):
        u = (i - (n - 1) / 2) / ((n - 1) / 2)
        _radish_leaf(a if i % 2 else b, s, k, p, u + r.uniform(-.1, .1), height * r.uniform(.88, 1.06), droop, p.y - .06 * (n / 2 - abs(i - (n - 1) / 2)) - .01 * i, outline * solids.LINE_THICKNESS[0] * 1.2)
    if shot:
        N = 16
        loop = [[(p.x + q * shot * 1.25 * math.cos(2 * math.pi * j / N), p.y + q * shot * 1.25 * math.sin(2 * math.pi * j / N), p.z - shot * h) for j in range(N)] for q, h in ((.12, -.12), (.7, .0), (.95, .35), (1.0, 1.2))]
        MeshBatch().add_loops(loop).build(item_name + "·radish", flat_color("#F6F1E4", "#D9D2BE"), outline, True)
    if outline:
        k.build(item_name + "·level", flat_color(INK_COLOR))
    b.build(item_name + "·leaf2", flat_color(swatch[1]))
    a.build(item_name + "·leaf", flat_color(swatch[0]))
    s.build(item_name + "·rib", flat_color(near))


def radish_hole(item_name, x, y, r=.75, swatch=("#8A6A4F", "#5E4636", "#D2B592")):
    """The round hole after pulling a radish: heaped earth rim, dark inside, the far inner side one shade lighter."""
    ground_spots(item_name + "·rim", [(x, y, r * 1.55, r * 1.5)], swatch[2], .09, 26, 3)
    MeshBatch().add_panel([(x + r * math.cos(a), y + r * .95 * math.sin(a), .12) for a in [2 * math.pi * k / 28 for k in range(28)]]).build(item_name, flat_color(swatch[0]))
    MeshBatch().add_panel([(x + r * .93 * math.cos(a), y + r * .16 + r * .74 * math.sin(a), .14) for a in [2 * math.pi * k / 28 for k in range(28)]]).build(item_name + "·inner", flat_color(swatch[1]))


def planted_hoe(item_name, x, y, height=7.6, outline=.06):
    """Hoe planted upright in the middle of the bed, blade half buried: the line dividing the two shares."""
    MeshBatch().add_post([(x, y, .2), (x + .05, y, height * .5), (x, y, height)], [.21, .18, .2], n=12, step_size=3).build(item_name + "·shaft", flat_color("#B79B6C", "#8E7550"), outline, True)
    MeshBatch().add_loops([[(x - 1.0, y - .3, 1.5), (x + 1.0, y - .3, 1.5), (x + 1.0, y - .05, 1.5), (x - 1.0, y - .05, 1.5)], [(x - 1.2, y - .6, -.3), (x + 1.2, y - .6, -.3), (x + 1.2, y - .5, -.3), (x - 1.2, y - .5, -.3)]]).build(item_name + "·tongue", flat_color("#8D9298", "#6B7078"), outline)
    MeshBatch().add_box((x - .34, x + .34), (y - .4, y + .35), (1.35, 1.95)).build(item_name + "·ferrule", flat_color("#7A7F86"), outline)
    ground_spots(item_name + "·ground", [(x, y - .4, 2.0, .9)], "#A98B6C", .1, 26, 5)


# ───────────────────────── shared field plot (the very spot of c7)
def _shared_plot(k, m, furrows=True, bamboo=True):
    """Crescent plot seen from exactly c7's spot. `m`: colors sky_low, far1, far2, ground, field, furrow, bank, bank_dark, bamboo, bamboo2, bamboo_trunk, wrist (grass)."""
    T = Placement((82, 0), z=lambda x, y: .036 * max(0, y - 9))
    sky_band("sky low", 900, -40, 78, m["sky_low"], 2600, 5)
    distant_treeline("treeline far", 330, -420, 420, 17, m["far1"], 4, 9, animatic=.4)
    distant_treeline("treeline near", 190, -240, 240, 10.5, m["far2"], 7, 5, animatic=.45)
    ground_slab("ground ground", -500, 500, -60, 420, m["ground"], -.35, T.z)
    crescent_field("field", T, m["field"], [.93, .84, .75, .66, .57, .48, .39, .3, .21] if furrows else (), m["furrow"], 2.1, m["bank"], m["bank_dark"], 1.15)
    if bamboo:
        bamboo_clump("bamboo", -50, 60, 21, m["bamboo"], m["bamboo_trunk"], 2, 9, 1.6)
        bamboo_clump("bamboo small", -36.5, 64, 13, m["bamboo2"], m["bamboo_trunk"], 5, 7, 1.8)
    r = random.Random(8)
    grass_tufts("grass bank", [(T(*field_rim(1.02 + r.uniform(0, .08))[r.randrange(24, 70)], 1.2), r.uniform(1.0, 2.0)) for _ in range(46)], m["grass"], 3)
    return T


def distant_house(k, fx, width, time_of_day="day", lamp_lit=False, y=230.0, z=None):
    """The farmer's house in the distance, front facing the field: center at `fx`, width `width` of the frame. Returns the middle of the window."""
    c = k.point_val(fx, .5, y=y)
    ty = (k.point_val(fx + width, .5, y=y).x - c.x) / 30.0
    z = .036 * (y - 9) - .6 if z is None else z
    g = math.radians(14)
    N = lambda a, b, h=0.0: V((c.x + ty * (a * math.cos(g) - b * math.sin(g)), y + ty * (b * math.cos(g) + a * math.sin(g)), z + ty * h))
    house("house far", N, time_of_day, lamp_lit, 0, jar=False)
    return N(WINDOW["a"], 5, WINDOW["gourd"] + WINDOW["height"] / 2)


RAIN_COLORS = {"sky_low": "#B4C1B7", "far1": "#98A99E", "far2": "#879A8E", "ground": "#7D8472", "field": WET, "furrow": "#5C584E", "bank": "#74897B", "bank_dark": "#5F7266", "bamboo": "#74897B", "bamboo2": "#7F9385", "bamboo_trunk": "#61736A", "grass": "#667B6C"}
NIGHT_COLORS = {"sky_low": "#4A5E92", "far1": "#40537F", "far2": "#34466F", "ground": "#3A4C7A", "field": "#53669A", "furrow": "#485B8D", "bank": "#40537F", "bank_dark": "#34466F", "bamboo": "#2E3E66", "bamboo2": "#34466F", "bamboo_trunk": "#26345A", "grass": "#34466F"}
MORNING_COLORS = {"sky_low": "#F4F6E4", "far1": "#D5DFC2", "far2": "#BACBA3", "ground": "#B5C493", "field": "#BFA282", "furrow": "#A98B6C", "bank": "#A9BC7E", "bank_dark": "#8DA86E", "bamboo": "#8DA86E", "bamboo2": "#9DB57F", "bamboo_trunk": "#748C5A", "grass": "#8DA86E"}


def _zones(ds):
    """Puddles on wet ground, each with a bright streak."""
    ground_spots("puddle", ds, "#8F9C96", .06, 34, 4)
    ground_spots("puddle bright", [(x + a * .2, y + b * .25, a * .5, b * .22) for x, y, a, b in ds], "#C3CEC7", .1, 24, 6)


# ───────────────────────── scene 6
def background_c21(S, t, droop=.85, radish_plants=True):
    """Rain, wide shot. `ogre`: base of the ogre braced on all fours facing left; `farmer`: where he sits under its belly, facing the bed; `thumb`: five radish plants;
    `ring`: (center, rx, ry) dry earth."""
    scene_lights(S, 6)
    k = place_camera(S, 4.4, 38, 20.5, .86)
    loop, R = V((2.6, -.6, .08)), (9.2, 6.4)
    angle = [V((-5.2 + 1.68 * i, -3.7, .1)) for i in range(5)]

    def construct():
        _shared_plot(k, RAIN_COLORS, bamboo=False)
        bamboo_clump("bamboo", -31, 66, 15, RAIN_COLORS["bamboo"], RAIN_COLORS["bamboo_trunk"], 2, 9, 1.8)
        distant_house(k, .055, .085, "rain")
        _cloud(k, "cloud", [(.02, .10, .46, .05), (.42, .055, .5, .05), (.7, .17, .4, .035)], "#9DADA2")
        ground_spots("ground damp", [(loop.x, loop.y, R[0] + 1.0, R[1] + 1.1)], "#8C8069", .06, 56, 2)
        MeshBatch().add_panel([(loop.x + R[0] * math.cos(a), loop.y + R[1] * math.sin(a), .1) for a in [2 * math.pi * i / 64 for i in range(64)]]).build("ground dry", flat_color(STORE_DIR))
        _zones([(-12.6, -3.2, 4.4, 1.9), (14.8, -4.4, 3.4, 1.4), (-17, 7, 4.5, 2.2), (17.5, 9, 5, 2.4), (3, -10.5, 5.2, 1.5)])

    build_once("c21", construct)
    if radish_plants:
        for i, p in enumerate(angle):
            radish_plant(f"mustard{i}", p + V((0, 0, .03)), 2.3, droop[i] if isinstance(droop, (tuple, list)) else droop, grain=i + 1)
    is_dry = lambda p: ((p.x - loop.x) / 10) ** 2 + ((p.y - loop.y) / 7) ** 2 < 1 and p.z < 13
    rain("rain far", k, t, "#C6D0C9", 150, (9, 70), is_covered=is_dry, grain=3)
    rain("rain near", k, t, "#D6DED8", 34, (-13, -7), length=.075, breadth=.0017, fall_speed=2.1, is_covered=is_dry, keep_clear=((.12, .02, .88, 1.0),), grain=5)
    rain_rings("splash", t, (-22, 22, -12, 14), "#B7C2BB", 60, is_covered=lambda p: ((p.x - loop.x) / 10.4) ** 2 + ((p.y - loop.y) / 7.2) ** 2 < 1)
    return {"camera": k, "ogre": V((2.2, .6, 0)), "farmer": V((4.9, -2.6, .1)), "thumb": angle, "ring": (loop, *R), "scene": 6, "heading": {"ogre": -90, "farmer": -80}}


def background_c22(S, t, droop=(.9,) * 5, radish_plants=True, height=(2.5,) * 5):
    """Looking out from under the belly roof. `ogre`: base of the ogre (belly is the ceiling at the top edge); `farmer`: where he sits; `thumb`: five plants;
    `water`: where the stream of water falls from the horn (x, y), outside the dry ring."""
    scene_lights(S, 6)
    k = place_camera(S, 4.4, 36, 13.5, .86)
    angle = [V((-5.0 + 1.5 * i, -3.6, .1)) for i in range(5)]

    def construct():
        _shared_plot(k, RAIN_COLORS, bamboo=False)
        distant_house(k, .1, .12, "rain")
        ground_spots("ground damp", [(6.6, .6, 13.5, 8.2)], "#8C8069", .06, 60, 2)
        MeshBatch().add_panel([(6.6 + 12.5 * math.cos(a), .3 + 7.4 * math.sin(a), .1) for a in [2 * math.pi * i / 72 for i in range(72)]]).build("ground dry", flat_color(STORE_DIR))
        ground_spots("furrow dry", [(-2.0, -3.6, 4.0, 1.0)], "#C6AE87", .13, 44, 3)
        _zones([(-12, 15, 5, 2.2), (9, 19, 7, 2.6), (-8.0, .2, 2.2, .9)])

    build_once("c22", construct)
    if radish_plants:
        for i, p in enumerate(angle):
            radish_plant(f"mustard{i}", p + V((0, 0, .05)), height[i], droop[i], grain=i + 1)
    rain("rain far", k, t, "#D3DCD6", 190, (10, 70), length=.075, breadth=.0019, grain=3)
    rain_rings("splash", t, (-20, 20, 10, 26), "#B7C2BB", 40)
    return {"camera": k, "ogre": V((4.6, 1.8, 0)), "farmer": V((4.3, -2.9, .1)), "thumb": angle, "water": V((-6.9, .1, 0)), "scene": 6, "heading": {"ogre": -90, "farmer": -70}}


def background_c23(S, t):
    """Close on the ogre's face. `ogre`: base of the ogre braced on all fours looking straight into the camera; `expression`: middle of the face; `leaf`: where the leaf tip
    pops in from the bottom edge (the leaf is built by the actor)."""
    scene_lights(S, 6)
    k = place_camera(S, 10.0, 34, 9.6, 1.52)

    def construct():
        sky_band("sky low", 900, -40, 60, "#B4C1B7", 2600, 4)
        distant_treeline("treeline far", 330, -420, 420, 20, "#A3B2A8", 4, 12, animatic=.4)

    build_once("c23", construct)
    rain("rain far", k, t, "#C9D3CC", 60, (14, 60), length=.085, breadth=.002, grain=3, keep_clear=((.27, .0, .73, 1.0),))
    return {"camera": k, "ogre": V((0, 8.3, 0)), "expression": k.point_val(.5, .5, y=0), "leaf": k.point_val(.5, 1.0, y=-1.2), "scene": 6, "heading": {"ogre": 0}}


# ───────────────────────── scene 7
def full_moon(k, fx, fy, r, swatch="#EEF1E2", halo="#5B70A6", y=800):
    """Full moon at (fx, fy), radius `r` relative to frame height, one halo."""
    c, e = k.point_val(fx, fy, y=y), k.point_val(fx, fy - r, y=y)
    R = e.z - c.z
    MeshBatch().add_panel(ellipse_points(c.x, c.z, R * 1.55, R * 1.55, y + 20, 56)).build("halo", flat_color(halo))
    MeshBatch().add_panel(ellipse_points(c.x, c.z, R, R, y, 56)).build("moon", flat_color(swatch))
    MeshBatch().add_panel(ellipse_points(c.x - R * .3, c.z + R * .22, R * .2, R * .17, y - 1)).add_panel(ellipse_points(c.x + R * .28, c.z - R * .3, R * .26, R * .2, y - 1)).build("moon·mark", flat_color("#DDE3D3"))
    return c


def stars(k, ds, swatch="#C3CEEC", y=850):
    g = MeshBatch()
    for fx, fy, q in ds:
        p = k.point_val(fx, fy, y=y)
        g.add_panel(ellipse_points(p.x, p.z, q, q, y, 8))
    g.build("star", flat_color(swatch))


def background_c24(S, t, inhale=0.0):
    """Night, wide shot. `ogre`: base of the curled-up ogre, feet left, head right; `moon`; `night_cloud`: middle of the cloud; `inhale` 0 cloud far off to the left
    .. 1 right by the moon; `spot_door`: the lit window."""
    scene_lights(S, 7)
    k = place_camera(S, 3.0, 44, 19, .84)
    angle = [V((-12.6 + 1.75 * i, -2.6, .1)) for i in range(5)]

    def construct():
        _shared_plot(k, NIGHT_COLORS, bamboo=False)
        bamboo_clump("bamboo", -25, 66, 11, NIGHT_COLORS["bamboo"], NIGHT_COLORS["bamboo_trunk"], 2, 9, 1.8)
        distant_house(k, .085, .105, "night", True)
        full_moon(k, .845, .17, .062)
        stars(k, [(.07, .13, 1.6), (.2, .27, 1.3), (.31, .09, 1.7), (.43, .2, 1.2), (.56, .07, 1.4), (.95, .36, 1.5), (.26, .4, 1.2), (.68, .33, 1.1)])
        ground_spots("ground moon", [(2.5, -1, 16, 6.2)], "#5F73A8", .06, 56, 2)
        r = random.Random(4)
        grass_tufts("grass near", [(V((x, -13 - r.uniform(0, 2), -.1)), r.uniform(1.2, 2.0)) for x in (-17.6, -16.2, -14.6, 14.6, 16, 17.4)], "#2E3E66", 4)

    build_once("c24", construct)
    window_spot = k.point_val(.1, .62, y=0)
    x, z = .33 + .31 * inhale, .215 - .045 * math.sin(math.pi * max(0, min(1, inhale)))
    # the cloud stretches when sucked, rounds up again when blown
    _cloud(k, "cloud snore", [(x, z + .012 * math.sin(t * 2), .185 - .02 * inhale, .068)], "#8C9DCB", 700)
    for i, p in enumerate(angle):
        radish_plant(f"mustard{i}", p, 1.75, .05, ("#4F6F78", "#43616F"), "#7E9BA3", i + 1, .04)
    return {"camera": k, "ogre": V((5.2, 1.2, 0)), "moon": k.point_val(.845, .17, y=800), "night_cloud": k.point_val(x, z - .03, y=700), "spot_door": window_spot, "thumb": angle, "scene": 7, "heading": {"ogre": 90}}


def background_c25(S, t):
    """By the feet. `farmer`: where he stands on the left; `ogre`: base of the curled-up ogre, both feet around 60–75% across; `table_leg`: heel of the near foot
    (ground point)."""
    scene_lights(S, 7)
    k = place_camera(S, 3.4, 34, 13.4, .86)

    def construct():
        _shared_plot(k, NIGHT_COLORS, bamboo=False)
        distant_house(k, .09, .12, "night", True)
        stars(k, [(.06, .16, 1.2), (.24, .08, 1.0), (.42, .2, 1.1), (.55, .07, 1.2)])
        # the earth behind the foot is two shades paler than the foot: three toes can be counted
        ground_spots("ground moon", [(1, 4, 17, 11)], "#7085BC", .06, 56, 2)
        r = random.Random(4)
        grass_tufts("grass near", [(V((x, -8 - r.uniform(0, 1), -.1)), r.uniform(.7, 1.1)) for x in (-12.4, -11.6, -10.6, 11, 12)], "#34466F", 4)

    build_once("c25", construct)
    return {"camera": k, "ogre": V((9.6, 2.4, 0)), "table_leg": V((2.7, -.2, 0)), "farmer": V((-2.6, -.6, 0)), "scene": 7, "heading": {"ogre": 90, "farmer": 75}}


# ───────────────────────── scene 8
def background_c26(S, t, shot=(0, 1, 1), droop=0.0):
    """Pulling a radish, low camera. `hole`: mouth of the hole of the radish being pulled; `farmer`: where he stands left of the hole; `thumb`: three plants on the right;
    `shot` three 0/1 flags for which plants remain (plant 0 is the radish being pulled, built by the actor)."""
    scene_lights(S, 8)
    k = place_camera(S, 2.7, 34, 14.6, .85)
    hole = V((2.2, -.4, .1))
    angle = [hole, V((6.4, -.4, .1)), V((10.4, -.4, .1))]

    def construct():
        _shared_plot(k, MORNING_COLORS, bamboo=False)
        _cloud(k, "cloud", [(.6, .2, .3, .05), (.04, .11, .2, .035)], "#FBFBF0")
        # bed ridges running across the frame
        MeshBatch().add_strip([(x, -2.6, .02) for x in range(-24, 25, 4)], [(x, -1.7, .1) for x in range(-24, 25, 4)]).build("furrow·side", flat_color("#A98B6C"))
        MeshBatch().add_strip([(x, -1.7, .1) for x in range(-24, 25, 4)], [(x, 1.6, .1) for x in range(-24, 25, 4)]).build("furrow·face", flat_color("#CDB08D"))
        for i, x in enumerate((-10.6, -6.4)):
            radish_hole(f"hole old{i}", x, -.4, .95)
        r = random.Random(5)
        ground_spots("clod ground", [(hole.x + r.uniform(-2.4, 2.4), -1.2 + r.uniform(-.4, .4), r.uniform(.14, .3), r.uniform(.1, .2)) for _ in range(9)], "#A07F60", .13, 9, 5)

    build_once("c26", construct)
    radish_hole("hole", hole.x, hole.y, .95)
    for i, p in enumerate(angle):
        if shot[i]:
            radish_plant(f"mustard{i}", p + V((0, 0, .05)), 3.0, droop, grain=i + 3, shot=.45)
    return {"camera": k, "hole": hole, "farmer": V((-2.6, .2, .1)), "thumb": angle, "scene": 8, "heading": {"farmer": 80}}


def background_c27(S, t):
    """The hoe handle stands in the middle. `farmer`: where he stands on the left; `packbasket`: where the basket goes; `ogre`: where it stands on the right, empty sky
    over its head for the leaf pile; `hoe`: foot of the hoe."""

    scene_lights(S, 8)
    k = place_camera(S, 4.6, 44, 24.5, .84)
    ogre, farmer = k.point_val(.74, .5, y=0).x, k.point_val(.265, .5, y=0).x

    def construct():
        _shared_plot(k, MORNING_COLORS, bamboo=False)
        bamboo_clump("bamboo", -58, 66, 17, MORNING_COLORS["bamboo"], MORNING_COLORS["bamboo_trunk"], 2, 9, 1.8)
        _cloud(k, "cloud", [(.12, .17, .24, .04), (.38, .08, .16, .026)], "#FBFBF0")
        ground_spots("ground bright", [(0, 0, 20, 5.2)], "#D3B794", .05, 50, 2)
        for i, x in enumerate((-15.6, -6.8, -3.4, 3.4, 17.2)):
            radish_hole(f"hole{i}", x, 2.4, 1.05)
        planted_hoe("hoe", 0, 0)

    build_once("c27", construct)
    return {"camera": k, "ogre": V((ogre, 0, 0)), "farmer": V((farmer, 0, 0)), "packbasket": V((farmer - 3.2, .4, 0)), "hoe": V((0, 0, 0)), "scene": 8, "heading": {"ogre": -30, "farmer": 50}}
