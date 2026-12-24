"""The ogre: a walking clay pot. `N = draw(S, **pose_args)` builds the whole ogre in one pose and returns the anchor points (world coordinates).

    N = ogre.draw(S, x=3, heading=-30, **ogre.posture("sitting"), **ogre.expression("delighted"))
    N = ogre.draw(S, **ogre.phase_mix(ogre.posture("standing"), {**ogre.posture("point_chest"), **ogre.expression("cocky")}, smooth_step(t)))

Scale: top of the head 15, horn tip 18 high, the floppy horn (the RIGHT horn) 1 unit lower, belly 8 wide, head 4.6 wide. Left/right are its own.

ROOT AND BODY
  x, y, z     ground point between the two feet;  heading  degrees: 0 faces the camera, 90 to frame right, 180 back turned
  hip         hip joint height (standing 4.2; sitting on the ground about 1.7);  hip_f / hip_s  push the hips forward / left of the origin
  lean        leans the whole body about the hips, positive pitches forward (80–90 is horizontal);  tilt  positive falls toward its left
  bend        bends gradually along the back, positive curls forward;  twist  twists gradually along the back, positive turns the shoulders to its left
  roll        rolls about the spine axis (lying on its side)
  squash      squash and stretch preserving volume: 1.15 stretched tall, .85 squashed down
  belly       belly size: 1 normal, 1.06 inhaling, .75 sucked in;  shoulder  a number or (left, right): raises the shoulders, in units, 0..1.2
HEAD (angles absolute relative to the ground and `heading`, NOT added to the body lean)
  across      pitch, positive juts the chin up;  turn  positive turns toward its left;  headroll  head tilt, positive falls toward the tall (left) horn,
              negative toward the floppy horn;  head_f, head_s, head_u  move the head from its default spot (craning, ducking the neck)
FACE (taken ready-made from `expression(...)`)
  brow_left, brow_right  (height, tilt, curve): height in units; positive tilt lifts the INNER end (hurt), negative is capped at −.15 because
              V-shaped brows are forbidden
  opening     upper lid 0 shut .. 1 fully open (a number or a left, right pair);  blink  0..1 blink, multiplied into `opening`;  size  eye size 1 .. 1.3;
              person  pupil size .5 .. 1.3
  eyelid_lower     0..1 lower lid rising, .9 is squinting with laughter;  eyelid_tilt  degrees, positive droops the outer corners
  gaze        (horizontal, vertical) −1..1: positive is toward its left, upward;  or  gaze_enter=(x, y, z)  a world point
  cheek       0..1 puffed cheeks (number or pair);  blush  0..1 orange blush on the cheeks
  mouth       (open 0..1, spread/pucker −1..1): pass `S.mouth(...)` straight in;  smile  −1 pouting .. 1 smiling;  offset  −1..1 mouth skewed,
              positive is to the left
  width       mouth width (.45 a small pursed mouth, 1 normal);  ear  a number or (left, right): −1 drooping, 0 level, 1 perked
  horn        a number or (left, right): degrees, rotates at the horn root, positive raises it; clamped to ±20;  horn_even  0..1 the floppy horn gradually
              reaching level with the tall one (c58)
  mustache    0..1 the root mustache stuck on the lip (same template as the farmer's mustache), the number is the size;  mustache_flying  (forward, up, rotation
              degrees): mustache leaving the lip (c44)
  porridge    0..1 porridge smear on the lip, same mustache template
ARMS  `arm_left`, `arm_right` are dicts, any missing key takes its default (hanging along the side):
  target      where the hand goes, exactly one of: `target` wrist | `finger` index fingertip | `axis` center of the object being gripped | `palm` palm face |
              `pinch` center of the object pinched between thumb and index. Without a suffix, world coordinates;
              suffix `_g`: (forward, outward, height) from the origin; `_v`: same but from the shoulder joint; `_t`: attached to the body (height from
              the hips)
  direction   `heading` direction wrist → middle finger, `handback` direction of the back of the hand, `elbow` the side the elbow points. Vectors; without a suffix
              world, `_g` is (forward, outward, up), `_t` follows the chest. A missing one takes the hanging-arm default.
  style       "splayed" | "relaxed" | "grab" (fist) | "pointing" | "hug" | "post" (long index standing up like a post for the farmer to hug) | "pinch" (thumb and
              index pinching, the other three daintily)
              | (a, b, k) blends two styles;  rk  radius of the gripped object (grab, hug, pinch: 0.05 a chalk stub .. 1.1 the bowl);  breadth  extra finger spread
  yard        ground height: the whole hand lifts itself so no finger sinks below it
  Ready-made: `pinch_hold(side_dir, p, r, heading)` two fingers holding a bowl, spoon, radish;  `hug_object(center, r, heading)` two hands hugging a round object
  (jar, basket, leaf pile).
LEGS  `leg_left`, `leg_right` are dicts: `target` ground point under the ankle (world) or `target_g` (forward, outward, height);
  angle       positive raises the heel (on the toes), negative turns the toes up (on the heel), −80 is the foot standing vertical;
              heading  toes turned outward;  tilt  foot rolled
  finger      (big, middle, little) lift of each toe;  knee (world) or knee_g  where the knee juts (default ahead of the toes)
SCARF
  scarf       0 off, 1 on (tied only to the floppy horn);  scarf_place  0 horn root .. 1 mid-horn, can slide;  scarf_flying  degrees, how far the scarf tails
              swing off vertical
  trousers    False drops the shorts;  apron  1 wears the kitchen apron (c39, c68, c69)

ANCHORS RETURNED  N["left"], N["right"]: shoulder, elbow, wrist, palm, finger_root, finger_end, axis (center of gripped object), grip_axis_dir, clamp (center of
  pinched object), pinch_axis (the bowl's vertical axis), knee, ankle, expression (front of the eye), horn_root, horn_middle, horn_tip, ear;
  N["snout"], N["mouth"], N["peak"] (top of the head), N["head"], N["chest"], N["belly"], N["hollow"] (the sitting hollow on the left shoulder), N["hip"],
  N["scarf"], N["face_dir"] (vector). Mesh names start with "q ".
"""

import math

from mathutils import Matrix, Quaternion
from solids import V, build_mesh, cel, cr, elbow, ellipsoid, tube
from timing import blend, clamp, smooth_step

SKIN, BELLY = ("#C9583A", "#983B29"), ("#E39A6A", "#BC7048")
IVORY, TROUSERS = ("#F1DEB2", "#CDA970"), ("#5B4A4F", "#3F3238")
BLACK, WHITE = "#34171A", "#FFF7E3"
L1, L2, C1, C2 = 3.55, 2.65, 1.75, 1.75  # upper arm, forearm, thigh, shin
BOTH_SIDES = ((1, "left"), (-1, "right"))

POSE_DEFAULTS = {
    "x": 0.0, "y": 0.0, "z": 0.0, "heading": 0.0, "hip": 4.2, "hip_f": 0.0, "hip_s": 0.0, "lean": 0.0, "tilt": 0.0, "bend": 0.0, "twist": 0.0, "roll": 0.0,
    "squash": 1.0, "belly": 1.0, "shoulder": 0.0, "across": 0.0, "turn": 0.0, "headroll": 0.0, "head_f": 0.0, "head_s": 0.0, "head_u": 0.0,
    "brow_left": (.04, .08, .17), "brow_right": (.04, .08, .17), "opening": .86, "blink": 0.0, "size": 1.0, "pupil_size": 1.0, "eyelid_lower": .12, "eyelid_tilt": 4.0,
    "gaze": (0.0, 0.0), "gaze_enter": None, "cheek": 0.0, "blush": 0.0, "mouth": (0.0, 0.0), "smile": .5, "offset": 0.0, "width": 1.0, "ear": 0.0, "horn": 0.0,
    "arm_left": {}, "arm_right": {}, "leg_left": {}, "leg_right": {}, "scarf": 0.0, "scarf_place": 1.0, "scarf_flying": 0.0, "trousers": True, "apron": 0.0,
    "horn_even": 0.0, "mustache": 0.0, "mustache_flying": (0.0, 0.0, 0.0), "porridge": 0.0,
}
ARMS = {"target_v": (.25, 2.5, -5.5), "heading_g": (.14, -.02, -1), "handback_g": (.62, .78, 0), "elbow_g": (-1, .6, .1), "style": "relaxed", "rk": .12, "breadth": 0.0}
LEGS = {"target_g": (0.0, 1.95, 0.0), "angle": 0.0, "heading": 8.0, "tilt": 0.0, "finger": (0.0, 0.0, 0.0)}

PRESETS = {
    "cocky": {"brow_left": (.46, .1, .32), "brow_right": (.02, 0.0, .06), "opening": (.95, .72), "cheek": .75, "smile": .55, "width": .72, "ear": .8, "across": 13.0, "gaze": (0.0, -.25), "offset": .35},
    "stunned": {"brow_left": (.5, .1, .4), "brow_right": (.42, .1, .4), "opening": 1.0, "size": 1.13, "pupil_size": .58, "eyelid_lower": 0.0, "mouth": (.5, -1.0), "smile": 0.0, "width": .6, "headroll": -15.0, "ear": .3},
    "delighted": {"brow_left": (.3, .05, .42), "brow_right": (.3, .05, .42), "opening": .62, "eyelid_lower": .98, "mouth": (.72, .15), "smile": .95, "cheek": .3, "ear": .45, "across": 5.0},
    "sulky": {"brow_left": (.2, .5, .1), "brow_right": (.2, .5, .1), "opening": .7, "pupil_size": 1.12, "eyelid_tilt": 13.0, "eyelid_lower": .2, "gaze": (0.0, -.4), "smile": -.75, "width": .55, "ear": -.9, "across": -7.0, "horn": -8.0},
    "warm": {"brow_left": (.08, .14, .26), "brow_right": (.08, .14, .26), "opening": .78, "pupil_size": 1.16, "eyelid_lower": .46, "smile": .62, "blush": 1.0, "ear": 0.0, "headroll": -5.0},
}


def expression(item_name, k=1.0):
    """Parameter set for one expression: 'cocky' | 'alley' (startled) | 'yam' (delighted) | 'bag' (hurt) | 'hum' (warm); `k` is the strength.
    Blend two: `phase_mix(expression('bag'), expression('hum'), .4)`."""
    return phase_mix({}, PRESETS[item_name], k) if k < 1 else dict(PRESETS[item_name])


def _as_pair(v):
    return tuple(v) if isinstance(v, (tuple, list)) else (v, v)


def phase_mix(a, b, k):
    """Blends two pose sets (a missing key means its default). Hand targets in different coordinate systems still blend."""
    out = {}
    for q in {**a, **b}:
        u, v = a.get(q, POSE_DEFAULTS[q]), b.get(q, POSE_DEFAULTS[q])
        if q[:4] == "arm_":
            out[q] = u if u == v or k <= 0 else v if k >= 1 else {"_mix": (u, v, k)}
        elif q[:4] == "leg_":
            out[q] = _blend_legs(u, v, k)
        elif isinstance(u, bool) or u is None or v is None:
            out[q] = v if k >= .5 else u
        else:
            if isinstance(u, tuple) != isinstance(v, tuple):
                u, v = _as_pair(u), _as_pair(v)
            out[q] = blend(u, v, k)
    return out


def _blend_legs(u, v, k):
    if u == v or k <= 0:
        return u
    if k >= 1:
        return v
    if ("target" in u) != ("target" in v):
        return {"_mix": (u, v, k)}
    x, y = ({**LEGS, **q} for q in (u, v))
    return {q: blend(x[q], y[q], k) if q in x and q in y else x.get(q, y.get(q)) for q in {**x, **y}}


# ---------------------------------------------------------------- template poses (independent of where it stands)
def _both(item_name, d, **k):
    return {f"{item_name}_left": {**d, **k}, f"{item_name}_right": {**d, **k}}


def posture(item_name):
    """Template poses: 'standing' | 'sitting' | 'on_all_fours' | 'curled' | 'prone' (ear pressed to the ground, face to its right) | 'huddle' (in the rain, hugging knees)
    | 'squat' | 'point_chest' | 'offer_finger'."""
    seated = {"hip": 1.75, "hip_f": -1.2, "lean": -3.0, "bend": 9.0, **_both("leg", {"target_g": (3.5, 2.35, 0.0), "angle": -62.0, "heading": 16.0})}
    return {
        "standing": {},
        "sitting": {**seated, **_both("arm", {"palm_g": (2.6, 3.1, 2.75), "heading_g": (.85, -.25, -.4), "handback_g": (.3, .25, 1), "elbow_g": (-.6, 1, 0), "style": "relaxed"})},
        "on_all_fours": {
            "hip": 9.6, "hip_f": -5.6, "lean": 84.0, "bend": -8.0, "squash": 1.25, "belly": .8, "across": 4.0, "head_u": .3,
            **_both("leg", {"target_g": (-5.6, 2.1, 0.0), "heading": 6.0}),
            **_both("arm", {"target_g": (2.6, 2.7, .95), "heading_g": (1, .12, -.12), "handback_g": (.1, 0, 1), "elbow_g": (-1, .2, 0), "style": "splayed"}),
        },
        "curled": {
            "hip": 3.3, "hip_f": -4.4, "lean": 64.0, "bend": 40.0, "across": 14.0, "turn": -62.0, "headroll": 10.0, "opening": 0.0, "head_f": .9, "ear": -.4, "smile": .5,
            "leg_left": {"target_g": (-6.9, -2.6, .1), "angle": -78.0, "heading": -70.0}, "leg_right": {"target_g": (-4.0, 3.4, .1), "angle": -78.0, "heading": 80.0},
            "arm_right": {"target_g": (-1.7, 4.7, .85), "heading_g": (1, .12, 0), "handback_g": (0, 0, 1), "elbow_g": (-.6, 1, .1), "style": "splayed"},
            "arm_left": {"target_g": (5.2, 3.0, .85), "heading_g": (.9, -.4, 0), "handback_g": (0, 0, 1), "elbow_g": (-.2, 1, .1), "style": "splayed"},
        },
        "prone": {
            "hip": 3.5, "hip_f": -4.2, "lean": 82.0, "bend": 8.0, "turn": -78.0, "headroll": 74.0, "head_f": -.6, "opening": 0.0,
            **_both("leg", {"target_g": (-7.4, 2.0, 1.15), "angle": 78.0, "heading": 14.0}),
            **_both("arm", {"target_g": (-2.4, 4.9, .85), "heading_g": (-1, .15, 0), "handback_g": (0, 0, 1), "elbow_g": (-.6, 1, .1), "style": "splayed"}),
        },
        "huddle": {
            "hip": 1.75, "hip_f": -1.0, "lean": 4.0, "bend": 26.0, "squash": .95, "shoulder": .7, "across": -8.0, "ear": -1.0, "horn": -10.0,
            **_both("leg", {"target_g": (2.7, 1.35, 0.0), "angle": 0.0, "heading": 4.0, "knee_g": (.5, .1, 1)}),
            "arm_left": {"target_g": (5.3, 1.9, 3.9), "heading_g": (-.05, -1, -.2), "handback_g": (1, 0, .3), "elbow_g": (-.3, 1, -.3), "style": "relaxed"},
            "arm_right": {"target_g": (3.7, 2.3, 2.3), "heading_g": (.15, -1, .05), "handback_g": (1, .3, .1), "elbow_g": (-.3, 1, -.3), "style": "relaxed"},
        },
        "squat": {
            "hip": 2.5, "hip_f": -.9, "lean": 16.0, "bend": 12.0,
            **_both("leg", {"target_g": (.5, 2.3, 0.0), "heading": 22.0, "knee_g": (1, .75, .2)}),
            **_both("arm", {"target_g": (3.6, 2.5, 3.3), "heading_g": (.5, -.35, -.75), "handback_g": (.7, .3, .5), "elbow_g": (-.3, 1, .1), "style": "relaxed"}),
        },
        "point_chest": {"arm_right": {"finger_t": (2.95, .25, 4.6), "heading_t": (-.4, -1, -.05), "handback_t": (.8, -.3, .45), "elbow_g": (-.1, 1, -.35), "style": "pointing"}},
        "offer_finger": {"lean": 5.0, "arm_right": {"target_v": (4.7, .7, -2.3), "heading_g": (1, -.05, .12), "handback_g": (0, .5, .85), "elbow_g": (-.2, .8, -.6), "style": "pointing"}},
    }[item_name]


def mirror_pose(p):
    """Mirrors a pose set left ↔ right (correct only for body-relative hand and foot targets: `_g`, `_v`, `_t`). The tall horn stays on the left."""
    out = {}
    for q, v in p.items():
        if q.endswith(("_left", "_right")):
            out[q.rsplit("_", 1)[0] + ("_right" if q.endswith("_left") else "_left")] = v
        elif q in ("tilt", "twist", "roll", "turn", "headroll", "hip_s", "head_s", "offset"):
            out[q] = -v
        elif q == "gaze":
            out[q] = (-v[0], v[1])
        elif q in ("shoulder", "opening", "cheek", "ear", "horn") and isinstance(v, (tuple, list)):
            out[q] = (v[1], v[0])
        else:
            out[q] = v
    return out


def blink(t, deviation=0.0, period=3.1):
    """Regular blinking: 0..1 by the second."""
    u = (t + deviation) % period
    return math.sin(math.pi * u / .2) if u < .2 else 0.0


# ---------------------------------------------------------------- body
# each row: height from the hips, half width, front thickness, back thickness, center offset forward
BODY_PROFILE = (
    (-1.45, .05, .05, .05, 0), (-1.3, 1.5, 1.35, 1.25, 0), (-.65, 2.85, 2.65, 2.4, 0), (.5, 3.7, 3.5, 3.05, 0), (1.8, 4.0, 3.75, 3.25, 0), (3.3, 3.95, 3.35, 3.3, -.05),
    (4.9, 3.72, 2.6, 3.2, -.1), (6.3, 3.42, 1.9, 2.85, -.05), (7.5, 2.95, 1.3, 2.3, .1), (8.4, 2.05, .95, 1.4, .2), (8.7, .05, .05, .05, .3),
)
BODY_COLUMNS = [list(c) for c in zip(*BODY_PROFILE)]


class _Body:
    def __init__(self, p):
        a = math.radians(p["heading"])
        self.f, self.s, self.u = V((math.sin(a), -math.cos(a), 0)), V((math.cos(a), math.sin(a), 0)), V((0, 0, 1))
        self.angle = V((p["x"], p["y"], p["z"]))
        self.X0 = Matrix((self.f, self.s, self.u)).transposed()
        self.hip = self.G((p["hip_f"], p["hip_s"], p["hip"]))
        self.g, self.w, self.belly, self.shoulder = p["squash"], 1 / math.sqrt(max(.4, p["squash"])), p["belly"], _as_pair(p["shoulder"])
        self.apron = p["apron"]
        g0 = self.rotate(p["lean"], p["roll"], p["tilt"])
        # spine: step by step, bending and twisting along the way
        self.notches, c, X = [], self.hip.copy(), self.X0 @ g0
        self.notches.append((c.copy(), X))
        for i in range(36):
            k = (i + .5) / 36
            X = self.X0 @ g0 @ self.rotate(p["bend"] * smooth_step(k), p["twist"] * smooth_step(k), 0)
            c = c + X @ V((0, 0, .25 * self.g))
            self.notches.append((c.copy(), X))

    @staticmethod
    def rotate(lean=0.0, turn=0.0, tilt=0.0):
        """In the (front, left, up) frame: tilt left, pitch forward, then rotate about its own vertical axis."""
        q = Quaternion((1, 0, 0), math.radians(-tilt)) @ Quaternion((0, 1, 0), math.radians(lean)) @ Quaternion((0, 0, 1), math.radians(turn))
        return q.to_matrix()

    def G(self, p, h=1):
        return self.angle + self.f * p[0] + self.s * h * p[1] + self.u * p[2]

    def spine_at(self, u):
        k = clamp(u / .25, 0, 35.999)
        i = int(k)
        (a, X), (b, Y) = self.notches[i], self.notches[i + 1]
        return a.lerp(b, k - i), X.lerp(Y, k - i), min(0.0, u) + max(0.0, u - 9)

    def T(self, f, s, u):
        c, X, spare = self.spine_at(u)
        return c + X @ V((f * self.w, s * self.w, spare * self.g))

    def skin(self, v, a, puff=0.0):
        """Point on the body skin: v 0 bottom .. 1 top, a angle around the body (0 mid-belly, 90 left flank). `puff`: standing out from the skin."""
        u, rw, rf, rb, c = (cr(q, v) for q in BODY_COLUMNS)
        k = 1 + (self.belly - 1) * math.exp(-(((u - 1.8) / 2.6) ** 2))
        ca, sa = math.cos(a), math.sin(a)
        f, s = c + (rf if ca > 0 else rb) * k * ca, rw * (1 + (k - 1) * .7) * sa
        sun = self.shoulder[0 if s > 0 else 1]
        o = math.exp(-(((u - 6.0) / 1.7) ** 2)) * min(1, abs(s) / 2.4) ** 2
        u, s = u + sun * o * .8, s * (1 + .05 * sun * o)
        # hollow on the left shoulder: where the farmer will later sit snugly
        hollow = math.exp(-(((s - 2.35) / 1.0) ** 2) - ((f + .3) / 1.7) ** 2 - ((u - 6.7) / 1.5) ** 2)
        u, s = u - .75 * hollow, s - .45 * hollow
        if puff:
            n = V((ca / max(.3, rf), sa / max(.3, rw), 0)).normalized()
            f, s = f + n.x * puff, s + n.y * puff
        return self.T(f, s, u)

    def draw(self, trousers):
        n, m = 72, 46
        vs = [i / m for i in range(m + 1)]
        build_mesh("q trunk", [self.skin(v, 2 * math.pi * j / n) for v in vs for j in range(n)], _tube_faces(m, n), cel(*SKIN))
        # paler belly: an oval patch lying close to the skin
        d = [self.skin(.34, 0, .03)]
        for i in range(1, 13):
            for j in range(56):
                b = 2 * math.pi * j / 56
                d.append(self.skin(.345 + .215 * i / 12 * math.sin(b), .92 * i / 12 * math.cos(b), .03))
        build_mesh("q belly", d, [(0, 1 + j, 1 + (j + 1) % 56) for j in range(56)] + [(1 + i * 56 + j, 1 + (i + 1) * 56 + j, 1 + (i + 1) * 56 + (j + 1) % 56, 1 + i * 56 + (j + 1) % 56) for i in range(11) for j in range(56)], cel(*BELLY), 0)
        tube("q navel", [self.skin(.335 - .012 * math.sin(math.pi * k / 6), -.07 + .14 * k / 6, .05) for k in range(7)], [.03, .07, .08, .08, .08, .07, .03], cel(BLACK), 0, n=8, step_size=12)
        for k, (v, r) in enumerate(((.8, .5), (.7, .62), (.58, .66), (.46, .6), (.35, .48))):  # five low back spikes, blunt tips
            a, b = self.skin(v, math.pi, -.25), self.skin(v, math.pi, .75)
            e = (self.skin(v + .02, math.pi) - self.skin(v - .02, math.pi)).normalized()
            tube(f"q spike{k}", [a, a.lerp(b, .55) + e * .05, b + e * .22], [r, r * .72, r * .3], cel(*IVORY), n=18, step_size=10)
        if trousers:
            m2 = 16
            v1 = lambda a: .335 - .062 * max(0, math.cos(a)) ** 2 + .012 * max(0, -math.cos(a))
            d = [self.skin(v1(2 * math.pi * j / n) * i / m2, 2 * math.pi * j / n, .1) for i in range(m2 + 1) for j in range(n)]
            build_mesh("q trousers", d, _tube_faces(m2, n), cel(*TROUSERS))
            tube("q back trousers", [self.skin(v1(2 * math.pi * j / 32), 2 * math.pi * j / 32, .12) for j in range(33)], [.13] * 33, cel("#8C6B45", "#69502F"), .06, n=10, step_size=96, rounded=False)
        if self.apron > .5:
            self._draw_apron()

    def _draw_apron(self):
        """Ivory cloth kitchen apron: one piece hugging the belly, rounded bottom edge, neck strap and waist string."""
        cloth_, thick = cel("#F6EEDC", "#D3C3A6"), cel("#2F6FA6", "#21517D")
        N, M = 24, 20

        def P(x, y, puff=0.0):  # x −1..1 across, y 0 bottom edge .. 1 top edge
            breadth = blend(.86, .5, smooth_step((y - .35) / .55)) * (1 - .28 * max(0, 1 - y / .22) ** 2)
            return self.skin(.2 + .43 * y, breadth * x, .17 + .1 * (1 - y) + .03 * math.sin(6 * x) * max(0, 1 - y * 1.6) + puff)

        build_mesh("q apron", [P(-1 + 2 * i / N, j / M) for j in range(M + 1) for i in range(N + 1)], [(j * (N + 1) + i, j * (N + 1) + i + 1, (j + 1) * (N + 1) + i + 1, (j + 1) * (N + 1) + i) for j in range(M) for i in range(N)], cloth_, .09)
        tube("q apron outline", [P(-1 + i / 8, 0, .03) for i in range(17)], [.07] * 17, thick, .03, n=8, step_size=48)
        tube("q apron edge", [P(-1 + i / 6, 1, .02) for i in range(13)], [.09] * 13, thick, .04, n=8, step_size=36)
        bag = [P(-.42, .5, .03), P(-.4, .3, .03), P(-.3, .24, .03), P(.3, .24, .03), P(.4, .3, .03), P(.42, .5, .03), P(-.42, .5, .03)]
        tube("q apron pocket", bag, [.035] * 7, cel("#8C6B45"), 0, n=8, step_size=60)
        tube("q apron back", [self.skin(.2 + .43 * .4, 2 * math.pi * k / 32, .16 if .8 < 2 * math.pi * k / 32 < 5.48 else .1) for k in range(33)], [.1] * 33, thick, .04, n=8, step_size=96, rounded=False)
        for h in (-1, 1):
            tube(f"q apron neck{h}", [P(h * .96, .97, .02), self.skin(.74, h * .5, .12), self.skin(.84, h * .72, .12), self.skin(.92, h * 1.2, .1)], [.1] * 4, thick, .04, n=8, step_size=20)


def _tube_faces(m, n):
    return [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(m) for j in range(n)]


# ---------------------------------------------------------------- hands: frame (h: toward the fingertips, b: toward the thumb, n: back)
#          root h, root b, length, radius
FINGERS = ((1.42, 1.08, 2.2, .45), (1.58, .3, 2.15, .42), (1.48, -.45, 1.95, .4), (1.2, -1.12, 1.55, .36))  # index, middle, ring, little
THUMB = (.42, .92, 1.75, .5)


def _finger_set(kind, rk):
    """Cumulative bend angles of the four segments for four fingers, the spread, and the three segment directions of the thumb (h, b, palm); the next two
    numbers (if present) are the length factors of the index finger and the thumb."""
    if not isinstance(kind, str):
        return _blend_fingers(_finger_set(kind[0], rk), _finger_set(kind[1], rk), kind[2])

    def loop(L, r):  # curled around an axis of radius rk
        q = math.degrees(L / 4 / max(.42, rk + r))
        return [q * (.5 + i) for i in range(4)]

    grip = [loop(x[2], x[3]) for x in FINGERS]
    breadth0, thumb_fist = (3, 1, -1, -3), ((.72, .1, .75), (.45, -.62, .75), (.1, -1, .15))
    if kind == "grab":
        return grip, breadth0, thumb_fist
    if kind == "post":
        closed_curl = [58, 125, 185, 225]
        return [[0, 0, 0, 0, 0, 26], closed_curl, closed_curl, closed_curl], (0, 1, -1, -3), ((-.15, .45, 1), (-.1, .35, 1), (.35, .2, 1)), 1.5, 1.0
    if kind == "pinch":
        h, _, n = _pinch_center(rk)
        g, d1 = _finger_arc((FINGERS[0][0], -.12), (h + rk + FINGERS[0][3] * .85, n), FINGERS[0][2], 4, 1)
        c, d2 = _finger_arc((THUMB[0], -.15), (h - rk - THUMB[3] * .8, n), THUMB[2], 3, -1)
        return [g, [10, 24, 36, 46], [2, 12, 22, 30], [-10, -2, 6, 14]], (0, -5, -11, -20), tuple((math.cos(math.radians(q)), .03, math.sin(math.radians(q))) for q in c), d1, d2
    if kind == "pointing":
        return [[0, 0, 0, 0], *grip[1:]], (0, 1, -1, -3), ((.6, -.05, .8), (.3, -.75, .6), (.05, -1, .1))
    if kind == "splayed":
        return [[2, 4, 6, 8]] * 4, (17, 5, -7, -20), ((.55, .85, .1), (.6, .8, .1), (.7, .7, .1))
    if kind == "hug":
        return [[14, 30, 46, 60]] * 4 if rk <= .12 else [loop(x[2] * .9, x[3]) for x in FINGERS], (7, 2, -3, -8), ((.5, .7, .5), (.6, .4, .7), (.6, .1, .8))
    # hanging loose
    return [[12, 28, 44, 56], [15, 33, 50, 62], [18, 38, 56, 68], [20, 42, 60, 72]], (6, 2, -2, -7), ((.7, .55, .4), (.85, .25, .45), (.9, 0, .4))


def _pinch_center(rk):
    """Center of the object pinched between thumb and index, in the hand's (h, b, n) frame."""
    return 1.92 - .16 * min(1, rk), 1.0, -1.5 - .3 * min(1, rk)


def _finger_arc(a, b, L, n, side_sign):
    """Finger curving evenly from root `a` to tip `b` in the (h, n) plane: the bend angles, and a length factor if it cannot reach.
    `side_sign`: 1 bulges toward the fingertips, −1 toward the wrist."""
    x, y = b[0] - a[0], a[1] - b[1]
    d = math.hypot(x, y)
    k = max(1.0, d / L * 1.03)
    low, hi = 0.0, 2.6
    for _ in range(24):
        m = (low + hi) / 2
        low, hi = (m, hi) if math.sin(m) / m > d / (L * k) else (low, m)
    g, q = math.degrees(math.atan2(y, x)), math.degrees(low) * side_sign
    return [g + q * (2 * (i + .5) / n - 1) for i in range(n)], k


def _blend_fingers(a, b, k):
    """Blends two finger sets; when the index has more segments ("post"), the other fingers are subdivided to the same segment count."""
    def subdivide(m, n):
        return m if len(m) == n else [cr(m, i / (n - 1)) for i in range(n)]

    curl = [[blend(u, v, k) for u, v in zip(subdivide(m, max(len(m), len(w))), subdivide(w, max(len(m), len(w))))] for m, w in zip(a[0], b[0])]
    length = [blend(u, v, k) for u, v in zip((*a[3:], 1.0, 1.0)[:2], (*b[3:], 1.0, 1.0)[:2])]
    return curl, [blend(u, v, k) for u, v in zip(a[1], b[1])], [blend(u, v, k) for u, v in zip(a[2], b[2])], *length


def _place_hand(B, h, item_name, d, shoulder):
    """Solves one hand: returns (wrist, hand M, finger set, rk, elbow)."""
    if "_mix" in d:
        a, b, k = d["_mix"]
        (p, M, g, r, e), (q, W, g2, r2, e2) = _place_hand(B, h, item_name, a, shoulder), _place_hand(B, h, item_name, b, shoulder)
        L = Matrix.Diagonal((1, -h, 1))  # the left hand is a mirrored frame: remove the mirror before quaternion blending
        x = (M @ L).to_quaternion().slerp((W @ L).to_quaternion(), k).to_matrix() @ L
        p = p.lerp(q, k) + (B.s * h * .28 + B.f * .2) * (p - q).length * math.sin(math.pi * clamp(k))  # go around the outside, not through the belly
        pole = (e - shoulder).normalized().lerp((e2 - shoulder).normalized(), k)
        return p, x, _blend_fingers(g, g2, k), r + (r2 - r) * k, elbow(shoulder, p, L1, L2, pole)
    given_targets = [q for q in d if q.split("_")[0] in ("target", "finger", "axis", "palm", "pinch")]
    d = {**{k: v for k, v in ARMS.items() if not (given_targets and k == "target_v")}, **d}
    goal = (given_targets or ["target_v"])[0]
    kind_name, _, frame_id = goal.partition("_")
    p = d[goal]
    D = {"": lambda: V(p), "g": lambda: B.G(p, h), "v": lambda: shoulder + B.f * p[0] + B.s * h * p[1] + B.u * p[2], "t": lambda: B.T(p[0], h * p[1], p[2])}[frame_id]()
    XN = B.spine_at(5.5)[1]

    def heading(item_name_):
        for q, X, k in ((item_name_, None, 1), (item_name_ + "_t", XN, h), (item_name_ + "_g", B.X0, h)):  # if given explicitly it beats the `_g` default
            if q in d:
                v = d[q]
                return V(v) if X is None else X @ V((v[0], k * v[1], v[2]))
        return None

    pole, H, handback = heading("elbow"), heading("heading"), heading("handback")
    finger_pose, rk = _finger_set(d["style"], d["rk"]), d["rk"]
    finger_pose = (finger_pose[0], [x + d["breadth"] * (1.5 - i) for i, x in enumerate(finger_pose[1])], *finger_pose[2:])
    H = H.normalized()
    n = (handback - H * handback.dot(H)).normalized()
    b = H.cross(n) * h
    M = Matrix((H, b, n)).transposed()
    deviation = {"target": V((0, 0, 0)), "finger": _fingertip(finger_pose, 0), "axis": V((1.42, 0, -.12 - FINGERS[1][3] - rk)), "palm": V((1.0, 0, -.55)), "pinch": V(_pinch_center(rk))}[kind_name]
    wrist = D - M @ deviation
    if "yard" in d:
        low_part = min((wrist + M @ q).z - FINGERS[k][3] for k in range(4) for q in _finger_path(finger_pose, k))
        wrist = wrist + V((0, 0, max(0.0, d["yard"] + .05 - min(low_part, wrist.z - .8))))
    return wrist, M, finger_pose, rk, elbow(shoulder, wrist, L1, L2, pole)


def _finger_path(finger_pose, k):
    gh, gb, L, _r = FINGERS[k]
    a, P = math.radians(finger_pose[1][k]), [V((gh, gb, -.12))]
    if k == 0 and len(finger_pose) > 3:
        L *= finger_pose[3]
    for q in finger_pose[0][k]:
        q = math.radians(q)
        P.append(P[-1] + V((math.cos(q) * math.cos(a), math.cos(q) * math.sin(a), -math.sin(q))) * L / len(finger_pose[0][k]))
    return P


def _fingertip(finger_pose, k):
    P = _finger_path(finger_pose, k)
    return P[-1] + (P[-1] - P[-2]).normalized() * FINGERS[k][3] * .9


def _nail(item_name, P, M0, r, up_, thick=.62):
    """Blunt ivory nail set on the fingertip; `up_` the direction of the nail face."""
    t = (P[-1] - P[-2]).normalized()
    n = (up_ - t * up_.dot(t)).normalized()
    c = P[-1] + t * r * .42 + n * r * .42
    ellipsoid(item_name, c, (r * .78, r * thick, r * .5), cel(*IVORY), Matrix((t, t.cross(n), n)).transposed(), .05, 16)


def _rounded_path(a, e, b, n, R=1.45):
    """Path a → e → b split evenly into `n` intervals, the corner at e rounded with a true circular arc: the arm tube never bends more sharply than
    its own thickness (no more ink spikes at the elbow)."""
    u, v, leaf, lb = (a - e).normalized(), (b - e).normalized(), (a - e).length, (b - e).length
    half = u.angle(v, math.pi) / 2
    if half > 1.53:
        half, T, arc = math.pi / 2, 0.0, 0.0
    else:
        T = min(R / math.tan(half), .92 * min(leaf, lb))
        R = T * math.tan(half)
        arc = R * (math.pi - 2 * half)
        center = e + (u + v).normalized() * R / math.sin(half)
        x = (e + u * T - center).normalized()
        y = -u
    L, P = leaf + lb - 2 * T + arc, []
    for i in range(n + 1):
        s = L * i / n
        if s <= leaf - T:
            P.append(a - u * s)
        elif s < leaf - T + arc:
            g = (s - leaf + T) / R
            P.append(center + (x * math.cos(g) + y * math.sin(g)) * R)
        else:
            P.append(b - v * (L - s))
    return P


def _draw_arm(h, shoulder, solution):
    p, M, finger_pose, _rk, e = solution
    t = f"q {'t' if h > 0 else 'p'} "
    m = cel(*SKIN)
    g = lambda v: p + M @ v
    C = _rounded_path(shoulder, e, p + (p - e).normalized() * .1, 48)  # the tube end is a spherical cap sitting inside the palm, sealed however the wrist bends
    tube(t + "arm", C, [cr((1.1, 1.1, 1.06, 1.0, .95, .9, .83), i / 48) for i in range(49)], m, step_size=48)
    ellipsoid(t + "inner", g(V((.95, 0, -.02))), (1.14, 1.46, .68), m, M, .1, 32)
    for k in range(4):
        P, r = [g(v) for v in _finger_path(finger_pose, k)], FINGERS[k][3]
        tube(f"{t}finger{k}", P, [r * 1.02, r * 1.04, r, r * .98, r * .9], m, n=18, step_size=14, outline=.085)
        a = math.radians(finger_pose[0][k][-1])
        if len(finger_pose[0][k]) == 6:
            _post_nail(t, P, M, r, M @ V((math.sin(a), 0, math.cos(a))))
            continue
        _nail(f"{t}nail{k}", P, M, r, M @ V((math.sin(a), 0, math.cos(a))))
    P, L, r = [V((THUMB[0], THUMB[1], -.15))], THUMB[2] * (finger_pose[4] if len(finger_pose) > 4 else 1), THUMB[3]
    for v in finger_pose[2]:
        P.append(P[-1] + V((v[0], v[1], -v[2])).normalized() * L / 3)
    P = [g(v) for v in P]
    tube(f"{t}finger4", P, [r * 1.15, r * 1.08, r, r * .92], m, n=18, step_size=14, outline=.085)
    _nail(f"{t}nail4", P, M, r, M @ V((.3, .75, .5)))


def _post_nail(t, P, M, r, up_):
    """The post finger's nail turns toward the camera and is larger, plus two creases at the middle joint: without them the finger reads as a stick."""
    _nail(t + "nail0", P, M, r * 1.12, up_ * .35 + V((-.1, -1, .1)), .8)
    x = (P[2] - P[0]).normalized()
    w = (V((0, -1, 0)) + x * x.y).normalized()
    e = x.cross(w)
    for i, a in enumerate((.32, .5)):
        c = P[2] + x * a
        tube(f"{t}fold{i}", [c + (w * math.cos(g) + e * math.sin(g)) * r * 1.03 for g in (-.6, -.3, 0, .3, .6)], [.01, .035, .045, .035, .01], cel("#7F2D1E"), 0, n=8, step_size=12)


def pinch_hold(side_dir, p, r=1.1, heading=None, elbow=(-.3, 1, -.5), up_=(0, 0, 1)):
    """Locks a hand so two fingers (thumb, index) hold an object centered at `p`, radius `r`, mouth facing along `up_` (bowl, radish, spoon).
    `side_dir`: "left" | "right"; `heading`: the direction the fingers reach (world). Put the object at anchor `N[side_dir]["clamp"]`. The palm turns toward the camera,
    showing the whole object, when the right hand points to frame left (default) and the left hand points to frame right; pointing the other way the back
    of the hand covers the object (suits a spoon handle raised to the mouth)."""
    U = V(up_).normalized()
    H = V(heading or ((1 if side_dir == "left" else -1), -.15, 0))
    H = (H - U * H.dot(U)).normalized()
    return {"pinch": tuple(p), "heading": tuple(H), "handback": tuple(U.cross(H) * (1 if side_dir == "left" else -1)), "elbow_g": elbow, "style": "pinch", "rk": r}


def hug_object(center, r, heading=0.0, angle=62.0, height=0.0, slant=.35, support=0.0):
    """{arm_left, arm_right} encircling an upright round object, center `center` (world), radius `r`; `heading` is the way the ogre faces. `angle`: where the hands
    press around the object (0 the front face away from the belly, 90 the two sides). `height`: shift up. `slant`: fingers angled down.
    `support` 0..1: palms turned up supporting the bottom (heavy jar)."""
    a, z = math.radians(heading), V((0, 0, 1))
    f, s, g = V((math.sin(a), -math.cos(a), 0)), V((math.cos(a), math.sin(a), 0)), math.radians(angle)
    out = {}
    for h, item_name in BOTH_SIDES:
        n = f * math.cos(g) + s * h * math.sin(g)
        out["arm_" + item_name] = {"palm": tuple(V(center) + n * r + z * height), "heading": tuple(f * math.sin(g) - s * h * math.cos(g) - z * slant), "handback": tuple(n * (1 - .8 * support) - z * support),
                            "elbow_g": (-.35, 1, -.15), "style": "hug", "rk": max(.5, r)}
    return out


# ---------------------------------------------------------------- legs
def _place_foot(B, h, d):
    """(point-on-foot function, foot matrix, key set)"""
    if "_mix" in d:  # targets in different systems: convert both to world then blend
        a, b, k = d["_mix"]
        a, b = ({**LEGS, **q, "target": tuple(V(q["target"]) if "target" in q else B.G({**LEGS, **q}["target_g"], h))} for q in (a, b))
        d = _blend_legs(a, b, k)
    d = {**LEGS, **d}
    c = V(d["target"]) if "target" in d else B.G(d["target_g"], h)
    a = math.radians(d["angle"])
    Q = Quaternion((0, 0, 1), math.radians(h * d["heading"])) @ Quaternion((0, 1, 0), a) @ Quaternion((1, 0, 0), math.radians(-h * d["tilt"]))
    X = B.X0 @ Q.to_matrix()
    f = 1.35 if a > 0 else -.95  # pivot: ball of the foot or heel
    Y = B.X0 @ Quaternion((0, 0, 1), math.radians(h * d["heading"])).to_matrix()
    pivot = c + Y @ V((f, 0, 0))
    if "knee" in d:
        g = V(d["knee"])
    elif "knee_g" in d:
        g = B.X0 @ V((d["knee_g"][0], h * d["knee_g"][1], d["knee_g"][2]))
    else:
        g = Y @ V((1, 0, 0)) + B.u * max(0.0, -math.sin(a)) * 1.2
    return lambda p: pivot + X @ V((p[0] - f, h * p[1], p[2])), X, d, g


def _draw_leg(B, h, d, trousers):
    G, X, d, pole = _place_foot(B, h, d)
    t, m = f"q {'t' if h > 0 else 'p'} ", cel(*SKIN)
    socket, ch = B.T(0, h * 1.9, .1), G((-.1, 0, 1.0))
    k = elbow(socket, ch, C1, C2, pole)
    tube(t + "leg", [socket.lerp(k, .5 if trousers else 0), socket.lerp(k, .75 if trousers else .55), k.lerp(socket, .1).lerp(ch, .06), k.lerp(ch, .5), ch], [1.45, 1.4, 1.27, 1.22, 1.18], m, step_size=48)
    n, D = 32, []
    for i in range(17):  # foot: oval with a flat sole, widening toward the toes
        a = math.pi * i / 16
        for j in range(n):
            b = 2 * math.pi * j / n
            f, s, u = math.sin(a) * math.cos(b), math.sin(a) * math.sin(b), math.cos(a)
            D.append(G((.35 + 1.6 * f, (1.42 + .22 * f) * s, max(.1, .55 + 1.02 * u * (1 - .22 * f)))))
    build_mesh(t + "table", D, _tube_faces(16, n), m)
    for i, (f0, s0, r, L) in enumerate(((1.1, -.82, .74, .85), (1.2, .54, .56, .82), (.9, 1.45, .5, .72))):  # big (inner side), middle, little
        a = math.radians(d["finger"][i])
        P = [G((f0 + L * q * math.cos(a), s0 + .1 * (s0 > 0) * q, r * .93 + .1 + L * q * math.sin(a))) for q in (0, .5, 1)]
        tube(f"{t}cn{i}", P, [r, r * 1.02, r * .97], m, n=24, step_size=10)
        _nail(f"{t}cm{i}", P, X, r * .92, X @ V((-.1 - math.sin(a), 0, 1)), .7)
    if trousers:
        q = lambda x: socket.lerp(k, x) if x <= 1 else k.lerp(ch, x - 1)
        ellipsoid(t + "thigh trousers", socket, (1.52,) * 3, cel(*TROUSERS))
        tube(t + "tube trousers", [q(.1), q(.4), q(.72), q(1.02)], [1.5, 1.58, 1.62, 1.66], cel(*TROUSERS), n=32, step_size=20, rounded=False)
    return k, ch


# ---------------------------------------------------------------- head
def _head_radius(gape, cheeks):
    """Head radius by direction (front, left, up): round skull, wide jaw, slightly jutting muzzle; opening the mouth drops the jaw, puffing the cheeks
    bulges both sides."""
    ca, sa, cb, sb = math.cos(1.0), math.sin(1.0), math.cos(-.3), math.sin(-.3)

    def r(d):
        x = smooth_step(.5 - d.z * .9)
        a, b, c = 2.1, 2.12 + .2 * x, 2.1 if d.z > 0 else 2.02 + .85 * gape * min(1, -d.z * 1.6)
        q = 1 / math.sqrt((d.x / a) ** 2 + (d.y / b) ** 2 + (d.z / c) ** 2)
        q += .34 * math.exp(-((d.y / .52) ** 2) - ((d.z + .47) / .36) ** 2) * max(0, d.x)
        for h, m in ((1, cheeks[0]), (-1, cheeks[1])):
            if m > .01:
                g = V((ca * cb, h * sa * cb, sb))
                q += .62 * m * math.exp(-((d - g).length / .42) ** 2)
        return q

    return r


def _draw_head(B, p, out, brow=None):
    X = B.X0 @ Quaternion((0, 0, 1), math.radians(p["turn"])).to_matrix() @ B.rotate(-p["across"], 0, p["headroll"])
    C = B.T(1.75, 0, 8.72) + B.spine_at(8.6)[1] @ V((p["head_f"], p["head_s"], p["head_u"]))
    Q = lambda f, s, u: C + X @ V((f, s, u))
    gape, breadth = p["mouth"]
    gape, cheeks = clamp(gape), _as_pair(p["cheek"])
    R = _head_radius(gape, cheeks)
    m, black = cel(*SKIN), cel(BLACK)
    n, k = 56, 32
    D = []
    for i in range(k + 1):
        a = math.pi * i / k
        for j in range(n):
            b = 2 * math.pi * j / n
            d = V((math.sin(a) * math.cos(b), math.sin(a) * math.sin(b), math.cos(a)))
            D.append(C + X @ (d * R(d)))
    build_mesh("q head", D, _tube_faces(k, n), m)

    def fore(s, u):
        """Front surface of the head skin at (left, height)."""
        a, b = 0.0, 3.2
        for _ in range(16):
            c = (a + b) / 2
            v = V((c, s, u))
            a, b = (c, b) if v.length < R(v.normalized()) else (a, c)
        return a

    windup = lambda s, u, puff=.03: Q(fore(s, u) + puff, s, u)
    # eyes
    opening, size = _as_pair(p["opening"]), p["size"]
    re, center = .9 * size, lambda h: V((1.42, h * .92, .42 + .12 * (size - 1)))
    for (h, item_name), opened_ in zip(BOTH_SIDES, opening):
        t, c0 = f"q {item_name[0]} ", center(h)
        c, W = C + X @ c0, X @ Matrix.Diagonal((1, 1, 1.1))
        ellipsoid(t + "eye", c, (re,) * 3, cel(WHITE, "#E6D6B8"), W, .085, 36)
        if p["gaze_enter"] is not None:
            v = X.transposed() @ (V(p["gaze_enter"]) - c)
            g, d_ = math.atan2(v.y, max(.05, v.x)), math.atan2(v.z, max(.05, math.hypot(v.x, v.y)))
        else:
            g, d_ = p["gaze"][0] * .62, p["gaze"][1] * .6
        g, d_ = clamp(g, -.66, .66) - h * .1, clamp(d_, -.42, .6)
        rn = .44 * p["pupil_size"] / size ** .5
        # the pupil must stay within the visible part of the eye: not burrowing into the bridge of the nose, not hiding on the side away from the camera
        if p["gaze_enter"] is not None:
            g = h * max(h * g, rn - .86)
            if brow is not None:
                m_ = (X.transposed() @ (brow - c)).normalized()
                z = V((math.cos(d_) * math.cos(g), math.cos(d_) * math.sin(g), math.sin(d_)))
                q, far = z.angle(m_), 1.2 - rn * .75
                if far < q < 2.2:
                    z = z.slerp(m_, (q - far) / q)
                    g, d_ = math.atan2(z.y, z.x), math.asin(clamp(z.z, -.9, .9))

        def disc_patch(item_name_, g, d_, r, swatch, puff, c=c, W=W):
            z = V((math.cos(d_) * math.cos(g), math.cos(d_) * math.sin(g), math.sin(d_)))
            a = V((-math.sin(g), math.cos(g), 0))
            b = z.cross(a)
            ds = [c + W @ ((z * math.cos(r * i / 5) + (a * math.cos(j * math.pi / 16) + b * math.sin(j * math.pi / 16)) * math.sin(r * i / 5)) * re * puff) for i in range(6) for j in range(32)]
            build_mesh(item_name_, ds, _tube_faces(5, 32), cel(swatch), 0)

        disc_patch(t + "pupil", g, d_, rn, BLACK, 1.03)
        disc_patch(t + "bright", g + rn * .36, d_ + rn * .42, rn * .34, "#FFFFFF", 1.045)
        ng = Quaternion((1, 0, 0), math.radians(h * -p["eyelid_tilt"])).to_matrix()
        lower_lid_deg = -64 + 88 * p["eyelid_lower"]
        lower_lid_deg += (max(lower_lid_deg, -36) - lower_lid_deg) * (1 - clamp(opened_) * (1 - p["blink"])) ** 2
        upper_lid_deg = max(-36 + 96 * clamp(opened_) * (1 - p["blink"]), lower_lid_deg - 8)
        for item_name_, e, lid_sign, puff in (("lid", upper_lid_deg, 1, 1.075), ("lash lower", lower_lid_deg, -1, 1.055)):
            a = math.radians(e + 90 * lid_sign)
            pole = V((math.cos(a), 0, math.sin(a)))
            Z = W @ ng @ Matrix((V((0, 1, 0)).cross(pole), V((0, 1, 0)), pole)).transposed()
            ellipsoid(t + item_name_, c, (re * puff,) * 3, m, Z, .06, 36, .5)
            tube(t + item_name_ + " bank", [c + Z @ V((re * puff * math.cos(q), re * puff * math.sin(q), 0)) for q in [1.05 * (j / 10 - 1) for j in range(21)]], [.042 if lid_sign > 0 else .026] * 21, black, 0, n=8, step_size=40, rounded=False)
        # brows: separate pieces, by default horizontal and slightly curved
        height, ngh, bend = p["brow_" + item_name]
        ngh = max(-.15, ngh)
        P = []
        for i in range(7):
            x = -1 + i / 3  # −1 inner end
            s, u = h * (.98 + .62 * x), .42 + re * 1.1 + .16 + height + bend * (.5 - x * x) - ngh * x * .85
            e = re * 1.16
            q = e * e - (s - c0.y) ** 2 - ((u - c0.z) / 1.1) ** 2
            f = max(fore(s, min(u, 1.45)) - .4 * max(0, u - 1.45), c0.x + math.sqrt(q) if q > 0 else 0) + .06
            P.append(Q(f, s, u))
        tube(t + "brow", P, [.13, .185, .2, .2, .185, .15, .09], black, 0, n=14, step_size=24)
        out[item_name]["expression"] = Q(c0.x + re, c0.y, c0.z)
        # blush: orange patch close to the skin
        if p["blush"] > .03:
            r = .5 * min(1, p["blush"])
            ds = [windup(h * 1.6 + r * i / 4 * math.cos(j * math.pi / 12), -.72 + r * .66 * i / 4 * math.sin(j * math.pi / 12), .05) for i in range(5) for j in range(24)]
            build_mesh(t + "blush", ds, _tube_faces(4, 24), cel("#F08A4B"), 0)
    # nose: flat garlic bulb, two small nostrils
    fm = fore(0, -.52)
    ellipsoid("q nose", Q(fm + .08, 0, -.52), (.46, .84, .45), cel("#AE432E", "#7F2D1E"), X, .085, 28)
    for h in (-1, 1):
        ellipsoid(f"q hole nose{h}", Q(fm + .34, h * .36, -.72), (.12, .13, .07), black, X, 0, 14)
    out["snout"] = Q(fm + .54, 0, -.52)
    _draw_mouth(p, gape, breadth, windup, out)
    if p["mustache"] > .02:
        _draw_mustache(p, lambda s, u, f: Q(fore(clamp(s, -1.5, 1.5), max(-1.5, u)) + f, s, u), X)
    if p["porridge"] > .02:
        _draw_porridge(p["porridge"], windup)
    # ears: soft leaves, drooping or perked about the base
    for (h, item_name), q in zip(BOTH_SIDES, _as_pair(p["ear"])):
        a, w = Q(-.35, h * 1.95, .35), math.radians(8 + 48 * q if q > 0 else 8 + 62 * q)
        e = X @ V((-.22, h * math.cos(w), math.sin(w)))
        g = X @ V((-.1, -h * math.sin(w), math.cos(w)))  # upper edge of the ear
        droop = (X @ V((0, 0, -1)) * .35 if q < 0 else g * .12) * abs(q)
        P = [a, a + e * .75 + g * .06, a + e * 1.5 + droop * .5, a + e * 2.15 + droop]
        tube(f"q ear{h}", P, [.5, .7, .52, .1], m, side_dir=g, flatten=[.5, .36, .34, .5], n=22, step_size=18)
        o = X @ V((.16, 0, 0))
        tube(f"q inner ear{h}", [a + e * .55 + o * 1.35, a + e * .95 + o * 1.3 + droop * .2, a + e * 1.62 + o * .75 + droop * .6], [.2, .34, .08], cel(*BELLY), 0, side_dir=g, flatten=[.3, .3, .3], n=14, step_size=12)
        out[item_name]["ear"] = P[-1]
    # horns: left stands tall, right flops; stiff, rotating only at the root
    for (h, item_name), q in zip(BOTH_SIDES, _as_pair(p["horn"])):
        if h > 0:
            P = [(-.1, 1.3, 1.3), (0, 1.85, 2.0), (0, 2.45, 2.75), (0, 2.6, 3.75), (.1, 2.2, 5.06)]
        else:
            P = [(-.1, 1.3, 1.25), (0, 2.0, 1.75), (0, 2.95, 2.05), (0, 3.75, 2.75), (.1, 3.95, 4.05)]
            P = [blend(u, v, smooth_step(p["horn_even"])) for u, v in zip(P, [(-.1, 1.3, 1.3), (0, 1.85, 2.0), (0, 2.45, 2.75), (0, 2.6, 3.75), (.1, 2.2, 5.06)])]
        w = Quaternion((1, 0, 0), math.radians(clamp(q, -20, 20)) * h).to_matrix()
        o = V((-.15, h * 1.2, 1.4))
        P = [C + X @ (o + w @ (V((f - .15, h * s, u)) - o)) for f, s, u in P]
        r = [.8, .74, .6, .42, .2]
        tube(f"q horn{h}", P, r, cel(*IVORY), n=26)
        for i in range(3):
            u = .2 + i * .13
            tube(f"q notch{h}{i}", [cr(P, u), cr(P, u + .022)], [cr(r, u) * 1.03, cr(r, u + .022) * 1.03], cel("#BF9558"), 0, n=26, step_size=2, rounded=False)
        out[item_name].update(horn_root=cr(P, .16), horn_middle=cr(P, .55), horn_tip=P[-1])
        if h < 0 and p["scarf"] > .5:
            _draw_scarf(P, r, p, out, C, X, R)
    out.update(peak=Q(0, 0, 2.1), head=C, face_dir=X @ V((1, 0, 0)))


def _draw_mouth(p, gape, breadth, windup, out):
    """Mouth stuck close to the face skin. Closed it is one line, open it is the mouth cavity and tongue; two short blunt lower fangs; no rows of teeth."""
    w = 1.32 * p["width"] * (1 + .16 * max(0, breadth)) * (1 - .5 * max(0, -breadth) * min(1, .4 + gape * 2))
    shot, skew, black = p["smile"], p["offset"], cel(BLACK)
    u0, h = -1.27 + .05 * shot, 1.22 * gape * (1 - .12 * max(0, breadth))
    pucker_ = max(0.0, -breadth) * min(1, gape * 3)  # pucker: round mouth
    upper_part = lambda x: u0 + .42 * shot * (x * x - .4) + .3 * skew * x + pucker_ * h * .5 * math.sqrt(max(0, 1 - x * x))
    lower = lambda x: u0 + .42 * shot * (x * x - .4) + .3 * skew * x - (h * (1 - .5 * pucker_)) * math.sqrt(max(0, 1 - abs(x) ** (2.5 - .5 * pucker_)))
    s = lambda x: x * w + .22 * skew
    N, M = 28, 8
    thick = .058
    P = lambda x, u, puff: windup(s(x), u, puff)
    tube("q lip upper", [P(-1 + i / 8, upper_part(-1 + i / 8), .02) for i in range(17)], [thick * .8] + [thick] * 15 + [thick * .8], black, 0, n=10, step_size=48)
    if gape > .05:
        def mg(item_name, a, b, tr, spare, puff, swatch):
            D = [P(x, tr(x) + (spare(x) - tr(x)) * j / M, puff) for x in [a + (b - a) * i / N for i in range(N + 1)] for j in range(M + 1)]
            build_mesh(item_name, D, [(i * (M + 1) + j, i * (M + 1) + j + 1, (i + 1) * (M + 1) + j + 1, (i + 1) * (M + 1) + j) for i in range(N) for j in range(M)], cel(swatch), 0)

        mg("q mouth", -1, 1, upper_part, lower, .02, "#5A1D1C")
        mg("q tongue", -.7, .7, lambda x: lower(x) + h * .4 * math.sqrt(max(0, 1 - (x / .7) ** 2)), lower, .04, "#E07B62")
        tube("q lip lower", [P(-1 + i / 10, lower(-1 + i / 10), .03) for i in range(21)], [thick * .8] + [thick] * 19 + [thick * .8], black, 0, n=10, step_size=64)
    if w > .6:
        for q in (-1, 1):
            x = q * .7
            a, b = P(x, lower(x) + .13, .0), P(x, lower(x) + .36, .04)
            tube(f"q fang{q}", [a, a.lerp(b, .5), b], [.17, .16, .1], cel(*IVORY), .06, n=14, step_size=8)
    out["mouth"] = P(0, (upper_part(0) + lower(0)) / 2, .05)


# spine line of the farmer's mustache (farmer.MUSTACHE): across, height, half thickness
MUSTACHE = ((.0, -.33, .13), (.26, -.385, .215), (.58, -.50, .205), (.88, -.44, .13), (1.1, -.17, .012))
MUSTACHE_K, MUSTACHE_U = 1.4, -1.0  # scaled by the width of the ogre's mouth


def _draw_mustache(p, windup, X):
    """Root mustache: few strands gathered into two lobes, tails curled up; clean white. The fangs sit behind the mustache."""
    f, up_, g = p["mustache_flying"]
    k, g, m = MUSTACHE_K * p["mustache"], math.radians(g), cel("#FBF7EC", "#CFC8BC")
    cg, sg = math.cos(g), math.sin(g)

    def D(s, u, puff):
        return windup(s, u, puff + f) + X @ V((0, s * (cg - 1) - (u - MUSTACHE_U) * sg, s * sg + (u - MUSTACHE_U) * (cg - 1) + up_))

    for h, item_name in ((1, "t"), (-1, "p")):
        wave = [(h * s * k, MUSTACHE_U + (u + .36) * k, r * k) for s, u, r in MUSTACHE]
        tube(f"q mustache{item_name}", [D(s, u, .2) for s, u, _ in wave], [r * .86 for *_, r in wave], m, .07, side_dir=X.col[2], flatten=[.8] * 5, n=20, step_size=30)
        # root strands raised on the lobe surface, sticking out at the tail
        for i, (deviation, length, flare) in enumerate(((.78, 1.0, .14), (.3, 1.1, .02), (-.25, 1.04, -.1), (-.8, .92, -.2))):
            P = [D(s * length, u + deviation * r + flare * (j / 4) ** 3 * k, .2 + r * .72 * math.sqrt(1 - .8 * deviation * deviation)) for j, (s, u, r) in enumerate(wave)]
            tube(f"q mustache strand{item_name}{i}", P, [.05 * k, .06 * k, .06 * k, .045 * k, .014 * k], m, .03, n=10, step_size=24)
    ellipsoid("q mustache stem", D(0, MUSTACHE_U + .02, .28), (.16 * k, .17 * k, .19 * k), m, X, .05, 16)


def _draw_porridge(k, windup):
    """Porridge smear across the lip: exactly the mustache template, flat, milky white."""
    N, M, D = 28, 6, []
    for i in range(N + 1):
        x = 2 * i / N - 1
        q = abs(x)
        s, u, r = cr([V(v) for v in MUSTACHE], q)
        r = max(.004, r) * (1.0 + .12 * math.sin(9 * x))
        for j in range(M + 1):
            y = 2 * j / M - 1
            D.append(windup(math.copysign(s, x) * MUSTACHE_K * k, MUSTACHE_U - .02 + (u + .36 + r * y) * MUSTACHE_K * k, .05 + .13 * math.sqrt(max(0, 1 - y * y))))
    build_mesh("q porridge", D, [(i * (M + 1) + j, i * (M + 1) + j + 1, (i + 1) * (M + 1) + j + 1, (i + 1) * (M + 1) + j) for i in range(N) for j in range(M)], cel("#FFFBEF", "#E3D9C2"), .045)


def _draw_scarf(P, r, p, out, head_center, Xd, Rd):
    """Green checked scarf wrapped once around the floppy horn, knotted, the two tails hanging by gravity; the checks are separate patches lying close to
    the scarf surface."""
    k = .27 + .28 * clamp(p["scarf_place"])
    c, t = cr(P, k), (cr(P, k + .03) - cr(P, k - .03)).normalized()
    R = cr(r, k) + .1
    blue_cloth, dark, white = cel("#3F74A8", "#2C5480"), cel("#24466F"), cel("#EAF0EC", "#BFCBD0")
    X, close = out["_X0"], 1 - clamp(p["scarf_place"])  # near the root the knot turns outward and forward so the tails do not lie over the face
    a = V((0, 0, -1 + .4 * close)) + Xd @ V((.75 * close, -1.1 * close, 0))
    a = (a - t * a.dot(t)).normalized()
    b = t.cross(a)
    loop = lambda q, puff, o: c + t * o + (a * math.cos(q) + b * math.sin(q)) * (R + puff)
    for item_name, o0, o1, puff, swatch, v in (("ground", -.42, .42, 0, white, .08), ("stripe1", -.3, -.08, .03, blue_cloth, 0), ("stripe2", .1, .32, .03, blue_cloth, 0)):
        d = [loop(2 * math.pi * j / 30, puff + .12 * math.sin(math.pi * i / 4), o0 + (o1 - o0) * i / 4) for i in range(5) for j in range(30)]
        build_mesh("q scarf " + item_name, d, _tube_faces(4, 30), swatch, v)
    knot = loop(0, .18, 0)
    ellipsoid("q scarf knot", knot, (.34, .34, .3), blue_cloth, None, .07, 16)
    w = math.radians(p["scarf_flying"] - 10 * close)
    for i, (length, ngh, y) in enumerate(((2.3, -.24, .1), (1.75, .3, -.08))):
        ngh *= 1 - .45 * close
        length *= 1 - .12 * close
        down = (X @ V((-.05, math.sin(w + ngh), -math.cos(w + ngh)))).normalized()
        across = (X @ V((0, math.cos(w + ngh), math.sin(w + ngh)))).normalized()
        # step down from the knot; on touching the head, slide on the skin instead of passing through (the tails used to poke out under the chin)
        q, W = knot + X @ V((y, 0, 0)), []
        for v in range(11):
            d = Xd.transposed() @ (q - head_center)
            handle = Rd(d.normalized()) + .2
            if d.length < handle:
                d = d.normalized() * handle
                q = head_center + Xd @ d
            near = clamp(1.4 - (d.length - handle) / .5)
            n = across.cross(down).lerp(Xd @ d.normalized(), near if near < 1 or close else 1.0).normalized()
            W.append((q.copy(), n))
            q = q + down * length / 10
        T = [(W[min(10, v + 1)][0] - W[max(0, v - 1)][0]).normalized() for v in range(11)]
        W = [(o, (n - e * n.dot(e)).normalized(), e) for (o, n), e in zip(W, T)]

        def D(u, v, puff, W=W):
            k = clamp(v * 10, 0, 9.999)
            j = int(k)
            (o, n, e), (o2, n2, e2) = W[j], W[j + 1]
            o, n, e = o.lerp(o2, k - j), n.lerp(n2, k - j), e.lerp(e2, k - j)
            return o + e.cross(n) * u * (.22 + (.52 - .16 * close) * v) + n * (puff + .06 * (1 + math.sin(v * 5 + u * 2)))

        for cheeks, puff in (("t", .035), ("s", -.035)):  # two faces of the scarf
            build_mesh(f"q scarf tail{i}{cheeks}", [D(u / 4 - 1, v / 10, puff) for v in range(11) for u in range(9)], [(v * 9 + u, v * 9 + u + 1, v * 9 + 10 + u, v * 9 + 9 + u) if cheeks == "s" else (v * 9 + u, v * 9 + 9 + u, v * 9 + 10 + u, v * 9 + u + 1) for v in range(10) for u in range(8)], white, .08)
            z = puff * 1.7
            for j, v0 in enumerate((.18, .44, .7)):  # horizontal stripes
                build_mesh(f"q scarf n{i}{cheeks}{j}", [D(u / 4 - 1, v0 + .12 * q, z) for q in (0, 1) for u in range(9)], [(u, u + 1, u + 10, u + 9) for u in range(8)], blue_cloth, 0)
            for j, u0 in enumerate((-.62, .28)):  # vertical stripes
                build_mesh(f"q scarf d{i}{cheeks}{j}", [D(u0 + .34 * q, .06 + .94 * v / 10, z * 1.25) for q in (0, 1) for v in range(11)], [(v, v + 1, v + 12, v + 11) for v in range(10)], dark, 0)
    out["scarf"] = knot


def draw(S=None, **pose_args):
    """Builds the ogre in one pose; parameters and anchor points are at the top of the file."""
    leaf = set(pose_args) - set(POSE_DEFAULTS)
    if leaf:
        raise TypeError(f"the ogre has no parameters {sorted(leaf)}")
    p = {**POSE_DEFAULTS, **pose_args}
    B = _Body(p)
    out = {"left": {}, "right": {}, "_X0": B.X0}
    B.draw(p["trousers"])
    for (h, item_name), sun in zip(BOTH_SIDES, B.shoulder):
        shoulder = B.T(-.2, h * 2.42, 5.8 + sun * .9)
        solution = _place_hand(B, h, item_name, p["arm_" + item_name], shoulder)
        _draw_arm(h, shoulder, solution)
        ct, M, finger_pose, rk, e = solution
        knee, ch = _draw_leg(B, h, p["leg_" + item_name], p["trousers"])
        out[item_name].update(shoulder=shoulder, elbow=e, wrist=ct, palm=ct + M @ V((1.0, 0, -.55)), finger_root=ct + M @ _finger_path(finger_pose, 0)[0], finger_end=ct + M @ _fingertip(finger_pose, 0),
                       axis=ct + M @ V((1.42, 0, -.12 - FINGERS[1][3] - rk)), grip_axis_dir=M @ V((0, 1, 0)), clamp=ct + M @ V(_pinch_center(rk)), pinch_axis=M @ V((0, 1, 0)), knee=knee, ankle=ch)
    _draw_head(B, p, out, S._camera_obj.location.copy() if S else None)
    out.update(chest=B.skin(.62, 0), belly=B.skin(.36, 0), hollow=B.T(-.4, 3.0, 6.55), hip=B.hip)
    del out["_X0"]
    return out
