"""Sound effects and music synthesized with numpy: no recorded samples, so no copyright issues (docs/06-COPYRIGHT.md).

No jolting sounds: every effect fades in over ≥ 3 ms and peaks are limited (no sudden sting/crescendo, ruleset-v1).
"""

from __future__ import annotations

import numpy as np

SR = 44100
TAU = 2 * np.pi


def _t(d):
    return np.arange(int(d * SR)) / SR


def _fade_edges(x, enter=.004, out=.03):
    n, m = max(1, int(enter * SR)), max(1, int(out * SR))
    x = x.copy()
    x[:n] *= np.linspace(0, 1, n)[: len(x)]
    x[-m:] *= np.linspace(1, 0, m)[-len(x):]
    return x


def _sweep(f0, f1, d, power=1.0):
    u = _t(d) / d
    return np.sin(TAU * np.cumsum(f0 + (f1 - f0) * u ** power) / SR)


def _soft_noise(d, seed, low_part=.2):
    """One-pole low-pass filtered noise."""
    from scipy.signal import lfilter

    z = lfilter([low_part], [1, low_part - 1], np.random.default_rng(seed).standard_normal(int(d * SR)))
    return z / (np.abs(z).max() + 1e-9)


def _bell(f, d, degree=(1, 2.76, 5.4), power=6.0):
    t = _t(d)
    return sum(np.sin(TAU * f * b * t) * np.exp(-t * power * (1 + k * .7)) / (k + 1.3) for k, b in enumerate(degree))


def pluck(f, d=.7, bright=.5, seed=1):
    """Karplus-Strong plucked string."""
    from scipy.signal import lfilter

    n = max(2, round(SR / f))
    x = np.zeros(int(d * SR))
    x[:n] = lfilter([bright], [1, bright - 1], np.random.default_rng(seed + n).uniform(-1, 1, n))
    a = np.zeros(n + 2)
    a[0], a[n], a[n + 1] = 1, -.4975, -.4975
    y = lfilter([1], a, x)
    return _fade_edges(y / (np.abs(y).max() + 1e-9), .002, .05)


def flute(f, d, shake=5.0, depth=.012):
    t = _t(d)
    p = TAU * f * t + depth * f / shake * np.sin(TAU * shake * t) * np.minimum(1, t / .25)
    return _fade_edges((np.sin(p) + .22 * np.sin(2 * p) + .08 * np.sin(3 * p)) * .8 + .03 * _soft_noise(d, 5, .5), .05, .09)


def pluck_bass(f, d):
    """Pizzicato double bass: soft low string, resonant body — replaces the electronic horn of the first version."""
    t = _t(d)
    trunk = np.sin(TAU * f * t) * np.exp(-t * 5) + .35 * np.sin(TAU * 2 * f * t) * np.exp(-t * 8)
    return _fade_edges(.75 * trunk + .45 * pluck(f, d, .22) + .12 * _soft_noise(d, 21, .1) * np.exp(-t * 60), .004, .08)


def reverb(x, span_seconds=.55, wetness=.16, seed=31):
    """Reverb of a small room: decaying noise as the impulse response, the same room for music and effects."""
    from scipy.signal import fftconvolve

    t = _t(span_seconds)
    ir = _soft_noise(span_seconds, seed, .45) * np.exp(-t * 6.9 / span_seconds)
    ir[: int(.011 * SR)] = 0
    ir /= np.sqrt(np.sum(ir ** 2)) + 1e-9
    return x + wetness * fftconvolve(x, ir)[: len(x)]


def low_tone(f, d):
    """Low horn: odd harmonics, tight."""
    t = _t(d)
    x = sum(np.sin(TAU * f * k * t) / k ** 1.1 * w for k, w in ((1, 1), (2, .75), (3, .6), (4, .3), (5, .25)))
    return _fade_edges(x / 2 * np.exp(-t * 1.6), .012, .06)


def sound_fx(item_name: str) -> np.ndarray:
    t = _t
    if item_name.startswith("low") and item_name != "low":
        k = int(item_name[3:])
        f = 262 * 2 ** ((0, 2, 4, 7, 9)[k] / 12)
        return np.concatenate([.35 * _fade_edges(_sweep(f * .6, f * .9, .07)), _fade_edges(_sweep(f, f * 2.3, .13, .6) * np.exp(-t(.13) * 9), .003, .03)])
    return {
        "hoe": lambda: _fade_edges(.9 * _sweep(150, 60, .2) * np.exp(-t(.2) * 20) + .45 * _soft_noise(.2, 1, .3) * np.exp(-t(.2) * 32)),
        "clang": lambda: _fade_edges(.55 * _bell(940, 1.5, (1, 1.52, 2.76, 4.1), 3.2)),
        "clink": lambda: _fade_edges(.6 * _bell(1900, .3, (1, 1.7, 2.9), 26)),
        "ding": lambda: _fade_edges(.4 * _bell(1568, .9, (1, 2.0, 3.01), 6)),
        "pop": lambda: _fade_edges(_sweep(210, 820, .11, .5) * np.exp(-t(.11) * 8) * .9, .003, .02),
        "whoosh": lambda: _fade_edges(.5 * _sweep(260, 1250, .34, 1.6) * np.linspace(1, .25, len(t(.34))) + .1 * _soft_noise(.34, 4, .6)),
        "turns": lambda: _fade_edges(.35 * _sweep(520, 1560, .6, .8) * np.sin(np.pi * t(.6) / .6)),
        "slip": lambda: _fade_edges(.4 * _sweep(900, 260, .42, .7)),
        "belly": lambda: _fade_edges(np.sin(TAU * np.cumsum(230 + 120 * np.exp(-t(.38) * 5) * np.sin(TAU * 13 * t(.38))) / SR) * np.exp(-t(.38) * 8) * .7),
        "thud": lambda: _fade_edges(_sweep(120, 48, .26) * np.exp(-t(.26) * 14)),
        "stomp": lambda: _fade_edges(.7 * _sweep(170, 80, .12) * np.exp(-t(.12) * 24) + .25 * _soft_noise(.12, 6, .4) * np.exp(-t(.12) * 40)),
        "swish": lambda: _fade_edges(.35 * _soft_noise(.17, 7, .75) * np.sin(np.pi * t(.17) / .17) ** 2),
        "chew": lambda: _fade_edges(.5 * _soft_noise(.13, 8, .55) * np.exp(-t(.13) * 22) + .3 * _sweep(300, 180, .13) * np.exp(-t(.13) * 30)),
        "puff": lambda: _fade_edges(.6 * _soft_noise(.14, 9, .5) * np.exp(-t(.14) * 18) + .5 * _sweep(500, 160, .14)),
        "boil": lambda: _bubbling(1.0, .5),
        "wolfbig": lambda: _bubbling(1.15, .85),
        "day": lambda: _fade_edges(.35 * _soft_noise(1.0, 11, .08) * (np.sin(TAU * .5 * t(1.0)) ** 2) * (1 + .7 * np.sign(np.sin(TAU * 27 * t(1.0))))),
        "rest": lambda: np.concatenate([.4 * pluck(392 * 2 ** (k / 12), .2, .5) for k in (0, 3, 0, 5)]),
        "loop": lambda: _fade_edges(.35 * _sweep(500, 900, .3) * (.6 + .4 * np.sin(TAU * 34 * t(.3)))),
        "big": lambda: _fade_edges(.35 * _sweep(180, 380, .32, .8) * np.sin(np.pi * t(.32) / .32)),
        "wood": lambda: _fade_edges(.45 * _bell(1150, .1, (1, 2.4), 55)),
        "sway": lambda: _fade_edges(np.concatenate([.3 * _sweep(420, 300, .16), np.zeros(int(.04 * SR))] * 4)),
        "sip": lambda: _fade_edges(.38 * _soft_noise(.5, 12, .35) * (.5 + .5 * np.sin(TAU * 24 * t(.5))) * np.linspace(.3, 1, len(t(.5))) + .12 * _sweep(260, 620, .5)),
        "twinkle": lambda: _mix_at([(k * .065, .25 * _bell(1047 * 2 ** (n / 12), .7, (1, 2.0), 7)) for k, n in enumerate((0, 2, 4, 7, 9, 12, 14))]),
        "smile": lambda: _mix_at([(k * .19, .35 * _fade_edges(_sweep(760, 540, .12) * np.exp(-t(.12) * 8))) for k in range(7)]),
        "rain": lambda: _fade_edges(.16 * _soft_noise(2.6, 13, .8), .4, .6),
        "basket": lambda: _fade_edges(.3 * _soft_noise(1.8, 14, .06) * np.sin(np.pi * t(1.8) / 1.8), .4, .6),
        "droplet": lambda: _fade_edges(.5 * _sweep(700, 1500, .09, .5) * np.exp(-t(.09) * 22), .003, .02),
        "sniff": lambda: np.concatenate([_fade_edges(.25 * _soft_noise(.14, 15, .8) * np.linspace(.2, 1, len(t(.14)))), np.zeros(int(.09 * SR))] * 2),
        "goat": lambda: _fade_edges(.12 * np.sin(TAU * 4200 * t(1.6)) * (np.sin(TAU * 30 * t(1.6)) > 0) * (np.sin(TAU * 2.2 * t(1.6)) > -.2), .1, .2),
        "stomp_big": lambda: _fade_edges(1.1 * _sweep(92, 38, .5) * np.exp(-t(.5) * 9) + .35 * _soft_noise(.5, 16, .12) * np.exp(-t(.5) * 16), .004, .1),
        "whistle": lambda: _mix_at([(a, .16 * flute(f, d, 6, .02)) for a, f, d in ((0, 1318, .28), (.32, 1568, .2), (.55, 1760, .42), (1.1, 1568, .2), (1.34, 1318, .5))]),
        "marketcrowd": lambda: _fade_edges(.3 * _soft_noise(2.4, 41, .07) * (.7 + .3 * np.sin(TAU * 3.1 * t(2.4)) * np.sin(TAU * .9 * t(2.4))), .3, .5),
        "chalk": lambda: _fade_edges(.16 * _soft_noise(.13, 42, .85) * np.sin(np.pi * t(.13) / .13), .01, .03),
        "overlay": lambda: _fade_edges(.3 * _soft_noise(.4, 43, .3) * np.sin(np.pi * t(.4) / .4) ** .6, .04, .15),
        "creak": lambda: _fade_edges(.35 * _sweep(240, 330, .5, 1.4) * (.5 + .5 * np.sign(np.sin(TAU * 31 * t(.5)))) * .6),
    }[item_name]()


def _bubbling(d, size):
    t = _t(d)
    f = 74 + 26 * np.sin(TAU * 2.3 * t) + 12 * np.sin(TAU * 7.1 * t)
    return _fade_edges(size * np.sin(TAU * np.cumsum(f) / SR) * (.55 + .45 * np.sin(TAU * 11 * t + 2 * np.sin(TAU * 1.7 * t))), .08, .2)


def _mix_at(ds):
    n = max(int(a * SR) + len(x) for a, x in ds)
    y = np.zeros(n)
    for a, x in ds:
        i = int(a * SR)
        y[i:i + len(x)] += x
    return y


# ------------------------------------------------------------------ music: one pentatonic melody, six arrangements
PENTATONIC = (0, 2, 4, 7, 9)  # C D E G A
THEME_MELODY = [(0, 1), (2, .5), (3, .5), (4, 1), (3, 1), (2, .5), (3, .5), (2, .5), (1, .5), (0, 2),
          (3, 1), (4, .5), (5, .5), (7, 1), (5, 1), (4, .5), (3, .5), (1, .5), (2, .5), (0, 2)]  # (degree, beats)


def _hz(degree, angle=262.0):
    return angle * 2 ** (degree // 5 + PENTATONIC[degree % 5] / 12)


def music_cue(kind: str, dur: float) -> np.ndarray:
    cfg = {  # bpm, interval, instrument, volume
        "opening": (100, 0, "pluck", .5), "pull": (92, -5, "pluck", .3), "big": (126, 0, "pluck", .55),
        "big2": (126, -5, "cajuput", .5), "nod": (130, 0, "quick", .5), "hum": (72, 0, "star", .42),
    }[kind]
    bpm, interval_shift, shot, size = cfg
    ph = 60 / bpm
    ds, x = [], 0.0
    human_touch = np.random.default_rng(17)  # a player is never perfectly even: a few ms off the beat, varying strength
    while x < dur - .05:
        for k, (b, p) in enumerate(THEME_MELODY):
            if x >= dur - .05:
                break
            if kind == "big2":
                b = 7 - b  # second season: the melody is flipped, like the picture
            f = _hz(b + interval_shift)
            if shot == "star":
                ds.append((x, .5 * flute(f * 2, p * ph * .96)))
            elif shot == "cajuput":
                ds.append((x, .6 * low_tone(f / 2, min(.6, p * ph))))
            else:
                ds.append((x, .6 * pluck(f * 2, .55, .55, k)))
                if shot == "quick" and p >= 1:
                    ds.append((x + p * ph / 2, .3 * pluck(f * 4, .3, .6, k)))
            x += p * ph
    n = 0.0
    k = 0
    while n < dur - .05:  # accompaniment: bass on strong beats, plucks on weak beats
        h = (0, 0, 3, 3, 1, 3, 0, 0)[(k // 2) % 8]
        if kind == "hum":
            if k % 4 == 0:
                ds += [(n + j * .09, .22 * pluck(_hz(h + q - 5), 1.8, .35, j)) for j, q in enumerate((0, 2, 4))]
        elif k % 2 == 0:
            ds.append((n, .75 * pluck_bass(_hz(h - 10), .55)))
        elif kind != "pull":
            ds += [(n, .2 * pluck(_hz(h + q), .3, .5, q)) for q in (0, 2)]
        n += ph
        k += 1
    ds = [(max(0.0, a + human_touch.normal(0, .008)), v * human_touch.uniform(.78, 1.08)) for a, v in ds]
    y = reverb(_mix_at(ds)[: int(dur * SR)] * size)
    return _fade_edges(y, .01, min(.35, dur / 3))


def mix_audio(dur: float, sound_list, music_list, line_list) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """→ (lines, effects, music), same length, not yet summed. `line_list`: (second, mono array at SR)."""
    n = int(dur * SR)
    L, H, N = np.zeros(n), np.zeros(n), np.zeros(n)

    def place_at(enter, a, x):
        i = max(0, int(a * SR))
        x = x[: max(0, n - i)]
        enter[i:i + len(x)] += x

    stash = {}
    human_touch = np.random.default_rng(23)
    for a, item_name, size in sound_list:
        if item_name not in stash:
            stash[item_name] = sound_fx(item_name)
        k = human_touch.uniform(.94, 1.06)  # a repeated sound differs slightly in pitch and loudness each time
        x = stash[item_name]
        place_at(H, a, np.interp(np.arange(0, len(x) - 1, k), np.arange(len(x)), x) * size * human_touch.uniform(.85, 1.05))
    H = reverb(H, .4, .2, 37)
    for a, d, kind in music_list:
        if d > .3:
            place_at(N, a, music_cue(kind, d))
    for a, x in line_list:
        place_at(L, a, x)
    # music ducks under dialogue: down to 40% around each line, 120 ms smooth transition
    from scipy.ndimage import uniform_filter1d

    voiced = np.zeros(n)
    for a, x in line_list:
        voiced[max(0, int((a - .12) * SR)):int(a * SR) + len(x)] = 1
    N *= 1 - .6 * uniform_filter1d(voiced, int(.12 * SR))
    return L, H, N


__all__ = ["SR", "mix_audio", "music_cue", "sound_fx"]
