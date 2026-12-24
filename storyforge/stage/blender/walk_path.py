"""Does the character root FOLLOW the planned path during `walk`? PURE, no `bpy` import (D-059).

WHY IT IS NEEDED. None of the three §6.4 metrics (`foot_slide_px`, `stride_ratio`, `wrist_std_ratio`) measures
whether the character MOVES FORWARD. `stride_ratio` is leg amplitude RELATIVE TO THE ROOT. Second tier B render
(D-058): for all 50 frames of the walk-in, `co-be`'s root oscillated around x ≈ −0.25 instead of going from
−2.58 to −0.66, then jumped 0.27 m in 2 frames: the character marched on the spot then teleported. All three
thresholds still PASSED, and D-054's conclusion "the legs really do step" was wrong because of it.

HOW IT IS MEASURED. `plan.char_path` records the planned path (`CharPlan.path`); `key_path` puts the root
exactly on it, so a character without foot pinning deviates by 0. `pin_stance_foot` overwrites the root inside
the `walk` window from the foot geometry: with a correct gait the root strays slightly from the planned straight
line with the step rhythm; marching on the spot strays by nearly the WHOLE distance. Metric = the LARGEST
horizontal deviation over every `walk` window, in metres.
"""

from __future__ import annotations

import math
from itertools import pairwise


def planned_position(path: list[dict], t: float) -> tuple[float, float]:
    """(x, y) of the planned path at time `t` (seconds), linearly interpolated, clamped at both ends.

    `path` is `CharPlan.path` after JSON: `[{"t": …, "xy": [x, y], …}, …]` in time order.
    """
    if not path:
        raise ValueError("empty path — the character has no planned path")
    if t <= path[0]["t"]:
        return tuple(path[0]["xy"])  # type: ignore[return-value]
    for a, b in pairwise(path):
        if t <= b["t"]:
            dt = b["t"] - a["t"]
            u = 0.0 if dt <= 0 else (t - a["t"]) / dt
            return (a["xy"][0] + u * (b["xy"][0] - a["xy"][0]), a["xy"][1] + u * (b["xy"][1] - a["xy"][1]))
    return tuple(path[-1]["xy"])  # type: ignore[return-value]


def largest_deviation(
    root_xy: list[tuple[float, float]], path: list[dict], clips: list[dict], fps: float
) -> float:
    """Largest horizontal deviation (metres) between the real root and the planned path, `walk` windows only.

    `root_xy[i]` is the root position at frame `i + 1` (Blender numbers frames from 1). A clip's frames are
    computed as in `apply_clips`/`pin_stance_foot`: `1 + round(start_s × fps)` to `1 + round(end_s × fps)`.
    No `walk` clip at all → 0.0 (a character standing still has nothing to deviate).
    """
    deviation = 0.0
    for c in clips:
        if c["name"] != "walk":
            continue
        f0, f1 = 1 + round(c["start_s"] * fps), 1 + round(c["end_s"] * fps)
        for f in range(f0, min(f1, len(root_xy)) + 1):
            kx, ky = planned_position(path, (f - 1) / fps)
            gx, gy = root_xy[f - 1]
            deviation = max(deviation, math.hypot(gx - kx, gy - ky))
    return deviation
