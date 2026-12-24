"""Props that last the whole film: one function each, taking a mesh name, placement, heading, scale; returns an anchor dict (world coordinates).
Runs in Blender.

    N = farmer.draw(S, **farmer.posture("push", -4, 0, 0, 90, thing=(0, 0, 1.7)));  props.cosy_basket("basket", (0, 0, 0), t=t)
    N = ogre.draw(S, ..., arm_right=ogre.pinch_hold("right", p))
    props.bowl("ogre bowl", N["right"]["clamp"], props.OGRE_BOWL_R, N["right"]["pinch_axis"], middle=True, porridge=1)

Common: `p` is the bottom point (or grip point, noted per function), `up_` the direction of the mouth/top (default straight up), `heading` the rotation
about the vertical axis (0 is the front facing the camera), `k` the scale. Colors use `cel` so they take the shot's lighting (they turn blue at night).

    prop                    functions                               anchors returned
    basket on farmer's back back_basket(item_name, N)               mouth, bottom
    radish with leaves      radish, leaf                            middle, finger (leaf end), lower (root tail) | tip
    leaf pile               leaf_pile                               center (hug with ogre.hug_object), peak, r
    sheaf (red tie), ear    rice_sheaf, rice_ear                    bottom (the string), angle (butt), shade (ears), mustache | tip
                                                                    resting spot on the farmer's shoulder: farmer_shoulder(N)
    handheld root tuft      root_tuft                               middle, finger     stuck on lip: ogre.draw(mustache=1); porridge smear: ogre.draw(porridge=1)
    porridge bowl, spoon    bowl (FARMER_BOWL_R, OGRE_BOWL_R), spoon    center, mouth, u, handle_ladle | handle, snout, droplet
    small, long dipper      dipper, long_dipper(item_name, N)       handle, snout (center of the mouth), droplet
    pour, one steam wisp    water_stream, steam
    4.8 × 3.4 cosy, lid     cosy_basket, lid                        hug (center to hug/push), r, lid, peak
    banana leaf             banana_leaf                             stalk, tip
    film title sign         title_sign                              edge_left, edge_right
    clay pot, big jar       pot, jar                                mouth, eye_porridge, r
    hoe in hand, shoulder, planted  hoe, standing_hoe (wraps village.hoe)   handle, blade
    handful of rice, lantern  rice_handful, lantern (wraps village.lantern)
    apron: ogre.draw(apron=1);  scarf: farmer.scarf_wrap, farmer.scarf_drape, farmer.scarf_strip, on a horn it is ogre.draw(scarf=1)
"""

import math
import random
from pathlib import Path

import bpy
import village
from mathutils import Matrix
from solids import V, build_mesh, cel, cr, ellipsoid, tube
from timing import bounce, clamp, smooth_step

FARMER_BOWL_R, OGRE_BOWL_R = .7, 1.1  # mouth radius of the two bowls, constant for the whole film
STRAW, STRAW_DARK = ("#F0D58C", "#CFA653"), "#B98A3E"
EARTH, WOOD, BAMBOO = ("#F3E9D2", "#D2C2A0"), ("#A9793F", "#7F5729"), ("#C9A15C", "#96703A")
LEAF, LEAF_DARK, LEAF_YOUNG, LEAF_VEIN = ("#7FB04E", "#588638"), ("#5F9440", "#40702F"), ("#93BE5B", "#699643"), "#C6D98A"
RADISH_COLOR, RICE, ROOTS = ("#FBF7EC", "#D3CDBD"), ("#EDBB42", "#C08A28"), ("#FBF7EC", "#CFC8BC")
PORRIDGE, WATER = ("#FFF3D0", "#EBD9AC"), "#9FD0D2"
LETTERING_FONT = Path(__file__).parents[3] / "assets/fonts/BeVietnamPro-Bold.ttf"


# ───────────────────────── tools
class PropFrame:
    """Frame of one prop: `H(f, s, u)` → world; f its front, s its left, u its top."""

    def __init__(self, p, up_=(0, 0, 1), heading=0.0, k=1.0, M=None):
        if M is None:
            a, u = math.radians(heading), V(up_).normalized()
            f = V((math.sin(a), -math.cos(a), 0))
            if abs(f.dot(u)) > .98:
                f = V((0, 0, 1))
            f = (f - u * f.dot(u)).normalized()
            M = Matrix((f, u.cross(f), u)).transposed()
        self.p, self.k, self.M, self.u = V(p), k, M, V(M.col[2])

    def __call__(self, f, s, u):
        return self.p + self.M @ V((f, s, u)) * self.k


def _lathe(item_name, H, profile_data, swatch, outline=.06, n=36):
    """Lathed block: `profile_data` is [(height, radius)] going from the outer bottom up to the rim and then looping into the inside."""
    m = len(profile_data)
    d = [H(r * math.cos(a), r * math.sin(a), z) for z, r in profile_data for a in [2 * math.pi * j / n for j in range(n)]]
    f = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(m - 1) for j in range(n)]
    build_mesh(item_name, d, [*f, tuple(range(n))[::-1], tuple((m - 1) * n + j for j in range(n))], swatch, outline)


def _soften_profile(ds, n):
    return [(cr([a for a, _ in ds], i / n), max(.01, cr([b for _, b in ds], i / n))) for i in range(n + 1)]


def _ring_pts(item_name, H, z, r, thick, swatch, outline=0, n=40):
    tube(item_name, [H(r * math.cos(2 * math.pi * j / n), r * math.sin(2 * math.pi * j / n), z) for j in range(n + 1)], [thick * H.k] * (n + 1), swatch, outline, n=8, step_size=n, rounded=False)


def _disc(item_name, H, z, r, swatch, n=32, puff=.0):
    """Round surface (porridge, water), slightly domed."""
    d = [H(0, 0, z + puff)] + [H(r * q / 4 * math.cos(2 * math.pi * j / n), r * q / 4 * math.sin(2 * math.pi * j / n), z + puff * (1 - (q / 4) ** 2)) for q in range(1, 5) for j in range(n)]
    build_mesh(item_name, d, [(0, 1 + j, 1 + (j + 1) % n) for j in range(n)] + [(1 + q * n + j, 1 + (q + 1) * n + j, 1 + (q + 1) * n + (j + 1) % n, 1 + q * n + (j + 1) % n) for q in range(3) for j in range(n)], swatch, 0)


# ───────────────────────── radishes, leaves, back basket
def leaf(item_name, p, heading, tipback=(0, 0, 1), length=1.8, width=.55, droop=.5, swatch=LEAF, outline=.045):
    """One radish leaf with a wavy edge: grows from `p` along `heading`, the leaf face tipped toward `tipback`, `droop` the drooping curvature."""
    p, t = V(p), V(heading).normalized()
    n = V(tipback)
    n = n - t * n.dot(t)
    n = n.normalized() if n.length > .05 else t.orthogonal().normalized()
    s, M = t.cross(n), 14
    C = [p + t * length * (v - .12 * droop * v * v) + n * length * .1 * math.sin(math.pi * v) - (n * .55 + V((0, 0, .45))) * length * droop * .6 * v * v for v in [i / M for i in range(M + 1)]]
    T = [(C[min(M, i + 1)] - C[max(0, i - 1)]).normalized() for i in range(M + 1)]
    d = []
    for i in range(M + 1):
        v = i / M
        w = width * (.1 if v < .16 else .1 + .9 * math.sin(math.pi * min(1, (v - .16) / .84 * .9 + .1)) ** .75 * (.8 + .2 * math.cos(v * 34)))
        if i == M:
            w = .02
        m = T[i].cross(s).normalized()
        m = m if m.dot(n) > 0 else -m
        d += [C[i] + s * w * x + m * .22 * w * abs(x) for x in (-1, -.5, 0, .5, 1)]
    f = [(i * 5 + j, i * 5 + j + 1, i * 5 + j + 6, i * 5 + j + 5) for i in range(M) for j in range(4)]
    build_mesh(item_name, d, [q[::-1] for q in f], cel(*swatch), outline)
    build_mesh(item_name + " behind", [q - n * .012 for q in d], f, cel(swatch[1]), outline)
    tube(item_name + " vein", [C[i] + n * .02 for i in range(0, M + 1, 2)], [.05, .045, .04, .035, .03, .02, .006], cel(LEAF_VEIN), 0, n=6, step_size=20)
    return {"tip": C[-1]}


def radish(item_name, p, axis=(0, 0, 1), k=1.0, leaf_count=5, grain=0, sway=0.0, outline=.055):
    """White radish with leaves. `p` bulb center, `axis` direction root tail → leaf tips. Bulb 2.5 long, 1.1 wide (k=1).
    `sway`: leaves lean toward frame right."""
    H = PropFrame(p, axis, 0, k)
    tube(item_name, [H(0, 0, -1.55), H(.03, 0, -1.2), H(0, 0, -.6), H(0, 0, .15), H(0, 0, .75), H(0, 0, 1.0)], [.02 * k, .09 * k, .36 * k, .56 * k, .5 * k, .24 * k], cel(*RADISH_COLOR), outline, n=26, step_size=32)
    _lathe(item_name + " shoulder", H, [(.83, .47), (.93, .43), (1.05, .34), (1.16, .22), (1.2, .04)], cel("#CFE0A6", "#A9BE7C"), 0, 24)
    for i, (z, a) in enumerate(((-.35, .6), (.1, -.8), (-.75, -.1))):
        r = cr([.3, .47, .57], clamp((z + .8) / .95)) * 1.02
        tube(f"{item_name} crease{i}", [H(math.cos(a + g) * r, math.sin(a + g) * r, z) for g in (-.35, 0, .35)], [.006 * k, .02 * k, .006 * k], cel("#BDB6A2"), 0, n=6, step_size=10)
    rd = random.Random(grain)
    for i in range(leaf_count):
        a = 2 * math.pi * i / leaf_count + rd.uniform(-.2, .2) + grain
        g = rd.uniform(.3, .55) if i else .08
        d = H.M @ V((math.cos(a) * g, math.sin(a) * g, 1)) + V((sway, 0, 0))
        leaf(f"{item_name} leaf{i}", H(.12 * math.cos(a), .12 * math.sin(a), 1.08), d, H.M @ V((-math.cos(a), -math.sin(a), .35)), 1.9 * k * rd.uniform(.85, 1.1), .46 * k, .45, LEAF if i % 2 else LEAF_DARK, outline * .8)
    return {"middle": H(0, 0, 0), "finger": H(0, 0, 1.15), "lower": H(0, 0, -1.55), "r": .56 * k}


def back_basket(item_name, N, radishes=5, k=1.0, bounce_up=0.0, outline=.06):
    """Bamboo basket on the farmer's back, two straps over the shoulders: `N` is the anchor dict of `farmer.draw` (pose `farmer.posture("packbasket")` has both hands on the
    straps). `radishes` number of radishes peeking out, 0 is an empty basket.
    `bounce_up`: how many units the basket bounces up."""
    M = N["axis_trunk"]
    f, s, u = M.col[0], M.col[1], M.col[2]
    H = PropFrame(N["belt"] - f * (.55 + 1.2 * k) - u * .75 + u * bounce_up, k=k, M=M.copy())
    hs = [(0, .78), (.1, .85), (1.2, 1.08), (2.4, 1.3), (3.3, 1.42), (3.36, 1.52), (3.52, 1.52), (3.58, 1.42), (3.4, 1.3), (2.4, 1.15), (2.3, .02)]
    _lathe(item_name, H, hs, cel(*BAMBOO), outline, 32)
    R = lambda z: cr([.85, 1.08, 1.3, 1.42], (z - .1) / 3.2)
    for i in range(5):
        _ring_pts(f"{item_name} belt{i}", H, .5 + i * .6, R(.5 + i * .6) + .02, .035, cel("#8A6532"), 0, 32)
    g = village.MeshBatch()
    for j in range(16):
        a = 2 * math.pi * j / 16
        g.add_post([tuple(H((R(z) + .015) * math.cos(a), (R(z) + .015) * math.sin(a), z)) for z in (.15, 1.2, 2.3, 3.25)], [.03 * k] * 4, n=5)
    g.build(item_name + " slat", cel("#8A6532"), 0, True)
    for b, side_name in ((1, "left"), (-1, "right")):
        o = N["shoulder_" + side_name] - s * b * .12
        tube(f"{item_name} strap{b}", [H(1.2, b * .75, 3.1), o - f * .35 + u * .3, o + u * .42 + f * .05, o + f * .62 - u * .15, o + f * .72 - u * 1.2 + s * b * .05, o + f * .3 - u * 2.3 + s * b * .32, H(.85, b * .75, .7)],
            [.1] * 7, cel("#7A5A34", "#5A4024"), .04, n=10, step_size=48)
    rd = random.Random(3)
    for i in range(radishes):
        a, q = 2.4 * i, 0 if i == 0 else .72
        d = (u + (f * math.cos(a) + s * math.sin(a)) * .3 * (i > 0) + V((0, 0, .1))).normalized()
        radish(f"{item_name} radish{i}", H(q * math.cos(a), q * math.sin(a), 3.0 + rd.uniform(-.1, .35)), d, .85 * k, leaf_count=4, grain=i)
    return {"mouth": H(0, 0, 3.5), "bottom": H(0, 0, 0)}


def leaf_pile(item_name, p, r=2.6, height=3.4, n=64, grain=1, sway=0.0, outline=.06):
    """Radish-leaf pile like a little hill, viewable from any side: `p` base center, width 2r. The ogre hugs it with `ogre.hug_object(N["center"], r*.92)`;
    for c27 to hide the whole face, height 6–7.
    `sway`: the top of the pile sways sideways (may vary with t). The background's resting leaf hill is `market_background.leaf_hill`."""
    p, rd = V(p), random.Random(grain)

    def P(a, b, puff=1.0):  # a around, b 0 bottom .. 1 top
        g = b * math.pi / 2
        puff *= 1 - .22 * (1 - clamp(b / .18)) ** 2  # the foot of the pile curls in, not square like a bell
        w = r * puff * max(0, math.cos(g)) ** .75 * (1 + .07 * math.sin(3 * a + 1) + .05 * math.sin(5 * a))
        return p + V((w * math.cos(a) + sway * b * b, w * math.sin(a), height * puff * math.sin(g)))

    m, q = 12, 40
    d = [P(2 * math.pi * j / q, i / m, .84 + .04 * math.sin(7 * 2 * math.pi * j / q + i * 1.7)) for i in range(m + 1) for j in range(q)]
    build_mesh(item_name, d, [(i * q + j, i * q + (j + 1) % q, (i + 1) * q + (j + 1) % q, (i + 1) * q + j) for i in range(m) for j in range(q)] + [tuple(range(q))[::-1]], cel("#4C7D38", "#35602B"), outline)
    for i in range(n):  # overlapping like scales at the golden angle, from the bottom up
        b = ((i + .5) / n) ** .8 * .95
        a = i * 2.399963 + rd.uniform(-.15, .15)
        o, e = P(a, min(1, b + .1), .88), P(a, max(0, b - .1), .88)
        outer = (o - (p + V((0, 0, height * .3)))).normalized()
        leaf(f"{item_name} leaf{i}", o, (e - o).normalized() * .85 + outer * .62, outer + V((0, 0, .2)), r * rd.uniform(.56, .74), r * rd.uniform(.25, .31), .12, (LEAF, LEAF_DARK, LEAF_YOUNG)[i % 3], outline * .75)
    return {"center": p + V((0, 0, height * .42)), "peak": P(0, 1), "r": r}


# ───────────────────────── rice, roots
def _rice_ear_grains(g, p, h, length, thick, bend=(0, 0, -1)):
    """Drooping rice ear: adds the grains to mesh `g`; returns the spine of the ear."""
    p, h, w = V(p), V(h).normalized(), V(bend)
    C = [p + h * length * v + w * length * .55 * v * v for v in [i / 9 for i in range(10)]]
    for i in range(1, 10):
        t = (C[i] - C[i - 1]).normalized()
        s = t.orthogonal().normalized()
        for j in range(3 if i < 9 else 1):
            x = (s * math.cos(2.1 * j + i) + t.cross(s) * math.sin(2.1 * j + i)) * thick * (1.15 - .6 * i / 9) * (i < 9)
            o = C[i] + x
            g.add_post([tuple(o - t * thick * .9), tuple(o), tuple(o + t * thick + x * .5)], [thick * .12, thick * .62, thick * .1], n=6, step_size=2)
    return C


def rice_ear(item_name, p, heading=(0, 0, 1), length=2.2, thick=.17, outline=.035):
    """One drooping golden rice ear (c59, draped over the edge of a hand): grows from `p` along `heading`."""
    g, h = village.MeshBatch(), V(heading).normalized()
    C = _rice_ear_grains(g, V(p) + h * length * .35, h, length * .75, thick)
    g.build(item_name, cel(*RICE), outline, True)
    tube(item_name + " stalk", [V(p), C[0], C[4], C[8]], [.045, .04, .035, .015], cel("#C9A646", "#9A7C30"), .025, n=8, step_size=20)
    return {"tip": C[-1]}


def farmer_shoulder(N, height=.78):
    """Where a rice sheaf (height .78) or hoe handle (.45) rests on the farmer's RIGHT shoulder, and the direction behind his back:
    `p, beyond = props.farmer_shoulder(N)`."""
    M = N["axis_trunk"]
    return N["shoulder_right"] + M.col[2] * height - M.col[1] * .1, (-M.col[0] + M.col[2] * .12).normalized()


def rice_sheaf(item_name, p, axis=(0, 0, 1), k=1.0, grain=2, outline=.05):
    """Rice sheaf tied with red string. `p` is exactly at the string; `axis` direction stubble → ears. 6.4 long: butt 2.4, top 4.0 (k=1; .8 on the farmer's
    shoulder). Hugged to the chest: `axis` vertical.
    On the shoulder: `p, beyond = props.farmer_shoulder(N); props.rice_sheaf("sheaf", p, beyond, .8)`; butt in front, ears behind."""
    H, rd = PropFrame(p, axis, 0, k), random.Random(grain)
    g, h, head = village.MeshBatch(), village.MeshBatch(), []
    for i in range(26):
        a, q = i * 2.399963, math.sqrt((i + .5) / 26)
        x, y = q * math.cos(a), q * math.sin(a)
        P = [(x * .72, y * .72, -2.4 + rd.uniform(-.12, .2)), (x * .5, y * .5, -1.0), (x * .4, y * .4, 0), (x * .6, y * .6, 1.0), (x, y, 2.2 + rd.uniform(-.2, .35) - .3 * q)]
        g.add_post([tuple(H(*c)) for c in P], [.085 * k, .08 * k, .075 * k, .07 * k, .05 * k], n=6, step_size=3)
        head.append(_rice_ear_grains(h, H(*P[-1]), H.M @ V((x * 1.1, y * 1.1, 1.25)), rd.uniform(1.5, 1.9) * k, .15 * k, V((0, 0, -.75)) + (H.M @ V((x, y, 0))) * .25)[-1])
    g.build(item_name, cel("#D9BB5C", "#AB8A38"), outline, True)
    h.build(item_name + " blossom", cel(*RICE), outline * .8, True)
    _lathe(item_name + " core", H, [(-2.1, .1), (-1.9, .5), (-1, .42), (0, .36), (1, .5), (1.9, .7), (2.1, .1)], cel("#B8963E", "#8E702B"), 0, 20)
    red_ = cel("#D23A2E", "#9E241D")
    for i, z in enumerate((-.09, .09)):
        _ring_pts(f"{item_name} string{i}", H, z, .47, .1, red_, .04, 28)
    for i, (x, z) in enumerate(((.42, -.55), (.62, -.4))):
        b = 1 - 2 * i
        tube(f"{item_name} knot{i}", [H(.46, 0, 0), H(.72, x * b * .6, -.12), H(.74, x * b, z)], [.08 * k, .09 * k, .05 * k], red_, .035, n=10, step_size=12)
    ellipsoid(item_name + " knot", H(.53, 0, 0), (.15 * k,) * 3, red_, None, .035, 14)
    return {"bottom": H(0, 0, 0), "angle": H(0, 0, -2.4), "shade": H(0, 0, 3.6), "mustache": head[3]}


def root_tuft(item_name, p, up_=(0, 0, 1), k=1.0, face_dir_=(0, -1, 0), outline=.035):
    """Tuft of clean white roots between two fingers (c41, c42): gathered at `p`, two lobes fanning along `up_`, tails flicking out to both sides;
    few strands, two lobes like a mustache of roots."""
    u, n = V(up_).normalized(), V(face_dir_)
    s, p, m = u.cross(n).normalized(), V(p), cel(*ROOTS)
    for b in (1, -1):
        for i, (angle, length, bend) in enumerate(((.1, 1.5, .5), (.3, 1.55, .9), (.52, 1.35, 1.25))):
            P = [p + (u * (math.cos(angle) * v * length) + s * b * (math.sin(angle) * v * length + bend * v ** 3 * .6) - u * .45 * v ** 4 + s * .07 * math.sin(7 * v + 2 * i) + n * .1 * math.sin(3 * i + 2 * v)) * k for v in (0, .3, .6, .85, 1)]
            tube(f"{item_name}{b}{i}", P, [.13 * k, .14 * k, .12 * k, .08 * k, .015 * k], m, outline, n=10, step_size=24)
    tube(item_name + " stub", [p - u * .45 * k, p, p + u * .25 * k], [.1 * k, .15 * k, .16 * k], m, outline, n=14, step_size=10)
    return {"middle": p, "finger": p + u * 1.5 * k}


# ───────────────────────── bowl, spoon, dipper
def spoon(item_name, handle_end, tip, up_=(0, 0, 1), r=.24, thick=0.0, outline=.045):
    """Wooden spoon: `handle_end` handle end, `tip` center of the spoon bowl, `up_` the side the hollow faces up. The ogre's spoon is 2 long; the long
    porridge spoon is 5 long, r .34. `thick` 0..1 has porridge."""
    a, b, u = V(handle_end), V(tip), V(up_)
    t = (b - a).normalized()
    u = (u - t * u.dot(t)).normalized()
    s, c = t.cross(u), b - t * r * 1.1
    tube(item_name + " shaft", [a, a.lerp(c, .5), c + t * r * .4], [r * .42, r * .3, r * .3], cel(*WOOD), outline, n=12, step_size=14)
    n, m, d = 24, 5, []
    for outer in (True, False):  # outer bottom goes out to the rim, then the inside goes back in
        for i in range(m + 1):
            q = max(.02, i / m if outer else 1 - i / m)
            beyond = math.sqrt(max(0, 1 - q * q)) * (.62 if outer else .42)
            for j in range(n):
                g = 2 * math.pi * j / n
                d.append(b + (t * 1.32 * math.cos(g) + s * math.sin(g)) * r * q * (1 if outer else .86) - u * r * beyond)
    build_mesh(item_name, d, [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(2 * m + 1) for j in range(n)], cel(*WOOD), outline)
    if thick > .02:
        ellipsoid(item_name + " porridge", b, (r * 1.15 * math.sqrt(thick), r * .86 * math.sqrt(thick), r * .35 * thick), cel(*PORRIDGE), Matrix((t, s, u)).transposed(), .025, 16)
    return {"handle": a, "snout": b, "droplet": b + t * r * 1.3}


def bowl(item_name, p, r=FARMER_BOWL_R, up_=(0, 0, 1), heading=0.0, middle=False, porridge=0.0, radishes=0, standing_spoon=None, outline=.055):
    """The bowl, same shape as `side_props.bowl_at`. `p` is the bowl's bottom; with `middle=True`, `p` is where two fingers pinch (middle of the bowl wall).
    `porridge` 0..1 how full; `radishes` number of radish pieces (0–3).
    `standing_spoon`: (horizontal, vertical) direction of the spoon handle standing in the bowl, e.g. (1, 1) slants up toward frame right."""
    H = PropFrame(p, up_, heading, r)
    if middle:
        H.p = V(p) - H.u * r * .5
    _lathe(item_name, H, [(0, .43), (.12, .43), (.14, .52), (.3, .74), (.55, .93), (.85, 1.0), (.88, .97), (.85, .93), (.55, .84), (.3, .62), (.2, .3)], cel("#EDE6D6", "#CFC4AE"), outline)
    _ring_pts(item_name + " rim", H, .72, .985, .02, cel("#5E86A8"))
    out = {"center": H(0, 0, .5), "mouth": H(0, 0, .86), "u": H.u}
    if porridge > .02:
        z = .32 + .46 * clamp(porridge)
        _disc(item_name + " porridge", H, z, .66 + .25 * clamp(porridge), cel(*PORRIDGE), puff=.05)
        for i, (x, y) in enumerate(((.38, .3), (.45, -.25), (.1, .02))[:radishes]):
            ellipsoid(f"{item_name} radish{i}", H(x, y, z + .06), (.15 * r, .13 * r, .06 * r), cel("#FFFFFB", "#DAD6C8"), H.M, .025, 12)
    if standing_spoon:
        a = H(-.15, 0, .35)
        b = a + V((standing_spoon[0], 0, standing_spoon[1])).normalized() * 1.95
        spoon(item_name + " ladle", b, a, H.u, r=.24)
        out["handle_ladle"] = b
    return out


def dipper(item_name, handle_end, tip, up_=(0, 0, 1), r=.55, water=0.0, water_color=WATER, outline=.055, thick=.1):
    """Coconut-shell dipper with a wooden handle: `handle_end` handle end, `tip` center of the dipper mouth, `up_` the side the mouth faces (tilt to pour).
    `water` 0..1. Small rice-scooping dipper: r .5, handle 4 long."""
    a, H = V(handle_end), PropFrame(tip, up_, 0, r)
    v = a - H.p
    v = v - H.u * v.dot(H.u)
    v = v.normalized() if v.length > 1e-3 else H.M.col[0]
    tube(item_name + " shaft", [a, a.lerp(H.p + v * r * .9 - H.u * r * .25, .5), H.p + v * r * .55 - H.u * r * .3], [thick * 1.15, thick, thick], cel(*WOOD), outline, n=12, step_size=24)
    _lathe(item_name, H, _soften_profile([(-1.02, .02), (-1.0, .35), (-.8, .7), (-.4, .95), (0, 1.0)], 12) + [(.02, .95), (0, .88), (-.4, .82), (-.72, .5), (-.8, .02)], cel("#8A5A3C", "#643D29"), outline, 28)
    if water > .02:
        _disc(item_name + " water", H, -.55 + .45 * clamp(water), .8 + .06 * water, cel(water_color))
    return {"handle": a, "snout": H.p.copy(), "droplet": H.p - v * r}


def long_dipper(item_name, N, length=6.4, up_=(0, 0, 1), water=0.0, r=.72, dip=0.0, lower=1.0):
    """Scene 6's long-handled dipper in the farmer's two hands: `N` is the anchor dict of `farmer.draw(**farmer.posture("dipper", ...))`; the handle runs from the right
    hand (back) through the left hand (front) and reaches out `length` units from the right hand. `dip`: how many units the dipper head drops below the
    handle line; `lower`: how far the handle sticks out behind the right hand."""
    a, b = N["grip_right"], N["grip_left"]
    t = (b - a).normalized()
    return dipper(item_name, a - t * lower, a + t * length - V((0, 0, dip)), up_, r, water, thick=.115)


def water_stream(item_name, a, b, r=.16, t=0.0, swatch="#CFE8EC"):
    """Stream of water poured from `a` down to `b`: tapering, rippling slightly with `t`."""
    a, b = V(a), V(b)
    tube(item_name, [a.lerp(b, q) + V((.05 * math.sin(q * 9 - t * 22), 0, 0)) * q for q in (0, .25, .5, .75, 1)], [r, r * .85, r * .8, r * .85, r * 1.1], cel(swatch), .035, n=12, step_size=20)


def steam(item_name, p, t=0.0, height=1.0, r=.09, swatch="#FFF6DF"):
    """ONE thin steam wisp, as thick as the farmer's finger, curling slowly, fading at the tip."""
    p = V(p)
    tube(item_name, [p + V((.13 * math.sin(q * 5.5 - t * 3.2) * (.3 + q), 0, height * q)) for q in (0, .25, .5, .75, 1)], [.35 * r, .9 * r, r, .7 * r, .1 * r], cel(swatch), 0, n=10, step_size=18)


def rice_handful(item_name, p, r=.42, up_=(0, 0, 1)):
    """Handful of white rice heaped in the palm (`p` = the farmer's `arm_pts_*` anchor), a few loose grains on top."""
    H, g, rd = PropFrame(p, up_), village.MeshBatch(), random.Random(4)
    ellipsoid(item_name, H(0, 0, .08), (r * 1.15, r, r * .42), cel("#FFFDF4", "#DDD6C4"), H.M, .04, 22)
    for _ in range(26):
        a, q = rd.uniform(0, 6.28), rd.uniform(0, .95)
        o = V((r * 1.15 * q * math.cos(a), r * q * math.sin(a), .08 + r * .42 * math.sqrt(1 - q * q) + .01))
        h = V((math.cos(a * 3), math.sin(a * 3), .1)) * .055
        g.add_post([tuple(H(*(o - h))), tuple(H(*o)), tuple(H(*(o + h)))], [.008, .026, .008], n=5)
    g.build(item_name + " grain", cel("#FFFFFF", "#C9C1AC"), .012, True)


# ───────────────────────── cosy basket, pot, jar
def lid(item_name, p, r=1.3, up_=(0, 0, 1), outline=.06):
    """Round ivory clay lid, domed like an upturned cup, flat knob. `p` center of the lower rim. Scene 20 match-cuts this lid into the moon."""
    H = PropFrame(p, up_, 0, r)
    _lathe(item_name, H, [(-.04, .6), (-.05, .98), (.03, 1.0), (.1, .97), (.24, .87), (.38, .7), (.48, .48), (.53, .27), (.545, .2), (.6, .22), (.66, .25), (.71, .2), (.72, .04)], cel(*EARTH), outline)
    _ring_pts(item_name + " thread", H, .315, .79, .014, cel("#C9B68E"))
    return {"peak": H(0, 0, .72)}


# outer face of the basket: each braided straw ring is one lobe (center height, radius to the lobe crest)
STRAW_RINGS = ((.26, 2.02), (.7, 2.27), (1.14, 2.4), (1.58, 2.38), (2.02, 2.2), (2.42, 1.93))


def cosy_basket(item_name, p, heading=0.0, k=1.0, with_lid=True, t=None, steam_side=(-1, 0), squish=0.0, outline=.075):
    """Insulating cosy basket 4.8 wide, 3.4 tall: straw braided in horizontal rings, round belly, flat bottom. `with_lid=False` is an empty basket
    (c48, c50): the straw inside shows, no pot.
    With `t` (seconds) there is ONE steam wisp at the lid rim on the `steam_side` side (x, y of the scene; set it away from the ogre's face).
    `squish` 0..1: the straw flattens when leaned on or hugged."""
    H, press_ = PropFrame(p, heading=heading, k=k), 1 - .05 * squish
    hs = [(.0, 1.7), (.03, 1.86)]
    for z, r in STRAW_RINGS:
        hs += [(z * press_ + .22 * math.sin(q), r - .19 + .19 * math.cos(q)) for q in (-1.25, -.7, 0, .7, 1.25)]
    z1 = 2.72 * press_
    hs += [(z1 - .1, 1.78), (z1 + .02, 1.8), (z1 + .12, 1.7), (z1 + .14, 1.55), (z1 + .06, 1.42), (z1 - .1, 1.36)]
    if with_lid:
        hs += [(z1 - .3, 1.36), (z1 - .32, .02)]
    else:  # inner straw a bit darker so it reads as empty
        _lathe(item_name + " inner", H, [(z1 + .02, 1.4), (z1 - .1, 1.355), (z1 - .6, 1.42), (1.4, 1.5), (.7, 1.3), (.5, .9), (.48, .02)], cel("#B98A3E", "#8F6930"), 0, 48)
    _lathe(item_name + (" cover" if with_lid else " hollow"), H, hs, cel(*STRAW), outline, 48)
    for i in range(len(STRAW_RINGS) - 1):
        (z0, r0), (z2, r2) = STRAW_RINGS[i], STRAW_RINGS[i + 1]
        _ring_pts(f"{item_name} groove{i}", H, (z0 + z2) / 2 * press_, (r0 + r2) / 2 - .12, .035, cel(STRAW_DARK), 0, 48)
    g, rd = village.MeshBatch(), random.Random(5)
    for i, (z, r) in enumerate((*STRAW_RINGS, (2.8, 1.68))):  # diagonal braid marks on each ring
        n = round(r * 7)
        for j in range(n):
            a = 2 * math.pi * (j + .5 * (i % 2) + rd.uniform(-.15, .15)) / n
            R, deviation, height = lambda q, r=r: r - .19 + .205 * math.cos(q), .1 / r, .05 if i < 6 else .022
            g.add_post([tuple(H(R(q) * math.cos(a + deviation * q), R(q) * math.sin(a + deviation * q), z * press_ + height * 4.4 * math.sin(q) * .9)) for q in (-.75, 0, .75)], [.008 * k, .026 * k, .008 * k], n=5)
    g.build(item_name + " braid", cel(STRAW_DARK), 0, True)
    g = village.MeshBatch()
    for _ in range(16):  # stray straws sticking out
        a, (z, r) = rd.uniform(0, 6.28), rd.choice(STRAW_RINGS)
        q, L = rd.uniform(-.6, .8), rd.uniform(.25, .5)
        o = H(r * math.cos(a) * .97, r * math.sin(a) * .97, z)
        d = (H.M @ V((math.cos(a), math.sin(a), q))).normalized()
        g.add_post([tuple(o), tuple(o + d * L * .6 * k), tuple(o + (d * L + V((0, 0, -.1))) * k)], [.035 * k, .03 * k, .012 * k], n=6)
    g.build(item_name + " stalk", cel(*STRAW), .03, True)
    out = {"hug": H(0, 0, 1.6), "r": 2.4 * k, "peak": H(0, 0, z1), "lid": H(0, 0, z1 + .02)}
    if with_lid:
        out["peak"] = lid(item_name + " lid", H(0, 0, z1 - .02), 1.36 * k)["peak"]
        if t is not None:
            steam(item_name + " steam", out["lid"] + V((*steam_side, 0)).normalized() * 1.42 * k + V((0, 0, .1)), t, 1.05, .1)
    return out


def pot(item_name, p, k=1.0, porridge=.8, outline=.06):
    """Clay porridge pot, open mouth (used only in the kitchen and at the market). 3.2 wide, 2.3 tall."""
    H = PropFrame(p, k=k)
    _lathe(item_name, H, _soften_profile([(0, .95), (.25, 1.3), (.9, 1.6), (1.5, 1.45), (1.9, 1.2), (2.15, 1.28), (2.3, 1.42)], 24) + [(2.34, 1.34), (2.2, 1.18), (1.9, 1.08), (1.3, 1.05)], cel("#8B5B45", "#633C31"), outline)
    if porridge > .02:
        _disc(item_name + " porridge", H, 1.5 + .62 * porridge, 1.13, cel(*PORRIDGE), puff=.08)
    return {"mouth": H(0, 0, 2.3), "eye_porridge": H(0, 0, 1.55 + .62 * porridge), "r": 1.35 * k}


def jar(item_name, p, up_=(0, 0, 1), water=0.0, middle=False, k=1.0, outline=.08):
    """The ogre's ONLY jar, 5.4 wide, 6 tall (wraps `stream_background.ogre_jar`). `p` base center, or belly center when `middle=True` (matches
    `ogre.hug_object(p, 2.75)`); `up_` direction of the mouth."""
    from stream_background import ogre_jar

    z = V(up_).normalized()
    # tilted beyond about 20 degrees, the water disc of ogre_jar pokes out through the wall: drop the disc and let `water_stream` tell it
    return ogre_jar(item_name, V(p) - z * 2.6 * k * middle, z, water * (z.z > .94), outline, k) | {"r": 2.7 * k}


# ───────────────────────── banana leaf
def banana_leaf(item_name, C, side_dir, width=1.35, tear=1.0, yard=None, outline=.07, grain=8):
    """Banana leaf following the points `C` (from stalk to tip), `side_dir` the crosswise direction of the blade. Used for spreading on the ground, covering
    the head, and hanging from a hand. `tear` 0..1 how torn the edges are; `yard`: ground height, the leaf does not sink below it.
    About 8 long (over the ogre's head), 6 (spread under the farmer)."""
    C, rd, M = [V(c) for c in C], random.Random(grain), 40
    P = [cr(C, .16 + .84 * i / M) for i in range(M + 1)]
    T = [(P[min(M, i + 1)] - P[max(0, i - 1)]).normalized() for i in range(M + 1)]
    d, vein = [], []
    for i in range(M + 1):
        s = V(side_dir)
        s = (s - T[i] * s.dot(T[i])).normalized()
        n = T[i].cross(s)
        if n.z < 0:
            n = -n
        w = width * math.sin(math.pi * min(1, .05 + i / M * .95)) ** .55
        fringe_pts = []
        for b in (-1, 1):
            q = w * (1 - (.42 * tear if (i + 4 * (b > 0)) % 9 == 5 else 0) + rd.uniform(-.02, .02))
            fringe_pts.append([P[i] + s * b * q * x - n * .28 * q * x * x for x in (1, .5)])
        fringe_pts = [fringe_pts[0][0], fringe_pts[0][1], P[i], fringe_pts[1][1], fringe_pts[1][0]]
        if yard is not None:
            fringe_pts = [V((c.x, c.y, max(c.z, yard + .06))) for c in fringe_pts]
        d += fringe_pts
        vein.append(fringe_pts[2] + n * .05)
    f = [(i * 5 + j, i * 5 + j + 1, i * 5 + j + 6, i * 5 + j + 5) for i in range(M) for j in range(4)]
    # two meshes, one per side; which side ends up on top depends on the pose, the face list does not change
    build_mesh(item_name + " face", d, f, cel("#7FAE55", "#5E8A40"), outline)
    build_mesh(item_name + " back", [q - V((0, 0, .035)) for q in d], [q[::-1] for q in f], cel("#7FAE55", "#5E8A40"), outline)
    tube(item_name + " spine", vein[::4], [.09] * 7 + [.06, .045, .03, .01], cel("#C6D98A", "#9DB366"), 0, n=8, step_size=40)
    tube(item_name + " stem", [cr(C, q) for q in (0, .06, .12, .19)], [.17, .17, .15, .11], cel("#A9C46A", "#7E9A47"), outline, n=12, step_size=16)
    return {"stalk": cr(C, .06), "tip": P[-1]}


# ───────────────────────── hoe, lantern
def hoe(item_name, handle_end, blade_tip_, face_dir_=(0, 0, -1), outline=.06):
    """Hoe held or on the shoulder: handle from `handle_end` to `blade_tip_` (where the blade is fitted), blade bent toward `face_dir_`. Handle about 7 long."""
    a, b, m = V(handle_end), V(blade_tip_), V(face_dir_)
    t = (b - a).normalized()
    m = (m - t * m.dot(t)).normalized()
    s = t.cross(m)
    tube(item_name + " shaft", [a, a.lerp(b, .5), b + t * .3], [.13, .125, .15], cel("#B79B6C", "#907750"), outline, n=12, step_size=20)
    village.MeshBatch().add_loops([[tuple(b + s * x + t * y + m * z) for x, y in ((-w, -d), (w, -d), (w, d), (-w, d))] for z, w, d in ((-.2, .32, .2), (.35, .42, .16), (.8, .78, .09), (2.0, .92, .045))]).build(
        item_name + " tongue", cel("#8D9298", "#6B7078"), outline)
    return {"handle": a, "blade": b + m * 2.0}


def standing_hoe(item_name, x, y, outline=.06):
    """Hoe planted in the furrow (wraps `village.hoe`, the very one in c7)."""
    village.hoe(item_name, x, y, outline)
    return {"handle": V((x - 2.1, y + .4, 7.4)), "blade": V((x + .5, y, .7))}


def lantern(item_name, x, y, z, **k):
    """Woven-strip lantern (wraps `village.lantern`)."""
    village.lantern(item_name, x, y, z, **k)
    return {"center": V((x, y, z))}


# ───────────────────────── film title sign
_letter_cache = {}


def _text_mesh(line, size):
    """Vertices and faces of one line of text with full diacritics, centered, lying in the (x, z) plane."""
    if (line, size) not in _letter_cache:
        c = bpy.data.curves.new("letter", "FONT")
        c.font = bpy.data.fonts.load(str(LETTERING_FONT), check_existing=True)
        c.body, c.size, c.align_x, c.align_y, c.resolution_u = line, size, "CENTER", "CENTER", 4
        o = bpy.data.objects.new("letter", c)
        bpy.context.collection.objects.link(o)
        bpy.context.view_layer.update()
        m = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        _letter_cache[line, size] = [v.co.copy() for v in m.vertices], [tuple(q.vertices) for q in m.polygons]
        bpy.data.objects.remove(o)
    return _letter_cache[line, size]


def wobble(t, vigor=1.0):
    """Decaying wobble after being jolted at second 0 (degrees): add to the sign's `deviation`."""
    return vigor * math.sin(9 * t) * math.exp(-2.6 * t) * smooth_step(t / .05) if t > 0 else 0.0


def title_sign(item_name, p, lowering=1.0, deviation=0.0, k=1.0, offscreen_rise=14.0, closed=("Con quỷ khổng lồ", "và bác nông dân"), outline=.09):
    """Film title sign: three wooden boards hung on two strings. `p` sign center at rest (world), facing −y. `lowering` 0 still out of frame (`offscreen_rise` units
    above) .. 1 fully lowered (with its own bounce); to bounce it in time with a knee bend, add to `p.z`. `deviation` degrees, positive lowers the RIGHT end
    of the frame. 13 wide, 5.4 tall (k=1)."""
    p = V(p) + V((0, 0, offscreen_rise * (1 - bounce(lowering, .2, 1.5))))
    a = math.radians(-deviation)
    X, Z = V((math.cos(a), 0, math.sin(a))), V((-math.sin(a), 0, math.cos(a)))
    P = lambda x, y, z: p + (X * x + Z * z + V((0, y, 0))) * k
    W, rd = 6.5, random.Random(2)
    for i, z in enumerate((1.75, 0, -1.75)):
        w, scene = W + (0, .25, -.1)[i], []
        for x, sg in ((-w, 1), (w, -1)):
            scene.append([(x + sg * rd.uniform(-.06, .12), z + q) for q in (-.86, -.4, .1, .5, .86)])
        edge_line = scene[0] + [(x, z + .86 + .035 * math.sin(3 * x + i)) for x in (-4, -2, 0, 2, 4)] + scene[1][::-1] + [(x, z - .86 + .035 * math.sin(2 * x + i)) for x in (4, 2, 0, -2, -4)]
        n = len(edge_line)
        d = [P(x, y, u) for y in (-.25, .25) for x, u in edge_line]
        build_mesh(f"{item_name} plank{i}", d, [tuple(range(n))[::-1], tuple(range(n, 2 * n)), *[(j, (j + 1) % n, n + (j + 1) % n, n + j) for j in range(n)]], cel(("#D9A965", "#E2B574", "#D3A05B")[i], "#A87A40"), outline, False)
        for j in range(3):
            x0, L, u = rd.uniform(-5.2, 2.5), rd.uniform(1.5, 3), z + (-.5, .05, .55)[j]
            tube(f"{item_name} grain{i}{j}", [P(x0 + L * q, -.26, u + .07 * math.sin(4 * q + j)) for q in (0, .33, .66, 1)], [.006 * k, .03 * k, .03 * k, .006 * k], cel("#B98848"), 0, n=6, step_size=16)
    out = {}
    for b, side_name in ((-1, "left"), (1, "right")):
        m = P(b * 5.35, 0, 2.5)
        tube(f"{item_name} string{b}", [m, m + V((0, 0, 9)), m + V((0, 0, 60))], [.11 * k] * 3, cel(*BAMBOO), outline * .6, n=10, step_size=6)
        ellipsoid(f"{item_name} knot{b}", m, (.28 * k,) * 3, cel(*BAMBOO), None, outline * .6, 14)
        out["edge_" + side_name] = P(b * W, 0, 2.6)
    for i, (d, wrist, z) in enumerate(zip(closed, (1.86, 1.66), (1.02, -1.18))):
        D, F = _text_mesh(d, wrist)
        for layer_no, y, swatch, lx in ((" shade", -.27, "#8A5E2C", .07), ("", -.31, "#8C2A1E", 0)):
            build_mesh(f"{item_name} letter{i}{layer_no}", [P(v.x + lx, y, v.y + z - lx) for v in D], F, cel(swatch), 0, False)
    return out
