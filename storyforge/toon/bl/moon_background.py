"""Backgrounds of the moonlit yard (scene 20: c62 c63 c64) and the early-morning spring field (scene 21: c66 c67). Matches `background_c65`, `background_c15`
of village.py.

One axis through scene 20: house at the left edge, porch, yard, then c7's crescent plot glassy with silver water. In the house only a few pink embers
remain, the field is the brightest place.
The porch in this scene extends `PORCH_SETBACK` units out past the eave drip (where the two sit enjoying the moon), so the roof does not cover the farmer's head.
Anchors are shot coordinates.
"""

import math
import random

import solids
from mathutils import Vector as V
from village import (
    HOUSE_WIDTH,
    PORCH_DEPTH,
    PORCH_HEIGHT,
    SILVER,
    WINDOW,
    YARD,
    MeshBatch,
    Placement,
    ShotFrame,
    _cloud,
    banana_clump,
    broom,
    build_once,
    cast_shadow,
    crescent_field,
    distant_treeline,
    ellipse_points,
    field_rim,
    flat_color,
    grass_tufts,
    ground_slab,
    hills,
    house,
    place_camera,
    scene_lights,
    sky_band,
)

PORCH_SETBACK = 10.0
SILVER_FURROWS = [.9, .78, .66, .54]


def _set_back_house(T, setback=0.0):
    """House frame of village `T`, set back `setback` units behind the porch edge. b = −lui is the porch edge."""
    o = T(0, 0)
    return Placement((0, -setback), T.rotate + 90, (o.x, o.y))


# ───────────────────────── scene 20
def _night_sky_moonlit(cloud_list, k):
    sky_band("sky low", 900, -400, 64, "#8597BF", 3000, 4)
    if cloud_list:
        _cloud(k, "cloud", cloud_list, "#8294BD")


def _dark_house(T, N, setback, jar=False):
    """House with lamps out, door open and dark, a low streak of pink embers in the window; the porch extends forward."""
    house("house", N, "night", door_open=True, jar=jar)
    r = HOUSE_WIDTH / 2 + 1.05  # porch top catches the moon, the riser is dark: one glance shows there is a step to sit on
    MeshBatch(N).add_box((-r, r), (-setback - .05, PORCH_DEPTH), (0, PORCH_HEIGHT + .01)).build("porch front", flat_color("#4E5D8A"), .06)
    MeshBatch(N).add_panel([(-r, -setback - .05, PORCH_HEIGHT + .03), (r, -setback - .05, PORCH_HEIGHT + .03), (r, PORCH_DEPTH, PORCH_HEIGHT + .03), (-r, PORCH_DEPTH, PORCH_HEIGHT + .03)]).build("face porch", flat_color("#A3B1D3"))
    a, w, z, b = WINDOW["a"], WINDOW["width"] / 2, WINDOW["gourd"], PORCH_DEPTH + .75
    MeshBatch(N).add_panel([(a - w, b, z), (a + w, b, z), (a + w, b, z + .55), (a + w * .2, b, z + .85), (a - w, b, z + .5)]).build("coal glow", flat_color("#5E4458"))
    MeshBatch(N).add_panel([(a - w * .3, b - .03, z), (a + w * .55, b - .03, z), (a + w * .4, b - .03, z + .3), (a - w * .1, b - .03, z + .34)]).build("coal red", flat_color("#B8643F"))


def _silver_field(T, yard="#7B8DBA", grain=4, stubble=120, scale=1.0):
    """Harvested field, glassy with silver water. `scale` < 1 pulls the far western bank closer so the whole crescent curve fits in frame."""
    L = T
    T = (lambda x, y, z=0.0: L(x if x < YARD[1] else YARD[1] + (x - YARD[1]) * scale, y, z)) if scale != 1 else L
    ground_slab("ground outside", -500, 500, -60, 300, "#6376A4", -.35)
    crescent_field("field", T, SILVER, SILVER_FURROWS, "#C6D3E0", 1.1, "#8FA2C6", "#7A8DB6", 1.1)
    ys = range(-45, 46, 2)
    MeshBatch(T).add_strip([(-14, y, .04) for y in ys], [(YARD[1] - 1.5 * abs(y / 30) ** 4 + .6, y, .04) for y in ys]).build("yard", flat_color(yard))
    r, ds = random.Random(grain), []
    while len(ds) < stubble:
        x, y = r.uniform(26, 98), r.uniform(-42, 42)
        if ((x - 28) / 74) ** 2 + (y / 43) ** 2 < 1:
            ds.append((T(x, y, .05), r.uniform(.45, .8)))
    grass_tufts("stub stubble", ds, "#A9BAD3", 3, leaves=3)


def _ground_hit(k, p, z):
    """The ray from the camera through `p` meets the undulating ground `z(x, y)` at how many times the camera–p distance."""
    a, b = .05, 6.0
    for _ in range(40):
        m = (a + b) / 2
        q = k.o + (p - k.o) * m
        a, b = (m, b) if q.z > z(q.x, q.y) else (a, m)
    return a


def background_c62(S, t):
    """One axis: dark house at the left edge, porch, yard, silver crescent field opening over the right half. Anchors: `farmer` seat on the porch edge,
    `basket` cosy basket, `ogre` sitting spot in the yard, `moon` moon center (80%, 24%) and `moon_r` its radius."""
    scene_lights(S, 20)
    k = place_camera(S, 13.5, 58, 28, .86)
    z = lambda x, y: .035 * max(0, y - 9)
    T = Placement((0, 3), -17, (k.point_val(.205, .5, y=0).x, 0), z=z)
    N = _set_back_house(T, 6.0)
    tr = k.point_val(.80, .24, y=600)
    R = 656 * k.t * k.aspect / 9.5

    def construct():
        _night_sky_moonlit([(.40, .13, .2, .035), (.86, .10, .2, .03)], k)
        MeshBatch().add_panel(ellipse_points(tr.x, tr.z, R * 1.5, R * 1.5, 640, 64)).build("halo", flat_color("#93A4C9"))
        MeshBatch().add_panel(ellipse_points(tr.x, tr.z, R, R, 600, 64)).build("moon", flat_color("#FFFFFB"))
        hills("mountain", 560, [(-90, 70, 22), (10, 60, 34), (330, 80, 30), (430, 85, 48)], "#7588B2", -200, shoulder=2.8)
        distant_treeline("forest", 330, -420, 420, 9.0, "#6B7EA9", 5, 7, -120, .45)
        _silver_field(T, scale=.31)
        _dark_house(T, N, 6.0, jar=True)
        banana_clump("banana", N(19, 12), 13, "#4F6A83", "#66809A", 3)

    build_once("c62", construct)
    g = MeshBatch()  # the moon's reflection broken into dashes on the water film, straight below the moon; each dash stretches and shifts at its own rhythm
    for i, (fx, fy, w) in enumerate(((.80, .672, .045), (.806, .694, .08), (.795, .720, .055), (.803, .752, .11), (.797, .790, .07), (.80, .838, .13))):
        w *= 1 + .16 * math.sin(2.6 * t + 1.9 * i)
        fx += .004 * math.sin(1.9 * t + 2.3 * i)
        a, b = k.point_val(fx - w / 2, fy, y=40), k.point_val(fx + w / 2, fy, y=40)
        a, b = (k.o + (p - k.o) * _ground_hit(k, p, z) for p in (a, b))
        n, h = 16, .55 + 9 * (.82 - fy)
        g.add_panel([((a.x + b.x) / 2 + (b.x - a.x) / 2 * math.cos(2 * math.pi * i / n), a.y + h * math.sin(2 * math.pi * i / n), .14 + z(0, a.y + h * math.sin(2 * math.pi * i / n))) for i in range(n)])
    g.build("moon water", flat_color("#FFFFFB"))
    b = T(-.8, 3, PORCH_HEIGHT)
    q = V((k.point_val(.455, .5, y=1).x, 1, 0))
    return {"camera": k, "farmer": b, "basket": V(((b.x + q.x) / 2 - 1.2, 4.5, 0)), "ogre": q, "moon": tr, "moon_r": R, "scene": 20, "heading": {"farmer": 50, "ogre": -40}}


def background_c63(S, t):
    """Medium shot of the two slurping porridge. Anchors: `farmer` buttocks on the porch edge, `ogre` sitting spot in the yard, `touch` where the two bowls
    touch against plain sky, `basket` on the far side from the camera."""
    scene_lights(S, 20)
    k = place_camera(S, 3.4, 40, 16.2, .93)
    T = Placement((0, -9), -10, (k.point_val(.335, .5, y=0).x, 0))
    N = _set_back_house(T, 11.0)

    def construct():
        _night_sky_moonlit([], k)
        hills("mountain", 560, [(-300, 70, 26), (60, 80, 16), (300, 90, 26)], "#7588B2", -200, shoulder=2.8)
        distant_treeline("forest", 330, -420, 420, 8.0, "#6B7EA9", 5, 7, -120, .45)
        _silver_field(T)
        _dark_house(T, N, 11.0)

    build_once("c63", construct)
    e = T(0, -9)
    return {"camera": k, "farmer": V((e.x - .8, 0, PORCH_HEIGHT)), "ogre": V((k.point_val(.715, .5, y=.8).x, .8, 0)), "touch": V((k.point_val(.425, .5, y=-1).x, -1.0, 5.9)), "basket": V((k.point_val(.475, .5, y=5.4).x, 5.4, 0)), "scene": 20, "heading": {"farmer": 58, "ogre": -48}}


def background_c64(S, t):
    """c15's exact camera and horizon, now at night and with the porch. Plain sky, no moon, no clouds. Anchors: `farmer` buttocks on the porch edge, `leg`
    the farmer's two feet on the yard, `grab` center of the two hands (same x as c15, lower because he is sitting: lean 12, body height 6.2),
    `ogre` same spot as c15, `basket` set back behind, `farmer_bowl`, `ogre_bowl` where the two bowls go."""
    scene_lights(S, 20)
    k = place_camera(S, 5, 50, 22, .91)
    edge_line = -1.25  # the farmer's hips (set by the grip) are more than half a unit inside the porch edge: really sitting, not squatting
    z = lambda x, y: .02 * max(0, y - 8)
    T = Placement((0, -12), -4, (edge_line, 0), z=z)
    setback = PORCH_SETBACK + 2.75  # porch extended, house still at the left edge
    N = _set_back_house(T, setback)

    def construct():
        _night_sky_moonlit([], k)
        # same hill and treeline shapes as c15 so the two frames overlay exactly
        hills("hill far", 480, [(-300, 190, 20), (-60, 120, 12), (170, 160, 26), (380, 120, 18)], "#7C8FB9")
        hills("hill near", 330, [(-190, 130, 10), (120, 120, 15), (260, 80, 11)], "#7588B2")
        distant_treeline("treeline far", 190, -170, 170, 10.5, "#6B7EA9", 9, 5, animatic=.4)
        _silver_field(T)
        _dark_house(T, N, setback)

    build_once("c64", construct)
    return {"camera": k, "farmer": V((edge_line - .9, 0, PORCH_HEIGHT)), "leg": (V((edge_line + 1.15, .55, 0)), V((edge_line + .85, -.85, 0))), "grab": V((-.7, -.3, 3.9)), "ogre": V((8.6, 1.6, 0)),
            "basket": V((2.15, 7.2, 0)), "farmer_bowl": V((edge_line - 3.0, 1.6, PORCH_HEIGHT)), "ogre_bowl": V((3.5, -2.6, 0)), "scene": 20, "heading": {"farmer": 60, "ogre": -62}}


# ───────────────────────── scene 21
def blossom_tree(item_name, x, y, height, z0=0.0, grain=1, blossom_colors=("#E9A3B4", "#D5839B", "#F4C3CB"), trunk="#8C7458"):
    """Barringtonia tree in pink bloom: short trunk, branches spreading flat, flowers in strings hanging along the branches."""
    r, g = random.Random(grain), MeshBatch()
    g.add_post([V((x, y, z0)), V((x - .03 * height, y, z0 + height * .28)), V((x + .02 * height, y, z0 + height * .55))], [height * .035, height * .026, height * .02], n=9, step_size=3)
    A, B, C = MeshBatch(), MeshBatch(), MeshBatch()
    # crown spread like a torn umbrella: flower clusters of varied size, gaps of sky between them showing the branches
    BLOSSOM_CLUMPS = ((-.44, .70, .13), (-.27, .86, .15), (-.05, .97, .16), (.18, .90, .15), (.40, .76, .14), (.02, .74, .12), (-.20, .62, .09), (.27, .62, .10), (.54, .62, .08), (-.57, .58, .07))
    for i, (u, v, q) in enumerate(BLOSSOM_CLUMPS):
        o = V((x + u * height, y - .02 * i, z0 + v * height))
        angle = V((x + u * height * .12, y, z0 + height * (.36 + .12 * v)))
        g.add_post([angle, angle.lerp(o, .55) + V((0, 0, -.03 * height)), o], [height * .017, height * .012, height * .006], n=6, step_size=3)
        n, p = 48, r.uniform(0, 6)
        edge_line = lambda k, dx, dz, dy, o=o, q=q, p=p, n=n: [
            (o.x + dx + 1.18 * q * k * height * (1 + .10 * abs(math.sin(4.5 * a + p))) * math.cos(a), o.y - dy, o.z + dz * height + q * k * height * .82 * (1 + .10 * abs(math.sin(4.5 * a + p))) * math.sin(a))
            for a in [2 * math.pi * m / n for m in range(n)]]
        for layer_no, k, dx, dz, dy in ((B, 1.0, 0, 0, .1), (A, .86, -.05, .018, .4), (C, .42, -.35, .05, .7)):
            layer_no.add_panel(edge_line(k, dx, dz, dy))
        for _ in range(4):  # hanging flower strings
            a, L = o.x + r.uniform(-.9, .9) * q * height, height * r.uniform(.05, .10)
            t = o.z - q * height * .62
            B.add_panel([(a - .013 * height, o.y - .05, t), (a + .013 * height, o.y - .05, t), (a + .010 * height, o.y - .05, t - L * .7), (a, o.y - .05, t - L), (a - .010 * height, o.y - .05, t - L * .7)])
    g.build(item_name + "·trunk", flat_color(trunk))
    B.build(item_name + "·flower dark", flat_color(blossom_colors[1]))
    A.build(item_name + "·flower", flat_color(blossom_colors[0]))
    C.build(item_name + "·flower bright", flat_color(blossom_colors[2]))


def _lying_hollow(o, k, swatch):
    """Hollow in the grass shaped exactly like the ogre curled up: curved back, the head, two horn knobs. Nobody points it out; a child who sees it
    sees it."""
    n, g = 26, MeshBatch()
    T = lambda x, y: (o.x + x * k, o.y + y * k * 2.6, o.z)  # stretched in depth so the slanted camera still reads the shape
    A, B = [], []
    for i in range(n + 1):
        a = math.radians(-20 + 215 * i / n)
        w = 2.5 * math.sin(math.pi * min(1, .10 + .86 * i / n)) ** .6
        A.append(T((6.2 + w) * math.cos(a), (5.4 + w) * math.sin(a)))
        B.append(T((6.2 - w) * math.cos(a), (5.4 - w) * math.sin(a)))
    g.add_strip(A, B)
    g.add_panel([T(6.9 + 2.5 * math.cos(2 * math.pi * i / 20), -3.6 + 2.5 * math.sin(2 * math.pi * i / 20)) for i in range(20)])
    for s in (-1, 1):
        g.add_panel([T(6.9 + 1.0 * s, -5.4), T(6.9 + 2.3 * s, -8.6), T(6.9 + 2.1 * s, -5.0)])
    g.build("streak lying", flat_color(swatch))


def _spring_field(k, T, N, cloud_list):
    sky_band("sky low", 900, -200, 74, "#F8F7E6", 2600, 5)
    if cloud_list:
        _cloud(k, "cloud", cloud_list, "#FBFBF0")
    hills("hill far", 520, [(-420, 150, 34), (-190, 120, 22), (60, 180, 30), (330, 140, 40)], "#D8E4C8")
    hills("hill near", 400, [(-300, 120, 18), (-20, 130, 14), (240, 110, 20)], "#C2D3B0")
    distant_treeline("treeline far", 230, -260, 260, 11.0, "#AEC492", 14, 5, animatic=.4)
    ground_slab("grass spring", -500, 500, -60, 420, "#A5BD82", -.35)
    crescent_field("field", T, "#A87B55", [.94, .86], "#94673F", 1.5, "#8FAC6C", "#74915A", 1.2)


def ground_shadow(item_name, x, y, width, height):
    """People's shadows on scene 21's brown soil: like `village.cast_shadow` but dark brown, because the scene's shared color turns grey on this soil."""
    cast_shadow(item_name, x, y, width, height, 21, .05)
    solids._ob[item_name].data.materials[0] = flat_color("#865C3B")


def background_c66(S, t):
    """Spring field seen from high up. Anchors: `ogre` standing spot, `arm` where the five fingers of the ogre's RIGHT hand are planted when the furrow
    length is `u`=1, `furrow(fixed_points)` draws five furrows from the lower left edge to the five fingertips (call every
    frame), `heading_pull` pull direction. House, clean yard, two brooms, pink barringtonia at upper left; the ogre's imprint lies on the grass behind
    the bank."""
    c = scene_lights(S, 21)
    k = place_camera(S, 24, 62, 28.5, .70)
    ogre = V((k.point_val(.665, .5, y=0).x, 0, 0))
    T = Placement((58, -8), -50, (4, 4))
    N = _set_back_house(T)

    def construct():
        _spring_field(k, T, N, [(.30, .10, .18, .03), (.80, .08, .2, .035)])
        ys = range(-45, 46, 5)
        MeshBatch(T).add_strip([(-14, y, .04) for y in ys], [(YARD[1] - 1.5 * abs(y / 30) ** 4 + .6, y, .04) for y in ys]).build("yard", flat_color("#F0E2BD"))
        house("house", N, "day", outline=.05, door_open=True)
        broom("broom large", N, -11.0, 4.6, "day", .05)
        p = N(20, 10)
        blossom_tree("patch lip", p.x, p.y, 25, 0, 3)
        r = random.Random(4)
        q = N(20, 4)
        MeshBatch().add_panel([(q.x + 7 * math.cos(a), q.y + 4.5 * math.sin(a), .07) for a in [2 * math.pi * i / 30 for i in range(30)]]).build("shade patch lip", flat_color("#CDBE92"))
        g = MeshBatch()  # pink petals fallen on the yard
        for _ in range(46):
            x, y, s = q.x + r.uniform(-8, 8), q.y + r.uniform(-6, 6), r.uniform(.25, .45)
            g.add_panel([(x - s, y, .1), (x, y - s * .7, .1), (x + s, y, .1), (x, y + s * .7, .1)])
        g.build("petal fallen", flat_color("#E9A3B4"))
        _lying_hollow(k.point_val(.865, .445, z=-.3), 1.15, "#90AB6C")
        grass_tufts("grass bank", [(T(*field_rim(1.02 + r.uniform(0, .08))[r.randrange(24, 70)], 1.2), r.uniform(.9, 1.6)) for _ in range(50)], "#7C9A5E", 3)
        g = MeshBatch()  # damp soil: a few dark patches
        for _ in range(26):
            x, y, s = r.uniform(-24, 26), r.uniform(-16, 18), r.uniform(.5, 1.3)
            g.add_panel([(x + s * math.cos(a), y + s * .45 * math.sin(a), .05) for a in [2 * math.pi * i / 12 for i in range(12)]])
        g.build("ground damp", flat_color("#996B47"))

    build_once("c66", construct)
    # furrows run out to the lower left edge, crosswise to the sun from the left so the ridges have a lit face and a dark face
    d = V((-.80, -.60, 0)).normalized()
    e = V((-d.y, d.x, 0))
    if e.y < 0:
        e = -e
    arm = V((ogre.x - 6.3, -3.2, 0))

    def furrows(fixed_points):
        """Each furrow grows from exactly one fingertip (`fixed_points`: five points)."""
        hollow, bright, shade = MeshBatch(), MeshBatch(), MeshBatch()
        for p in fixed_points:
            o = V((p[0], p[1], 0)) - d * .25
            q = o + d * 60
            m = lambda g, a, b, z, o=o, q=q: g.add_panel([tuple(v + e * w + V((0, 0, z))) for v, w in ((o, a * .5), (o - d * .35, (a + b) / 2), (o, b * .5 + a * .5), (o + d * .8, b), (q, b), (q, a), (o + d * .8, a))])
            m(shade, -.78, -.1, .07)
            m(hollow, -.3, .34, .09)
            m(bright, .32, .74, .11)
        shade.build("furrow shade", flat_color("#8F6240"))
        hollow.build("furrow groove", flat_color("#6F4629"))
        bright.build("furrow ridge", flat_color("#CC9C6E"))

    return {"camera": k, "ogre": ogre, "arm": arm, "furrow": furrows, "heading_pull": -d, "scene": 21, "shade": c["shade"], "heading": {"ogre": -25, "farmer": -25}}


def background_c67(S, t):
    """Level with the ogre's shoulder, plain young sky, treetops of the treeline at the very bottom. No circle at all. Anchors: `ogre` standing spot
    (head in the left half, shoulder with the farmer in the right half)."""
    scene_lights(S, 21)
    k = ShotFrame(S, (0, -40, 11.5), (0, 0, 14.6), 20.6)

    def construct():
        sky_band("sky low", 900, -400, -30, "#F8F7E6", 2600, 5)
        distant_treeline("treeline far", 230, -260, 260, 5.0, "#C2D3B0", 14, 5, -80, .4)

    build_once("c67", construct)
    return {"camera": k, "ogre": V((-2.4, 0, 0)), "scene": 21, "heading": {"ogre": -8, "farmer": 0}}
