"""Sound library for the 3D film: every sound is synthesized from physics (resonant modes, plucked strings, water bubbles, falling grains), no samples.

Unlike `audio_track.py` (the old set, electronic sounds), there is almost no bare sine here. Each sound is an EXCITATION (short noise, hard or soft per contact)
passed through the MODES of the struck object, or hundreds of small GRAINS falling at staggered times. The ear recognizes material by these two things.

Every function with noise takes `grain` (a seed): the same seed gives exactly the same array. Effects return mono, ambiences (2, n). Loudness is not set:
the caller sets it with `set_peak_loudness` (short sounds) or `set_ambience_loudness` (long sounds), both using the ear's K-weighting.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import butter, fftconvolve, lfilter, resample_poly, sosfilt

SR = 48000
TAU = 2 * np.pi


# ------------------------------------------------------------------ tools
def rng(*grain):
    return np.random.default_rng([int(h) for h in grain])


def t_(d):
    return np.arange(max(1, round(d * SR))) / SR


@lru_cache(maxsize=256)
def _sos(low, hi, order):
    if low and hi:
        return butter(order, (low, min(hi, SR * .48)), "bandpass", fs=SR, output="sos")
    return butter(order, low or min(hi, SR * .48), "highpass" if low else "lowpass", fs=SR, output="sos")


def loc(x, low=None, hi=None, order=2):
    return sosfilt(_sos(low, hi, order), x)


def smooth_noise(d, grain, low=None, hi=None, order=2):
    x = rng(grain, 77).standard_normal(max(1, round(d * SR)))
    return loc(x, low, hi, order) if low or hi else x


def breakpoints(d, *point_val):
    """Piecewise-linear envelope: (second, level) pairs."""
    return np.interp(t_(d), [a for a, _ in point_val], [b for _, b in point_val])


def edge_line(x, enter=.003, out=.02):
    x = np.array(x, dtype=float)
    n, m = min(len(x), max(1, round(enter * SR))), min(len(x), max(1, round(out * SR)))
    x[:n] *= np.sin(np.linspace(0, np.pi / 2, n)) ** 2
    x[-m:] *= np.cos(np.linspace(0, np.pi / 2, m)) ** 2
    return x


def mix_down(ds, d=None):
    """Mix (second, array) pairs into one array."""
    ds = list(ds)
    n = round(d * SR) if d else max(round(a * SR) + len(x) for a, x in ds)
    y = np.zeros(n)
    for a, x in ds:
        i = max(0, round(a * SR))
        x = x[: max(0, n - i)]
        y[i:i + len(x)] += x
    return y


def excite(hardness, grain, d=.02):
    """A contact: `hardness` is the bandwidth in Hz; soft objects are narrow with a longer touch."""
    k = min(d, 2.2 / hardness + .0006)
    x = rng(grain, 5).standard_normal(round(d * SR)) * .35
    x[: max(2, round(k * SR))] += np.hanning(max(2, round(k * SR))) * 2.0
    return loc(x * np.exp(-t_(d) / k), None, hardness, 1)


def resonate(x, modes, d):
    """Run excitation `x` through modes (Hz, 60 dB decay seconds, amplitude): one two-pole filter per mode."""
    v = np.zeros(round(d * SR))
    v[: min(len(x), len(v))] = x[: len(v)]
    y = np.zeros_like(v)
    for f, t60, a in modes:
        r = 10 ** (-3 / (t60 * SR))
        w = TAU * f / SR
        y += a * lfilter([np.sin(w)], [1, -2 * r * np.cos(w), r * r], v)
    return y


def falling_grains(n, density, swatch, grain, amplitude=None, deviation=1.0, spread=.5):
    """Hundreds of grains of one kind, each different: `swatch` is the list of grains, `density` grains per second, `amplitude` a 0..1 density envelope.
    Returns (2, n): each grain sample sits at its own left-right position."""
    r = rng(grain, 11)
    y = np.zeros((2, n))
    if amplitude is not None:
        amplitude = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(amplitude)), amplitude)
    for k, g in enumerate(swatch):
        num = r.poisson(density / len(swatch) * n / SR)
        i = r.integers(0, n, num)
        a = r.lognormal(0, deviation * .6, num)
        if amplitude is not None:
            keep = r.random(num) < amplitude[i]
            i, a = i[keep], a[keep]
        if not len(i):
            continue
        x = np.zeros(n)
        np.add.at(x, i, a * r.choice([-1, 1], len(i)))
        x = fftconvolve(x, g)[:n]
        p = np.pi / 4 * (1 + spread * r.uniform(-1, 1))
        y[0] += np.cos(p) * x
        y[1] += np.sin(p) * x
    return y


def rustle(d, low, hi, density, grain, amplitude=None, length=.004, num=10, deviation=1.2):
    """Mono rustle: leaves, straw, loose soil, chalk. The shorter the grain, the drier."""
    r = rng(grain, 12)
    swatch = []
    for k in range(num):
        g = r.uniform(.6, 1.6) * length
        f = np.exp(r.uniform(np.log(low), np.log(hi)))
        x = loc(smooth_noise(g * 5, grain * 31 + k) * np.exp(-t_(g * 5) / g), max(60, f * .65), f * 1.4, 2)
        swatch.append(x / (np.sqrt(np.sum(x ** 2)) + 1e-9) * (low / f) ** .8)  # the higher the grain, the lighter, like any real object
    return falling_grains(round(d * SR), density, swatch, grain, amplitude, deviation, 0).sum(0)


def slow_curve(d, grain, quickness=.4, low_part=.35):
    """Slow random curve within [low_part, 1]: wind, crowds."""
    m = max(4, int(d * quickness) + 4)
    p = rng(grain, 13).uniform(0, 1, m)
    u = np.arange(round(d * SR)) / SR * quickness + .5
    i = u.astype(int)
    f = (1 - np.cos(np.pi * (u - i))) / 2
    return low_part + (1 - low_part) * (p[i % m] * (1 - f) + p[(i + 1) % m] * f)


def pan(x, p):
    """Place a mono array from left (-1) to right (1), preserving energy."""
    a = np.pi / 4 * (1 + np.clip(p, -1, 1))
    return np.stack([np.cos(a) * x, np.sin(a) * x]) * np.sqrt(2) * .7071


@lru_cache(maxsize=16)
def _ir(span_seconds, bright, grain):
    r = rng(grain, 14)
    n = round(span_seconds * 1.15 * SR)
    t = np.arange(n) / SR
    y = np.zeros((2, n))
    for low, hi, factor in ((90, 500, 1.0), (500, 2000, .85), (2000, 9000, .45 * bright)):  # high frequencies die first, like a real room
        y += np.stack([loc(r.standard_normal(n), low, hi, 1) for _ in range(2)]) * np.exp(-6.9 * t / (span_seconds * (.4 + .6 * factor))) * factor
    y[:, : round(.009 * SR)] = 0
    for k in range(6):  # a few early reflections
        y[k % 2, round(SR * r.uniform(.009, .045))] += 6 * r.choice([-1, 1]) * .8 ** k
    return y / np.sqrt((y ** 2).sum(1, keepdims=True))


# room: (reverb seconds, brightness, wet share, seed)
ROOM_ACOUSTICS = {"outside": (.35, .5, .07, 5), "mountain": (1.3, .4, .13, 3), "forest": (.8, .5, .14, 4), "cave": (1.25, .9, .28, 4), "kitchen": (.32, .7, .16, 3), "yard": (.45, .5, .09, 3), "music": (.95, .9, .2, 3)}


def reverb(x, place):
    """Put a sound in a place. `x` is (2, n); length is unchanged."""
    span_seconds, bright, wetness, seed = ROOM_ACOUSTICS[place]
    ir = _ir(span_seconds, bright, seed * 7 + round(span_seconds * 100))
    return x + wetness * np.stack([fftconvolve(x[k] * .75 + x[1 - k] * .25, ir[k])[: x.shape[1]] for k in (0, 1)])


# ------------------------------------------------------------------ loudness measurement (ITU-R BS.1770, at 48 kHz)
def k_weight(x):
    x = lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, .73248077421585], x)
    return lfilter([1, -2, 1], [1, -1.99004745483398, .99007225036621], x)


def lufs(x):
    """Gated integrated loudness of (2, n)."""
    x = np.atleast_2d(x)
    b, h = round(.4 * SR), round(.1 * SR)
    e = sum(np.cumsum(np.r_[0, k_weight(c) ** 2]) for c in x)
    if len(e) - 1 < b:
        z = np.array([e[-1] / max(1, len(e) - 1)])
    else:
        i = np.arange(0, len(e) - b, h)
        z = (e[i + b] - e[i]) / b
    loudness_db = lambda q: -.691 + 10 * np.log10(np.mean(q) + 1e-12)
    z = z[z > 10 ** ((-70 + .691) / 10)]
    if not len(z):
        return -70.0
    z = z[-.691 + 10 * np.log10(z) > loudness_db(z) - 10]
    return float(loudness_db(z))


def true_peak(x):
    """True peak (dBTP): measured on a 4x oversampled signal."""
    return float(20 * np.log10(max(np.abs(resample_poly(c, 4, 1)).max() for c in np.atleast_2d(x)) + 1e-9))


def short_term_loudness(x, d=.05):
    """Loudest level within a `d`-second window, K-weighted, in dB."""
    y = k_weight(np.r_[x, np.zeros(round(d * SR))]) ** 2
    return float(10 * np.log10(uniform_filter1d(y, round(d * SR), mode="constant").max() + 1e-12))


def set_peak_loudness(x, db, ceiling=-6.0):
    """Scale a short sound so its loudest point reaches `db`; sharp peaks stay under `ceiling` dBFS."""
    g = db - short_term_loudness(x)
    return x * 10 ** (min(g, ceiling - 20 * np.log10(np.abs(x).max() + 1e-9)) / 20)


def set_ambience_loudness(x, db):
    """Scale an ambience (2, n) so its average loudness reaches `db`."""
    e = sum(np.mean(k_weight(c) ** 2) for c in x)
    return x * 10 ** ((db + .691 - 10 * np.log10(e + 1e-14)) / 20)


def peak_curve(x):
    """True peak around each sample of (2, n)."""
    return np.max([np.abs(resample_poly(c, 4, 1)).reshape(-1, 4).max(1) for c in x], axis=0)


def limit_peaks(x, ceiling=-1.5, p=None):
    """Look-ahead limiter, 4 ms ahead, 120 ms release; works on true peak (`p`, reused if already measured), so no distortion or inter-sample overs."""
    T = 10 ** ((ceiling - .15) / 20)
    n = x.shape[1]
    p = peak_curve(x) if p is None else p
    g = np.minimum(1, T / np.maximum(p, 1e-9))
    w = round(.004 * SR)
    g = -maximum_filter1d(-g, 2 * w + 1)
    reversed_gain = 1 - g[::40]
    a = np.exp(-40 / (.12 * SR))
    out = np.empty_like(reversed_gain)
    s = 0.0
    for i, v in enumerate(reversed_gain):
        s = max(v, s * a)
        out[i] = s
    g = np.minimum(g, 1 - np.interp(np.arange(n), np.arange(len(out)) * 40, out))
    return x * uniform_filter1d(g, w)


# ------------------------------------------------------------------ wood, bamboo, stoneware, terracotta
def wood_knock(f=600.0, damping=.09, hardness=3500, grain=1, d=.35):
    """Wood knock: a few inharmonic modes, very fast decay."""
    r = rng(grain, 21)
    m = [(f * k * r.uniform(.985, 1.015), damping * h, a) for k, h, a in ((1, 1, 1), (2.42, .55, .5), (3.9, .35, .3), (5.6, .22, .16))]
    return edge_line(loc(resonate(excite(hardness, grain), m, d), f * .5, None, 1), .0008)


def bamboo(f=420.0, grain=1, d=.5):
    """Hollow bamboo tube: the air column (round, longer ring) plus the bamboo wall (dry)."""
    m = [(f, .42, 1), (f * 2.02, .18, .22), (f * 3.35, .045, .4), (f * 5.2, .03, .28), (f * 7.7, .02, .2)]
    return edge_line(resonate(excite(4200, grain), m, d), .0008)


def jar(f=130.8, width=1.0, grain=1, vigor=1.0):
    """The clay water jar, the ogre's instrument. `width` 1: empty jar, a resonant 'oom'; 0: full of water, a short round 'bup'.
    Always adds a hand-on-jar-mouth slap layer at 250–600 Hz, because phone speakers cannot reproduce the low note."""
    damping = .28 + .85 * width
    d = damping + .15
    m = [(f, damping, 1), (f * 2, damping * .6, .42), (f * 3.02, damping * .35, .3), (f * 4.6, .12, .1 + .1 * width), (f * 7.1, .07, .07 * width)]
    y = resonate(excite(500 + 300 * vigor, grain, .03), m, d)
    y /= np.abs(y).max()
    slap = loc(smooth_noise(d, grain + 3), 220, 750, 1) * np.exp(-t_(d) / .016)
    return edge_line(y + .5 * slap / np.abs(slap).max(), .003, .08)


def stoneware_bowl(f=980.0, grain=1, decay_s=.12, d=.5):
    """Thick stoneware bowl: dull, warm, does not ring like a glass. `decay_s` is the decay in seconds (short when held)."""
    m = [(f, decay_s, 1), (f * 1.51, decay_s * .8, .6), (f * 2.6, decay_s * .5, .45), (f * 3.9, decay_s * .3, .25), (f * .52, decay_s * .4, .4)]
    return edge_line(resonate(excite(5200, grain), m, d), .0006)


def horn(f=700.0, grain=1):
    """Two pieces of horn knocked together: denser than wood, with a core."""
    m = [(f, .24, 1), (f * 1.93, .12, .55), (f * 3.1, .04, .35), (f * 4.4, .02, .2)]
    return edge_line(resonate(excite(3000, grain), m, .4), .0008)


def creak(d, f0, f1, grain=1, trunk=(420, 930, 1700)):
    """Creaking bamboo and wood: stick-slip, each slip exciting the wooden body."""
    r = rng(grain, 22)
    n = round(d * SR)
    x = np.zeros(n)
    s = 0.0
    while s < d - .004:
        x[int(s * SR)] = r.uniform(.5, 1)
        u = s / d
        s += 1 / ((f0 + (f1 - f0) * u) * r.uniform(.86, 1.16))
    x = lfilter([1], [1, -.55], x)
    y = resonate(x, [(f * r.uniform(.97, 1.03), .03 + .02 * (k == 0), 1 / (k + 1)) for k, f in enumerate(trunk)], d)
    return edge_line(y * np.sin(np.pi * np.clip(t_(d) / d, 0, 1)) ** .5, .02, .05)


# ------------------------------------------------------------------ earth, footsteps
def thud(f0=88, f1=50, d=.32, softness=.012, grain=1):
    """Heavy core: like punching a damp sandbag. Fades in over `softness` seconds, so heavy without jolting."""
    t = t_(d)
    p = TAU * np.cumsum(f1 + (f0 - f1) * np.exp(-t / .05)) / SR
    y = np.sin(p) * np.exp(-t / .075) + .45 * np.sin(2.02 * p + .4) * np.exp(-t / .045)
    b = smooth_noise(d, grain, 110, 420, 1)
    y = y / np.abs(y).max() + .8 * b / np.abs(b).max() * np.exp(-t / .04)
    return edge_line(np.tanh(1.9 * y), softness, .06)  # soft clip to add harmonics: small speakers cannot play 60 Hz, but the ear reconstructs it from the harmonics


PRESETS = {  # ground layer: (low, high, grains per second, seconds per grain, loudness)
    "grass": (1800, 6500, 420, .003, .30), "leaf_ink": (900, 5200, 520, .005, .42), "ground": (300, 1800, 260, .006, .30),
    "ground_hum": (180, 1100, 200, .009, .34), "leaf_wet": (400, 2200, 240, .008, .26), "wood": (250, 900, 60, .01, .2),
}


def ogre_step(surface="ground", grain=1, dreaminess=0.0):
    """Ogre footstep: a heavy core, then the ground giving way under the foot. `dreaminess` 1 is walking in a dream."""
    low, hi, md, length, size = PRESETS[surface]
    d = .5
    r = rng(grain, 23)
    y = thud(84 * r.uniform(.94, 1.06), 48, d, .012 + .03 * dreaminess, grain)
    m = rustle(d, low, hi, md, grain, breakpoints(d, (0, .3), (.03, 1), (.12, .5), (.35, 0)), length)
    return edge_line(y / np.abs(y).max() * (1 - .45 * dreaminess) + size * m / (np.abs(m).max() + 1e-9), .008 + .02 * dreaminess, .1)


def farmer_step(surface="ground", grain=1):
    """The old man's bare feet: just the ground and a little skin."""
    low, hi, md, length, _ = PRESETS[surface]
    d = .16
    m = rustle(d, low, hi, md * 1.4, grain, breakpoints(d, (0, .5), (.02, 1), (.09, .3), (.16, 0)), length * .8)
    b = smooth_noise(d, grain + 9, 140, 480, 1) * np.exp(-t_(d) / .018)
    return edge_line(m / (np.abs(m).max() + 1e-9) + .8 * b / np.abs(b).max(), .004, .04)


def hoe(grain=1):
    """Hoe blade biting into soil: dense earth, the steel rings briefly before the soil holds it."""
    d = .4
    ground = rustle(d, 250, 2600, 700, grain, breakpoints(d, (0, 1), (.03, .8), (.12, .15), (.4, 0)), .005)
    steel = resonate(excite(6000, grain), [(1720, .07, 1), (2930, .05, .7), (4410, .03, .4)], d)
    y = thud(130, 72, d, .004, grain)
    return edge_line(y / np.abs(y).max() + .5 * ground / np.abs(ground).max() + .1 * steel / np.abs(steel).max(), .002, .08)


def loose_soil(d=.5, grain=1):
    return edge_line(rustle(d, 250, 2200, 90, grain, breakpoints(d, (0, 1), (d, .1)), .009, deviation=1.6), .01, .1)


def rolling_pebbles(d=.9, grain=1, md=26):
    """A few pebbles rolling: each contact is a small stone knock."""
    r = rng(grain, 24)
    swatch = [resonate(excite(5000, grain + k), [(r.uniform(900, 2600), .03, 1), (r.uniform(2600, 5200), .018, .6)], .08) for k in range(9)]
    return edge_line(falling_grains(round(d * SR), md, swatch, grain, breakpoints(d, (0, .4), (.25 * d, 1), (d, .1)), 1.4, 0).sum(0), .01, .1)


def plough_soil(d=2.0, grain=1):
    """Five fingers ploughing damp soil: five cracking furrows at once, low and smooth."""
    b = breakpoints(d, (0, 0), (.25, 1), (d - .3, .9), (d, 0))
    x = sum(rustle(d, 160 * k, 900 * k, 150, grain + round(k * 10), b, .012) for k in (1, 1.25, 1.6))
    tr = smooth_noise(d, grain + 5, 60, 190) * slow_curve(d, grain, 5, .5) * b
    return edge_line(x / np.abs(x).max() + .5 * tr / np.abs(tr).max(), .05, .2)


# ------------------------------------------------------------------ straw, leaves, cloth, conical hat
def leaf(d=.4, grain=1, md=340, thick=0.0):
    """Rustling leaves. `thick` 1 is a big heap of leaves."""
    b = np.sin(np.pi * np.linspace(0, 1, 200)) ** .7 * (.4 + .6 * slow_curve(1, grain, 9, .1)[:: SR // 200][:200])
    y = rustle(d, 1100 - 600 * thick, 5200 - 1900 * thick, md, grain, b, .0035 + .003 * thick)
    return edge_line(y, .015, .05)


def straw(d=.4, grain=1, md=500, envelope=None):
    return edge_line(rustle(d, 1700, 6800, md, grain, np.asarray(envelope) if envelope is not None else np.sin(np.pi * np.linspace(0, 1, 99)), .0018, deviation=1.6), .01, .04)


def cloth(d=.3, grain=1, kind="claw"):
    """Cloth of a farmer's loose cotton shirt. `kind`: "claw" is a hand stroking it, "beat" a single flap like a flag."""
    if kind == "beat":
        x = smooth_noise(d, grain, 160, 1100, 2) * np.exp(-t_(d) / .035)
        y = smooth_noise(d, grain + 1, 900, 3000, 2) * np.exp(-t_(d) / .02)
        return edge_line(x / np.abs(x).max() + .5 * y / np.abs(y).max(), .006, .05)
    x = smooth_noise(d, grain, 500, 2400, 2) * slow_curve(d, grain, 26, .25) * np.sin(np.pi * t_(d) / d) ** .8
    return edge_line(x, .02, .05)


def hat(grain=1, vigor=1.0):
    """Conical hat landing on the head: a dry-leaf thud, with the hollow crown ringing along."""
    d = .3
    x = resonate(excite(1500 + 900 * vigor, grain, .03), [(330, .05, 1), (610, .04, .8), (1040, .03, .5), (1900, .02, .3)], d)
    y = straw(d, grain, 420, breakpoints(d, (0, 1), (.05, .5), (.2, 0)))
    return edge_line(x / np.abs(x).max() + .3 * y / (np.abs(y).max() + 1e-9), .003, .05)


def whoosh(d=.35, f0=350, f1=1400, grain=1):
    """Something whooshing past: wind only, the filter band sliding with speed."""
    n = 6
    y = np.zeros(round(d * SR))
    u = t_(d) / d
    x = smooth_noise(d, grain)
    for k in range(n):
        f = f0 * (f1 / f0) ** (k / (n - 1))
        y += loc(x, f * .75, f * 1.35, 1) * np.exp(-((u * (n - 1) - k) / 1.1) ** 2)
    return edge_line(y * np.sin(np.pi * u) ** 1.2, .02, .06)


def breath_gust(d=.7, grain=1):
    """A big gust of breath blowing the hat away: warm wind, flapping cloth."""
    b = breakpoints(d, (0, 0), (.06, 1), (.25, .7), (d, 0))
    x = smooth_noise(d, grain, 150, 1100, 2) * b * slow_curve(d, grain, 14, .5)
    return edge_line(x, .03, .1)


def wing_flaps(num=6, grain=1, slowdown=1.06):
    r = rng(grain, 25)
    ds, s = [], 0.0
    for k in range(num):
        d = .07
        x = loc(smooth_noise(d, grain * 9 + k), 220, 1500, 2) * np.sin(np.pi * t_(d) / d) ** 2
        ds.append((s, x * r.uniform(.7, 1) * .9 ** k))
        s += .078 * slowdown ** k * r.uniform(.94, 1.06)
    return edge_line(mix_down(ds), .004, .03)


def leaf_twang(f=190, grain=1, d=.5):
    """A drooping leaf springing upright: the stalk twangs like a ruler on a desk edge, rising then dying, with leaf rustle."""
    t = t_(d)
    fr = f * (1 + .9 * (1 - np.exp(-t / .12)))
    p = TAU * np.cumsum(fr) / SR
    x = (np.sin(p) + .5 * np.sin(2 * p) + .35 * np.sin(3 * p) + .2 * np.sin(5 * p)) * np.exp(-t / .1) * (1 + .5 * np.sin(TAU * 27 * t))
    y = leaf(.3, grain, 700)
    return edge_line(mix_down([(0, x), (.01, 1.1 * y / np.abs(y).max())], d), .006, .08)


def leaf_slip(d=.28, grain=1):
    """Hands slipping off the turnip leaves."""
    t = t_(d)
    x = smooth_noise(d, grain, 700, 3400, 2) * (1 + .8 * np.sign(np.sin(TAU * np.cumsum(70 + 160 * t / d) / SR))) * breakpoints(d, (0, .2), (.12, 1), (d, 0))
    return edge_line(x, .02, .04)


def chew(num=4, grain=1, crispness=1.0, timing=.27):
    """Chewing leaves: many tiny cracks per bite, muffled by the cheeks."""
    r = rng(grain, 26)
    ds = []
    for k in range(num):
        x = rustle(.13, 500, 2600 + 2200 * crispness, 420, grain * 7 + k, breakpoints(.13, (0, .6), (.03, 1), (.13, 0)), .003, deviation=1.7)
        ds.append((k * timing * r.uniform(.96, 1.04), x * r.uniform(.75, 1)))
    return edge_line(loc(mix_down(ds), 250, 5200, 1), .006, .03)


# ------------------------------------------------------------------ water
def bubble(f, d=None, up_=.6):
    """One underwater air bubble (Minnaert): a fast-decaying sine, rising as the bubble surfaces. Every water sound is a sum of these."""
    d = d or min(.12, 26 / f + .012)
    t = t_(d)
    return edge_line(np.sin(TAU * f * (t + up_ * t * t / (2 * d))) * np.exp(-t * 5.5 / d), .0006, .004)


def _sample_bubbles(low, hi, num, grain):
    r = rng(grain, 31)
    f = np.exp(r.uniform(np.log(low), np.log(hi), num))
    return [bubble(q) * (low / q) ** .45 for q in f]


def water_drop(f=900, grain=1):
    """A drop hitting water: a 'tick' on the surface, then a 'plop' bubble."""
    r = rng(grain, 32)
    x = smooth_noise(.006, grain, 2500, 9000, 1) * np.exp(-t_(.006) / .0015)
    return mix_down([(0, .25 * x / np.abs(x).max()), (.012 * r.uniform(.8, 1.3), bubble(f * r.uniform(.95, 1.05), .07))], .12)


def pot_plop(grain=1):
    """A turnip sliding gently into the pot: a round 'bloop', no splash."""
    return edge_line(mix_down([(0, .35 * bubble(210, .2, .3)), (.035, bubble(265, .24, .9)), (.15, .3 * bubble(520, .08)), (.21, .2 * bubble(690, .07))], .42), .006, .06)


def pour_water(d=2.0, grain=1, f0=420, f1=230, envelope=None):
    """Water pouring from the jar mouth: bubbles thicken, the jar resonance slides from `f0` down to `f1` as it empties."""
    n = round(d * SR)
    b = np.interp(np.linspace(0, 1, 200), *zip(*(envelope or ((0, 0), (.12, .5), (.4, 1), (.85, .9), (1, 0)))))
    x = falling_grains(n, 520, _sample_bubbles(380, 2600, 26, grain), grain, b, .9, 0).sum(0)
    k = smooth_noise(d, grain, 500, 3200, 2) * np.interp(np.linspace(0, 1, n), np.linspace(0, 1, 200), b)
    y = np.zeros(n)
    for i in range(5):  # jar cavity: five resonance stages cross-fading
        u = np.exp(-((np.linspace(0, 4, n) - i) / .7) ** 2)
        f = f0 * (f1 / f0) ** (i / 4)
        y += resonate(x, [(f, .06, 1), (f * 2.7, .03, .4)], d) * u
    return edge_line(x / np.abs(x).max() + .07 * k / np.abs(k).max() + .6 * y / np.abs(y).max(), .05, .15)


def slosh_water(d=.6, grain=1, in_jar=True):
    """Water sloshing once in a full jar: dull and heavy."""
    b = np.sin(np.pi * np.linspace(0, 1, 99)) ** 1.5
    x = falling_grains(round(d * SR), 170, _sample_bubbles(150, 900, 16, grain), grain, b, 1, 0).sum(0)
    s = smooth_noise(d, grain, 200, 1200, 1) * np.sin(np.pi * t_(d) / d) ** 2
    y = x / np.abs(x).max() + .35 * s / np.abs(s).max()
    if in_jar:
        z = resonate(y, [(140, .12, 1), (290, .08, .5)], d)
        y = y * .7 + z / np.abs(z).max()
    return edge_line(y, .03, .1)


def fish_thrash(d=.5, grain=1):
    """A fish thrashing: water flung, then crackling bubbles."""
    s = smooth_noise(d, grain, 500, 3600, 2) * breakpoints(d, (0, 0), (.03, 1), (.12, .3), (d, 0))
    x = falling_grains(round(d * SR), 260, _sample_bubbles(500, 3200, 18, grain), grain, breakpoints(d, (0, .2), (.08, 1), (d, .05)), 1, 0).sum(0)
    return edge_line(.45 * s / np.abs(s).max() + x / np.abs(x).max(), .008, .1)


def wade(d=.8, grain=1):
    """Thighs pushing slowly through water: the water mass piles up, then closes."""
    s = smooth_noise(d, grain, 120, 900, 1) * breakpoints(d, (0, 0), (.3 * d, 1), (d, 0)) * slow_curve(d, grain, 9, .4)
    x = falling_grains(round(d * SR), 200, _sample_bubbles(170, 1100, 18, grain), grain, breakpoints(d, (0, 0), (.45 * d, 1), (d, .1)), 1, 0).sum(0)
    return edge_line(.6 * s / np.abs(s).max() + x / np.abs(x).max(), .08, .2)


def mud_squelch(grain=1):
    """Mud clinging to a heel, then letting go."""
    d = .24
    t = t_(d)
    x = smooth_noise(d, grain, 250, 1400, 1) * breakpoints(d, (0, 0), (.07, .7), (.1, 0), (d, 0))
    return edge_line(mix_down([(0, x / np.abs(x).max() * .5), (.095, bubble(330, .09, 1.6))], d) * (1 - .3 * t / d), .015, .04)


def dipper(d=.55, grain=1):
    """Rice sliding from a ladle into water: small high grains, a light patter, tiny bubbles underneath."""
    b = np.sin(np.pi * np.linspace(0, 1, 99)) ** .6
    r = rng(grain, 33)
    swatch = [resonate(excite(9000, grain + k, .004), [(r.uniform(3200, 8200), .008, 1)], .02) for k in range(10)]
    x = falling_grains(round(d * SR), 900, swatch, grain, b, 1, 0).sum(0)
    y = falling_grains(round(d * SR), 260, _sample_bubbles(1400, 4200, 14, grain), grain + 1, b, .8, 0).sum(0)
    return edge_line(x / np.abs(x).max() + .8 * y / np.abs(y).max(), .02, .1)


def ladle(grain=1):
    """A spoon of porridge into a bowl: thick, slow."""
    return edge_line(mix_down([(0, .5 * slosh_water(.3, grain, False)), (.13, bubble(300, .13, .5)), (.24, .5 * bubble(410, .09))], .42), .02, .06)


# ------------------------------------------------------------------ film-specific sounds
def root_snap(grain=1):
    """The 'snap' of a tuft of roots: tiny as a thread snapping, with a miniature string note."""
    y = pluck_string(520, .16, .5, grain, .75) * np.exp(-t_(.16) / .03)
    x = smooth_noise(.012, grain, 1500, 7000, 1) * np.exp(-t_(.012) / .002)
    return edge_line(mix_down([(0, .7 * x / np.abs(x).max()), (.002, y)], .18), .001, .04)


def root_pop(f=330, grain=1):
    """A root popping out of the ground: air rushing into the hole."""
    d = .16
    t = t_(d)
    x = np.sin(TAU * np.cumsum(f * (1 + 1.6 * t / .06) * (t < .06) + f * 2.6 * (t >= .06)) / SR) * np.exp(-t / .03)
    return edge_line(x + .35 * loose_soil(d, grain) / 1.0, .002, .04)


def head_bonk(f=640, grain=1):
    """A mango dropping on a head: small and round, like a wooden fish block."""
    m = [(f, .3, 1), (f * 1.62, .1, .28), (f * 2.7, .03, .12), (f * .5, .08, .3)]
    return edge_line(resonate(excite(1300, grain, .02), m, .4), .0015, .08)


def tap_turnip(grain=1):
    """A finger tapping a turnip: solid, short."""
    return edge_line(resonate(excite(1400, grain), [(255, .05, 1), (540, .035, .6), (890, .02, .3)], .16), .001, .03)


def flop_down(grain=1):
    """The ogre flopping down: the soft bulk hits first, the ground shakes after."""
    d = .7
    a = thud(96, 42, d, .016, grain)
    m = smooth_noise(d, grain, 90, 700, 1) * np.exp(-t_(d) / .06)
    v = loose_soil(.6, grain + 2)
    return edge_line(mix_down([(0, a / np.abs(a).max()), (0, .4 * m / np.abs(m).max()), (.05, .16 * v / np.abs(v).max())], d), .012, .15)


def portion(d=.4, grain=1, f=2600):
    """Chalk dragged on stone: grainy from stick-slip, as long as the stroke."""
    x = smooth_noise(d, grain, f * .55, f * 1.5, 2)
    g = rustle(d, f * .7, f * 2.2, 700, grain, None, .0014)
    b = slow_curve(d, grain, 11, .35) * np.sin(np.pi * t_(d) / d) ** .35
    return edge_line((.5 * x / np.abs(x).max() + g / np.abs(g).max()) * b, .015, .04)


def back_scratch(d=.22, grain=1):
    """Back scratching: claws rasping on dry bark."""
    x = smooth_noise(d, grain, 500, 2400, 2) * (1 + .9 * np.sign(np.sin(TAU * 62 * t_(d) + rng(grain).uniform(0, 6))))
    return edge_line(x * np.sin(np.pi * t_(d) / d) ** .7, .012, .03)


def slap(grain=1):
    """A hand touching skin: very quiet."""
    d = .07
    return edge_line(smooth_noise(d, grain, 200, 1100, 1) * np.exp(-t_(d) / .012), .003, .02)


def held_sneeze(d=1.9, grain=1, f=128.0):
    """The ogre holding back a sneeze, from the first gasp: a sharp inhale (0 s), a louder one (.2), lips clamp (.36), then trapped breath trembling 11 times a second, thickening to the end."""
    def hit(k, length, size):
        t = t_(length)
        x = smooth_noise(length, grain + k, 500, 2300, 1)
        y = resonate(x, [(620, .012, 1), (1180, .009, .6)], length)
        b = (t / length) ** 1.3 * (1 - np.exp(-(length - t) / .012))  # thickens, then cuts off as if yanked
        return size * edge_line((.5 * x / np.abs(x).max() + y / np.abs(y).max()) * b, .015, .012)

    t = t_(.12)
    lip_clamp = np.sin(TAU * np.cumsum(120 + 110 * np.exp(-t / .02)) / SR) * np.exp(-t / .03) + .5 * loc(smooth_noise(.12, grain + 5), 150, 700, 1) * np.exp(-t / .012)
    r = max(.2, d - .55)
    t = t_(r)
    fr = f * (1 + .22 * t / r + .02 * np.sin(TAU * 11 * t))
    p = TAU * np.cumsum(fr) / SR
    x = np.sin(p) + .8 * np.sin(2 * p + 1) + .5 * np.sin(3 * p + 2) + .2 * np.sin(4 * p)
    x = loc(x, None, 700, 1) + .5 * smooth_noise(r, grain + 9, 220, 800, 1)  # lips closed: only the muffled part is heard
    x *= (.45 + .55 * np.sin(TAU * 11 * t) ** 2) * breakpoints(r, (0, 0), (.15, .35), (r * .92, 1), (r, 0))
    return mix_down([(0, hit(1, .15, .45)), (.2, hit(2, .15, .8)), (.36, edge_line(lip_clamp / np.abs(lip_clamp).max(), .003, .04)), (.55, .3 * edge_line(x / np.abs(x).max(), .05, .06))], d)


def basket_drop(grain=1):
    """The basket dropping into the ogre's lap: a snug 'whump' like lidding a jar."""
    x = thud(150, 105, .35, .02, grain)
    y = straw(.3, grain, 300)
    return edge_line(mix_down([(0, x / np.abs(x).max()), (0, .25 * y / np.abs(y).max())], .4), .02, .1)


def push_basket(d=.8, grain=1):
    """Pushing a straw basket across planks: straw rustling, its bottom dragging on wood."""
    b = np.sin(np.pi * np.linspace(0, 1, 99)) ** .6
    g = smooth_noise(d, grain, 130, 620, 1) * slow_curve(d, grain, 18, .3) * np.sin(np.pi * t_(d) / d) ** .7
    r = straw(d, grain, 420, b)
    return edge_line(g / np.abs(g).max() + .5 * r / np.abs(r).max(), .04, .1)


def door_latch(grain=1):
    """Wooden latch lifted, the hinge gives one short creak."""
    return edge_line(mix_down([(0, .8 * wood_knock(380, .06, 2200, grain)), (.1, .5 * wood_knock(300, .05, 1800, grain + 1)), (.17, 2.2 * creak(.42, 62, 105, grain))], .65), .002, .06)


def jar_echo(f=130.8, d=.9, grain=1):
    """The part of a growling belly audible on small speakers: the empty jar resonating along, with no strike."""
    t = t_(d)
    shake = 1 + .035 * np.sin(TAU * 7.3 * t) + .05 * np.exp(-t / .1)
    p = TAU * np.cumsum(f * shake) / SR
    x = sum(a * np.sin(k * p + k) for k, a in ((1, .5), (2, 1), (3, .7), (4, .3), (5, .2)))
    b = falling_grains(len(t), 34, _sample_bubbles(210, 620, 12, grain), grain, None, 1, 0).sum(0)
    return edge_line((x * (.6 + .4 * np.sin(TAU * 13 * t + 2 * np.sin(TAU * 2.1 * t))) + 1.2 * b / (np.abs(b).max() + 1e-9)) * np.sin(np.pi * np.minimum(1, t / d)) ** .8, .04, .15)


# ------------------------------------------------------------------ birds and animals
def sparrow_chirp(f=3600, grain=1):
    """One sparrow chirp: glides up then down in 60–90 ms."""
    r = rng(grain, 41)
    d = r.uniform(.06, .095)
    u = t_(d) / d
    fr = f * r.uniform(.92, 1.08) * (1 + .28 * np.sin(np.pi * u ** .7) - .22 * u)
    p = TAU * np.cumsum(fr) / SR
    return edge_line((np.sin(p) + .22 * np.sin(2 * p)) * np.sin(np.pi * u) ** .8, .005, .015)


def bird_sing(note_pitch=(84, 88, 93, 86), grain=1, timing=.29, pitch_shift=0):
    """The bird on the hat sings four notes to the old man's whistled tune: each slides into its note with a trilled tail."""
    ds = []
    for k, m in enumerate(note_pitch):
        d = timing * (.78 if k < len(note_pitch) - 1 else 1.25)
        t = t_(d)
        f = 440 * 2 ** ((m + pitch_shift - 69) / 12) * (1 - .16 * np.exp(-t / .018)) * (1 + .02 * np.sin(TAU * 31 * t) * np.minimum(1, t / .1))
        p = TAU * np.cumsum(f) / SR
        ds.append((k * timing, edge_line((np.sin(p) + .13 * np.sin(2 * p) + .04 * np.sin(3 * p)) * breakpoints(d, (0, 0), (.02, 1), (d * .6, .75), (d, 0)), .006, .03)))
    return mix_down(ds)


def spotted_dove(grain=1, f=440):
    """A distant spotted dove: coo-coo… coo."""
    ds = []
    for a, d, k, size in ((0, .2, 1.05, .7), (.27, .42, 1.0, 1), (.85, .3, .94, .75)):
        t = t_(d)
        p = TAU * np.cumsum(f * k * (1 + .05 * np.sin(np.pi * t / d)) * (1 + .012 * np.sin(TAU * 24 * t))) / SR
        ds.append((a, size * edge_line((np.sin(p) + .12 * np.sin(2 * p)) * np.sin(np.pi * t / d) ** .6, .03, .06)))
    return mix_down(ds)


def rooster_crow(grain=1):
    """A very distant rooster: cock-a-doodle-doo."""
    ds = []
    for a, d, f0, f1 in ((0, .16, 480, 610), (.22, .17, 700, 760), (.44, .3, 860, 800), (.78, .72, 790, 520)):
        t = t_(d)
        p = TAU * np.cumsum(f0 + (f1 - f0) * (t / d) ** 1.5) / SR
        x = sum(np.sin(k * p) / k ** .6 for k in range(1, 9))
        ds.append((a, edge_line(resonate(x, [(900, .008, 1), (1900, .006, .7)], d), .02, .08)))
    return loc(mix_down(ds), 300, 2600, 1)


# ------------------------------------------------------------------ instruments
def hz(item_name):
    """'c5' → Hz."""
    return 440 * 2 ** (({"c": 0, "d": 2, "e": 4, "g": 7, "a": 9}[item_name[0]] + 12 * (int(item_name[1]) + 1) - 69) / 12)


@lru_cache(maxsize=512)
def pluck_string(f, d, bright, grain, keep=.996):
    """Karplus–Strong plucked string, tuned exactly via the fractional part of the delay loop. `bright`: pluck position and pick hardness."""
    P = SR / f - 1.0  # the loss filter [a, 1-2a, a] delays exactly one sample
    n = int(P)
    s = P - n
    a = .06 + .2 * (1 - bright)
    h = np.convolve([a, 1 - 2 * a, a], [1 - s, s])
    r = keep ** (220 / f) if keep > .9 else keep
    target = np.zeros(n + 5)
    target[0] = 1
    target[n:n + 4] -= r * h
    k = rng(grain, round(f)).uniform(-1, 1, n)
    k = lfilter([1 - (1 - bright) * .8], [1, -(1 - bright) * .8], k)
    x = np.zeros(round(d * SR))
    m = max(1, round(n * .17))  # plucked one sixth along the string: the sixth harmonic is missing
    k = k - np.roll(k, m)
    x[: min(n, len(x))] = (k - k.mean())[: len(x)]
    y = lfilter([1], target, x)
    return y / (np.abs(y).max() + 1e-9)


def _bend_string(x, height):
    """String bending: shift pitch along the curve `height` (semitones)."""
    return np.interp(np.cumsum(2 ** (height / 12)) - 1, np.arange(len(x)), x, right=0)


def moon_lute(f, d=.6, grain=1, shake=0.0):
    """Moon lute: silk strings plucked with a pick, flat round body; warm, medium decay. Two strings slightly detuned."""
    D = d + .5
    x = pluck_string(f, D, .5, grain, .9935) + .5 * pluck_string(f * 1.0018, D, .42, grain + 1, .9925)
    t = t_(D)
    if shake:
        x = _bend_string(x, shake * np.sin(TAU * 5.4 * t) * np.clip((t - .1) / .15, 0, 1))
    y = x + 1.1 * resonate(x, [(290, .03, .06), (520, .022, .05), (1150, .012, .03)], D)
    c = wood_knock(1500, .02, 5000, grain, .04)
    y = y / np.abs(y).max()
    y[: len(c)] += .12 * c / np.abs(c).max()
    return edge_line(y * np.where(t < d, 1, np.exp(-(t - d) / .07)), .0012, .1)


def zither(f, d=1.2, grain=1, shake=0.0, slide_up=0.0):
    """Zither: steel strings, bright and ringing; `slide_up` is semitones slid up from below."""
    D = d + .8
    x = pluck_string(f, D, .86, grain, .9978)
    t = t_(D)
    height = shake * np.sin(TAU * 5.8 * t) * np.clip((t - .15) / .2, 0, 1) - slide_up * np.exp(-t / .07)
    x = _bend_string(x, height) if shake or slide_up else x
    y = x + resonate(x, [(240, .05, .03), (610, .03, .025)], D)
    return edge_line(y / np.abs(y).max() * np.where(t < d, 1, np.exp(-(t - d) / .18)), .001, .15)


def bamboo_flute(notes, grain=1):
    """Bamboo flute playing one legato phrase. `notes`: [(second, length, Hz)]; notes slide into each other, vibrato blooms only on long notes, with breath noise."""
    D = max(a + b for a, b, _ in notes) + .15
    n = round(D * SR)
    t = np.arange(n) / SR
    lf, amp_curve, droop = np.full(n, np.log(notes[0][2])), np.zeros(n), np.zeros(n)
    for a, b, f in notes:
        i, j = round(a * SR), min(n, round((a + b) * SR))
        lf[i:] = np.log(f) - .035 * np.exp(-(t[i:] - a) / .02)
        u = (t[i:j] - a)
        amp_curve[i:j] = np.minimum(1, .25 + u / .05) * np.minimum(1, (b - u) / .05 * .8 + .2) * (.82 + .18 * np.sin(np.pi * u / b))
        droop[i:j] = np.clip((u - .22) / .25, 0, 1)
    lf = uniform_filter1d(lf, round(.022 * SR))
    amp_curve = np.maximum(0, uniform_filter1d(amp_curve, round(.014 * SR)))  # the running sum can produce tiny negatives
    f = np.exp(lf) * (1 + .009 * droop * np.sin(TAU * 5.1 * t))
    p = TAU * np.cumsum(f) / SR
    x = np.sin(p) + .32 * amp_curve * np.sin(2 * p + .3) + .13 * amp_curve ** 2 * np.sin(3 * p) + .05 * np.sin(4 * p)
    w = rng(grain, 51).standard_normal(n)
    steam = loc(w, 900, 6500, 1) * .05 + .5 * loc(w * np.sin(p), None, 5000, 1) * .09
    return edge_line((x * (1 + .1 * droop * np.sin(TAU * 5.1 * t + .6)) * amp_curve + steam * amp_curve ** .6), .02, .08)


def wooden_clapper(grain=1):
    """Wooden clapper: two pieces of hardwood, a crisp 'tock'."""
    m = [(1180, .09, 1), (2310, .06, .7), (3650, .02, .35)]
    return edge_line(resonate(excite(6500, grain), m, .2), .0006)


def drum(f=165, grain=1, d=.35):
    """Small drum: skin head (circular modes 1, 1.59, 2.14, 2.3), slight pitch drop."""
    t = t_(d)
    r = 1 + .18 * np.exp(-t / .02)
    x = sum(a * np.sin(TAU * np.cumsum(f * k * r) / SR) * np.exp(-t * h) for k, a, h in ((1, 1, 13), (1.59, .5, 20), (2.14, .3, 28), (2.3, .22, 32)))
    b = smooth_noise(d, grain, 400, 2600, 1) * np.exp(-t / .008)
    return edge_line(x + .25 * b / np.abs(b).max(), .002, .06)


# ------------------------------------------------------------------ ambiences: one per place, returns (2, n)
def _both(jaw, grain):
    return np.stack([jaw(grain), jaw(grain + 500)])


def wind_ambience(d, grain=1, low=140, hi=900, low_part=.35):
    g = slow_curve(d, grain, .35, low_part)
    return _both(lambda h: smooth_noise(d, h, low, hi, 1) * g + .5 * smooth_noise(d, h + 1, hi * .8, hi * 2.5, 1) * g ** 3, grain)


def leaf_ambience(d, grain=1, low=1300, hi=6000, md=160):
    """Leaves, straw, rice rustling: grain density follows the same gusts."""
    r = rng(grain, 61)
    swatch = [loc(smooth_noise(.03, grain * 40 + k) * np.exp(-t_(.03) / r.uniform(.002, .007)), f * .7, f * 1.4, 2) * low / f for k, f in enumerate(np.exp(r.uniform(np.log(low), np.log(hi), 16)))]
    return falling_grains(round(d * SR), md, swatch, grain, slow_curve(d, grain, .5, .08)[::480], 1.1, .8)


def _scatter(d, ds):
    """ds: (second, mono array, left-right position)."""
    y = np.zeros((2, round(d * SR)))
    for a, x, p in ds:
        i = round(a * SR)
        x = x[: max(0, y.shape[1] - i)]
        if i >= 0 and len(x):
            y[:, i:i + len(x)] += pan(x, p)
    return y


def sparrow_ambience(d, grain=1, sparseness=1.4):
    r = rng(grain, 62)
    ds, s = [], r.uniform(.1, .6)
    while s < d:
        p, f, size = r.uniform(-.9, .9), r.uniform(3000, 4600), r.uniform(.3, 1)
        for k in range(r.integers(1, 5)):
            ds.append((s + k * r.uniform(.11, .15), size * sparrow_chirp(f, r.integers(1 << 30)), p))
        s += r.exponential(sparseness) + .35
    return reverb(_scatter(d, ds), "forest")


def distant_calls(d, call, moment, p=0.0, pot="forest"):
    """A single distant call (rooster, dove) at the seconds in `moment`."""
    return reverb(_scatter(d, [(a, call(k + 1), p) for k, a in enumerate(moment)]), pot)


def cricket_ambience(d, grain=1, num=5):
    """Crickets: each with its own pitch, rhythm and position; each chirp is three or four wing strokes."""
    r = rng(grain, 63)
    y = np.zeros((2, round(d * SR)))
    t = t_(d)
    for _ in range(num):
        f, nh, ph, wing_strokes = r.uniform(3200, 5100), r.uniform(1.5, 2.6), r.uniform(0, 1), r.integers(3, 5)
        u = (t * nh + ph + .06 * slow_curve(d, r.integers(9999), .5, 0)) % 1
        v = u * 3.2 * wing_strokes
        b = np.where(v < wing_strokes, np.sin(np.pi * (v % 1)) ** 2 * (.5 + .5 * np.floor(v) / wing_strokes), 0)
        x = np.sin(TAU * f * t + .3 * np.sin(TAU * 40 * t)) * b * slow_curve(d, r.integers(9999), .3, .45)
        y += pan(x * r.uniform(.3, 1), r.uniform(-.95, .95))
    return y


def frog_ambience(d, grain=1, num=4, f=1300):
    """Small frogs: each call is a fast pulse train through the vocal sac."""
    r = rng(grain, 64)
    ds = []
    for _ in range(num):
        f0, nh, s, p = f * r.uniform(.7, 1.4), r.uniform(.5, 1.1), r.uniform(0, 1.2), r.uniform(-.9, .9)
        while s < d:
            k = r.uniform(.12, .22)
            t = t_(k)
            x = np.sin(TAU * f0 * (t + .1 * t * t / k)) * (np.sin(TAU * 27 * t) > -.2) * np.sin(np.pi * t / k)
            ds.append((s, loc(x, f0 * .5, f0 * 2.4, 1) * r.uniform(.4, 1), p))
            s += r.uniform(.7, 1.3) / nh
    return reverb(_scatter(d, ds), "yard")


def grasshopper_ambience(d, grain=1):
    """Harvest-season grasshoppers: dry, high, buzzing in bouts."""
    r = rng(grain, 65)
    t = t_(d)
    y = np.zeros((2, len(t)))
    for _ in range(4):
        x = smooth_noise(d, r.integers(1 << 30), r.uniform(5200, 6400), r.uniform(7800, 9800), 2) * (.5 + .5 * np.sin(TAU * r.uniform(17, 26) * t)) ** 2
        y += pan(x * slow_curve(d, r.integers(9999), .7, 0) ** 1.6, r.uniform(-.9, .9))
    return y


def bg_stream(d, grain=1, size=1.0):
    """Stream: bubbles of all sizes, thin water sliding over stones."""
    n = round(d * SR)
    x = falling_grains(n, 420 * size, _sample_bubbles(320, 2800, 40, grain), grain, slow_curve(d, grain, 2.5, .45)[::480], 1.0, .85)
    s = _both(lambda h: smooth_noise(d, h, 500, 3800, 1), grain)
    return x / x.std() + .22 * s / s.std()


def dripping_ambience(d, grain=1, md=.8, low=700, hi=1700, pot="yard"):
    r = rng(grain, 66)
    ds, s = [], r.exponential(.5 / md)
    while s < d:
        ds.append((s, water_drop(r.uniform(low, hi), r.integers(1 << 30)) * r.uniform(.4, 1), r.uniform(-.8, .8)))
        s += r.exponential(1 / md) + .08
    return reverb(_scatter(d, ds), pot)


def rain_background(d, kind, grain=1):
    """Four different rains because they fall on four surfaces: `kind` "closed" is an open field, "spine" the ogre's back (heard from under its belly), "forest" foliage, anything else a thatched roof heard indoors."""
    r = rng(grain, 67)
    n = round(d * SR)
    if kind == "closed":  # wide and bright
        k = [loc(smooth_noise(.02, grain * 50 + i) * np.exp(-t_(.02) / r.uniform(.001, .003)), 1600, 9000, 1) for i in range(16)]
        a, md, nn, size = k + _sample_bubbles(1400, 4200, 16, grain), 900, (700, 7500), .8
    elif kind == "spine":  # the sharp edge is gone, only pattering
        a = [resonate(excite(700, grain * 50 + i), [(r.uniform(130, 300), .05, 1), (r.uniform(300, 620), .03, .5)], .12) for i in range(16)]
        md, nn, size = 70, (120, 800), .3
    elif kind == "forest":  # big drops on large leaves near the head, the whole forest farther off
        a = [resonate(excite(2400, grain * 50 + i), [(r.uniform(380, 900), .028, 1), (r.uniform(1100, 2300), .014, .7)], .07) for i in range(18)]
        md, nn, size = 60, (350, 3800), .55
    else:  # thatched roof: soft, low
        a = [resonate(excite(600, grain * 50 + i), [(r.uniform(200, 460), .022, 1)], .05) for i in range(12)]
        md, nn, size = 130, (150, 1300), .7
    x = falling_grains(n, md, a, grain, None, 1.0, .9)
    s = _both(lambda h: smooth_noise(d, h, *nn, 1), grain) * (.85 + .15 * slow_curve(d, grain, .6, 0))
    return x / x.std() + size * 1.6 * s / s.std()


def market_ambience(d, grain=1, persons=14):
    """Market murmur: a dozen or so wordless voices (vocal-fold source through two mouth cavities that change per syllable), with intonation."""
    r = rng(grain, 68)
    n = round(d * SR)
    y = np.zeros((2, n))
    for _ in range(persons):
        f0 = r.choice([r.uniform(105, 150), r.uniform(190, 260)])
        s, x, p = -r.uniform(0, .5), np.zeros(n), r.uniform(-.9, .9)
        while s < d:
            k = r.uniform(.13, .24)
            if r.random() < .22:
                s += r.uniform(.2, .9)
                continue
            t = t_(k)
            ph = TAU * np.cumsum(f0 * (1 + r.uniform(-.16, .2) * t / k + r.uniform(-.08, .12))) / SR
            g = 2 * ((ph / TAU) % 1) - 1
            v = resonate(loc(g, None, 2200, 1), [(r.uniform(320, 760), .012, 1), (r.uniform(900, 1900), .009, .5)], k)
            i = round(s * SR)
            v = edge_line(v, .025, .04)[max(0, -i): max(0, n - i)]
            x[max(0, i): max(0, i) + len(v)] += v
            s += k * r.uniform(.8, 1.1)
        y += pan(x * r.uniform(.3, 1), p)
    return reverb(np.stack([loc(c, 180, 2300, 1) for c in y]), "yard")


def boat_landing_ambience(d, grain=1):
    """Market landing: water lapping the boat hulls, boat planks rubbing."""
    r = rng(grain, 69)
    ds, s = [], r.uniform(.05, .4)
    while s < d:
        p = r.uniform(-.8, .8)
        ds.append((s, .9 * slosh_water(r.uniform(.35, .6), r.integers(1 << 30), False) * r.uniform(.5, 1), p))
        ds.append((s + .06, .5 * resonate(excite(420, r.integers(1 << 30), .03), [(r.uniform(150, 210), .16, 1), (r.uniform(330, 420), .08, .4)], .3) / 8, p))
        s += r.uniform(.55, 1.2)
    for _ in range(int(d / 3.5) + 1):
        x = creak(r.uniform(.3, .55), 48, 70, r.integers(1 << 30), (260, 640, 1200))
        ds.append((r.uniform(0, max(.1, d - .5)), .4 * x / np.abs(x).max(), r.uniform(-.8, .8)))
    return _scatter(d, ds)


def bamboo_house_ambience(d, grain=1, md=.35):
    """Creaking bamboo house."""
    r = rng(grain, 70)
    ds, s = [], r.uniform(.2, 1.2)
    while s < d:
        x = creak(r.uniform(.22, .5), r.uniform(45, 70), r.uniform(60, 95), r.integers(1 << 30))
        ds.append((s, x / np.abs(x).max() * r.uniform(.4, 1), r.uniform(-.7, .7)))
        s += r.exponential(1 / md) + .5
    return reverb(_scatter(d, ds), "kitchen")


def boiling_pot_ambience(d, grain=1):
    """Bubbling pot: sparse big bubbles bursting, fine small ones, warm clay walls."""
    n = round(d * SR)
    x = falling_grains(n, 11, _sample_bubbles(150, 330, 10, grain), grain, slow_curve(d, grain, 1.5, .4)[::480], .35, .25)
    z = falling_grains(n, 75, _sample_bubbles(380, 1100, 14, grain), grain + 1, slow_curve(d, grain + 2, 2, .3)[::480], .5, .3)
    return x / x.std() + .45 * z / z.std()


def fire_ambience(d, grain=1):
    """Cooking fire: clusters of crackles, a very low roar."""
    r = rng(grain, 71)
    swatch = [resonate(excite(7000, grain * 30 + k, .004), [(r.uniform(1200, 5200), r.uniform(.004, .014), 1)], .04) for k in range(14)]
    x = falling_grains(round(d * SR), 15, swatch, grain, slow_curve(d, grain, 2.2, 0)[::480] ** 2, .6, .4)
    h = _both(lambda q: smooth_noise(d, q, 90, 340, 1), grain) * slow_curve(d, grain, 3, .5)
    x = x / x.std()
    return np.tanh(x / 5) * 5 + .6 * h / h.std()  # crackles with no single pop jumping out


def flooded_paddy_ambience(d, grain=1):
    """Flooded paddy: small ripples lapping the bank."""
    x = falling_grains(round(d * SR), 9, _sample_bubbles(260, 900, 16, grain), grain, slow_curve(d, grain, 1.2, .1)[::480], .9, .8)
    s = _both(lambda h: smooth_noise(d, h, 200, 1100, 1), grain) * slow_curve(d, grain, .9, .1) ** 2
    return x / x.std() + .25 * s / s.std()


def broom_ambience(d, grain=1):
    """Distant broom sweeping a yard: steady strokes, an occasional pause."""
    r = rng(grain, 72)
    ds, s = [], .15
    while s < d:
        k = r.uniform(.32, .4)
        x = rustle(k, 1400, 5200, 900, r.integers(1 << 30), breakpoints(k, (0, .1), (k * .55, 1), (k, 0)), .003)
        ds.append((s, x * r.uniform(.8, 1), .55))
        s += r.uniform(.62, .72)
    return reverb(_scatter(d, ds), "mountain")


def sprout_ambience(d, grain=1):
    """Underground, heard through the ogre's ear: soft gurgles, the ticking of stirring sprouts."""
    r = rng(grain, 73)
    swatch = [resonate(excite(2600, grain * 20 + k, .004), [(r.uniform(700, 1900), .012, 1)], .04) for k in range(10)]
    x = falling_grains(round(d * SR), 12, swatch, grain, None, 1.2, .9)
    u = falling_grains(round(d * SR), 3.5, _sample_bubbles(130, 260, 8, grain), grain + 1, None, .6, .5)
    return x / x.std() * .6 + u / u.std()


# ------------------------------------------------------------------ mix
def speech_presence(lines):
    """0..1: dialogue present. Opens 150 ms early, holds 280 ms after the last word, smooth transitions."""
    e = np.sqrt(np.maximum(0, uniform_filter1d((lines ** 2).sum(0), round(.03 * SR))[::48]))
    m = (e > 10 ** (-42 / 20)).astype(float)
    m = maximum_filter1d(np.pad(m, 500), 431, origin=65)[500:-500]
    return np.interp(np.arange(lines.shape[1]), np.arange(len(m)) * 48, uniform_filter1d(m, 130))


def blend_down(lines, plain, base_layer, closed, music, goal=-16.0, ceiling=-1.5):
    """Mix the whole film: during dialogue music drops 14 dB, ambience 4 dB, effects 3 dB; then normalize to `goal` LUFS, true peak at most `ceiling` dBTP."""
    m = speech_presence(lines)
    backing = plain + base_layer * 10 ** (-4 * m / 20) + closed * 10 ** (-3 * m / 20) + music * 10 ** (-14 * m / 20)
    x = lines + backing
    p, g = peak_curve(x), goal - lufs(x)
    for _ in range(3):
        k = 10 ** (g / 20)
        y = limit_peaks(x * k, ceiling, p * k)
        deviation = goal - lufs(y)
        if abs(deviation) < .05:
            break
        g += deviation
    return y, backing, g
