"""Stage: characters driven by keyed poses + springs, walk paths, jumps. Knows nothing about any particular story."""

from __future__ import annotations

import math
from bisect import bisect_right

from storyforge.toon.draw import FPS, Spring, blend, smooth_step

# (hz, damping) per parameter; names not listed here use the default
SPRING_PARAMS = {"arm": (3.6, .5), "arm2": (3.6, .5), "gaze": (7, .8), "size": (6, .45), "eyelid": (7, .9), "squash": (4.5, .32), "lean": (3.2, .42), "headtilt": (3.2, .42),
         "horn": (3.0, .25), "hat": (3.4, .3), "brow": (6, .5), "smile": (6, .8)}
DEFAULT_SPRING = (4.0, .55)
LAG_S = 2 / FPS  # the target passes through a smoothing layer, so read two frames ahead to keep impacts on time
ANTICIPATION_MIN = {"lean": 9.0, "arm": 22.0, "arm2": 22.0, "headtilt": 9.0}  # differences smaller than this get no anticipation


def smooth_noise(t, k):
    """Smooth noise in [-1, 1]: three waves of unrelated frequencies; a living person is never perfectly still."""
    return .5 * math.sin(t * 1.13 + k * 1.7) + .3 * math.sin(t * 2.37 + k * 4.1) + .2 * math.sin(t * 3.91 + k * 2.3)


def pole(v, previous_angle):
    """(x, y) → (angle, length), angle closest to `previous_angle`: arms swing in an arc around the shoulder instead of sliding straight."""
    r = math.hypot(*v)
    g = math.atan2(v[1], v[0]) if r > 14 else previous_angle
    return g + 2 * math.pi * round((previous_angle - g) / (2 * math.pi)), r


class Performer:
    """`pose(t, k=v)` sets a pose from second t; `hold_between(a, b, k=v)` sets it, then restores the previous pose."""

    def __init__(self, **initial):
        self.time_marks = {k: [(-1.0, v)] for k, v in initial.items()}
        self.route: list[tuple[float, float, float, str]] = []  # (t0, t1, target x, kind)
        self.jumps: list[tuple[float, float, float]] = []
        self.speech: list[tuple[float, float, str]] = []  # lip-sync shapes
        self.lx: dict = {}
        self.x0 = initial.get("x", 0.0)
        self.gape = self.tr = 0.0
        self.heading = None
        self.softness: dict = {}  # smoothed targets
        self.vtb = 0.0  # moving-average velocity, to derive acceleration
        self.voice_levels: list[tuple[float, list[float]]] = []  # (start, voice loudness per frame)
        self.voice_hum = 0.0

    def pose(self, t, **kw):
        for k, v in kw.items():
            if k not in self.time_marks:
                raise KeyError(f"character has no parameter {k!r}")
            self.time_marks[k].append((t, v))
            self.time_marks[k].sort(key=lambda m: m[0])

    def gt(self, k, t):
        m = self.time_marks[k]
        return m[max(0, bisect_right(m, t, key=lambda q: q[0]) - 1)][1]

    def hold_between(self, a, b, **kw):
        shot = {k: self.gt(k, a) for k in kw}
        self.pose(a, **kw)
        self.pose(b, **shot)

    def walk_to(self, t0, t1, x, kind="smooth"):
        self.route.append((t0, t1, x, kind))

    def place_at(self, t, x):
        self.route.append((t, t, x, "ground"))

    def jump(self, t, height, dur):
        self.jumps.append((t, height, dur))

    def body_position(self, t):
        x = self.x0
        for a, b, d, kind in sorted(self.route):
            if t >= b:
                x = d
            elif t >= a:
                k = (t - a) / (b - a)
                if kind == "even":  # ease in and out, constant speed in between
                    e = min(.3, .16 / (b - a))
                    k = (k * k / (2 * e) if k < e else k - e / 2 if k < 1 - e else 1 - e - (1 - k) ** 2 / (2 * e)) / (1 - e)
                    return blend(x, d, k)
                return blend(x, d, smooth_step(k) * .8 + k * .2)
        return x

    def goal(self, k, t):
        """Target at t, with anticipation: before a big move, shift slightly the opposite way."""
        m = self.time_marks[k]
        n = bisect_right(m, t, key=lambda q: q[0])
        v = m[max(0, n - 1)][1]
        if k in ANTICIPATION_MIN and n < len(m) and 0 < m[n][0] - t < .13 and t - m[max(0, n - 1)][0] > .3:
            s = m[n][1]
            if isinstance(v, tuple):
                if math.dist(v, s) > ANTICIPATION_MIN[k]:
                    return tuple(a - .16 * (b - a) for a, b in zip(v, s))
            elif abs(s - v) > ANTICIPATION_MIN[k]:
                return v - .16 * (s - v)
        return v

    def frame(self, i):
        t = i / FPS
        p = {}
        for k in self.time_marks:
            v = self.gt(k, t)
            if isinstance(v, (str, bool)) or v is None or k in ("heading", "x"):
                p[k] = v
                continue
            v = self.goal(k, t + LAG_S)
            if k in ("arm", "arm2"):
                v = pole(v, self.lx[k][0].x if k in self.lx else math.atan2(v[1], v[0]))
            c = self.softness.get(k, v)
            v = self.softness[k] = tuple(a + (b - a) * .55 for a, b in zip(c, v)) if isinstance(v, tuple) else c + (v - c) * .55
            hz, damping = self.springs.get(k) or SPRING_PARAMS.get(k, DEFAULT_SPRING)
            bank = v if isinstance(v, tuple) else (v,)
            if k not in self.lx:
                self.lx[k] = [Spring(u, hz, damping) for u in bank]
            out = tuple(lx.approach(u) for lx, u in zip(self.lx[k], bank))
            if k in ("arm", "arm2"):
                out = (math.cos(out[0]) * out[1], math.sin(out[0]) * out[1])
            p[k] = out if isinstance(v, tuple) else out[0]
        p["t"] = t
        p["x"] = self.body_position(t)
        p["v"] = (self.body_position(t + .5 / FPS) - self.body_position(t - .5 / FPS)) * FPS
        p["walk"] = min(1.0, abs(p["v"]) / 90)
        self.vtb += (p["v"] - self.vtb) * .22
        self._add_life(p, t)
        p["jump"] = sum(c * 4 * u * (1 - u) for a, c, d in self.jumps if 0 < (u := (t - a) / d) < 1)
        h = p.get("heading", 1)
        self.heading = float(h) if self.heading is None else self.heading + max(-.45, min(.45, h - self.heading))
        p["sx"] = (1 if self.heading >= 0 else -1) * max(.62, abs(self.heading))
        viseme = next((m for a, b, m in self.speech if a <= t < b), "X")
        from storyforge.toon.draw import MOUTH_OPENINGS

        o, r = MOUTH_OPENINGS.get(viseme, (0, 0))
        o *= .5 + .75 * self.voice_hum if self.voice_levels and o else 1  # louder speech opens the mouth wider
        self.gape += (o - self.gape) * .65
        self.tr += (r - self.tr) * .6
        p["gape"], p["tr"] = max(self.gape, p.get("extra_open", 0.0)), self.tr
        return p


    def _add_life(self, p, t):
        """Life layer over the pose: breathing, weight shifts, head lagging the body, lean from acceleration, emphasis from the voice."""
        k = self.grain
        stillness = 1 - p["walk"]
        a = next((d[int((t - b) * FPS)] for b, d in self.voice_levels if 0 <= (t - b) * FPS < len(d)), 0.0)
        self.voice_hum += (a - self.voice_hum) * (.6 if a > self.voice_hum else .3)
        if "lean" in p:
            # lean forward when accelerating, back when braking; head and hat lag behind the body
            direction_sign = 1 if (self.heading or 1) >= 0 else -1
            p["lean"] += max(-9.0, min(9.0, (p["v"] - self.vtb) * direction_sign * .035)) + .9 * stillness * smooth_noise(t, k)
            vn = self.lx["lean"][0].v
            if "headtilt" in p:
                p["headtilt"] += max(-13.0, min(13.0, -vn * .045)) + 1.5 * smooth_noise(t * .8, k + 3) - 6 * self.voice_hum
            if self.hat_lags and "hat" in p:
                p["hat"] += max(-8.0, min(8.0, -vn * .03))
        if "squash" in p:
            p["squash"] += .011 * math.sin(t * 2.1 + k) + .035 * self.voice_hum
        if "brow" in p:
            p["brow"] += 5 * self.voice_hum
        for item_name, initial in (("arm", 1), ("arm2", -1)):
            if item_name in p:  # hands sway gently with breathing and accent loud words
                x, y = p[item_name]
                p[item_name] = (x + 2.4 * smooth_noise(t, k + 5 * initial) + initial * 7 * self.voice_hum, y + 2.2 * smooth_noise(t * .9, k + 8 * initial) - 9 * self.voice_hum)

    springs: dict = {}  # noqa: RUF012 — per-character spring stiffness override (heavy characters are slower)
    hat_lags = False  # `hat` is the hat tilt angle (the old man); for others it may be the hat size, do not add to it
    grain = 0.0  # a separate phase per character so no two breathe in sync


def voice_loudness(x, sr: int) -> list[float]:
    """Voice loudness per frame, 0..1 relative to the loudest point of the sentence."""
    import numpy as np

    n = sr // FPS
    r = [float(np.sqrt(np.mean(np.square(x[a:a + n])))) for a in range(0, max(1, len(x) - n // 2), n)]
    m = max(r) or 1.0
    return [min(1.0, v / m) for v in r]


def step_feet(x, d, S, stance_foot, music, dibo, rests):
    """Both feet (x, y, angle) from distance travelled; in stance a foot moves back exactly as far as the body moves forward, so it does not slide."""
    out = []
    for off, xn in ((0.0, rests[0]), (.5, rests[1])):
        p = (d * x / S + off) % 1
        if p < stance_foot:
            fx, fy, g = S * stance_foot * (.5 - p / stance_foot), 0.0, (18 * max(0, (p / stance_foot - .7) / .3) if p / stance_foot > .7 else -16 * max(0, 1 - p / stance_foot / .15))
        else:
            u = (p - stance_foot) / (1 - stance_foot)
            fx, fy, g = S * stance_foot * (-.5 + smooth_step(u)), -music * math.sin(math.pi * u) ** .8, blend(38, -18, u)
        k = smooth_step(dibo * 1.4)
        out.append((blend(xn, fx, k), fy * k, g * k))
    return out


def blend_color(a: str, b: str, k: float) -> str:
    k = max(0.0, min(1.0, k))
    u, v = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return "#" + "".join(f"{round(blend(p, q, k)):02X}" for p, q in zip(u, v))
