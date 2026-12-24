# 3D stage — Phase 2 (acting) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Characters really act — walking steps without sliding, mouths moving with the lines, props held in the hand — and it runs **before** any CC0 mesh file exists.

**Architecture:** Keep Phase 1's central principle: **Blender is the renderer, not the source of truth.** Everything new here is split into two layers — data/policy computed in **pure Python, testable without Blender**, which then goes into `scene_plan.json`; the script inside Blender only rebuilds it. Placeholder character, prop geometry, walk cycle count and lip-sync schedule are all **data in the plan**, not code running in Blender.

**Tech Stack:** Python 3.12, Blender ≥ 4.2 (via `subprocess`), pydantic v2, pytest, ruff. Rhubarb Lip Sync (already integrated in `storyforge/animate/lipsync.py`, only the binary is not installed).

**Spec:** `docs/superpowers/specs/2026-09-24-stage3d-design.md` §7 Phase 2. **Phase 0+1 plan:** `docs/superpowers/plans/2026-09-24-stage3d-phase0-1.md` (done, 23 commits).

## Why this order, and why Tasks 1–3 exist

The spec lists Phase 2 as "clip library, gestures while talking, bone-attached props, Rhubarb lip-sync". This plan adds one job **not in the spec**: a **placeholder character built entirely in code** (Tasks 1–3). Reasons:

1. Today `--stage3d` **cannot run even once** unless someone has downloaded a CC0 mesh file with exactly the needed set of actions. All of Phase 1 is blocked behind a manual job nobody has done.
2. The placeholder mesh has **bone names known in advance, stride known in advance, actions known in advance** — it is the fixture that lets Tasks 4–6 be tested, and the *control group* that separates "pipeline bugs" from "CC0 asset bugs" on the first real run.
3. It answers early most of the questions of the **Phase 0 gate** (camera, floor, layer compositing, framing, colour) without depending on finding a mesh.

What it does **not** answer: whether a flat-shaded CC0 character can sit in a gouache painting. That remains Phase 0's open question and still needs human eyes.

## Global Constraints

- Python 3.12. Lint: `ruff check storyforge/ scripts/`. Test: `python -m pytest` (bare `pytest` from Bash does not see the `storyforge` package).
- Environment variable required when running tests: `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`.
- Docs and comments are written in **Vietnamese**. Variable, function, table and config key names in **English**.
- Baseline at the start: **566 passed / 24 skipped**, ruff clean. The `passed` count must not drop.
- `storyforge/stage/blender/*.py` **must not import anything from `storyforge`** — they run in Blender's interpreter. They also **must not read `config/`**: everything they need has to be in `scene_plan.json`.
- No `moviepy`. The final build step is still `ffmpeg` via `subprocess`. Keep D-035: one `filter_complex` per scene.
- The 2D rig path **must keep running exactly as before**. Delete nothing (that is Phase 4).
- **Never `git add -A`** — another session is editing `storyforge/comply/{gate_script,ip_check,rewriter,ruleset}.py` and `tests/test_gate_script.py`.
- Commit messages in Vietnamese.
- The dev machine has **no Blender, no GPU**. Everything in `storyforge/stage/blender/` only passes code reading; do not invent run results.

---

## File Structure

| Path | Responsibility |
|---|---|
| `storyforge/stage/figure.py` | **New.** Describes the placeholder character as pure data: bones, shapes, poses, cycles. Outputs a JSON-able dict. Does not import `bpy` |
| `storyforge/stage/props_geometry.py` | **New.** Generates vertices/faces for Vietnamese props (conical hat, headscarf, basket…) in pure Python. Does not import `bpy` |
| `storyforge/stage/blender/figure_builder.py` | **New.** Runs in Blender: reads the figure dict in the plan → armature + shapes + actions |
| `storyforge/stage/blender/props_builder.py` | **New.** Runs in Blender: reads the prop dict in the plan → mesh attached to a bone |
| `storyforge/stage/blender/mouth.py` | **New.** Runs in Blender: keys show/hide of six mouth shapes per `CharPlan.mouth` |
| `storyforge/stage/blender/build_scene.py` | Change: accept `mesh` of the form `builtin:<name>`, call the three modules above, use `ClipRef.cycles` |
| `storyforge/stage/plan.py` | Change: `ClipRef.cycles`, `CharPlan.figure`, `CharPlan.prop_meshes`, compute walk cycle count |
| `storyforge/stage/cast.py` | Change: `CastSpec.stride_m`, embed figure and prop geometry |
| `storyforge/core/config.py` | Change: `ArchetypeConfig.stride_m`, `ArchetypeConfig.mouth_slot` |
| `config/cast/placeholder.yaml` | **New.** Placeholder character archetype |
| `tests/test_stage_figure.py` · `tests/test_stage_props.py` | **New.** |

The important boundary: `figure.py` and `props_geometry.py` **produce data**; the three modules in `blender/` **only rebuild it**. Every checkable number lives in the data layer.

---

## Task 1: `stage/figure.py` — skeleton and shapes of the placeholder character

**Files:**
- Create: `storyforge/stage/figure.py`
- Test: `tests/test_stage_figure.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `REFERENCE_HEIGHT_M: float = 1.0` — every coordinate in the tables below is at this reference height; characters of other heights are scaled.
  - `BONES: tuple[tuple[str, str | None, tuple[float,float,float], tuple[float,float,float]], ...]` — `(name, parent, head, tail)`, coordinates in metres at `REFERENCE_HEIGHT_M`.
  - `PARTS: dict[str, tuple[float, float, float]]` — bone name → `(dx, dy, dz)` size of the box wrapping that bone.
  - `MATERIAL_OF: dict[str, str]` — bone name → material slot (`skin` / `hair` / `garment_main` / `garment_accent` / `shoes`).
  - `build_figure(height_m: float) -> dict` — returns a JSON-able dict `{"bones": [...], "mouth": {...}}`, all coordinates already scaled. Each bone's box size and material slot sit **inside that bone's own element** (`"part"`, `"material"`), not in a separate top-level `"parts"` table: on the Blender side the box is built inside the loop over bones, so keeping the two together leaves no chance for two lists to drift apart.
  - `BONE_NAMES: frozenset[str]`

The skeleton must contain **exactly** the names that `ACCESSORY_SLOTS` (`storyforge/stage/cast.py`) and `measure_stage.py` need: `root`, `head`, `hand_r`, `hand_l`, `foot_r`, `foot_l`, plus the intermediate bones. The figure's total height at `height_m` must equal `height_m`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_stage_figure.py`:

```python
"""figure: the placeholder character described as pure data — proportions, bone names, connectivity."""

import json

import pytest

from storyforge.stage import figure


def test_every_bone_except_root_has_an_existing_parent():
    names = {b[0] for b in figure.BONES}
    for name, parent, _head, _tail in figure.BONES:
        if parent is None:
            assert name == "root", f"only `root` may have no parent, not {name}"
        else:
            assert parent in names, f"bone {name} has a parent {parent} that does not exist"


def test_has_every_bone_other_systems_need():
    from storyforge.stage.cast import ACCESSORY_SLOTS

    can = {"root", "head", "hand_r", "hand_l", "foot_r", "foot_l"} | set(ACCESSORY_SLOTS.values())
    assert can <= figure.BONE_NAMES


def test_every_bone_has_a_geometry_block_and_material_slot():
    for name in figure.BONE_NAMES:
        assert name in figure.PARTS, f"bone {name} has no shape"
        assert name in figure.MATERIAL_OF, f"bone {name} has no material slot"


def test_material_slots_are_within_archetype_slots():
    valid_names = {"skin", "hair", "garment_main", "garment_accent", "shoes"}
    assert set(figure.MATERIAL_OF.values()) <= valid_names


@pytest.mark.parametrize("h", [0.9, 1.2, 1.75])
def test_height_equals_height_m(h):
    fig = figure.build_figure(h)
    zs = [c for b in fig["bones"] for c in (b["head"][2], b["tail"][2])]
    assert max(zs) == pytest.approx(h, rel=1e-9)
    assert min(zs) == pytest.approx(0.0, abs=1e-9)


def test_feet_touch_the_ground():
    fig = figure.build_figure(1.2)
    by = {b["name"]: b for b in fig["bones"]}
    assert by["foot_r"]["tail"][2] == pytest.approx(0.0, abs=1e-9)
    assert by["foot_l"]["tail"][2] == pytest.approx(0.0, abs=1e-9)


def test_legs_are_apart_along_x_axis():
    """Legs stuck together is exactly the old 2D rig's bug — here they must be clearly separated."""
    fig = figure.build_figure(1.2)
    by = {b["name"]: b for b in fig["bones"]}
    assert abs(by["foot_r"]["head"][0] - by["foot_l"]["head"][0]) > 0.05


def test_scales_linearly_with_height():
    a, b = figure.build_figure(1.0), figure.build_figure(2.0)
    for ba, bb in zip(a["bones"], b["bones"]):
        for i in range(3):
            assert bb["tail"][i] == pytest.approx(ba["tail"][i] * 2.0)


def test_is_json_serialisable():
    json.dumps(figure.build_figure(1.2))  # passes if no error is raised


def test_mouth_anchor_is_on_the_head():
    fig = figure.build_figure(1.2)
    by = {b["name"]: b for b in fig["bones"]}
    mz = fig["mouth"]["center"][2]
    assert by["head"]["head"][2] < mz < by["head"]["tail"][2]
    assert fig["mouth"]["width"] > 0
```

- [ ] **Step 2: Run test to verify it fails**

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_stage_figure.py -v
```

Expected: FAIL with `ImportError: cannot import name 'figure'`.

- [ ] **Step 3: Write the implementation**

Create `storyforge/stage/figure.py`:

```python
"""Placeholder character described as PURE DATA — no `bpy` here.

Why this character exists: today `--stage3d` cannot run even once unless someone has downloaded a CC0
mesh file with exactly the needed set of actions, so the whole pipeline is blocked behind a manual job. This
character has bone names, stride and actions KNOWN IN ADVANCE, so it removes that blocker, serves as a fixture for measuring the
acceptance criteria, and is the control group separating "pipeline bugs" from "CC0 asset bugs".

The shapes are deliberately crude: this is a puppet for testing the pipeline, NOT a character to release.

Axis convention as in the rest of the stage: z is height, feet at z = 0, the character looks towards +y
(so body thickness lies on the y axis, width on the x axis).
"""

from __future__ import annotations

# every coordinate in BONES is at this reference height; `build_figure` scales linearly.
REFERENCE_HEIGHT_M = 1.0

# (name, parent, head, tail) — head is the bone's rotation origin, tail is its end.
# adult proportions made childlike: big head, short legs — fits the tales' "round face, dot eyes" style.
BONES: tuple[tuple[str, str | None, tuple[float, float, float], tuple[float, float, float]], ...] = (
    ("root",       None,      (0.000, 0.0, 0.520), (0.000, 0.0, 0.640)),
    ("torso",      "root",    (0.000, 0.0, 0.640), (0.000, 0.0, 0.790)),
    ("head",       "torso",   (0.000, 0.0, 0.790), (0.000, 0.0, 1.000)),
    ("upper_arm_r", "torso",  (-0.090, 0.0, 0.770), (-0.150, 0.0, 0.660)),
    ("hand_r",     "upper_arm_r", (-0.150, 0.0, 0.660), (-0.190, 0.0, 0.560)),
    ("upper_arm_l", "torso",  (0.090, 0.0, 0.770), (0.150, 0.0, 0.660)),
    ("hand_l",     "upper_arm_l", (0.150, 0.0, 0.660), (0.190, 0.0, 0.560)),
    ("thigh_r",    "root",    (-0.055, 0.0, 0.520), (-0.055, 0.0, 0.270)),
    ("foot_r",     "thigh_r", (-0.055, 0.0, 0.270), (-0.055, 0.0, 0.000)),
    ("thigh_l",    "root",    (0.055, 0.0, 0.520), (0.055, 0.0, 0.270)),
    ("foot_l",     "thigh_l", (0.055, 0.0, 0.270), (0.055, 0.0, 0.000)),
    # anchor bone for back-worn accessories — no large shape of its own, only for attaching things.
    ("back",       "torso",   (0.000, 0.045, 0.720), (0.000, 0.085, 0.720)),
)

BONE_NAMES = frozenset(b[0] for b in BONES)

# box wrapping each bone: (width x, thickness y, height z) at REFERENCE_HEIGHT_M.
PARTS: dict[str, tuple[float, float, float]] = {
    "root":        (0.150, 0.090, 0.120),
    "torso":       (0.170, 0.100, 0.150),
    "head":        (0.180, 0.170, 0.210),
    "upper_arm_r": (0.055, 0.055, 0.130),
    "hand_r":      (0.050, 0.050, 0.110),
    "upper_arm_l": (0.055, 0.055, 0.130),
    "hand_l":      (0.050, 0.050, 0.110),
    "thigh_r":     (0.070, 0.070, 0.250),
    "foot_r":      (0.065, 0.100, 0.270),
    "thigh_l":     (0.070, 0.070, 0.250),
    "foot_l":      (0.065, 0.100, 0.270),
    "back":        (0.010, 0.010, 0.010),  # almost invisible: just an anchor point
}

MATERIAL_OF: dict[str, str] = {
    "root": "garment_main", "torso": "garment_main", "head": "skin",
    "upper_arm_r": "skin", "hand_r": "skin", "upper_arm_l": "skin", "hand_l": "skin",
    "thigh_r": "garment_accent", "thigh_l": "garment_accent",
    "foot_r": "shoes", "foot_l": "shoes",
    "back": "garment_main",
}

# mouth anchor at REFERENCE_HEIGHT_M: centre and width. The face looks towards +y so the mouth sticks out on the front of the head.
MOUTH_CENTER = (0.0, -0.088, 0.855)
MOUTH_WIDTH = 0.060


def build_figure(height_m: float) -> dict:
    """Figure description scaled to `height_m`, JSON-able, to embed directly into `scene_plan.json`.

    Returns absolute coordinates (not relative to the parent) because on the Blender side the armature built via
    `edit_bones` also uses absolute coordinates — one fewer easy-to-get-wrong conversion at the boundary of two languages.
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
        "mouth": {
            "center": [c * k for c in MOUTH_CENTER],
            "width": MOUTH_WIDTH * k,
            "parent": "head",
        },
    }
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_stage_figure.py -v && ruff check storyforge/
```

Expected: 10 passed (including the 3 parametrized cases), ruff clean.

If `test_height_equals_height_m` fails, fix the `BONES` table so that the top `head.tail` is exactly `REFERENCE_HEIGHT_M` and the bottom `foot_*.tail` exactly 0 — do **not** loosen the test: all stage geometry (columns, depth, camera) assumes the declared height is the real height.

- [ ] **Step 5: Commit**

```bash
git add storyforge/stage/figure.py tests/test_stage_figure.py
git commit -m "stage: placeholder character described as pure data"
```

---

## Task 2: `stage/figure.py` — pose table and walk cycle

**Files:**
- Modify: `storyforge/stage/figure.py`
- Test: `tests/test_stage_figure.py`

**Interfaces:**
- Consumes: `BONES`, `BONE_NAMES` (Task 1).
- Produces:
  - `POSES: dict[str, dict[str, tuple[float, float, float]]]` — pose name → {bone name → XYZ Euler angles, **degrees**}. Poses: `idle`, `sitting`, `point`, `surprised`, `listen`.
  - `TALK_GESTURES: tuple[dict[str, tuple[float,float,float]], ...]` — four talking gestures, matching `GESTURE_CLIPS` (`talk_a`…`talk_d`).
  - `build_actions(height_m: float, fps: int) -> dict` — `{"<clip name>": {"loop": bool, "frames": int, "stride_m": float | None, "keys": [{"bone":…, "frame":…, "rot_deg":[…]}, …]}}` covering every name in `config/cast/placeholder.yaml: clips`.

**`stride_m` is this task's most important number.** It is the distance one walk cycle covers, and Task 4 uses it so the feet do not slide. It must **match the geometry of the `keys` table itself**: thigh swing amplitude × thigh length × 2 (two steps per cycle). A test guards this.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_stage_figure.py`:

```python
import math


def test_generates_every_declared_clip():
    """CLIP_NAMES is figure.py's contract; Task 3 will check it against config/cast/placeholder.yaml."""
    acts = figure.build_actions(1.2, 25)
    assert set(acts) == set(figure.CLIP_NAMES)


def test_only_real_bones_are_rotated():
    acts = figure.build_actions(1.2, 25)
    for name, act in acts.items():
        for k in act["keys"]:
            assert k["bone"] in figure.BONE_NAMES, f"{name} rotates an unknown bone {k['bone']}"


def test_walk_loops_with_first_frame_equal_to_last():
    """A cycle that does not close jerks once every loop."""
    act = figure.build_actions(1.2, 25)["walk"]
    assert act["loop"] is True
    first = {k["bone"]: k["rot_deg"] for k in act["keys"] if k["frame"] == 1}
    last = {k["bone"]: k["rot_deg"] for k in act["keys"] if k["frame"] == act["frames"]}
    assert first and first.keys() == last.keys()
    for b in first:
        assert first[b] == pytest.approx(last[b], abs=1e-9), f"bone {b} does not close the cycle"


def test_stride_matches_keys_geometry():
    """stride_m must be DERIVABLE from the thigh swing amplitude, not a number typed in arbitrarily.

    One step = the thigh swings from +A to −A; horizontal travel of the thigh tip ≈ 2·L·sin(A). Two steps per cycle.
    """
    h = 1.2
    acts = figure.build_actions(h, 25)
    by = {b["name"]: b for b in figure.build_figure(h)["bones"]}
    L = by["thigh_r"]["head"][2] - by["thigh_r"]["tail"][2]
    angles = [abs(k["rot_deg"][0]) for k in acts["walk"]["keys"] if k["bone"] == "thigh_r"]
    A = math.radians(max(angles))
    assert acts["walk"]["stride_m"] == pytest.approx(4.0 * L * math.sin(A), rel=0.02)


def test_stride_scales_with_height():
    a = figure.build_actions(1.0, 25)["walk"]["stride_m"]
    b = figure.build_actions(2.0, 25)["walk"]["stride_m"]
    assert b == pytest.approx(a * 2.0)


def test_stride_ratio_meets_section_6_4_threshold():
    """spec §6.4 requires stride / height >= 0.35 — the puppet must meet it by itself, otherwise it is useless."""
    h = 1.2
    assert figure.build_actions(h, 25)["walk"]["stride_m"] / h >= 0.35


def test_four_talk_gestures_differ_from_each_other():
    """spec §6.4 requires >= 4 distinct gesture clips; identical ones count as 4 but look like one."""
    acts = figure.build_actions(1.2, 25)
    signatures = [tuple(sorted((k["bone"], tuple(k["rot_deg"])) for k in acts[n]["keys"]))
                  for n in ("talk_a", "talk_b", "talk_c", "talk_d")]
    assert len(set(signatures)) == 4


def test_action_is_json_serialisable():
    json.dumps(figure.build_actions(1.2, 25))
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_stage_figure.py -k "action or walk or stride or gesture_list" -v
```

Expected: FAIL with `AttributeError: module 'storyforge.stage.figure' has no attribute 'build_actions'`.

- [ ] **Step 3: Write the implementation**

Add to `storyforge/stage/figure.py`:

```python
import math

# thigh swing amplitude when walking, degrees. This number decides the stride — changing it changes `stride_m`.
WALK_THIGH_DEG = 26.0
WALK_ARM_DEG = 18.0
WALK_CYCLE_FRAMES = 25  # one cycle (two steps) in 1 s at 25 fps

POSES: dict[str, dict[str, tuple[float, float, float]]] = {
    "idle":      {},
    "listen":    {"head": (0.0, 0.0, 8.0)},
    "point":     {"upper_arm_r": (-75.0, 0.0, 0.0), "hand_r": (-10.0, 0.0, 0.0)},
    "surprised": {"upper_arm_r": (-115.0, 0.0, 0.0), "upper_arm_l": (-115.0, 0.0, 0.0),
                  "head": (-8.0, 0.0, 0.0)},
    "sitting":   {"thigh_r": (-85.0, 0.0, 0.0), "thigh_l": (-85.0, 0.0, 0.0),
                  "foot_r": (85.0, 0.0, 0.0), "foot_l": (85.0, 0.0, 0.0)},
}

# four talking gestures, matching GESTURE_CLIPS = ("talk_a", "talk_b", "talk_c", "talk_d") in plan.py.
# they must be clearly DISTINCT: spec §6.4 counts distinct gestures, and "hands in one pose" is exactly the complaint
# that gave birth to this whole approach.
TALK_GESTURES: tuple[dict[str, tuple[float, float, float]], ...] = (
    {"upper_arm_r": (-42.0, 0.0, 0.0), "hand_r": (-28.0, 0.0, 0.0)},
    {"upper_arm_r": (-28.0, 0.0, -20.0), "hand_r": (-55.0, 0.0, 0.0)},
    {"upper_arm_l": (-38.0, 0.0, 0.0), "hand_l": (-32.0, 0.0, 0.0)},
    {"upper_arm_r": (-30.0, 0.0, 0.0), "upper_arm_l": (-30.0, 0.0, 0.0), "torso": (-5.0, 0.0, 0.0)},
)

_GESTURE_CLIP_NAMES = ("talk_a", "talk_b", "talk_c", "talk_d")

# module contract: exactly these clips are generated. `config/cast/placeholder.yaml` must declare
# an identical set, and Task 3 has a test comparing the two — a mismatch means `apply_clips` SystemExits midway.
CLIP_NAMES = ("idle", "walk", "point", "sit_down", "sitting", "surprised", "listen") + _GESTURE_CLIP_NAMES


def _thigh_length(height_m: float) -> float:
    k = height_m / REFERENCE_HEIGHT_M
    by = {name: (head, tail) for name, _p, head, tail in BONES}
    head, tail = by["thigh_r"]
    return (head[2] - tail[2]) * k


def walk_stride_m(height_m: float) -> float:
    """Distance covered by one CYCLE (two steps), derived from the thigh swing amplitude itself.

    One step is the thigh swinging from +A to −A, the thigh tip sweeping ≈ 2·L·sin(A) horizontally; a cycle has two steps.
    This number must NOT be typed by hand: Task 4 uses it to match root speed to leg rhythm, so if it drifts from
    the geometry the feet slide — exactly the bug `foot_slide_px` was made to catch.
    """
    return 4.0 * _thigh_length(height_m) * math.sin(math.radians(WALK_THIGH_DEG))


def _pose_keys(angles: dict[str, tuple[float, float, float]], frame: int) -> list[dict]:
    return [{"bone": b, "frame": frame, "rot_deg": list(r)} for b, r in sorted(angles.items())]


def _walk_keys(n: int) -> list[dict]:
    """Four keys: right leg forward → passing → left leg forward → passing → back to the first key."""
    a, arm = WALK_THIGH_DEG, WALK_ARM_DEG
    mocs = (
        (1, {"thigh_r": (a, 0, 0), "thigh_l": (-a, 0, 0),
             "upper_arm_r": (-arm, 0, 0), "upper_arm_l": (arm, 0, 0)}),
        (1 + n // 4, {"thigh_r": (0, 0, 0), "thigh_l": (0, 0, 0),
                      "upper_arm_r": (0, 0, 0), "upper_arm_l": (0, 0, 0)}),
        (1 + n // 2, {"thigh_r": (-a, 0, 0), "thigh_l": (a, 0, 0),
                      "upper_arm_r": (arm, 0, 0), "upper_arm_l": (-arm, 0, 0)}),
        (1 + 3 * n // 4, {"thigh_r": (0, 0, 0), "thigh_l": (0, 0, 0),
                          "upper_arm_r": (0, 0, 0), "upper_arm_l": (0, 0, 0)}),
        (1 + n, {"thigh_r": (a, 0, 0), "thigh_l": (-a, 0, 0),
                 "upper_arm_r": (-arm, 0, 0), "upper_arm_l": (arm, 0, 0)}),
    )
    out: list[dict] = []
    for f, angles in mocs:
        out += _pose_keys({b: tuple(float(x) for x in r) for b, r in angles.items()}, f)
    return out


def build_actions(height_m: float, fps: int) -> dict:
    """Every action of the placeholder character, JSON-able, to embed into `scene_plan.json`.

    Static poses still produce a two-frame action with identical frames, so every clip follows the same path in
    `apply_clips` (a clip with no action is a `SystemExit` there).
    """
    n = max(4, round(WALK_CYCLE_FRAMES * fps / 25))
    acts: dict[str, dict] = {
        "walk": {"loop": True, "frames": 1 + n, "stride_m": walk_stride_m(height_m),
                 "keys": _walk_keys(n)},
    }
    static = {"idle": POSES["idle"], "listen": POSES["listen"], "point": POSES["point"],
            "surprised": POSES["surprised"], "sitting": POSES["sitting"],
            "sit_down": POSES["sitting"]}
    for name, angles in static.items():
        acts[name] = {"loop": False, "frames": 2, "stride_m": None,
                     "keys": _pose_keys(angles, 1) + _pose_keys(angles, 2)}
    for name, angles in zip(_GESTURE_CLIP_NAMES, TALK_GESTURES):
        acts[name] = {"loop": False, "frames": 2, "stride_m": None,
                     "keys": _pose_keys(angles, 1) + _pose_keys(angles, 2)}
    return acts
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_stage_figure.py -v
```

Expected: **every case green**. This task must not be committed while any test is red.

If `test_stride_ratio_meets_section_6_4_threshold` fails, **increase `WALK_THIGH_DEG`** (or lengthen the thigh in `BONES`) until it passes — do not lower the threshold: 0.35 is the number in spec §6.4.

- [ ] **Step 5: Commit**

```bash
git add storyforge/stage/figure.py tests/test_stage_figure.py
git commit -m "stage: poses and walk cycle of the placeholder character, stride derived from geometry"
```

---

## Task 3: The `placeholder` archetype and the `builtin:` path down to Blender

**Files:**
- Create: `config/cast/placeholder.yaml`
- Create: `storyforge/stage/blender/figure_builder.py`
- Modify: `storyforge/core/config.py` (add `ArchetypeConfig.stride_m`, `ArchetypeConfig.mouth_slot`)
- Modify: `storyforge/core/vocab.py` (add `placeholder` to `ARCHETYPES`)
- Modify: `storyforge/stage/cast.py` (`CastSpec.stride_m`, `CastSpec.figure`)
- Modify: `storyforge/stage/plan.py` (`CharPlan.figure`, `CharPlan.actions`, `CharPlan.stride_m`; `PLAN_VERSION` 4 → 5)
- Modify: `storyforge/stage/blender/build_scene.py` (accept `mesh` of the form `builtin:<name>`, `EXPECTED_PLAN_VERSION` → 5)
- Test: `tests/test_stage_cast.py`, `tests/test_stage_plan.py`

**Interfaces:**
- Consumes: `figure.build_figure(height_m)`, `figure.build_actions(height_m, fps)` (Task 1–2).
- Produces:
  - `ArchetypeConfig.stride_m: float | None` — distance of one `walk` clip cycle at `height_m`; `null` for an unmeasured mesh.
  - `ArchetypeConfig.mouth_slot: str | None` — name of the bone carrying the mouth shape; `null` = the archetype has no mouth yet.
  - `CastSpec.stride_m: float | None`, `CastSpec.figure: dict | None`, `CastSpec.actions: dict | None`.
  - `CharPlan.figure: dict | None`, `CharPlan.actions: dict | None`, `CharPlan.stride_m: float | None`, `CharPlan.mouth_slot: str | None`, `CharPlan.prop_meshes: list[dict]`; `ClipRef.cycles: float | None`. `PLAN_VERSION` 4 → 5 (exactly once for all of Phase 2).
  - In `build_scene.py`: if `mesh` starts with `builtin:` then do **not** call `import_scene.gltf`; call `figure_builder.build(cp)` instead.

Convention: `mesh: "builtin:blockman"` is the placeholder character. When `resolve_cast` sees the `builtin:` prefix it calls `figure.build_figure`/`build_actions` and puts the result into `CastSpec`; every other mesh leaves `figure`/`actions` as `None`.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_stage_cast.py`:

```python
def test_placeholder_archetype_carries_figure_and_actions():
    p = _palette()
    spec = cast.resolve_cast("mannequin", "placeholder", {}, [], p)
    assert spec.mesh.startswith("builtin:")
    assert spec.figure is not None and spec.actions is not None
    assert spec.stride_m is not None and spec.stride_m > 0
    # figure must have exactly the archetype's declared height
    zs = [c for b in spec.figure["bones"] for c in (b["head"][2], b["tail"][2])]
    assert max(zs) == pytest.approx(spec.height_m)


def test_real_mesh_archetype_carries_no_figure():
    p = _palette()
    spec = cast.resolve_cast("co-be", "child_girl", {}, [], p)
    assert not spec.mesh.startswith("builtin:")
    assert spec.figure is None and spec.actions is None


def test_placeholder_declares_every_bone_measure_stage_needs():
    from storyforge.core.config import load_archetype

    bones = load_archetype("placeholder").bones
    assert "foot_r" in bones and "hand_r" in bones


def test_clips_in_yaml_match_figure_exactly():
    """One name off means `apply_clips` SystemExits midway on the GPU machine, not here."""
    from storyforge.core.config import load_archetype

    from storyforge.stage import figure

    assert set(load_archetype("placeholder").clips) == set(figure.CLIP_NAMES)
```

Add to `tests/test_stage_plan.py`:

```python
def test_plan_carries_figure_when_using_placeholder_archetype(tmp_path):
    from storyforge.core.config import load_animate, load_style

    class _CD:
        archetype = "placeholder"
        palette: dict = {}
        accessories: list = []

    class _S:
        story_id = "s-01"
        style_key = "gems-cutout"
        palette_key = "warm-ochre"
        characters = {"co-be": _CD()}

    sp = P.build_scene_plan(
        0, _Scene(1, [_Char("co-be")]), SceneSpan(1, 0.0, 8.0), _timeline(), _clips(tmp_path),
        [], _S(), Ground.default(), SCFG, load_style(), load_animate(), "vi", {},
    )
    c = sp.cast[0]
    assert c.figure is not None and c.actions is not None
    assert "walk" in c.actions
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_stage_cast.py tests/test_stage_plan.py -k "placeholder or figure" -v
```

Expected: FAIL — `ConfigError` because `config/cast/placeholder.yaml` does not exist yet.

- [ ] **Step 3: Write `config/cast/placeholder.yaml`**

```yaml
# PLACEHOLDER character — built entirely in code, no mesh file at all.
# Used to run the whole pipeline before a CC0 mesh exists, and as the control group separating
# "pipeline bugs" from "CC0 asset bugs". NOT used for release.
version: 1
mesh: "builtin:blockman"   # builtin: prefix = built by storyforge/stage/figure.py, no file import
height_m: 1.20
stride_m: null             # derived from figure.walk_stride_m(height_m) when mesh is builtin:
mouth_slot: head

# Our bone names → real bone names. With builtin: both sides match because we build the skeleton ourselves.
bones:
  root: root
  head: head
  hand_r: hand_r
  hand_l: hand_l
  foot_r: foot_r
  foot_l: foot_l
  back: back

materials: [skin, hair, garment_main, garment_accent, shoes]
defaults:
  skin: "#E8C49A"
  hair: "#1A1A1A"
  garment_main: "#A6462E"
  garment_accent: "#F2EAD8"
  shoes: "#1A1A1A"

slots: [head, hand_r, hand_l, back]

# With builtin:, action names equal clip names because figure.build_actions generates them itself.
clips:
  idle: idle
  walk: walk
  talk_a: talk_a
  talk_b: talk_b
  talk_c: talk_c
  talk_d: talk_d
  point: point
  sit_down: sit_down
  sitting: sitting
  surprised: surprised
  listen: listen
```

- [ ] **Step 4: Thread `stride_m`, `mouth_slot`, `figure`, `actions` through the four layers**

In `storyforge/core/config.py`, add to `ArchetypeConfig`:

```python
    stride_m: float | None = None   # distance of one `walk` clip cycle, metres, at height_m
    mouth_slot: str | None = None   # bone carrying the mouth shape; None = archetype has no mouth yet
```

In `storyforge/core/vocab.py`, add `"placeholder"` to `ARCHETYPES` with a Vietnamese comment saying clearly that this is a puppet for testing the pipeline, not for release.

In `storyforge/stage/cast.py`, add to `CastSpec`: `stride_m: float | None`, `figure: dict | None`, `actions: dict | None`, `mouth_slot: str | None`; and in `resolve_cast`:

```python
    fig = acts = None
    stride = a.stride_m
    if a.mesh.startswith(BUILTIN_PREFIX):
        from storyforge.stage import figure as fig_mod

        fig = fig_mod.build_figure(a.height_m)
        acts = fig_mod.build_actions(a.height_m, BUILTIN_FPS)
        stride = acts["walk"]["stride_m"]
```

with `BUILTIN_PREFIX = "builtin:"` and `BUILTIN_FPS = 25` as module constants with a comment: 25 must match `style.render.fps`; a test guards it.

In `storyforge/stage/plan.py`, make **all** of Phase 2's schema changes in ONE go, then Tasks 4–6 only fill and consume:

- `CharPlan` gains: `figure: dict | None`, `actions: dict | None`, `stride_m: float | None`, `mouth_slot: str | None`, `prop_meshes: list[dict]` (empty by default).
- `ClipRef` gains: `cycles: float | None = None` (filled by Task 4).
- Read all of them in `from_json`; fill `figure`/`actions`/`stride_m`/`mouth_slot`/`prop_meshes` in `build_scene_plan` from `CastSpec`.
- Raise `PLAN_VERSION` **4 → 5 exactly once**, with a note on the reason in the same style as previous times, and update `EXPECTED_PLAN_VERSION` in `build_scene.py`.

One bump for all of Phase 2: no plan file has been written outside test temp directories yet, so three intermediate version numbers are unnecessary — and three bumps in one plan are three chances for two constants to drift apart.

- [ ] **Step 5: Write `storyforge/stage/blender/figure_builder.py`**

```python
"""Build the placeholder character from the description in the plan. RUNS INSIDE BLENDER.

Imports nothing from `storyforge` and does not read `config/` — everything needed is already in
`CharPlan.figure` and `CharPlan.actions` (see storyforge/stage/figure.py).

Parts are attached to bones by BONE PARENTING (each box is a child of one bone), not skinning:
the tales' style is flat colour areas with thin outlines, rigid jointed pieces fit it better than deforming skin,
and it removes a whole class of weighting bugs.
"""

import math

import bpy
from mathutils import Vector


def _add_armature(name, bones):
    arm_data = bpy.data.armatures.new(f"{name}_arm")
    arm = bpy.data.objects.new(f"{name}_arm", arm_data)
    bpy.context.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for b in bones:
        eb = arm_data.edit_bones.new(b["name"])
        eb.head, eb.tail = Vector(b["head"]), Vector(b["tail"])
    for b in bones:
        if b["parent"]:
            arm_data.edit_bones[b["name"]].parent = arm_data.edit_bones[b["parent"]]
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm


def _add_part(name, bone, size, mat):
    """Box wrapping a bone, centred at the head–tail midpoint, parented as a child of that bone."""
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    ob = bpy.context.active_object
    ob.name = f"{name}_{bone['name']}"
    ob.scale = Vector(size)
    ob.location = (Vector(bone["head"]) + Vector(bone["tail"])) / 2.0
    ob.data.materials.append(mat)
    return ob


def build(cp, flat_material, hex_to_rgba):
    """Return `(added_objects, armature)`. `flat_material`/`hex_to_rgba` are passed in by build_scene so
    the two paths (builtin and glTF) share ONE way of creating materials, without diverging."""
    fig, acts = cp["figure"], cp["actions"]
    if fig is None or acts is None:
        raise SystemExit(f"figure_builder: character {cp['char']!r} declares builtin: but the plan has no figure/actions")
    name = cp["char"]
    arm = _add_armature(name, fig["bones"])
    mats = {slot: flat_material(f"{name}_{slot}", hex_to_rgba(h)) for slot, h in cp["materials"].items()}
    added = [arm]
    for b in fig["bones"]:
        mat = mats.get(b["material"]) or next(iter(mats.values()))
        ob = _add_part(name, b, b["part"], mat)
        ob.parent = arm
        ob.parent_type = "BONE"
        ob.parent_bone = b["name"]
        ob.matrix_parent_inverse = arm.pose.bones[b["name"]].matrix.inverted()
        added.append(ob)
    for name, act in acts.items():
        _make_action(arm, name, act)
    return added, arm


def _make_action(arm, name, act):
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = action
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
    for k in act["keys"]:
        pb = arm.pose.bones[k["bone"]]
        pb.rotation_euler = [math.radians(a) for a in k["rot_deg"]]
        pb.keyframe_insert("rotation_euler", frame=k["frame"])
    arm.animation_data.action = None
```

In `build_scene.py`, replace the glTF import call with a branch:

```python
        if cp["mesh"].startswith("builtin:"):
            added, _arm = figure_builder.build(cp, flat_material, hex_to_rgba)
            roots = [o for o in added if o.parent is None]
        else:
            before = set(bpy.context.scene.objects)
            bpy.ops.import_scene.gltf(filepath=str(ASSETS_DIR / cp["mesh"]))
            added = [o for o in bpy.context.scene.objects if o not in before]
            roots = [o for o in added if o.parent is None]
```

The height measuring and rescaling below is **skipped** for `builtin:` (the figure is already `height_m` by construction) — add the condition and a comment saying so.

- [ ] **Step 6: Run tests to verify they pass**

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/ -q && ruff check storyforge/ scripts/
```

Expected: every case green, including Task 2's `test_moi_clip_trong_placeholder_deu_co_action`. `passed` count ≥ 566 + the new cases.

- [ ] **Step 7: Commit**

```bash
git add config/cast/placeholder.yaml storyforge/stage/blender/figure_builder.py storyforge/stage/blender/build_scene.py storyforge/stage/cast.py storyforge/stage/plan.py storyforge/core/config.py storyforge/core/vocab.py tests/test_stage_cast.py tests/test_stage_plan.py
git commit -m "stage: placeholder archetype built in code, runs without a CC0 mesh"
```

---

## Task 4: Match stride to speed — feet stop sliding

This is the task that closes the number-one complaint ("there are no footsteps") at a measurable level: `foot_slide_px < 2` **cannot be met** today because nothing ties root speed to leg rhythm.

**Files:**
- Modify: `storyforge/stage/plan.py` (`ClipRef.cycles`, compute cycle count)
- Modify: `storyforge/stage/blender/build_scene.py` (use `cycles` instead of the old formula)
- Test: `tests/test_stage_plan.py`

**Interfaces:**
- Consumes: `CharPlan.stride_m` (Task 3), `char_path` returns `(path, walk_end_s)` (Phase 1).
- Produces: `ClipRef.cycles: float | None` — number of clip cycles to play within its span; `None` = keep the old behaviour (`total / src_len`).

The formula, which is the entire content of the task: distance walked `d` (metres, from the two ends of `path`) divided by `stride_m` gives **the number of cycles to play**. Put it into `ClipRef.cycles` of the `walk` clip. Blender sets `strip.repeat = cycles` — so every metre walked always corresponds to the same amount of leg rhythm, however long the source clip is.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_stage_plan.py`:

```python
def test_walk_cycle_count_is_distance_over_stride():
    ref = P.walk_cycles(distance_m=3.6, stride_m=0.45)
    assert ref == pytest.approx(8.0)


def test_invalid_stride_does_not_force_cycles():
    """stride_m None (unmeasured mesh) or <= 0 → return None, Blender keeps the old behaviour."""
    assert P.walk_cycles(3.6, None) is None
    assert P.walk_cycles(3.6, 0.0) is None


def test_standing_still_has_no_cycles():
    assert P.walk_cycles(0.0, 0.45) is None


def test_walk_clip_in_plan_carries_cycle_count(tmp_path):
    from storyforge.core.config import load_animate, load_style

    class _CD:
        archetype = "placeholder"
        palette: dict = {}
        accessories: list = []

    class _S:
        story_id = "s-01"
        style_key = "gems-cutout"
        palette_key = "warm-ochre"
        characters = {"co-be": _CD()}

    sp = P.build_scene_plan(
        0, _Scene(1, [_Char("co-be", motion="enter_left")]), SceneSpan(1, 0.0, 12.0), _timeline(),
        _clips(tmp_path), [], _S(), Ground.default(), SCFG, load_style(), load_animate(), "vi", {},
    )
    c = sp.cast[0]
    walk = next(r for r in c.clips if r.name == "walk")
    d = abs(c.path[-1].xy[0] - c.path[0].xy[0])
    assert walk.cycles == pytest.approx(d / c.stride_m, rel=1e-6)
    # non-walk clips are not forced into cycles
    assert all(r.cycles is None for r in c.clips if r.name != "walk")
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_stage_plan.py -k "period or stride_and_step" -v
```

Expected: FAIL with `AttributeError: ... has no attribute 'walk_cycles'`.

- [ ] **Step 3: Write the implementation**

`ClipRef.cycles` was already added to the schema in Task 3; this task only FILLS it. Add to `plan.py`:

```python
def walk_cycles(distance_m: float, stride_m: float | None) -> float | None:
    """Number of `walk` clip cycles needed to cover `distance_m` without foot slide.

    This is the ONLY constraint tying root speed to leg rhythm. Without it the root slides sideways at a
    fixed `WALK_SPEED_MPS` while the clip plays at its own rhythm, and the feet slide on the floor —
    exactly what the `foot_slide_px < 2` criterion (spec §6.4) was made to catch.

    Returns `None` when it cannot be computed (mesh stride not measured, or character standing still): Blender then
    keeps the old behaviour instead of forcing a made-up number.
    """
    if not stride_m or stride_m <= 0 or distance_m <= 0:
        return None
    return distance_m / stride_m
```

In `build_scene_plan`, once `path` and `track` exist, compute `d` from the two ends of `path` and assign `cycles` to every `ClipRef` named `"walk"`:

```python
        d_walk = abs(path[-1].xy[0] - path[0].xy[0]) if len(path) > 1 else 0.0
        cyc = walk_cycles(d_walk, spec.stride_m)
        track = [replace(r, cycles=cyc) if r.name == "walk" else r for r in track]
```

(`from dataclasses import replace` at the top of the file if not there yet.)

In `build_scene.py::apply_clips`, replace where `repeat` is computed:

```python
        # `cycles` is computed by the plan from the real distance divided by the clip's own stride (plan.walk_cycles):
        # that is what keeps the feet from sliding. Without it, fall back to the action's native rhythm.
        if ref.get("cycles"):
            strip.repeat = max(0.01, float(ref["cycles"]))
        else:
            strip.repeat = max(1.0, want / src_len)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/ -q && ruff check storyforge/
```

Expected: every case green.

- [ ] **Step 5: Commit**

```bash
git add storyforge/stage/plan.py storyforge/stage/blender/build_scene.py tests/test_stage_plan.py
git commit -m "stage: match walk cycle count to distance so feet do not slide"
```

---

## Task 5: Rhubarb lip-sync appears in Blender

Closes complaint number three. `CharPlan.mouth` has been built since Phase 1 but **nothing reads it** — Phase 1 renders mute characters.

**Files:**
- Create: `storyforge/stage/blender/mouth.py`
- Modify: `storyforge/stage/blender/build_scene.py`
- Modify: `storyforge/stage/figure.py` (six mouth shapes)
- Test: `tests/test_stage_figure.py`

**Interfaces:**
- Consumes: `CharPlan.mouth` (`list[{"start_s","end_s","viseme"}]`), `CharPlan.figure["mouth"]`, `CastSpec.mouth_slot`.
- Produces:
  - `figure.MOUTH_SHAPES: dict[str, tuple[float, float]]` — viseme `A`–`F` → `(width, height)` relative to `MOUTH_WIDTH`.
  - `figure.build_mouth(height_m) -> dict` — `{"center": [...], "parent": "head", "shapes": {"A": [w,h], ...}}`
  - `mouth.apply(armature, cp, fps)` — builds six mouth shapes, keys `hide_viewport`/`hide_render` by cue.

The six mouth shapes match the existing `MOUTH_SPRITE_KEYS` in `config.py` (`A` closed, `B` slightly open, `C` half open, `D` round, `E` wide, `F` pursed) and `viseme_map` in `config/animate.yaml` — **do not invent another set**.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_stage_figure.py`:

```python
def test_six_mouth_shapes_match_existing_key_set():
    from storyforge.core.config import MOUTH_SPRITE_KEYS

    assert set(figure.MOUTH_SHAPES) == set(MOUTH_SPRITE_KEYS)


def test_closed_mouth_shape_is_lowest_and_E_is_most_open():
    openness = {k: v[1] for k, v in figure.MOUTH_SHAPES.items()}
    assert openness["A"] == min(openness.values()), "A is the closed mouth so it must be the lowest"
    assert openness["E"] == max(openness.values()), "E is wide open so it must be the tallest"


def test_every_mouth_shape_has_positive_size():
    for k, (w, h) in figure.MOUTH_SHAPES.items():
        assert w > 0 and h > 0, f"mouth shape {k} has a non-positive size"


def test_build_mouth_scales_with_height():
    a, b = figure.build_mouth(1.0), figure.build_mouth(2.0)
    assert b["center"][2] == pytest.approx(a["center"][2] * 2.0)
    assert set(b["shapes"]) == set(figure.MOUTH_SHAPES)
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_stage_figure.py -k "mouth or mouth_layout" -v
```

Expected: FAIL with `AttributeError: ... has no attribute 'MOUTH_SHAPES'`.

- [ ] **Step 3: Write the pure Python part**

Add to `storyforge/stage/figure.py`:

```python
# six mouth shapes, matching MOUTH_SPRITE_KEYS in core/config.py and viseme_map in config/animate.yaml.
# (width, height) as ratios of MOUTH_WIDTH — do not invent another key set, `lipsync.py`
# already maps Rhubarb A..H,X onto exactly these six keys.
MOUTH_SHAPES: dict[str, tuple[float, float]] = {
    "A": (1.00, 0.10),   # closed
    "B": (0.95, 0.28),   # slightly open
    "C": (0.90, 0.52),   # half open
    "D": (0.62, 0.62),   # round
    "E": (1.05, 0.80),   # wide open
    "F": (1.00, 0.16),   # pursed
}


def build_mouth(height_m: float) -> dict:
    """Anchor and six mouth shapes, scaled, JSON-able."""
    k = height_m / REFERENCE_HEIGHT_M
    w = MOUTH_WIDTH * k
    return {
        "center": [c * k for c in MOUTH_CENTER],
        "parent": "head",
        "width": w,  # kept: Task 1 already has a test reading this key, and it is the nominal width
        "shapes": {name: [w * fw, w * fh] for name, (fw, fh) in MOUTH_SHAPES.items()},
    }
```

and have `build_figure` return `"mouth": build_mouth(height_m)` instead of the old dict (update `test_mouth_anchor_is_on_the_head` if needed — it only reads `center`/`width`; if switching to `shapes`, fix the test to match **after** understanding why).

- [ ] **Step 4: Write `storyforge/stage/blender/mouth.py`**

```python
"""Lip-sync: six flat shapes attached to the head bone, exactly one visible per frame. RUNS IN BLENDER.

Why shapes and not a pasted-over sprite: the 2D version's "mouth coming apart" bug was precisely from
pasting a mouth sprite over a face that ALREADY HAD a drawn mouth. Here the mouth is geometry of the head, so
it can no longer come apart — it turns, tilts and is occluded along with the head.

Imports nothing from `storyforge`.
"""

import bpy
from mathutils import Vector

def apply(armature, cp, fps, ink_material):
    """Build six mouth shapes and key show/hide per `cp["mouth"]`. With no cues build nothing."""
    cues = cp.get("mouth") or []
    fig = cp.get("figure")
    slot = cp.get("mouth_slot")
    if not cues or not fig or not slot:
        if cues and not (fig and slot):
            print(f"build_scene: WARNING character {cp['char']!r} has {len(cues)} lip-sync cues "
                  f"but the archetype declares no mouth_slot/figure — will render MUTE")
        return []
    m = fig["mouth"]
    objs = {}
    for name, (w, h) in m["shapes"].items():
        bpy.ops.mesh.primitive_plane_add(size=1.0)
        ob = bpy.context.active_object
        ob.name = f"{cp['char']}_mouth_{name}"
        ob.scale = Vector((w, 1.0, h))
        ob.rotation_euler = (1.5708, 0.0, 0.0)  # stand it upright, facing front (−y)
        ob.location = Vector(m["center"])
        ob.data.materials.append(ink_material)
        ob.parent = armature
        ob.parent_type = "BONE"
        ob.parent_bone = slot
        ob.matrix_parent_inverse = armature.pose.bones[slot].matrix.inverted()
        objs[name] = ob

    # default: hide all at frame 1, then each cue turns on exactly one shape over its span.
    for ob in objs.values():
        _key_visible(ob, 1, False)
    for c in cues:
        ob = objs.get(c["viseme"])
        if ob is None:
            continue  # viseme_map already filtered; skip unknown keys, do not crash the build
        f0 = 1 + round(c["start_s"] * fps)
        f1 = 1 + round(c["end_s"] * fps)
        _key_visible(ob, max(1, f0 - 1), False)
        _key_visible(ob, f0, True)
        _key_visible(ob, f1, False)
    return list(objs.values())


def _key_visible(ob, frame, visible):
    ob.hide_viewport = not visible
    ob.hide_render = not visible
    ob.keyframe_insert("hide_viewport", frame=frame)
    ob.keyframe_insert("hide_render", frame=frame)
    # show/hide is a DISCRETE property: linear interpolation would give a meaningless "half visible" half frame.
    if ob.animation_data and ob.animation_data.action:
        for fc in ob.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"
```

In `build_scene.py`, after `apply_clips`, call `mouth.apply(armature, cp, fps, ink_mat)` and add the result to the character's object list; remove the warning line "plan has lip-sync cues but Phase 1 does not read them" added in the previous fix round. `CharPlan.mouth_slot` has existed since Task 3 and `build_scene_plan` already fills it — this task only reads it. Do not touch `PLAN_VERSION`.

- [ ] **Step 5: Run tests to verify they pass**

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/ -q && ruff check storyforge/
```

- [ ] **Step 6: Commit**

```bash
git add storyforge/stage/figure.py storyforge/stage/blender/mouth.py storyforge/stage/blender/build_scene.py storyforge/stage/plan.py tests/test_stage_figure.py
git commit -m "stage: mouth shapes are head geometry, keyed by Rhubarb cues"
```

---

## Task 6: Vietnamese props built in code

CC0 libraries will not have a crow-beak headscarf, a conical leaf hat or a rattan basket. That is the price of choosing CC0, and spec §4.2 promised to solve it by building them parametrically.

**Files:**
- Create: `storyforge/stage/props_geometry.py`
- Create: `storyforge/stage/blender/props_builder.py`
- Modify: `storyforge/stage/cast.py` (embed prop geometry into `CastSpec`)
- Modify: `storyforge/stage/plan.py` (`CharPlan.prop_meshes`)
- Modify: `storyforge/stage/blender/build_scene.py`
- Test: `tests/test_stage_props.py`

**Interfaces:**
- Consumes: `ACCESSORY_SLOTS` (`storyforge/stage/cast.py`, already exists).
- Produces:
  - `props_geometry.BUILDERS: dict[str, Callable[[float], dict]]` — prop name → function taking `scale_m` and returning `{"verts": [[x,y,z],…], "faces": [[i,…],…], "material": "<slot>"}`.
  - `props_geometry.build(name: str, scale_m: float) -> dict`
  - `CastSpec.prop_meshes: list[dict]` — `[{"name":…, "slot":…, "mesh": {...}}, …]` (the matching field on `CharPlan` exists since Task 3)
  - `props_builder.build(armature, cp, bones_map, flat_material, hex_to_rgba) -> list`

Every prop must be present in `ACCESSORY_SLOTS`, and vice versa — a test guards that the two tables do not drift apart.

- [ ] **Step 1: Write the failing test**

Create `tests/test_stage_props.py`:

```python
"""props: Vietnamese prop geometry generated in pure Python, measurable without Blender."""

import json

import pytest

from storyforge.stage import props_geometry as pg
from storyforge.stage.cast import ACCESSORY_SLOTS


def test_the_two_tables_do_not_drift_apart():
    """Every accessory declared in ACCESSORY_SLOTS must be buildable, and vice versa."""
    assert set(pg.BUILDERS) == set(ACCESSORY_SLOTS)


@pytest.mark.parametrize("name", sorted(ACCESSORY_SLOTS))
def test_every_prop_builds_and_is_watertight(name):
    m = pg.build(name, 0.18)
    assert len(m["verts"]) >= 4, f"{name} has too few vertices"
    assert len(m["faces"]) >= 1
    for f in m["faces"]:
        assert len(f) >= 3, f"{name} has a face with fewer than 3 vertices"
        for i in f:
            assert 0 <= i < len(m["verts"]), f"{name} has a face pointing outside the vertex array"


@pytest.mark.parametrize("name", sorted(ACCESSORY_SLOTS))
def test_size_is_proportional_to_scale(name):
    a, b = pg.build(name, 0.10), pg.build(name, 0.20)
    def width(m):
        xs = [v[0] for v in m["verts"]]
        return max(xs) - min(xs)
    assert width(b) == pytest.approx(width(a) * 2.0, rel=1e-9)


@pytest.mark.parametrize("name", sorted(ACCESSORY_SLOTS))
def test_material_slot_is_valid(name):
    valid_names = {"skin", "hair", "garment_main", "garment_accent", "shoes"}
    assert pg.build(name, 0.18)["material"] in valid_names


@pytest.mark.parametrize("name", sorted(ACCESSORY_SLOTS))
def test_is_json_serialisable(name):
    json.dumps(pg.build(name, 0.18))


def test_unknown_prop_is_rejected():
    with pytest.raises(ValueError, match="prop"):
        pg.build("no-such-thing", 0.18)


def test_conical_hat_is_a_cone():
    """Check one concrete shape, not just the generic form: the conical hat must be pointed at the top."""
    m = pg.build("conical-hat", 0.20)
    zs = [v[2] for v in m["verts"]]
    apex = [v for v in m["verts"] if v[2] == pytest.approx(max(zs))]
    assert len(apex) == 1, "the conical hat must have exactly one apex"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_stage_props.py -v
```

Expected: FAIL with `ImportError: cannot import name 'props_geometry'`.

- [ ] **Step 3: Write `storyforge/stage/props_geometry.py`**

```python
"""Vietnamese prop geometry, generated in pure Python — no `bpy` here.

CC0 character libraries have no crow-beak headscarf, conical leaf hat or rattan basket; that is the price of choosing CC0
(spec §4.2). Parametric building is deterministic, costs 0 USD and is MEASURABLE by tests without Blender —
that is exactly why the geometry lives in the pure Python layer and not in the Blender script.

Shapes are deliberately simple: the tales' style is flat colour areas with thin outlines, much detail is unreadable
at release size.

Unit: metres. `scale_m` is the prop's nominal width.
"""

from __future__ import annotations

import math

_TAU = 2.0 * math.pi


def _ring(n: int, r: float, z: float) -> list[list[float]]:
    return [[r * math.cos(_TAU * i / n), r * math.sin(_TAU * i / n), z] for i in range(n)]


def _side_faces(n: int, lo: int, hi: int) -> list[list[int]]:
    return [[lo + i, lo + (i + 1) % n, hi + (i + 1) % n, hi + i] for i in range(n)]


def _cone(scale_m: float, prop_height: float, n: int = 16) -> tuple[list, list]:
    r = scale_m / 2.0
    verts = _ring(n, r, 0.0) + [[0.0, 0.0, prop_height]]
    apex = n
    faces = [[i, (i + 1) % n, apex] for i in range(n)]
    faces.append(list(range(n)))  # bottom
    return verts, faces


def _cylinder(scale_m: float, prop_height: float, n: int = 12) -> tuple[list, list]:
    r = scale_m / 2.0
    verts = _ring(n, r, 0.0) + _ring(n, r, prop_height)
    faces = _side_faces(n, 0, n) + [list(range(n)), list(range(n, 2 * n))]
    return verts, faces


def _conical_hat(scale_m: float) -> dict:
    """Conical leaf hat: a cone with a wide brim."""
    v, f = _cone(scale_m, scale_m * 0.55)
    return {"verts": v, "faces": f, "material": "garment_accent"}


def _beaked_headscarf(scale_m: float) -> dict:
    """Crow-beak headscarf: a lower cone than the hat, hugging the head — same form but flatter and darker."""
    v, f = _cone(scale_m, scale_m * 0.30)
    return {"verts": v, "faces": f, "material": "garment_main"}


def _triangle_scarf(scale_m: float) -> dict:
    """Triangular kerchief tied on the head: one flat three-vertex panel."""
    r = scale_m / 2.0
    verts = [[-r, 0.0, 0.0], [r, 0.0, 0.0], [0.0, -r * 0.4, -r * 1.1]]
    return {"verts": verts, "faces": [[0, 1, 2]], "material": "garment_main"}


def _rattan_basket(scale_m: float) -> dict:
    """Rattan basket: cylindrical body plus a handle that is a STRIP of faces with thickness.

    The handle must be a real strip (two arcs offset along the y axis then joined), not a line: a
    "face" with repeated vertex indices is a degenerate face — Blender swallows it silently and the handle vanishes from the frame.
    """
    v, f = _cylinder(scale_m, scale_m * 0.8)
    r = scale_m / 2.0
    day = scale_m * 0.05          # handle thickness along the y axis
    n = 7                          # number of points on the arc
    n0 = len(v)
    for i in range(n):
        a = math.pi * i / (n - 1)
        x, z = r * math.cos(a), scale_m * 0.8 + r * 0.55 * math.sin(a)
        v.append([x, -day, z])
        v.append([x, +day, z])
    for i in range(n - 1):
        a0, a1 = n0 + 2 * i, n0 + 2 * (i + 1)
        f.append([a0, a0 + 1, a1 + 1, a1])
    return {"verts": v, "faces": f, "material": "garment_accent"}


def _round_glasses(scale_m: float) -> dict:
    """Round glasses: two thin rings side by side."""
    r = scale_m / 4.0
    verts, faces = [], []
    for side in (-r * 1.1, r * 1.1):
        base = len(verts)
        verts += [[side + r * math.cos(_TAU * i / 10), 0.0, r * math.sin(_TAU * i / 10)]
                  for i in range(10)]
        faces.append([base + i for i in range(10)])
    return {"verts": verts, "faces": faces, "material": "shoes"}


def _cloth_bag(scale_m: float) -> dict:
    """Cloth bag worn on the back: a flat box."""
    x, y, z = scale_m / 2.0, scale_m * 0.12, scale_m * 0.6
    verts = [[sx * x, sy * y, sz * z] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    faces = [[0, 1, 3, 2], [4, 5, 7, 6], [0, 1, 5, 4], [2, 3, 7, 6], [0, 2, 6, 4], [1, 3, 7, 5]]
    return {"verts": verts, "faces": faces, "material": "garment_main"}


BUILDERS = {
    "conical-hat": _conical_hat,
    "crow-beak-scarf": _beaked_headscarf,
    "triangle-scarf": _triangle_scarf,
    "rattan-basket": _rattan_basket,
    "round-glasses": _round_glasses,
    "cloth-bag": _cloth_bag,
}


def build(name: str, scale_m: float) -> dict:
    fn = BUILDERS.get(name)
    if fn is None:
        raise ValueError(f"prop {name!r} has no builder function in props_geometry.BUILDERS")
    if scale_m <= 0:
        raise ValueError(f"scale_m must be positive, got {scale_m}")
    return fn(scale_m)
```

**Note:** `_rattan_basket` above builds the handle with degenerate faces (four repeated indices) — that is where the test `test_every_prop_builds_and_is_watertight` will catch it. Turn it into a real strip of faces (a handle with thickness: two arcs offset along the y axis then joined into a strip) before running the tests. Say in the report how you built the handle.

- [ ] **Step 4: Write `storyforge/stage/blender/props_builder.py` and wire it into `build_scene.py`**

```python
"""Build props from the geometry in the plan and attach them to bones. RUNS IN BLENDER.

Props are attached to a BONE SLOT, not to some nearby pixel region — the 2D version's "basket flying across the face" bug
came from the Voronoi partition assigning the basket to the forearm bone by distance. Here the basket BELONGS
to the hand by construction, so it cannot wander off.

Imports nothing from `storyforge`.
"""

import bpy


def build(armature, cp, flat_material, hex_to_rgba):
    """Return the list of attached prop objects. `cp["prop_meshes"]` is prebuilt by the plan."""
    out = []
    bones_map = cp.get("bones") or {}
    for p in cp.get("prop_meshes") or []:
        bone = bones_map.get(p["slot"])
        if bone is None or bone not in armature.pose.bones:
            raise SystemExit(
                f"props_builder: prop {p['name']!r} needs slot {p['slot']!r} → bone {bone!r}, "
                f"but the armature has no such bone; has: {[b.name for b in armature.pose.bones]}"
            )
        m = p["mesh"]
        me = bpy.data.meshes.new(f"{cp['char']}_{p['name']}")
        me.from_pydata([tuple(v) for v in m["verts"]], [], [tuple(f) for f in m["faces"]])
        me.validate()
        me.update()
        ob = bpy.data.objects.new(f"{cp['char']}_{p['name']}", me)
        bpy.context.collection.objects.link(ob)
        hexa = cp["materials"].get(m["material"]) or next(iter(cp["materials"].values()))
        ob.data.materials.append(flat_material(f"{cp['char']}_{p['name']}_mat", hex_to_rgba(hexa)))
        ob.parent = armature
        ob.parent_type = "BONE"
        ob.parent_bone = bone
        ob.matrix_parent_inverse = armature.pose.bones[bone].matrix.inverted()
        out.append(ob)
    return out
```

In `storyforge/stage/cast.py`, `resolve_cast` embeds the geometry: each accessory calls `props_geometry.build(name, height_m * PROP_SCALE[slot])` with `PROP_SCALE = {"head": 0.18, "hand_r": 0.16, "hand_l": 0.16, "back": 0.22}` (ratio to character height, with a comment). The result goes into `CastSpec.prop_meshes`; `CharPlan.prop_meshes` and `from_json` are ready since Task 3, so **do not touch `PLAN_VERSION`**.

In `build_scene.py`, after `mouth.apply(...)`, call `props_builder.build(armature, cp, flat_material, hex_to_rgba)` and add to the object list.

- [ ] **Step 5: Run tests to verify they pass**

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/ -q && ruff check storyforge/ scripts/
```

- [ ] **Step 6: Commit**

```bash
git add storyforge/stage/props_geometry.py storyforge/stage/blender/props_builder.py storyforge/stage/cast.py storyforge/stage/plan.py storyforge/stage/blender/build_scene.py tests/test_stage_props.py
git commit -m "stage: Vietnamese props built in code, attached to bone slots"
```

---

## Task 7: Sample script, checklist and docs

**Files:**
- Create: `examples/stage3d-placeholder.json`
- Modify: `docs/superpowers/plans/2026-09-24-stage3d-gpu-checklist.md`
- Modify: `docs/superpowers/specs/2026-09-24-stage3d-design.md`
- Modify: `CLAUDE.md`
- Test: `tests/test_stage_pipeline.py`

**Interfaces:**
- Consumes: everything from Tasks 1–6.
- Produces: a script runnable right away with `--stage3d` with **no mesh file needed**.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_stage_pipeline.py`:

```python
def test_placeholder_sample_script_can_be_planned():
    """The sample script must build a complete plan without needing any mesh file on disk."""
    from pathlib import Path

    from storyforge.ingest import script_parser

    sc = script_parser.load_script(Path("examples/stage3d-placeholder.json"))
    for ch in sc.characters.values():
        assert ch.archetype == "placeholder"
    assert len(sc.scenes) >= 2, "at least two scenes are needed to exercise the crossfade path"
```

- [ ] **Step 2: Run test to verify it fails**

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_stage_pipeline.py -k placeholder -v
```

Expected: FAIL because `examples/stage3d-placeholder.json` does not exist yet.

- [ ] **Step 3: Write the sample script**

Create `examples/stage3d-placeholder.json` based on `examples/co-be-quang-khan-do-gems.json` (read that file first to keep the schema right), but cut to **three scenes** with every character declaring `"archetype": "placeholder"`, containing at least: one character with `motion: enter_left` (exercises the walking path), two dialogue lines from two different characters (exercises gestures and lip-sync), and one character carrying `"accessories": ["rattan-basket"]` (exercises props). Each character declares a `"palette"` pointing at a valid colour index.

- [ ] **Step 4: Update the handover checklist**

In `docs/superpowers/plans/2026-09-24-stage3d-gpu-checklist.md`, add a **Step 0-bis** placed **before** every step that needs a CC0 mesh:

> **Trial run with the placeholder character — no mesh download needed.**
> ```bash
> python scripts/render_one.py examples/stage3d-placeholder.json --stage3d --lang vi --format vertical --stub-voice --skip-gates --out out/renders/stage3d-holder/ep.mp4 --work-dir out/renders/stage3d-holder/work
> ```
> When it finishes, open the video and answer four questions: does the character **take steps** (not slide sideways); do the hands **change pose** between lines; does the mouth **move**; and **how big** is the character in the frame. Then measure:
> ```bash
> python scripts/measure_stage.py out/renders/stage3d-holder/work/vi/vertical/stage/02/scene_plan.json
> ```
> The puppet is built to **meet** all three §6.4 thresholds. If it misses, the fault is in the pipeline, not the asset — that is the whole value of this step.

Edit the old steps to say clearly that they are the **CC0 mesh** path, run afterwards, and now have a line of comparison.

Add a step **install Rhubarb Lip Sync** (the Phase 2 spec says clearly "install the binary, drop the stub"): download the Windows build,
put the path into `RHUBARB_BIN` in `.env`, then check by rendering again **without** `--stub-voice`
and confirm `out/.../mouth_cues.json` has `"stub": false`. Say clearly why this is mandatory before
enabling publish: `gate_upload` (G2) blocks fake lip-sync, so while it is a stub it cannot be published.

- [ ] **Step 5: Update the spec and CLAUDE.md**

In the spec, add to §7 Phase 2 a line noting that the placeholder character is an addition beyond the original plan, and why. In §6.4, note that `foot_slide_px` can now be bounded thanks to `walk_cycles` (Task 4).

In `CLAUDE.md`, section "Known pitfalls", add three lines drawn from this round:
- Everything Blender needs must be in `scene_plan.json`; scripts in `stage/blender/` cannot import `storyforge` and cannot read `config/`.
- Stride must be derived from the clip's own geometry; typing a number by hand makes the feet slide (`foot_slide_px`).
- Blender 4.x defaults to `view_transform = "AgX"` — without forcing `"Standard"` every palette colour washes out without any warning.

- [ ] **Step 6: Run the full suite**

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/ -q && ruff check storyforge/ scripts/
```

- [ ] **Step 7: Commit**

```bash
git add examples/stage3d-placeholder.json docs/superpowers/plans/2026-09-24-stage3d-gpu-checklist.md docs/superpowers/specs/2026-09-24-stage3d-design.md CLAUDE.md tests/test_stage_pipeline.py
git commit -m "stage: sample script runs without a mesh, update checklist and known pitfalls"
```

---

## After this plan

Finishing Phase 2 means `--stage3d` runs end to end **on a GPU machine without downloading any asset**, with footsteps in rhythm, mouths following the lines, props in hand. Remaining: Phase 3 (multiplane backgrounds, a real 3D camera) and Phase 4 (delete the 2D rig path) — a separate plan for each phase.

Still unanswered, and still needing human eyes: **whether a flat-shaded 3D character can sit in a gouache painting.** The puppet answers the pipeline half of that question, not the aesthetic half.
