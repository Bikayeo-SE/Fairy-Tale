"""The farmer's house, inside and out: backgrounds for c48 c49 c50 (kitchen on a rainy night), c55 c56 c57 (porch, the door light patch),
c58 c59 c60 c61 (eating porridge).

One house, one floor plan: exactly the house and kitchen of village.py. The kitchen uses frame K: x = −a, y = 5.5 − b (front wall at y = 0, camera at
negative y), so standing inside looking out, from left to right come the stove, the table under the window, the main door, the straw corner. c50 rotates
the whole kitchen by a right angle instead of rearranging the furniture.
The door light patch is ONE shape for c55 through c61, declared in the house frame at PORCH_LIGHT_PATCH, YARD_LIGHT_PATCH.
"""

import math
import random

import solids
from mathutils import Matrix
from solids import V, cr, tube
from timing import clamp, smooth_step, time_marks
from village import (
    DOOR,
    EAVE_HEIGHT,
    HOUSE_WIDTH,
    MIDDLE_POST,
    PORCH_DEPTH,
    PORCH_HEIGHT,
    WINDOW,
    YARD,
    MeshBatch,
    Placement,
    ShotFrame,
    _cloud,
    banana_clump,
    build_once,
    bowl,
    crescent_field,
    distant_treeline,
    ellipse_points,
    flat_color,
    grass_tufts,
    ground_slab,
    ground_spots,
    hills,
    house,
    kitchen,
    lantern,
    place_camera,
    scene_lights,
    sky_band,
)

CREAM = "#FFF6DF"  # porridge steam: same color on the c54 bowl and the c52 wisp
PORCH_LIGHT_PATCH = ((-7.15, 5.0), (-1.85, 5.0), (-.7, 0.0), (-7.9, 0.0))  # (a, b) house frame
YARD_LIGHT_PATCH = ((-7.9, -.03), (-.7, -.03), (2.4, -7.2), (-9.4, -6.6))
LIGHT_SOURCE = (-4.4, 9.0, 11.5)  # indoor lamp, for computing the lit edge on skin
WARM_LIGHT = {"bright": "#FFEBCB", "dark": "#C9A08C", "overlay": "#26365A", "ink": 0.0}  # people standing INSIDE the door light patch
PALE_WARM_LIGHT = {"bright": "#FADDB8", "dark": "#A08DB6", "overlay": "#26365A", "ink": .08}  # scene 19: the ogre sits entirely within the door light


# ───────────────────────── separate lighting per figure
def _mix_light(swatch, d, dark):
    a, b, p, k = solids.lin(swatch), solids.lin(d["dark" if dark else "bright"]), solids.lin(d["overlay"]), d["ink"]
    x = [q * r * (1 - k) + s * k for q, r, s in zip(a, b, p)]
    return "#" + "".join(f"{round(255 * (v * 12.92 if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055)):02X}" for v in x)


def relight(item_name, d=WARM_LIGHT):
    """Recolors the meshes named in `item_name` under lights `d` instead of the shot's shared lights. Call AFTER building the figures, in every frame:
    the farmer in the light patch, the ogre outside."""
    angle = {id(m): k for k, m in solids._materials.items() if isinstance(k, tuple)}
    for n in item_name:
        o = solids._ob[n]
        k = angle.get(id(o.data.materials[0]))
        if k and not k[2]:
            o.data.materials[0] = flat_color(_mix_light(k[0], d, False), _mix_light(k[1], d, True) if k[1] else None, k[3])


# ───────────────────────── steam, boiling water, rain: functions of t
def steam_wisps(item_name, p, t, height=2.2, width=.5, num=2, thick=.1, swatch=CREAM, deviation=0.0):
    """A few steam wisps rising straight, curling slowly, strong in the middle and faint at both ends. Matches the steam of the c54 porridge bowl."""
    for i in range(num):
        x = (i - (num - 1) / 2) * width
        a = 1.7 * i + deviation
        h = height * (1 - .16 * (i % 2)) * (1 + .06 * math.sin(t * 2.1 + a))
        P = [p + V((x + .17 * height ** .6 * math.sin(q * 5 - t * 3.4 + a) * (.35 + q), -.05 * i, q * h)) for q in (0, .25, .5, .75, 1)]
        tube(f"{item_name}{i}", P, [.15 * thick, .7 * thick, thick, .6 * thick, .1 * thick], flat_color(swatch), 0, n=10, step_size=20)


def steam_trail(item_name, P, t, head, lower=0.0, thick=.16, swatch=CREAM):
    """A steam trail along path P: shown from fraction `lower` to fraction `head` (0..1), waving gently as t goes. Used for steam creeping out the window."""
    head = max(head, lower + .02)
    Q = []
    for i in range(13):
        u = lower + (head - lower) * i / 12
        Q.append(cr(P, clamp(u)) + V((0, 0, .16 * math.sin(u * 9 - t * 2.6) * smooth_step(u * 5))))
    R = [thick * (.1 + .9 * math.sin(math.pi * min(1, .06 + .9 * i / 12)) ** .7) for i in range(13)]
    tube(item_name, Q, R, flat_color(swatch), 0, n=10, step_size=48)


def rain(item_name, t, x, y, z, num=36, swatch="#8FA5D2", grain=5, length=1.3, thick=.035, T=None):
    """Rain streaks in an x, y, z box (each a range), slightly slanted; loops smoothly, no jump."""
    r, g, H = random.Random(grain), MeshBatch(T), z[1] - z[0]
    for _ in range(num):
        a, b, c, v = r.uniform(*x), r.uniform(*y), r.random(), r.uniform(24, 30)
        q = z[1] - (c * H + v * t) % H
        g.add_post([(a, b, q), (a + .16 * length, b, q + length)], [thick, thick], n=4)
    g.build(item_name, flat_color(swatch))


# ───────────────────────── kitchen furnishings (frame K, floor z = 1)
STOVE = (-14.2, -7.4)  # stove center; the stove mouth is angled toward the middle of the house
STOVE_R = 1.75
POT_RIM_HEIGHT = 5.35  # height of the pot rim
LAMP = (-6.6, -1.8, 12.75)
EMPTY_CHAIR, FARMER_CHAIR = (.75, -1.75), (-9.0, -1.75)
STRAW_CORNER = (11.2, -1.9)


def _round_rings(leaf, lb, ds, n=32):
    return [[(leaf + q * math.cos(2 * math.pi * j / n), lb + q * math.sin(2 * math.pi * j / n), z) for j in range(n)] for z, q in ds]


def chair(item_name, x, y, heading, z=PORCH_HEIGHT, outline=.05):
    """Open-slat bamboo chair, 2.3 wide, seat 2.5 high, back 5.4 high. `heading` (degrees): which way the sitter faces, as for characters."""
    T = Placement((0, 0), heading, (x, y))  # the seat faces −y when heading = 0
    g = MeshBatch(T)
    for a in (-1.0, 1.0):
        g.add_post([(a, -.95, z), (a, -.95, z + 2.4)], [.13, .13], n=8)
        g.add_post([(a, .95, z), (a, .95, z + 2.4), (a, 1.25, z + 5.35)], [.14, .14, .13], n=8, step_size=4)
    g.add_box((-1.2, 1.2), (-1.15, 1.1), (z + 2.3, z + 2.62))
    g.add_post([(-1.25, 1.24, z + 5.25), (1.25, 1.24, z + 5.25)], [.17, .17], n=8)
    g.add_post([(-1.0, 1.07, z + 3.35), (1.0, 1.07, z + 3.35)], [.1, .1], n=8)
    for a in (-.5, 0.0, .5):
        g.add_post([(a, 1.07, z + 3.35), (a, 1.23, z + 5.2)], [.085, .085], n=6)
    g.build(item_name, flat_color("#B8935A", "#8A6C40"), outline)


def _stove(item_name, outline=.05):
    x, y = STOVE
    MeshBatch().add_loops(_round_rings(x, y, ((1, 1.75), (1.5, 1.9), (2.6, 1.85), (3.5, 1.6), (3.75, 1.3)))).build(item_name + "·trunk", flat_color("#B08F6C", "#7D6B52"), outline, True)
    # closed stove mouth: earth rim, dark inside, a small pink glow at the very back; no flames
    for i, (rx, h, swatch) in enumerate(((.78, 1.35, "#7D6B52"), (.62, 1.14, "#4A3A36"), (.5, .72, "#D9705E"), (.3, .4, "#F7A98C"))):
        g, R, m = MeshBatch(), 1.93 + .02 * i, math.radians(-52)
        u = [-1 + 2 * k / 20 for k in range(21)]
        P = lambda s, z, R=R, m=m: (x + R * math.cos(m + s / R), y + R * math.sin(m + s / R), 1.32 + z)
        g.add_strip([P(q * rx, .06 * i) for q in u], [P(q * rx, .06 * i + h * math.sqrt(max(0, 1 - q * q)) ** .8) for q in u]).build(f"{item_name}·mouth{i}", flat_color(swatch))
    MeshBatch().add_loops(_round_rings(x, y, ((3.75, 1.15), (4.1, 1.55), (4.7, 1.72), (5.15, 1.6), (POT_RIM_HEIGHT, 1.72), (POT_RIM_HEIGHT + .1, 1.7), (POT_RIM_HEIGHT + .08, 1.5), (4.95, 1.42)))).build(item_name + "·pot", flat_color("#66756B", "#4C5F55"), outline, True)
    MeshBatch().add_panel([(x + 1.47 * math.cos(2 * math.pi * j / 32), y + 1.47 * math.sin(2 * math.pi * j / 32), 5.2) for j in range(32)]).build(item_name + "·water", flat_color("#8FA59A"))


def _straw_corner(item_name, outline=.05):
    """The corner farthest from the fire: straw mound, red-tied sheaf leaning on the wall, empty straw basket with its lid propped beside it."""
    x, y = STRAW_CORNER
    g, r = MeshBatch(), random.Random(12)
    for i in range(46):  # ears and stalks of the sheaf
        a, e = r.uniform(-1, 1), r.uniform(-.5, .5)
        g.add_post([(x + .75 * a, y + e, 1.05), (x + .3 * a, y + .3 * e, 4.2), (x + .62 * a, y + .6 * e, 6.3), (x + 1.7 * a, y + e - .2, 7.7 - 1.0 * abs(a) - r.uniform(0, .5))], [.07, .07, .09, .13], n=5, step_size=3)
    g.build(item_name + "·bundle", flat_color("#E3B84C", "#B98C34"), 0)
    MeshBatch().add_post([(x, y, 1.05), (x, y, 4.2), (x, y, 6.2)], [.8, .4, .62], n=16, step_size=6).build(item_name + "·core", flat_color("#D2A544", "#A67C30"), outline * 1.4, True)
    MeshBatch().add_post([(x, y, 3.98), (x, y, 4.42)], [.56, .56], n=20).build(item_name + "·string", flat_color("#D2402F"), outline * .8, True)
    MeshBatch().add_post([(x + .4, y - .5, 4.2), (x + .75, y - .62, 3.7), (x + .72, y - .66, 3.1)], [.07, .08, .05], n=8, step_size=4).build(item_name + "·tail string", flat_color("#D2402F"), outline * .5, True)
    gx, gy = x - 2.55, y - 1.5
    MeshBatch().add_loops(_round_rings(gx, gy, ((1, 1.25), (1.5, 1.62), (2.2, 1.78), (2.9, 1.62), (3.25, 1.5), (3.22, 1.22), (2.4, 1.3)))).build(item_name + "·basket", flat_color("#D9BE7E", "#A98D54"), outline, True)
    MeshBatch().add_panel([(gx + 1.25 * math.cos(2 * math.pi * j / 32), gy + 1.25 * math.sin(2 * math.pi * j / 32), 3.12) for j in range(32)]).build(item_name + "·inner basket", flat_color("#6E5B3C"))
    g = MeshBatch()
    for k in range(3):  # straw braid: three bands
        z, R = 1.55 + .55 * k, (1.66, 1.81, 1.74)[k]
        A = [math.pi * (1.02 + .96 * j / 24) for j in range(25)]
        g.add_strip([(gx + R * math.cos(q), gy + R * math.sin(q), z) for q in A], [(gx + R * math.cos(q), gy + R * math.sin(q), z + .09) for q in A])
    g.build(item_name + "·lashing", flat_color("#A98D54"))
    g = MeshBatch()
    for i in range(26):  # fallen straw around the base
        a, e, L, q = x + r.uniform(-4.2, 1.4), y - r.uniform(.4, 3.6), r.uniform(.5, 1.0), r.uniform(-.7, .7)
        c, s = math.cos(q), math.sin(q)
        g.add_panel([(a, e, 1.03), (a + L * c, e + L * s, 1.03), (a + L * c - .07 * s, e + L * s + .07 * c, 1.03), (a - .07 * s, e + .07 * c, 1.03)])
    g.build(item_name + "·straw", flat_color("#E2C378"))


def _closed_door(item_name, outline=.05):
    """The closed slat door seen from inside, with its latch."""
    x0, x1, z1 = -DOOR["a"] - DOOR["width"] / 2, -DOOR["a"] + DOOR["width"] / 2, PORCH_HEIGHT + DOOR["height"]
    MeshBatch().add_box((x0 - .1, x1 + .1), (.12, .3), (1, z1)).build(item_name + "·petal", flat_color("#C0A06A"), 0)
    g = MeshBatch()
    for k in range(1, 7):
        a = x0 + (x1 - x0) * k / 7
        g.add_box((a - .045, a + .045), (.05, .12), (1.1, z1 - .1))
    for z in (3.2, 9.4):
        g.add_box((x0 + .1, x1 - .1), (-.02, .12), (z, z + .32))
    g.build(item_name + "·slat", flat_color("#97784A"))
    g = MeshBatch()
    for a in (x0 - .2, x1 + .2):
        g.add_box((a - .26, a + .26), (-.2, .3), (1, z1 + .3))
    g.add_box((x0 - .6, x1 + .6), (-.25, .3), (z1, z1 + .5))
    g.build(item_name + "·frame", flat_color("#A98A5C", "#7E6747"), outline)
    MeshBatch().add_box((x0 - .3, x1 + .3), (-.42, -.18), (6.0, 6.42)).build(item_name + "·latch", flat_color("#8C7350"), outline)


def kitchen_interior(item_name, M=None, lamp=LAMP):
    """The whole kitchen in frame K, then placed into the shot by matrix `M`. Fixed meshes; steam, rain, boiling water are built separately by t."""
    fore = set(solids._present)
    N = Placement((0, 0), 180, (0, PORCH_DEPTH + .5))
    kitchen(item_name, N, lamp=lamp, sky_color="#3F5488", with_stove=False)
    left, right_side = -17.0, HOUSE_WIDTH / 2
    MeshBatch().add_panel([(left, .2, 15.9), (right_side, .2, 15.9), (right_side, .2, 24), (left, .2, 24)]).build(item_name + "·wall upper", flat_color("#C7AB78"))
    Z = [1 + 23 * k / 40 for k in range(41)]  # straw corner: where the lamp does not reach, curved boundary
    MeshBatch().add_strip([(9.4 - .016 * (z - 13) ** 2, -.03, z) for z in Z], [(right_side, -.03, z) for z in Z]).build(item_name + "·corner dark", flat_color("#C7AB78"))
    MeshBatch().add_panel([(left, -.02, 1), (left, -26, 1), (left, -26, 24), (left, -.02, 24)]).build(item_name + "·wall stove", flat_color("#D8BE8B"))
    for i, (R, swatch) in enumerate(((7.4, "#E8CD94"), (4.6, "#F3D79A"))):
        MeshBatch().add_panel([(left + .03 + .02 * i, -6.4 + min(R * math.cos(2 * math.pi * k / 56), 6.3), 10.6 + R * math.sin(2 * math.pi * k / 56)) for k in range(56)]).build(f"{item_name}·halo stove{i}", flat_color(swatch))
    MeshBatch().add_panel([(right_side, -.02, 1), (right_side, -26, 1), (right_side, -26, 24), (right_side, -.02, 24)]).build(item_name + "·wall straw", flat_color("#BFA270"))
    MeshBatch().add_panel([(left, 0, 1), (right_side, 0, 1), (right_side, -34, 1), (left, -34, 1)]).build(item_name + "·floor", flat_color("#B8986A"))
    MeshBatch().add_panel([(left, -.04, 1), (right_side, -.04, 1), (right_side, -.04, 1.28), (left, -.04, 1.28)]).build(item_name + "·leg wall", flat_color("#8A7350"))
    ground_spots(item_name + "·shade", [(-4.6, -1.6, 4.9, 1.5), (STOVE[0] + .2, STOVE[1] - .1, 2.8, 1.9), (STRAW_CORNER[0] - 1.0, STRAW_CORNER[1] - .5, 3.6, 2.0), (EMPTY_CHAIR[0], -1.8, 1.7, 1.4)], "#967B53", 1.012)
    g = MeshBatch()
    for x, y, L in ((-15.5, -9.5, 3), (-6, -7.6, 3.6), (2.5, -4.6, 2.8), (6.6, -8.8, 3.2), (-2, -11, 3), (9, -12, 3.5)):  # broom marks on the earth floor
        g.add_panel([(x, y, 1.015), (x + L, y + .1, 1.015), (x + L * .9, y + .18, 1.015), (x + .1, y + .1, 1.015)])
    g.build(item_name + "·mark broom", flat_color("#A5875A"))
    _closed_door(item_name + "·door")
    _stove(item_name + "·stove")
    _straw_corner(item_name + "·corner straw")
    chair(item_name + "·chair empty", *EMPTY_CHAIR, -90)
    chair(item_name + "·chair farmer", *FARMER_CHAIR, 90)
    x0 = -15.9  # bowl shelf on the wall by the stove: the very shelf at the left edge of c54
    MeshBatch().add_box((x0, x0 + 2.75), (-1.5, 0), (11.2, 11.42)).build(item_name + "·shelf", flat_color("#A98A5C", "#7E6747"), .05)
    bowl(item_name + "·bowl shelf", (x0 + .9, -.8, 11.42), .7)
    if M:
        for n in solids._present - fore:
            solids._ob[n].matrix_world = M


def background_c48(S, t):
    """Warm kitchen, wide shot. `farmer`: standing spot beside the stove (floor z=1); `mouth_pot`: center of the water surface, where the long spoon pokes;
    `target`, `lamp_screen`: the lantern (world, frame), to match the c47 firefly halo."""
    scene_lights(S, 16)
    S.sun((.25, -.6, .75))
    k = ShotFrame(S, (-1.9, -58, 8.6), (-1.9, -5.6, 7.2), 2 * math.degrees(math.atan(8.75 / 52.4)))

    def construct():
        kitchen_interior("c48")
        lantern("c48 lamp", *LAMP, r=.95)
        distant_treeline("c48 forest", 90, -60, 60, 13.0, "#34466F", 5, 4.5, -20, .4)

    build_once("c48", construct)
    rain("c48 rain", t, (-10.5, 1.5), (3, 7), (3, 16), 44)
    water = V((*STOVE, 5.25))
    _simmer_bubbles("c48 boil", water, 1.4, t, 5, .2)
    steam_wisps("c48 steam", water + V((0, 0, .5)), t, 3.4, .75, 3, .2)
    return {"camera": k, "farmer": V((-9.0, -7.2, PORCH_HEIGHT)), "mouth_pot": water, "pot_r": 1.45, "target": V(LAMP), "lamp_screen": k.project_to_frame(LAMP), "spot_door": V((-WINDOW["a"], 0, 8.2)), "door": V((-DOOR["a"], 0, 1)),
            "chair_empty": V((*EMPTY_CHAIR, 3.6)), "bank_paddy": V((*STRAW_CORNER, 4.2)), "scene": 16, "heading": {"farmer": -62}}


def _simmer_bubbles(item_name, p, R, t, num=9, r=.22, swatch="#F4F6E6", grain=2):
    """Gentle simmering bubbles: each swells and fades, not one drop splashes."""
    q, g = random.Random(grain), MeshBatch()
    for i in range(num):
        T, ph = q.uniform(.55, .95), q.random()
        n = math.floor(t / T + ph)
        u = (t / T + ph) % 1
        w = random.Random(grain * 101 + i * 7 + n)
        a, d = w.uniform(0, 2 * math.pi), R * .86 * w.random() ** .5
        c = r * w.uniform(.6, 1.15) * math.sin(math.pi * min(1, u * 1.05)) + 1e-3
        x, y = p[0] + d * math.cos(a), p[1] + d * math.sin(a)
        g.add_loops([[(x + c * e * math.cos(2 * math.pi * j / 12), y + c * e * math.sin(2 * math.pi * j / 12), p[2] + c * h) for j in range(12)] for e, h in ((1, 0), (.85, .32), (.5, .52), (.05, .6))])
    g.build(item_name, flat_color(swatch), .02, True)


def background_c49(S, t, ripples=()):
    """Close on the pot mouth at an angle, only pot and water. `dipper`, `shot`: the two points touching the water (left, right); `water_z` water level; `edge`: mouth radius.
    `ripples`: [(point, contact second)] spreads gentle ripples by itself."""
    scene_lights(S, 16)
    S.sun((-.5, -.55, .8))
    k = ShotFrame(S, (0, -20, 16.5), (0, .15, 3.55), 23.5)
    R, zn = 5.6, 3.7

    def construct():
        ground_slab("c49 floor", -60, 60, -30, 70, "#A5875A", -9)
        ground_spots("c49 halo", [(-5, 9, 21, 13)], "#C2A26C", -8.9, 60)
        ground_spots("c49 halo inside", [(-6, 10, 13, 8)], "#D3B67E", -8.8, 60)
        MeshBatch().add_loops(_round_rings(0, 0, ((-6, 3.4), (-4, 4.9), (-1.5, 5.9), (1.0, 6.25), (3.0, 6.05), (4.1, 5.8), (4.55, 6.1), (4.85, 6.1), (4.95, 5.95), (4.85, 5.7), (4.1, 5.55), (2.6, 5.5)), 72)).build("c49 pot", flat_color("#6B7B71"), .1, True)
        for item_name, ds, swatch in (("belly", ((-6, 3.43), (-4, 4.94), (-1.5, 5.94), (.4, 6.23)), "#566A5F"), ("neck", ((3.4, 6.02), (4.1, 5.82), (4.3, 5.94)), "#4C5F55")):
            g, loop = MeshBatch(), [[*v, v[0]] for v in _round_rings(0, 0, ds, 72)]
            for a, b in zip(loop[1:], loop):
                g.add_strip(b, a)
            g.build("c49 " + item_name + " pot", flat_color(swatch))
        MeshBatch().add_loops(_round_rings(0, 0, ((3.0, .1), (zn, R)), 72)).build("c49 water", flat_color("#3E5A55"))
        # reflection of the pot wall on the water on the lamp side, and one glint of the lantern
        P = [math.pi * (.62 + .86 * j / 40) for j in range(41)]
        MeshBatch().add_strip([(R * math.cos(a), R * math.sin(a), zn + .02) for a in P], [((R - .95 * math.sin(math.pi * j / 40)) * math.cos(a), (R - .95 * math.sin(math.pi * j / 40)) * math.sin(a), zn + .02) for j, a in enumerate(P)]).build("c49 shade side", flat_color("#314A48"))
        ground_spots("c49 lamp reflected", [(2.9, 3.0, 1.15, .5)], "#F3C06A", zn + .05, grain=4)

    build_once("c49", construct)
    p = V((0, 0, zn))
    _swirl_arcs("c49 lapping ripple", p, R, t)
    _simmer_bubbles("c49 foam", p, R * .92, t, 16, .34, "#9DB5A6")
    for i, (q, moment) in enumerate(ripples):
        _ripple(f"c49 ripple{i}", V((q[0], q[1], zn + .07)), t - moment)
    steam_wisps("c49 steam", V((-1.1, 3.6, zn + .6)), t, 4.6, 1.5, 3, .2, "#D9D3B4")
    return {"camera": k, "dipper": V((-2.3, -.4, zn)), "shot": V((2.0, -1.0, zn)), "water_z": zn, "edge": 6.05, "edge_z": 4.9, "scene": 16}


def _swirl_arcs(item_name, p, R, t):
    """A few bright arcs drifting slowly on the water surface."""
    g = MeshBatch()
    for i, (d, a0, w) in enumerate(((.34, .4, .9), (.58, 2.7, .7), (.74, 5.0, .55), (.5, 4.2, .5))):
        A = [a0 + t * .35 * (1 if i % 2 else -1) + w * j / 14 for j in range(15)]
        r = R * d * (1 + .02 * math.sin(t * 3 + i))
        e = [.055 * math.sin(math.pi * j / 14) for j in range(15)]
        g.add_strip([(p.x + (r - q) * math.cos(a), p.y + (r - q) * math.sin(a), p.z + .03) for a, q in zip(A, e)], [(p.x + (r + q) * math.cos(a), p.y + (r + q) * math.sin(a), p.z + .03) for a, q in zip(A, e)])
    g.build(item_name, flat_color("#6E8C81"))


def _ripple(item_name, p, u, num=2, time_span=.75):
    """Gentle round ripple for something that touched the water `u` seconds ago; not yet touched or already gone, it shrinks to a point."""
    g = MeshBatch()
    for i in range(num):
        v = clamp((u - .14 * i) / time_span)
        r, d = .3 + 1.5 * (1 - (1 - v) ** 2), .075 * math.sin(math.pi * v)
        A = [2 * math.pi * j / 40 for j in range(41)]
        r = r if 0 < v < 1 else 0.0
        g.add_strip([(p.x + (r - d) * math.cos(a), p.y + (r - d) * math.sin(a), p.z) for a in A], [(p.x + (r + d) * math.cos(a), p.y + (r + d) * math.sin(a), p.z) for a in A])
    g.build(item_name, flat_color("#8FAA9C"))


def background_c50(S, t, steam=None):
    """Behind the empty chair, looking along the table. `farmer`: across the table; `guest_bowl`, `farmer_bowl`: the two bowl spots on the tabletop; `spot_door`: middle of the
    window; `curve_steam`: the steam path from the guest bowl out the window, pre-drawn when `steam` = 0..1 is given."""
    scene_lights(S, 16)
    S.sun((-.1, -.55, .8))
    G = V((-5.0, -4.15, 0))  # the farmer's spot, made the shot's origin
    M = Matrix.Rotation(math.radians(-90), 4, "Z") @ Matrix.Translation(-G)
    d = lambda x, y, z=0.0: M @ V((x, y, z))
    k = ShotFrame(S, d(8.3, -5.7, 8.3), d(-5.0, -3.35, 6.1), 50)  # the back of the empty chair must be fully visible in the foreground

    def construct():
        kitchen_interior("c50", M)
        # the camera stands right at the door: the door is beside the camera, out of frame
        solids._present.difference_update({n for n in solids._present if n.startswith("c50·door")})
        MeshBatch().add_panel([tuple(d(x, -.01, z)) for x, z in ((1, 1), (13, 1), (13, 16), (1, 16))]).build("c50 wall beside camera", flat_color("#D8BE8B"))
        lantern("c50 lamp", *(d(*LAMP) + V((1.6, 0, .5))), r=.95)
        o = d(-WINDOW["a"], 0)
        MeshBatch().add_panel([(o.x + 6, 340, -200), (o.x + 700, 340, -200), (o.x + 700, 340, 300), (o.x + 6, 340, 300)]).build("c50 sky", flat_color("#3F5488"))
        g, r = MeshBatch(), random.Random(7)
        X = [o.x + 20 + 4 * i for i in range(80)]
        Z = [13 + 5 * abs(math.sin(i * .55)) + r.uniform(0, 1.6) for i in range(80)]
        g.add_strip([(x, 120, -60) for x in X], [(x, 120, z + 4) for x, z in zip(X, Z)]).build("c50 forest", flat_color("#34466F"))

    build_once("c50", construct)
    rain("c50 rain", t, (-16, -1), (2.5, 7), (3, 15), 60, T=d)
    water = d(*STOVE, 5.25)
    _simmer_bubbles("c50 boil", water, 1.4, t, 5, .2)
    steam_wisps("c50 steam pot", water + V((0, 0, .5)), t, 3.4, .75, 3, .2)
    guest, farmer_ = d(-1.75, -1.75, 5.12), d(-5.4, -2.35, 5.12)
    o = d(-WINDOW["a"], 0, 8.4)
    a = guest + V((0, 0, 1.1))
    # rising while retreating evenly toward the door: going straight up and only then turning inward reads, end-on, as a folded lump
    steam_path = [a, *(a.lerp(o, f) + V((x, 0, 0)) for f, x in ((.18, -.3), (.4, .1), (.65, .3), (.85, -.15))), o + V((.2, 0, .05)), o + V((3, .6, .5))]
    if steam is not None:
        steam_trail("c50 wisp steam", steam_path, t, steam)
    return {"camera": k, "farmer": d(*G.xy, PORCH_HEIGHT), "guest_bowl": guest, "farmer_bowl": farmer_, "chair": d(*EMPTY_CHAIR, 3.6), "spot_door": o, "curve_steam": steam_path, "table_z": 5.1, "scene": 16, "heading": {"farmer": 20}}


# ───────────────────────── outdoors: porch, yard, light patch
def light_patch(item_name, N, intensity=1.0):
    """Door light patch on the porch floor, the porch riser and the yard. Returns edge anchors: `center` (4 corners on the yard), `edge_head` (edge segment in
    front of the ogre's toes), `edge_right` (slanted edge on the window side),
    `lightsource` (the lamp). The light edge in the air is the plane through `lightsource` and that edge segment."""
    MeshBatch(N).add_panel([(a, b, PORCH_HEIGHT + .03) for a, b in PORCH_LIGHT_PATCH]).build(item_name + "·porch", flat_color("#E2B26A"))
    a0, a1 = PORCH_LIGHT_PATCH[3][0], PORCH_LIGHT_PATCH[2][0]
    MeshBatch(N).add_panel([(a0, -.03, .05), (a1, -.03, .05), (a1, -.03, PORCH_HEIGHT), (a0, -.03, PORCH_HEIGHT)]).build(item_name + "·step", flat_color("#A9835B"))
    MeshBatch(N).add_panel([(a, b, .075) for a, b in YARD_LIGHT_PATCH]).build(item_name + "·yard", flat_color("#CDA067"))
    P = [N(a, b) for a, b in YARD_LIGHT_PATCH]
    return _light_patch_edges(N, P)


def _light_patch_edges(N, P=None):
    P = P or [N(a, b) for a, b in YARD_LIGHT_PATCH]
    return {"center": P, "edge_head": (P[3], P[2]), "edge_right": (P[1], P[2]), "lightsource": N(*LIGHT_SOURCE)}


def beam_distance(P, x, y):
    """Whether point (x, y) on the yard is in the light patch: signed distance to the nearest edge, positive is inside."""
    ds = []
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]
        u, w = (b - a).xy.normalized(), V((x, y)) - a.xy
        ds.append(u.x * w.y - u.y * w.x)
    s = sum((P[i].x * P[(i + 1) % len(P)].y - P[(i + 1) % len(P)].x * P[i].y) for i in range(len(P)))
    return min(d if s > 0 else -d for d in ds)


def _night_sky(shot, k, stars=(), clouds=(), shake=(25, "#51648F"), mountains=((300, 62, 58), (392, 84, 74), (205, 66, 36)), sky_height=92):
    """Smooth indigo sky after rain, matching c53."""
    sky_band(shot + " sky low", 900, -400, sky_height, "#7285B2", 2600, 6)
    if clouds:
        _cloud(k, shot + " cloud", clouds, "#6E81AF")
    if stars:
        g = MeshBatch()
        for fx, fy, q in stars:
            p = k.point_val(fx, fy, y=690)
            g.add_panel(ellipse_points(p.x, p.z, q, q, 690, 8))
        g.build(shot + " star", flat_color("#D5DEF2"))
    if mountains:
        hills(shot + " mountain", 560, list(mountains), "#5E719F", shoulder=2.8)
    if shake:
        distant_treeline(shot + " forest far", 320, -420, 420, shake[0], shake[1], 5, 14, animatic=.45)


def _night_yard(shot, T, glassy_water=False):
    _outer_ground_named(shot, T)
    crescent_field(shot + " field", T, "#9DB1DA" if glassy_water else "#6C80AC", [.9, .74, .58], "#B9C9EA" if glassy_water else "#5F739F", 1.4, "#4A5C87", "#3F5079", 1.2)
    MeshBatch(T).add_strip([(-14, y, .04) for y in range(-45, 46, 5)], [(YARD[1] - 1.5 * abs(y / 30) ** 4 + .6, y, .04) for y in range(-45, 46, 5)]).build(shot + " yard", flat_color("#50638F"))


def _outer_ground_named(shot, T):
    ground_slab(shot + " ground ground", -500, 500, -90, 420, "#3D4F7C", -.35, T.z)


def _yard_stubble(shot, T, n=120):
    r = random.Random(3)
    grass_tufts(shot + " stub stubble", [(T(r.uniform(26, 100), r.uniform(-38, 40), .05), r.uniform(.7, 1.1)) for _ in range(n)], "#8496BE", 3, leaves=3)


def _open_house(shot, N, middle_post=True, column=(-1, 1)):
    """House at night, door open, the inside lamp-yellow with a hint of furniture shadows. `middle_post=False`: drop the middle porch post (from c57 on,
    the space between the two must be clear)."""
    house(shot + " house", N, "night", lamp_lit=True, door_open=True)
    if not middle_post:
        solids._present.discard(shot + " house·pillar")
        g, r = MeshBatch(N), HOUSE_WIDTH / 2
        for a in (q * (r - .3) for q in column):
            g.add_post([(a, .75, 1), (a, .75, 12.9)], [.42, .36], n=12)
        g.add_box((-r - .4, r + .4), (.4, 1.05), (12.45, 12.95)).build(shot + " pillar", flat_color("#454A66", "#353B57"), .06, True)
    ca, w = DOOR["a"], DOOR["width"] / 2
    # indoor floor and a brighter band of wall, so the doorway is a room and not a sheet of yellow paper
    MeshBatch(N).add_panel([(ca - w, 5.02, 1.04), (ca + w, 5.02, 1.04), (ca + w, 5.78, 1.04), (ca - w, 5.78, 1.04)]).build(shot + " sill", flat_color("#E2B26A"))
    MeshBatch(N).add_panel([(ca - w, 5.76, 1.0), (ca + w, 5.76, 1.0), (ca + w, 5.76, 2.5), (ca - w, 5.76, 2.5)]).build(shot + " floor inside", flat_color("#D8913A"))
    MeshBatch(N).add_panel([(ca + .2 + 1.5 * math.cos(2 * math.pi * j / 36), 5.74, 9.3 + 1.7 * math.sin(2 * math.pi * j / 36)) for j in range(36)]).build(shot + " halo inside", flat_color("#FBC86E"))


def _zones(shot, ds):
    """A few small puddles on the yard; ds = [(x, y, rx, ry)] in shot coordinates."""
    ground_spots(shot + " puddle", ds, "#8FA3CC", .06)


def background_c55(S, t):
    """Porch with the door open, wide shot. `farmer`: on the porch in the light patch; `farmer_enter`: in the door frame; `pillar`: foot of the post between the two;
    `ogre`: toes stopping just outside the edge; `bright`: light edge anchors."""
    scene_lights(S, 18)
    k = place_camera(S, 9.5, 60, 23.5, .84)
    N = Placement((0, 0), 52, (-1.2, .6))
    T = Placement((0, 0), 52 - 90, (-1.2, .6))

    def construct():
        _night_sky("c55", k, ((.52, .1, 1.5), (.71, .16, 1.3), (.95, .1, 1.5), (.6, .3, 1.2)), ((.8, .13, .26, .045), (.55, .2, .14, .025)), mountains=((230, 62, 44), (330, 84, 62)))
        _night_yard("c55", T)
        _open_house("c55", N)
        banana_clump("c55 banana", N(-19.5, 9), 13, "#4F6A83", "#66809A", 3)
        _zones("c55", [(k.point_val(.47, .95, z=0).x, k.point_val(.47, .95, z=0).y, 3.4, 1.2), (k.point_val(.93, .92, z=0).x, k.point_val(.93, .92, z=0).y, 3.0, 1.1)])
        _yard_stubble("c55", T)
        light_patch("c55 bright", N)

    build_once("c55", construct)
    return {"camera": k, "farmer": N(-4.3, 1.5, PORCH_HEIGHT), "farmer_enter": N(-4.5, 6.6, PORCH_HEIGHT), "pillar": N(MIDDLE_POST, .75, PORCH_HEIGHT), "ogre": N(3.3, -12.5), "bright": _light_patch_edges(N), "house": N, "edge_roof": N(MIDDLE_POST, -1, EAVE_HEIGHT),
            "scene": 18, "heading": {"farmer": 78, "ogre": -62}}


def background_c56(S, t):
    """Looking out from the porch, level with the eyes of the bowing ogre. `ogre`: where it stands; `expression`: eye line; `edge_x`: the vertical face of the door light,
    a finger poking out to its left (smaller x) is in the warm; `farmer_eye`: where the farmer's eyes are, out of frame."""
    scene_lights(S, 18)
    k = ShotFrame(S, (-2.8, -28, 11.4), (-.4, 0, 9.6), 27)
    T = Placement((-9, 0), 90)

    def construct():
        _night_sky("c56", k, ((.13, .1, 1.3), (.3, .2, 1.1), (.93, .13, 1.4), (.24, .37, 1.0)), ((.17, .17, .2, .035), (.86, .3, .22, .035)), (30, "#51648F"), ((-190, 70, 52), (-90, 44, 34)), 100)
        _night_yard("c56", T)
        _yard_stubble("c56", T, 90)

    build_once("c56", construct)
    return {"camera": k, "ogre": V((3.0, 0, 0)), "expression": V((1.4, -5.0, 12.0)), "edge_x": -2.6, "farmer_eye": V((-9.0, -9.5, 9.0)), "scene": 18, "heading": {"ogre": -34}}


def background_c57(S, t):
    """Handing over the bowl. `farmer`: porch edge (z=1); `ogre`: outside the light patch, bending down; `bowl`: where the two hands meet, INSIDE the door light;
    `bright`: light edge anchors. No post in the space between."""
    scene_lights(S, 18)
    k = place_camera(S, 8.5, 54, 17.6, .88, -.3)
    N = Placement((0, 0), 72, (-5.2, 3.4))
    T = Placement((0, 0), 72 - 90, (-5.2, 3.4))

    def construct():
        _night_sky("c57", k, ((.55, .09, 1.3), (.8, .07, 1.2), (.94, .2, 1.3)), ((.74, .17, .2, .035),), mountains=((250, 62, 40), (350, 84, 58)))
        _night_yard("c57", T)
        _open_house("c57", N, middle_post=False, column=(-1,))
        solids._present.discard("c57 house·leaf-roof")  # seen near edge-on, the thatch fringe and the dark lines form a brick pattern
        solids._ob["c57 house·roof"].modifiers["outline"].thickness *= .3
        _yard_stubble("c57", T)
        light_patch("c57 bright", N)
        q = k.point_val(.9, .945, z=0)
        _zones("c57", [(q.x, q.y, 2.4, .8)])

    build_once("c57", construct)
    farmer_, ogre_ = N(-3.6, .75, PORCH_HEIGHT), N(-2.4, -11.2)
    return {"camera": k, "farmer": farmer_, "ogre": ogre_, "bowl": farmer_.lerp(ogre_, .4) + V((0, 0, 6.6)), "bright": _light_patch_edges(N), "house": N, "scene": 18, "heading": {"farmer": 74, "ogre": -68}}


def _lights_scene19(S):
    """Scene 19: the ogre now sits in the door light. Warm lamp from the left, the far side still indigo."""
    c = scene_lights(S, 19)
    S.sun((-.72, -.62, .38))
    solids.set_lights(PALE_WARM_LIGHT["bright"], PALE_WARM_LIGHT["dark"], PALE_WARM_LIGHT["overlay"], PALE_WARM_LIGHT["ink"])
    return c


def background_c58(S, t):
    """Smooth indigo sky so the two horns stand out. `ogre`: where it SITS, mid-frame; `bowl`: right hand holding the bowl, frame left; `ceiling_z`: frame ceiling at
    the ogre's plane, the horn tips must be below it; `target_from`: the door side."""
    _lights_scene19(S)
    k = ShotFrame(S, (0, -34, 6.6), (0, 0, 10.35), 22.5)
    T = Placement((-6, 0), 90)

    def construct():
        _night_sky("c58", k, ((.08, .3, 1.0), (.93, .34, 1.1)), (), (20, "#5A6D9B"), (), 84)
        _night_yard("c58", T)

    build_once("c58", construct)
    return {"camera": k, "ogre": V((.9, 0, 0)), "bowl": V((-4.1, -4.4, 7.6)), "ceiling_z": k.point_val(.5, .0, y=0).z, "target_from": V((-1, -.8, .4)), "scene": 19, "heading": {"ogre": -8}}


def background_c59(S, t):
    """Low camera, the farmer against plain sky. `farmer`: mid-frame, stepped down into the yard; `arm_height`, `arm_low`: the two palm positions; the eave only peeks
    in at the upper left corner."""
    _lights_scene19(S)
    k = ShotFrame(S, (.2, -30, 4.4), (.2, 0, 7.7), 23)
    N, angle = Placement((0, 0), 50), k.point_val(.2, .18, y=5)
    p = N(HOUSE_WIDTH / 2 + 1.6, -1)
    N = Placement((0, 0), 50, (angle.x - p.x, 5 - p.y))  # put the roof corner at the right spot in the frame

    def construct():
        _night_sky("c59", k, ((.36, .07, 1.0), (.88, .13, 1.2), (.7, .24, .9)), ((.83, .33, .22, .035),), (22, "#51648F"), (), 92)
        ground_slab("c59 ground ground", -500, 500, -20, 420, "#4C5F8B", -.1)
        fore = set(solids._present)
        house("c59 house", N, "night", lamp_lit=True, jar=False)
        # only the eave edge is left in the frame corner
        solids._present.difference_update({n for n in solids._present - fore if n.split("·")[1] not in ("roof", "ridge", "leaf-roof")})

    build_once("c59", construct)
    return {"camera": k, "farmer": V((.2, 0, 0)), "arm_height": V((-3.5, -.9, 9.9)), "arm_low": V((3.4, -.9, 4.9)), "ogre_eye": V((9.5, -12, 11)), "scene": 19, "heading": {"farmer": 14}}


def background_c60(S, t):
    """Over the farmer's shoulder. `farmer`: left foreground, back turned, on the porch; `arm`: where the two hands cup; `ogre`: sitting in the yard, facing back;
    `bowl`: the ogre's porridge bowl, lower and farther than `arm` on one diagonal."""
    _lights_scene19(S)
    S.sun((-.5, -.8, .42))
    k = ShotFrame(S, (-1.2, -27, 11.8), (.2, 0, 8.9), 30)
    T = Placement((-5, 0), 90)

    def construct():
        _night_sky("c60", k, ((.42, .07, 1.1), (.94, .1, 1.2)), ((.45, .2, .16, .03),), (27, "#51648F"), (), 84)
        _night_yard("c60", T)

    build_once("c60", construct)
    return {"camera": k, "farmer": V((-5.0, -8.2, PORCH_HEIGHT)), "arm": V((-1.6, -8.9, 7.0)), "ogre": V((3.9, 1.2, 0)), "bowl": V((2.6, -4.4, 5.6)), "scene": 19, "heading": {"farmer": 140, "ogre": -28}}


def background_c61(S, t, match_cut=None, lid=(3.4, 4.35), thick=(.3, 1.45)):
    """Camera looking down about 41 degrees. `basket` goes from `basket_head` to `basket_standing`; `farmer_standing`: where the farmer stops; `ogre`: sitting hugging the basket;
    `ogre_bowl`, `farmer_bowl` (bowls), `food` (food), `frond_leaf` (banana leaf): where things sit on the porch; `lid`: center of the basket lid.
    The camera STAYS STILL, the move to the c62 moon is a dissolve. Only when `match_cut` = (second, second) is given does the camera slide so the lid lands at
    exactly 80% across, 24% down, 10.5% of the frame wide, which is the position and size of the c62 moon."""
    _lights_scene19(S)
    S.sun((-.55, -.5, .68))
    N = Placement((0, 0), 46, (-6.4, 4.2))
    T = Placement((0, 0), 46 - 90, (-6.4, 4.2))
    stop_point = N(-2.4, -6.0)
    head = stop_point + V((-3.0, 1.3, 0))
    center = stop_point + V((0, 0, lid[1]))
    heading, far, angle = V((0, math.cos(math.radians(41)), -math.sin(math.radians(41)))), 58.0, 0.0
    angle = 2 * math.degrees(math.atan(19.5 / 2 / far))
    frame_ratio, m = S.width / S.height, math.tan(math.radians(angle) / 2)
    r, u = V((1, 0, 0)), V((0, math.sin(math.radians(41)), math.cos(math.radians(41))))
    q = smooth_step((t - match_cut[0]) / (match_cut[1] - match_cut[0])) if match_cut else 0.0
    distance2 = lid[0] / .105 / (2 * m * frame_ratio)  # distance at which the lid is 10.5% of the frame width

    def point_at(fx, fy, d):
        return center - heading * d - r * ((fx - .5) * 2 * m * frame_ratio * d) - u * ((.5 - fy) * 2 * m * d)

    fx, fy, d = .45 + (.8 - .45) * q, .645 + (.24 - .645) * q, far + (distance2 - far) * q
    o = point_at(fx, fy, d)
    k = ShotFrame(S, o, o + heading * d, angle)

    def construct():
        _night_yard("c61", T, True)
        _open_house("c61", N, middle_post=False)
        light_patch("c61 bright", N)
        _yard_stubble("c61", T, 60)
        g, rd = MeshBatch(T), random.Random(9)  # glassy flooded field: a few horizontal sky streaks
        for _ in range(90):
            x, y, L = rd.uniform(22.5, 44), rd.uniform(-40, 40), rd.uniform(1.2, 3.2)
            g.add_panel([(x - .12, y, .12), (x, y - L, .12), (x + .12, y, .12), (x, y + L, .12)])
        g.build("c61 sheen water", flat_color("#D9E3EA"))
        Y = range(-45, 46, 5)
        edges = [YARD[1] - 1.5 * abs(y / 30) ** 4 + .6 for y in Y]
        MeshBatch(T).add_loops([[(x - .9, y, 0), (x - .5, y, .8), (x + .3, y, .8), (x + .8, y, 0)] for x, y in zip(edges, Y)]).build("c61 bank", flat_color("#5F739F", "#3F5079"), .06)
        grass_tufts("c61 stubble near", [(T(rd.uniform(22.5, 40), rd.uniform(-38, 38), .1), rd.uniform(.8, 1.2)) for _ in range(70)], "#6C80AC", 5, leaves=3)
        v = N(5.6, -14.5)
        _zones("c61", [(v.x, v.y, 2.6, 1.5)])

    build_once("c61", construct)
    a, c = thick
    travel = time_marks(t, [(a, 0.0), (a + .28, .2), (a + .4, .26), (a + .75, .72), (a + .84, .77), (c, 1.0, "dash")])  # two pedal strokes, the basket stalls between them
    basket_pos = head.lerp(stop_point, travel)
    backward = (head - stop_point).normalized()
    return {"camera": k, "basket": basket_pos, "basket_head": head, "basket_standing": stop_point, "farmer": basket_pos + backward * 3.6, "farmer_standing": stop_point + backward * 3.6, "ogre": stop_point + V((5.3, 4.3, 0)), "lid": center, "ogre_bowl": N(1.2, 1.2, PORCH_HEIGHT), "farmer_bowl": N(-8.8, 3.6, PORCH_HEIGHT),
            "food": N(-9.2, 2.2, PORCH_HEIGHT), "frond_leaf": N(5.0, .8, PORCH_HEIGHT), "bright": _light_patch_edges(N), "house": N, "matchcut": q, "scene": 19, "heading": {"farmer": 66, "ogre": -50}}
