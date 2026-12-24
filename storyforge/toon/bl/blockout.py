"""Rough blocks to exact scale, no faces: for testing doorways, under the eaves, under the bridge, under the mango branch. Not used in the film.

    blockout.farmer(x, y, z, heading, posture="standing"|"sitting", seat_z=2.4)   # 10 units to the top of the head, hat 4.5 wide; sitting, buttocks at height `seat_z`
    blockout.ogre(x, y, z, heading, posture="standing"|"sitting"|"crawl")         # 15 units to the top of the head, horn tips 18, belly 8 wide
    blockout.basket(x, y, z)                                                 # insulating basket 4.8 × 3.4

The origin (x, y, z) is the ground point between the two feet; sitting, it is the ground point under the buttocks. `heading`: 0 faces the camera,
90 to the right. The functions return {"peak", "height", "width"}.
Give different `item_name` when placing several of the same in one frame.
"""

import math

from solids import V, build_mesh, cel, ellipsoid, tube

RED, IVORY, BROWN, LEAF_HAT, BAMBOO = ("#B9533A", "#8B3527"), ("#E8D3A4", "#BD9A62"), ("#8A6A4C", "#624630"), ("#E8CB86", "#C49C55"), ("#C99B57", "#96693A")


def _axes_frame(x, y, z, heading):
    a = math.radians(heading)
    f, s = V((math.sin(a), -math.cos(a), 0)), V((math.cos(a), math.sin(a), 0))
    return lambda p: V((x, y, z)) + f * p[0] + s * p[1] + V((0, 0, p[2])), s


def farmer(x=0.0, y=0.0, z=0.0, heading=0.0, posture="standing", seat_z=2.4, item_name="rough farmer"):
    P, s = _axes_frame(x, y, z, heading)
    m = cel(*BROWN)
    seated = posture == "sitting"
    h = seat_z + .5 if seated else 4.2
    for q in (-1, 1):
        d = [(0, q * .55, h), (2.0, q * .6, h), (2.1, q * .6, h - .6), (2.0, q * .6, .35)] if seated else [(0, q * .55, h), (.05, q * .55, 2.8), (.05, q * .55, 1.5), (0, q * .55, .35)]
        tube(f"{item_name} leg{q}", [P(p) for p in d], [.55, .5, .45, .35], m)
        g = 2.0 if seated else 0
        tube(f"{item_name} table{q}", [P((g - .2, q * .6, .28)), P((g + .9, q * .6, .28))], [.3, .3], m, n=16, step_size=8)
        tube(f"{item_name} arm{q}", [P((0, q * 1.0, h + 3.1)), P((-.1, q * 1.35, h + 1.6)), P((.5 if seated else .2, q * 1.35, h + .2))], [.42, .36, .3], m, n=20)
    tube(f"{item_name} trunk", [P((0, 0, h - .3)), P((0, 0, h + 1.5)), P((0, 0, h + 3.2))], [1.0, 1.0, .75], m, side_dir=s, flatten=[.75, .8, .75])
    peak = h + 5.8
    ellipsoid(f"{item_name} head", P((.15, 0, peak - 1.15)), (1.05, 1.05, 1.15), m)
    n = 40
    d = [P((r * math.cos(2 * math.pi * j / n) + .1, r * math.sin(2 * math.pi * j / n), peak + u)) for r, u in ((.02, .75), (2.25, -.85), (2.2, -.95)) for j in range(n)]
    build_mesh(f"{item_name} hat", d, [(i * n + j, (i + 1) * n + j, (i + 1) * n + (j + 1) % n, i * n + (j + 1) % n) for i in (0, 1) for j in range(n)], cel(*LEAF_HAT))
    return {"peak": P((.15, 0, peak)), "height": peak + .75, "width": 4.5}


def ogre(x=0.0, y=0.0, z=0.0, heading=0.0, posture="standing", item_name="rough ogre"):
    P, s = _axes_frame(x, y, z, heading)
    m, lean = cel(*RED), {"standing": 0, "sitting": 0, "crawl": 52}[posture]
    h = {"standing": 3.6, "sitting": .2, "crawl": 3.6}[posture]  # belly bottom
    a = math.radians(lean)
    setback = -1.6 if lean else 0

    def T(f, q, u):
        """Point on the body; u measured from the belly bottom, leaning about the hips."""

        w = u - 2.0
        return P((setback + f * math.cos(a) + w * math.sin(a), q, h + 2.0 + w * math.cos(a) - f * math.sin(a)))

    tube(f"{item_name} trunk", [T(0, 0, 1.6), T(0, 0, 3.4), T(-.15, 0, 5.6), T(.1, 0, 7.6)], [3.2, 4.0, 3.35, 2.1], m, side_dir=s, flatten=[.92, .92, .92, .92], n=48)
    c = lambda f, q, u: T(1.1, 0, 9.4) + (P((f, q, u)) - P((0, 0, 0)))
    ellipsoid(f"{item_name} head", c(0, 0, 0), (2.3, 2.3, 2.0), m)
    for q, height, out in ((1, 5.0, 2.5), (-1, 4.0, 3.5)):
        tube(f"{item_name} horn{q}", [c(0, q * 1.4, 1.1), c(0, q * (out - .2), 2.2), c(0, q * out, height - 1), c(0, q * (out - .5), height)], [.6, .5, .32, .05], cel(*IVORY), n=20)
    down = V((0, 0, -1))
    for q in (-1, 1):
        v = T(.2, q * 2.7, 6.6)
        length = min(5.6, v.z - z - 1.0)
        tube(f"{item_name} arm{q}", [v, v + s * q * 1.7 + down * length * .4, v + s * q * 1.6 + down * length], [1.15, .95, .85], m, n=24)
        if posture == "sitting":
            tube(f"{item_name} leg{q}", [P((1.6, q * 2.0, 1.2)), P((4.6, q * 2.4, 1.1))], [1.2, 1.1], m, n=24)
            ellipsoid(f"{item_name} table{q}", P((5.4, q * 2.4, 1.6)), (.8, .8, 1.6), m)
        else:
            tube(f"{item_name} leg{q}", [P((0, q * 1.9, 4.6)), P((0, q * 1.9, .9))], [1.4, 1.2], m, n=24)
            tube(f"{item_name} table{q}", [P((-.6, q * 1.9, .65)), P((1.9, q * 1.9, .65))], [.68, .68], m, side_dir=s, flatten=[1, 1], n=20)
    d = c(0, 0, 2.0)
    return {"peak": d, "height": d.z - z + 3, "width": 8.0}


def basket(x=0.0, y=0.0, z=0.0, item_name="rough basket"):
    P, s = _axes_frame(x, y, z, 0)
    m = cel(*BAMBOO)
    tube(item_name, [P((0, 0, .06)), P((0, 0, 1.3)), P((0, 0, 2.5))], [1.7, 2.4, 2.0], m, side_dir=s, n=40, rounded=False)
    tube(f"{item_name} lid", [P((0, 0, 2.5)), P((0, 0, 2.9)), P((0, 0, 3.4))], [2.05, 1.7, .2], cel(*LEAF_HAT), side_dir=s, n=40, rounded=False)
    return {"peak": P((0, 0, 3.4)), "height": 3.4, "width": 4.8}
