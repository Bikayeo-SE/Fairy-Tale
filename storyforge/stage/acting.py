"""A classic-cartoon (Tom and Jerry) ACTING layer on top of the bone clips. D-069.

The original films run at 24 frames/second; what makes them "fast" is not the frame count but the rhythm:
anticipation → burst → overshoot, the body squashing and stretching while keeping volume, a startle when yelled
at, skidding on stopping. This module precomputes all of it in pure Python, ONE sample per frame, so that
`build_scene.py` only has to key it onto the motion root.

The root sits on the floor between the two feet, so scaling around it neither lifts nor slides the feet.
Inside a `walk` window the stretch = 1: stance foot pinning (`pin_stance_foot`) needs the legs at their true length.
"""

from __future__ import annotations

import math
import zlib
from dataclasses import dataclass


@dataclass(frozen=True)
class MotionEvent:
    t: float  # seconds from the start of the scene
    stretch: float  # stretch amplitude (0.10 = ±10 % of height)
    hop_m: float = 0.0  # hop height, metres, for a 1 m tall character


# emotion of the line → (stretch amplitude, hop). A neutral line still gets a little momentum so the speaker always "enters the line".
EMOTION_IMPULSE: dict[str, tuple[float, float]] = {
    "neutral": (0.07, 0.0),
    "sly": (0.06, 0.0),
    "sad": (0.05, 0.0),
    "happy": (0.11, 0.07),
    "angry": (0.15, 0.06),
    "scared": (0.17, 0.12),
}
ANTICIPATION_S = 0.10  # dip for anticipation
SPRING_UP_S = 0.09  # spring up to the peak
HOP_S = 0.28
DECAY_RATE = 6.5  # decay rate of the overshoot oscillation
REBOUND_HZ = 3.0
RUN_LEAN_DEG = 6.0
STARTLE = MotionEvent(0.0, 0.13, 0.08)
SLEEP_LEAN_S = 0.6  # lean down into sleep
SLEEP_DROP = 0.16  # lower by this × height (lying behind the blanket, legs already hidden)
SLEEP_TILT_DEG = 14.0
STARTLE_DELAY_S = 0.16  # the listener startles this long after the yell


def _smoothstep(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def squash_spring(t: float, a: float) -> float:
    """Height offset at `t` seconds after the event: dip −a → spring +0.9a → oscillation decaying to 0."""
    if t <= 0:
        return 0.0
    if t < ANTICIPATION_S:
        return -a * _smoothstep(t / ANTICIPATION_S)
    if t < ANTICIPATION_S + SPRING_UP_S:
        return -a + 1.9 * a * _smoothstep((t - ANTICIPATION_S) / SPRING_UP_S)
    s = t - ANTICIPATION_S - SPRING_UP_S
    return 0.9 * a * math.exp(-DECAY_RATE * s) * math.cos(2 * math.pi * REBOUND_HZ * s)


def bounce(t: float, h: float) -> float:
    """Hop height: a parabola, leaving the floor right after the anticipation."""
    u = (t - ANTICIPATION_S) / HOP_S
    return 4 * h * u * (1 - u) if 0 < u < 1 else 0.0


LOOK_BACK_FROM_DEG = 40.0  # facing further off camera than this, the upper body and head start to turn back
LOOK_BACK_DEG = 60.0  # walking sideways (90°): the face is still 30° off camera; near the frame edge perspective adds ~20°, so 42° loses the eyes


def look_back(facing_angles: list[float]) -> list[float]:
    """Angle (degrees, about the vertical axis) by which the upper body turns towards the audience at each frame, from the root facing.

    Walking sideways with the face turned fully aside hides the eyes, and a bald character becomes a smooth block: G1 blocks it for
    `deformed_anatomy` (D-070). The legs still follow the path, so stance foot pinning is unchanged.
    """
    out = []
    for g in facing_angles:
        level = min(1.0, max(0.0, (abs(g) - LOOK_BACK_FROM_DEG) / (90.0 - LOOK_BACK_FROM_DEG)))
        out.append(round(-math.copysign(LOOK_BACK_DEG * level, g), 3))
    return out


def perform(
    frame_count: int, fps: int, char: str, char_height_m: float, own_lines: list[tuple[float, float, str]],
    other_lines: list[tuple[float, float, str]], mouth_part: list[tuple[float, float, str]],
    walk_to: list[tuple[float, float, int]], surprise_times: list[float], seated: bool, lying: list[tuple[float, float]] | None = None,
) -> list[tuple[float, float, float, float]]:
    """`(vertical stretch, hop m, side tilt deg, lean deg)` for each frame.

    `own_lines`/`other_lines`: (start, end, emotion) of the lines of this character / of the others in the scene.
    `mouth_part`: (start, end, viseme). `walk_to`: the `walk` windows (start, end, direction ±1 along the x axis).
    `surprise_times`: startle times. `lying`: the sleeping intervals: the figure lowers, tilts, breathes deeply and slowly.
    """
    events: list[MotionEvent] = []
    for s, _, cx in own_lines:
        a, h = EMOTION_IMPULSE[cx]
        events.append(MotionEvent(s - ANTICIPATION_S, a, h))
    events += [MotionEvent(s + STARTLE_DELAY_S, STARTLE.stretch, STARTLE.hop_m) for s, _, cx in other_lines if cx == "angry"]
    events += [MotionEvent(t, *EMOTION_IMPULSE["scared"]) for t in surprise_times]
    phase_mix = (zlib.crc32(char.encode()) % 628) / 100  # two characters do not breathe in step
    opening = [(s, e) for s, e, v in mouth_part if v not in ("A", "X")]
    out = []
    for i in range(frame_count):
        t = i / fps
        is_stepping = any(a <= t <= b for a, b, _ in walk_to)
        fore = max((d for d in walk_to if d[1] < t), default=None, key=lambda d: d[1])
        squash_y = z = tilt = lean_by = 0.0
        heading = 1
        # Do NOT lean while stepping: leaning the whole root puts the front foot lower than the back one, `pinning` picks the wrong stance foot,
        # each step loses 12–30 % of its distance and the feet slide (D-070, measured on all three archetypes).
        if not is_stepping:
            squash_y = 0.012 * math.sin(2 * math.pi * 0.8 * t + phase_mix)
            for e in events:
                if any(a <= e.t < b for a, b, _ in walk_to) or (fore is not None and e.t < fore[1]):
                    continue  # running: do not insert a dip into the middle of a step
                squash_y += squash_spring(t - e.t, e.stretch)
                z = max(z, bounce(t - e.t, e.hop_m))
            for s, e in opening:
                if s <= t < e:
                    squash_y += 0.03 * math.sin(math.pi * (t - s) / (e - s))
            for s, e, _ in own_lines:
                if s <= t <= e:
                    envelope = _smoothstep((t - s) / 0.2) * _smoothstep((e - t) / 0.2)
                    tilt += 2.6 * envelope * math.sin(2 * math.pi * 1.4 * (t - s))
            if fore is not None:  # skid: the body lunges forward then springs back
                s, heading = t - fore[1], fore[2]
                lean_by = RUN_LEAN_DEG * 1.6 * math.exp(-5.0 * s) * math.sin(2 * math.pi * 2.0 * s)
                squash_y += -0.10 * math.exp(-7.0 * s) * math.sin(2 * math.pi * 2.8 * s)
        if seated:
            squash_y, z = squash_y * 0.6, 0.0
        sleep_amount = max((_smoothstep((t - a) / SLEEP_LEAN_S) * _smoothstep((b - t) / 0.25) for a, b in lying or [] if a <= t <= b), default=0.0)
        if sleep_amount > 0:
            breath_wave = 0.045 * math.sin(2 * math.pi * 0.33 * t)
            squash_y, z = squash_y * (1 - sleep_amount) + breath_wave * sleep_amount, z * (1 - sleep_amount) - SLEEP_DROP * sleep_amount
            tilt = tilt * (1 - sleep_amount) + SLEEP_TILT_DEG * sleep_amount
        out.append((round(min(1.25, max(0.75, 1 + squash_y)), 4), round(z * char_height_m, 4), round(tilt, 3), round(lean_by * heading, 3)))
    return out
