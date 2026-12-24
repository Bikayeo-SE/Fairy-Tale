"""Backgrounds of scenes 10, 15, 17: the clearing with the old mango tree in the cajuput forest, used three times: late-morning sun, rainy night,
night with the rain easing.

The day version matches `village.background_c32` (same colors, same cajuput trunks). Night: the mango trunk is the left side of the gap, the dot of the farmer's
window sits between the mango and one cajuput trunk.
"""

import math
import random

import solids
from rain_background import rain, rain_rings
from solids import V, ellipsoid, tube
from timing import blend, smooth_step, time_marks
from village import (
    LAMP_YELLOW,
    MANGO_BRANCH_HEIGHT,
    SCENE_LOOKS,
    MeshBatch,
    banana_clump,
    build_once,
    cajuput_trunks,
    canopy,
    distant_treeline,
    ellipse_points,
    falling_leaves,
    flat_color,
    grass_tufts,
    ground_slab,
    ground_spots,
    mango_tree,
    place_camera,
    scene_lights,
    sky_band,
)

DAY = {"opening": "#D3E5B8", "far": "#BFD6A0", "ground": "#B4CB8C", "cajuput_far": ("#DDE6C4", ""), "bush_far": "#A9C588", "cajuput": ("#E9EBD3", "#CBD5B2", "#C3CBA6"), "bush": "#9BBB79", "near": ("#F4F0DF", "#D3D6BD", "#B9B797"),
        "glade": "#7FA763", "lines": "#CFD6A2", "sun": "#F1F1C4", "dissolve": "#A9C784", "canopy_near": "#8DB26C", "grass": "#6F9656", "mango": ("#8A7A63", "#6C5E4C"), "leaf": ("#6E9A55", "#547D45"), "banana": ("#86B45C", "#BDD694")}
NIGHT = {"opening": "#33456F", "far": "#2C3C64", "ground": "#2A3A63", "cajuput_far": ("#42548A", ""), "bush_far": "#2F4070", "cajuput": ("#4C5F8E", "#3E5080", "#37487A"), "bush": "#283860", "near": ("#5A6D9C", "#465886", "#3C4D7C"),
       "glade": "#24345C", "lines": "#3D5082", "sun": "#4B5F94", "dissolve": "#22315A", "canopy_near": "#1C294C", "grass": "#1B2747", "mango": ("#33426C", "#263459"), "leaf": ("#2B3D66", "#223257"), "banana": ("#36507A", "#54709A")}


def mango_fruit(item_name, p, k=1.0, outline=.06, stalk=None):
    """Ripe mango centered at `p`; `stalk`: the point on the branch where the stalk hangs (if omitted the fruit has left the branch)."""
    p = V(p)
    if stalk is not None:
        tube(item_name + "·stem", [p + V((.1, 0, .85 * k)), p.lerp(V(stalk), .6) + V((.12, 0, .1)), V(stalk)], [.07, .07, .08], flat_color("#6C5E4C"), outline * .6, step_size=8, n=8)
    ellipsoid(item_name, p, (.78 * k, .66 * k, .95 * k), flat_color("#F0A93A", "#D3842B"), outline=outline)
    MeshBatch().add_panel(ellipse_points(p.x - .26 * k, p.z + .34 * k, .17 * k, .26 * k, p.y - .68 * k, 14)).build(item_name + "·shade", flat_color("#FBD27C"))


def stalk_leaves(item_name, p, sway=0.0):
    """Three leaves spread over the stalk of the mango about to fall, so the fruit reads as hanging and not floating in front of the branch."""
    g = MeshBatch()
    for i, (angle, L) in enumerate(((2.75, 1.7), (.35, 1.75), (1.35, 1.3))):
        angle += .3 * sway * (1 - .4 * i)
        d, w = V((math.cos(angle), 0, math.sin(angle))) * L, V((-math.sin(angle), 0, math.cos(angle))) * L
        g.add_panel([tuple(V(p) + V((0, -.02 * i, 0)) + d * u + w * v) for u, v in ((0, 0), (.3, .16), (.7, .12), (1, 0), (.7, -.12), (.3, -.16))])
    g.build(item_name, flat_color(DAY["leaf"][0]), .04)


def canopy_edge(item_name, y, x, z0, z1, r0, side_dir, swatch, grain=1):
    """Vertical canopy edge: a column of overlapping round domes, so the end of a treeline is not cut straight. `side_dir` +1: canopy on the right of the edge."""
    r, g, z = random.Random(grain), MeshBatch(), z0
    while z < z1:
        q = r0 * r.uniform(.7, 1.15)
        g.add_panel(ellipse_points(x + side_dir * q * r.uniform(-.1, .4), z, q, q, y - .1 * len(g.m), 28))
        z += q * r.uniform(.8, 1.1)
    g.build(item_name, flat_color(swatch))


# ───────────────────────── scene 10
def moving_branch(item_name, C, R, up_=0.0, sway=0.0, grain=5, num=30, start=.2, keep_clear=None):
    """The movable mango branch of c33, c34: `C` midline points, `R` radii. `up_`: how many units the branch is lifted (+) or pulled down (−) at the third
    point, the base staying still; `sway` −1..1: leaves fanning about their stalks; `keep_clear` (x, half width): space where no leaves grow.
    Returns a function giving the point on the branch for u 0..1."""
    C = [V(p) + V((0, 0, up_ * w)) for p, w in zip(C, (0, .55, 1, 1.25))]
    tube(item_name, C, R, flat_color(*DAY["mango"]), .07, n=18)
    r, a, b = random.Random(grain), MeshBatch(), MeshBatch()
    for k in range(num):
        p = solids.cr(C, r.uniform(start, 1)) + V((0, r.uniform(-.9, .9), r.uniform(.3, 1.9)))
        angle, L, phase_mix = r.uniform(-2.6, -.5), r.uniform(1.5, 2.4), r.uniform(.6, 1.3)
        if keep_clear and abs(p.x + .5 * L * math.cos(angle) - keep_clear[0]) < keep_clear[1]:
            continue
        angle += .4 * sway * phase_mix
        d, w = V((math.cos(angle), 0, math.sin(angle))) * L, V((-math.sin(angle), 0, math.cos(angle))) * L
        (a if k % 3 else b).add_panel([tuple(p + d * u + w * v) for u, v in ((0, 0), (.3, .14), (.7, .11), (1, 0), (.7, -.11), (.3, -.14))])
    a.build(item_name + "·leaf", flat_color(DAY["leaf"][0]))
    b.build(item_name + "·leaf2", flat_color(DAY["leaf"][1]))
    return lambda u: solids.cr(C, u)


def _day_forest(k, mango, cajuput, middle, x0=-90, x1=100, banana=None):
    """Clearing in the forest, daytime. `cajuput`, `middle`: x of the near trunk and the middle trunk, leaving room behind people's heads."""
    m, r = DAY, random.Random(12)
    sky_band("forest faint", 260, -30, 40, m["opening"], 900)
    distant_treeline("canopy faint", 250, -400, 480, 58, m["opening"], 6, 16, -30)
    distant_treeline("canopy far", 150, -260, 340, 27, m["far"], 7, 9, -20, .5)
    ground_slab("ground forest", -400, 480, -45, 250, m["ground"])
    cajuput_trunks("cajuput far", [(q + r.uniform(-4, 4), 92 + r.uniform(-8, 8), .85, r.uniform(-2, 2)) for q in range(-160, 170, 15)], m["cajuput_far"][0], "", "", 0, 2, 74)
    distant_treeline("bush far", 74, -200, 270, 9, m["bush_far"], 9, 4.5, animatic=.5)
    cajuput_trunks("cajuput middle", [(x, y, 1.0, n) for x, y, n in middle], *m["cajuput"], 0, 3, 60)
    distant_treeline("bush middle", 34, -160, 220, 5.6, m["bush"], 10, 3.2, animatic=.6)
    cajuput_trunks("cajuput near", [(x, y, 1.35, n) for x, y, n in cajuput], *m["near"], .05, 4)
    grass_tufts("fern frond", [(V((r.uniform(x0, x1), r.uniform(12, 17), 0)), r.uniform(1.5, 2.8)) for _ in range(70)], m["glade"], 6, leaves=7)
    ground_slab("path worn", x0 - 60, x1 + 60, -8.5, 6.4, m["lines"], .02, None, 8)
    x, y = mango
    MeshBatch().add_post([V((x, y, -.4)), V((x - .4, y, 7)), V((x + .3, y, 13)), V((x - .8, y, 24)), V((x - 2, y, 40))], [2.6, 1.9, 1.8, 1.5, 1.1], n=14, step_size=4).build("mango", flat_color(*m["mango"]), .07, True)
    MeshBatch().add_loops([[(mango[0] + q * math.cos(a), mango[1] + .7 * q * math.sin(a), z) for a in [2 * math.pi * j / 18 for j in range(18)]] for q, z in ((4.0, -.1), (3.1, .55), (2.3, 1.5))]).build("mango·stub", flat_color(*m["mango"]), .06, True)
    if banana:
        banana_clump("banana", V((*banana, 0)), 11, *m["banana"], 3, 7, .05)
    canopy("canopy middle", 40, -200, 270, 37, m["dissolve"], 5, 5)


# where the branch is when caught between the horns (height, depth), and how far the branch springs up when the horn slips free
BRANCH_CATCH_Z, BRANCH_Y, BRANCH_SLIP = 16.2, -.35, 2.5


def background_c33(S, t, with_fruit=True, up_=0.0, sway=0.0):
    """The mango trunk stands between the two. `ogre`: under the branch, on the right; `farmer`: on the left; `branch`: point where the horn catches (on the branch);
    `sun`: center of the sunny ground patch to point down at; `fruit`: center of the mango above the ogre's head, `stalk`: where it hangs.
    `up_`, `sway`: branch lifted by the horn and leaves shaking (see `moving_branch`); the fruit above the ogre's head follows the branch."""
    scene_lights(S, 10)
    k = place_camera(S, 12.0, 46, 25.5, .81)
    xq, xb, xx = k.point_val(.765, .5, y=0).x, k.point_val(.245, .5, y=0).x, k.point_val(.455, .5, y=1.6).x
    sun, hanging = V((xq - 6.6, -1.2, .1)), V((xq + .4, -.3, BRANCH_CATCH_Z + 1.9 + up_))
    q = V((xq + .4, -1.75, BRANCH_CATCH_Z + .75 + up_))

    def construct():
        _day_forest(k, (xx, 1.6), [(-24.5, 13, -1.2), (-17.4, 15, 1.0), (26, 14, 1.4)], [(-33, 46, 1), (-8.5, 50, -1), (1.2, 47, 1), (31, 45, -1.5), (39, 48, 1)], banana=(xq + 9.6, 8.5))
        ground_spots("sun outline", [(sun.x, sun.y, 4.5, 4.7)], "#E6E8B8", .05, 44, 3)
        ground_spots("sun", [(sun.x, sun.y, 3.9, 4.1)], "#FFFBD6", .08, 44, 3)
        ground_spots("spot sun", [(-19, -1.8, 2.8, 1.3), (-11.4, 3.4, 2.2, 1.0), (15.5, -3.4, 2.8, 1.1), (20, 3, 2.6, 1.1), (-2.6, -6.6, 1.7, .8)], DAY["sun"], .05, 30, 2)
        r = random.Random(7)
        ground_spots("leaf rotten", [(r.uniform(-24, 24), r.uniform(-9, 5), r.uniform(.25, .5), r.uniform(.12, .25)) for _ in range(46)], "#A3AE6C", .1, 7)
        canopy("canopy near", 13, -44, 52, 26.6, DAY["canopy_near"], 6, 3.2)
        grass_tufts("grass near", [(V((x, -13 + r.uniform(-1, 1), -.4)), r.uniform(.8, 1.4)) for x in (-16.5, -15.4, -14.6, -13.4, 13.8, 15, 16.2)], DAY["grass"], 7)

    build_once("c33", construct)
    # the branch sits between the two horns: the lower horn behind, the higher horn in front
    branch = moving_branch("mango·branch", [(xx, 1.6, 13.4), (xx + 5, .1, BRANCH_CATCH_Z - .1), (xq + .5, BRANCH_Y, BRANCH_CATCH_Z), (xq + 11, -.6, BRANCH_CATCH_Z + 2.8)], [1.25, .85, .6, .38], up_, sway, start=.3, keep_clear=(xq + .4, 1.5))
    for i, u in enumerate((.86, .955)):  # a few more fruit toward the branch tip
        p = branch(u) + V((.16 * sway, -.3, -2.1))
        mango_fruit(f"mango·left{i}", p, .8, stalk=branch(u))
    if with_fruit:
        mango_fruit("mango·left", q, 1.0, stalk=hanging)
        stalk_leaves("mango·leaf stem", q + V((.08, -.1, .95)), sway)
    falling_leaves("leaf fallen", t, lambda s: 0, 40, "#C9C46A", 1.6, 3, y=(5, 12))
    return {"camera": k, "ogre": V((xq, 0, 0)), "farmer": V((xb, 0, 0)), "scene": 10, "branch": V((xq + .5, BRANCH_Y, BRANCH_CATCH_Z + up_)), "sun": sun, "fruit": q, "stalk": hanging, "heading": {"ogre": -55, "farmer": 70}}


def background_c34(S, t, falling=None, up_=0.0, sway=0.0, with_fruit=True):
    """Close on the ogre. `ogre`: where it stands; `branch`: branch running across the top edge; `fruit`: center of the fruit while still hanging.
    `falling`: center of the mango once off the branch (world point).
    `up_`: how far the branch is from the horn catch (as in c33), fully slipped is BRANCH_SLIP; `with_fruit=False`: let the shot draw the fruit itself."""
    scene_lights(S, 10)
    k = place_camera(S, 13.0, 34, 12.8, 1.545)
    xq = k.point_val(.56, .5, y=0).x
    q, hanging = V((xq + .4, -1.75, BRANCH_CATCH_Z + .75 + up_)), V((xq + .4, -.3, BRANCH_CATCH_Z + 1.9 + up_))

    def construct():
        m = DAY
        sky_band("forest faint", 260, -30, 40, m["opening"], 900)
        distant_treeline("canopy faint", 250, -400, 480, 58, m["opening"], 6, 16, -30)
        distant_treeline("canopy far", 150, -260, 340, 15, m["far"], 7, 9, -20, .35)
        cajuput_trunks("cajuput middle", [(-19.5, 44, 1.1, 1), (-13.4, 50, .9, -.6), (21.5, 46, 1.1, -1)], *m["cajuput"], 0, 3, 60)

    build_once("c34", construct)
    moving_branch("branch", [(xq - 14, .8, BRANCH_CATCH_Z - 1.0), (xq - 6, .1, BRANCH_CATCH_Z - .1), (xq + .5, BRANCH_Y, BRANCH_CATCH_Z), (xq + 13, -.6, BRANCH_CATCH_Z + 2.6)], [1.0, .85, .6, .38], up_, sway, start=.02, keep_clear=(xq + .4, 1.5))
    if not with_fruit:
        pass
    elif falling is None:
        mango_fruit("mango·left", q, stalk=hanging)
    else:
        mango_fruit("mango·left", falling)
    return {"camera": k, "ogre": V((xq, 0, 0)), "fruit": q, "stalk": hanging, "branch": V((xq + .5, BRANCH_Y, BRANCH_CATCH_Z + up_)), "scene": 10, "heading": {"ogre": -15}}


# ───────────────────────── scenes 15, 17
XE, YE = -1.0, 8.0  # how far the night mango tree stands from the left edge of frame c46 (x, y)


def _night_clearing(k, width=False):
    """Night clearing seen from c46's high camera (`k`: c46's camera, even when the shot is using another camera). Returns the fixed anchors."""
    m, r = NIGHT, random.Random(12)
    mango = V((k.point_val(.075, .5, y=YE).x, YE, 0))
    cajuput = k.point_val(.222, .5, y=30).x
    xq = k.point_val(.64, .5, y=0).x
    window_dot = k.point_val(.172, .325, y=88)

    def construct():
        sky_band("sky behind forest", 420, -60, 160, "#4A5F95", 1400, 3)
        distant_treeline("canopy far", 190, -66, 300, 21, "#3A4C7D", 7, 9, -20, .4)
        distant_treeline("canopy far left", 191, -330, -150, 17, "#3A4C7D", 8, 9, -20, .5)
        ground_slab("ground forest", -400, 400, -45, 300, m["ground"])
        # pale patch behind the ogre: wet ground reflecting the sky, two shades lighter
        ground_spots("span pale 1", [(xq + 1, 17, 25, 36)], "#3A4C7F", .03, 60, 2)
        ground_spots("span pale 2", [(xq + .5, 10, 18.5, 24)], "#4D6199", .05, 60, 3)
        ground_spots("span pale 3", [(xq, 1.5, 12.5, 7.6)], "#5C71AA", .07, 60, 4)
        canopy_edge("edge canopy", 189, -64, -4, 17, 6, 1, "#3A4C7D", 2)
        canopy_edge("edge canopy left", 188, -152, -4, 13, 6, -1, "#3A4C7D", 5)
        distant_treeline("edge forest", 122, -280, 260, 12, "#304170", 9, 5.5, animatic=.6)
        ds = [(-104, 84), (-88, 98), (-73, 82), (-47, 104), (26, 100), (48, 90), (66, 98), (82, 84), (100, 96)]
        cajuput_trunks("cajuput far", [(x, y, .85, r.uniform(-2, 2)) for x, y in ds], *m["cajuput_far"], "", 0, 2, 74)
        cajuput_trunks("cajuput middle", [(cajuput, 30, .95, -.6), (-58, 40, 1.0, 1), (-78, 34, 1.1, -1), (42, 44, 1.0, 1), (54, 36, 1.1, -1)], *m["cajuput"], 0, 3, 60)
        cajuput_trunks("cajuput near", [(mango.x - 15, 12, 1.35, -1), (mango.x - 31, 16, 1.35, 1.2), (31.5, 13, 1.35, 1)], *m["near"], .05, 4)
        mango_tree("mango", mango.x, mango.y, m["mango"], m["leaf"], fruits=0)
        MeshBatch().add_loops([[(mango.x + q * math.cos(a), mango.y + .7 * q * math.sin(a), z) for a in [2 * math.pi * j / 18 for j in range(18)]] for q, z in ((4.0, -.1), (3.1, .55), (2.3, 1.5))]).build("mango·stub", flat_color(*m["mango"]), .06, True)
        banana_clump("banana", V((xq + 15.5, 6.5, 0)), 10.5, *m["banana"], 3, 7, .05)
        grass_tufts("fern frond", [(V((x, r.uniform(9, 24), 0)), r.uniform(1.5, 2.8)) for x in [r.uniform(-62, -24) for _ in range(26)] + [r.uniform(24, 46) for _ in range(20)]], m["glade"], 6, leaves=7)
        ground_spots("puddle", [(-9.5, -4.5, 3.6, 1.7), (xq + 11, -5.5, 3.2, 1.5), (-33, -3, 3.6, 1.6), (-46, 2, 4, 1.8)], "#5F75B0", .09, 34, 4)
        ground_spots("puddle bright", [(-8.8, -4.0, 1.7, .5), (xq + 11.6, -5.0, 1.5, .4), (-32.4, -2.6, 1.6, .4), (-45, 2.4, 1.8, .5)], "#93A6D4", .12, 24, 6)
        w = .0062 * 2 * k.f.dot(window_dot - k.o) * k.t * k.aspect
        h = w * .92
        MeshBatch().add_panel([(window_dot.x - w, window_dot.y, window_dot.z - h), (window_dot.x + w, window_dot.y, window_dot.z - h), (window_dot.x + w, window_dot.y, window_dot.z + h), (window_dot.x - w, window_dot.y, window_dot.z + h)]).build("spot door pane", flat_color(LAMP_YELLOW))
        MeshBatch().add_loops([[(window_dot.x + a * w * 2.6, window_dot.y + b, window_dot.z + z * h) for a, z in ((-1.3, -3), (1.3, -3), (1.3, 1.5), (0, 3.4), (-1.3, 1.5))] for b in (1, 2)]).build("shape house far", flat_color("#24335C"))
        grass_tufts("grass near", [(V((x, -17 + r.uniform(-1.5, 1), -.2)), r.uniform(1.0, 1.8)) for x in (-62, -57, -51, -46, -41, -36, -31, -19.5, -18, -16.6, 15.4, 17, 18.6)], m["grass"], 7)

    return mango, cajuput, xq, window_dot, construct


def _camera_c46(S, x=0.0, near=1.0):
    return place_camera(S, 22, 62, 27.0 * near, .865, x)


def background_c46(S, t, density=1.0):
    """Rainy night, high still camera. `ogre`: sitting spot; `spots`: the window dot (`gaze_enter` this point); `slit`: middle of the tree gap at face height;
    `density` 0..1 rain density."""
    scene_lights(S, 15)
    k = _camera_c46(S)
    mango, cajuput, xq, d, construct = _night_clearing(k)
    build_once("c46", construct)
    empty = ((.12, .16, .56, .46),)  # from the dot to the ogre's face the rain thins right out
    rain("rain far", k, t, "#6F84BC", 120, (18, 70), density, length=.05, keep_clear=empty, grain=3)
    rain("rain middle", k, t, "#8FA2D2", 70, (4, 12), density, length=.06, breadth=.0014, keep_clear=empty, grain=4)
    rain("rain near", k, t, "#A9B9E0", 26, (-16, -8), density, length=.085, breadth=.0018, fall_speed=2.1, keep_clear=((.12, .1, .82, 1.0),), grain=5)
    rain_rings("splash", t, (-24, 24, -13, 22), "#8396C8", 60, density, .7, grain=2)
    return {"camera": k, "ogre": V((xq, 0, 0)), "spots": d, "slit": V(((mango.x + cajuput) / 2 + 1, 18, 9)), "mango": mango, "branch": V((mango.x + 12, YE - .8, MANGO_BRANCH_HEIGHT + .9)), "scene": 15, "heading": {"ogre": -25}}


def background_c47(S, t, warmth=0.0, density=.7):
    """Level with the ogre's eyes, no window dot. `ogre`: sitting spot; `expression`: where the face should be; `leaf`: the leaf sheet's spot; `warmth` 0..1: fireflies
    gradually lighting the figure warm."""
    c = scene_lights(S, 15)
    if warmth:
        q = lambda a, b: "#" + "".join(f"{round(blend(int(a[i:i + 2], 16), int(b[i:i + 2], 16), warmth)):02X}" for i in (1, 3, 5))
        solids.set_lights(q(c["bright"], "#FFE2B0"), q(c["dark"], "#B39CA8"), c["overlay"], blend(c["ink"], .1, warmth))
    k = place_camera(S, 9.0, 34, 13.0, 1.17)
    xq = k.point_val(.6, .5, y=0).x

    def construct():
        m = NIGHT
        sky_band("forest faint", 260, -60, 90, "#33456F", 900)
        distant_treeline("canopy far", 150, -200, 200, 34, "#3A4C7D", 7, 10, -30, .4)
        distant_treeline("span pale", 120, -120, 120, 40, "#4C6099", 5, 9, -30, .2)
        distant_treeline("canopy left", 100, -95, xq - 27, 34, "#33456F", 7, 8, -30, .45)
        distant_treeline("canopy right", 100, xq + 27, 110, 37, "#33456F", 3, 8, -30, .45)
        canopy_edge("edge left", 99, xq - 28, -10, 34, 7, -1, "#33456F", 3)
        canopy_edge("edge right", 99, xq + 28, -10, 38, 7, 1, "#33456F", 4)
        distant_treeline("bush far", 70, -120, 120, 4.6, "#3A4C7D", 9, 4, animatic=.5)
        cajuput_trunks("cajuput middle", [(-24, 40, 1.1, 1), (-17.5, 46, .95, -.6), (26, 42, 1.1, -1)], *m["cajuput"], 0, 3, 60)
        banana_clump("banana", V((xq + 12, 8, 0)), 13, *m["banana"], 3, 7, .05)
        ground_slab("ground forest", -200, 200, -30, 69, "#3D5082")

    build_once("c47", construct)
    rain("rain far", k, t, "#7F93C8", 60, (16, 60), density, length=.075, breadth=.0016, keep_clear=((.3, .1, .82, 1.0),), grain=3)
    rain("rain near", k, t, "#A9B9E0", 16, (-8, -5), density, length=.11, breadth=.002, fall_speed=2.1, keep_clear=((.16, 0, .9, 1.0),), grain=5)
    return {"camera": k, "ogre": V((xq, 0, 0)), "expression": k.point_val(.57, .5, y=-1), "leaf": k.point_val(.42, .17, y=-1.5), "scene": 15, "heading": {"ogre": -30}}


def background_c52(S, t, x=None, density=None):
    """The c46 patch of forest, camera a bit closer then drifting left after the ogre. `ogre`: sitting spot at shot start; `curve(u)`: path 0..1 to the left,
    ducking under the branch; `steam`: points for the steam trail (tree gap → in front of the trunk → nose); `outline`: 0..1 moonlit rim on the back."""
    k0 = _camera_c46(S)
    mango, cajuput, xq, d, construct = _night_clearing(k0)
    scene_lights(S, 17)
    x = time_marks(t, [(2.3, 0.0), (4.8, -27.0)]) if x is None else x
    k1 = _camera_c46(S, -26.0, .93)
    k = _camera_c46(S, x + 1.0, .93)
    build_once("c52", construct)

    def build_clearing():  # toward the house: the canopy thins, a clear sky opens with a few stars
        sky_band("sky yoke", 410, -60, 160, "#6F84B8", 900, 0)
        g = MeshBatch()
        for fx, fy, q in ((.04, .05, 1.3), (.13, .11, 1.0), (.2, .035, 1.2), (.09, .15, .9)):
            p = k1.point_val(fx, fy, y=400)
            g.add_panel(ellipse_points(p.x, p.z, q, q, 400, 8))
        g.build("star", flat_color("#E4EAF6"))
        ground_spots("ground moon 1", [(mango.x - 13, 4, 20, 20)], "#3F5389", .035, 60, 5)
        ground_spots("ground moon 2", [(mango.x - 14, 0, 13, 9)], "#566BA5", .06, 60, 6)

    build_once("c52 quang", build_clearing)
    density = time_marks(t, [(0, .55), (4.3, 0.0)]) if density is None else density
    if density > 0:
        rain("rain far", k, t, "#6F84BC", 120, (18, 70), density, length=.05, keep_clear=((.1, .16, .56, .46),), grain=3)
        rain("rain middle", k, t, "#8FA2D2", 70, (4, 12), density, length=.06, breadth=.0014, keep_clear=((.1, .16, .56, .46),), grain=4)
        rain_rings("splash", t, (-50, 24, -13, 22), "#8396C8", 80, density, .7, grain=2)

    def route(u):
        """The ogre walking left from where it sat; halfway it is right under the mango branch (the near half of the branch, y smaller than the body)."""
        return V((xq + (mango.x - 9 - xq) * u, -.6 * smooth_step(u * 2), 0))

    tree_gap = V(((mango.x + cajuput) / 2 + .6, 24, 10.5))
    steam = [d + V((0, -8, -1)), tree_gap, V((mango.x + 8, 3.5, 9.4)), V((mango.x + 16, -1.2, 8.0)), V((xq - 8, -2.2, 10.6)), V((xq - 3.4, -2.4, 10.4))]
    return {"camera": k, "ogre": V((xq, 0, 0)), "curve": route, "steam": steam, "spots": d, "slit": tree_gap, "mango": mango, "branch": V((mango.x + 12, YE - .8, MANGO_BRANCH_HEIGHT + .9)), "outline": smooth_step((t - 3.4) / 1.2), "scene": 17, "sky": SCENE_LOOKS[17]["sky"],
            "heading": {"ogre": -90}}
