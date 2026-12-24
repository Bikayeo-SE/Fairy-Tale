"""The old farmer: a chopstick wearing a pot lid. 10 units tall to the top of the head (hat not included). Runs inside Blender.

    N = farmer.draw(S, x=-4, heading=60, **farmer.expression("inquiring"), mouth=S.mouth("bac", t))

Every pose goes through one function `draw(S, **pose_args) -> anchor dict`. Every parameter has a default (standing straight, arms hanging, hat on, scarf on).
The farmer's own axes: `f` out in front of the face, `s` toward THE FARMER'S LEFT, `u` up toward the head. A "world" point is the scene's (x, y, z).
Angles are in degrees.

BODY
  x, y, z       ground point between the two feet.          heading    0 faces the camera, 90 faces +x, 180 back turned.
  hip           hip height above `z`; 3.98 is standing with straight legs, sitting on a seat of height g gives hip≈g+.45.
  hip_offset    (f, s) hip offset from the midpoint between the feet (winding up, shifting weight).
  lean, tilt, twist    torso leaning forward / tilting left / shoulders twisting left relative to the hips. The back bends softly, no break at the waist.
  squash        squash and stretch along the body, volume preserved (1 = normal).
  shoulder      shoulder shrug (units), one number or (left, right).          shoulders_in  both shoulders drawn in toward the front.
  axis          (f direction, u direction) in world space: orients the whole body any way, instead of `heading` (c15 flies horizontally).
HEAD (soft neck: when bowing, the head slides forward. For the head to lead and the body to follow: set `lean` = timing.lagged of the same curve)
  tipback (+ chin up, − bow), turn (+ toward the farmer's left), tilt_head (+ toward the left shoulder), head_follow (0 head stays level .. 1 sticks to the body).
  brow          raised brows, both together (−.3..1).  brow_sad  inner ends of the brows lifted (0..1).
  eyelid        upper lids 0 wide open .. 1 shut.  eyelid_lower  lower lids pushed up (smiling eyes).  size  eyes opened wide (1 normal).
                Both eyes SHARE these numbers; there is no way to open them unevenly.
  gaze          (horizontal −1..1, vertical −1..1) relative to the face: + toward the farmer's left, + upward; or a world point (x, y, z) to look at.
  mustache      −1 drooping .. 0 slightly curled up .. 1 lifted in delight.    mouth  pair (open, spread) taken straight from `S.mouth(...)`.
  `expression(item_name)`    parameter set for five expressions: "stroll_leisure" (at ease), "inquiring" (inquiring), "pointing_the_way" (pointing something out),
                "touched" (touched), "glad"; `expression(a, b, k)` blends from a to b.
HAT
  hat           "worn" (default) | None (bare head, hair in a bun) | dict(center=(x,y,z), blink=(hx,hy,hz)): loose hat, `center` is the brim center,
                `blink` is the tip direction.
  hat_tip       degrees when worn: − tipped back (default −11), + slumped forward (≈ 24 covers the eyes);
                when the head bows the hat tips back to compensate.
                hat_tilt, hat_lift (lifted off the head).
ARMS  arm_left, arm_right = dict, any missing key takes its default; declaring nothing means hanging straight, with a sliver of sky between arm and body
  goal          palm center, world space   | wrist = wrist, world space | trunk = palm center in body axes (f, s, u), u measured from the ground when standing.
  region, fold, posture   with no target the arm hangs by angles: swung forward (+) or back (−), elbow bend, spread sideways (default 3, 6, 20).
                The arm swing while walking uses these.
  heading       direction the index finger points (world); by default continues the forearm.   handback  direction of the back of the hand.
                elbow  direction the elbow juts out.
  style         "relaxed" | "splayed" | "grab" (fist) | "pointing" | "fin" (flat, flapping) | "grip" (gripping a handle; the handle center is the `grip_*` anchor)
                | "sun" (palm up, supporting) | (a, b, k) blends two styles.
  hug           separate parameter, for both hands: dict(center=(x,y,z), axis=(hx,hy,hz), r=.5, peak=True, offset=.36). Both hands go around a post of radius r,
                fingers interlaced on the far side. peak=True: the body moves itself so the chest presses against the post at `center` (hips follow,
                feet stay where declared).
LEGS  leg_left, leg_right = dict(goal=(x,y,z) ground point under the ankle, angle=+heel raised/−heel down, heading=toe direction, knee=knee direction)
  paddy         (c15) the silk path: list of world points from the waist down to the feet: shirt, trousers and feet bend along it, the length equals the leg length
                however long or short the drawn path is; sharp spots round themselves off, radius ≥ SILK_BEND_R; the `paddy` anchor is the actual path.
                To see an S wave the path should have amplitude ≥ .8, wavelength ≥ 4.
  silk_stretch  stretches the lower half when it turns into silk (default 1.25; 1 is no stretch).
  silk_blend    0..1 blends from ordinary legs to the silk ribbon.
SHIRT AND SCARF
  scarf         True (default)/False.  scarf_lag  (f, s) how many units the two scarf tails lag at the tips.  hem_lag  (f, s) shirt hem lag.
  bag           0..1 pockets turned inside out, one number or (left, right); the pocket tips are anchors `bag_left`, `bag_right`.
  item_name     mesh name prefix (change it if a scene has two farmers).

ANCHORS returned (world Vectors): arm_* (palm center), wrist_*, elbow_*, shoulder_*, grip_*, knee_*, leg_*, hip_*, bag_* (`left`/`right`), expression (between the
  eyes), eye_left, eye_right, snout (nose), mustache, peak_head, pluck (nape), chest, belt, hip, hat_peak, hat_center, hat_blink (tip direction);
  `axis_head`, `axis_trunk` are column matrices (f, s, u).

THE CHECKED SCARF is called separately (one scarf, always 6 x 2, same color; remember `draw(..., scarf=False)` once the scarf has left the neck):
  scarf_wrap(item_name, center, axis, r)    wraps once around a forearm / toe / horn root of radius r, the rest becomes two tails.
  scarf_drape(item_name, center, axis, r)   folded double to 3 x 2, draped across a toe lying along `axis`.
  scarf_strip(item_name, C, side_dir)       a lengthwise-folded scarf strip following any path (flying, over the shoulder).
Ready-made poses: `posture(item_name, x, y, z, heading, ...)` (sitting, sitting on the ogre's shoulder, stooping to transplant rice, pushing, carrying a rice sheaf,
carrying a hoe, wearing the back basket, holding a bowl, holding the long-handled dipper), see its docstring.
Other standalone uses: `draw_hat(item_name, center, M)`, `mustache_outline()` (mustache outline for c43, c71).
"""

import math
from itertools import pairwise

from mathutils import Matrix, Quaternion
from mathutils import Vector as V
from solids import build_mesh, cr, elbow, ellipsoid, tube
from solids import cel as _cel
from timing import blend, clamp, smooth_step

SKIN, SKIN_DARK = ("#E2A97A", "#C2825A"), ("#D98F68", "#B87050")
SHIRT, SHIRT_TRIM, POCKET_COLORS = ("#83533A", "#5F3827"), "#4A2A1C", ("#925F43", "#6B412D")
TROUSERS = ("#46566E", "#313D50")
SILVER = ("#F7F2E7", "#CFC8BC")
LEAF_HAT, HAT_INSIDE, HAT_RIBS = ("#F0D595", "#CBA562"), "#A67F45", "#B98F4E"
SCARF_BLUE, WHITE = ("#2F6FA6", "#21517D"), ("#DCE9EE", "#A9BFCB")
BROWN = "#33191B"
LINE_THICKNESS = .072

SCARF_LENGTH, SCARF_WIDTH = 6.0, 2.0
SILK_BEND_R = 1.8  # smallest bend radius of the silk ribbon: below this the body reads as a broken back


def cel(bright, dark=None):
    """Dark areas a bit wider than the workshop default: a thin figure, few surfaces turning away."""
    return _cel(bright, dark, threshold=.3)


HIP_U, WAIST_U, CHEST_U, SHOULDER_U, NECK_U = 3.98, 4.6, 5.75, 6.62, 7.12
# u: (half width, half depth) of the shirt
SHIRT_PROFILE = ((3.05, .9, .68), (3.7, .84, .65), (4.6, .72, .57), (5.5, .73, .57), (6.2, .77, .56), (6.62, .72, .51), (6.95, .54, .43), (7.2, .34, .33))
UPPER_ARM, FOREARM, OG, SHIN = 1.95, 1.62, 1.8, 1.8  # upper arm, forearm, thigh, shin
# spine line of the left half of the mustache (s, u, half thickness) in head axes
MUSTACHE = ((.0, -.33, .13), (.26, -.385, .215), (.58, -.50, .205), (.88, -.44, .13), (1.1, -.17, .012))

PRESETS = {
    "stroll_leisure": {"brow": .05, "brow_sad": .35, "eyelid": .33, "eyelid_lower": .1, "size": 1.0, "gaze": (0, 0), "mustache": 0.0, "tipback": 0, "tilt_head": 0, "shoulder": 0.0},
    "inquiring": {"brow": .8, "brow_sad": .25, "eyelid": .07, "eyelid_lower": 0.0, "size": 1.08, "gaze": (0, .12), "mustache": .15, "tipback": 6, "tilt_head": 10, "shoulder": 0.0},
    "pointing_the_way": {"brow": .1, "brow_sad": .2, "eyelid": .4, "eyelid_lower": .12, "size": 1.0, "gaze": (0, -.3), "mustache": 0.0, "tipback": -10, "tilt_head": 0, "shoulder": 0.0},
    "touched": {"brow": .15, "brow_sad": 1.0, "eyelid": .3, "eyelid_lower": .1, "size": 1.0, "gaze": (.25, -.45), "mustache": -1.0, "tipback": -9, "tilt_head": 5, "shoulder": -.14},
    "glad": {"brow": .42, "brow_sad": .1, "eyelid": .1, "eyelid_lower": .52, "size": 1.0, "gaze": (0, .05), "mustache": 1.0, "tipback": 4, "tilt_head": 0, "shoulder": .05},
}


def expression(item_name, second_name=None, k=0.0):
    """Parameter set for one expression; add `second_name`, `k` to move gradually toward another. Returns a new dict, edit freely."""
    a = dict(PRESETS[item_name])
    return {q: blend(a[q], PRESETS[second_name][q], k) for q in a} if second_name else a


def posture(item_name, x=0.0, y=0.0, z=0.0, heading=0.0, chair=0.0, thing=None, r=2.4, reach=1.0):
    """Full parameter set for one pose, including where to stand: `N = farmer.draw(S, **farmer.posture("push", -5, 0, 0, 90, thing=basket_center), ...)`;
    to change a key use `{**posture(...), key: ...}`.
      sitting           buttocks at height `chair` (0 on the ground, knees up; 1 porch edge; 2.4 chair); z is the ground under the feet
      sitting_shoulder  perched on the ogre's shoulder: (x, y, z) = the ogre's anchor `N["hollow"]`, both legs dangling; the left hand is left for the caller to hold a horn
      tree              bent over transplanting rice, both hands down to the ground;  `reach` 0..1 hands reaching the ground
      push              pushing a round object centered at `thing`, radius `r`: both palms flat on its surface, body pitched forward, back leg driving
      shouldered        rice sheaf on the RIGHT shoulder, right hand holding the butt in front (place `props.rice_sheaf` by `N["shoulder_right"]`), left hand free
      hoe_shoulder      hoe on the right shoulder, right hand holding the handle
      packbasket        wearing the back basket: both hands gripping the two straps at the chest, body slightly pitched
      hold_bowl             both hands holding a bowl at the belly: the bowl goes midway between `N["arm_left"]` and `N["arm_right"]`
      dipper            holding the long-handled dipper with both hands, handle pointing forward: `props.long_dipper` takes `N["grip_right"]`, `N["grip_left"]`;
                        `reach` 0..1 arms reaching"""
    X = _base(heading)
    W = lambda f, s, u: tuple(V((x, y, z)) + X @ V((f, s, u)))
    D = lambda f, s, u: tuple(X @ V((f, s, u)))
    both_sides = lambda jaw: {"arm_left": jaw(1), "arm_right": jaw(-1)}
    leg = lambda jaw: {"leg_left": jaw(1), "leg_right": jaw(-1)}
    out = {"x": x, "y": y, "z": z, "heading": heading}
    if item_name == "sitting":
        low_part = chair < 1.2
        f = 2.15 if low_part else 1.75
        return out | {"hip": chair + .5, "lean": 8 if low_part else 2} | leg(lambda b: {"goal": W(f, .55 * b, 0), "heading": heading + 14 * b, "knee": D(.4, .35 * b, 1) if low_part else D(1, .2 * b, .3)}) | both_sides(
            lambda b: {"goal": W(1.35, .8 * b, chair + 1.75 if low_part else chair + 1.1), "heading": D(.7, -.2 * b, -.6), "handback": D(.6, .2 * b, .8), "elbow": D(-.5, b, -.3)})
    if item_name == "sitting_shoulder":
        return out | {"hip": .45, "lean": 3} | leg(lambda b: {"goal": W(1.5, .5 * b, -2.0), "angle": 24, "heading": heading + 10 * b, "knee": D(1, 0, .8)}) | {
            "arm_right": {"goal": W(1.0, -.75, .95), "heading": D(.8, 0, -.5), "handback": D(.4, -.2, .9), "elbow": D(-.4, -1, 0)}}
    if item_name == "tree":
        return out | {"hip": 3.35, "hip_offset": (-1.0, 0), "lean": 88, "tipback": 34, "head_follow": .75} | leg(lambda b: {"goal": W(-.35 + .3 * b, .7 * b, 0), "heading": heading + 14 * b}) | both_sides(
            lambda b: {"goal": W(2.35, .55 * b, blend(2.2, .85, reach)), "heading": D(.35, -.1 * b, -1), "handback": D(.6, .7 * b, .3), "elbow": D(-.3, b, .2), "style": "grab" if b < 0 else "relaxed"})
    if item_name == "push":
        O = V(thing)
        g = lambda b: X @ V((-math.cos(math.radians(30)), b * math.sin(math.radians(30)), 0))
        return out | {"hip": 3.0, "hip_offset": (-.7, 0), "lean": 50, "tipback": 6, "shoulder": .12, "head_follow": .6, "leg_left": {"goal": W(.75, .5, 0), "heading": heading + 6},
                     "leg_right": {"goal": W(-2.5, -.45, 0), "angle": 34, "heading": heading - 6}} | both_sides(
            lambda b: {"goal": tuple(O + g(b) * (r + .13)), "heading": tuple(X @ V((.42, -.18 * b, 1))), "handback": tuple(g(b) * 1.0), "elbow": D(-.4, b, -.5), "style": "splayed"})
    if item_name == "shouldered":
        return out | {"lean": 4, "tilt": 4, "shoulder": (0, .18), "tilt_head": 7,
                     "arm_right": {"goal": W(1.75, -.95, 6.35), "heading": D(.35, .75, .5), "handback": D(.7, -.6, -.3), "elbow": D(.1, -.5, -1), "style": "grip"}}
    if item_name == "hoe_shoulder":
        return out | {"lean": 3, "arm_right": {"goal": W(1.35, -.8, 5.55), "heading": D(.3, .8, .35), "handback": D(.9, -.3, -.2), "elbow": D(-.2, -.6, -1), "style": "grip"}}
    if item_name == "packbasket":
        return out | {"lean": 12, "tipback": 6} | both_sides(lambda b: {"trunk": (.85, .55 * b, 5.75), "heading": D(-.1, -.35 * b, 1), "handback": D(1, .3 * b, 0), "elbow": D(-.2, .8 * b, -1), "style": "grab"})
    if item_name == "hold_bowl":
        return out | both_sides(lambda b: {"goal": W(1.55 + .35 * (reach - 1), .55 * b, 5.0), "heading": D(.75, -.5 * b, .1), "handback": D(.1, .55 * b, -1), "elbow": D(-.5, .7 * b, -1), "style": "sun"})
    if item_name == "dipper":
        return out | {"lean": 4 + 6 * reach, "twist": 14,
                     "arm_right": {"goal": W(1.0 + .5 * reach, -.5, 4.95), "heading": D(.25, .9, -.1), "handback": D(.35, .1, 1), "elbow": D(-.8, -.6, -.6), "style": "grip"},
                     "arm_left": {"goal": W(2.0 + .85 * reach, .15, 5.2), "heading": D(.3, -.9, .1), "handback": D(.2, 0, -1), "elbow": D(-.1, .7, -1), "style": "grip"}}
    raise KeyError(item_name)


def _rotation(f=0.0, s=0.0, u=0.0):
    """Rotation in the local axes (columns f, s, u): `f` bows forward, `s` tilts left, `u` turns left."""
    r = math.radians
    return (Quaternion((0, 0, 1), r(u)) @ Quaternion((0, 1, 0), r(f)) @ Quaternion((1, 0, 0), r(-s))).to_matrix()


def _columns(f, s, u):
    return Matrix((f, s, u)).transposed()


def _base(heading):
    a = math.radians(heading)
    return _columns(V((math.sin(a), -math.cos(a), 0)), V((math.cos(a), math.sin(a), 0)), V((0, 0, 1)))


def _axes_frame(f, u):
    """Orthonormal axes with `u` exact and `f` approximate."""
    u = V(u).normalized()
    f = V(f)
    f = (f - u * f.dot(u)).normalized()
    return _columns(f, u.cross(f), u)


def _fit_pair(a, b, l1, l2, pole):
    """Elbow/knee: like `elbow`, but near full extension it straightens gradually instead of snapping out."""
    e = elbow(a, b, l1, l2, pole)
    d = b - a
    q = d.length / (l1 + l2)
    m = a + d * (l1 / (l1 + l2))
    return m + (e - m) * smooth_step((1 - q) / .07) if q > .93 else e


def _loft(item_name, loop, swatch, outline=LINE_THICKNESS, thick=False, peak=False):
    n = len(loop[0])
    m = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(len(loop) - 1) for j in range(n)]
    if thick:
        m.append(tuple(range(n))[::-1])
    if peak:
        m.append(tuple((len(loop) - 1) * n + j for j in range(n)))
    build_mesh(item_name, [p for v in loop for p in v], m, swatch, outline)


def _cloth_piece(item_name, jaw, na, nb, swatch, outline=0):
    """A piece of cloth: `jaw(a, b)` returns a point, with a, b in 0..1."""
    d = [jaw(i / na, j / nb) for i in range(na + 1) for j in range(nb + 1)]
    build_mesh(item_name, d, [(i * (nb + 1) + j, (i + 1) * (nb + 1) + j, (i + 1) * (nb + 1) + j + 1, i * (nb + 1) + j + 1) for i in range(na) for j in range(nb)], swatch, outline)


def mustache_outline(width=1.0, n=14):
    """Mustache outline, a closed loop of (horizontal, height) points, centered between the two lobes, width `width`.
    Shared by the farmer's mustache, the root mustache and the porridge smear."""
    C = [V((s, u, 0)) for s, u, _ in MUSTACHE]
    tr, lower_pts = [], []
    for i in range(n + 1):
        c, r = cr(C, i / n), max(.004, cr([x[2] for x in MUSTACHE], i / n))
        t = (cr(C, min(1, i / n + .02)) - cr(C, max(0, i / n - .02))).normalized()
        tr.append((c.x - t.y * r, c.y + t.x * r))
        lower_pts.append((c.x + t.y * r, c.y - t.x * r))
    right_side = tr + lower_pts[::-1]
    k = width / (2 * MUSTACHE[-1][0])
    return [(x * k, (y + .36) * k) for x, y in right_side] + [(-x * k, (y + .36) * k) for x, y in right_side[::-1]]


def draw_hat(item_name, center, M):
    """Conical leaf hat 4.5 units wide: `center` is the brim center, `M` columns (f, s, tip). Returns the tip."""
    R, H, n = 2.25, 1.62, 56
    vg = lambda r, u: [center + M @ V((r * math.cos(2 * math.pi * j / n), r * math.sin(2 * math.pi * j / n), u)) for j in range(n)]
    height = lambda x: H * (1 - x) - .1 * math.sin(math.pi * x)  # the hat's flank sags slightly, the tip is pointed but not a spike
    x = [1.0, .985, .85, .7, .55, .4, .25, .13, .05, .012]
    _loft(item_name + "skin", [vg(R, -.05)] + [vg(R * k, height(k)) for k in x], cel(*LEAF_HAT), LINE_THICKNESS, peak=True)
    _loft(item_name + "inner", [vg(R * k, max(-.045, height(k) - .1)) for k in x[::-1]], cel(HAT_INSIDE), 0)
    rim_arc = lambda r, u: (vg(r, u) * 2)[28:85:4]
    for i, k in enumerate((.9, .72, .54, .36)):
        tube(f"{item_name}slat{i}", rim_arc(R * k, height(k) + .012), [.022] * 15, cel(HAT_RIBS), 0, n=6, step_size=56, rounded=False)
    tube(item_name + "rim", rim_arc(R, -.02), [.055] * 15, cel(*LEAF_HAT), .05, n=8, step_size=56, rounded=False)
    return center + M @ V((0, 0, H))


# ---------------------------------------------------------------- checked scarf: one piece, 6 x 2

def scarf_strip(item_name, C, side_dir, width=.28, thick=.26, stripe=7, fringe=True):
    """Scarf folded lengthwise, following the points `C`; `side_dir` is the scarf's crosswise direction, `width` the half width after folding."""
    n, side_dir = len(C), V(side_dir)
    tube(item_name, C, [width * .92] + [width] * (n - 1), cel(*SCARF_BLUE), .055, side_dir=side_dir, flatten=[thick] * n, n=20, step_size=30, rounded=False)
    for k in range(stripe):
        a = (k + .5) / stripe
        tube(f"{item_name} stripe{k}", [cr(C, min(1, a + d)) for d in (-.016, 0, .016)], [width * 1.03] * 3, cel(*WHITE), 0, side_dir=side_dir, flatten=[thick * 1.12] * 3, n=20, step_size=4, rounded=False)
    D = [cr(C, i / 12) for i in range(13)]
    T = [(D[min(12, i + 1)] - D[max(0, i - 1)]).normalized() for i in range(13)]
    W = [(side_dir - t * side_dir.dot(t)).normalized() for t in T]
    for face_dir_ in (1, -1):  # lengthwise stripes, on both the front and the back
        for k in (-1, 0, 1):
            x = k * .52
            tube(f"{item_name} vertical{face_dir_}{k}", [d + w * width * x + t.cross(w) * face_dir_ * width * thick * math.sqrt(1 - x * x) for d, t, w in zip(D, T, W)], [.024] * 13, cel(*WHITE), 0, n=6, step_size=24)
    if fringe:
        for k in range(6):
            a = C[-1] + W[-1] * width * (k - 2.5) * .34 
            tube(f"{item_name} tassel{k}", [a, a + T[-1] * .12, a + T[-1] * .2], [.035, .034, .025], cel(*WHITE), .025, n=8, step_size=4)


def scarf_loop(item_name, loop, r):
    """The rolled part of the scarf following the loop `loop`, with its checks."""
    n = len(loop)
    tube(item_name, loop, [r * .93] + [r] * (n - 2) + [r * .93], cel(*SCARF_BLUE), .055, n=20, step_size=48)
    for i in range(13):
        a = (i + .5) / 13
        tube(f"{item_name} notch{i}", [cr(loop, a + d) for d in (-.008, 0, .008)], [r * 1.04] * 3, cel(*WHITE), 0, n=20, step_size=4, rounded=False)
    center = sum(loop, V((0, 0, 0))) / n
    axis = (loop[n // 4] - center).cross(loop[n // 2] - center).normalized()
    for i, g in enumerate((-20, 35, 90)):
        c, s = math.cos(math.radians(g)) * r, math.sin(math.radians(g)) * r
        tube(f"{item_name} outline{i}", [p + (p - center).normalized() * c + axis * s for p in loop], [.024] * n, cel(*WHITE), 0, n=6, step_size=48)


def scarf_wrap(item_name, center, axis, r, knot=(0, -1, 0), falling=(0, 0, -1), curl=.2, bamboo=(0, 0, 0)):
    """Scarf wrapped ONCE around an axis (forearm, toe, horn root) of radius `r` at `center`; the rest of the 6 units splits into two tails.
    `knot` the direction the knot sticks out, `falling` the direction the tails hang, `bamboo` the lag of the tail tips. Returns the knot point."""
    center, axis, falling = V(center), V(axis).normalized(), V(falling).normalized()
    F = V(knot)
    F = (F - axis * F.dot(axis)).normalized()
    S = axis.cross(F)
    R = r + curl * .75
    scarf_loop(item_name + " ring", [center + (F * math.cos(a) + S * math.sin(a)) * R for a in [2 * math.pi * i / 16 for i in range(17)]], curl)
    n = center + F * (R + curl * .5)
    ellipsoid(item_name + " knot", n, (curl * 1.25,) * 3, cel(*SCARF_BLUE), None, .055, 18)
    remaining = max(.8, SCARF_LENGTH - 2 * math.pi * R - .5)
    across = falling.cross(F)
    across = across.normalized() if across.length > .2 else axis
    for i, (k, l) in enumerate(((1, .54), (-1, .46))):
        C = [n + across * k * (.1 + .3 * smooth_step(q * 1.6)) + F * .1 * math.sin(math.pi * q) + falling * remaining * l * q + V(bamboo) * q * q for q in (0, .25, .5, .75, 1)]
        scarf_strip(f"{item_name} tail{i}", C, across)
    return n


def scarf_drape(item_name, center, axis, r, up_=(0, 0, 1), puff=.05):
    """Folded scarf (3 x 2) draped across a round mass of radius `r` lying along `axis` (the ogre's toe); both edges hang down. `center` is the mass center."""
    center, U = V(center), V(up_).normalized()
    A = V(axis)
    A = (A - U * A.dot(U)).normalized()
    B, R, half = U.cross(A), r + puff, SCARF_LENGTH / 4
    loop = R * math.pi / 2

    def P(a, b, d=0.0):
        """a: along the axis 0..1 (width 2); b: 0..1 across (length 3)."""
        q = (2 * b - 1) * half
        s = abs(q)
        g = min(s, loop) / R
        x, z = (R + d) * math.sin(g), (R + d) * math.cos(g) - max(0, s - loop)
        wave_ = .05 * math.sin(a * 9 + b * 2) * clamp((s - loop * .7) / half)
        return center + A * SCARF_WIDTH * (a - .5) + B * math.copysign(x + wave_, q) + U * z

    _cloth_piece(item_name, P, 14, 30, cel(*SCARF_BLUE), .055)
    for i in range(4):
        a = .14 + .24 * i
        _cloth_piece(f"{item_name} vertical{i}", lambda p, q, a=a: P(a + (p - .5) * .05, q, .02), 2, 30, cel(*WHITE), 0)
    for i in range(6):
        b = 1 / 12 + i / 6
        _cloth_piece(f"{item_name} ngang{i}", lambda p, q, b=b: P(p, b + (q - .5) * .034, .022), 14, 2, cel(*WHITE), 0)


# ---------------------------------------------------------------- hands
# (sideways splay, base-joint bend, middle-joint bend) of index, middle, ring, little; then three thumb points (toward thumb, along fingers, toward palm)
HAND_STYLES = {
    "relaxed": ((8, 10, 20), (2, 16, 26), (-4, 21, 30), (-10, 26, 34), (.33, .12, .06), (.5, .38, .14), (.5, .64, .2)),
    "splayed": ((13, 2, 6), (4, 0, 5), (-5, 2, 6), (-15, 5, 8), (.36, .1, .02), (.66, .26, .03), (.88, .44, .03)),
    "fin": ((8, 4, 8), (2, 2, 8), (-4, 4, 9), (-11, 7, 11), (.36, .1, .02), (.62, .3, .05), (.78, .52, .07)),
    "grab": ((1, 82, 98), (0, 84, 100), (0, 86, 100), (-1, 88, 100), (.34, .16, .16), (.36, .46, .4), (.08, .58, .46)),
    "grip": ((1, 62, 82), (0, 64, 84), (0, 66, 84), (-1, 68, 86), (.34, .14, .16), (.42, .42, .42), (.16, .6, .52)),
    "pointing": ((2, 0, 3), (0, 82, 98), (0, 85, 100), (-1, 88, 100), (.34, .16, .16), (.38, .44, .38), (.1, .6, .44)),
    "sun": ((7, 12, 18), (2, 14, 20), (-3, 16, 22), (-9, 18, 24), (.36, .1, .06), (.62, .24, .2), (.76, .42, .32)),
}
FINGER_ROOTS = ((.33, .56), (.115, .61), (-.105, .59), (-.32, .52))  # finger roots: (across, along)
FINGER_LENGTHS = (.64, .71, .66, .53)
FINGER_RADII = [.105, .098, .114, .1, .085]  # swollen middle joints: a farm worker's hands


def hand_shape(item_name, wrist_at, h, n, side_dir, kind="relaxed"):
    """Hand from wrist `wrist_at`; `h` finger direction, `n` back-of-hand direction, `side_dir` +1 left hand, −1 right hand. Returns (palm center, grip center)."""
    h = h.normalized()
    n = (n - h * n.dot(h)).normalized()
    b = h.cross(n) * side_dir  # toward the thumb
    L = lambda x, y, z: wrist_at + b * x + h * y - n * z
    K = HAND_STYLES[kind] if isinstance(kind, str) else tuple(blend(p, q, kind[2]) for p, q in zip(HAND_STYLES[kind[0]], HAND_STYLES[kind[1]]))
    windup = cel(*SKIN)
    tube(item_name + "inner", [L(0, -.12, 0), L(.01, .12, 0), L(.01, .4, .01), L(.005, .58, .02)], [.19, .28, .4, .39], windup, .055, side_dir=b, flatten=[.85, .66, .5, .44], n=28, step_size=14)
    for k in range(4):
        x, g1, g2 = K[k]
        a = L(FINGER_ROOTS[k][0], FINGER_ROOTS[k][1], .02)
        t0 = (h * math.cos(math.radians(x)) + b * math.sin(math.radians(x))).normalized()
        d = lambda g, t0=t0: t0 * math.cos(math.radians(g)) - n * math.sin(math.radians(g))
        l1, l2 = FINGER_LENGTHS[k] * .52, FINGER_LENGTHS[k] * .48
        p1 = a + d(g1) * l1
        p2 = p1 + d(g1 + g2) * l2
        tube(f"{item_name}finger{k}", [a - d(g1 * .3) * .1, a.lerp(p1, .5), p1, p1.lerp(p2, .5), p2], FINGER_RADII, windup, .05, n=14, step_size=16)
    q = [L(*K[j]) for j in (4, 5, 6)]
    tube(item_name + "item", [L(.12, .06, .06), *q], [.15, .16, .145, .115], windup, .05, n=14, step_size=14)
    return L(0, .42, .1), L(0, .58, .3)


def _hugging_hand(item_name, O, A, F, side_dir, r, deviation):
    """One hand going around a post (center O, axis A, outer side F). Returns (wrist, palm center)."""
    S = A.cross(F) * side_dir  # A≈u, F≈f so S≈ toward this hand
    R = lambda g, a, x: O + A * a + (F * math.cos(math.radians(g)) + S * math.sin(math.radians(g))) * (r + x)
    a0 = deviation * side_dir
    windup = cel(*SKIN)
    wrist_at = R(122, a0 - .12, .3)
    tube(item_name + "inner", [wrist_at, R(104, a0 - .06, .22), R(80, a0, .17), R(58, a0, .13)], [.19, .28, .41, .4], windup, .055, side_dir=A, flatten=[.85, .66, .5, .42], n=28, step_size=14)
    for k in range(4):
        x = FINGER_ROOTS[k][0]
        smile = x * 1.25 - side_dir * .1  # the fingers of both hands slip into each other's gaps
        g = [56, 38, 18, 2, -14 - 8 * (k in (1, 2)) + 6 * (k == 3)]
        tube(f"{item_name}finger{k}", [R(gg, a0 + x + (smile - x) * i / 4, .1 + .012 * (i == 2)) for i, gg in enumerate(g)], FINGER_RADII, windup, .05, n=14, step_size=16)
    tube(item_name + "item", [R(94, a0 + .16, .24), R(74, a0 + .44, .19), R(48, a0 + .56, .15), R(20, a0 + .56, .13)], [.15, .16, .145, .115], windup, .05, n=14, step_size=14)
    return wrist_at, R(74, a0, .1)


def _eye(item_name, Q, X, center, size, eyelid, eyelid_lower, gaze, side_dir, scene=0.0):
    """`scene` 0..1: the eye is being seen from the side; the lid opens more and its rim arches up so it does not turn into a glare."""
    eyelid *= 1 - .25 * scene
    r = (.22, .275 * (1 + (size - 1) * .5), .35 * size)
    c = Q(*center)
    ellipsoid(item_name + "white", c, r, cel("#FFFBF0"), X, .035)

    def o(s, u, k):
        q = max(1, math.hypot(s, u) / .95)
        s, u = s / q, u / q
        return c + X @ V((r[0] * k * math.sqrt(max(0, 1 - s * s - u * u)), r[1] * k * s, r[2] * k * u))

    s0, u0 = clamp(gaze[0], -1.5, 1.5) * .45, clamp(gaze[1], -1, 1) * .42 - .06
    for t_, s, u, a, b, m, k in (("pupil", s0, u0, .56, .5, "#2B1512", 1.02), ("bright", s0 - .2, u0 + .22, .17, .15, "#FFFFFF", 1.05)):
        v = [o(s, u, k)] + [o(s + a * q / 5 * math.cos(2 * math.pi * j / 24), u + b * q / 5 * math.sin(2 * math.pi * j / 24), k) for q in range(1, 6) for j in range(24)]
        mt = [(0, 1 + j, 1 + (j + 1) % 24) for j in range(24)] + [(1 + q * 24 + j, 25 + q * 24 + j, 25 + q * 24 + (j + 1) % 24, 1 + q * 24 + (j + 1) % 24) for q in range(4) for j in range(24)]
        build_mesh(item_name + t_, v, mt, cel(m), 0)
    # the lid is a tilted spherical cap: its rim forms an upward arc and the outer corner droops, so the look is kindly
    for t_, cover, k, tipback, droop_ in (("lid", min(.96, eyelid), 1, -7, 9 - 27 * scene), ("lid lower", eyelid_lower, -1, 30, 5)):
        g = max(5.0, math.degrees(math.acos(1 - 2 * clamp(cover, 0, .97))) - tipback)
        if cover < .02:
            g = 5.0
        T = _rotation(tipback * k, 0) @ Quaternion((1, 0, 0), math.radians(-droop_ * side_dir)).to_matrix() @ _columns(V((1, 0, 0)), V((0, k, 0)), V((0, 0, k)))

        def on_lid(a, b, puff, T=T):  # rotate to the facing direction first, then stretch into an oval: the lid always hugs the eyeball
            q = T @ V((math.sin(a) * math.cos(b), math.sin(a) * math.sin(b), math.cos(a)))
            return c + X @ V(tuple(q[i] * r[i] * puff for i in range(3)))

        a = math.radians(g)
        _loft(item_name + t_, [[on_lid(a * (12 - i) / 12 + .002, 2 * math.pi * j / 28, 1.08) for j in range(28)] for i in range(13)], cel(*SKIN), 0)
        tube(item_name + t_ + " bank", [on_lid(a, -1.75 + 3.5 * j / 14, 1.09) for j in range(15)], [.012] + [.032 if k > 0 else .016] * 13 + [.012], cel(BROWN), 0, n=8, step_size=42)


def draw(S, x=0.0, y=0.0, z=0.0, heading=0.0, hip=HIP_U, hip_offset=(0, 0), lean=0.0, tilt=0.0, twist=0.0, squash=1.0, shoulder=0.0, shoulders_in=0.0, axis=None,
       tipback=0.0, turn=0.0, tilt_head=0.0, head_follow=None, brow=0.0, brow_sad=.1, eyelid=.32, eyelid_lower=.05, size=1.0, gaze=(0, 0), mustache=0.0, mouth=(0, 0),
       hat="worn", hat_tip=-11.0, hat_tilt=0.0, hat_lift=0.0, arm_left=None, arm_right=None, hug=None, leg_left=None, leg_right=None,
       paddy=None, silk_blend=1.0, silk_stretch=1.25, scarf=True, scarf_lag=(0, 0), hem_lag=(0, 0), bag=0.0, item_name="farmer "):
    """Builds the farmer in one pose; parameters and anchors are described at the top of the file."""
    anchors = {}
    windup, shirt, silver_ = cel(*SKIN), cel(*SHIRT), cel(*SILVER)
    both_sides = lambda q: q if isinstance(q, (tuple, list)) else (q, q)
    ground = V((x, y, z))
    B0 = _base(heading)
    B = _axes_frame(*axis) if axis else B0
    H = ground + V((0, 0, hip)) + B0 @ V((*hip_offset, 0))
    w = 1 / math.sqrt(max(.4, squash))
    head_follow = (1.0 if axis else .4) if head_follow is None else head_follow

    # ---- spine: from hips up to the neck, the angle increasing gradually; below the hips it follows the base axis, or the `paddy` path
    step_size, U1 = 24, 7.4
    spine = [(V((0, 0, 0)), B @ _rotation(lean * .5, tilt * .5))]
    for i in range(1, step_size + 1):
        k = i / step_size
        M = B @ _rotation(lean * (.5 + .5 * smooth_step(k)), tilt * (.5 + .5 * k), twist * smooth_step(k))
        spine.append((spine[-1][0] + M.col[2] * (U1 - HIP_U) / step_size * squash, M))

    def T(u):
        """(origin, axis) of the body at height `u` (measured standing straight), silk ribbon not included."""
        q = (u - HIP_U) / (U1 - HIP_U) * step_size
        if q <= 0:
            return H + spine[0][1].col[2] * (u - HIP_U), spine[0][1]
        i = min(step_size - 1, int(q))
        a, b = spine[i], spine[i + 1]
        return H + a[0].lerp(b[0], q - i), a[1].lerp(b[1], min(1, q - i))

    def P(f, s, u):
        o, M = T(u)
        return o + M @ V((f * w, s * w, 0))

    if hug:
        O, A, hug_r = V(hug["center"]), V(hug["axis"]).normalized(), hug.get("r", .5)
        if A.dot(T(CHEST_U)[1].col[2]) < 0:
            A = -A
        F = T(CHEST_U)[1].col[0]
        F = (F - A * F.dot(A)).normalized()
        if hug.get("peak", True):
            d = O - F * hug_r - P(.6, 0, CHEST_U)
            H += d
            if not axis:
                ground += V((d.x, d.y, 0))

    bend = None
    if paddy and silk_blend > 0:
        L = [P(0, 0, WAIST_U)] + [V(p) for p in paddy[1:]]
        n = 90
        C = [cr(L, i / n) for i in range(n + 1)]
        s_ = [0.0]
        for a, b in pairwise(C):
            s_.append(s_[-1] + (b - a).length)

        def along_path(d):
            j = next((j for j in range(1, n + 1) if s_[j] >= d), 0)
            return C[j - 1].lerp(C[j], (d - s_[j - 1]) / max(1e-6, s_[j] - s_[j - 1])) if j else C[-1] + (C[-1] - C[-2]).normalized() * (d - s_[-1])

        # distributed by actual length; the heading chases the path, each step turns no more than ds/SILK_BEND_R so the waist never breaks, the shirt never bunches
        bend, f0, p, h, ds = [], T(WAIST_U)[1].col[0], L[0], -T(WAIST_U)[1].col[2], 5.4 / 60 * silk_stretch
        for i in range(61):
            bend.append([p, None])
            q = (along_path(i * ds + .4) - p).normalized()
            g = h.angle(q, 0.0)
            if g > 1e-4:
                h = h.slerp(q, min(1.0, ds / SILK_BEND_R / g)) if g < 3.1 else (h + T(WAIST_U)[1].col[0] * -.1).normalized()
            p = p + h * ds
        for i in range(61):
            t = (bend[max(0, i - 1)][0] - bend[min(60, i + 1)][0]).normalized()
            f0 = (f0 - t * f0.dot(t)).normalized()
            bend[i][1] = _columns(f0, t.cross(f0), t)

    def PL(f, s, u):
        q = clamp((WAIST_U - u) / 5.4) * 60
        i = min(59, int(q))
        a, b = bend[i], bend[i + 1]
        return a[0].lerp(b[0], q - i) + a[1].lerp(b[1], q - i) @ V((f * w, s * w, 0))

    # ---- legs
    B1 = spine[0][1]
    thigh_angles = {}
    for side_dir, side_name, ch in ((1, "left", leg_left or {}), (-1, "right", leg_right or {})):
        hf = ch.get("heading", (heading if not axis else 0) + 9 * side_dir)
        Mc = _base(hf)
        d = V(ch["goal"]) if "goal" in ch else ground + B0 @ V((0, .47 * side_dir, 0))
        g = ch.get("angle", 0.0)
        fringe = .72 if g > 0 else -.3
        Mg = Mc @ _rotation(g)
        G = lambda f, s, u, Mg=Mg, Mc=Mc, d=d, fringe=fringe: d + Mc.col[0] * fringe + Mg @ V((f - fringe, s, u + .05))
        hip_joint, mc = H + B1 @ V((0, .37 * side_dir * w, 0)), G(0, 0, .4)
        k = _fit_pair(hip_joint, mc, OG, SHIN, V(ch["knee"]) if "knee" in ch else (B1.col[0] + Mc.col[0] * .6 + V((0, 0, .25))))
        tube_ = [hip_joint, hip_joint.lerp(k, .35), k.lerp(hip_joint, .3), k.lerp(hip_joint, .1), k.lerp(mc, .1), k.lerp(mc, .3), k.lerp(mc, .5)]
        hem_point, skin_ = tube_[-1], [k.lerp(mc, .38), k.lerp(mc, .7), mc, G(.02, 0, .26)]
        fingertips = Mc @ _rotation(g * .25) if g > 0 else Mg
        Gn = lambda f, s, u, fingertips=fingertips, G=G: G(.72, 0, -.05) + fingertips @ V((f - .72, s, u + .05))
        if bend:
            m = smooth_step(silk_blend)
            q = [PL(side_dir * .05 * (3.98 - u), .38 * side_dir, u) for u in (3.98, 3.35, 2.72, 2.36, 2.02, 1.66, 1.3)]
            tube_ = [a.lerp(b, m) for a, b in zip(tube_, q)]
            q = [PL(side_dir * .05 * (3.98 - u), .42 * side_dir, u) for u in (1.5, .95, .4, .22)]
            skin_ = [a.lerp(b, m) for a, b in zip(skin_, q)]
            hem_point = tube_[-1]
            Ml = bend[min(60, round((WAIST_U - .3) / 5.4 * 60))][1] @ _rotation(78)
            p0 = skin_[2]
            G0, Gn0 = G, Gn
            G = lambda f, s, u, G0=G0, p0=p0, Ml=Ml, m=m: G0(f, s, u).lerp(p0 + Ml @ V((f, s, u - .4)), m)
            Gn = lambda f, s, u, Gn0=Gn0, p0=p0, Ml=Ml, m=m: Gn0(f, s, u).lerp(p0 + Ml @ V((f, s, u - .4)), m)
        tube(f"{item_name}forearm{side_name}", skin_, [.225, .2, .17, .2], windup, LINE_THICKNESS, n=20, step_size=18)
        tube(f"{item_name}trousers{side_name}", tube_, [.31, .36, .35, .335, .33, .33, .345], cel(*TROUSERS), LINE_THICKNESS, n=28, step_size=44)
        t = (tube_[-1] - tube_[-2]).normalized()
        tube(f"{item_name}back{side_name}", [hem_point - t * .22, hem_point - t * .2, hem_point, hem_point + t * .2, hem_point + t * .22], [.36, .385, .395, .385, .36], cel("#5B6E87", "#414F64"), LINE_THICKNESS, n=28, step_size=16, rounded=False)
        across = (G(0, 1, 0) - G(0, 0, 0)).normalized()
        tube(f"{item_name}table leg{side_name}", [G(-.22, 0, .19), G(.02, 0, .235), G(.36, .02 * side_dir, .2), G(.68, .02 * side_dir, .15)], [.2, .25, .29, .31], windup, LINE_THICKNESS, side_dir=across, flatten=[.95, .92, .69, .48], n=24, step_size=20)
        for i, (a, b, r) in enumerate(((.93, -.21, .125), (.98, -.03, .1), (.95, .095, .092), (.89, .205, .086), (.81, .3, .08))):
            ellipsoid(f"{item_name}finger leg{side_name}{i}", Gn(a, b * side_dir, r * .95), (r * 1.25, r, r * .95), windup, _columns((Gn(1, 0, 0) - Gn(0, 0, 0)).normalized(), across, (Gn(0, 0, 1) - Gn(0, 0, 0)).normalized()), .05, 14)
        v = B1.transposed() @ (k - hip_joint)
        thigh_angles[side_dir] = (math.atan2(v.x, max(.01, -v.z) if v.x < .9 else -v.z), max(0, v.y * side_dir) / OG)
        anchors |= {f"knee_{side_name}": k if not bend else tube_[3].lerp(tube_[4], .5), f"leg_{side_name}": G(.3, 0, 0), f"hip_{side_name}": hip_joint}

    # ---- shirt
    rs = lambda u, i: cr([q[i] for q in SHIRT_PROFILE], _inverse_height(u))

    def shirt_at_(a, u, k=1.0):
        """Point on the shirt surface: angle `a` (rad, 0 = center of the chest, + toward the farmer's left), height `u`, extra puff `k`."""
        c, s = math.cos(a), math.sin(a)
        c, s = math.copysign(abs(c) ** .86, c), math.copysign(abs(s) ** .86, s)
        f, s = c * rs(u, 2) * k, s * rs(u, 1) * k
        if u >= 4.35:
            p = P(f, s, u)
            return p if not bend or u >= WAIST_U else p.lerp(PL(f, s, u), smooth_step(silk_blend))
        d = 4.35 - u
        kb = smooth_step((s / .55 + 1) / 2)
        (tt, xt), (tp, xp) = thigh_angles[1], thigh_angles[-1]
        th, fore = blend(tp, tt, kb), (1 + math.cos(a)) / 2
        th *= (.12 + .88 * fore) if th > 0 else (.12 + .88 * (1 - fore))
        cx, shot, m = 0.0, 0.0, 6
        for i in range(m):
            g = th * smooth_step((i + .5) / m * d / .75)
            cx, shot = cx + math.sin(g) * d / m, shot - math.cos(g) * d / m
        g = th * smooth_step(d / .75)
        f1 = f * (1 + .22 * clamp(abs(g) / 1.4)) if (f > 0) == (g > 0) else f
        v = V(((f1 * math.cos(g) + cx + hem_lag[0] * (d / 1.3) ** 2) * w, (s + (xt * clamp(s) - xp * clamp(-s)) * d * .8 + hem_lag[1] * (d / 1.3) ** 2) * w, shot + f1 * math.sin(g)))
        o, M = T(4.35)
        p = o + M @ v
        return p.lerp(PL(f, s, u), smooth_step(silk_blend)) if bend else p

    n = 48
    shirt_levels = [3.05, 3.2, 3.45, 3.7, 3.95, 4.2, 4.35, 4.6, 4.9, 5.2, 5.5, 5.8, 6.1, 6.35, 6.55, 6.7, 6.84, 6.97, 7.08, 7.2]
    side_split = lambda j: .3 * (1 - (smooth_step(silk_blend) if bend else 0)) * max(0, 1 - (math.cos(2 * math.pi * j / n) / .33) ** 2)  # flaps split at both hips
    _loft(item_name + "shirt", [[shirt_at_(2 * math.pi * j / n, u + side_split(j) * (1, .55, .15, 0)[min(i, 3)]) for j in range(n)] for i, u in enumerate(shirt_levels)], shirt, LINE_THICKNESS, peak=True)
    _loft(item_name + "shirt inside", [[shirt_at_(2 * math.pi * j / n, u, k) for j in range(n)] for u, k in ((3.42, .97), (3.42, .5), (3.42, .02))], cel("#3B2016"), 0)
    g_ = [shirt_at_(2 * math.pi * j / n, 3.05 + side_split(j), 1.0) for j in range(n)]
    tube(item_name + "hem", [*g_[24:], *g_[:25]], [.045] * (n + 1), cel("#1C120D"), 0, n=6, step_size=n * 2, rounded=False)
    ellipsoid(item_name + "buttock", (H + B1 @ V((0, 0, .05))).lerp(PL(0, 0, 4.0), smooth_step(silk_blend)) if bend else H + B1 @ V((0, 0, .05)), (.5 * w, .6 * w, .45), cel(*TROUSERS), bend[7][1] if bend and silk_blend > .5 else B1, 0, 24)
    tube(item_name + "trim", [shirt_at_(0, u, 1.012) for u in (3.08, 3.6, 4.2, 4.8, 5.4, 6.0, 6.5, 6.8)], [.026] * 8, cel(SHIRT_TRIM), 0, n=8, step_size=40)
    for i, u in enumerate((3.95, 4.7, 5.45, 6.2)):
        ellipsoid(f"{item_name}button{i}", shirt_at_(-.12, u, 1.03), (.05, .08, .08), cel("#F0D9A6", "#C9A86B"), T(max(u, HIP_U))[1], .03, 14)
    for side_dir, side_name, l in ((1, "left", both_sides(bag)[0]), (-1, "right", both_sides(bag)[1])):
        td = lambda a, b, side_dir=side_dir: shirt_at_(side_dir * math.radians(24 + 50 * a), 3.34 + .78 * b + (.1 * (2 * a - 1) ** 4 if b < .5 else 0), 1.035)
        _cloth_piece(f"{item_name}pocket{side_name}", td if side_dir > 0 else lambda a, b, td=td: td(1 - a, b), 8, 6, cel(*POCKET_COLORS), 0)
        tube(f"{item_name}outline pocket{side_name}", [td(0, 1), td(0, .5), td(.04, .08), td(.3, 0), td(.7, 0), td(.96, .08), td(1, .5), td(1, 1)], [.022] * 8, cel(SHIRT_TRIM), 0, n=6, step_size=42)
        tube(f"{item_name}mouth pocket{side_name}", [td(a / 4, 1) for a in range(5)], [.05] * 5, cel(*SHIRT), .035, n=8, step_size=16)
        a0, M = td(.5, .97), T(4.35)[1]
        out = (M @ V((.55, side_dir, -.25))).normalized()
        head = a0 + out * 1.5 * max(.05, l) - V((0, 0, .3 * l))
        anchors["bag_" + side_name] = head
        if l > .02:
            tube(f"{item_name}pocket inverted{side_name}", [a0 - out * .05, a0.lerp(head, .4) + V((0, 0, .1 * l)), a0.lerp(head, .8), head], [.27, .33, .42, .36], cel("#F1E7CF", "#CDBD9B"), .06, side_dir=((td(1, 1) - td(0, 1)).normalized() * .6 + M.col[2]).normalized(), flatten=[.25, .34, .4, .4], n=20, step_size=14)

    # ---- arms
    shoulder0, Tm = T(SHOULDER_U)
    for side_dir, side_name, q, vl in ((1, "left", arm_left or {}, both_sides(shoulder)[0]), (-1, "right", arm_right or {}, both_sides(shoulder)[1])):
        v = shoulder0 + Tm @ V((shoulders_in * w, (.7 - abs(shoulders_in) * .2) * side_dir * w, vl - .06))
        kind, heading_ = q.get("style", "relaxed"), None
        if hug:
            wrist_at, center = _hugging_hand(f"{item_name}table {side_name}", O, A, F, side_dir, hug_r, hug.get("offset", .36))
            pole = V(q["elbow"]) if "elbow" in q else Tm @ V((-.35, .9 * side_dir, -.75))
        else:
            if "wrist" in q:
                wrist_at = V(q["wrist"])
            elif "goal" in q or "trunk" in q:
                center = V(q["goal"]) if "goal" in q else P(*q["trunk"])
                heading_ = V(q["heading"]).normalized() if "heading" in q else None
                wrist_at = center - (heading_ or (center - v).normalized()) * .42
            else:
                N_ = Tm if axis else _axes_frame(Tm.col[0] if abs(Tm.col[0].z) < .9 else Tm.col[2], (0, 0, 1))
                swing, fold, posture = q.get("region", 3), q.get("fold", 6), q.get("posture", 20)

                def loose_arm(g, d, N_=N_, side_dir=side_dir):
                    g, d = math.radians(g), math.radians(d)
                    return N_ @ V((math.sin(g) * math.cos(d), side_dir * math.sin(d), -math.cos(g) * math.cos(d)))

                elbow_spot_ = v + loose_arm(swing, posture) * UPPER_ARM
                wrist_at = elbow_spot_ + loose_arm(swing + fold, posture * .8) * FOREARM
                heading_ = loose_arm(swing + fold * 1.2, posture * .1)
                q = {"elbow": elbow_spot_ - v.lerp(wrist_at, .55)} | q if fold > 12 else q
            reach_ = wrist_at - v
            far = min(1.0, reach_.length / (UPPER_ARM + FOREARM))
            height = clamp((reach_.dot(Tm.col[2]) / (UPPER_ARM + FOREARM) + .1) / .6)
            fore = max(0.0, reach_.dot(Tm.col[0]) / (UPPER_ARM + FOREARM))
            v = v + Tm.col[2] * .22 * height * far + reach_.normalized() * .06 * fore
            pole = V(q["elbow"]) if "elbow" in q else Tm @ V((-.85 * (1 - height), side_dir * (.25 + .6 * (1 - far) + .9 * height), -(.4 + .9 * fore) * (1 - height)))
            if "wrist" not in q and heading_ is None:  # the hand continues straight from the forearm
                e = _fit_pair(v, wrist_at, UPPER_ARM, FOREARM, pole)
                wrist_at = center - (center - e).normalized() * .42
        e = _fit_pair(v, wrist_at, UPPER_ARM, FOREARM, pole)
        if not hug:
            h = V(q["heading"]) if "heading" in q else heading_ or (wrist_at - e)
            hand_back = V(q["handback"]) if "handback" in q else Tm.col[1] * side_dir + Tm.col[0] * .15 + Tm.col[2] * .25
            if abs(hand_back.normalized().dot(h.normalized())) > .97:
                hand_back = Tm.col[2] + Tm.col[0] * .3
            center, grip_point = hand_shape(f"{item_name}table {side_name}", wrist_at, h, hand_back, side_dir, kind)
            anchors["grip_" + side_name] = grip_point
        enter = shoulder0 + Tm @ V((0, .42 * side_dir * w, vl * .5 - .02))
        arm_pts_ = [enter, v, v.lerp(e, .5), e.lerp(v, .3), e.lerp(v, .11), e.lerp(wrist_at, .11), e.lerp(wrist_at, .35), e.lerp(wrist_at, .66)]
        tube(f"{item_name}arm shirt {side_name}", arm_pts_, [.27, .285, .265, .255, .25, .25, .26, .25], shirt, LINE_THICKNESS, n=28, step_size=56)
        t = (wrist_at - e).normalized()
        lt = e.lerp(wrist_at, .74)
        tube(f"{item_name}hem arm {side_name}", [lt - t * .14, lt - t * .12, lt + t * .1, lt + t * .26, lt + t * .28], [.28, .305, .315, .315, .28], shirt, LINE_THICKNESS, n=28, step_size=16, rounded=False)
        tube(f"{item_name}forearm arm {side_name}", [e.lerp(wrist_at, .5), e.lerp(wrist_at, .8), wrist_at], [.2, .185, .165], windup, LINE_THICKNESS, n=16, step_size=10)
        anchors |= {f"arm_{side_name}": center, f"wrist_{side_name}": wrist_at, f"elbow_{side_name}": e, f"shoulder_{side_name}": v}

    # ---- head
    neck_base, Mc = T(NECK_U)
    base_layer = (B0 @ _rotation(u=twist)).to_quaternion().slerp(Mc.to_quaternion(), head_follow).to_matrix()
    X = base_layer @ _rotation(-tipback, tilt_head, turn)
    Xc = base_layer @ _rotation(-tipback * .62 - 2, tilt_head * .55, turn * .5)
    gd = 1 + (squash - 1) * .5
    C = neck_base + (Mc.col[2] * .35 + Xc.col[2] * 1.33) * gd + Xc.col[0] * .06
    gape, breadth = clamp(mouth[0]), clamp(mouth[1], -1, 1)
    Q = lambda f, s, u: C + X @ V((f / math.sqrt(gd), s / math.sqrt(gd), u * gd))
    tube(item_name + "neck", [neck_base - Mc.col[2] * .25, neck_base + Mc.col[2] * .2, Q(-.18, 0, -.75)], [.34, .3, .33], windup, LINE_THICKNESS, n=20, step_size=12)

    RF, RS, JAW_, CHIN = 1.0, .98, 1.18 + .2 * gape, .2

    def num(d):
        """Egg-shaped head block: unit direction → point (f, s, u)."""
        k = 1.0 - (.17 if d.z < 0 else .05) * d.z * d.z
        return V((RF * k * d.x + CHIN * max(0, -d.z) ** 2, RS * k * d.y, d.z * (1.2 if d.z > 0 else JAW_)))

    def face_surface(s, u, d=0.0):
        zz = clamp(u / (1.2 if u > 0 else JAW_), -.98, .98)
        k = 1.0 - (.17 if zz < 0 else .05) * zz * zz
        return RF * k * math.sqrt(max(0.0, 1 - zz * zz - (s / RS / k) ** 2)) + CHIN * max(0, -zz) ** 2 + d

    n, h_ = 44, 24
    peak = [Q(*num(V((math.sin(a) * math.cos(b), math.sin(a) * math.sin(b), math.cos(a))))) for a in [math.pi * i / h_ for i in range(h_ + 1)] for b in [2 * math.pi * j / n for j in range(n)]]
    build_mesh(item_name + "head", peak, [(i * n + j, (i + 1) * n + j, (i + 1) * n + (j + 1) % n, i * n + (j + 1) % n) for i in range(h_) for j in range(n)], windup, LINE_THICKNESS)

    # white hair: a cap hugging the back of the head, the hairline dropping to the temples
    hair_axis = V((-.93, 0, .37)).normalized()
    e2 = V((0, 1, 0))
    e1 = e2.cross(hair_axis)
    peak = []
    for i in range(15):
        for j in range(n):
            b = 2 * math.pi * j / n
            a = math.radians(79 + 15 * math.cos(b) + 2 * math.cos(2 * b) + 1.6 * math.cos(9 * b)) * min(1, i / 13)
            v = hair_axis * math.cos(a) + (e1 * math.cos(b) + e2 * math.sin(b)) * math.sin(a)
            peak.append(Q(*(num(v) * (1.075 if i < 14 else .96))))
    build_mesh(item_name + "hair", peak, [(i * n + j, (i + 1) * n + j, (i + 1) * n + (j + 1) % n, i * n + (j + 1) % n) for i in range(14) for j in range(n)], silver_, LINE_THICKNESS)
    ellipsoid(item_name + "bun", Q(-1.16, 0, -.2), (.3, .36, .34), silver_, X, LINE_THICKNESS, 24)
    tube(item_name + "string bun", [Q(-1.0, .24 * math.cos(a), -.2 + .24 * math.sin(a)) for a in [2 * math.pi * i / 10 for i in range(11)]], [.05] * 11, cel(*SCARF_BLUE), .03, n=8, step_size=24, rounded=False)

    m = brow * .2
    if len(gaze) == 3:  # world point → gaze angle of the face
        v = (X.transposed() @ (V(gaze) - Q(.9, 0, .1))).normalized()
        gaze = (clamp(math.degrees(math.atan2(v.y, max(.05, v.x))) / 42, -1, 1), clamp(math.degrees(math.asin(v.z)) / 38, -1, 1))
    # in profile: the pupil of the camera-side eye slides to the outer corner so it does not become a blank eye (a hand-animation trick)
    v = X.transposed() @ (S._camera_obj.location - C)
    side_sign = math.degrees(math.atan2(v.y, v.x))
    scene = {1 if side_sign > 0 else -1: smooth_step((abs(side_sign) - 42) / 40)}
    for side_dir, side_name in ((1, "left"), (-1, "right")):
        ellipsoid(f"{item_name}ear {side_name}", Q(-.1, side_dir * .99, -.06), (.17, .11, .27), windup, X, LINE_THICKNESS, 20)
        ellipsoid(f"{item_name}hole ear {side_name}", Q(-.05, side_dir * 1.07, -.05), (.09, .05, .16), cel("#B87050"), X, 0, 14)
        ellipsoid(f"{item_name}cheek {side_name}", Q(face_surface(.6, -.2, -.05), side_dir * .6, -.2), (.12, .2, .15), cel("#E8976F", "#C2825A"), X @ _rotation(u=side_dir * 34), 0, 20)
        c = (face_surface(.36, .1, -.085), side_dir * .36, .12)
        _eye(f"{item_name}eye {side_name}", Q, X, c, size, eyelid, eyelid_lower, (gaze[0] + side_dir * 1.4 * scene.get(side_dir, 0), gaze[1]), side_dir, scene.get(side_dir, 0))
        anchors["eye_" + side_name] = Q(c[0] + .2, c[1], c[2])
        mb = brow_sad * .13
        ds = ((.13, .5 + m + mb, .08), (.32, .56 + m + mb * .3, .125), (.55, .52 + m - mb * .4, .11), (.78, .36 + m * .85 - mb, .02))
        tube(f"{item_name}brow {side_name}", [Q(face_surface(s, u, .05), side_dir * s, u) for s, u, _ in ds], [r for *_, r in ds], silver_, .045, n=14, step_size=18)
        for i, (g, d) in enumerate(((16, .13), (-16, .11))):  # crow's feet
            s0, u0 = .69, .1 + (.05 if i == 0 else -.05)
            pp = [(s0 + d * k * math.cos(math.radians(g)), u0 + d * k * math.sin(math.radians(g)) * 1.4) for k in (0, .5, 1)]
            tube(f"{item_name}leg bird {side_name}{i}", [Q(face_surface(s, u, .004), side_dir * s, u) for s, u in pp], [.02, .018, .005], cel("#8A4F35"), 0, n=6, step_size=6)
    anchors["expression"] = anchors["eye_left"].lerp(anchors["eye_right"], .5)

    # the mouth hides under the mustache: closed it is invisible, open its inside shows under the two lobes
    if gape > .06:
        rg, high_, mouth_u = .3 * (1 + .35 * breadth), .5 * gape + .1, -.56
        arch = lambda a: high_ * math.sqrt(max(0, 1 - abs(2 * a - 1) ** 2.6))
        for nh, swatch, k, d, upper_part in (("mouth", "#5B1F1A", 1.0, .02, 0), ("tongue", "#D9705C", .66, .035, .5)):
            def empty(a, b, k=k, d=d, upper_part=upper_part):
                s, u = (2 * a - 1) * rg * k, mouth_u - arch(a) * (upper_part + (1 - upper_part) * (1 - b))
                return Q(face_surface(s, u, d), s, u)
            _cloth_piece(item_name + nh, empty, 14, 6, cel(swatch), 0)
        tube(item_name + "lip", [Q(face_surface((2 * a - 1) * rg, mouth_u - arch(a), .02), (2 * a - 1) * rg, mouth_u - arch(a)) for a in [i / 16 for i in range(17)]], [.026] * 17, cel(BROWN), 0, n=8, step_size=48)
    for side_dir, side_name in ((1, "left"), (-1, "right")):
        d = []
        for i, (s, u, _) in enumerate(MUSTACHE):
            u += (0, .0, .03, .14, .33)[i] * mustache + ((0, .04, .0, .1, .2)[i] + .05) * gape
            s -= (.1 * max(0, -mustache) + .04 * max(0, mustache)) * (i == 4)
            d.append(Q((face_surface(s, u, .1), face_surface(s, u, .1), face_surface(s, u, .07), .66, .5)[i], side_dir * (s + .015), u))
        tube(f"{item_name}mustache {side_name}", d, [r for *_, r in MUSTACHE], silver_, .06, side_dir=X.col[2], flatten=[.75, .72, .66, .7, .8], n=20, step_size=30)
    tube(item_name + "spine nose", [Q(face_surface(0, .3, -.04), 0, .3), Q(1.02, 0, .08), Q(1.1, 0, -.1)], [.1, .13, .2], windup, .05, n=16, step_size=10)
    ellipsoid(item_name + "nose", Q(1.13, 0, -.13), (.26, .27, .23), cel(*SKIN_DARK), X, .055, 24)
    anchors |= {"snout": Q(1.4, 0, -.13), "mustache": Q(1.15, 0, -.45), "peak_head": Q(0, 0, 1.2), "pluck": Q(-1, 0, -.4), "axis_head": X, "axis_trunk": Tm}

    # ---- hat
    if hat == "worn":
        Mn = X @ _rotation(hat_tip + .8 * min(0, tipback), hat_tilt)  # when bowing the hat tips back to compensate, so the brim does not cover the eyes
        center = Q(-.02, 0, .62 + hat_lift) - Mn.col[2] * .12
    elif hat:
        c = V(hat["blink"]).normalized()
        center, Mn = V(hat["center"]), _axes_frame(V((1, 0, 0)) if abs(c.x) < .8 else V((0, 0, 1)), c)
    if hat:
        anchors |= {"hat_peak": draw_hat(item_name + "hat ", center, Mn), "hat_center": center, "hat_blink": V(Mn.col[2])}

    # ---- checked scarf around the neck: loop 3.1 + two tails 1.3 and 1.6 = 6 units
    if scarf:
        K = lambda f, s, u: neck_base + Mc @ V((f * w, s * w, u))
        scarf_loop(item_name + "scarf ring", [K(.5 * math.cos(a) + .02, .56 * math.sin(a), .02 - .16 * math.cos(a)) for a in [math.radians(18 + 324 * i / 16) for i in range(17)]], .215)
        for side_dir, side_name, length in ((1, "left", 1.3), (-1, "right", 1.6)):
            d = []
            for k in (0, .2, .45, .75, 1):
                u = NECK_U - .12 - length * k
                kk = .32 * (1 - k * .2) if k else .24
                q = P(rs(u, 2) * math.sqrt(max(.1, 1 - (kk / rs(u, 1)) ** 2)) + (.13 if k else .16), kk * side_dir, u)
                d.append(q + Tm @ V((scarf_lag[0], scarf_lag[1], abs(scarf_lag[0]) * .25)) * k * k)
            scarf_strip(f"{item_name}scarf {side_name}", d, Tm.col[1])
    if bend:
        anchors["paddy"] = [c for c, _ in bend]
    anchors |= {"chest": P(.6, 0, CHEST_U), "belt": P(0, 0, WAIST_U), "hip": H.copy()}
    return anchors


def _inverse_height(u):
    """Height → 0..1 parameter of `cr` on the SHIRT_PROFILE table."""
    n = len(SHIRT_PROFILE) - 1
    for i in range(n):
        if u <= SHIRT_PROFILE[i + 1][0]:
            return max(0, (i + (u - SHIRT_PROFILE[i][0]) / (SHIRT_PROFILE[i + 1][0] - SHIRT_PROFILE[i][0])) / n)
    return 1.0
