"""Evening field backgrounds: scene 2 (c4 c5 c6 c8), scene 3 (c9 c10 c11 c12 c13), scene 4 (c14 c16). Matches `background_c7`, `background_c15` of village.py.

One field plot, three standing spots. Scene 2 stands exactly at c7's spot, scene 4 exactly at c15's, scene 3 is the same plot with the camera turned
toward the house.
The sun is always low from the right out of frame, shadows fall left, the sun is not drawn. All anchors are shot coordinates, ground at z = 0 where
people stand.
"""

import math
import random

import solids
from mathutils import Matrix
from mathutils import Vector as V
from timing import smooth_step, time_marks
from village import (
    YARD,
    MeshBatch,
    Placement,
    ShotFrame,
    _cloud,
    _outer_ground,
    bamboo_clump,
    banana_clump,
    build_once,
    crescent_field,
    distant_treeline,
    field_rim,
    flat_color,
    grass_tufts,
    ground_spots,
    hills,
    hoe,
    house,
    place_camera,
    scene_lights,
    sky_band,
)

FARMER_C7 = -11.79  # where the farmer stands in c7 (c7 shot coordinates); c7's origin is village point (82, 0)
FURROWS = [.93, .84, .75, .66, .57, .48, .39, .3, .21]


# ───────────────────────── scene 2: exactly c7's land and sky
def _evening_sky(k, brow):
    sky_band("sky low", 900, -40, 78, "#FAE6BC", 2600, 5)
    if brow:
        _cloud(k, "cloud", brow, "#FBEBC9")
    hills("hill far", 480, [(-420, 150, 26), (-250, 90, 18), (60, 210, 21), (330, 120, 30), (450, 160, 22)], "#DDBFB4")
    hills("hill near", 330, [(-330, 130, 17), (-40, 120, 11), (190, 90, 15), (330, 110, 21)], "#C6A6A9")


def _field_c7(T, W, grain=8):
    """c7's field, bank, bamboo. `T` is the village, `W` brings c7 shot coordinates into this shot."""
    distant_treeline("treeline far", 170, -230, 230, 11.5, "#A9A884", 4, 5, animatic=.35)
    _outer_ground(T, "#BDB183")
    crescent_field("field", T, "#C8B092", FURROWS, "#B1967A", 2.1, "#A7AE74", "#808A58", 1.15)
    for item_name, x, y, height, leaf, trunk, h, n in (("bamboo", -50, 60, 21, "#7E9160", "#667449", 2, 9), ("bamboo small", -36.5, 64, 13, "#8D9D6B", "#707D50", 5, 7)):
        p = W(x, y)
        bamboo_clump(item_name, p.x, p.y, height, leaf, trunk, h, n, p.z)
    r = random.Random(grain)
    grass_tufts("grass bank", [(T(*field_rim(1.02 + r.uniform(0, .08))[r.randrange(24, 70)], 1.2), r.uniform(1.0, 2.0)) for _ in range(46)], "#8C9862", 3)


def _place_from_c7(x, rotate=0.0, slope=.036):
    """(village, c7 shot) → a new shot with its origin at point x of c7, rotated about that origin."""
    z = lambda a, b: slope * max(0, b - 5)
    return Placement((82 + x, 0), rotate, z=z), Placement((x, 0), rotate, z=z)


def _soil_clods(item_name, ds, grain=1):
    """A few clods of ploughed earth: only in the ground-level shot, so the field surface is not as smooth as a floor."""
    r, a, b = random.Random(grain), MeshBatch(), MeshBatch()
    for x, y, q in ds:
        P = [(x + q * math.cos(u) * r.uniform(.85, 1.1), y, q * .62 * math.sin(u) * r.uniform(.85, 1.1)) for u in [math.pi * i / 7 for i in range(8)]]
        a.add_panel(P)
        b.add_panel([(x, y - .02, 0), P[4], P[5], P[6], P[7]])
    a.build(item_name, flat_color("#B1967A"))
    b.build(item_name + "·dark", flat_color("#957C66"))


def round_shadow(x, y, rx, ry, item_name="shade cool"):
    """c4's soft-edged cool round shadow (no horns in it): call every frame with that frame's position and size."""
    for i, (k, swatch) in enumerate(((1.0, "#BBA38E"), (.94, "#B2998A"), (.88, "#A98F86"))):
        solids.cast_shadow(f"{item_name} {i}", x, y, rx * k, ry * k, flat_color(swatch), .10 + .015 * i, 56)


def background_c4(S, t):
    """The farmer hoeing alone. Anchors: `farmer` standing spot, `hoe` the furrow point being hoed, `shade(u)` draws the cool shadow sweeping in from the
    right (u 0 out of frame .. 1 covering the farmer completely)."""
    scene_lights(S, 2)
    k = place_camera(S, 5.5, 34, 15.2, .885)
    b = k.point_val(.44, .5, y=0).x
    T, W = _place_from_c7(FARMER_C7 - b)

    def construct():
        _evening_sky(k, [(.10, .20, .2, .035), (.66, .11, .26, .045)])
        _field_c7(T, W)
        grass_tufts("grass near", [(V((x, -9.5, -.1)), h) for x, h in ((-10.6, 1.1), (-9.9, 1.5), (10.4, 1.4), (11.2, 1.1))], "#76834F", 4)

    build_once("c4", construct)

    def shade(u):
        round_shadow(b + 1.5 + 27 * (1 - u), .6, 11.5, 4.6)

    return {"camera": k, "farmer": V((b, 0, 0)), "hoe": V((b - 3.4, -.4, 0)), "shade": shade, "scene": 2, "heading": {"farmer": -40}}


def background_c5(S, t):
    """Ground level. Anchors: `farmer` standing spot, `ogre` point between the ogre's two feet (its body is above the frame, face turned to the farmer)."""
    scene_lights(S, 2)
    k = place_camera(S, 1.1, 21, 11.5, .875)
    b, q = k.point_val(.235, .5, y=0).x, k.point_val(.68, .5, y=0).x
    T, W = _place_from_c7(FARMER_C7 - b)

    def construct():
        _evening_sky(k, [])
        _field_c7(T, W)
        hoe("hoe", b - 3.6, 2.2)
        r = random.Random(5)
        _soil_clods("clod ground", [(r.uniform(-10, 10), y, r.uniform(.14, .32)) for y in [r.uniform(-5, 5) for _ in range(26)] if abs(y) > 1.8])
        grass_tufts("grass near", [(V((x, -6.2, -.1)), h) for x, h in ((-7.6, .8), (-7.1, 1.1), (7.0, .9), (7.6, 1.2))], "#76834F", 4)

    build_once("c5", construct)
    return {"camera": k, "farmer": V((b, 0, 0)), "ogre": V((q, -.8, 0)), "scene": 2, "heading": {"farmer": 55, "ogre": -35}}


def background_c6(S, t, notches=((.35, .62), (.95, 1.25))):
    """Low camera tilting up in two steps (`notches`: start second, end second of each step) from the ogre's knee to its face, plain sky behind.
    Anchors: `ogre`, `farmer` standing spots, `eye_ogre` where the ogre's face should arrive."""
    scene_lights(S, 2)
    (a, b), (c, d) = notches
    z = time_marks(t, [(a, 3.4), (b, 6.0, "bounce"), (c, 6.0), (d, 11.6, "bounce")])
    k = ShotFrame(S, (0, -26, 3.2), (0, 0, z), 26.5)
    T, W = _place_from_c7(-1.8)

    def construct():
        _evening_sky(k, [])
        _field_c7(T, W)

    build_once("c6", construct)
    return {"camera": k, "ogre": V((2.9, 1.4, 0)), "farmer": V((-6.6, -1.2, 0)), "eye_ogre": V((1.9, -1.0, 12.6)), "scene": 2, "heading": {"ogre": -35, "farmer": 60}}


def background_c8(S, t):
    """Angled toward the farmer's side: the farmer near the camera on the left, the ogre back on the right, the ogre's face against plain sky.
    Anchors: `farmer`, `ogre`, `hat_falling` where the hat falls in frame."""
    scene_lights(S, 2)
    k = place_camera(S, 5.5, 36, 19.4, .915)
    farmer, ogre = V((k.point_val(.27, .5, y=-2).x, -2, 0)), V((k.point_val(.665, .5, y=2.5).x, 2.5, 0))
    T, W = _place_from_c7(-3.0, 16)

    def construct():
        _evening_sky(k, [(.02, .16, .2, .035)])
        _field_c7(T, W)
        hoe("hoe", farmer.x - 5.2, .6)
        grass_tufts("grass near", [(V((x, -11, -.2)), h) for x, h in ((-12.4, 1.2), (-11.7, 1.6), (11.8, 1.5), (12.6, 1.1))], "#76834F", 4)

    build_once("c8", construct)
    return {"camera": k, "farmer": farmer, "ogre": ogre, "hat_falling": k.point_val(.2, -.04, y=-2), "scene": 2, "heading": {"farmer": 55, "ogre": -48}}


# ───────────────────────── scene 3: same field plot, camera turned toward the house
def _village_c3(shift=0.0, rotate=-52.0, slope=.014):
    """The village turned toward the house; `shift` shifts both house and bamboo sideways so people's heads fall on empty sky."""
    z = lambda x, y: slope * max(0, y - 6)
    T = Placement((56, -10), rotate, (shift, 0), z=z)
    o = T(0, 0)
    return T, Placement((0, 0), rotate + 90, (o.x, o.y), z=lambda x, y: o.z)


def _near_house(k, T, N, brow, with_house=True):
    """House far off on the left, yard half swept, bamboo clump behind the house, field soil under people's feet."""
    sky_band("sky low", 900, -40, 78, "#FAE6BC", 2600, 5)
    if brow:
        _cloud(k, "cloud", brow, "#FBEBC9")
    hills("hill far", 480, [(-360, 130, 17), (-110, 150, 22), (150, 170, 15), (380, 130, 24)], "#DDBFB4")
    hills("hill near", 330, [(-240, 110, 10), (30, 130, 13), (250, 110, 9)], "#C6A6A9")
    distant_treeline("treeline far", 190, -230, 230, 11.0, "#A9A884", 14, 5, animatic=.4)
    _outer_ground(T, "#BDB183")
    crescent_field("field", T, "#C8B092", FURROWS[:7], "#B1967A", 2.1, "#A7AE74", "#808A58", 1.15)
    g = random.Random(9)
    grass_tufts("grass bank", [(T(*field_rim(1.02 + g.uniform(0, .08))[g.randrange(24, 70)], 1.2), g.uniform(1.0, 1.9)) for _ in range(40)], "#8C9862", 3)
    if not with_house:
        return
    ys = range(-45, 46, 5)
    MeshBatch(T).add_strip([(-14, y, .04) for y in ys], [(YARD[1] - 1.5 * abs(y / 30) ** 4 + .6, y, .04) for y in ys]).build("yard", flat_color("#E3CFA4"))
    MeshBatch(T).add_strip([(-14, y, .07) for y in range(4, 46, 3)], [(YARD[1] - 1.2 - 1.5 * abs(y / 30) ** 4, y, .07) for y in range(4, 46, 3)]).build("yard not swept", flat_color("#D3BC8E"))
    r = random.Random(17)
    g = MeshBatch(T)
    for _ in range(90):  # dry bamboo leaves on the unswept half of the yard
        x, y, a, q = r.uniform(3, 18), r.uniform(5, 30), r.uniform(0, 3.1), r.uniform(.35, .6)
        c, s = math.cos(a) * q, math.sin(a) * q
        g.add_panel([(x - c, y - s, .1), (x - s * .3, y + c * .3, .1), (x + c, y + s, .1), (x + s * .3, y - c * .3, .1)])
    g.build("leaf dry", flat_color("#A08E55"))
    house("house", N, "day", outline=.05, door_open=True)
    banana_clump("banana", N(-19.5, 9), 12, "#8FA566", "#A9BA7D", 3)
    for item_name, a, b, height, h, n in (("bamboo behind", 11.0, 25, 37, 3, 8), ("bamboo front", 21.0, 21, 29, 7, 9)):
        p = N(a, b)
        bamboo_clump(item_name, p.x, p.y, height, "#7E9160" if h == 3 else "#8A9C69", "#667449", h, n, p.z)


def _sway_clump(item_name, k, x, z0):
    """Sways the bamboo clump about its base: the tips move, the roots stay."""
    for d in ("·coal", "·leaf"):
        m = Matrix.Identity(4)
        m[0][2], m[0][3] = k, -k * z0
        solids._ob[item_name + d].matrix_world = m


def _shake_strength(t, gust):
    return max([0.0] + [smooth_step((t - a) / .1) * (1 - smooth_step((t - b + .45) / .45)) for a, b in gust])


def falling_bamboo_leaves(t, angle, width, height, gust, grain=5, per_shake=28):
    """Bamboo leaves falling after each shake `gust` = [(start second, end second)]. A pure function of t; fallen leaves stay lying on the yard."""
    r, g = random.Random(grain), MeshBatch()
    for a, b in gust:
        for _ in range(per_shake):
            s, d = r.uniform(a + .08, b), r.uniform(1.3, 2.1)
            x, y, h, p, L = angle.x + r.uniform(-.5, .5) * width, angle.y - r.uniform(-3, 7), height * r.uniform(.6, .95), r.uniform(0, 6.3), r.uniform(.95, 1.45)
            u = min(1.0, max(0.0, (t - s) / d))
            if t < s:
                L = 0.0
            q = p + 4.5 * u
            c = V((x + 1.6 * math.sin(q) * (1 - .4 * u) + 2.2 * u, y, angle.z + h * (1 - u) + .15))
            w = .9 * math.cos(q) * (1 - u) + (.1 if u == 1 else 0)
            e, f = V((math.cos(w), 0, math.sin(w))) * L, V((-math.sin(w), 0, math.cos(w))) * L * .3
            g.add_panel([tuple(c - e), tuple(c + f), tuple(c + e), tuple(c - f)])
    g.build("leaf bamboo falling", flat_color("#6F8148"))


def background_c9(S, t, gust=((.12, 1.05), (2.15, 3.1))):
    """House and bamboo on the left, the ogre on the right, a stretch of sky between for the glance. `gust`: the intervals when the bamboo shakes.
    Anchors: `ogre`, `bamboo` the bamboo tip for the ogre to glance at."""
    scene_lights(S, 3)
    k = place_camera(S, 5.0, 40, 21.8, .905)
    T, N = _village_c3(-5.0)
    ogre = V((k.point_val(.70, .5, y=0).x, 0, 0))
    build_once("c9", lambda: _near_house(k, T, N, [(.36, .17, .17, .03), (.84, .10, .2, .035)]))
    m = _shake_strength(t, gust)
    a, b = N(11.0, 25), N(21.0, 21)
    _sway_clump("bamboo behind", .09 * m * math.sin(t * 47), a.x, a.z)
    _sway_clump("bamboo front", -.10 * m * math.sin(t * 41 + 1), b.x, b.z)
    falling_bamboo_leaves(t, N(17, -3), 30, 25, gust)
    return {"camera": k, "ogre": ogre, "bamboo": (a + b) / 2 + V((0, 0, 22)), "shake": m, "scene": 3, "heading": {"ogre": -22}}


def background_c10(S, t):
    """Camera level with the shirt pocket. Anchors: `farmer`, `ogre` (right edge, only half the body in), `grain` where the seed falls on the bright ground,
    outside the ogre's shadow."""
    scene_lights(S, 3)
    k = place_camera(S, 4.6, 40, 18.5, .90)
    T, N = _village_c3(-17.0)
    farmer, ogre, grain = V((k.point_val(.40, .5, y=0).x, 0, 0)), V((k.point_val(.83, .5, y=2.5).x, 2.5, 0)), k.point_val(.525, .925, z=.12)

    def construct():
        _near_house(k, T, N, [(.52, .16, .2, .04)])
        ground_spots("ground bright outline", [(grain.x - .4, grain.y + .5, 4.3, 2.5)], "#DCC49C", .06, 40)
        ground_spots("ground bright", [(grain.x - .4, grain.y + .5, 3.6, 2.0)], "#F0DDB2", .08, 40)

    build_once("c10", construct)
    return {"camera": k, "farmer": farmer, "ogre": ogre, "grain": grain, "scene": 3, "heading": {"farmer": 30, "ogre": -58}}


def background_c11(S, t):
    """High camera looking slightly down: bare ground for nearly half the frame, sky in the upper half for the two pointing arms.
    Anchors: `farmer`, `ogre`, `ground` where the farmer points down."""
    scene_lights(S, 3)
    k = place_camera(S, 9.5, 48, 26, .82)
    T, N = _village_c3(-26.0, slope=0.0)
    farmer, ogre = V((k.point_val(.33, .5, y=0).x, 0, 0)), V((k.point_val(.66, .5, y=0).x, 0, 0))

    def construct():
        _near_house(k, T, N, [(.42, .13, .2, .035), (.86, .2, .2, .03)])
        ground_spots("ground bright", [((farmer.x + ogre.x) / 2 - 1, -.6, 6.4, 3.2)], "#DCC6A0", .06, 40)

    build_once("c11", construct)
    return {"camera": k, "farmer": farmer, "ogre": ogre, "ground": V((farmer.x + 2.6, -.6, .1)), "scene": 3, "heading": {"farmer": 45, "ogre": -42}}


def background_c12(S, t):
    """The ogre's face filling the frame, only a patch of sky behind. Anchors: `ogre` standing spot (the face lands mid-frame)."""
    scene_lights(S, 3)
    k = ShotFrame(S, (0, -30, 12.4), (0, 0, 13.5), 17.5)

    def construct():
        sky_band("sky low", 900, -400, -70, "#FAE6BC", 2600, 5)
        _cloud(k, "cloud", [(-.05, .28, .22, .05), (.86, .62, .26, .055)], "#FBEBC9")

    build_once("c12", construct)
    return {"camera": k, "ogre": V((.7, 0, 0)), "scene": 3, "heading": {"ogre": -14}}


def background_c13(S, t):
    """Ground-level camera, nine tenths honey sky, a strip of land at the very bottom. Anchors: `farmer`, `ogre`, `sky` the point near the top edge
    the ogre's finger points to."""
    scene_lights(S, 3)
    k = place_camera(S, 1.0, 40, 22.5, .925)
    T, N = _village_c3(-5.0)
    farmer, ogre = V((k.point_val(.27, .5, y=0).x, 0, 0)), V((k.point_val(.62, .5, y=0).x, 0, 0))

    def construct():
        _near_house(k, T, N, [(.07, .2, .22, .04), (.74, .33, .24, .04)], with_house=False)
        grass_tufts("grass near", [(V((x, -13, -.1)), h) for x, h in ((-13.4, 1.2), (-12.6, 1.6), (12.8, 1.5), (13.6, 1.1))], "#76834F", 4)

    build_once("c13", construct)
    return {"camera": k, "farmer": farmer, "ogre": ogre, "sky": k.point_val(.52, .02, y=-1), "scene": 3, "heading": {"farmer": 50, "ogre": -38}}


# ───────────────────────── scene 4: exactly c15's land and sky
def _c15(T, bright):
    """Copies the c15 background exactly (village.py), `bright` is the (x, y) center of the bright ground patch."""
    sky_band("sky low", 900, -40, 64, "#FBE1BD", 2600, 4)
    hills("hill far", 480, [(-300, 190, 20), (-60, 120, 12), (170, 160, 26), (380, 120, 18)], "#E2BFB2")
    hills("hill near", 330, [(-190, 130, 10), (120, 120, 15), (260, 80, 11)], "#CBA6A6")
    distant_treeline("treeline far", 190, -170, 170, 10.5, "#B3AB86", 9, 5, animatic=.4)
    _outer_ground(T, "#C2B488")
    crescent_field("field", T, "#CDB394", [.95, .86, .77, .68, .59], "#B89C7F", 1.7, "#ADB07A", "#878E5E", 1.1)
    ground_spots("ground bright", [(*bright, 10.5, 4.6)], "#E3CCA2", .05, 44)
    r = random.Random(3)
    grass_tufts("grass bank", [(T(*field_rim(1.02 + r.uniform(0, .08))[r.randrange(24, 70)], 1.2), r.uniform(.9, 1.7)) for _ in range(40)], "#959D69", 3)


def background_c14(S, t):
    """Close on the grip, same spot and direction as c15. Anchors: `grab` center of the two hands (pass into the shot files' shared grip part), `ogre` standing spot;
    coordinates match c15 so poses can be copied."""
    scene_lights(S, 4)
    k = ShotFrame(S, (1.7, -40, 5.8), (1.7, 0, 7.2), 15.6)
    T = Placement((52, 2), z=lambda x, y: .02 * max(0, y - 8))
    build_once("c14", lambda: _c15(T, (-6.1, .2)))
    return {"camera": k, "grab": V((-.7, -.3, 5.42)), "ogre": V((8.6, 1.6, 0)), "farmer": V((-4.6, 0, 0)), "scene": 4, "heading": {"ogre": -62, "farmer": 60}}


def background_c16(S, t):
    """The farmer left alone in the empty frame, still c15's land and sky, camera closer. Anchors: `farmer`, `hat_enter` where the hat drops in from the top
    edge, `ogre_out` the direction the ogre left in."""
    scene_lights(S, 4)
    k = place_camera(S, 5, 40, 15.6, .90)
    T = Placement((49.6, 2), z=lambda x, y: .02 * max(0, y - 8))
    build_once("c16", lambda: _c15(T, (-1.5, .2)))
    return {"camera": k, "farmer": V((0, 0, 0)), "hat_enter": k.point_val(.47, -.08, y=0), "ogre_out": V((26, 0, 0)), "scene": 4, "heading": {"farmer": 20}}
