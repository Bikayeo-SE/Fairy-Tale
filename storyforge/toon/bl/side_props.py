"""The film's supporting characters: magpie-robin, goat, orange fish, market customers, fireflies. One function each, called every frame, returning an
anchor dict (world coordinates).

    N = side_props.bird_prop(S, ogre_anchors["left"]["horn_tip"], heading=-60, **side_props.bird_sing(t, 2.0))
    N = side_props.goat(S, x=-6, heading=80, **side_props.goat_taste(t, .4))          # chews, freezes the jaw (c29 and c69 SHARE this function)
    N = side_props.goat(S, **side_props.goat_walk(s, side_props.turn_around((-6, 0), 80, -90, 14)))   # turns its back and walks out of frame, hooves do not slide
    N = side_props.fish(S, **side_props.fish_circle(t, (0, 0, .3), 1.6))
    N = side_props.guest(S, 2, x=4, y=1, heading=-30, posture="hug")
    side_props.firefly(S, "firefly 1", p, bright=1)

Left/right are the animal's own. `heading` as across the workshop: 0 faces the camera, 90 to frame right. `scale` is the size (1 = true size next to the
farmer, 10 tall).
The `bird_*` (except `bird_prop`), `goat_*`, `fish_*` functions draw nothing, they only return a parameter set per second; any key can be overridden:
`{**goat_taste(t, 0), "ear": 1}`.

BIRD  bird_prop(S, place, …): `place` is where the two feet grip (horn tip, hat tip, rice ear). 2 units long.
  lean whole body pitched forward (+), across/turn/headroll pitch, turn and tilt of the head, opening beak open 0..1, grain grain in the beak 0/1,
  swallow 0..1 the lump going down the neck,
  beak_target=(point) + enter 0..1: beak tip reaches exactly that point (it should be 1.2–1.7 units in front of the feet, about .3 below them); blink 0..1;
  wing 0 folded .. 1 spread, clap wingbeat degrees (+ up), lower tail lift degrees, ruffle 0..1 ruffled, leg 0 tucked .. 1 gripping.
  ANCHORS  open_tip (beak tip), head, expression (eyes), trunk, leg, shade (compact shape for `shade_lighting.shadow_on_skin`).
GOAT  goat(S, x, y, z, heading, …): back 4.8 high, head 6, horn tips about 7.6.
  head (forward, up) moves the head; across (+ toss), turn, headroll; muzzle_to=(point) + goal 0..1: pulls the muzzle to exactly that point (grazing on the
  stall, on the ground);
  jaw 0..1 open, jaw_offset −1..1 jaw moved sideways; eyelid 0..1 lids drooping, size eye size, gaze (horizontal, vertical), blink; ear −1 drooping .. 1 perked;
  lower −1..1 tail wag; beard sway degrees;
  leaf 0..1 how much leaf still sticks out of the mouth; catch True: holding a bowl rim in the mouth, porridge 0..1 porridge level, porridge_leaf 0/1 an extra
  radish leaf on top; leg_spot four ground points (front left, front right, back left, back right).
  ANCHORS  mouth, bowl (center of the bowl mouth), head, expression (eyes), spine (back), neck (its base), lower (tail), leg (4 points).
FISH  fish(S, center, heading, …): 2.6 long; back always up. across pitch degrees, bendy body curve, fin flick phase (radians), turn_strong amplitude, blink.
  ANCHORS  mouth, expression (eyes), lower (tail), center.
CUSTOMER  guest(S, whose, x, y, z, heading, posture, …): `whose` 0, 1, 2… picks the shirt (three colors) and size (three sizes); `posture` "standing" | "hug"
  (hugging a radish) | "sitting" (eating porridge, `seat_z` seat height).
  s distance travelled (steps stick to the ground, moves along `heading` by itself), sip 0..1 bowl raised to the mouth, bow_head degrees, turn, lean;
  item_name if one `whose` has two people.
  ANCHORS  head, "hand left" and "hand right" (hands), bowl (the bowl, sitting only), hat.
FIREFLY  firefly(S, item_name, p, bright, scale, halo): flat halo facing the camera.  firefly_flight(t, t0, origin, goal, grain): a looping flight path to the
  resting spot.
Other: radish(item_name, angle, axis, length, r), radish_leaf(item_name, p, heading, length), bowl_at(item_name, center, r, axis, porridge), materials in
`glow_flat(swatch, a)`.
"""

import math
import random

import bpy
from mathutils import Matrix, Quaternion
from solids import V, _materials, build_mesh, cel, cr, elbow, ellipsoid, lin, tube
from timing import blend, clamp, foot_step, smooth_step, time_marks

BOTH_SIDES = ((1, "left"), (-1, "right"))
BLACK = "#2B2126"
# magpie-robin: blue-black back, white belly; stands out against both evening and noon skies
BIRD_BACK, BIRD_BELLY, BIRD_BEAK = ("#3E4660", "#2A3047"), ("#FBF6EA", "#D3CDC4"), ("#E9A24A", "#B9742E")
GOAT_COAT, GOAT_BROWN, GOAT_HORN, GOAT_HOOF = ("#F6EEDD", "#D2C5AF"), ("#9A6B4B", "#724B34"), ("#8D8072", "#665B51"), ("#4C403D", "#352C2B")
FISH_ORANGE, FISH_PALE, FISH_FIN = ("#EF7B36", "#C5562A"), ("#FFD9AE", "#E5AE80"), ("#F9A55C", "#DB7B3C")
GUEST_SHIRTS = (("#8DB4A4", "#668E80"), ("#D9A08B", "#B27A68"), ("#A79CC2", "#80769C"))
GUEST_SIZES = (.98, .87, 1.06)
HAT_PALE, HAT_PALE_INSIDE = ("#FAEECB", "#DCC592"), "#C2A673"
GUEST_SKIN, GUEST_TROUSERS = ("#DDA67B", "#BB805A"), ("#5B6470", "#434A55")
LEAF, RADISH_COLOR = ("#6FA552", "#4E7F3E"), ("#FBF8EE", "#D8D3C6")


# ───────────────────────── tools
def _columns(f, s, u):
    return Matrix((f, s, u)).transposed()


def _base(heading):
    a = math.radians(heading)
    return _columns(V((math.sin(a), -math.cos(a), 0)), V((math.cos(a), math.sin(a), 0)), V((0, 0, 1)))


def _rotation(across=0.0, turn=0.0, headroll=0.0):
    """In the (front, left, up) frame: toss up, turn left, roll to the left."""
    r = math.radians
    return (Quaternion((0, 0, 1), r(turn)) @ Quaternion((0, 1, 0), r(-across)) @ Quaternion((1, 0, 0), r(-headroll))).to_matrix()


def _aim_frame(v, u=(0, 0, 1)):
    """Frame whose front column is `v`, up column close to `u`."""
    f, u = V(v).normalized(), V(u)
    if abs(f.dot(u)) > .98:
        u = V((0, 1, 0))
    u = (u - f * u.dot(f)).normalized()
    return _columns(f, u.cross(f), u)


def glow_flat(swatch, a=.35):
    """Partly transparent flat color (halo, water), unaffected by lights."""
    k = ("glow", swatch, a)
    if k not in _materials:
        m = _materials[k] = bpy.data.materials.new(f"loa {swatch} {a}")
        m.use_nodes = True
        m.surface_render_method = "BLENDED"
        n, l = m.node_tree.nodes, m.node_tree.links
        n.clear()
        o, x, t, e = (n.new("ShaderNode" + q) for q in ("OutputMaterial", "MixShader", "BsdfTransparent", "Emission"))
        e.inputs[0].default_value, x.inputs[0].default_value = (*lin(swatch), 1), a
        l.new(t.outputs[0], x.inputs[1]); l.new(e.outputs[0], x.inputs[2]); l.new(x.outputs[0], o.inputs[0])
    return _materials[k]


def _eyeball(item_name, c, W, r, eyelid, blink, gaze, lid_color, fore=(1, 0, 0), persons=.5, across=1.0, outline=.05, stroke=1.0):
    """Eye: white ball, pupil (`across` > 1 is the goat's horizontally flattened pupil), highlight, lid.
    `W` is the head frame, `fore` the eye's straight-ahead."""
    ellipsoid(item_name + " eye", c, (r,) * 3, cel("#FFF9EA", "#E8DCC4"), W, outline, 24)
    f = _aim_frame(V(fore))
    q = f @ _rotation(gaze[1] * 32, gaze[0] * 38)
    M = W @ q
    for lower, (a, b), R, swatch, puff in ((" pupil", (0, 0), persons, BLACK, 1.03), (" bright", (.36 * persons, .42 * persons), persons * .34, "#FFFFFF", 1.06)):
        R = (R * (across if lower == " pupil" else 1), R)
        d = []
        for i in range(5):
            for j in range(24):
                x, y = a + R[0] * i / 4 * math.cos(j * math.pi / 12), b + R[1] * i / 4 * math.sin(j * math.pi / 12)
                d.append(c + M @ V((math.cos(x) * math.cos(y), math.sin(x) * math.cos(y), math.sin(y))) * r * puff)
        build_mesh(item_name + lower, d, _grid_faces(4, 24), cel(swatch, self_lit=swatch != BLACK), 0)
    m = clamp(eyelid + (1 - eyelid) * blink)
    a = math.radians(66 - 118 * m + 90)  # lid rim from the top down
    z = V((math.cos(a), 0, math.sin(a)))
    Z = W @ f @ _columns(V((0, 1, 0)).cross(z), V((0, 1, 0)), z)
    ellipsoid(item_name + " lid", c, (r * 1.09,) * 3, lid_color, Z, outline, 24, .5)
    tube(item_name + " bank lid", [c + Z @ (V((math.cos(q), math.sin(q), 0)) * r * 1.09) for q in [1.15 * (k / 8 - 1) for k in range(17)]], [.05 * r * 1.6 * stroke] * 17, cel(BLACK), 0, n=8, step_size=24, rounded=False)


def _grid_faces(m, n):
    return [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(m) for j in range(n)]


def _lathe(item_name, loop, M, c, swatch, outline=.05, n=28):
    """Lathe turning: `loop` = [(radius, height)] around the third column of `M`."""
    d = [c + M @ V((r * math.cos(2 * math.pi * j / n), r * math.sin(2 * math.pi * j / n), z)) for r, z in loop for j in range(n)]
    build_mesh(item_name, d, _grid_faces(len(loop) - 1, n), swatch, outline)


def radish_leaf(item_name, p, heading, length=1.4, width=.34, up_=(0, 0, 1), droop=.35, outline=.05):
    """One radish leaf: stalk at `p`, reaching along `heading`, tip drooping by `droop`. Returns the leaf tip."""
    M = _aim_frame(heading, up_)
    P = [V(p) + M @ V((length * q, 0, 0)) + V((0, 0, -droop * length * q * q)) for q in (0, .3, .55, .8, 1)]
    tube(item_name, P, [width * k for k in (.18, .42, 1, .86, .2)], cel(*LEAF), outline, M.col[1], [.9, .4, .16, .16, .4], 14, 14)
    tube(item_name + " vein", [p + M.col[2] * width * .17 for p in P[:4]], [.035, .035, .03, .012], cel("#B9D58C"), 0, n=6, step_size=10)
    return P[-1]


def radish(item_name, angle, axis=(0, 0, 1), length=2.6, r=.62, leaf=4, leaf_length=1.7, outline=.055):
    """White radish: `angle` is the stalk end, the bulb lies OPPOSITE to `axis`, leaves spread along `axis`. Returns the bulb tip."""
    g, M = V(angle), _aim_frame(axis, (0, -1, 0))
    t = M.col[0]
    tube(item_name, [g, g - t * length * .22, g - t * length * .6, g - t * length * .88, g - t * length * 1.08], [r * .72, r, r * .86, r * .36, r * .06], cel(*RADISH_COLOR), outline, n=22, step_size=22)
    for i in range(leaf):
        a = 2 * math.pi * (i + .3) / leaf
        radish_leaf(f"{item_name} leaf{i}", g + t * r * .5, t + (M.col[1] * math.cos(a) + M.col[2] * math.sin(a)) * .55, leaf_length * (1 - .12 * (i % 2)), .3, M.col[1] * math.sin(a) - M.col[2] * math.cos(a) + t * .1, .22, outline)
    return g - t * length * 1.1


def bowl_at(item_name, center, r, axis=(0, 0, 1), porridge=0.0, swatch=("#EDE6D6", "#CFC4AE"), outline=.055, leaf=0):
    """The bowl, `center` is the center of its mouth, `axis` the direction the mouth faces; `porridge` 0..1 porridge level in the bowl."""
    M = _aim_frame(axis)
    M = _columns(M.col[1], M.col[2], M.col[0])
    c = V(center)
    _lathe(item_name, [(0, -.86 * r), (.44 * r, -.86 * r), (.46 * r, -.74 * r), (.78 * r, -.45 * r), (r, 0), (.93 * r, .01), (.7 * r, -.42 * r), (0, -.6 * r)], M, c, cel(*swatch), outline)
    _lathe(item_name + " ring", [(.925 * r, -.2 * r), (.955 * r, -.14 * r)], M, c, cel("#5E86A8"), 0)
    if porridge > .02:
        z = blend(-.4, -.06, porridge) * r
        _lathe(item_name + " porridge", [(blend(.68, .9, porridge) * r, z), (.4 * r, z + .05 * r), (0, z + .07 * r)], M, c, cel("#FFFBEF", "#EFE6D0"), 0)
    if leaf:
        radish_leaf(item_name + " leaf", c + M @ V((-.45 * r, 0, .0)), M @ V((.9, .25, .35)), r * 1.5, r * .3, M.col[2], .3, outline)


# ───────────────────────── bird
def bird_prop(S, place, heading=0.0, scale=1.0, item_name="bird", lean=0.0, across=0.0, turn=0.0, headroll=0.0, opening=0.0, grain=0, swallow=0.0, beak_target=None, enter=0.0, blink=0.0, gaze=(0, 0),
         wing=0.0, clap=0.0, lower=38.0, ruffle=0.0, leg=1.0, crouch=0.0):
    """Magpie-robin. Parameters at the top of the file; `crouch` lowers the body on the two legs (0..1)."""
    place, X = V(place), _base(heading)
    back_side, belly, mm = cel(*BIRD_BACK), cel(*BIRD_BELLY), cel(*BIRD_BEAK)
    v = .075 * min(1.0, scale ** .5)
    B = X @ _rotation(-lean)
    angle = place + V((0, 0, (.42 * leg * (1 - .55 * crouch)) * scale))
    G = lambda f, s, u: angle + B @ V((f, s, u)) * scale
    k = 1 + .13 * ruffle
    tube(item_name + " body", [G(-.72, 0, .34), G(-.3, 0, .4), G(.12, 0, .52), G(.42, 0, .8)], [.2 * scale, .43 * k * scale, .53 * k * scale, .36 * k * scale], back_side, v, n=28, step_size=24)
    tube(item_name + " breast", [G(-.36, 0, .27), G(0, 0, .37), G(.3, 0, .52), G(.46, 0, .72)], [.24 * scale, .44 * k * scale, .47 * k * scale, .24 * k * scale], belly, v * .8, n=28, step_size=22)
    # head: with a target, the beak tip reaches exactly the target
    H, beak_length = G(.5, 0, 1.18 + .06 * ruffle), .8 * scale
    W = X @ _rotation(across, turn, headroll)
    if beak_target is not None and enter:
        d = V(beak_target) - H
        Z = _aim_frame(d.normalized() + X.col[0] * .15)
        W = W.to_quaternion().slerp(Z.to_quaternion(), clamp(enter)).to_matrix()
        H = H.lerp(V(beak_target) - Z.col[0] * beak_length, enter)
    Q = lambda f, s, u: H + W @ V((f, s, u)) * scale
    neck_base = G(.36, 0, .78)
    tube(item_name + " neck", [neck_base, neck_base.lerp(H, .55), H], [.36 * scale, .32 * scale, .32 * scale], back_side, v, n=22, step_size=14)
    if 0 < swallow < 1:  # the grain going down the neck, in front of the breast
        p = H.lerp(G(.46, 0, .62), swallow) + W.col[0] * .3 * scale * (1 - .4 * swallow)
        ellipsoid(item_name + " node", p, (.22 * scale,) * 3, belly, None, v * .8, 16)
    ellipsoid(item_name + " head", H, (.45 * scale, .43 * scale, .42 * scale), back_side, W, v, 28)
    for h, side_name in BOTH_SIDES:
        _eyeball(f"{item_name} {side_name}", Q(.2, h * .31, .1), W, .17 * scale, .12, blink, gaze, back_side, (.75, h * .66, .05), .62, 1.0, v * .5, scale)
    g = math.radians(34 * opening)
    tube(item_name + " beak upper", [Q(.34, 0, .0), Q(.55, 0, .04 + .1 * opening), Q(.8, 0, .0 + .1 * opening)], [.15 * scale, .1 * scale, .02 * scale], mm, v * .7, n=16, step_size=10)
    tube(item_name + " beak lower", [Q(.32, 0, -.07), Q(.32 + .2 * math.cos(g), 0, -.08 - .2 * math.sin(g)), Q(.32 + .4 * math.cos(g), 0, -.06 - .4 * math.sin(g))], [.12 * scale, .08 * scale, .02 * scale], mm, v * .7, n=16, step_size=10)
    if opening > .15:
        tube(item_name + " throat", [Q(.36, 0, -.03), Q(.4 + .16 * math.cos(g / 2), 0, -.03 - .14 * opening)], [.09 * scale, .05 * scale * opening], cel("#A8443A"), 0, n=12, step_size=6)
    tip = Q(.8, 0, -.02)
    if grain:
        ellipsoid(item_name + " grain", tip + W.col[0] * .03 * scale, (.17 * scale, .085 * scale, .085 * scale), cel("#F3CF6B", "#CFA03E"), W, v * .6, 14)
    # wings: folded along the flanks, spread sideways then beating about the shoulder
    a = math.radians(clap)
    for h, side_name in BOTH_SIDES:
        folded = [V((.3, h * .4, .72)), V((.05, h * .52, .62)), V((-.42, h * .44, .42)), V((-.98, h * .2, .36))]
        x = lambda r, f, h=h: V((f, h * (.3 + r * math.cos(a)), .78 + r * math.sin(a)))
        spread_wing = [x(0, .28), x(.55, .34), x(1.15, .08), x(1.75, -.42)]
        P = [G(*p.lerp(q, wing)) for p, q in zip(folded, spread_wing)]
        breadth = B @ (V((.25, 0, 1)).lerp(V((1, 0, .1)), wing)).normalized()
        R = [q * scale for q in (blend(.2, .26, wing), blend(.32, .46, wing), blend(.24, .4, wing), .05)]
        tube(f"{item_name} petal {side_name}", P, R, back_side, v, breadth, [.45, .3, .26, .5], 18, 20)
        out = B @ (V((0, h, .15)).lerp(V((0, -h * math.sin(a), math.cos(a))), wing)) * scale
        for m, head in enumerate((1, -1)):  # white bar on both faces of the wing
            tube(f"{item_name} mark {side_name}{m}", [cr(P, q) + out * head * .09 - breadth * scale * .06 for q in (.22, .42, .62)], [.03 * scale, .1 * scale, .03 * scale], belly, 0, breadth, [.4, .4, .4], 10, 10)
    d = math.radians(lower)
    e = V((-math.cos(d), 0, math.sin(d)))
    tube(item_name + " tail", [G(-.6, 0, .36), G(*(V((-.6, 0, .36)) + e * .55)), G(*(V((-.6, 0, .36)) + e * 1.15))], [.17 * scale, .21 * scale, .15 * scale], back_side, v, B.col[1], [.5, .3, .3], 14, 14)
    for h, side_name in BOTH_SIDES:
        t0 = G(.02, h * .2, .1)
        c = place + X @ V((.04, h * .17, .05)) * scale
        c = G(-.35, h * .16, .02).lerp(c, leg)
        tube(f"{item_name} leg {side_name}", [t0, t0.lerp(c, .55) + X.col[0] * -.06 * scale, c], [.06 * scale, .045 * scale, .045 * scale], mm, v * .5, n=10, step_size=8)
        for i, (q, w) in enumerate(((.2, -.09), (.22, .09), (-.14, 0))):
            tube(f"{item_name} finger {side_name}{i}", [c, c + X @ V((q * .6, w * .7, .02)) * scale, c + X @ V((q, w, -.09 * leg)) * scale], [.045 * scale, .042 * scale, .025 * scale], mm, v * .4, n=8, step_size=6)
    out = {"open_tip": tip, "head": H, "expression": Q(.3, 0, .1), "trunk": G(0, 0, .5), "leg": place}
    # the bird's shape as a few capsules (point, point, radius, radius) for `shade_lighting.shadow_on_skin`
    out["shade"] = [(G(-.45, 0, .38), G(.3, 0, .6), .3 * scale, .47 * scale), (neck_base, H, .34 * scale, .42 * scale), (H, tip, .3 * scale, .02 * scale),
                  (G(-.55, 0, .38), G(*(V((-.6, 0, .36)) + e * 1.15)), .17 * scale, .15 * scale), (G(.0, 0, .2), place, .07 * scale, .06 * scale)]
    if wing > .1:
        out["shade"] += [(G(.1, h * .4, .75), G(0, h * (.3 + 1.6 * math.cos(a)), .78 + 1.6 * math.sin(a)), .35 * scale, .1 * scale) for h, _ in BOTH_SIDES]
    return out


PECK_S = .62  # from the start of the peck to the end of the swallow


def bird_peck(t, moment=(.6, 2.2)):
    """Pecks grains at seconds `moment` (the second the beak TOUCHES the grain): lifts the head to wind up, pecks, raises, swallows; still between two grains.
    Pass `beak_target=` the grain spot along with it."""
    out = {"enter": 0.0, "opening": 0.0, "across": 4.0, "lean": 0.0, "grain": 0, "swallow": 0.0, "lower": 38.0, "blink": 0.0}
    for a in moment:
        x = t - a
        if not -.3 < x < PECK_S + .15:
            continue
        out["enter"] = time_marks(x, [(-.12, 0), (0, 1, "falling"), (.05, 1), (.17, 0, "dash")])
        out["lean"] = time_marks(x, [(-.3, 0), (-.13, -14), (0, 34, "falling"), (.05, 34), (.19, -8, "dash"), (.5, 0)])
        out["opening"] = time_marks(x, [(-.12, 0), (-.03, .8), (.02, .25), (.17, .25), (.24, .7), (.31, 0)])
        out["across"] = time_marks(x, [(-.3, 4), (-.13, 22), (0, 0), (.08, 0), (.2, 48), (.42, 48), (.56, 4)])
        out["lower"] = time_marks(x, [(-.3, 38), (-.13, 20), (0, 78, "falling"), (.2, 26), (.5, 38)])
        out["grain"] = int(.0 <= x < .25)
        out["swallow"] = clamp((x - .25) / .33) if x < .58 else 0.0
        out["blink"] = time_marks(x, [(.24, 0), (.31, 1), (.4, 1), (.5, 0)])
    return out


def bird_sing(t, t0=0.0, n=4, timing=.34):
    """Sings `n` notes from second `t0`: beak opens, breast swells, tail nods."""
    x = (t - t0) / timing
    if not 0 <= x < n:
        return {"opening": 0.0, "across": 6.0 * (x > 0), "ruffle": 0.0, "lower": 38.0}
    q = x % 1
    m = time_marks(q, [(0, 0), (.18, 1, "dash"), (.5, .85), (.72, 0)])
    return {"opening": m, "across": 14 + 20 * m, "ruffle": .7 * m, "lower": 38 + 26 * m, "lean": -8 * m, "crouch": .5 * (1 - m) * (q > .72), "headroll": 8 * (-1) ** int(x) * m}


def bird_fly(t, t0, t1, origin, goal, belly=1.2, heading=None):
    """Flies from perch `origin` to perch `goal` in [t0, t1]: crouch, spring up, flap, lean back to brake, one landing bounce. Returns both `place` and `heading`."""
    origin, goal = V(origin), V(goal)
    d = goal - origin
    h = math.degrees(math.atan2(d.x, -d.y)) if heading is None else heading
    if t < t0:
        k = smooth_step((t - t0 + .16) / .12)
        return {"place": origin, "heading": h, "crouch": k, "lean": 12 * k, "lower": 38 - 30 * k}
    if t >= t1:
        q = time_marks(t - t1, [(0, 0), (.07, 1), (.2, -.2), (.3, 0)])
        return {"place": goal, "heading": h, "crouch": max(0, q), "lean": 16 * q, "lower": 38 + 34 * q, "wing": time_marks(t - t1, [(0, .9), (.16, 0)]), "clap": 60.0}
    u = (t - t0) / (t1 - t0)
    k = time_marks(u, [(0, 0), (.45, .52), (1, 1, "dash")]) if t1 - t0 > .25 else u
    jaw = smooth_step((u - .72) / .2)
    p = origin.lerp(goal, k) + V((0, 0, belly * math.sin(math.pi * k)))
    # six wingbeats per second: four frames per beat, each wing pose readable
    return {"place": p, "heading": h, "wing": time_marks(t - t0, [(0, .3), (.06, 1)]), "clap": 12 + 52 * math.cos(2 * math.pi * 6 * (t - t0)), "lean": blend(22, -34, jaw), "across": blend(10, 0, jaw),
            "leg": max(jaw, 1 - smooth_step(u / .15)), "lower": blend(4, -20, jaw)}


# ───────────────────────── goat
# trunk: along, center height, half width, half height
GOAT_TRUNK = ((-2.42, 3.82, .05, .05), (-2.28, 3.8, .62, .6), (-1.8, 3.7, 1.0, 1.02), (-.9, 3.52, 1.17, 1.17), (.1, 3.45, 1.22, 1.24), (1.0, 3.62, 1.08, 1.18), (1.65, 3.85, .8, .96), (2.0, 4.0, .45, .55), (2.1, 4.02, .05, .05))
GOAT_HIPS = ((1.35, 1, 3.15), (1.35, -1, 3.15), (-1.6, 1, 3.2), (-1.6, -1, 3.2))  # front left, front right, back left, back right
GOAT_LEGS = ((1.45, .62), (1.45, -.62), (-1.75, .66), (-1.75, -.66))
GOAT_STRIDE, GOAT_STANCE, GOAT_PHASES = 5.0, .66, (.25, .75, 0.0, .5)  # one cycle; the four hooves come down in turn: back left, front left, back right, front right
GOAT_JAW_FREEZE = {"jaw": .3, "jaw_offset": .95, "eyelid": .02, "size": 1.16, "ear": .75, "lower": .9, "across": 9.0, "gaze": (.1, .1)}  # the freeze pose of c29 AND c69


def goat(S, x=0.0, y=0.0, z=0.0, heading=0.0, scale=1.0, item_name="goat", crouch=0.0, bendy=0.0, head=(0.0, 0.0), across=0.0, turn=0.0, headroll=0.0, muzzle_to=None, goal=0.0, jaw=0.0, jaw_offset=0.0,
       eyelid=.38, size=1.0, gaze=(0, 0), blink=0.0, ear=0.0, lower=0.0, beard=0.0, leaf=0.0, catch=False, porridge=0.0, porridge_leaf=0, leg_spot=None, outline=.075):
    """The goat. Parameters and anchors at the top of the file."""
    X, O = _base(heading), V((x, y, z))
    white, brown = cel(*GOAT_COAT), cel(*GOAT_BROWN)

    def G(f, s, u):
        """Point in the body, with the back curving at turns."""
        a = math.radians(bendy * .5 * clamp(f / 2, -1.2, 1.2))
        return O + X @ V((f * math.cos(a) - s * math.sin(a), f * math.sin(a) + s * math.cos(a), u - crouch)) * scale

    column = [list(q) for q in zip(*GOAT_TRUNK)]

    def windup(v, a, puff=0.0):
        f, c, w, h = (cr(q, v) for q in column)
        return G(f, (w + puff) * math.sin(a), c + (h + puff) * math.cos(a) * (1 if math.cos(a) > 0 else 1.06))

    n, m = 36, 30
    build_mesh(item_name + " body", [windup(i / m, 2 * math.pi * j / n) for i in range(m + 1) for j in range(n)], _grid_faces(m, n), white, outline * scale)
    for k, (v0, a0, rv, ra_) in enumerate(((.32, .35, .15, 1.05), (.66, -.9, .085, .6), (.63, 1.7, .07, .5))):  # brown saddle patch on the back
        d = []
        for i in range(8):
            for j in range(36):
                b = 2 * math.pi * j / 36
                q = i / 7 * (1 + .1 * math.sin(3 * b + k) + .06 * math.sin(5 * b))
                d.append(windup(v0 + rv * q * math.cos(b), a0 + ra_ * q * math.sin(b), .035))
        build_mesh(f"{item_name} segment{k}", d, _grid_faces(7, 36), brown, 0)
    # legs
    ground = []
    for i, ((hf, hs, hu), (cf, cs)) in enumerate(zip(GOAT_HIPS, GOAT_LEGS)):
        p = V(leg_spot[i]) if leg_spot else O + X @ V((cf, cs, 0)) * scale
        ground.append(p)
        h, c = G(hf, hs * .58, hu), p + V((0, 0, .5 * scale))
        if i < 2:
            g = elbow(h, c, 1.42 * scale, 1.36 * scale, X.col[0])
            R = (.6, .4, .3)
        else:
            g = elbow(h, c, 1.5 * scale, 1.42 * scale, -X.col[0])
            R = (.8, .46, .29)
        tube(f"{item_name} leg{i}", [h, h.lerp(g, .55), g, g.lerp(c, .5), c], [q * scale for q in (R[0], (R[0] + R[1]) / 2, R[1], R[2], R[2])], white, outline * scale, n=20, step_size=28)
        tube(f"{item_name} sock{i}", [g.lerp(c, .42), c], [(R[2] + .035) * scale, (R[2] + .05) * scale], brown, outline * scale * .8, n=20, step_size=8, rounded=False)
        tube(f"{item_name} nail{i}", [c + V((0, 0, .02)) * scale, p.lerp(c, .5) + X.col[0] * .05 * scale, p + X.col[0] * .1 * scale + V((0, 0, .05)) * scale], [.29 * scale, .33 * scale, .38 * scale], cel(*GOAT_HOOF), outline * scale * .8, n=20, step_size=8, rounded=False)
    # head
    H = G(2.6 + head[0], 0, 5.8 + head[1])
    Xc = X @ _rotation(0, bendy * .5)
    W = Xc @ _rotation(across, turn, headroll)
    if muzzle_to is not None and goal:
        H = H.lerp(V(muzzle_to) - W @ V((1.85, 0, -.72)) * scale * 1.2, goal)
    trunk, cd = scale, scale * 1.2  # head one fifth larger than life: the face is where it acts
    Q = lambda f, s, u: H + W @ V((f, s, u)) * cd
    tube(item_name + " neck", [G(1.2, 0, 3.95), G(1.8, 0, 4.75).lerp(H, .12), G(1.95, 0, 5.2).lerp(H, .6), Q(-.12, 0, -.05)], [q * trunk for q in (1.0, .84, .68, .66)], white, outline * trunk, n=26, step_size=26)
    tube(item_name + " muzzle", [Q(-.4, 0, .12), Q(.2, 0, .16), Q(.95, 0, -.16), Q(1.62, 0, -.42)], [q * cd for q in (.6, .72, .55, .48)], white, outline * trunk, W.col[1], [.98, .95, .92, .95], 28, 28)
    # lower jaw: hinged just below the ears, can move sideways like a real goat's
    A = _rotation(-26 * jaw, 13 * jaw_offset)
    J = lambda f, s, u: Q(*(V((.2, .1 * jaw_offset, -.42)) + A @ V((f, s, u))))
    tube(item_name + " jaw", [J(.0, 0, -.02), J(.7, 0, -.27), J(1.32, 0, -.4)], [q * cd for q in (.32, .34, .29)], white, outline * trunk, W.col[1], [1.1, 1.1, 1.15], 22, 16)
    if jaw > .08:
        tube(item_name + " mouth", [J(.55, 0, -.02), J(1.36, 0, -.16)], [.25 * cd, .22 * cd], cel("#6A2A2A"), 0, W.col[1], [1.1, 1.1], 14, 8)
    b = math.radians(beard)
    r0 = J(1.2, 0, -.6)
    xuong = (V((0, 0, -1)) + Xc.col[0] * math.sin(b) + W.col[2] * -.35).normalized()
    tube(item_name + " whisker", [r0, r0 + xuong * .5 * cd + Xc.col[0] * .05 * cd, r0 + xuong * 1.15 * cd - Xc.col[0] * (.12 - .3 * math.sin(b)) * cd], [.23 * cd, .19 * cd, .03 * cd], cel("#E4D8C2", "#BFB19A"), outline * trunk * .8, n=14, step_size=12)
    ellipsoid(item_name + " nose", Q(1.98, 0, -.27), (.19 * cd, .33 * cd, .22 * cd), cel("#D08E7C", "#A96A5B"), W @ _rotation(-22), outline * trunk * .7, 20)
    for h, side_name in BOTH_SIDES:
        ellipsoid(f"{item_name} hole nose {side_name}", Q(2.13, h * .15, -.3), (.05 * cd, .075 * cd, .045 * cd), cel(BLACK), W @ _rotation(-22, h * 20), 0, 12)
        # brown patches around the eyes, eyes bulging at the sides
        ellipsoid(f"{item_name} corner {side_name}", Q(.24, h * .4, .3), (.52 * cd, .36 * cd, .47 * cd), brown, W, outline * trunk * .7, 22)
        _eyeball(f"{item_name} {side_name}", Q(.48, h * .54, .44), W, .4 * size * cd, eyelid, blink, gaze, brown, (.8, h * .6, .02), .4, 1.75, outline * trunk * .7, 1.3 * cd)
        q = math.radians(-24 + 46 * ear)
        e, u_ = V((-.25, h * math.cos(q), math.sin(q))), V((0, -h * math.sin(q), math.cos(q)))
        droop = V((0, 0, -.22)) * (ear < .5)
        o = V((-.3, h * .5, .34))
        P = [o, o + e * .5, o + e * 1.02 + droop * .4, o + e * 1.42 + droop]
        tube(f"{item_name} ear {side_name}", [Q(*p) for p in P], [q * cd for q in (.18, .33, .27, .05)], brown, outline * trunk * .9, W @ u_, [.6, .4, .35, .5], 18, 16)
        tube(f"{item_name} inner ear {side_name}", [Q(*(o + e * w + droop * w * w * .4 + V((.11, 0, 0)))) for w in (.42, .75, 1.1)], [.1 * cd, .17 * cd, .05 * cd], cel("#E3B49C", "#C28D75"), 0, W @ u_, [.35, .35, .35], 12, 10)
        tube(f"{item_name} horn {side_name}", [Q(-.02, h * .27, .68), Q(-.16, h * .32, 1.12), Q(-.52, h * .4, 1.48), Q(-1.0, h * .5, 1.55)], [q * cd for q in (.24, .2, .14, .04)], cel(*GOAT_HORN), outline * trunk * .9, n=18, step_size=16)
    tube(item_name + " crest", [Q(-.1, 0, .72), Q(.28, 0, .86), Q(.55, 0, .62)], [.2 * cd, .22 * cd, .05 * cd], white, outline * trunk * .7, n=14, step_size=10)
    a = math.radians(40 * lower)
    g = G(-2.25, 0, 4.15)
    tube(item_name + " tail", [g, g + X @ V((-.4, .25 * math.sin(a), .42)) * trunk, g + X @ V((-.5, .95 * math.sin(a), .4 + .62 * math.cos(a))) * trunk], [.24 * trunk, .28 * trunk, .05 * trunk], brown, outline * trunk * .8, n=16, step_size=12)
    mouth = Q(1.75, 0, -.86)
    if leaf > .02:
        radish_leaf(item_name + " leaf", J(1.3, 0, -.1), W @ V((.62, -.45, -.12)) + V((0, 0, .25 * jaw_offset * .6)), .35 + 1.75 * leaf, .34, W.col[2], .5 - .25 * jaw, outline * trunk * .7)
    out = {"mouth": mouth, "head": H, "expression": Q(.8, 0, .44), "spine": G(-.3, 0, 4.75), "neck": G(1.9, 0, 5.0), "lower": g, "leg": ground}
    if catch:
        r = .92 * cd
        t = (V((0, 0, 1)) * .75 + W.col[2] * .35).normalized()
        f = (W.col[0] - t * W.col[0].dot(t)).normalized()
        out["bowl"] = J(1.42, 0, -.08) + f * r * .93
        bowl_at(item_name + " bowl", out["bowl"], r, t, porridge, outline=outline * trunk * .8, leaf=porridge_leaf)
    return out


def goat_chew(t, timing=.46):
    """Sideways chewing like a real goat: the jaw draws a flat figure 8, the beard follows, the ears twitch."""
    a = 2 * math.pi * t / timing
    return {"jaw": .24 + .24 * math.cos(a), "jaw_offset": .85 * math.sin(a), "beard": 14 * math.sin(a - .9), "across": 2 + 2 * math.cos(a), "ear": -.05 + .08 * math.cos(a + 1), "eyelid": .42}


TASTE_CHEW_S, TASTE_HOLD_S = 4 * .46 + .115, 20 / 24  # seconds of chewing then seconds of the jaw held still; c29 and c69 must be identical


def goat_taste(t, t0=0.0, chew=TASTE_CHEW_S, pause=TASTE_HOLD_S):
    """Tasting: chews from `t0`, then the jaw STOPS off to one side, eyes open, ears up, absolutely still for `pause` seconds. After that returns the freeze
    pose for the shot to continue."""
    x = t - t0
    if x < 0:
        return goat_chew(0) | {"jaw": .1, "jaw_offset": 0.0}
    a = goat_chew(min(x, chew))
    if x < chew:
        return a | {"size": 1.0, "lower": 0.0, "gaze": (0, 0)}
    k = smooth_step((x - chew) / .09)
    b = {**a, "size": 1.0, "lower": 0.0, "gaze": (0, 0)}
    return {q: blend(b[q], w, k) for q, w in {**b, **GOAT_JAW_FREEZE, "beard": 0.0}.items()}


def goat_spit(t, t0):
    """Turning up its nose: from the freeze pose, opens the jaw and drops the leaf, tongue pulls back, lids droop as before. The leaf leaves the mouth at
    `t0 + .14`: from then on the shot draws the falling `radish_leaf` itself."""
    x = t - t0
    m = lambda a, b, c: time_marks(x, [(0, a), (.12, b), (.3, b), (.46, c)])
    D = GOAT_JAW_FREEZE
    return {"jaw": m(D["jaw"], 1.0, 0.0), "jaw_offset": m(D["jaw_offset"], 0.0, 0.0), "across": m(D["across"], -16, 6), "eyelid": m(D["eyelid"], .2, .55), "size": m(D["size"], 1.0, 1.0),
            "ear": m(D["ear"], -.7, -.3), "lower": m(D["lower"], 0, 0), "leaf": 1.0 if x < .14 else 0.0, "beard": time_marks(x, [(.1, 0), (.22, 30), (.4, -12), (.6, 0)])}


def goat_nod(t, t0=0.0, n=3, timing=.42):
    """Approving nods: `n` of them, getting smaller, eyes half closed, tail wagging."""
    x = (t - t0) / timing
    if x < 0:
        return dict(GOAT_JAW_FREEZE)
    d = clamp(1 - x / n * .55) if x < n else 0.0
    s = math.sin(math.pi * (x % 1)) if x < n else 0.0
    k = smooth_step(x / .5)
    return {"across": blend(9, 3, k) - 30 * s * d, "head": (.12 * s * d, -.55 * s * d), "jaw": blend(.3, .04, k), "jaw_offset": blend(.95, 0, k), "eyelid": blend(.02, .62, k), "size": blend(1.16, 1, k),
            "ear": blend(.75, .15, k) - .5 * s * d, "lower": math.sin(2 * math.pi * 3.2 * (t - t0)) * k, "beard": 22 * math.sin(math.pi * 2 * (x - .2)) * d}


def straight_path(origin, heading):
    """Straight path: a function distance → (point, heading)."""
    f = _base(heading).col[0]
    return lambda s: (V((*origin[:2], 0)) + f * s, heading)


def turn_around(origin, heading, end_heading, length=12.0, r=2.1):
    """Standing at `origin` facing `heading`, turns on the spot along an arc of radius `r` then walks straight along `end_heading`. Give the angle according to the
    way it turns (80 → −90 turns through 0, i.e. across the camera; 80 → 270 turns its back to the camera). Returns a distance function with attribute
    `finish`."""
    q = math.radians(end_heading - heading)
    L, p0 = abs(q) * r, V((*origin[:2], 0))
    X, h = _base(heading), 1 if q > 0 else -1
    # increasing heading turns to the animal's LEFT
    center = p0 + X.col[1] * h * r

    def route(s):
        a = min(1.0, max(0.0, s) / L) * (end_heading - heading)
        p = center - _base(heading + a).col[1] * h * r
        return p + _base(end_heading).col[0] * max(0.0, s - L), heading + a

    route.finish, route.arc = L + length, L
    return route


def _hoof_spot(place, deviation):
    return place[0] + _base(place[1]) @ deviation


def goat_walk(s, route, finish=None, lift=.62):
    """Four-legged goat walk along `route` after travelling `s`: whichever hoof is planted stays absolutely still, even while turning. Starts and (if there
    is `finish`) ends in the standing pose."""
    finish = finish or getattr(route, "finish", None) or 1e9
    s = clamp(s, 0, finish)
    o, h = route(s)
    out = []
    for (cf, cs), phase_mix in zip(GOAT_LEGS, GOAT_PHASES):
        k = math.floor(s / GOAT_STRIDE + phase_mix)
        # the hoof is planted where it belongs when the body passes through the middle of the stance phase
        spot_, middle = V((cf, cs, 0)), (k - phase_mix + GOAT_STANCE / 2) * GOAT_STRIDE
        a, b = (k - phase_mix + GOAT_STANCE) * GOAT_STRIDE, (k + 1 - phase_mix) * GOAT_STRIDE
        if s > a:  # lifted
            (u, v), (a, b) = (middle, middle + GOAT_STRIDE), (max(a, 0), min(b, finish))
        elif middle > 0 and s < 1 and b - GOAT_STRIDE <= 1e-9:  # lead-in step leaving the standing pose
            u, v, a, b = 0, middle, 0, 1
        elif middle < finish and s > finish - 1 and a > finish:  # step gathering the legs when stopping
            u, v, a, b = middle, finish, finish - 1, finish
        else:
            u, v, a, b = middle, middle, s, s + 1
        p, q = (_hoof_spot(route(clamp(w, 0, finish)), spot_) for w in (u, v))
        u = clamp((s - a) / max(1e-6, b - a))
        out.append(p.lerp(q, smooth_step(u)) + V((0, 0, lift * math.sin(math.pi * u) * clamp((q - p).length / 1.2))))
    f = s / GOAT_STRIDE
    k = smooth_step(s / 1.2) * smooth_step((finish - s) / 1.2)
    turn = route(min(finish, s + 1.6))[1] - route(max(0, s - .8))[1]
    return {"x": o.x, "y": o.y, "heading": h, "leg_spot": out, "bendy": clamp(turn * .5, -34, 34), "crouch": .09 * k * math.cos(4 * math.pi * f), "head": (.1 * k * math.cos(4 * math.pi * f + 1), .1 * k * math.sin(4 * math.pi * f)),
            "across": 3 * k * math.sin(4 * math.pi * f + .6), "turn": clamp(turn * .4, -30, 30), "lower": .5 * k * math.sin(4 * math.pi * f), "beard": 12 * k * math.sin(4 * math.pi * f - .8), "ear": -.1 + .15 * k * math.cos(4 * math.pi * f)}


# ───────────────────────── orange fish
def fish(S, center, heading=0.0, scale=1.0, item_name="fish", across=0.0, bendy=0.0, fin=0.0, turn_strong=.5, blink=0.0, gaze=(0, 0), outline=.07):
    """Twin-tailed orange fish: the tail spreads diagonally so it reads as a fish tail both from above and from the side."""
    c, X = V(center), _base(heading) @ _rotation(across)
    grip, fin_color = cel(*FISH_ORANGE), cel(*FISH_FIN)

    def G(f, s, u):
        """Point in the body: the spine curves with the turn plus a flicking wave growing toward the tail."""
        g = max(0.0, .6 - f)
        l = -bendy / 57.3 * f * f * .32 * (1 if f < 0 else .5) * -1 + turn_strong * .2 * g ** 1.5 * math.sin(fin + f * 1.5)
        return c + X @ V((f, s + l, u)) * scale

    tube(item_name + " body", [G(-.95, 0, .02), G(-.5, 0, .02), G(.1, 0, 0), G(.62, 0, 0), G(1.02, 0, .02)], [q * scale for q in (.17, .4, .64, .6, .3)], grip, outline, X.col[2], [.72, .72, .8, .86, .95], 28, 30)
    tube(item_name + " belly", [G(-.3, 0, -.2), G(.2, 0, -.2), G(.7, 0, -.15), G(1.0, 0, -.1)], [q * scale for q in (.26, .47, .46, .22)], cel(*FISH_PALE), 0, X.col[2], [.8, .84, .9, .95], 24, 20)
    for i, (hs, hu, length) in enumerate(((1, 1, 1.35), (-1, -.9, 1.35), (-.9, .75, .95), (.9, -.7, .95))):  # two large tips, two small tips
        g = G(-.92, 0, .02)
        a = G(-1.35, hs * .28, hu * .24)
        b = G(-.95 - length, hs * .62 * length / 1.35, hu * .52 * length / 1.35)
        n = X @ V((0, -hu, hs)).normalized()  # normal of the fin blade
        d = (b - g).normalized()
        tube(f"{item_name} tail{i}", [g, a, a.lerp(b, .6), b], [q * scale for q in (.1, .24, .27, .05)], fin_color, outline * .8, n.cross(d), [.8, .3, .22, .5], 14, 16)
    tube(item_name + " fin back", [G(.42, 0, .5), G(.05, 0, .82), G(-.42, 0, .74)], [q * scale for q in (.1, .22, .06)], fin_color, outline * .8, X.col[0], [.4, .28, .4], 14, 14)
    for h, side_name in BOTH_SIDES:
        v = .28 * math.sin(fin * .5 + h)
        tube(f"{item_name} fin {side_name}", [G(.42, h * .42, -.12), G(.22, h * .8, -.16 + v * .5), G(-.08, h * 1.08, -.18 + v)], [q * scale for q in (.1, .21, .05)], fin_color, outline * .8, X.col[0], [.5, .28, .5], 14, 12)
        _eyeball(f"{item_name} {side_name}", G(.74, h * .4, .26), X, .24 * scale, .05, blink, gaze, grip, (.55, h * .66, .5), .58, 1.0, outline * .7, scale)
    m = G(1.27, 0, -.02)
    ellipsoid(item_name + " lip", m, (.08 * scale, .15 * scale, .08 * scale), cel("#C5562A"), X, 0, 12)
    return {"mouth": m, "expression": G(.7, 0, .4), "lower": G(-1.9, 0, 0), "center": c}


def fish_circle(t, center, r=1.6, loop=2.4, turn_sign=1, flatten=1.0, phase_mix=0.0):
    """Swims around `center`, `loop` seconds per lap, `flatten` flattens the circle in depth. Always swimming, even in the first frame."""
    a = lambda q: turn_sign * 2 * math.pi * q / loop + phase_mix
    P = lambda q: V((r * math.cos(a(q)), r * flatten * math.sin(a(q)), 0))
    d = P(t + .02) - P(t - .02)
    return {"center": V(center) + P(t), "heading": math.degrees(math.atan2(d.x, -d.y)), "bendy": turn_sign * clamp(38 / r, 8, 30), "fin": 2 * math.pi * 2.2 * t, "turn_strong": .55}


def fish_dart(t, center, r=4.5, length=2.2, turn_sign=1, flatten=.6, origin=-.6):
    """Flicks one wide lap in `length` seconds: darts off, glides, slows down."""
    k = lambda q: time_marks(q, [(0, 0), (length, 1, "dash")]) * .85 + .15 * q / length
    a = lambda q: origin + turn_sign * 2 * math.pi * k(q)
    P = lambda q: V((r * math.cos(a(q)), r * flatten * math.sin(a(q)), 0))
    d = P(t + .02) - P(t - .02)
    v = d.length / .04
    return {"center": V(center) + P(t), "heading": math.degrees(math.atan2(d.x, -d.y)), "bendy": turn_sign * 16, "fin": 2 * math.pi * 3.4 * length * k(t), "turn_strong": .35 + .9 * clamp(v / 16)}


# ───────────────────────── market customers
GUEST_STRIDE = 4.4


def guest(S, whose=0, x=0.0, y=0.0, z=0.0, heading=0.0, posture="standing", s=0.0, seat_z=2.6, sip=0.0, bow_head=0.0, turn=0.0, lean=0.0, blink=0.0, scale=None, item_name=None, shot=True, outline=.06):
    """A customer: hat on head, bell-shaped shirt, arms. The face is just two dot eyes and a smile, the same for everyone."""
    item_name, scale = item_name or f"guest{whose}", scale or GUEST_SIZES[whose % 3]
    X = _base(heading)
    O = V((x, y, z)) + X.col[0] * s
    shirt, windup, trousers = cel(*GUEST_SHIRTS[whose % 3]), cel(*GUEST_SKIN), cel(*GUEST_TROUSERS)
    seated = posture == "sitting"
    p = s / (GUEST_STRIDE * scale)
    is_walking = abs(s) > 1e-4
    hip = (seat_z / scale + .4) if seated else 3.75 + (.07 * math.cos(4 * math.pi * p) if is_walking else 0)
    B = X @ _rotation(-(lean + (5 if seated else 0) + (3 if is_walking else 0)), 0, 2.5 * math.cos(2 * math.pi * (p - .3)) if is_walking else 0)
    H0 = O + V((0, 0, hip)) * scale
    G = lambda f, l, u: H0 + B @ V((f, l, u)) * scale
    # legs
    for h, side_name in BOTH_SIDES:
        if seated:
            c, g = O + X @ V((1.75, h * .5, .35)) * scale, None
        else:
            f, nh, g = foot_step(s, GUEST_STRIDE * scale, .58, .55 * scale, 0 if h > 0 else .5) if is_walking else (0.0, 0.0, 0.0)
            c = O + X @ V((f / scale, h * .42, .35)) * scale + V((0, 0, nh))
            g = g if nh else 0
        socket = G(.1 if seated else 0, h * .42, -.1)
        k = elbow(socket, c, 1.72 * scale, 1.72 * scale, X.col[0])
        tube(f"{item_name} leg {side_name}", [socket, k, k.lerp(c, .55), c], [q * scale for q in (.42, .43, .4, .4)], trousers, outline, n=16, step_size=18)
        M = X @ _rotation(-(g or 0))
        ellipsoid(f"{item_name} table {side_name}", c + M @ V((.22, 0, -.16)) * scale, (.48 * scale, .25 * scale, .19 * scale), windup, M, outline * .9, 16)
    loop = ((-1.0, 1.1, .92), (-.55, 1.04, .87), (.4, .84, .67), (1.6, .8, .6), (2.35, .76, .54), (2.72, .5, .4), (2.9, .24, .24))
    if seated:
        loop = ((-.5, 1.08, 1.0), (-.2, 1.08, .95), *loop[2:])
    n = 28
    build_mesh(item_name + " shirt", [G((.1 if seated and u < 0 else 0) + b * math.cos(2 * math.pi * j / n), a * math.sin(2 * math.pi * j / n), u) for u, a, b in loop for j in range(n)], [*_grid_faces(len(loop) - 1, n), tuple(range(n))[::-1]], shirt, outline)
    # head and hat
    W = X @ _rotation(-bow_head - lean * .4, turn)
    D = G(.08, 0, 3.62) + X.col[0] * math.sin(math.radians(bow_head)) * .4 * scale
    Q = lambda f, l, u: D + W @ V((f, l, u)) * scale
    tube(item_name + " neck", [G(0, 0, 2.6), D], [.3 * scale, .3 * scale], windup, outline, n=14, step_size=6)
    ellipsoid(item_name + " head", D, (.78 * scale, .74 * scale, .84 * scale), windup, W, outline, 24)
    ellipsoid(item_name + " hair", Q(-.12, 0, .12), (.76 * scale, .79 * scale, .8 * scale), cel("#3A2F33", "#2A2226"), W, outline, 24)
    for h, side_name in BOTH_SIDES:
        ellipsoid(f"{item_name} eye {side_name}", Q(.72, h * .27, .04), (.05 * scale, .075 * scale, (.115 * (1 - blink) + .015) * scale), cel(BLACK), W, 0, 10)
    tube(item_name + " smile", [Q(.75 - .1 * abs(q) , .24 * q, -.33 + .09 * q * q) for q in (-1, -.5, 0, .5, 1)], [.015 * scale, .03 * scale, .034 * scale, .03 * scale, .015 * scale], cel(BLACK), 0, n=8, step_size=12)
    ellipsoid(item_name + " nose", Q(.8, 0, -.12), (.12 * scale, .13 * scale, .1 * scale), windup, W, outline * .5, 12)
    N = W @ _rotation(7)
    t = Q(-.05, 0, .52)
    _lathe(item_name + " hat", [(0, 1.02 * scale), (.12 * scale, .95 * scale), (.95 * scale, .42 * scale), (1.78 * scale, -.05 * scale), (1.76 * scale, -.12 * scale)], N, t, cel(*HAT_PALE), outline)
    _lathe(item_name + " inner hat", [(1.75 * scale, -.12 * scale), (.6 * scale, .4 * scale), (0, .6 * scale)], N, t, cel(HAT_PALE_INSIDE), 0)
    # arms
    out = {"head": D, "hat": t + N.col[2] * 1.02 * scale}
    shoulder = {h: G(.02, h * .74, 2.3) for h, _ in BOTH_SIDES}
    if posture == "hug":
        center = G(.98, 0, 1.55)
        goal = {1: center + B @ V((.18, .42, .18)) * scale, -1: center + B @ V((.2, -.4, -.42)) * scale}
        if shot:
            radish(item_name + " radish", center + B @ V((.05, -.12, 1.05)) * scale, B @ V((-.12, -.18, 1)), 2.35 * scale, .56 * scale, 3, 1.5 * scale, outline)
    elif seated:
        k = smooth_step(sip)
        b = G(1.75, 0, 1.45).lerp(Q(1.42, 0, -.42), k)
        axis = V((0, 0, 1)) - X.col[0] * .75 * k
        bowl_at(item_name + " bowl", b, .7 * scale, axis, .8, outline=outline)
        goal = {h: b + X @ V((-.12, h * .58, -.3)) * scale for h, _ in BOTH_SIDES}
        out["bowl"] = b
    else:
        fl = math.cos(2 * math.pi * (p - .03)) if is_walking else 0
        goal = {h: G(.12 - h * .75 * fl, h * 1.12, .12 + .1 * abs(fl)) for h, _ in BOTH_SIDES}
    for h, side_name in BOTH_SIDES:
        e = elbow(shoulder[h], goal[h], 1.35 * scale, 1.3 * scale, B @ V((-.6, h * .75, -.45)))
        tube(f"{item_name} arm {side_name}", [shoulder[h], shoulder[h].lerp(e, .6), e.lerp(goal[h], .3), goal[h].lerp(e, .14)], [q * scale for q in (.33, .34, .34, .4)], shirt, outline, n=16, step_size=18)
        ellipsoid(f"{item_name} fist {side_name}", goal[h], (.29 * scale, .27 * scale, .29 * scale), windup, B, outline * .9, 16)
        out["hand " + side_name] = goal[h]
    return out


# ───────────────────────── fireflies
def firefly(S, item_name, p, bright=1.0, scale=1.0, halo=1.3, swatch="#FFE58A", clap=0.0):
    """A firefly: small dark body, bright belly, two-step flat halo facing the camera. `bright` 0..1 blinking; `clap` wing phase (radians)."""
    p = V(p)
    out = (S._camera_obj.location - p).normalized()
    M = _aim_frame(out)
    ellipsoid(item_name + " body", p + M @ V((0, .09, .1)) * scale, (.1 * scale, .1 * scale, .14 * scale), cel("#4A3A3E", self_lit=True), M @ _rotation(0, 0, -35), .025, 12)
    ellipsoid(item_name + " belly", p, (.13 * scale, .13 * scale, .15 * scale), cel("#FFF6C4" if bright > .35 else "#C9B26A", self_lit=True), M @ _rotation(0, 0, -35), .02, 14)
    for h, side_name in BOTH_SIDES:
        w = p + M @ V((.02, .12 + h * .13, .24 + .05 * math.sin(clap))) * scale
        ellipsoid(f"{item_name} petal {side_name}", w, (.02 * scale, .07 * scale, .15 * scale), glow_flat("#FFFFFF", .6), M @ _rotation(0, 0, h * -40), 0, 10)
    for i, (r, a) in enumerate(((1.0, .11), (.55, .2))):
        r *= halo * scale * (.35 + .65 * bright)
        q = p - out * (.25 + .1 * i)
        build_mesh(f"{item_name} halo{i}", [q + M @ V((0, r * math.cos(k * math.pi / 20), r * math.sin(k * math.pi / 20))) for k in range(40)], [tuple(range(40))], glow_flat(swatch, a), 0, False)
    return p


def firefly_flight(t, t0, origin, goal, grain=1, time_span=1.8, weave_amp=.9):
    """Loops from `origin` starting at `t0`, landing at `goal` after `time_span` seconds. Returns (point, brightness)."""

    r = random.Random(grain)
    a, b, c = (r.uniform(0, 6.3) for _ in range(3))
    k = smooth_step((t - t0) / time_span)
    w = weave_amp * (1 - k) ** .7 if t > t0 else weave_amp
    p = V(origin).lerp(V(goal), k) + V((math.sin(t * 2.6 + a), .5 * math.sin(t * 2.1 + b), .8 * math.sin(t * 3.3 + c))) * w
    return p, .72 + .28 * math.sin(t * 5.2 + a)
