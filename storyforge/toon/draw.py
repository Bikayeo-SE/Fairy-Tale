"""Cartoon drawing primitives: curves, two-segment limbs, eyes, mouths, hands, springs. Knows nothing about the story."""

from __future__ import annotations

import math
from itertools import pairwise

INK_COLOR = "#2E1F16"
FPS = 24
FRAME_W, FRAME_H = 1920, 1080  # landscape film, 16:9


# ---------- geometry ----------
def f(v):
    return f"{v:.1f}"


def curve_path(pts, closed_loop=True):
    """Catmull-Rom curve through the points."""
    n = len(pts)
    g = (lambda i: pts[i % n]) if closed_loop else (lambda i: pts[max(0, min(n - 1, i))])
    d = f"M{f(pts[0][0])} {f(pts[0][1])}"
    for i in range(n if closed_loop else n - 1):
        a, b, c, e = g(i - 1), g(i), g(i + 1), g(i + 2)
        d += f"C{f(b[0] + (c[0] - a[0]) / 6)} {f(b[1] + (c[1] - a[1]) / 6)} {f(c[0] - (e[0] - b[0]) / 6)} {f(c[1] - (e[1] - b[1]) / 6)} {f(c[0])} {f(c[1])}"
    return d + ("Z" if closed_loop else "")


def ribbon(spine, width):
    """A band of varying width along a path (torso, tail, scarf)."""
    t, p = [], []
    for i, (x, y) in enumerate(spine):
        a, b = spine[max(0, i - 1)], spine[min(len(spine) - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        r = math.hypot(dx, dy) or 1
        w = width[i]
        wt, wp = w if isinstance(w, tuple) else (w, w)
        t.append((x + dy / r * wt, y - dx / r * wt))
        p.append((x - dy / r * wp, y + dx / r * wp))
    return curve_path(t + p[::-1])


def drawing(d, swatch, outline=5, shade=None, deviation=(-14, -10), id_=None, extra_parts=""):
    """Color fill + cel shadow (the same shape offset, clipped to its outline) + ink outline."""
    s = f'<path d="{d}" fill="{shade or swatch}"/>'
    if shade:
        drawing.n += 1
        k = f"c{drawing.n}"
        s = f'<clipPath id="{k}"><path d="{d}"/></clipPath><path d="{d}" fill="{shade}"/><g clip-path="url(#{k})"><path d="{d}" fill="{swatch}" transform="translate({deviation[0]} {deviation[1]})"/>{extra_parts}</g>'
    return s + (f'<path d="{d}" fill="none" stroke="{INK_COLOR}" stroke-width="{outline}" stroke-linejoin="round"/>' if outline else "")


drawing.n = 0


def tube(ds, outline=5):
    """A group of tube strokes (path, width, color): shared ink outline below, color on top — limbs read as one piece."""
    a = "".join(f'<path d="{d}" stroke="{INK_COLOR}" stroke-width="{f(w + 2 * outline)}"/>' for d, w, _ in ds)
    b = "".join(f'<path d="{d}" stroke="{m}" stroke-width="{f(w)}"/>' for d, w, m in ds)
    return f'<g fill="none" stroke-linecap="round" stroke-linejoin="round">{a}{b}</g>'


def ell(x, y, rx, ry, swatch, outline=0, rotate=0):
    s = f' stroke="{INK_COLOR}" stroke-width="{outline}"' if outline else ""
    r = f' transform="rotate({f(rotate)} {f(x)} {f(y)})"' if rotate else ""
    return f'<ellipse cx="{f(x)}" cy="{f(y)}" rx="{f(max(.1, rx))}" ry="{f(max(.1, ry))}" fill="{swatch}"{s}{r}/>'


def stroke(d, w=5, swatch=INK_COLOR):
    return f'<path d="{d}" fill="none" stroke="{swatch}" stroke-width="{f(w)}" stroke-linecap="round" stroke-linejoin="round"/>'


def elbow(a, b, l1, l2, side_sign):
    """Middle joint of a two-segment limb; beyond reach it straightens (limbs stretch like rubber)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = math.hypot(dx, dy) or 1e-6
    if d >= l1 + l2:
        return (a[0] + dx * l1 / (l1 + l2), a[1] + dy * l1 / (l1 + l2))
    h = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    k = math.sqrt(max(0, l1 * l1 - h * h)) * side_sign
    return (a[0] + dx * h / d - dy * k / d, a[1] + dy * h / d + dx * k / d)


def limb_halves(a, b, l1, l2, side_sign):
    """Two halves of a soft tube a→b, split in the middle for two colors."""
    k = elbow(a, b, l1, l2, side_sign)
    c = (k[0] * 1.35 - (a[0] + b[0]) * .175, k[1] * 1.35 - (a[1] + b[1]) * .175)
    m1, m2 = ((a[0] + c[0]) / 2, (a[1] + c[1]) / 2), ((c[0] + b[0]) / 2, (c[1] + b[1]) / 2)
    g = ((m1[0] + m2[0]) / 2, (m1[1] + m2[1]) / 2)
    q = lambda p, r, s: f"M{f(p[0])} {f(p[1])}Q{f(r[0])} {f(r[1])} {f(s[0])} {f(s[1])}"
    return q(a, m1, g), q(g, m2, b)


def straight_leg(a, b, l1, l2):
    """Leg: STRAIGHT thigh and shin, rounded only at the knee; the knee always bends forward. Do not use `limb_halves` (rubber hose) for legs."""
    k = elbow(a, b, l1, l2, -1)
    # nearly extended becomes fully straight: a slight 10–20° bend while standing looks like a crooked leg
    q = math.dist(a, b) / (l1 + l2)
    k = blend_points(blend_points(a, b, l1 / (l1 + l2)), k, smooth_step((.955 - q) / .11))
    g1, g2 = blend_points(k, a, .22), blend_points(k, b, .22)
    g = blend_curve(g1, k, g2, .5)
    c1, c2 = blend_points(g1, k, .5), blend_points(k, g2, .5)
    return (f"M{f(a[0])} {f(a[1])}L{f(g1[0])} {f(g1[1])}Q{f(c1[0])} {f(c1[1])} {f(g[0])} {f(g[1])}",
            f"M{f(g[0])} {f(g[1])}Q{f(c2[0])} {f(c2[1])} {f(g2[0])} {f(g2[1])}L{f(b[0])} {f(b[1])}")


# ---------- time ----------
def smooth_step(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def blend(a, b, k):
    return a + (b - a) * k


def time_marks(t, ks):
    """Value from (second, value) keys, smoothly interpolated."""
    if t <= ks[0][0]:
        return ks[0][1]
    for (a, u), (b, v) in pairwise(ks):
        if t < b:
            return blend(u, v, smooth_step((t - a) / (b - a)))
    return ks[-1][1]


def window(t, a, b, enter=.18, out=.18):
    return smooth_step((t - a) / enter) * smooth_step((b - t) / out)


class Spring:
    """Underdamped spring: chases the target, overshoots, then settles — the source of all follow-through."""

    def __init__(self, x=0.0, hz=3.0, damping=.35):
        self.x, self.v, self.w, self.z = x, 0.0, 2 * math.pi * hz, damping

    def approach(self, goal, n=4):
        h = 1 / FPS / n
        for _ in range(n):
            self.v += (self.w ** 2 * (goal - self.x) - 2 * self.z * self.w * self.v) * h
            self.x += self.v * h
        return self.x


class SpringChain:
    """A multi-segment chain in world coordinates (scarf, tail): each segment chases its rest pose, lagging more toward the tip."""

    def __init__(self, n, hz, damping):
        self.lx = [(Spring(0, hz * (1 - .55 * i / n), damping), Spring(0, hz * (1 - .55 * i / n), damping)) for i in range(n)]
        self.fresh = True

    def approach(self, goal):
        if self.fresh:
            for (a, b), (x, y) in zip(self.lx, goal):
                a.x, b.x = x, y
            self.fresh = False
        out = [goal[0]]
        for i in range(1, len(goal)):
            a, b = self.lx[i]
            x, y = a.approach(goal[i][0]), b.approach(goal[i][1])
            rest_length = math.dist(goal[i], goal[i - 1])
            px, py = out[-1]
            r = math.hypot(x - px, y - py) or 1
            k = max(.75, min(1.3, r / rest_length)) * rest_length / r
            out.append((px + (x - px) * k, py + (y - py) * k))
        return out


MOUTH_OPENINGS = {"A": (.0, .0), "B": (.22, .1), "C": (.5, .25), "D": (1.0, .1), "E": (.7, -.35), "F": (.35, -.6), "X": (.0, .0), "G": (.2, .1), "H": (.45, .1)}


def expression(x, y, r, gaze, eyelid, size=1.0, ray=1.0, lid_color="#E8C49A", mimat="above", closing=0.0, white="#FBF6EA", slit=False):
    """Big white eye with a pupil and a lowerable upper lid; blinks by closing the whole eye."""
    rx, ry = r[0] * (1 + (size - 1) * .6), r[1] * size
    drawing.n += 1
    k = f"m{drawing.n}"
    if closing > .8:
        return stroke(f"M{f(x - rx)} {f(y + 4)}Q{f(x)} {f(y + 13)} {f(x + rx)} {f(y + 4)}", 5)
    ry *= 1 - closing * .85
    px, py = x + gaze[0] * rx * .42, y + gaze[1] * ry * .4
    pr = r[0] * .56 * ray
    s = f'<clipPath id="{k}"><ellipse cx="{f(x)}" cy="{f(y)}" rx="{f(rx)}" ry="{f(ry)}"/></clipPath>' + ell(x, y, rx, ry, white)
    pw, ph = (pr * .52, pr * 1.5) if slit else (pr, pr * 1.32)
    s += f'<g clip-path="url(#{k})">' + ell(px, py, pw, ph, "#23170F") + ell(px + pr * .3, py - pr * .55, pr * .36, pr * .42, "#FFFFFF") + ell(px - pr * .35, py + pr * .6, pr * .16, pr * .18, "#FFFFFF")
    if eyelid > 0.01:
        yb = y - ry + 2 * ry * eyelid
        s += f'<rect x="{f(x - rx - 4)}" y="{f(y - ry - 6)}" width="{f(2 * rx + 8)}" height="{f(yb - y + ry + 6)}" fill="{lid_color}"/>' + stroke(f"M{f(x - rx - 2)} {f(yb)}L{f(x + rx + 2)} {f(yb)}", 5)
    return s + "</g>" + f'<ellipse cx="{f(x)}" cy="{f(y)}" rx="{f(rx)}" ry="{f(ry)}" fill="none" stroke="{INK_COLOR}" stroke-width="4"/>'


def mouth(x, y, w, smile, gape, tr, height=34, rotate=0, teeth=False):
    """Mouth: closed is a smile line, open is the cavity with a tongue; `teeth` adds a row of pointed upper teeth."""
    w = w * (1 + .25 * max(0, tr)) * (1 - .45 * max(0, -tr) * gape)
    if gape < .07:
        s = stroke(f"M{f(x - w)} {f(y - smile * .5)}Q{f(x)} {f(y + smile)} {f(x + w)} {f(y - smile * .6)}", 5) + stroke(f"M{f(x + w - 3)} {f(y - smile * .6 - 5)}q6 3 5 9", 4)
    else:
        h = height * gape
        d = f"M{f(x - w)} {f(y - smile * .4)}Q{f(x)} {f(y + smile * .45)} {f(x + w)} {f(y - smile * .5)}C{f(x + w * 1.05)} {f(y + h * 1.15)} {f(x - w * .85)} {f(y + h * 1.35)} {f(x - w)} {f(y - smile * .4)}Z"
        drawing.n += 1
        k = f"n{drawing.n}"
        b = w / 2.5
        fangs = "".join(f'<path d="M{f(x - w + n * b)} {f(y - 4)}h{f(b)}L{f(x - w + (n + .5) * b)} {f(y + 5 + min(12, h * .45))}Z" fill="#F6E9C6" stroke="{INK_COLOR}" stroke-width="2"/>' for n in range(5)) if teeth else ""
        s = f'<clipPath id="{k}"><path d="{d}"/></clipPath><path d="{d}" fill="#5B1F1A"/><g clip-path="url(#{k})">{ell(x - w * .05, y + h * 1.08, w * .72, h * .52, "#D9705C")}{fangs}</g>' + stroke(d, 4.5)
    return f'<g transform="rotate({f(rotate)} {f(x)} {f(y)})">{s}</g>'


def hand_shape(p, angle, kind, swatch, r=17, outline=5, claw_color=None):
    """Simple four-finger hand: fist, spread, pointing."""
    x, y = p
    v = lambda a, l: (x + math.cos(math.radians(angle + a)) * l, y + math.sin(math.radians(angle + a)) * l)
    ng = {"splayed": [(-42, 1.75), (-10, 1.95), (22, 1.8), (82, 1.45)], "pointing": [(-4, 2.3), (75, 1.25)], "grab": [(62, 1.15)]}[kind]
    ds = [(f"M{f(x)} {f(y)}L{f(v(a, r * l)[0])} {f(v(a, r * l)[1])}", r * (.72 if kind != "grab" else .8), swatch) for a, l in ng]
    ds.append((f"M{f(x)} {f(y)}l.1 0", r * 1.85, swatch))
    claws = ""
    if claw_color:
        for a, l in ng:
            (x0, y0), (x1, y1) = v(a - 9, r * (l + .22)), v(a + 9, r * (l + .22))
            xn, yn = v(a, r * (l + .95))
            claws += f'<path d="M{f(x0)} {f(y0)}L{f(xn)} {f(yn)}L{f(x1)} {f(y1)}Z" fill="{claw_color}" stroke="{claw_color}" stroke-width="3" stroke-linejoin="round"/>'
    return tube(ds, outline) + claws


def span_seconds(p, angle, l, h, swatch, shade):
    """Foot: heel at p, toe forward; positive `angle` raises the heel."""
    x, y = p
    d = curve_path([(x - l * .32, y - h * .55), (x - l * .1, y - h * 1.05), (x + l * .25, y - h * .95), (x + l * .62, y - h * .72), (x + l * .76, y - h * .25), (x + l * .62, y), (x + l * .1, y), (x - l * .28, y)])
    return f'<g transform="rotate({f(angle)} {f(x + (l * .55 if angle > 0 else -l * .2))} {f(y)})">{drawing(d, swatch, 5, shade, (-3, -7))}</g>'


def f_(v):
    return f"{v:.3f}"


def blink(t, phase_mix, period=3.1):
    u = (t + phase_mix) % period
    return math.sin(math.pi * u / .17) if u < .17 else 0.0


def blend_curve(a, b, c, k):
    return blend_points(blend_points(a, b, k), blend_points(b, c, k), k)


def blend_points(a, b, k):
    return (blend(a[0], b[0], k), blend(a[1], b[1], k))
