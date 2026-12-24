"""`scene_plan.json`: every decision of a scene, computed in pure Python.

Blender only reads this file. No decision lives in the Blender script, so tests run without Blender
installed, and the build is deterministic at the decision layer (spec §2, §6.2).

Units: metres in Blender space; `t` is seconds from the start of the scene; angles in `facing_deg` are degrees,
in `CameraKey.rot_rad` radians (Blender takes radians).
"""

from __future__ import annotations

import json
import logging
import math
from dataclasses import asdict, dataclass, field, replace
from itertools import pairwise
from pathlib import Path

from storyforge.animate.motion import TalkWindow, gesture_index, segment_time
from storyforge.core import vocab
from storyforge.core.config import StageConfig
from storyforge.stage import acting
from storyforge.stage.cast import resolve_cast
from storyforge.stage.geometry import (
    StageCamera,
    camera_height_for_foot,
    camera_pose,
    project,
    solve_camera,
)

log = logging.getLogger(__name__)

# v2: add sensor_mm (matched by hand with build_scene.py, see the "SENSOR_MM hard-code" fix in
# task-8-report.md). Old plans (v1) lack this key: bump the version so a stray leftover v1 plan raises
# a clear ValueError in from_json instead of dying with an obscure KeyError on "sensor_mm".
# v3: add CharPlan.bones (Task 11): measure_stage.py needs the mesh's REAL foot/wrist bone names to measure
# the §6.4 acceptance criteria, and must not guess ("RightFoot"/"RightHand") as the first draft of the
# brief did: those names are right only by chance with child_girl.yaml, wrong with any other archetype. Carry
# `ArchetypeConfig.bones` down to CharPlan along the same route `clip_actions` took, so that measure_stage.py
# (running in Blender, unable to import storyforge) reads it straight from JSON.
# v4: add ScenePlan3D.device (CPU|GPU, from StageConfig) and release_width (width of the RELEASE frame,
# not the canvas: measure_stage.py needs this number to convert metres→pixels correctly per spec §6.4, see the
# "pixel conversion" fix in the last round of fixes before the GPU handover: `output` in the plan is the
# CANVAS size (frame × canvas_scale, see build_scene_plan), so dividing by it directly gives a pixel count WRONG by about
# canvas_scale times, and build_scene.py cannot import storyforge to recompute canvas_scale itself).
# v8 (2026-09-28): add CharPlan.gestures: the CC0 clip library has no talking animation, so gestures
# `talk_a`..`talk_d` are BUILT with keyframes; this list is the archetype's `gesture_angles` (or
# `figure.TALK_GESTURES`) already mapped to the mesh's real bone names (build_scene.py cannot import storyforge).
# v7 (2026-09-28): add CharPlan.atlas_grid/atlas_columns: the CC0 mesh uses ONE texture atlas named
# `colormap`, so name matching gives the whole character one colour; split slots by atlas COLUMN. See
# storyforge/stage/blender/atlas.py.
# v6 (2026-09-28, Step 1 of the GPU checklist): add CharPlan.refine_bones: real CC0 meshes (Kenney Mini
# Characters) have only 7 bones, one per limb, so hand/foot bones have to be created before
# measuring. See storyforge/stage/blender/rig_refine.py.
# v5 (Phase 2, Tasks 1–3): add CharPlan.figure/actions/stride_m/mouth_slot/prop_meshes and
# ClipRef.cycles: the path that builds PLACEHOLDER characters in code (storyforge/stage/figure.py) instead of importing
# a glTF file, plus room for Task 4 (number of step cycles) and Task 6 (bone-attached props) to fill in. ONE
# single bump for all of Phase 2 (see docs/superpowers/plans/2026-09-25-stage3d-phase2.md):
# no scene_plan.json has been written outside test temp directories yet, so no intermediate version
# numbers are needed: every extra bump is a chance for PLAN_VERSION and build_scene.py.EXPECTED_PLAN_VERSION
# to diverge.
# v9 (2026-09-28): add CharPlan.mouth_decal: glTF meshes with a PAINTED mouth (Kenney) render mute because
# `mouth.apply` only knows `figure["mouth"]` of builtin characters. Blender measures the smile in the mesh, repaints it
# skin colour, and builds lip-sync at that spot. See storyforge/stage/blender/mouth_decal.py.
# v10 (2026-09-28): add CharPlan.atlas_cells; atlas_grid may be [columns, rows]: the real Kenney atlas is
# 16 × 4 and an 8 column grid merges two differently coloured bands into one label (D-052). See storyforge/stage/blender/atlas.py.
# v11 (2026-09-28): add CharPlan.walk_piston: the Kenney `walk` clip is a knee-less pendulum; the character marches
# on the spot when the feet are pinned. Replace the leg part with a piston gait (D-058, blender/piston_step.py).
# v12 (2026-09-29): add CharPlan.object_rig: loose block rigs (Cube Pets) built into an armature at import time (D-060).
# v13 (2026-12-22): add CharPlan.acting: per-frame Tom and Jerry style stretch/hop/tilt (D-069, stage/acting.py).
# v14 (2026-12-23): `camera_move: "follow"` + multiple CameraKeys (camera sliding sideways with the character) and world_px_per_m
# so compose scrolls the background at exactly the speed of the floor under the feet (D-070).
# v15 (2026-12-23): add CharPlan.look: per-frame angle the upper body turns back towards the audience while walking sideways (D-070).
PLAN_VERSION = 15


@dataclass
class PathKey:
    t: float
    xy: tuple[float, float]
    facing_deg: float


@dataclass
class ClipRef:
    name: str
    start_s: float
    end_s: float
    blend_s: float
    speed: float
    # Number of clip cycles that MUST play within [start_s, end_s): only Task 4 fills it (the "walk" clip, derived from
    # the distance walked / CastSpec.stride_m); None = keep the old behaviour (apply_clips derives it from total/src_len).
    cycles: float | None = None


@dataclass
class MouthKey:
    start_s: float
    end_s: float
    viseme: str


@dataclass
class CharPlan:
    char: str
    archetype: str
    mesh: str
    height_m: float
    materials: dict[str, str]
    accessories: list[tuple[str, str]]
    clip_actions: dict[str, str]  # our clip name → action name in the mesh file
    bones: dict[str, str]  # our bone name → real bone name in the mesh file (see CastSpec.bones)
    path: list[PathKey]
    clips: list[ClipRef]
    mouth: list[MouthKey] = field(default_factory=list)
    # The four fields below (v5) are non-None/non-empty only when the archetype is a `builtin:` mesh (see CastSpec):
    # real CC0 meshes leave figure/actions/stride_m/mouth_slot as None and prop_meshes empty (filled by Task 6).
    figure: dict | None = None  # figure.build_figure(height_m); build_scene.py reads it instead of glTF
    actions: dict | None = None  # figure.build_actions(height_m, fps)
    stride_m: float | None = None  # distance of one walk clip cycle, metres
    mouth_slot: str | None = None  # name of the bone carrying the mouth block
    prop_meshes: list[dict] = field(default_factory=list)  # geometry of bone-attached props (Task 6)
    # v6: logical name → {parent, at} for bones to be created, placed at a point measured from skin weights (coarse rig lacking
    # hands/feet). Empty = the rig is already fine enough. See blender/rig_refine.py.
    refine_bones: dict[str, dict[str, str]] = field(default_factory=dict)
    # v7: split material slots by texture atlas COLUMN (single-material mesh). None/empty = match by original
    # material name as before. See blender/atlas.py.
    atlas_grid: int | list[int] | None = None
    atlas_columns: dict[int, str] = field(default_factory=dict)
    # v8: talk gestures already mapped to REAL bone names; empty = the mesh has its own talk actions. Each element is
    # {real bone name: (rx, ry, rz) degrees}. See blender/build_scene.build_talk_actions.
    gestures: list[dict] = field(default_factory=list)
    # v9: painted mouth of a glTF mesh: {mesh, grid, cell, shapes}; None = none. See CastSpec.mouth_decal.
    mouth_decal: dict | None = None
    # v10: "column,row" → slot, used when atlas_grid is [columns, rows]. See CastSpec.atlas_cells.
    atlas_cells: dict[str, str] = field(default_factory=dict)
    # v11: {amplitude, lift} ratios of height: piston gait replacing the legs of the walk clip; None = keep the clip.
    walk_piston: dict | None = None
    # v12: {root, feet}: loose block rig without armature; None = the mesh has an armature. See blender/object_rig.py.
    object_rig: dict | None = None
    # v13: one [vertical stretch, hop m, side tilt deg, lean deg] for EACH frame; empty = no extra acting.
    acting: list[list[float]] = field(default_factory=list)
    look: list[float] = field(default_factory=list)


@dataclass
class CameraKey:
    t: float
    loc: tuple[float, float, float]
    rot_rad: tuple[float, float, float]


@dataclass
class ScenePlan3D:
    plan_version: int
    story_id: str
    lang: str
    fmt: str
    scene_idx: int
    fps: int
    duration_s: float
    output: tuple[int, int]
    camera_move: str
    focal_mm: float
    # The three fields below come straight from `StageConfig` (config/stage.yaml): previously build_scene.py
    # read `PLAN.get("engine", ...)` itself while the plan carried none of these keys, so the config was always ignored and
    # Blender always fell back to the defaults hard-coded in the script. Put them in the plan so the Blender script only reads
    # JSON, per the principle "every decision lives in the JSON" (see the docstring at the top of the file).
    engine: str
    samples: int
    outline_m: float
    # `sensor_mm` for the same reason as engine/samples/outline_m above: build_scene.py previously hard-coded
    # SENSOR_MM = 36.0 matched by hand with config/stage.yaml, and nothing would raise the alarm if someone edited
    # `sensor_mm` in the config and forgot the constant: the Blender camera's focal length would drift from the floor
    # geometry geometry.solve_camera solved, every frame would be zoomed wrong and characters displaced,
    # with no error raised (see fix 4 in task-8-report.md).
    sensor_mm: float
    # `device` (v4): "CPU" | "GPU", from StageConfig: build_scene.py previously hard-coded CPU, so
    # changing device in the config had no effect on a real machine with a GPU.
    device: str
    # `release_width` (v4): RELEASE width (style.render.output[0]), different from `output[0]` above (which is
    # the CANVAS width = release × canvas_scale, see build_scene_plan). measure_stage.py cannot import
    # storyforge so it does not recompute canvas_scale: the RELEASE number has to travel with the plan to convert
    # metres→pixels in the right units that spec §6.4 refers to (the "pixel conversion" fix).
    release_width: int
    camera: list[CameraKey]
    backdrop: list[dict]
    cast: list[CharPlan]
    provenance: dict
    world_px_per_m: float = 0.0  # canvas px per horizontal metre at depth `mid`; 0 = the scene does not scroll

    def to_json(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def from_json(path: Path) -> ScenePlan3D:
        d = json.loads(path.read_text(encoding="utf-8"))
        if d.get("plan_version") != PLAN_VERSION:
            raise ValueError(f"unknown plan_version {d.get('plan_version')!r}, this code reads {PLAN_VERSION}")
        return ScenePlan3D(
            plan_version=d["plan_version"], story_id=d["story_id"], lang=d["lang"], fmt=d["fmt"],
            scene_idx=d["scene_idx"], fps=d["fps"], duration_s=d["duration_s"],
            output=tuple(d["output"]), camera_move=d["camera_move"], focal_mm=d["focal_mm"],
            engine=d["engine"], samples=d["samples"], outline_m=d["outline_m"],
            sensor_mm=d["sensor_mm"], device=d["device"], release_width=d["release_width"],
            camera=[CameraKey(k["t"], tuple(k["loc"]), tuple(k["rot_rad"])) for k in d["camera"]],
            backdrop=list(d["backdrop"]),
            cast=[
                CharPlan(
                    char=c["char"], archetype=c["archetype"], mesh=c["mesh"], height_m=c["height_m"],
                    materials=dict(c["materials"]),
                    accessories=[(a[0], a[1]) for a in c["accessories"]],
                    clip_actions=dict(c["clip_actions"]),
                    bones=dict(c["bones"]),
                    path=[PathKey(k["t"], tuple(k["xy"]), k["facing_deg"]) for k in c["path"]],
                    clips=[ClipRef(**k) for k in c["clips"]],
                    mouth=[MouthKey(**k) for k in c["mouth"]],
                    figure=c["figure"], actions=c["actions"], stride_m=c["stride_m"],
                    mouth_slot=c["mouth_slot"], prop_meshes=list(c["prop_meshes"]),
                    refine_bones=dict(c.get("refine_bones") or {}),
                    atlas_grid=c.get("atlas_grid"),
                    # JSON turns int keys into strings: convert back, or `atlas.assign_slots` looks up
                    # `column_slots[5]` in a dict keyed "5" and no column matches.
                    atlas_columns={int(k): v for k, v in (c.get("atlas_columns") or {}).items()},
                    gestures=[dict(g) for g in (c.get("gestures") or [])],
                    mouth_decal=c.get("mouth_decal"),
                    atlas_cells=dict(c.get("atlas_cells") or {}),
                    walk_piston=c.get("walk_piston"),
                    object_rig=c.get("object_rig"),
                    acting=[list(a) for a in (c.get("acting") or [])],
                    look=list(c.get("look") or []),
                )
                for c in d["cast"]
            ],
            provenance=dict(d["provenance"]),
            world_px_per_m=d.get("world_px_per_m", 0.0),
        )


# Minimum HOLD portion of a gesture, seconds: the time the arm pose stays still, NOT counting the two blends.
# 0.5 s ≈ 12 frames at 25 fps, enough for the eye to read a pose at the pace of children's storytelling.
MIN_GESTURE_HOLD_S = 0.5


def min_gesture_s(blend_s: float) -> float:
    """A talk window shorter than this (AFTER clamping into [0, vlen]) is not worth inserting a gesture into.

    Derived from `blend_s` rather than a hand-typed constant: a gesture needs to blend IN, HOLD, then blend OUT, so
    the right threshold is `2·blend_s + MIN_GESTURE_HOLD_S`. Any shorter and the gesture has no time to rise and fall
    and inserting it only produces a jerk: the same spirit as `LISTEN_EASE_S` in motion.py.

    This used to be a fixed `MIN_GESTURE_S = 1.5`, and that number was TOO LARGE for real text. Measured
    on `examples/stage3d-placeholder.json` (grouping mouth cues into lines by silences > 0.3 s): 8 lines,
    0.75–1.92 s long, MEDIAN 1.20 s. A threshold of 1.5 sits ABOVE the median, so it rejected 5/8 lines, and rejected two
    of the three characters entirely: in the whole episode only `soi` had gestures, and `soi` was being cut out of frame at the time. The result
    was that no visible character ever changed arm pose, exactly the "the arms only have one pose" complaint
    that gave birth to the whole 3D rewrite. With the real plan's `blend_s` = 0.1 the new threshold is 0.7 s and
    covers all 8 lines; with `blend_s` = 0.3 it is 1.1 s.
    """
    return 2.0 * blend_s + MIN_GESTURE_HOLD_S

# Pose in the script → base clip. A pose not listed here uses "idle": a character always has a base clip,
# never standing in the mesh's default T-pose.
POSE_CLIP: dict[str, str] = {
    "standing": "idle", "walking": "idle", "leaning": "idle",
    "sitting": "sitting", "lying": "sitting", "pointing": "point", "surprised": "surprised",
    # "flying" is only valid for body=bird (vocab.POSES_BY_BODY) but NO standard clip library
    # (config/cast/*.yaml) has its own wing-flapping clip: the current CC0 set covers humanoids, birds have not been
    # surveyed (spec §4.1: "wolf"/"bird" are still on the initial list, source undecided). Point it temporarily at "idle"
    # (standing still, no flapping) so birds still have a valid base clip instead of T-pose: Phase 2 DEBT: add a real "fly"
    # clip to config/cast/bird.yaml then change this key.
    "flying": "idle",
}


def clip_track(
    char: str, pose: str, talk: list[TalkWindow], walk_end_s: float, vlen: float,
    blend_s: float, gestures: tuple[str, ...],
) -> list[ClipRef]:
    """A sequence of back-to-back clips covering all of [0, vlen], with no gap and no overlap: the character falls into the mesh's
    default T-pose in any gap, so this invariant is the most important one.

    The base is `walk` from 0 to `walk_end_s` (if walking) then the clip of `pose` (looked up in `POSE_CLIP`,
    `idle` if absent) until the end of the scene. Each talk window longer than `min_gesture_s(blend_s)` (after clamping into
    [0, vlen]: windows are computed from the real timeline so they may spill outside) lays a gesture clip over the base;
    which gesture is suggested by `gesture_index`, then forced to differ from the same character's previous gesture (see the comment
    in the loop below) so two adjacent lines never repeat the same gesture.

    With empty `gestures` no gesture is inserted (there is nothing to choose): the base track still covers the scene
    as when every talk window is too short, instead of dividing by 0 in `gesture_index`.

    Cut by TIME MARKS over the whole scene (not cutting each `walk`/`pose` base segment separately then joining),
    and merge adjacent segments: BASE segments merge by NAME (a gesture spanning exactly the walk/stand boundary
    still comes out as ONE single ClipRef, not split into two same-named clips restarting midway);
    GESTURE segments merge only with themselves (when split in two by the walk/stand boundary), never with another
    gesture even if the name matches: two adjacent lines producing the same gesture name (rare, but gestures may be
    fewer than the number of possible gestures) must still be two ClipRefs so the second gesture plays from the start.
    """
    base = POSE_CLIP.get(pose, "idle")
    walk_end = min(walk_end_s, vlen) if walk_end_s > 0.0 else 0.0

    # Normalise gesture windows: clamp into [0, vlen] THEN filter by `min_gesture_s` (the raw length may
    # meet the threshold but after clamping only a few tenths of a second remain at the scene edge), sort by start
    # time, and trim a window overlapping the previous one (should not happen since one person does not say
    # two lines at once, but do not let it break the no-overlap invariant if it does).
    cuts: list[tuple[float, float, str]] = []
    last_gidx: int | None = None  # gesture index (into `gestures`) of the previous talk window
    if gestures:
        for w in sorted(talk, key=lambda w: w.start):
            s, e = max(0.0, w.start), min(vlen, w.end)
            if cuts and s < cuts[-1][1]:
                s = cuts[-1][1]
            if e - s < min_gesture_s(blend_s):
                continue
            gidx = gesture_index(char, w.line_idx, len(gestures))
            # gesture_index is crc32(char:line_idx) % n: a pure hash, which does NOT guarantee two adjacent
            # lines get different indices (measured: "co-be" lines 0 and 1 both gave 0 with n=3). A gesture
            # repeated on two consecutive lines is exactly the "arms only have one pose" bug this rewrite
            # must block, so if the index equals that of the immediately preceding gesture OF THE SAME CHARACTER in
            # the same scene, shift to the next index round the cycle: still deterministic (depends only on the previous
            # index), still follows the hash distribution, only breaks exactly the adjacent duplicate pair.
            if last_gidx is not None and gidx == last_gidx:
                gidx = (gidx + 1) % len(gestures)
            last_gidx = gidx
            cuts.append((s, e, gestures[gidx]))

    # Split points over the whole scene: both scene ends, the walk/stand boundary, and both ends of each gesture.
    bounds = {0.0, vlen}
    if walk_end > 0.0:
        bounds.add(walk_end)
    for s, e, _ in cuts:
        bounds.add(s)
        bounds.add(e)
    points = sorted(b for b in bounds if 0.0 <= b <= vlen)

    def seg_at(mid: float) -> tuple[str, tuple]:
        """(clip name, merge key) at time mid. The merge key distinguishes "the same gesture split in two by the
        walk/stand boundary" (to be merged) from "two different gestures that happen to share a name" (not to be
        merged): gesture segments merge by THEIR original talk window (index in `cuts`), base segments merge by name."""
        for idx, (s, e, name) in enumerate(cuts):
            if s <= mid < e:
                return name, ("gesture", idx)
        name = "walk" if mid < walk_end else base
        return name, ("bg", name)

    merged: list[list] = []  # [start, end, name, merge key], modified in place when merging
    for p0, p1 in pairwise(points):
        if p1 <= p0:
            continue
        name, key = seg_at((p0 + p1) / 2)
        if merged and merged[-1][3] == key and merged[-1][1] == p0:
            merged[-1][1] = p1
        else:
            merged.append([p0, p1, name, key])

    return [ClipRef(name, round(s, 4), round(e, 4), blend_s, 1.0) for s, e, name, _ in merged]


def walk_cycles(distance_m: float, stride_m: float | None) -> float | None:
    """Number of `walk` clip cycles to play to cover `distance_m` without the feet sliding.

    This is the ONLY constraint tying root speed to leg cadence. Without it the root slides sideways at a
    fixed `WALK_SPEED_MPS` while the clip plays at its own pace, and the feet slide on the floor:
    exactly what the criterion `foot_slide_px < 2` (spec §6.4) exists to catch.

    Returns `None` when it cannot be computed (mesh stride not measured, or the character stands still): Blender then
    keeps the old behaviour instead of forcing a made-up number.
    """
    if not stride_m or stride_m <= 0 or distance_m <= 0:
        return None
    return distance_m / stride_m


def facing_at(path: list[PathKey], t: float) -> float:
    """Facing direction (degrees) of the root at `t`, linearly interpolated as in `build_scene.key_path`."""
    if t <= path[0].t:
        return path[0].facing_deg
    for a, b in pairwise(path):
        if t <= b.t:
            return a.facing_deg + (b.facing_deg - a.facing_deg) * (t - a.t) / max(1e-9, b.t - a.t)
    return path[-1].facing_deg


def path_x_at(path: list[PathKey], t: float) -> float:
    """X coordinate (metres) on the path at time `t`, LINEARLY interpolated between the two surrounding `PathKey`s.

    `build_scene.py::key_path` forces Blender interpolation to LINEAR (not Bezier), so the root position is a
    PIECEWISE linear function of t between the `path` marks: this function computes exactly that value in pure Python,
    without running Blender. Used to divide a `walk` track that `clip_track` cut into several segments (a gesture
    inserted in the middle) into the distance each segment actually covers, instead of assigning the whole journey's
    distance to every segment (see walk_cycles above, and the bug in build_scene_plan before the fix).

    `t` outside `[path[0].t, path[-1].t]` is clamped to the ends (standing still outside the defined
    path: the path always covers `[0, vlen]` by the char_path/clip_track invariant).
    """
    if len(path) == 1 or t <= path[0].t:
        return path[0].xy[0]
    if t >= path[-1].t:
        return path[-1].xy[0]
    for a, b in pairwise(path):
        if a.t <= t <= b.t:
            if b.t == a.t:
                return a.xy[0]
            frac = (t - a.t) / (b.t - a.t)
            return a.xy[0] + frac * (b.xy[0] - a.xy[0])
    return path[-1].xy[0]  # unreachable if path is valid (t was clamped above): kept for the type checker


# ---------------------------------------------------------------- path on the floor

# Go this many metres beyond the frame edge so the character starts/ends COMPLETELY hidden, including its widest
# strokes (outstretched arms, props). In 2D this once had to be computed from off_canvas_frac + half_w +
# pan_margin (D-042); in 3D it is just a real distance on the floor.
OFF_STAGE_M = 0.6

ENTER: dict[str, int] = {"enter_left": -1, "walk_in_left": -1, "enter_right": 1, "walk_in_right": 1}
EXIT: dict[str, int] = {"exit_left": -1, "walk_out_left": -1, "exit_right": 1, "walk_out_right": 1}

# "On the spot" motions: no translation on the floor, only shake/lean/bounce variants of idle (see
# the 2D path in motion.py: shake/hop/lean only add a small dx/dy to the drawing, without moving the origin). Phase 1
# 3D has not built these on-the-spot wobbles (the "idle" clip stands in for now, see POSE_CLIP), but STANDING STILL is
# the correct behaviour, not a "not implemented" motion to be blocked: unlike `walk_to_*`/`fly_*` below,
# which demand real TRANSLATION that char_path (Phase 1) cannot build.
STATIONARY_MOTIONS = frozenset({"idle", "bob", "lean", "shake", "hop"})

# Canonical facing convention: 90° = face towards +X (same as "walking right"), 270° = face
# towards −X ("walking left"). ONE shared table for both explicit `ch.facing` and the direction derived
# from motion, so the two sources never diverge in convention.
FACING_DEG: dict[str, float] = {"left": 270.0, "right": 90.0}

# Time to turn the face to the camera (0°) after the walking segment ends, seconds. `facing_deg` used to stay
# at 90°/270° (side-on to the camera) from the end of the walk to the end of the scene: the mouth plane (mouth.py) is edge-on to the
# camera, so past 90° the backfacing branch of `ink_material` makes it transparent: any character that
# had walked in a scene rendered MUTE for the rest of that scene, not only while "walking and talking"
# as the old limitation recorded. 0.4 s is a quick head turn without a jerk: same order as `WALK_RAMP_S`
# (the acceleration/deceleration ramp when walking).
FACE_CAMERA_RAMP_S = 0.4


# The `left`/`right` columns in `config/stage.yaml` are declared in METRES, and the metres are understood at this REFERENCE
# DEPTH. The view flares with depth, so an offset of fixed metres gives a different SCREEN position
# at each depth: `pos: left` at `far` sits near mid frame, while at `near` it falls COMPLETELY
# outside. Measured 2026-09-25 on the Step 0-bis render itself: half the release frame width is ±1.200 m at
# `near` (3.20 m), ±1.725 m at `mid` (4.60 m), ±2.550 m at `far` (6.80 m): `soi` standing at column +1.30 m
# with `depth: near` was cut off by 0.30 m, plainly visible in frame (only a strip of the character left at the right edge).
# Multiplying by `Y / reference depth` keeps the same on-screen RATIO at every depth (1.30/1.725 = 0.754
# at all three), so only then does `pos` finally mean a position in the frame rather than a number of metres.
COLUMN_REF_DEPTH = "mid"


# Safety margin between the character's furthest reach and the frame edge (metres, at the character's depth): D-057.
FRAME_MARGIN_M = 0.05


def x_in_frame(
    x: float, cam: StageCamera, Y: float, half_width_m: float | None, visible_ratio: float = 1.0
) -> float:
    """Clamp X so that the WHOLE BODY is inside the frame: |x| ≤ the VISIBLE edge at depth Y − half width − margin (D-057).

    `visible_ratio`: the fraction of the CANVAS half width still visible in the video. The Blender camera frames the canvas
    (= release frame × `canvas_scale`), then `compose` crops to the release frame and the scene's moving camera
    (`push_in`/`pull_out`) zooms further up to `zoom_max`, so 1/(canvas_scale × zoom) is visible. Clamping
    to the canvas edge is not enough: that is exactly why `co-be` got cut although `_edge_x` said it was inside the frame.

    `columns` (±0.90 at `mid`, D-048) were calibrated for the mannequin with half width 0.34 m. The Kenney chibi
    mesh is nearly twice as wide (0.64–0.74 m, arms out), so in column `left` the frame edge cuts it: measured on
    the tier B render: `co-be` lost nearly half her face in scene 3. `half_width_m` None (archetype not measured) means
    no clamping: keep the calibrated behaviour. The frame edge is solved from `_edge_x` (without adding OFF_STAGE_M).
    If the frame is narrower than the character, place it in the middle (0), do not push it out.
    """
    if half_width_m is None:
        return x
    edge_line = abs(_edge_x(cam, Y, +1) - OFF_STAGE_M) * visible_ratio
    lim = max(0.0, edge_line - half_width_m - FRAME_MARGIN_M)
    return max(-lim, min(lim, x))


# D-066. Feet at depth `mid` must fall within this band of the floor region (0 = far edge, 1 = near edge). Outside the band, adjust
# the camera height JUST ENOUGH back to the nearest band edge: do not force every scene to one ratio (the tier C indoor scene was already
# right at 46 %, changing it would break it). Below 0.30 is "floating at the far edge" (tier C scene 1: 13 %); above 0.80 the feet are at the bottom
# of the frame, covered by subtitles.
FEET_IN_FLOOR_BAND = (0.30, 0.80)
# Camera height stays around eye level: above 2.8 m is a steep look down showing the top of the head more than the face (tried
# 3.69 m on tier C scene 1); below 1.2 m is looking up from underneath.
GOOD_CAMERA_HEIGHT_M = (1.2, 2.8)


def camera_height_for_floor(cam: StageCamera, ground, depth_m: float, canvas_h: int, scene_idx: int) -> float:
    """Camera height so that the feet at `depth_m` fall within `FEET_IN_FLOOR_BAND` of the floor region: minimal intervention."""
    ymin, ymax = ground.floor_span(0.5)
    span = max(1e-6, ymax - ymin)
    y_now = project(cam, 0.0, depth_m)[1] / canvas_h
    frac = (y_now - ymin) / span
    lo, hi = FEET_IN_FLOOR_BAND
    if lo <= frac <= hi:
        return cam.height_m
    band_target = lo if frac < lo else hi
    h, _ = camera_height_for_foot(cam, depth_m, (ymin + band_target * span) * canvas_h)
    clamped_height = min(max(h, GOOD_CAMERA_HEIGHT_M[0]), GOOD_CAMERA_HEIGHT_M[1])
    if clamped_height != h:
        log.warning("scene %d: feet at %.0f%% of the floor region, needs camera %.2f m — clamped to %.2f m (view angle)", scene_idx, frac * 100, h, clamped_height)
    else:
        log.info("scene %d: feet at %.0f%% of the floor region → camera %.2f m (D-066)", scene_idx, frac * 100, clamped_height)
    return clamped_height


def column_x(cfg: StageConfig, pos: str, Y: float) -> float:
    """X (metres) of column `pos` at depth `Y`, scaled with depth: see `COLUMN_REF_DEPTH`."""
    return cfg.columns[pos] * (Y / cfg.depth_m[COLUMN_REF_DEPTH])


def _edge_x(cam: StageCamera, Y: float, side: int) -> float:
    """X (metres) of the left (side=-1) or right (side=+1) frame edge at DEPTH Y, pushed out by OFF_STAGE_M.

    Solved directly from `project_point` (Z = 0): `project(cam, X, Y).x = cx + X / fwd * focal_px`, with
    `fwd = Y·cos(pitch) + height_m·sin(pitch)`. The left edge is x_px = 0, the right edge x_px = width = 2·cx
    (since cx = width / 2). Solving X at each edge:
        left:   0     = cx + X / fwd * focal_px  →  X = −cx · fwd / focal_px
        right:  2·cx  = cx + X / fwd * focal_px  →  X = +cx · fwd / focal_px
    Both combine into `X = side · cx · fwd / focal_px` (side = −1 left, +1 right): no pixel is
    sampled, no `unproject` needed. (The old draft in the task brief got the X/Y ratio by unprojecting an
    arbitrary image point on the edge and assumed the ratio holds for every Y: wrong, because that ratio depends on the image ROW
    chosen, not only on the COLUMN; the formula above solves directly from `project` so it has no such bug.)
    """
    fwd = Y * math.cos(cam.pitch_rad) + cam.height_m * math.sin(cam.pitch_rad)
    edge = side * cam.cx * fwd / cam.focal_px
    return edge + side * OFF_STAGE_M


# Phase of the `walk` cycle at which an ENTERING walk should end, in terms of the four keys of `figure._walk_keys`
# (key 0 heel strike, 1 mid stance, 2 toe off, 3 mid swing). 0.25 = KEY 1, where `thigh_r`, `shin_r`
# and `foot_r` are all 0: the right leg is already EXACTLY in the `idle` rest pose, while the left leg is bending its knee
# and lifting. Ending there, the stance leg has to move NOTHING during the `walk` → `idle` blend; only the lifted
# leg comes down, and since it is high up `measure_stage` does not count it as a stance foot.
#
# Before this fix the walk ended at an arbitrary phase (co-be: 1.4349 cycles), so the final pose was mid
# stride, and the blend to `idle` (legs together) DRAGGED the grounded foot: measured, the root stopped dead
# at t = 1.64 s but `foot_r` kept drifting on the floor (z = 0) until t = 2.04 s, travelling 0.21 m: times 225 px/m gives
# 47 px, exactly the `foot_slide_px` measured.
WALK_END_PHASE = 0.25


def _snap_walk_distance(d: float, stride_m: float) -> float:
    """Walking distance EXTENDED to the nearest multiple of `stride_m` that ends exactly at `WALK_END_PHASE`.

    Only EXTEND, never shorten: the start point is off frame by exactly `OFF_STAGE_M` (0.6 m) while one adjustment
    step can be nearly a full stride (~0.99 m), so shortening could pull the character into frame in the very first
    frame. Extending only costs a little more walking time and the character starts further off: harmless.
    """
    return stride_m * (math.ceil(d / stride_m - WALK_END_PHASE) + WALK_END_PHASE)


def char_path(
    motion_name: str | None, pos: str, depth: str, vlen: float, cam: StageCamera,
    cfg: StageConfig, speed_mps: float, ramp_s: float, facing: str | None = None,
    stride_m: float | None = None, half_width_m: float | None = None, visible_ratio: float = 1.0,
) -> tuple[list[PathKey], float]:
    """Path on the floor (metres) + time the walking segment ends (0.0 if standing still).

    Rest position: X = cfg.columns[pos], Y = cfg.depth_m[depth]. `enter_*`/`walk_in_*` start off
    frame (frame edge at depth Y, pushed out by OFF_STAGE_M) then walk to the rest position; `exit_*`/`walk_out_*`
    do the reverse. `None` or one of `STATIONARY_MOTIONS` → stand at the rest position, facing
    `facing` if given (default facing the camera, 0°), otherwise the walking direction as when walking.

    Every OTHER value (e.g. `walk_to_center`, `fly_in_left`) is a REAL motion in `vocab.MOTIONS`
    for which Phase 1 has not built a path: these values used to fall silently into the standing
    branch just like `None`, so a scene declaring `pose: walking, motion: walk_to_center` rendered a
    character that did not budge at all with nothing raising the alarm (the old 2D rig bug again: the character slides
    sideways without stepping; here it is worse, the BODY does not move either). `ValueError` names the
    motion outright so nobody mistakes this for a bug: fix the script (change the motion) or wait for Phase 2.
    """
    Y = cfg.depth_m[depth]
    x_rest = x_in_frame(column_x(cfg, pos, Y), cam, Y, half_width_m, visible_ratio)
    if motion_name in ENTER:
        side = ENTER[motion_name]
        x0, x1 = _edge_x(cam, Y, side), x_rest
    elif motion_name in EXIT:
        side = EXIT[motion_name]
        x0, x1 = x_rest, _edge_x(cam, Y, side)
    elif motion_name is None or motion_name in STATIONARY_MOTIONS:
        facing_deg = FACING_DEG.get(facing, 0.0)
        return ([PathKey(0.0, (x_rest, Y), facing_deg)], 0.0)
    else:
        raise ValueError(
            f"{motion_name!r}: not implemented in Phase 1 of the 3D path — char_path currently only builds "
            f"enter/exit/walk_in/walk_out and the on-the-spot motions {sorted(STATIONARY_MOTIONS)}"
        )

    d = abs(x1 - x0)
    # Align the ENTERING distance so the `walk` cycle stops at the mid-stance key (see `WALK_END_PHASE`). Only for
    # `enter_*`/`walk_in_*`: `exit_*` ends OFF frame so nobody sees its final pose,
    # and extending the distance there only costs scene time. If there is not enough duration for the extended distance, keep
    # the old distance: better a slightly sliding transition than a `ValueError` blocking the whole scene over an
    # alignment meant only to make the stop look nice.
    if stride_m and stride_m > 0.0 and motion_name in ENTER:
        snapped_distance = _snap_walk_distance(d, stride_m)
        if segment_time(snapped_distance, speed_mps, ramp_s)[0] <= vlen:
            x0 = x1 - (1.0 if x1 > x0 else -1.0) * snapped_distance
            d = snapped_distance
    dur, _ = segment_time(d, speed_mps, ramp_s)
    if dur > vlen:
        raise ValueError(
            f"{motion_name!r}: walking {d:.2f} m at {speed_mps} m/s takes {dur:.2f} s but the scene "
            f"is only {vlen:.2f} s long — not enough time; shorten the walk or lengthen the scene"
        )
    # Walking ALWAYS faces the walking direction: explicit `facing` (if any) applies only when STANDING STILL
    # in the branch above; overwriting the variable name here is DELIBERATE (the `facing` parameter is done from this point).
    facing_deg = 90.0 if x1 > x0 else 270.0
    path = [PathKey(0.0, (x0, Y), facing_deg), PathKey(round(dur, 4), (x1, Y), facing_deg)]
    if dur < vlen:
        # Time remains after the walk: turn the face to the camera (0°) over FACE_CAMERA_RAMP_S seconds instead of
        # keeping the walking facing_deg (90°/270°, side-on to the camera) to the end of the scene: see
        # FACE_CAMERA_RAMP_S for why. The `dur` mark above MUST keep the walking facing (linear interpolation
        # between `path` marks, see `build_scene.key_path`/`path_x_at`, so the start of the ramp must begin
        # exactly from that value, with no jump); only the ramp end mark at `min(dur + RAMP_S, vlen)` (clamped
        # into the scene, not spilling out) switches to 0°.
        ramp_end = min(dur + FACE_CAMERA_RAMP_S, vlen)
        if ramp_end > dur:
            path.append(PathKey(round(ramp_end, 4), (x1, Y), 0.0))
        if ramp_end < vlen:
            path.append(PathKey(round(vlen, 4), (x1, Y), 0.0))
    return (path, round(dur, 4))


# ---------------------------------------------------------------- build_scene_plan

# Walking speed and ramp up/down. In 2D these two live in rig.yaml as height ratios; in 3D
# they are real metres/second, so they do not depend on whether the character is tall or short.
# 1.7 m/s (previously 1.1): the scampering pace of classic cartoons, ~2.2 step cycles per second (D-069).
WALK_SPEED_MPS = 1.7
WALK_RAMP_S = 0.3
# Spec §6.4 demands "≥ 4 distinct gesture clips": 3 clips (talk_a/b/c) are not enough. The clip names are still an ASSUMPTION
# not verified on a real CC0 mesh (like all of config/cast/*.yaml, see child_girl.yaml); only the COUNT has
# been raised to meet the spec; check against the ACTIONS printed at Step 1 of the GPU checklist before trusting it.
GESTURE_CLIPS = ("talk_a", "talk_b", "talk_c", "talk_d")
BLEND_S = 0.12  # ~3 frames: snap from one pose to the other, no gliding (D-069; previously 0.3)


# ---------------------------------------------------------------- long setting: characters walk, camera follows (D-070)

STANDING_ANGLE_DEG = 40.0  # stopping while turned to the other actor: 3/4 body, mouth still visible
TURN_S = 0.2


def _marker_seconds(m, time_marks: dict[str, float]) -> float:
    return max(0.0, (time_marks[m.at] if isinstance(m.at, str) else m.at) + m.delay)


def _standing_angle(face: str | None) -> float:
    return {None: 0.0, "right": STANDING_ANGLE_DEG, "left": -STANDING_ANGLE_DEG}[face]


def plan_route(
    ch, scene, time_marks: dict[str, float], talk: list[TalkWindow], vlen: float, Y: float, stride_m: float | None,
) -> tuple[list[PathKey], list[ClipRef], list[tuple[float, float, str]]]:
    """(path, clip sequence, base pose sequence) of one character in a long setting.

    Each leg stops at the mid-stance phase (`WALK_END_PHASE`) so the destination shifts by at most half a stride from `to`. A leg not finished
    when the scene ends is cut off: the character is still walking at the scene change, as intended. NO talk gesture is inserted
    while walking: a gesture laid over `walk` means the body slides with the legs standing.
    """
    x, angle_deg = float(ch.start), _standing_angle(ch.facing)
    path = [PathKey(0.0, (x, Y), angle_deg)]
    walk_to: list[tuple[float, float, float]] = []  # (start, end, number of cycles)
    for m in sorted(ch.moves, key=lambda m: _marker_seconds(m, time_marks)):
        t0 = _marker_seconds(m, time_marks)
        if t0 >= vlen:
            raise ValueError(f"scene {scene.idx}, {ch.id!r}: the leg to {m.to} m starts at {t0:.2f} s, the scene is only {vlen:.2f} s long")
        if walk_to and t0 < walk_to[-1][1]:
            raise ValueError(f"scene {scene.idx}, {ch.id!r}: the leg to {m.to} m starts ({t0:.2f} s) before the previous leg has finished ({walk_to[-1][1]:.2f} s)")
        d, heading = abs(m.to - x), 1.0 if m.to >= x else -1.0
        if stride_m:
            d = stride_m * (max(0, round(d / stride_m - WALK_END_PHASE)) + WALK_END_PHASE)
        t1 = t0 + d / (m.speed or WALK_SPEED_MPS)
        if t1 > vlen:
            d, t1 = d * (vlen - t0) / (t1 - t0), vlen
        if t0 - TURN_S > path[-1].t:
            path.append(PathKey(round(t0 - TURN_S, 4), (x, Y), angle_deg))
        x1 = x + heading * d
        if t0 > path[-1].t:
            path.append(PathKey(round(t0, 4), (x, Y), 90.0 * heading))
        else:
            path[-1] = PathKey(path[-1].t, (x, Y), 90.0 * heading)
        path.append(PathKey(round(t1, 4), (x1, Y), 90.0 * heading))
        walk_to.append((path[-2].t, path[-1].t, d / stride_m if stride_m else 0.0))
        x, angle_deg = x1, _standing_angle(m.face)
        if t1 + TURN_S < vlen:
            path.append(PathKey(round(t1 + TURN_S, 4), (x, Y), angle_deg))

    # base pose over time: `pose`, then each pose action: held until the next action
    pose_changes = [(0.0, ch.pose)]
    for a in ch.actions:
        if a.do not in vocab.POSES:
            raise ValueError(f"scene {scene.idx}, {ch.id!r}: action {a.do!r} is not a pose — `world_m` scenes use `moves`")
        pose_changes.append(((time_marks[a.at] if isinstance(a.at, str) else a.at), a.do))
    pose_changes.sort(key=lambda d: d[0])
    posture = [(s, e, p) for (s, p), (e, _) in pairwise([*pose_changes, (vlen, "")]) if e > s]

    gesture_list: list[tuple[float, float, str]] = []
    fore = None
    for w in sorted(talk, key=lambda w: w.start):
        s, e = max(0.0, w.start), min(vlen, w.end)
        for a, b, _ in walk_to:  # drop the part of a line that overlaps walking, keep the part after (or before) the walking leg
            if a <= s < b:
                s = b
            elif s < a < e:
                e = a
        if e - s < min_gesture_s(BLEND_S):
            continue
        g = gesture_index(ch.id, w.line_idx, len(GESTURE_CLIPS))
        g = (g + 1) % len(GESTURE_CLIPS) if g == fore else g
        fore = g
        gesture_list.append((s, e, GESTURE_CLIPS[g]))

    raw_take = sorted({0.0, vlen, *(t for a, b, _ in walk_to for t in (a, b)), *(t for a, b, _ in gesture_list for t in (a, b)), *(s for s, _, _ in posture)})
    # Marks closer than half a frame (usually from rounding) are merged: a 0 frame clip makes the NLA stack strips
    point_val = [0.0]
    for t in raw_take[1:]:
        if t - point_val[-1] > 0.02:
            point_val.append(t)
    point_val[-1] = vlen
    track: list[ClipRef] = []
    for a, b in pairwise(point_val):
        middle = (a + b) / 2
        w = next((w for w in walk_to if w[0] <= middle < w[1]), None)
        c = next((c for c in gesture_list if c[0] <= middle < c[1]), None)
        item_name = "walk" if w else c[2] if c else POSE_CLIP.get(next(p for s, e, p in posture if s <= middle < e), "idle")
        if track and track[-1].name == item_name:
            track[-1] = replace(track[-1], end_s=round(b, 4))
        else:
            track.append(ClipRef(item_name, round(a, 4), round(b, 4), BLEND_S, 1.0))
    track = [
        replace(r, cycles=walk_cycles(abs(path_x_at(path, r.end_s) - path_x_at(path, r.start_s)), stride_m)) if r.name == "walk" else r
        for r in track
    ]
    return path, track, posture


def world_px_per_m(cam: StageCamera, Y: float) -> float:
    return cam.focal_px / (Y * math.cos(cam.pitch_rad) + cam.height_m * math.sin(cam.pitch_rad))


CAMERA_SMOOTHING_S = 0.22  # standard deviation of the smoothing: the camera has inertia, lags slightly then catches up


def camera_track(scene, time_marks: dict[str, float], route: dict[str, list[PathKey]], vlen: float, fps: int) -> list[float]:
    """x (metres) of the camera at each frame: follows the current `follow` target, switches target with acceleration, clamped within the setting."""
    n = max(1, round(round(vlen, 4) * fps))
    follow_stages = sorted(((_marker_seconds(f, time_marks), f) for f in scene.follow), key=lambda c: c[0])

    def goal(f, t: float) -> float:
        x = f.x if f.x is not None else sum(path_x_at(route[w], t) for w in f.who) / len(f.who)
        return x + f.offset

    raw_take = []
    for i in range(-fps, n + fps):  # pad both ends by one second for the smoothing
        t = min(max(i / fps, 0.0), vlen)
        x = goal(follow_stages[0][1], t) if follow_stages else 0.0
        for t0, f in follow_stages[1:]:
            if t > t0:
                u = min(1.0, (t - t0) / f.ease) if f.ease > 0 else 1.0
                u = u * u * (3 - 2 * u)
                x += (goal(f, t) - x) * u
        raw_take.append(x)
    r = max(1, round(3 * CAMERA_SMOOTHING_S * fps))
    w = [math.exp(-0.5 * (k / (CAMERA_SMOOTHING_S * fps)) ** 2) for k in range(-r, r + 1)]
    out = []
    for i in range(n):
        x = sum(a * raw_take[i + fps + k] for a, k in zip(w, range(-r, r + 1))) / sum(w)
        out.append(min(scene.world_m, max(0.0, x)))
    return out


def describe_frame(plan: ScenePlan3D, script, scene, t: float) -> str:
    """What MUST be visible in the frame at second `t`, derived from the plan: the reference description for G1 on composited frames (D-070).

    A long scene passes through many places, with characters entering and leaving: comparing every frame with one common sentence for the whole scene is comparing wrong. This only
    states who is in frame and what they are doing according to the plan that was built, with no verdict or hint.
    """
    i = min(len(plan.camera) - 1, round(t * plan.fps))
    half = plan.release_width / 2 / plan.world_px_per_m
    whose = []
    for c in plan.cast:
        x = path_x_at(c.path, t)
        if abs(x - plan.camera[i].loc[0]) > half:
            continue
        clip = next((r.name for r in c.clips if r.start_s <= t < r.end_s), "idle")
        if clip == "walk":
            work_on = "walking to the right" if path_x_at(c.path, t + 0.05) >= path_x_at(c.path, t - 0.05) else "walking to the left"
        elif clip.startswith("talk"):
            work_on = "talking"
        else:
            sc = next(s for s in scene.chars if s.id == c.char)
            work_on = "lying asleep" if any(a[1] < -0.05 for a in c.acting[i:i + 1]) else {"sitting": "sitting", "surprised": "startled"}.get(clip, "standing" if sc.pose != "sitting" else "sitting")
        whose.append(f"{script.characters[c.char].name_vi or c.char} ({work_on})")
    return (
        f"one frame in the middle of a scene where the camera slides along with the characters; the long setting shows, in order: {(scene.background or '').strip()} "
        f"(this frame shows only one stretch of it); characters in frame: {', '.join(whose) or 'none'}"
    )


def _char_plan(
    spec, path: list[PathKey], track: list[ClipRef], posture: list[tuple[float, float, str]], ch, sentences, mouth_cues, scene,
    video_start: float, vlen: float, fps: int, walk_to: list[tuple[float, float, int]] | None = None,
) -> CharPlan:
    """Combine `CastSpec` + path + clips into a `CharPlan`, with lip-sync and the acting layer."""
    mouth = [
        MouthKey(round(m.start_s - video_start, 4), round(m.end_s - video_start, 4), m.viseme)
        for m in mouth_cues
        if m.scene_idx == scene.idx and m.char == ch.id
    ]
    if walk_to is None:
        walk_to = [(r.start_s, r.end_s, 1 if path_x_at(path, r.end_s) >= path_x_at(path, r.start_s) else -1) for r in track if r.name == "walk"]
    perform = acting.perform(
        max(1, round(round(vlen, 4) * fps)), fps, ch.id, spec.height_m,
        [(s, e, cx) for whose, s, e, cx in sentences if whose == ch.id], [(s, e, cx) for whose, s, e, cx in sentences if whose != ch.id],
        [(m.start_s, m.end_s, m.viseme) for m in mouth], walk_to,
        [s + (0.35 if s == 0 else 0.0) for s, _, p in posture if p == "surprised"], ch.pose == "sitting",
        [(s, e) for s, e, p in posture if p == "lying"] if scene.world_m is not None else None,
    )
    return CharPlan(
        acting=[list(d) for d in perform],
        look=acting.look_back([facing_at(path, i / fps) for i in range(len(perform))]),
        char=spec.char, archetype=spec.archetype, mesh=spec.mesh, height_m=spec.height_m,
        materials=spec.materials, accessories=spec.accessories, clip_actions=spec.clip_actions,
        bones=spec.bones, path=path, clips=track, mouth=mouth,
        figure=spec.figure, actions=spec.actions, stride_m=spec.stride_m,
        mouth_slot=spec.mouth_slot, prop_meshes=spec.prop_meshes,
        refine_bones=spec.refine_bones,
        atlas_grid=spec.atlas_grid, atlas_columns=spec.atlas_columns,
        gestures=spec.gestures,
        mouth_decal=spec.mouth_decal,
        atlas_cells=spec.atlas_cells, walk_piston=spec.walk_piston, object_rig=spec.object_rig,
    )


def build_scene_plan(
    k, scene, span, video_len_s, timeline, clips, mouth_cues, script, ground, cfg, style, acfg, lang, provenance,
) -> ScenePlan3D:
    """A complete `ScenePlan3D` for scene `scene`. Phase 1: static camera, single background plate.

    `video_len_s`: the length of this scene ALREADY PADDED for crossfade: `assemble.plan_scenes(...)[k].video_len_s`,
    not the bare `span.duration_s`. `compose.build_scene_job` takes that PADDED plan for both paths
    (2D and 3D: see `pipeline.py`), so the Blender frame sequence must be exactly that long; otherwise the last
    frame repeats (`eof_action=repeat` in compose.py) right in the crossfade window and the character freezes at
    every scene transition (task-10, section "Fix 1"). The `duration_s` of this plan therefore MUST match
    `video_len_s`, not `span.duration_s`.

    `k` is used to compute the video start mark relative to the scene on the audio axis, following EXACTLY the convention of
    `motion.scene_specs` on the 2D path: middle/last scenes are padded by a further half `xfade_s` at the START (compensating the crossfade with the
    previous scene): the first scene (k=0) has no previous scene so no start padding. Get this mark wrong and gestures/
    lip-sync go out of phase with the sound even though the total length is right.

    Time marks: every `t` in the plan counts from the START OF THE VIDEO of the scene (which may be earlier than the scene start on the audio
    axis, see above): the Blender script builds each scene separately and knows nothing about the others.
    """
    # Render at CANVAS size, not frame size: Phase 1 still lets `compose.py` be the camera
    # (pan/zoom) on a canvas wider than the frame, as on the 2D path. The 3D camera must therefore frame the canvas exactly.
    from storyforge.animate import layout as layout2d

    output = tuple(style.render.output)
    canvas = layout2d.canvas_size(output, acfg.canvas_scale)
    fps = style.render.fps
    vlen = video_len_s
    xfade = style.ken_burns.xfade_s if len(timeline.scenes) > 1 else 0.0
    video_start = span.start_s - (xfade / 2 if k > 0 else 0.0)
    cam = solve_camera(ground, canvas, cfg)
    # Character feet at depth `mid` must fall INSIDE the floor region the artist painted, not on the far edge (D-066): adjust
    # the camera height minimally; character size and horizon unchanged.
    cam = replace(cam, height_m=camera_height_for_floor(cam, ground, cfg.depth_m["mid"], canvas[1], scene.idx))
    loc, rot = camera_pose(cam)
    # Part of the canvas still VISIBLE in the video: compose crops to the release frame, the moving camera zooms further (D-057).
    zoom = style.ken_burns.zoom_max if scene.camera not in (None, "hold") else 1.0
    visible_ratio = 1.0 / (acfg.canvas_scale * zoom)

    talk_by_char: dict[str, list[TalkWindow]] = {}
    for cue, clip in zip(timeline.cues, clips):
        if cue.scene_idx != scene.idx or cue.speaker == vocab.NARRATOR:
            continue
        talk_by_char.setdefault(cue.speaker, []).append(
            TalkWindow(cue.start_s - video_start, cue.end_s - video_start, clip.line_idx)
        )

    # Story palette: style.gems(<style_key>).palette(<palette_key>): there is no other helper.
    palette = style.gems(script.style_key).palette(script.palette_key)

    # (start, end, emotion) of each line by speaker: the source for the acting layer (acting.py)
    sentences: list[tuple[str, float, float, str]] = []
    for cue, clip in zip(timeline.cues, clips):
        if cue.scene_idx == scene.idx and cue.speaker != vocab.NARRATOR:
            spoken = scene.effective_lines[clip.line_idx]
            sentences.append((cue.speaker, cue.start_s - video_start, cue.end_s - video_start, spoken.emotion))

    # mark "line:N" / "end" → seconds in the scene's video
    time_marks: dict[str, float] = {}
    for cue, clip in zip(timeline.cues, clips):
        if cue.scene_idx == scene.idx:
            time_marks.setdefault(f"line:{clip.line_idx}", cue.start_s - video_start)
            time_marks["end"] = cue.end_s - video_start

    cast_plans: list[CharPlan] = []
    for ch in scene.chars:
        cdef = script.characters[ch.id]
        if cdef.archetype is None:
            # Without checking here, resolve_cast → load_archetype(None) raises an obscure ConfigError
            # ("archetype None: no config/cast/None.yaml"): it does not say outright that the script
            # is missing the `archetype` declaration, nor name any character (task-10, section "Three things to do").
            raise ValueError(
                f"scene {scene.idx}, character {ch.id!r}: missing `archetype` — declare "
                f"characters.{ch.id}.archetype (one of vocab.ARCHETYPES) to use the 3D path (--stage3d)"
            )
        spec = resolve_cast(ch.id, cdef.archetype, dict(cdef.palette), list(cdef.accessories), palette)
        if scene.world_m is not None:
            path, track, posture = plan_route(ch, scene, time_marks, talk_by_char.get(ch.id, []), vlen, cfg.depth_m["mid"], spec.stride_m)
            cast_plans.append(_char_plan(spec, path, track, posture, ch, sentences, mouth_cues, scene, video_start, vlen, fps))
            continue
        try:
            if ch.x is not None:
                # `x` overrides column `pos` with a normalised coordinate (character centre / canvas width, see
                # SceneChar): char_path (Phase 1) only reads `pos` through `cfg.columns`, so previously
                # `ch.x` was SILENTLY ignored: a script deliberately placing a character off column (to avoid occlusion, standing
                # close to the edge) rendered at the default column with nothing raising the alarm. Block it clearly instead of quietly
                # using the wrong position.
                raise ValueError(
                    f"x={ch.x!r}: overriding the position with a normalised coordinate is not implemented in Phase 1 of the "
                    f"3D path (char_path only reads `pos` through cfg.columns) — remove the `x` field or use `pos`"
                )
            path, walk_end = char_path(
                ch.motion, ch.pos, ch.depth, vlen, cam, cfg, WALK_SPEED_MPS, WALK_RAMP_S, ch.facing,
                stride_m=spec.stride_m, half_width_m=spec.half_width_m, visible_ratio=visible_ratio,
            )
        except ValueError as e:
            # char_path only knows the motion name, not which character or scene called it: wrap it
            # here with both, otherwise whoever hits the error has to search the whole script to know what to fix.
            raise ValueError(f"scene {scene.idx}, character {ch.id!r}: {e}") from e
        track = clip_track(ch.id, ch.pose, talk_by_char.get(ch.id, []), walk_end, vlen, BLEND_S, GESTURE_CLIPS)
        # Distance actually covered WITHIN THE TIME FRAME OF EACH SEGMENT (X axis, see char_path: Phase
        # 1 only walks sideways) divided by stride gives the number of "walk" clip cycles that segment must play: walk_cycles returns
        # None if standing still or the mesh stride is unmeasured, and that segment keeps the old behaviour (apply_clips
        # derives it from total/src_len). Only clips NAMED "walk" are forced; every other clip keeps cycles=None.
        #
        # MUST be computed per segment, do NOT use the whole journey distance (path[-1] - path[0]):
        # clip_track may legitimately cut "walk" into TWO segments when a long enough talk window during
        # walking triggers a gesture laid over the middle (the gesture takes the middle span, the "walk" base splits to both sides). Assign the whole
        # journey distance to EACH segment and the two segments' cycles add up to nearly double the correct
        # count: legs stepping twice as fast as the root moves, i.e. exactly the foot slide bug
        # walk_cycles exists to block. `path_x_at` interpolates linearly exactly as Blender does
        # (key_path forces LINEAR), so the distance of [r.start_s, r.end_s] is exact, not approximate.
        track = [
            replace(r, cycles=walk_cycles(
                abs(path_x_at(path, r.end_s) - path_x_at(path, r.start_s)), spec.stride_m,
            )) if r.name == "walk" else r
            for r in track
        ]
        cast_plans.append(_char_plan(
            spec, path, track, [(0.0, vlen, ch.pose)], ch, sentences, mouth_cues, scene, video_start, vlen, fps,
            walk_to=[(path[0].t, walk_end, 1 if path[-1].xy[0] >= path[0].xy[0] else -1)] if walk_end > 0 else [],
        ))

    camera = [CameraKey(0.0, loc, rot)]
    ppm = 0.0
    if scene.world_m is not None:
        ppm = world_px_per_m(cam, cfg.depth_m["mid"])
        xs = camera_track(scene, time_marks, {c.char: c.path for c in cast_plans}, vlen, fps)
        # Round to whole canvas pixels: compose scrolls the background by integer pixels, and the Blender camera must coincide
        # pixel for pixel for the feet to stay still on the background.
        camera = [CameraKey(round(i / fps, 6), (round(x * ppm) / ppm, loc[1], loc[2]), rot) for i, x in enumerate(xs)]

    return ScenePlan3D(
        plan_version=PLAN_VERSION, story_id=script.story_id, lang=lang, fmt=style.render.format,
        scene_idx=scene.idx, fps=fps, duration_s=round(vlen, 4), output=canvas,
        camera_move="hold" if scene.world_m is None else "follow", world_px_per_m=ppm, focal_mm=cfg.focal_mm,
        engine=cfg.engine, samples=cfg.samples, outline_m=cfg.outline_m, sensor_mm=cfg.sensor_mm,
        device=cfg.device, release_width=output[0],
        camera=camera, backdrop=[], cast=cast_plans,
        provenance=dict(provenance),
    )
