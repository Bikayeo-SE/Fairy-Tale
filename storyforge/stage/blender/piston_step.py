""""Piston" gait for chibi characters WITHOUT knees. PURE, no `bpy` import, testable outside Blender.

WHY (D-058). The `walk` clip of Kenney Mini Characters is a PENDULUM: two stiff legs (no knee, no ankle: the
foot is one block with the shin) rotating ±58° about the hip, in antiphase. Two consequences, both measurable on
scene 2 of `examples/stage3d-mesh-3scenes.json`:

1. When a leg tilts, the `head` point of the foot bone (centre of the sole at rest, D-054) is LIFTED about 8 cm
   (mesh) at both ends of the swing, while the part actually touching the floor is the CORNER of the leg block.
   "The lower foot" by `head` is therefore the NEARLY VERTICAL leg, not the leg pushing back, so
   `pinning.root_positions` pins the wrong foot.
2. In a pure pendulum there is no fixed point on the leg block that both stays still on the floor and pushes the
   body forward. Real result: the root oscillated around x ≈ −0.25 for 50 frames (MARCHING ON THE SPOT), then
   jumped 0.27 m in 2 frames to get back to the planned position. `foot_slide_px` ≈ 0 and `stride_ratio` still
   PASSED: no metric sees FORWARD MOTION. This clip was made for games, where it is slid across the floor.

HOW. Replace the LEG part of the clip with TRANSLATION: the leg bones do not rotate (soles always flat) but
slide forward/back under the body. Each leg, within one cycle:
    stance phase (first half): moves back UNIFORMLY from +A (front) to −A (back), on the floor;
    swing phase (second half): moves forward from −A back to +A along a half cosine, lifted by H·sin.
The left leg is offset by half a cycle. The stance leg moves back at constant velocity 4A/T, so `pinning` pushes
the root forward by exactly 4A per cycle: stride is correct BY DEFINITION, no need to re-measure
(`stride_from`). The sole is flat, so `head` is the real floor contact point: `pinning` and `measure_stage` are
right without changes. Arms, torso, head and the bob of the original clip are kept.

Units: `amplitude`, `lift` are RATIOS of the character's height. Blender multiplies by the original mesh height,
Python multiplies by `height_m` to get `stride_m`. A single source for both sides.
"""

from __future__ import annotations

import math


def stride_from(amplitude: float, height_m: float) -> float:
    """Distance the root travels in ONE cycle, metres: the stance leg moves back 2A in each half cycle → 4A."""
    return 4.0 * amplitude * height_m


def foot_trajectory(n: int, amplitude: float, lift: float, phase_offset: float = 0.0) -> list[tuple[float, float]]:
    """`(forward, up)` of ONE foot at each frame 0..n (n+1 marks, the last equals the first so the clip loops).

    `forward` positive = IN FRONT of the body. `phase_offset` is 0 for the right leg, 0.5 for the left. All values share
    the units of `amplitude`/`lift` (the caller converts).
    """
    if n < 2:
        raise ValueError(f"a cycle needs at least 2 frames, got {n}")
    out = []
    for i in range(n + 1):
        u = (i / n + phase_offset) % 1.0
        if u < 0.5:
            s = u / 0.5
            out.append((amplitude * (1.0 - 2.0 * s), 0.0))
        else:
            s = (u - 0.5) / 0.5
            out.append((-amplitude * math.cos(math.pi * s), lift * math.sin(math.pi * s)))
    return out
