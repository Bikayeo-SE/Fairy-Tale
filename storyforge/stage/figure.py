"""A placeholder character described as PURE DATA: no `bpy` here.

Why this character exists: today `--stage3d` cannot run even once unless someone has downloaded a CC0 mesh
file with exactly the required set of actions, so the whole pipeline is blocked behind a manual task. This
character has bone names, stride and actions KNOWN IN ADVANCE, so it both removes that block, serves as a jig
for measuring the acceptance criteria, and is the control group separating "pipeline bug" from "CC0 asset bug".

The shapes are deliberately crude: this is a mannequin for checking the pipeline, NOT a character for release.

Axis convention as in the rest of the stage: z is height, feet at z = 0. The camera stands at the origin
looking along +y (`storyforge/stage/geometry.py`), so to turn its FACE towards the camera the character must look
along −y (face towards the origin): body depth lies on the y axis, width on the x axis.
"""

from __future__ import annotations

import math

# All coordinates in BONES are computed at this reference height; `build_figure` scales them linearly.
REFERENCE_HEIGHT_M = 1.0

# (name, parent, head, tail): head is the bone's pivot, tail is its tip.
# Adult-ised child proportions: big head, short legs: suits the story's "round face, dot eyes" style.
BONES: tuple[tuple[str, str | None, tuple[float, float, float], tuple[float, float, float]], ...] = (
    ("root",       None,      (0.000, 0.0, 0.520), (0.000, 0.0, 0.640)),
    ("torso",      "root",    (0.000, 0.0, 0.640), (0.000, 0.0, 0.790)),
    ("head",       "torso",   (0.000, 0.0, 0.790), (0.000, 0.0, 1.000)),
    ("upper_arm_r", "torso",  (-0.090, 0.0, 0.770), (-0.150, 0.0, 0.660)),
    ("hand_r",     "upper_arm_r", (-0.150, 0.0, 0.660), (-0.190, 0.0, 0.560)),
    ("upper_arm_l", "torso",  (0.090, 0.0, 0.770), (0.150, 0.0, 0.660)),
    ("hand_l",     "upper_arm_l", (0.150, 0.0, 0.660), (0.190, 0.0, 0.560)),
    # THREE-SEGMENT legs thigh → shin → foot, with a real ankle (the old thigh-to-ground stiff segment got both the stride
    # radius and the ankle measuring point wrong: see walk_stride_m and measure_stage.py). Knee at z = 0.285;
    # ankle at z = 0.050 (within the 0.04–0.06 range a real Mixamo rig also has). The foot is nearly
    # horizontal, toe pointing to −y, MATCHING the facing direction of the rig (mouth at negative y, `back` anchor at positive y), sole
    # touching the ground at z = 0. Before D-043 the toe pointed to +x following the "rig faces right" convention of the 2D cut-out rig
    # (`storyforge/animate/`), an IMAGE-SPACE convention that does not apply to a 3D stage: it made
    # the feet point SIDEWAYS to the walking direction and put the FK model in the wrong plane.
    ("thigh_r",    "root",    (-0.055, 0.0, 0.520), (-0.055, 0.0, 0.285)),
    ("shin_r",     "thigh_r", (-0.055, 0.0, 0.285), (-0.055, 0.0, 0.050)),
    ("foot_r",     "shin_r",  (-0.055, 0.0, 0.050), (-0.055, -0.130, 0.000)),
    ("thigh_l",    "root",    (0.055, 0.0, 0.520), (0.055, 0.0, 0.285)),
    ("shin_l",     "thigh_l", (0.055, 0.0, 0.285), (0.055, 0.0, 0.050)),
    ("foot_l",     "shin_l",  (0.055, 0.0, 0.050), (0.055, -0.130, 0.000)),
    # Anchor bone for back-worn accessories: no large block of its own, only for attaching things.
    ("back",       "torso",   (0.000, 0.045, 0.720), (0.000, 0.085, 0.720)),
)

BONE_NAMES = frozenset(b[0] for b in BONES)

# Box wrapping each bone: (width x, depth y, height z) at REFERENCE_HEIGHT_M.
PARTS: dict[str, tuple[float, float, float]] = {
    "root":        (0.150, 0.090, 0.120),
    "torso":       (0.170, 0.100, 0.150),
    "head":        (0.180, 0.170, 0.210),
    "upper_arm_r": (0.055, 0.055, 0.130),
    "hand_r":      (0.050, 0.050, 0.110),
    "upper_arm_l": (0.055, 0.055, 0.130),
    "hand_l":      (0.050, 0.050, 0.110),
    "thigh_r":     (0.070, 0.070, 0.235),
    "shin_r":      (0.060, 0.060, 0.235),
    "foot_r":      (0.065, 0.130, 0.045),
    "thigh_l":     (0.070, 0.070, 0.235),
    "shin_l":      (0.060, 0.060, 0.235),
    "foot_l":      (0.065, 0.130, 0.045),
    "back":        (0.010, 0.010, 0.010),  # nearly invisible: just an anchor point
}

MATERIAL_OF: dict[str, str] = {
    "root": "garment_main", "torso": "garment_main", "head": "skin",
    "upper_arm_r": "skin", "hand_r": "skin", "upper_arm_l": "skin", "hand_l": "skin",
    "thigh_r": "garment_accent", "thigh_l": "garment_accent",
    "shin_r": "shoes", "shin_l": "shoes",
    "foot_r": "shoes", "foot_l": "shoes",
    "back": "garment_main",
}

# Mouth anchor at REFERENCE_HEIGHT_M: centre and width. The face turns to the camera along −y (see the docstring at the top
# of the file) so the mouth protrudes from the front of the head at NEGATIVE y; for the same reason the `back` accessory bone in PARTS/BONES
# above lies at POSITIVE y (behind the back, hidden from the camera).
MOUTH_CENTER = (0.0, -0.088, 0.855)
MOUTH_WIDTH = 0.060

# Six mouth shapes, matching MOUTH_SPRITE_KEYS in core/config.py and viseme_map in config/animate.yaml.
# (width, height) as fractions of MOUTH_WIDTH: do not invent another set of keys, viseme_map already
# maps Rhubarb A..H,X onto exactly these six keys (Task 5, storyforge/stage/blender/mouth.py reads them).
MOUTH_SHAPES: dict[str, tuple[float, float]] = {
    "A": (1.00, 0.10),   # closed
    "B": (0.95, 0.28),   # slightly open
    "C": (0.90, 0.52),   # half open
    "D": (0.62, 0.62),   # round
    "E": (1.05, 0.80),   # wide open
    "F": (1.00, 0.16),   # pressed
}


def build_mouth(height_m: float) -> dict:
    """Anchor and six mouth shapes, already scaled, JSON-serialisable."""
    k = height_m / REFERENCE_HEIGHT_M
    w = MOUTH_WIDTH * k
    return {
        "center": [c * k for c in MOUTH_CENTER],
        "parent": "head",
        "width": w,  # kept: Task 1 already has a test reading this key, and it is the nominal width
        "shapes": {name: [w * fw, w * fh] for name, (fw, fh) in MOUTH_SHAPES.items()},
    }


def build_figure(height_m: float) -> dict:
    """Figure description scaled to `height_m`, JSON-serialisable, to embed directly in `scene_plan.json`.

    Returns absolute coordinates (not relative to the parent) because the Blender side building the armature with
    `edit_bones` also uses absolute coordinates: one less error-prone frame conversion at the boundary between two languages.
    """
    if height_m <= 0:
        raise ValueError(f"height_m must be positive, got {height_m}")
    k = height_m / REFERENCE_HEIGHT_M
    return {
        "bones": [
            {
                "name": name,
                "parent": parent,
                "head": [c * k for c in head],
                "tail": [c * k for c in tail],
                "part": [d * k for d in PARTS[name]],
                "material": MATERIAL_OF[name],
            }
            for name, parent, head, tail in BONES
        ],
        "mouth": build_mouth(height_m),
    }


# ---------------------------------------------------------------------------
# Poses, talk gestures, walk cycle: Task 2.
# ---------------------------------------------------------------------------

# Thigh swing amplitude while walking, degrees. This number decides the stride: change it and `stride_m` changes.
WALK_THIGH_DEG = 26.0
WALK_ARM_DEG = 18.0
# Knee bend amplitude while the leg swings through mid-step, degrees. Without a bending knee the leg is a stiff stick rotating
# about the hip: there is no stance phase (the foot never really "stands still" compared with the swing), so
# `measure_stage.py` cannot get any meaningful `foot_slide_px`.
WALK_KNEE_SWING_DEG = 55.0
WALK_CYCLE_FRAMES = 25  # one cycle (two steps) in 1 s at 25 fps

# Pose name → {bone name → XYZ Euler angles, degrees}. A bone not listed counts as 0 degrees (no rotation).
POSES: dict[str, dict[str, tuple[float, float, float]]] = {
    # Standing pose = every bone at rest. Since D-044 `_pose_keys` fills 0° for every unlisted bone,
    # so `{}` would also generate this same full action; `root` is written explicitly only so that the `idle` entry reads
    # immediately as "deliberately empty", not as an omission.
    "idle": {"root": (0.0, 0.0, 0.0)},
    "listen": {"head": (0.0, 0.0, 8.0)},
    "point": {"upper_arm_r": (-75.0, 0.0, 0.0), "hand_r": (-10.0, 0.0, 0.0)},
    "surprised": {
        "upper_arm_r": (-115.0, 0.0, 0.0),
        "upper_arm_l": (-115.0, 0.0, 0.0),
        "head": (-8.0, 0.0, 0.0),
    },
    "sitting": {
        "thigh_r": (-85.0, 0.0, 0.0),
        "thigh_l": (-85.0, 0.0, 0.0),
        "foot_r": (85.0, 0.0, 0.0),
        "foot_l": (85.0, 0.0, 0.0),
    },
}

# Four talk gestures, matching GESTURE_CLIPS = ("talk_a", "talk_b", "talk_c", "talk_d") in plan.py.
# They must be CLEARLY DISTINCT: spec §6.4 counts the number of distinct gestures, and "arms in one pose" is exactly the complaint
# that gave birth to this whole direction.
TALK_GESTURES: tuple[dict[str, tuple[float, float, float]], ...] = (
    {"upper_arm_r": (-42.0, 0.0, 0.0), "hand_r": (-28.0, 0.0, 0.0)},
    {"upper_arm_r": (-28.0, 0.0, -20.0), "hand_r": (-55.0, 0.0, 0.0)},
    {"upper_arm_l": (-38.0, 0.0, 0.0), "hand_l": (-32.0, 0.0, 0.0)},
    {
        "upper_arm_r": (-30.0, 0.0, 0.0),
        "upper_arm_l": (-30.0, 0.0, 0.0),
        "torso": (-5.0, 0.0, 0.0),
    },
)

_GESTURE_CLIP_NAMES = ("talk_a", "talk_b", "talk_c", "talk_d")

# The module contract: exactly these clips are generated. `config/cast/placeholder.yaml` must declare
# the very same set, and Task 3 has a test comparing both sides: a mismatch means `apply_clips` SystemExit midway.
CLIP_NAMES = ("idle", "walk", "point", "sit_down", "sitting", "surprised", "listen") + _GESTURE_CLIP_NAMES


def _rotate_yz(v: tuple[float, float], deg: float) -> tuple[float, float]:
    """Rotate vector `(y, z)` by `deg` about the X axis: the walking plane of the 3D rig (D-043).

    This is the standard planar rotation; used to build the leg FK (see `_leg_rest_vectors`/`_leg_toe_y`).
    Sign matches Blender: leg bones rotate about their LOCAL X axis and local X coincides with world X, so a
    POSITIVE angle takes the toe to +y (BACKWARDS, since the face points to −y): measured on Blender 4.5.14, see D-043.
    """
    th = math.radians(deg)
    c, s = math.cos(th), math.sin(th)
    y, z = v
    return (y * c - z * s, y * s + z * c)


def _leg_rest_vectors(side: str) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float]]:
    """`(y, z)` vectors from head to tail of the thigh/shin/foot on side `side` ("r"/"l"), at
    `REFERENCE_HEIGHT_M`: taken straight from `BONES`, not retyped by hand, so the geometry never drifts
    from the real bone table."""
    by = {name: (head, tail) for name, _p, head, tail in BONES}

    def vec(name: str) -> tuple[float, float]:
        head, tail = by[name]
        return (tail[1] - head[1], tail[2] - head[2])

    return vec(f"thigh_{side}"), vec(f"shin_{side}"), vec(f"foot_{side}")


def _leg_toe_y(side: str, thigh_deg: float, shin_deg: float, foot_deg: float) -> float:
    """y coordinate of the toe (tail of bone `foot_*`) relative to the hip, at `REFERENCE_HEIGHT_M`.

    Three-segment planar FK, exactly how a child bone inherits its parent's rotation (Blender pose bones):
    the knee carries the thigh angle; the ankle carries the thigh angle PLUS the local shin angle (`shin_deg` is the own angle
    of bone `shin_*`, not an absolute angle); the toe carries all three accumulated.
    """
    thigh_rest, shin_rest, foot_rest = _leg_rest_vectors(side)
    knee_y, knee_z = _rotate_yz(thigh_rest, thigh_deg)
    world_shin_deg = thigh_deg + shin_deg
    d_ankle_y, d_ankle_z = _rotate_yz(shin_rest, world_shin_deg)
    ankle_y, _ankle_z = knee_y + d_ankle_y, knee_z + d_ankle_z
    world_foot_deg = world_shin_deg + foot_deg
    d_toe_y, _d_toe_z = _rotate_yz(foot_rest, world_foot_deg)
    return ankle_y + d_toe_y


def _walk_leg_schedule() -> dict[str, tuple[float, float, float, float]]:
    """Four angle keys (degrees) of ONE leg in the reference half cycle: the other leg is half a cycle out of phase, derived
    with `_shift_half_cycle`, not a separate angle table.

    Key 0: heel strikes, thigh swung forward `+A`, knee straight (stance). Key 1: mid stance, thigh
    vertical, knee still straight. Key 2: toe off, thigh back at `-A`, knee still straight. Key 3: mid
    swing, thigh vertical again but knee bent `B` so the toe clears the ground: without this bend the leg
    is a stiff stick rotating about the hip, with no stance phase to measure `foot_slide_px` on.

    Column `foot`: local ACCUMULATED angle of bone `foot_*`. At the three stance keys (0, 1, 2, where `shin` is always 0)
    it is chosen to be exactly `-(thigh + shin)` so that the ABSOLUTE foot angle is 0, i.e. the sole lies
    FLAT throughout stance however tilted the thigh is: this is the only mechanism that makes `foot_slide_px`
    measure a meaningful number (with the old stiff-stick legs there was never a "moment when the foot is flat").
    Key 3 is swinging, no need to stay flat, left at 0 so the foot follows the knee bend and lifts naturally.
    """
    # SIGNS per D-043: the face points to −y, and a POSITIVE thigh angle takes the toe to +y (BACKWARDS): measured on
    # Blender 4.5.14. So key 0 "heel strikes, thigh swung FORWARD" is `-a`, and key 2 "toe off,
    # thigh BACK" is `+a`. Throughout stance (key 0 → 1 → 2) the foot therefore moves back to +y by exactly the distance
    # the root advances to −y, i.e. stands still in world space: the very thing `foot_slide_px` measures.
    a, b = WALK_THIGH_DEG, WALK_KNEE_SWING_DEG
    thigh = (-a, 0.0, a, 0.0)
    shin = (0.0, 0.0, 0.0, b)
    foot = tuple(-(t + s) for t, s in zip(thigh, shin))  # (a, 0.0, -a, 0.0)
    return {"thigh": thigh, "shin": shin, "foot": foot}


def _shift_half_cycle(vals: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    """Shift the phase by exactly half a cycle (2 of 4 keys): the left leg always stands/swings half a beat off the right."""
    return vals[2:] + vals[:2]


def walk_stride_m(height_m: float) -> float:
    """Distance covered in one CYCLE (two steps), derived from the built leg geometry itself (FK), not
    a hand-typed constant.

    A STEP is a half cycle: from key 0 (heel strikes, thigh `+A`) to key 2 (toe off, thigh `-A`).
    At BOTH keys the foot is FLAT (see `_walk_leg_schedule`), so toe and ankle are a FIXED distance
    apart throughout stance: the distance the toe travels between those two keys, computed by
    FK (`_leg_toe_y`), is exactly the length of one step. One cycle has two steps (right then left, symmetric
    under `_shift_half_cycle`) so it is doubled.

    This number MUST match the geometry: another system (Task 4, outside the scope of this file) uses it to translate the
    root at constant velocity so that the stance foot stays still in the world frame: drift from the
    real geometry and the feet slide, exactly the bug `foot_slide_px` exists to catch.
    """
    k = height_m / REFERENCE_HEIGHT_M
    sched = _walk_leg_schedule()
    thigh, shin, foot = sched["thigh"], sched["shin"], sched["foot"]
    toe_heel_strike = _leg_toe_y("r", thigh[0], shin[0], foot[0])
    toe_toe_off = _leg_toe_y("r", thigh[2], shin[2], foot[2])
    step_m = abs(toe_heel_strike - toe_toe_off) * k
    return 2.0 * step_m


def _pose_keys(angles: dict[str, tuple[float, float, float]], frame: int) -> list[dict]:
    """Keys for EVERY bone at `frame`, filling 0° for bones not in `angles`. D-044.

    `angles` is the SOURCE form, listing only the bones that differ from rest for readability; the GENERATED form must be a
    FULL pose. Reason: an NLA strip in `REPLACE` mode only overwrites the CHANNELS the action has, so an
    action missing a bone lets that bone fall through to the track below, where the PREVIOUS strip is still `HOLD_FORWARD` holding
    its last pose. Measured on the Step 0-bis render: `idle` (keys only `root`) left `soi` holding
    `upper_arm_r/l = −30°`, `torso = −5°` of `talk_d` for the whole rest of the scene; even the
    ±4.5° at the start of the scene was leftover from `walk`, so from the end of the walk the character did not have a single frame in
    a true rest pose.

    This is the SINGLE CHOKE POINT that generates keyframes for `_walk_keys`, static poses and talk gestures, so enforcing
    all bones here is enough for every path: nowhere else can an action with missing bones be produced.
    """
    return [
        {"bone": b, "frame": frame, "rot_deg": list(angles.get(b, (0.0, 0.0, 0.0)))}
        for b in sorted(BONE_NAMES)
    ]


def _walk_keys(n: int) -> list[dict]:
    """Five keys: right heel strike → mid right stance → right toe off (= left heel strike) →
    mid left stance → back to the first key.

    The last key (frame `1 + n`) repeats the first key (frame `1`) VERBATIM so the cycle closes: without
    this every NLA loop would jerk at the join.
    """
    sched = _walk_leg_schedule()
    thigh_r, shin_r, foot_r = sched["thigh"], sched["shin"], sched["foot"]
    thigh_l = _shift_half_cycle(thigh_r)
    shin_l = _shift_half_cycle(shin_r)
    foot_l = _shift_half_cycle(foot_r)
    # The arms change sign together with the thighs (D-043) to stay IN ANTIPHASE: at key 0 the right leg swings forward so
    # the right arm goes back. Keeping the old sign after the thighs changed would give a "same-side arm and leg" gait.
    arm = WALK_ARM_DEG
    arm_r = (arm, 0.0, -arm, 0.0)
    arm_l = (-arm, 0.0, arm, 0.0)

    def angles_at(i: int) -> dict[str, tuple[float, float, float]]:
        return {
            "thigh_r": (thigh_r[i], 0.0, 0.0), "shin_r": (shin_r[i], 0.0, 0.0), "foot_r": (foot_r[i], 0.0, 0.0),
            "thigh_l": (thigh_l[i], 0.0, 0.0), "shin_l": (shin_l[i], 0.0, 0.0), "foot_l": (foot_l[i], 0.0, 0.0),
            "upper_arm_r": (arm_r[i], 0.0, 0.0), "upper_arm_l": (arm_l[i], 0.0, 0.0),
        }

    frames = (1, 1 + n // 4, 1 + n // 2, 1 + 3 * n // 4)
    out: list[dict] = []
    for i, f in enumerate(frames):
        out += _pose_keys(angles_at(i), f)
    out += _pose_keys(angles_at(0), 1 + n)  # close the cycle: the last key repeats the first VERBATIM
    return out


def build_actions(height_m: float, fps: int) -> dict:
    """Every action of the placeholder character, JSON-serialisable, to embed in `scene_plan.json`.

    Static poses still produce a two-frame action with identical frames, so that every clip takes the same path through
    `apply_clips` (a clip without an action is a `SystemExit` there).
    """
    n = max(4, round(WALK_CYCLE_FRAMES * fps / 25))
    acts: dict[str, dict] = {
        "walk": {
            "loop": True,
            "frames": 1 + n,
            "stride_m": walk_stride_m(height_m),
            "keys": _walk_keys(n),
        },
    }
    static = {
        "idle": POSES["idle"],
        "listen": POSES["listen"],
        "point": POSES["point"],
        "surprised": POSES["surprised"],
        "sitting": POSES["sitting"],
        "sit_down": POSES["sitting"],
    }
    for item_name, angles in static.items():
        acts[item_name] = {
            "loop": False,
            "frames": 2,
            "stride_m": None,
            "keys": _pose_keys(angles, 1) + _pose_keys(angles, 2),
        }
    for item_name, angles in zip(_GESTURE_CLIP_NAMES, TALK_GESTURES):
        acts[item_name] = {
            "loop": False,
            "frames": 2,
            "stride_m": None,
            "keys": _pose_keys(angles, 1) + _pose_keys(angles, 2),
        }
    return acts
