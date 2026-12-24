"""Performance timing: pure functions of second `t`, so every frame is computed independently (rendered in parallel, each frame comes out the same)."""

import math
from itertools import pairwise

FPS = 24


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def smooth_step(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def blend(a, b, k):
    if isinstance(a, (tuple, list)):
        return tuple(blend(p, q, k) for p, q in zip(a, b))
    return a + (b - a) * k


def bounce(x, vigor=.35, num=1.5):
    """0→1, overshoots the target then springs back."""
    x = clamp(x)
    return 1 - (1 - x) ** 2 * math.cos(2 * math.pi * num * x) * (1 + vigor * x) if x < 1 else 1.0


def windup(x):
    """Draws back to wind up, then goes."""
    x = clamp(x)
    return x * x * (2.2 * x - 1.2)


EASINGS = {
    "smooth": smooth_step, "even": clamp, "frames": lambda x: float(x >= 1),
    "dash": lambda x: 1 - (1 - clamp(x)) ** 4,  # fast launch, soft stop: a Tom and Jerry style dash
    "falling": lambda x: clamp(x) ** 2.2, "bounce": bounce, "windup": windup,
}


def time_marks(t, ds):
    """Interpolates through keys `[(second, value[, easing curve INTO this key])]`; a value is a number or a tuple of numbers.
    Two keys with the same value = hold still."""
    if t <= ds[0][0]:
        return ds[0][1]
    for a, b in pairwise(ds):
        if t < b[0]:
            return blend(a[1], b[1], EASINGS[b[2] if len(b) > 2 else "smooth"]((t - a[0]) / (b[0] - a[0])))
    return ds[-1][1]


def lagged(jaw, t, time_span=.12, n=6):
    """Follow-through: the average of `jaw` over the recent interval (ears, soft horns, shirt flap, scarf tail)."""
    ds = [jaw(t - time_span * k / n * 2) for k in range(n + 1)]
    w = [n + 1 - k for k in range(n + 1)]
    tb = lambda q: sum(a * b for a, b in zip(q, w)) / sum(w)
    return tuple(map(tb, zip(*ds))) if isinstance(ds[0], (tuple, list)) else tb(ds)


def foot_step(s, stride, stance=.56, lift=1.0, deviation=0.0):
    """One foot when the body has travelled `s` units: (fore-aft offset from the hip, lift, foot angle; positive is heel raised).
    The stance phase moves back exactly as far as the body advances, so the foot stays still on the ground. The other foot uses `deviation=.5`. The body
    advances `stride` per cycle."""

    p = (s / stride + deviation) % 1
    if p < stance:
        u = p / stance
        return stride * stance * (.5 - u), 0.0, 20 * max(0.0, (u - .7) / .3) if u > .7 else -14 * max(0.0, 1 - u / .15)
    u = (p - stance) / (1 - stance)
    return stride * stance * (-.5 + smooth_step(u)), lift * math.sin(math.pi * u), blend(26.0, -14.0, u)
