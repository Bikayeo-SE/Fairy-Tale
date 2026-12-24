# Cut-out rig + Python renderer + ground anchoring — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** gems-cutout characters have moving limbs (walking, gestures, breathing, pose changes) from ONE rig image, rendered in Python at 12 fps sub-pixel, with ffmpeg only overlaying the PNG sequence; characters stick to the background's ground.

**Architecture:** One rig image per character → vision returns keypoints → `animate/rig.py` does a Voronoi partition into parts + FK. `animate/motion.py` builds `Frame`s (bone angles, root, scale, viseme) per layer; `animate/puppet_render.py` draws a PNG sequence (affine bicubic, the mouth is a child of the head). `animate/ground.py` asks vision for the background's ground, `layout.py` puts the feet on it. `compose.py` uses one `filter_complex` per scene: background → overlay PNG sequences → `perspective` camera.

**Tech Stack:** Python 3.12, numpy, Pillow, pydantic (StrictModel), ffmpeg qua `subprocess`, Gemini vision qua `LLM.generate_json`, pytest, ruff.

Spec: `docs/superpowers/specs/2026-09-22-rig-cutout-animation-design.md`.

## Global Constraints

- Documentation/comments in Vietnamese; variable, function and config key names in English. `ruff check storyforge/` clean.
- No `moviepy`. Scene video is assembled with **one** `filter_complex` (D-035). The camera is still `perspective` (D-028).
- Screening: the G1 asset tier uses no model (D-034); vision keypoints missing or outside 0–1 → **fail closed** (`ProviderError`). Ground vision error → **grid fallback + warning**, NOT fail closed (it is layout, not screening).
- Ask vision for PIXELS and normalise to 0–1 ourselves (gemini-3.5-flash-lite returns pixels even when asked for 0–1).
- Deterministic: do NOT use Python's `hash()` (random per process) — use `zlib.crc32`.
- `rig.fps` defaults to 12; the camera runs at `render.fps`. Image/box sizes are always even (yuv420p).
- Windows dev machine: ffmpeg is NOT on PATH → the "needs ffmpeg" tests skip silently. Run them for real with PowerShell:
  `$env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User"); $env:PYTHONUTF8=1; pytest tests/…`.
  Python scripts containing `\n`/regex are written with Write/Edit, not through a Bash heredoc. Commit with `git commit -F <file>`.
- **No `git add -A`**: `storyforge/comply/*` and `tests/test_gate_script.py` are being edited in another session — add only the task's files.
- Textbook-2color is unchanged; after every task `pytest tests/` is green (apart from ffmpeg skips).

## File map

| File | Role |
|---|---|
| `storyforge/core/vocab.py` (edit) | `BODIES`, `POSES_BY_BODY`, new `MOTIONS`, `resolve_motion`, check by body |
| `storyforge/ingest/script_parser.py` (edit) | `CharacterProfile.body`, `Action`, `SceneChar.actions/x`, per-body validator |
| `config/rig.yaml` (new), `storyforge/core/config.py` (edit) | `RigConfig` (bones, poses, cycles, layers), `load_rig`; `AnimateConfig` drops `motions`, adds `ground`; `AssetLadders.rig`; `AssetCheckCfg` adds `kp_tol_px`, `limb_gap_min_frac` |
| `storyforge/produce/stubs.py` (edit) | `FakeGemsGen._rig` draws bones from `STUB_KEYPOINTS`; `StubVision` returns keypoints (pixels) + ground |
| `storyforge/animate/rig.py` (new) | `Bone`, `Part`, `Puppet`, `partition`, `build_puppet`, `fk`, affine matrices |
| `storyforge/produce/gems_assets.py` (edit) | `RIG_PREFIX`, `rig_prompt`, `rig_anchor`, `RigAsset`, `generate_rig`, `build_rigs`, `needed_chars`; drop pose |
| `storyforge/animate/asset_check.py` (edit) | `check_rig` replaces `check_pose` |
| `storyforge/comply/gate_assets.py` (edit) | rigs replace poses, code `asset_rig` |
| `storyforge/animate/ground.py` (new) | `Ground`, `Surface`, vision prompt/schema, `build_grounds`, fallback |
| `storyforge/animate/layout.py` (edit) | `place(..., ground)`, `ground_fn` by perspective |
| `storyforge/animate/motion.py` (new) | `CharSpec`, `Frame`, `plan_char`, `scene_specs` |
| `storyforge/animate/puppet_render.py` (new) | `render_char` → PNG sequence + `SeqInfo`; `PuppetCache`; `render_scene` |
| `storyforge/animate/compose.py` (edit) | `Layer` = PNG sequence; drop mouth/rotate/enable |
| `storyforge/animate/presets.py` (edit) | keep only the camera |
| `storyforge/produce/pipeline.py` (edit) | `build_rigs` → ground → plan → render → compose |
| `scripts/measure_assets.py` (edit) | measure rigs instead of poses |
| `docs/DECISIONS.md`, `docs/07-MOTION.md`, `CLAUDE.md`, old specs, `examples/`, `tests/fixtures/gems-script.json` | D-037/D-038, notes, `body` for the wolf |

---

### Task 1: Vocabulary and script parser (`body`, `flying`, new motions, `actions`, `x`)

**Files:**
- Modify: `storyforge/core/vocab.py`
- Modify: `storyforge/ingest/script_parser.py:52-72` (CharacterProfile), `:104-146` (SceneChar), `:283-300` (Script._refs_exist)
- Test: `tests/test_script_parser.py` (append at end of file)

**Interfaces:**
- Produces: `vocab.BODIES`, `vocab.POSES_BY_BODY: dict[str, tuple[str, ...]]`, `vocab.WALK_MOTIONS`, `vocab.FLY_MOTIONS`, `vocab.LEGACY_MOTIONS`, `vocab.MOTIONS`, `vocab.resolve_motion(motion: str, body: str) -> str`, `vocab.check_pose_for_body(pose, body) -> None`, `vocab.check_motion_for_body(motion, body) -> None`; `CharacterProfile.body: str`; `Action(at: float | str, do: str)`; `SceneChar.actions: list[Action]`, `SceneChar.x: float | None`.

- [ ] **Step 1: Write failing tests**

Append to `tests/test_script_parser.py`:

```python
# ---------------------------------------------------------------- rig: body, actions, motion per body


def _gems_base(**chars):
    base = {
        "story_id": "t-01", "style_key": "gems-cutout", "palette_key": "warm-ochre", "spot_color": "#A6462E",
        "target_age_tier": "younger",
        "characters": {"a": {"gender": "female", "age": "child", **chars.get("a", {})}, "b": {"gender": "male", "age": "adult", **chars.get("b", {})}},
        "scenes": [{"idx": 1, "background": "x", "chars": [{"id": "a"}], "vi": "Một.", "en": "One."}],
    }
    return base


def test_body_defaults_humanoid_and_validates():
    from storyforge.ingest.script_parser import Script

    s = Script.model_validate(_gems_base())
    assert s.characters["a"].body == "humanoid"
    s = Script.model_validate(_gems_base(b={"body": "quadruped"}))
    assert s.characters["b"].body == "quadruped"
    with pytest.raises(ValueError, match="body"):
        Script.model_validate(_gems_base(b={"body": "fish"}))


def test_pose_and_motion_checked_against_body():
    from storyforge.ingest.script_parser import Script

    d = _gems_base(b={"body": "bird"})
    d["scenes"][0]["chars"] = [{"id": "b", "pose": "flying", "motion": "fly_in_left"}]
    Script.model_validate(d)
    d["scenes"][0]["chars"] = [{"id": "b", "pose": "walking"}]
    with pytest.raises(ValueError, match="pose"):
        Script.model_validate(d)
    d["scenes"][0]["chars"] = [{"id": "a", "pose": "flying"}]
    with pytest.raises(ValueError, match="pose"):
        Script.model_validate(d)
    d["scenes"][0]["chars"] = [{"id": "a", "motion": "fly_in_left"}]
    with pytest.raises(ValueError, match="motion"):
        Script.model_validate(d)
    d["scenes"][0]["chars"] = [{"id": "b", "motion": "walk_to_center"}]
    with pytest.raises(ValueError, match="motion"):
        Script.model_validate(d)
    d["scenes"][0]["chars"] = [{"id": "b", "motion": "enter_left"}]  # old names are valid for every body
    Script.model_validate(d)


def test_actions_and_x_parse_and_validate():
    from storyforge.ingest.script_parser import Script

    d = _gems_base()
    d["scenes"][0]["chars"] = [{"id": "a", "x": 0.3, "actions": [{"at": "line:0", "do": "pointing"}, {"at": 1.5, "do": "walk_to_right"}, {"at": "end", "do": "sitting"}]}]
    s = Script.model_validate(d)
    c = s.scenes[0].chars[0]
    assert c.x == 0.3 and [a.do for a in c.actions] == ["pointing", "walk_to_right", "sitting"] and c.actions[0].at == "line:0"
    assert not c.is_bare
    for bad in ({"at": "line:x", "do": "pointing"}, {"at": -1, "do": "pointing"}, {"at": 0, "do": "dance"}, {"at": "soon", "do": "pointing"}):
        d["scenes"][0]["chars"] = [{"id": "a", "actions": [bad]}]
        with pytest.raises(ValueError):
            Script.model_validate(d)
    d["scenes"][0]["chars"] = [{"id": "a", "x": 1.2}]
    with pytest.raises(ValueError, match="x"):
        Script.model_validate(d)


def test_resolve_motion_legacy_aliases():
    from storyforge.core import vocab

    assert vocab.resolve_motion("enter_left", "humanoid") == "walk_in_left"
    assert vocab.resolve_motion("exit_right", "quadruped") == "walk_out_right"
    assert vocab.resolve_motion("enter_right", "bird") == "fly_in_right"
    assert vocab.resolve_motion("shake", "bird") == "shake"
```

- [ ] **Step 2: Run the tests, confirm they fail**

Run: `pytest tests/test_script_parser.py -k "body or actions or resolve_motion or checked_against_body" -v`
Expected: FAIL (`body` is not a valid field / `resolve_motion` does not exist).

- [ ] **Step 3: Edit `vocab.py`**

Replace the `POSES … CAMERAS` block with:

```python
BODIES = ("humanoid", "quadruped", "bird")
POSES = ("standing", "walking", "sitting", "pointing", "surprised", "leaning", "lying", "flying")
# `flying` is for bird only; a bird only perches or flies (rig spec §5.1)
POSES_BY_BODY = {
    "humanoid": ("standing", "walking", "sitting", "pointing", "surprised", "leaning", "lying"),
    "quadruped": ("standing", "walking", "sitting", "pointing", "surprised", "leaning", "lying"),
    "bird": ("standing", "flying"),
}
POSITIONS = ("left", "center", "right")
DEPTHS = ("near", "mid", "far")
FACINGS = ("left", "right")
LEGACY_MOTIONS = ("idle", "bob", "enter_left", "enter_right", "exit_left", "exit_right", "lean", "shake", "hop")
WALK_MOTIONS = ("walk_in_left", "walk_in_right", "walk_out_left", "walk_out_right", "walk_to_left", "walk_to_center", "walk_to_right")
FLY_MOTIONS = ("fly_in_left", "fly_in_right", "fly_out_left", "fly_out_right")
MOTIONS = LEGACY_MOTIONS + WALK_MOTIONS + FLY_MOTIONS
CAMERAS = ("hold", "push_in", "pull_out", "pan_left", "pan_right")

_LEGACY_ALIAS = {"enter_left": "in_left", "enter_right": "in_right", "exit_left": "out_left", "exit_right": "out_right"}


def resolve_motion(motion: str, body: str) -> str:
    """Old `enter_*`/`exit_*` = walk in/out (humanoid, quadruped) or fly in/out (bird); other names are kept."""
    if motion in _LEGACY_ALIAS:
        return ("fly_" if body == "bird" else "walk_") + _LEGACY_ALIAS[motion]
    return motion


def check_pose_for_body(pose: str, body: str) -> None:
    if pose not in POSES_BY_BODY[body]:
        raise ValueError(f"pose {pose!r} cannot be used with body {body!r} (only {list(POSES_BY_BODY[body])})")


def check_motion_for_body(motion: str, body: str) -> None:
    if motion in FLY_MOTIONS and body != "bird":
        raise ValueError(f"motion {motion!r} is only for body bird, the character is {body!r}")
    if motion in WALK_MOTIONS and body == "bird":
        raise ValueError(f"motion {motion!r} is not for bird (use fly_*)")
```

- [ ] **Step 4: Edit `script_parser.py`**

In `CharacterProfile` add after `voice`:

```python
    body: str = "humanoid"  # rig: humanoid | quadruped | bird (spec rig §2.1)

    @field_validator("body")
    @classmethod
    def _body(cls, v):
        return vocab.check_in("body", v, vocab.BODIES)
```

Add before `class SceneChar`:

```python
_LINE_AT = re.compile(r"^line:(\d+)$")


class Action(BaseModel):
    """A timed action within a scene: `at` = seconds | "line:N" (start of dialogue line N, 0-based) | "end"; `do` = pose or motion."""

    model_config = ConfigDict(extra="forbid")

    at: float | str
    do: str

    @field_validator("at")
    @classmethod
    def _at(cls, v):
        if isinstance(v, str):
            if v == "end" or _LINE_AT.match(v):
                return v
            raise ValueError(f"at must be seconds ≥ 0, 'line:N' or 'end', got {v!r}")
        if v < 0:
            raise ValueError(f"at must be ≥ 0, got {v}")
        return float(v)

    @field_validator("do")
    @classmethod
    def _do(cls, v):
        return vocab.check_in("do", v, vocab.POSES + vocab.MOTIONS)
```

(`import re` is already at the top of the file because of `_SENTENCE_END`; if not, add it.)

In `SceneChar` add after `facing`:

```python
    x: float | None = None  # overrides the `pos` column: character centre / canvas width, 0–1
    actions: list[Action] = []

    @field_validator("x")
    @classmethod
    def _x(cls, v):
        if v is not None and not 0 <= v <= 1:
            raise ValueError(f"x must be in [0, 1], got {v}")
        return v
```

In `Script._refs_exist`, right after the `for cid in s.char_ids:` loop (inside the same `for s in self.scenes`) add:

```python
            for c in s.chars:
                body = self.characters[c.id].body
                try:
                    vocab.check_pose_for_body(c.pose, body)
                    if c.motion is not None:
                        vocab.check_motion_for_body(c.motion, body)
                    for a in c.actions:
                        if a.do in vocab.POSES:
                            vocab.check_pose_for_body(a.do, body)
                        else:
                            vocab.check_motion_for_body(a.do, body)
                except ValueError as e:
                    raise ValueError(f"scene {s.idx}, character {c.id!r}: {e}") from None
```

- [ ] **Step 5: Run the tests**

Run: `pytest tests/test_script_parser.py tests/test_animate_presets.py -v`
Expected: the new tests PASS. `test_animate_presets::test_every_motion_yields_balanced_expressions` will FAIL with the new motions (`walk_in_left` is not in the old presets) — **accepted temporarily**, Task 11 deletes that test file. Note this in the task report.

- [ ] **Step 6: Commit**

```bash
git add storyforge/core/vocab.py storyforge/ingest/script_parser.py tests/test_script_parser.py
git commit -F <file>   # "rig: new body/actions/motion vocab, parser checks pose/motion per body"
```

---

### Task 2: `config/rig.yaml` and `RigConfig`

**Files:**
- Create: `config/rig.yaml`
- Modify: `storyforge/core/config.py` (add after `CameraCfg`, before `AnimateConfig`; add `load_rig` next to `load_animate`)
- Test: `tests/test_rig_config.py` (new)

**Interfaces:**
- Produces: `BoneCfg(parent: str | None, from_: str [alias "from"], to: str, z: int, weight: float)`, `PoseCfg(angles: dict[str, float], root_dy: float)`, `CycleCfg(cycle_s, stride_frac, root_bob_frac, keys: dict[str, list[tuple[float, float]]])`, `GestureCfg(rise_s, angles)`, `TalkCfg(gestures, head_nod_deg, torso_lean_deg)`, `BreathCfg(scale_y, head_deg, period_s)`, `ListenCfg(head_deg)`, `ShakeLayerCfg(amp_frac, dur_s, rate_hz)`, `HopLayerCfg(amp_frac, period_s)`, `LeanLayerCfg(deg, period_s)`, `LayersCfg(breath, talk, listen, shake, hop, lean)`, `BodyCfg(root, head_bone, lean_bone, locomotion, keypoints, gap_pairs, bones, poses, cycles, layers)`, `RigConfig(version, fps, joint_overlap_px, tween_s, off_canvas_frac, move_ramp_s, bodies)`, `load_rig() -> RigConfig` (lru_cache).

- [ ] **Step 1: Write failing tests** — `tests/test_rig_config.py`:

```python
"""config/rig.yaml: bones, poses, cycles, layers — references consistent with vocab."""

import pytest

from storyforge.core import vocab
from storyforge.core.config import ConfigError, RigConfig, load_rig


def test_rig_yaml_covers_bodies_and_poses():
    r = load_rig()
    assert set(r.bodies) == set(vocab.BODIES) and r.fps == 12
    for body, cfg in r.bodies.items():
        assert set(vocab.POSES_BY_BODY[body]) <= set(cfg.poses), body
        assert cfg.root in cfg.bones and cfg.bones[cfg.root].parent is None
        assert cfg.head_bone in cfg.bones and cfg.lean_bone in cfg.bones and cfg.locomotion in cfg.cycles
        for name, b in cfg.bones.items():
            assert b.from_ in cfg.keypoints and b.to in cfg.keypoints, name
            assert b.parent is None or b.parent in cfg.bones
        for pair in cfg.gap_pairs:
            assert all(p in cfg.bones for p in pair)


def test_rig_yaml_rejects_unknown_bone_reference():
    d = load_rig().model_dump(by_alias=True)
    d["bodies"]["humanoid"]["poses"]["pointing"]["angles"]["tentacle"] = 10
    with pytest.raises((ConfigError, ValueError), match="tentacle"):
        RigConfig.model_validate(d)
    d = load_rig().model_dump(by_alias=True)
    d["bodies"]["humanoid"]["bones"]["head"]["parent"] = "nope"
    with pytest.raises((ConfigError, ValueError), match="nope"):
        RigConfig.model_validate(d)


def test_bird_has_flying_and_humanoid_does_not():
    r = load_rig()
    assert "flying" in r.bodies["bird"].poses and "flying" not in r.bodies["humanoid"].poses
```

- [ ] **Step 2: Run the tests, confirm they fail**

Run: `pytest tests/test_rig_config.py -v` → FAIL (`ImportError: RigConfig`).

- [ ] **Step 3: Create `config/rig.yaml`**

```yaml
# Cut-out rig (spec 2026-09-22-rig-cutout §3.1). Angles: degrees, relative to parent, positive = clockwise
# on a RIGHT-facing rig image (y points down). A flipped puppet (facing left) negates the angles itself. `root_dy`: shifts the root
# down as a fraction of character height (sitting/lying). `weight`: "big" bones (torso, head) attract pixels more strongly
# during partitioning. `keys`: keyframes [phase 0–1, degrees], cosine interpolation, cyclic.
version: 1
fps: 12                  # character frames per second; the camera still runs at render.fps
joint_overlap_px: 6      # dilates masks into neighbours, measured on a 1024 rig image (scaled to the real image)
tween_s: 0.4             # pose change via actions
off_canvas_frac: 0.6     # off-canvas point = ±0.6 × character height beyond the edge
move_ramp_s: 0.3         # step cycle ramps up/down when movement starts/stops

bodies:
  humanoid:
    root: torso
    head_bone: head
    lean_bone: torso
    locomotion: walk
    keypoints: [head_top, neck, shoulder_l, shoulder_r, elbow_l, elbow_r, wrist_l, wrist_r, hip, knee_l, knee_r, ankle_l, ankle_r]
    gap_pairs: [[forearm_near, torso], [thigh_near, thigh_far]]
    bones:   # _l = the side near the camera (3/4 pose facing right)
      torso:          {parent: null,           from: hip,        to: neck,     z: 4, weight: 1.6}
      head:           {parent: torso,          from: neck,       to: head_top, z: 5, weight: 1.4}
      upper_arm_far:  {parent: torso,          from: shoulder_r, to: elbow_r,  z: 0}
      forearm_far:    {parent: upper_arm_far,  from: elbow_r,    to: wrist_r,  z: 1}
      thigh_far:      {parent: torso,          from: hip,        to: knee_r,   z: 2}
      shin_far:       {parent: thigh_far,      from: knee_r,     to: ankle_r,  z: 3}
      thigh_near:     {parent: torso,          from: hip,        to: knee_l,   z: 6}
      shin_near:      {parent: thigh_near,     from: knee_l,     to: ankle_l,  z: 7}
      upper_arm_near: {parent: torso,          from: shoulder_l, to: elbow_l,  z: 8}
      forearm_near:   {parent: upper_arm_near, from: elbow_l,    to: wrist_l,  z: 9}
    poses:
      standing:  {angles: {}}
      walking:   {angles: {}}
      sitting:   {angles: {thigh_near: -80, thigh_far: -80, shin_near: 85, shin_far: 85}, root_dy: 0.30}
      pointing:  {angles: {upper_arm_near: -70, forearm_near: -20}}
      surprised: {angles: {upper_arm_near: -120, upper_arm_far: -110, torso: -6, head: -8}}
      leaning:   {angles: {torso: 12, head: -6}}
      lying:     {angles: {torso: 90, head: 0, thigh_near: 10, thigh_far: 10}, root_dy: 0.55}
    cycles:
      walk:
        cycle_s: 0.7
        stride_frac: 0.45      # distance of one cycle / character height
        root_bob_frac: 0.015
        keys:
          thigh_near:     [[0, 25], [0.5, -25], [1, 25]]
          thigh_far:      [[0, -25], [0.5, 25], [1, -25]]
          shin_near:      [[0, 0], [0.25, 0], [0.5, 0], [0.75, 35], [1, 0]]
          shin_far:       [[0, 0], [0.25, 35], [0.5, 0], [0.75, 0], [1, 0]]
          upper_arm_near: [[0, -20], [0.5, 20], [1, -20]]
          upper_arm_far:  [[0, 20], [0.5, -20], [1, 20]]
    layers:
      breath: {scale_y: 0.015, head_deg: 2, period_s: 3.0}
      talk:
        gestures:
          - {rise_s: 0.3,  angles: {upper_arm_near: -45, forearm_near: -30}}
          - {rise_s: 0.25, angles: {upper_arm_near: -30, forearm_near: -60}}
          - {rise_s: 0.35, angles: {upper_arm_far: -40, forearm_far: -35}}
        head_nod_deg: 5
        torso_lean_deg: 3
      listen: {head_deg: 6}
      shake:  {amp_frac: 0.01, dur_s: 0.5, rate_hz: 12}
      hop:    {amp_frac: 0.05, period_s: 1.0}
      lean:   {deg: 4, period_s: 4.0}

  quadruped:
    root: body
    head_bone: head
    lean_bone: body
    locomotion: trot
    keypoints: [nose, nape, shoulder, hip, tail_root, tail_tip, front_near_root, front_near_foot, front_far_root, front_far_foot, back_near_root, back_near_foot, back_far_root, back_far_foot]
    gap_pairs: [[front_near, back_near]]
    bones:
      body:       {parent: null, from: shoulder,        to: hip,             z: 3, weight: 1.8}
      head:       {parent: body, from: nape,            to: nose,            z: 4, weight: 1.4}
      tail:       {parent: body, from: tail_root,       to: tail_tip,        z: 2}
      front_far:  {parent: body, from: front_far_root,  to: front_far_foot,  z: 0}
      back_far:   {parent: body, from: back_far_root,   to: back_far_foot,   z: 1}
      front_near: {parent: body, from: front_near_root, to: front_near_foot, z: 5}
      back_near:  {parent: body, from: back_near_root,  to: back_near_foot,  z: 6}
    poses:
      standing:  {angles: {}}
      walking:   {angles: {}}
      sitting:   {angles: {back_near: -45, back_far: -45, body: -18, head: 10}, root_dy: 0.12}
      pointing:  {angles: {front_near: -60, head: -5}}
      surprised: {angles: {body: -8, head: -15, front_near: -30}}
      leaning:   {angles: {body: 8, head: 12}}
      lying:     {angles: {front_near: 70, front_far: 70, back_near: -70, back_far: -70, head: 20}, root_dy: 0.30}
    cycles:
      trot:
        cycle_s: 0.5
        stride_frac: 0.6
        root_bob_frac: 0.02
        keys:
          front_near: [[0, 20], [0.5, -20], [1, 20]]
          back_far:   [[0, 20], [0.5, -20], [1, 20]]
          front_far:  [[0, -20], [0.5, 20], [1, -20]]
          back_near:  [[0, -20], [0.5, 20], [1, -20]]
          tail:       [[0, -8], [0.5, 8], [1, -8]]
    layers:
      breath: {scale_y: 0.012, head_deg: 2, period_s: 2.6}
      talk:
        gestures:
          - {rise_s: 0.3, angles: {head: -8}}
          - {rise_s: 0.3, angles: {front_near: -35}}
          - {rise_s: 0.25, angles: {head: 6, tail: -15}}
        head_nod_deg: 4
        torso_lean_deg: 2
      listen: {head_deg: 5}
      shake:  {amp_frac: 0.01, dur_s: 0.5, rate_hz: 12}
      hop:    {amp_frac: 0.05, period_s: 1.0}
      lean:   {deg: 3, period_s: 4.0}

  bird:
    root: body
    head_bone: head
    lean_bone: body
    locomotion: flap
    keypoints: [beak, nape, body_center, wing_root, wing_tip, tail_root, tail_tip, feet]
    gap_pairs: [[wing, body]]
    bones:
      body: {parent: null, from: body_center, to: nape,     z: 2, weight: 1.8}
      head: {parent: body, from: nape,        to: beak,     z: 3, weight: 1.3}
      wing: {parent: body, from: wing_root,   to: wing_tip, z: 4}
      tail: {parent: body, from: tail_root,   to: tail_tip, z: 0}
      legs: {parent: body, from: body_center, to: feet,     z: 1, weight: 0.6}
    poses:
      standing: {angles: {}}
      flying:   {angles: {body: -10, legs: 35, wing: -30}, root_dy: -0.25}
    cycles:
      flap:
        cycle_s: 0.4
        stride_frac: 1.2       # flying: phase follows TIME (motion.py), stride is only for computing speed
        root_bob_frac: 0.03
        keys:
          wing: [[0, -60], [0.5, 15], [1, -60]]
          tail: [[0, 5], [0.5, -5], [1, 5]]
    layers:
      breath: {scale_y: 0.02, head_deg: 3, period_s: 1.8}
      talk:
        gestures:
          - {rise_s: 0.2, angles: {head: -10}}
          - {rise_s: 0.2, angles: {wing: -25}}
          - {rise_s: 0.25, angles: {head: 8, tail: 8}}
        head_nod_deg: 5
        torso_lean_deg: 2
      listen: {head_deg: 6}
      shake:  {amp_frac: 0.01, dur_s: 0.4, rate_hz: 14}
      hop:    {amp_frac: 0.08, period_s: 0.6}
      lean:   {deg: 3, period_s: 3.0}
```

- [ ] **Step 4: Add the model to `config.py`** (after `CameraCfg`):

```python
# ---------------------------------------------------------------- rig.yaml


class BoneCfg(StrictModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    parent: str | None
    from_: str = Field(alias="from")
    to: str
    z: int
    weight: float = Field(gt=0, default=1.0)


class PoseCfg(StrictModel):
    angles: dict[str, float] = {}
    root_dy: float = 0.0


class CycleCfg(StrictModel):
    cycle_s: float = Field(gt=0)
    stride_frac: float = Field(gt=0)
    root_bob_frac: float = Field(ge=0, default=0.0)
    keys: dict[str, list[tuple[float, float]]]

    @field_validator("keys")
    @classmethod
    def _phases(cls, v):
        for bone, ks in v.items():
            ph = [p for p, _ in ks]
            if len(ks) < 2 or ph != sorted(ph) or ph[0] != 0 or ph[-1] != 1:
                raise ValueError(f"keys.{bone}: phases must increase from 0 to 1, got {ph}")
        return v


class GestureCfg(StrictModel):
    rise_s: float = Field(gt=0)
    angles: dict[str, float]


class TalkCfg(StrictModel):
    gestures: list[GestureCfg] = Field(min_length=1)
    head_nod_deg: float = Field(ge=0)
    torso_lean_deg: float = Field(ge=0)


class BreathCfg(StrictModel):
    scale_y: float = Field(ge=0)
    head_deg: float = Field(ge=0)
    period_s: float = Field(gt=0)


class ListenCfg(StrictModel):
    head_deg: float = Field(ge=0)


class ShakeLayerCfg(StrictModel):
    amp_frac: float = Field(ge=0)
    dur_s: float = Field(gt=0)
    rate_hz: float = Field(gt=0)


class HopLayerCfg(StrictModel):
    amp_frac: float = Field(ge=0)
    period_s: float = Field(gt=0)


class LeanLayerCfg(StrictModel):
    deg: float = Field(ge=0)
    period_s: float = Field(gt=0)


class LayersCfg(StrictModel):
    breath: BreathCfg
    talk: TalkCfg
    listen: ListenCfg
    shake: ShakeLayerCfg
    hop: HopLayerCfg
    lean: LeanLayerCfg


class BodyCfg(StrictModel):
    root: str
    head_bone: str
    lean_bone: str
    locomotion: str
    keypoints: list[str] = Field(min_length=2)
    gap_pairs: list[tuple[str, str]] = []
    bones: dict[str, BoneCfg] = Field(min_length=1)
    poses: dict[str, PoseCfg] = Field(min_length=1)
    cycles: dict[str, CycleCfg] = Field(min_length=1)
    layers: LayersCfg

    @model_validator(mode="after")
    def _references(self):
        kp = set(self.keypoints)
        for name, b in self.bones.items():
            if b.from_ not in kp or b.to not in kp:
                raise ValueError(f"bones.{name}: from/to must be keypoints {sorted(kp)}, got {b.from_!r}/{b.to!r}")
            if b.parent is not None and b.parent not in self.bones:
                raise ValueError(f"bones.{name}: parent {b.parent!r} is not in bones")
        roots = [n for n, b in self.bones.items() if b.parent is None]
        if roots != [self.root]:
            raise ValueError(f"exactly one root bone (parent null) is required and it must be root={self.root!r}, found {roots}")
        for name in (self.head_bone, self.lean_bone):
            if name not in self.bones:
                raise ValueError(f"head_bone/lean_bone {name!r} is not in bones")
        if self.locomotion not in self.cycles:
            raise ValueError(f"locomotion {self.locomotion!r} is not in cycles {list(self.cycles)}")
        for a, b in self.gap_pairs:
            if a not in self.bones or b not in self.bones:
                raise ValueError(f"gap_pairs {a!r}/{b!r} is not in bones")
        refs: list[tuple[str, dict[str, float]]] = [(f"poses.{k}", p.angles) for k, p in self.poses.items()]
        refs += [(f"cycles.{k}", {b: 0.0 for b in c.keys}) for k, c in self.cycles.items()]
        refs += [(f"layers.talk.gestures[{i}]", g.angles) for i, g in enumerate(self.layers.talk.gestures)]
        for where, angles in refs:
            bad = [b for b in angles if b not in self.bones]
            if bad:
                raise ValueError(f"{where} references missing bones: {bad}")
        # the bone graph must not have cycles
        for name in self.bones:
            seen, cur = set(), name
            while cur is not None:
                if cur in seen:
                    raise ValueError(f"bones: parent cycle at {name!r}")
                seen.add(cur)
                cur = self.bones[cur].parent
        return self


class RigConfig(StrictModel):
    version: int
    fps: int = Field(gt=0)
    joint_overlap_px: int = Field(ge=0)
    tween_s: float = Field(gt=0)
    off_canvas_frac: float = Field(gt=0)
    move_ramp_s: float = Field(gt=0)
    bodies: dict[str, BodyCfg]

    @field_validator("bodies")
    @classmethod
    def _bodies(cls, v):
        if set(v) != set(vocab.BODIES):
            raise ValueError(f"bodies must be exactly {list(vocab.BODIES)}, got {sorted(v)}")
        for body, cfg in v.items():
            missing = [p for p in vocab.POSES_BY_BODY[body] if p not in cfg.poses]
            if missing:
                raise ValueError(f"bodies.{body}.poses is missing {missing}")
        return v
```

Next to `load_animate` add:

```python
@lru_cache
def load_rig(path: Path = CONFIG_DIR / "rig.yaml") -> RigConfig:
    return _parse(RigConfig, _read_yaml(path), path)
```

- [ ] **Step 5: Run the tests**

Run: `pytest tests/test_rig_config.py -v` → 3 PASS. `ruff check storyforge/` clean.

- [ ] **Step 6: Commit**

```bash
git add config/rig.yaml storyforge/core/config.py tests/test_rig_config.py
git commit -F <file>   # "rig: config/rig.yaml + RigConfig (bones, poses, cycles, layers) with reference validator"
```

---

### Task 3: Stub — `FakeGemsGen` draws the rig image from keypoints, `StubVision` returns keypoints and ground

**Files:**
- Modify: `storyforge/produce/gems_assets.py` (add `RIG_PREFIX`, `_RIG_POSE`, `rig_prompt` next to `pose_prompt`; do **not** delete pose yet)
- Modify: `storyforge/produce/stubs.py:157-260`
- Modify: `config/style.yaml` (`ladders.rig`), `storyforge/core/config.py` (`AssetLadders.rig`)
- Test: `tests/test_produce_pure.py` (append at end)

**Interfaces:**
- Produces: `gems_assets.RIG_PREFIX = "Rig pose"`, `gems_assets.rig_prompt(look, body, gems, palette, ladder="", note="") -> str` (starts with `"Rig pose (<body>) …"`); `stubs.STUB_KEYPOINTS: dict[str, dict[str, tuple[float, float]]]`, `stubs.STUB_MOUTH: dict[str, tuple[tuple[float, float], float]]`, `stubs.STUB_GROUND: dict`; `StubVision.generate_json` given a prompt containing `"keypoints"` → returns `{"keypoints": {k: [px, py]}, "mouth_center": [px, py], "mouth_width": px}` for the body found in the prompt (`body=<x>`); a prompt containing `"horizon_y"` → returns `STUB_GROUND` in pixels.

- [ ] **Step 1: Failing test** — append to `tests/test_produce_pure.py`:

```python
# ---------------------------------------------------------------- rig stub


@pytest.mark.parametrize("body", ["humanoid", "quadruped", "bird"])
def test_fake_gems_gen_draws_rig_with_limbs_apart(tmp_path, body):
    from storyforge.animate import keying
    from storyforge.core.config import load_rig
    from storyforge.produce.gems_assets import rig_prompt
    from storyforge.produce.imagegen import GenRequest, png_bytes_to_file
    from storyforge.produce.stubs import STUB_KEYPOINTS, FakeGemsGen, StubVision

    st = load_style()
    g = st.gems("gems-cutout")
    pal = g.palette("warm-ochre")
    gen = FakeGemsGen(pal, g.key_color)
    p = rig_prompt("girl", body, g, pal)
    assert p.startswith(f"Rig pose ({body}) girl")
    raw = png_bytes_to_file(gen.generate(GenRequest("m", p, (), "1:1", "1K")), tmp_path / "rig.raw.png")
    with Image.open(raw) as im:
        rgba = keying.key_color(im, g.keying)
        w, h = im.size
    a = np.asarray(rgba.getchannel("A")) > 127
    kps = load_rig().bodies[body].keypoints
    for k in kps:  # every keypoint lies on a drawn stroke
        x, y = STUB_KEYPOINTS[body][k]
        assert a[int(y * h), int(x * w)], k
    data, model = StubVision(g.keying).generate_json(f"… keypoints … body={body} …", {}, 0.0, (raw,))
    assert model == "stub-vision" and set(data["keypoints"]) == set(kps)
    assert data["keypoints"]["hip" if body == "humanoid" else ("hip" if body == "quadruped" else "feet")][0] > 1  # pixel


def test_stub_vision_ground_defaults():
    from storyforge.produce.stubs import StubVision

    st = load_style()
    v = StubVision(st.gems("gems-cutout").keying)
    img = Path(__file__).parent / "fixtures" / "gems-script.json"  # only a path is needed; the ground stub does not read the image
    data, _ = v.generate_json("… horizon_y … 1080×1920 …", {}, 0.0, (img,))
    assert data["horizon_y"] == pytest.approx(0.45 * 1920) and len(data["floor"]) == 4
```

(`np`, `Path`, `Image`, `load_style`, `pytest` are already imported at the top of `test_produce_pure.py`; check and add any that are missing.)

- [ ] **Step 2: Run the tests** → FAIL (`rig_prompt` does not exist).

- [ ] **Step 3: `gems_assets.py`** — add after `POSE_PREFIX`:

```python
RIG_PREFIX = "Rig pose"
```

Add after `_POSE_VI`:

```python
# Rig pose per body (rig spec §2.2): no part covers another, so it can be cut by keypoints.
_RIG_POSE = {
    "humanoid": "standing upright, full body, three-quarter view facing RIGHT, both arms spread and angled down about 40 degrees, clearly separated from the body, legs slightly apart, no arm or leg covering the body",
    "quadruped": "standing in side view facing RIGHT, four legs clearly apart, tail separated from the body, no leg covering another",
    "bird": "perched in side view facing RIGHT, the wing near the camera slightly raised away from the body, tail separated from the body",
}


def rig_prompt(look: str, body: str, gems: GemsStyleCfg, palette: PaletteDef, ladder: str = "", note: str = "") -> str:
    head = f"{RIG_PREFIX} ({body}) {' '.join(look.split())}, {_RIG_POSE[body]}."
    return _join(head, f"{ladder}." if ladder else "", f"Note: {note}." if note else "", gems.style_text(palette), gems.pose_suffix)
```

- [ ] **Step 4: `config/style.yaml`** — in `styles.gems-cutout.ladders` add a line (keep `pose`, Task 5 deletes it):

```yaml
      rig: ["", "neutral expression, no teeth, no claws, arms and legs STILL clearly separated from the body", "simplest possible shape, arms and legs clearly spread, no props"]
```

In `config.py`, `AssetLadders` gains `rig: list[str] = Field(min_length=1)`.

- [ ] **Step 5: `stubs.py`** — also import `RIG_PREFIX` and `load_rig`; add constants after `_ASPECT`:

```python
# Keypoints (0–1 fractions) that FakeGemsGen draws and StubVision returns — one shared source, so the stub partition always matches.
STUB_KEYPOINTS: dict[str, dict[str, tuple[float, float]]] = {
    "humanoid": {
        "head_top": (0.50, 0.06), "neck": (0.50, 0.22), "shoulder_l": (0.56, 0.26), "shoulder_r": (0.44, 0.26),
        "elbow_l": (0.70, 0.42), "elbow_r": (0.30, 0.42), "wrist_l": (0.78, 0.58), "wrist_r": (0.22, 0.58),
        "hip": (0.50, 0.55), "knee_l": (0.58, 0.73), "knee_r": (0.42, 0.73), "ankle_l": (0.60, 0.92), "ankle_r": (0.40, 0.92),
    },
    "quadruped": {
        "nose": (0.90, 0.42), "nape": (0.72, 0.36), "shoulder": (0.66, 0.46), "hip": (0.30, 0.46),
        "tail_root": (0.24, 0.44), "tail_tip": (0.08, 0.30),
        "front_near_root": (0.66, 0.50), "front_near_foot": (0.70, 0.82), "front_far_root": (0.58, 0.50), "front_far_foot": (0.54, 0.82),
        "back_near_root": (0.32, 0.50), "back_near_foot": (0.36, 0.82), "back_far_root": (0.24, 0.50), "back_far_foot": (0.20, 0.82),
    },
    "bird": {
        "beak": (0.80, 0.36), "nape": (0.66, 0.36), "body_center": (0.50, 0.52), "wing_root": (0.50, 0.46), "wing_tip": (0.44, 0.20),
        "tail_root": (0.32, 0.54), "tail_tip": (0.14, 0.62), "feet": (0.52, 0.74),
    },
}
STUB_MOUTH: dict[str, tuple[tuple[float, float], float]] = {
    "humanoid": ((0.53, 0.16), 0.06), "quadruped": ((0.86, 0.44), 0.05), "bird": ((0.76, 0.36), 0.04),
}
# Default ground (Ground.default): horizon at 45%, the floor is the bottom 40% of the frame
STUB_GROUND = {"horizon_y": 0.45, "floor": [[0.0, 0.60], [1.0, 0.60], [1.0, 1.0], [0.0, 1.0]], "surfaces": []}
_STUB_BONE_WIDTH = {"torso": 0.16, "body": 0.16, "head": 0.10, "legs": 0.04}  # fraction of image width; default 0.05


def _body_in(prompt: str) -> str:
    for b in STUB_KEYPOINTS:
        if f"({b})" in prompt or f"body={b}" in prompt:
            return b
    return "humanoid"
```

In `FakeGemsGen.generate` add BEFORE the `POSE_PREFIX` branch:

```python
        if p.startswith(RIG_PREFIX):
            return _png(self._rig(w, h, _body_in(p)))
```

Add the method:

```python
    def _rig(self, w: int, h: int, body: str) -> Image.Image:
        """Draws exactly the rig.yaml skeleton with thick strokes on magenta: one line per bone, the head is a circle.
        Limbs are apart from the torso per STUB_KEYPOINTS, so check_rig (limb gap) and partition both pass."""
        img = Image.new("RGB", (w, h), self.key)
        d = ImageDraw.Draw(img)
        fill = self.colors[1]
        kp = STUB_KEYPOINTS[body]
        cfg = load_rig().bodies[body]
        for name, b in cfg.bones.items():
            (x0, y0), (x1, y1) = kp[b.from_], kp[b.to]
            width = max(3, int(w * _STUB_BONE_WIDTH.get(name, 0.05)))
            d.line([(x0 * w, y0 * h), (x1 * w, y1 * h)], fill=fill, width=width)
            for x, y in ((x0, y0), (x1, y1)):  # round ends so joints have no gaps
                d.ellipse([x * w - width / 2, y * h - width / 2, x * w + width / 2, y * h + width / 2], fill=fill)
        (hx0, hy0), (hx1, hy1) = kp[cfg.bones[cfg.head_bone].from_], kp[cfg.bones[cfg.head_bone].to]
        r = max(4, int(0.55 * ((hx1 - hx0) ** 2 * w * w + (hy1 - hy0) ** 2 * h * h) ** 0.5))
        cx, cy = (hx0 + hx1) / 2 * w, (hy0 + hy1) / 2 * h
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill, outline=self.colors[3 % len(self.colors)], width=4)
        return img
```

Replace `StubVision.generate_json` with:

```python
    def generate_json(self, prompt: str, schema: dict, temperature: float, images: tuple[Path, ...] = ()) -> tuple[dict, str]:
        self.calls.append(prompt)
        if "horizon_y" in prompt:
            w, h = _size_in(prompt)
            g = STUB_GROUND
            return {
                "horizon_y": g["horizon_y"] * h,
                "floor": [[x * w, y * h] for x, y in g["floor"]],
                "surfaces": [],
            }, self.model
        with Image.open(images[0]) as img:  # close the file at once: gems_assets will os.replace this tmp image
            w, h = img.size
            st = keying.alpha_stats(keying.key_color(img, self.keying_cfg), 0)
        if "keypoints" in prompt:
            body = _body_in(prompt)
            (mx, my), mw = STUB_MOUTH[body]
            return {  # returns PIXELS like real Gemini so that rig_anchor has to normalise
                "keypoints": {k: [x * w, y * h] for k, (x, y) in STUB_KEYPOINTS[body].items()},
                "mouth_center": [mx * w, my * h], "mouth_width": mw * w,
            }, self.model
        if st.bbox is None:
            return {"mouth_center": [0.5, 0.2], "mouth_width": 0.1}, self.model
        x0, y0, x1, y1 = st.bbox
        return {
            "mouth_center": [((x0 + x1) / 2) / w, (y0 + 0.18 * (y1 - y0)) / h],
            "mouth_width": 0.25 * (x1 - x0) / w,
        }, self.model
```

and the module function:

```python
_SIZE_RE = re.compile(r"(\d+)\s*[×x]\s*(\d+)")


def _size_in(prompt: str) -> tuple[int, int]:
    m = _SIZE_RE.search(prompt)
    return (int(m.group(1)), int(m.group(2))) if m else (1080, 1920)
```

(add `import re` at the top of the file.)

- [ ] **Step 6: Run the tests**

Run: `pytest tests/test_produce_pure.py -k "rig or ground" -v` → 4 PASS. `pytest tests/test_gems_assets.py tests/test_gate_assets.py -q` still green (pose not yet deleted).

- [ ] **Step 7: Commit**

```bash
git add storyforge/produce/gems_assets.py storyforge/produce/stubs.py config/style.yaml storyforge/core/config.py tests/test_produce_pure.py
git commit -F <file>   # "rig stub: FakeGemsGen draws bones from STUB_KEYPOINTS, StubVision returns pixel keypoints + ground"
```

---
### Task 4: `animate/rig.py` — Voronoi partition, part cutting, `Puppet`, FK

**Files:**
- Create: `storyforge/animate/rig.py`
- Test: `tests/test_rig.py` (new)

**Interfaces:**
- Consumes: `BodyCfg` (Task 2), `stubs.FakeGemsGen`/`STUB_KEYPOINTS` (Task 3, tests only).
- Produces:
  - `Bone(name, parent, a: (x, y) px, b: (x, y) px, z, weight)`; `bones_from(body: BodyCfg, keypoints: dict[str, tuple[float, float]], size: (w, h)) -> dict[str, Bone]`
  - `partition(alpha: np.ndarray[uint8], bones) -> dict[str, np.ndarray[bool]]`; `dilate(mask, px) -> mask`
  - `Part(name, image: RGBA, origin: (x0, y0), pivot: (x, y) px, parent, z)`
  - `Puppet(body, parts, root, head, size, height_rig, feet_dy_rig, mouth_center: px, mouth_width_rig: px, flipped, raw_sha1)` with a `root_pivot` property
  - `build_puppet(rig_png: Path, meta: dict, body_name: str, body: BodyCfg, overlap_px: int, flip: bool, raw_sha1: str = "") -> Puppet` (`meta` = contents of `rig.json`: `keypoints`, `mouth_center`, `mouth_width` normalised to 0–1)
  - `translate(tx, ty)`, `rotate_about(px, py, deg)`, `scale_about(px, py, sx, sy)` → `np.ndarray 3×3`; `apply(M, x, y) -> (x, y)`
  - `fk(puppet, angles: dict[str, float], torso_sy: float = 1.0) -> dict[str, np.ndarray]` (rig px → rig px matrix of each part; flipped puppet → angles are negated inside)

- [ ] **Step 1: Failing test** — `tests/test_rig.py`:

```python
"""animate/rig.py: partition leaves no orphans, joint dilation, flipping, FK."""

import math

import numpy as np
import pytest
from PIL import Image

from storyforge.animate import keying, rig
from storyforge.core.config import load_rig, load_style
from storyforge.produce.gems_assets import rig_prompt
from storyforge.produce.imagegen import GenRequest, png_bytes_to_file
from storyforge.produce.stubs import STUB_KEYPOINTS, STUB_MOUTH, FakeGemsGen

BODIES = ["humanoid", "quadruped", "bird"]


@pytest.fixture(scope="module")
def rigs(tmp_path_factory):
    st = load_style()
    g = st.gems("gems-cutout")
    pal = g.palette("warm-ochre")
    gen = FakeGemsGen(pal, g.key_color)
    out = {}
    d = tmp_path_factory.mktemp("rigs")
    for body in BODIES:
        raw = png_bytes_to_file(gen.generate(GenRequest("m", rig_prompt("x", body, g, pal), (), "1:1", "1K")), d / f"{body}.raw.png")
        with Image.open(raw) as im:
            keying.key_color(im, g.keying).save(d / f"{body}.png")
        (mx, my), mw = STUB_MOUTH[body]
        meta = {"keypoints": {k: list(v) for k, v in STUB_KEYPOINTS[body].items()}, "mouth_center": [mx, my], "mouth_width": mw}
        out[body] = (d / f"{body}.png", meta)
    return out


@pytest.mark.parametrize("body", BODIES)
def test_partition_covers_alpha_without_orphans(rigs, body):
    png, meta = rigs[body]
    cfg = load_rig().bodies[body]
    with Image.open(png) as im:
        alpha = np.asarray(im.convert("RGBA"))[..., 3]
    bones = rig.bones_from(cfg, {k: tuple(v) for k, v in meta["keypoints"].items()}, (alpha.shape[1], alpha.shape[0]))
    masks = rig.partition(alpha, bones)
    solid = alpha > 127
    union = np.zeros_like(solid)
    for m in masks.values():
        assert not (union & m).any()  # disjoint
        union |= m
    assert (union == solid).all()  # covers exactly the alpha, no orphans
    assert all(m.any() for m in masks.values())  # every bone has pixels


def test_dilated_parts_overlap_at_joints(rigs):
    png, meta = rigs["humanoid"]
    p = rig.build_puppet(png, meta, "humanoid", load_rig().bodies["humanoid"], 6, False)
    assert set(p.parts) == set(load_rig().bodies["humanoid"].bones)
    # forearm and upper arm share the elbow joint: after dilation the two crops must overlap around the forearm pivot
    fa, ua = p.parts["forearm_near"], p.parts["upper_arm_near"]
    ex, ey = fa.pivot
    assert ua.origin[0] <= ex <= ua.origin[0] + ua.image.width and fa.origin[0] <= ex <= fa.origin[0] + fa.image.width
    a_fa = np.asarray(fa.image)[..., 3]
    assert a_fa[int(ey) - fa.origin[1], int(ex) - fa.origin[0]] > 0
    assert p.height_rig > 0 and p.feet_dy_rig > 0 and p.mouth_width_rig > 0


def test_flip_mirrors_keypoints_and_mouth(rigs):
    png, meta = rigs["humanoid"]
    cfg = load_rig().bodies["humanoid"]
    a = rig.build_puppet(png, meta, "humanoid", cfg, 6, False)
    b = rig.build_puppet(png, meta, "humanoid", cfg, 6, True)
    w = a.size[0]
    assert b.flipped and b.parts["forearm_near"].pivot[0] == pytest.approx(w - a.parts["forearm_near"].pivot[0])
    assert b.mouth_center[0] == pytest.approx(w - a.mouth_center[0]) and b.mouth_center[1] == a.mouth_center[1]


def test_fk_rotates_child_about_parent_joint(rigs):
    png, meta = rigs["humanoid"]
    cfg = load_rig().bodies["humanoid"]
    p = rig.build_puppet(png, meta, "humanoid", cfg, 6, False)
    T0 = rig.fk(p, {})
    for M in T0.values():
        assert np.allclose(M, np.eye(3))
    # rotate the upper arm 90°: the wrist (the `to` end of the forearm) rotates around the shoulder; the elbow stays at its 90° rotation around the shoulder
    T = rig.fk(p, {"upper_arm_near": 90})
    sx, sy = p.parts["upper_arm_near"].pivot
    ex, ey = p.parts["forearm_near"].pivot
    got = rig.apply(T["forearm_near"], ex, ey)
    exp = (sx - (ey - sy), sy + (ex - sx))  # rotate +90° clockwise, y down
    assert got == pytest.approx(exp, abs=1e-6)
    # flipped puppet: same angle → rotates the other way
    q = rig.build_puppet(png, meta, "humanoid", cfg, 6, True)
    Tq = rig.fk(q, {"upper_arm_near": 90})
    sx, sy = q.parts["upper_arm_near"].pivot
    ex, ey = q.parts["forearm_near"].pivot
    assert rig.apply(Tq["forearm_near"], ex, ey) == pytest.approx((sx + (ey - sy), sy - (ex - sx)), abs=1e-6)


def test_matrix_helpers():
    M = rig.rotate_about(10, 10, 90)
    assert rig.apply(M, 10, 10) == pytest.approx((10, 10))
    assert rig.apply(M, 20, 10) == pytest.approx((10, 20), abs=1e-9)
    S = rig.scale_about(0, 100, 1, 2)
    assert rig.apply(S, 5, 50) == pytest.approx((5, 0))
    assert math.isclose(np.linalg.det(rig.translate(3, 4)), 1)
```

- [ ] **Step 2: Run the tests** → FAIL (`ImportError: rig`).

- [ ] **Step 3: Write `storyforge/animate/rig.py`**

```python
"""Cut-out puppet from ONE rig image (spec 2026-09-22-rig-cutout §2.3, §3.2).

Bone = a segment between two keypoints (config/rig.yaml). Each alpha pixel is assigned to the nearest bone
(point-to-segment distance divided by `weight`) — a Voronoi partition by segments, no orphan pixels, props
(the wicker basket) go to the nearest limb on their own. Masks are dilated `joint_overlap_px` into neighbours so joints show no gaps when rotating.
Forward kinematics with 3×3 affine matrices (numpy) in rig-image px coordinates; positive angle = clockwise
on the image (y points down). A flipped puppet (`facing: left`) = flipped image + keypoint x → W − x;
angles are NEGATED in `fk` (in a mirrored image the direction of rotation is mirrored too).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from storyforge.core.config import BodyCfg


@dataclass(frozen=True)
class Bone:
    name: str
    parent: str | None
    a: tuple[float, float]  # px rig, keypoint `from` = pivot
    b: tuple[float, float]  # px rig, keypoint `to`
    z: int
    weight: float


@dataclass(frozen=True)
class Part:
    name: str
    image: Image.Image  # RGBA crop to the mask bbox (alpha = rig alpha ∧ feathered mask)
    origin: tuple[int, int]  # top-left corner of the crop in the rig image (px)
    pivot: tuple[float, float]  # px rig
    parent: str | None
    z: int


@dataclass
class Puppet:
    body: str
    parts: dict[str, Part]
    root: str
    head: str
    size: tuple[int, int]
    height_rig: float  # height of the alpha bbox (rig px)
    feet_dy_rig: float  # alpha bbox bottom − root pivot y (rig px): for putting the feet on the ground
    mouth_center: tuple[float, float]  # px rig
    mouth_width_rig: float  # px rig
    flipped: bool
    raw_sha1: str = ""

    @property
    def root_pivot(self) -> tuple[float, float]:
        return self.parts[self.root].pivot


# ---------------------------------------------------------------- 3×3 affine matrices


def translate(tx: float, ty: float) -> np.ndarray:
    return np.array([[1.0, 0.0, tx], [0.0, 1.0, ty], [0.0, 0.0, 1.0]])


def rotate_about(px: float, py: float, deg: float) -> np.ndarray:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return translate(px, py) @ np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]) @ translate(-px, -py)


def scale_about(px: float, py: float, sx: float, sy: float) -> np.ndarray:
    return translate(px, py) @ np.diag([sx, sy, 1.0]) @ translate(-px, -py)


def apply(m: np.ndarray, x: float, y: float) -> tuple[float, float]:
    v = m @ np.array([x, y, 1.0])
    return float(v[0]), float(v[1])


# ---------------------------------------------------------------- partition


def bones_from(body: BodyCfg, keypoints: dict[str, tuple[float, float]], size: tuple[int, int]) -> dict[str, Bone]:
    w, h = size

    def px(k: str) -> tuple[float, float]:
        x, y = keypoints[k]
        return (x * w, y * h)

    return {n: Bone(n, b.parent, px(b.from_), px(b.to), b.z, b.weight) for n, b in body.bones.items()}


def segment_distance(xs: np.ndarray, ys: np.ndarray, a: tuple[float, float], b: tuple[float, float]) -> np.ndarray:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return np.hypot(xs - ax, ys - ay)
    t = np.clip(((xs - ax) * dx + (ys - ay) * dy) / l2, 0.0, 1.0)
    return np.hypot(xs - (ax + t * dx), ys - (ay + t * dy))


def partition(alpha: np.ndarray, bones: dict[str, Bone]) -> dict[str, np.ndarray]:
    """Each opaque pixel (alpha > 127) belongs to the nearest bone (distance / weight). Masks are disjoint, union = alpha."""
    h, w = alpha.shape
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    names = list(bones)
    dist = np.stack([segment_distance(xs, ys, bones[n].a, bones[n].b) / bones[n].weight for n in names])
    owner = dist.argmin(axis=0)
    solid = alpha > 127
    return {n: solid & (owner == i) for i, n in enumerate(names)}


def dilate(mask: np.ndarray, px: int) -> np.ndarray:
    if px <= 0:
        return mask
    im = Image.fromarray(mask.astype(np.uint8) * 255, "L").filter(ImageFilter.MaxFilter(2 * px + 1))
    return np.asarray(im) > 127


def cut_part(rig_rgba: np.ndarray, mask: np.ndarray, bone: Bone, feather_px: int = 1) -> Part | None:
    """Crop to the mask bbox. RGB outside the mask = mean colour inside the mask (despill: bicubic at the edge does not
    pull in magenta or another part's colour); alpha = min(rig alpha, feathered mask)."""
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    crop = rig_rgba[y0:y1, x0:x1].copy()
    m = mask[y0:y1, x0:x1]
    crop[~m, :3] = crop[m][:, :3].mean(axis=0).astype(np.uint8)
    a = Image.fromarray(m.astype(np.uint8) * 255, "L")
    if feather_px:
        a = a.filter(ImageFilter.GaussianBlur(feather_px))
    crop[..., 3] = np.minimum(crop[..., 3], np.asarray(a))
    return Part(bone.name, Image.fromarray(crop, "RGBA"), (x0, y0), bone.a, bone.parent, bone.z)


def build_puppet(
    rig_png: Path, meta: dict, body_name: str, body: BodyCfg, overlap_px: int, flip: bool, raw_sha1: str = "",
) -> Puppet:
    """`meta` = rig.json (keypoints/mouth normalised to 0–1). `overlap_px` is measured on a 1024 image, scaled to the real width."""
    with Image.open(rig_png) as im:
        rgba = im.convert("RGBA")
    if flip:
        rgba = rgba.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    w, h = rgba.size
    kps = {k: ((1.0 - x) if flip else x, y) for k, (x, y) in meta["keypoints"].items()}
    arr = np.asarray(rgba)
    alpha = arr[..., 3]
    solid = alpha > 127
    if not solid.any():
        raise ValueError(f"rig {rig_png.name} has no opaque pixels after keying")
    bones = bones_from(body, kps, (w, h))
    masks = partition(alpha, bones)
    ov = max(0, round(overlap_px * w / 1024))
    parts: dict[str, Part] = {}
    for n, b in bones.items():
        p = cut_part(arr, dilate(masks[n], ov) & solid, b)
        if p is None:
            raise ValueError(f"rig {rig_png.name}: part {n} has no pixels — wrong keypoint or the rig is missing a limb")
        parts[n] = p
    ys, _ = np.nonzero(solid)
    top, bottom = int(ys.min()), int(ys.max()) + 1
    rp = parts[body.root].pivot
    mx, my = meta["mouth_center"]
    return Puppet(
        body_name, parts, body.root, body.head_bone, (w, h), float(bottom - top), float(bottom - rp[1]),
        (((1.0 - mx) if flip else mx) * w, my * h), float(meta["mouth_width"]) * w, flip, raw_sha1,
    )


# ---------------------------------------------------------------- forward kinematics


def fk(puppet: Puppet, angles: dict[str, float], torso_sy: float = 1.0) -> dict[str, np.ndarray]:
    """Rig px → rig px matrix of each part: world(b) = world(parent) · rotate(pivot_b, angle_b).
    The root also gets scale_y around its pivot (breathing) — children inherit it (head and arms bob with the chest)."""
    sign = -1.0 if puppet.flipped else 1.0
    out: dict[str, np.ndarray] = {}

    def world(name: str) -> np.ndarray:
        if name in out:
            return out[name]
        p = puppet.parts[name]
        local = rotate_about(p.pivot[0], p.pivot[1], sign * angles.get(name, 0.0))
        if name == puppet.root and torso_sy != 1.0:
            local = local @ scale_about(p.pivot[0], p.pivot[1], 1.0, torso_sy)
        out[name] = (world(p.parent) @ local) if p.parent else local
        return out[name]

    for n in puppet.parts:
        world(n)
    return out
```

- [ ] **Step 4: Run the tests**

Run: `pytest tests/test_rig.py -v` → PASS (7). `ruff check storyforge/animate/rig.py`.

- [ ] **Step 5: Commit**

```bash
git add storyforge/animate/rig.py tests/test_rig.py
git commit -F <file>   # "rig.py: Voronoi partition by bone, part cutting with joint overlap/despill, Puppet + FK"
```

---

### Task 5: `gems_assets` — generate rigs instead of poses (`generate_rig`, `build_rigs`, `rig_anchor`)

**Files:**
- Modify: `storyforge/produce/gems_assets.py` (delete `PoseAsset`, `MOUTH_ANCHOR_SCHEMA`, `mouth_anchor_prompt`, `mouth_anchor`, `_POSE_VI`, `needed_poses`, `pose_prompt`, `generate_pose`, `build_poses`, `POSE_PREFIX`; add rig)
- Modify: `storyforge/produce/stubs.py` (drop the `POSE_PREFIX` import and the `_pose` branch; drop the old mouth-anchor branch in `StubVision`)
- Modify: `config/style.yaml` (delete `ladders.pose`), `config.py` `AssetLadders` (delete `pose`)
- Modify: `storyforge/produce/pipeline.py:295-298` (`gems_assets.json` — temporarily write `rigs` instead of `poses`; the gate still uses poses → Task 6 finishes the wiring; in this task the pipeline must still import)
- Test: `tests/test_gems_assets.py` (replace the pose tests), `tests/test_script_parser.py:259-269` (`needed_poses` → `needed_chars`), `tests/test_measure_assets.py` (temporarily `skip` the module with reason "Task 13"), `tests/test_produce_pure.py:612-635` (drop the POSE_PREFIX part)

**Interfaces:**
- Produces: `RigAsset(char, body, raw_path, path, meta_path, keypoints: dict[str, tuple[float, float]], mouth_center, mouth_width, raw_sha1, attempts, ladder_step)`; `RIG_SCHEMA(keypoints: list[str]) -> dict`; `rig_anchor_prompt(width, height, body, keypoints) -> str` (contains the word `keypoints`, `body=<body>`, `W×H`); `rig_anchor(vision, raw_path, body, keypoints) -> tuple[dict[str, tuple[float, float]], tuple[float, float], float]`; `generate_rig(char, body, look, sheet_refs, slug, gems, palette, cfg, gen, vision, chars_root, *, force=False, note="") -> RigAsset | None`; `needed_chars(script) -> list[str]`; `build_rigs(script, tale, sheets, gems, palette, cfg, gen, vision, chars_root, human_queue_dir) -> dict[str, RigAsset]`; `load_rig_asset(char, body, chars_root, slug) -> RigAsset | None` (reads the cache without generating).

Note: **Task 6 is what edits gate_assets/pipeline** — in this task `pipeline.py` and `gate_assets.py` still reference `build_poses`/`PoseAsset`; to keep imports from breaking, temporarily **keep** the `PoseAsset` dataclass and have `build_poses` return `{}`? No — clean up in one go: this task also changes the `gate_assets.screen_assets/run` signatures and `pipeline` to rigs, but `check_rig` does not exist yet → the gate's call to `asset_check.check_rig` is added in Task 6. To avoid a half-done state, **merge Tasks 5 and 6 into one commit** if the executor sees imports break; the steps below are ordered so tests are green at the end of Task 6.

- [ ] **Step 1: Failing test** — in `tests/test_gems_assets.py` delete `test_needed_poses_and_look`, `test_poses_keyed_anchored_cached`, `test_pose_uses_sheet_refs_and_bad_anchor_fails_closed`, `test_mouth_anchor_accepts_pixels_and_normalises`, `test_pose_ladder_exhausted_queues_human_with_asset_name`, `test_pose_ladder_second_rung_uses_pose_ladder`, `test_pose_write_is_atomic_when_vision_fails`, `test_pose_cache_rejects_raw_replaced_behind_its_back`, `test_mouth_anchor_bad_response_names_file`; change the `POSE_PREFIX` import → `RIG_PREFIX`; add:

```python
def test_needed_chars_in_order_of_appearance(env):
    assert gems_assets.needed_chars(env["script"]) == ["co-be", "soi", "ba"]


def test_rig_generated_keyed_anchored_and_cached(env):
    gen = FakeGemsGen(env["palette"], env["gems"].key_color)
    vision = StubVision(env["gems"].keying)
    rigs = gems_assets.build_rigs(env["script"], env["tale"], {}, env["gems"], env["palette"], env["cfg"], gen, vision, env["chars_root"], env["q"])
    assert set(rigs) == {"co-be", "soi", "ba"}
    r = rigs["soi"]
    assert r.body == "quadruped" and r.path.name == "rig.png" and r.raw_path.name == "rig.raw.png"
    assert Image.open(r.path).mode == "RGBA"
    assert set(r.keypoints) == set(__import__("storyforge.core.config", fromlist=["load_rig"]).load_rig().bodies["quadruped"].keypoints)
    assert all(0 <= x <= 1 and 0 <= y <= 1 for x, y in r.keypoints.values()) and 0 < r.mouth_width <= 1
    meta = json.loads(r.meta_path.read_text(encoding="utf-8"))
    assert meta["body"] == "quadruped" and meta["raw_sha1"] == r.raw_sha1 and "keypoints" in meta
    assert any(p.startswith(f"{RIG_PREFIX} (quadruped)") for p in [c.prompt for c in gen.calls])
    assert len(vision.calls) == 3
    n = len(gen.calls)
    again = gems_assets.build_rigs(env["script"], env["tale"], {}, env["gems"], env["palette"], env["cfg"], gen, vision, env["chars_root"], env["q"])
    assert len(gen.calls) == n and again["soi"].raw_sha1 == r.raw_sha1  # cache


def test_rig_anchor_missing_keypoint_fails_closed(env, tmp_path):
    from storyforge.comply.models import ProviderError

    raw = tmp_path / "rig.raw.png"
    Image.new("RGB", (100, 200), (255, 0, 255)).save(raw)
    kps = ["a", "b"]
    v = FakeLLM({"keypoints": {"a": [10, 20]}, "mouth_center": [5, 5], "mouth_width": 3})
    with pytest.raises(ProviderError, match="keypoint"):
        gems_assets.rig_anchor(v, raw, "humanoid", kps)
    v = FakeLLM({"keypoints": {"a": [10, 20], "b": [150, 20]}, "mouth_center": [5, 5], "mouth_width": 3})
    with pytest.raises(ProviderError, match="out of frame"):
        gems_assets.rig_anchor(v, raw, "humanoid", kps)
    v = FakeLLM({"keypoints": {"a": [10, 20], "b": [50, 100]}, "mouth_center": [5, 5], "mouth_width": 3})
    kp, mc, mw = gems_assets.rig_anchor(v, raw, "humanoid", kps)
    assert kp["b"] == pytest.approx((0.5, 0.5)) and mc == pytest.approx((0.05, 0.025)) and mw == pytest.approx(0.03)


def test_rig_ladder_exhausted_queues_human_with_asset_name(env):
    gen = FakeGemsGen(env["palette"], env["gems"].key_color, block_if=lambda p: p.startswith(RIG_PREFIX) and "(quadruped)" in p)
    with pytest.raises(images.ImagesNeedHuman) as ei:
        gems_assets.build_rigs(env["script"], env["tale"], {}, env["gems"], env["palette"], env["cfg"], gen, StubVision(env["gems"].keying), env["chars_root"], env["q"])
    assert ei.value.assets == ["soi/rig"]
    assert sum(1 for c in gen.calls if "(quadruped)" in c.prompt) == len(env["gems"].ladders.rig)


def test_rig_write_is_atomic_when_vision_fails(env):
    from storyforge.comply.models import ProviderError

    gen = FakeGemsGen(env["palette"], env["gems"].key_color)

    class Bad:
        model = "bad"

        def generate_json(self, *a, **k):
            raise ProviderError("vision is down")

    with pytest.raises(ProviderError):
        gems_assets.generate_rig("co-be", "humanoid", "x", (), env["script"].slug, env["gems"], env["palette"], env["cfg"], gen, Bad(), env["chars_root"])
    d = env["chars_root"] / env["script"].slug / "co-be"
    assert not (d / "rig.png").exists() and not (d / "rig.raw.png").exists() and not list(d.glob("*.tmp.png"))
```

`FakeLLM` (already imported in the file) takes canned dicts — check the real signature in `storyforge/comply/llm.py` and adjust if it needs `FakeLLM(responses=[...])`.

In `tests/test_script_parser.py` replace `needed_poses` → `needed_chars` and assert the number of characters (replace `== 12` with that fixture's character count; re-read the test to know which fixture).

In `tests/test_measure_assets.py` add at the top of the file `pytestmark = pytest.mark.skip(reason="measure_assets switches to rigs in Task 13")`.

- [ ] **Step 2: Run** `pytest tests/test_gems_assets.py -v` → FAIL (`build_rigs` does not exist).

- [ ] **Step 3: Edit `gems_assets.py`** — delete the whole pose block (from `class PoseAsset` to the end of `build_poses`, plus `POSE_PREFIX`, `_POSE_VI`); keep `MouthSet`, `mouth_prompt`, `generate_mouths`, `_char_dir`, `_refs`, `build_mouths` (change `build_mouths` to use `needed_chars`). Add:

```python
@dataclass
class RigAsset:
    char: str
    body: str
    raw_path: Path  # Gemini image on magenta (colour count, regeneration)
    path: Path  # keyed RGBA rig.png
    meta_path: Path  # rig.json
    keypoints: dict[str, tuple[float, float]]  # normalised 0–1
    mouth_center: tuple[float, float]
    mouth_width: float
    raw_sha1: str
    attempts: int
    ladder_step: int

    def meta(self) -> dict:
        return {"keypoints": {k: list(v) for k, v in self.keypoints.items()}, "mouth_center": list(self.mouth_center), "mouth_width": self.mouth_width}


def rig_schema(keypoints: list[str]) -> dict:
    pt = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
    return {
        "type": "object",
        "properties": {
            "keypoints": {"type": "object", "properties": {k: pt for k in keypoints}, "required": list(keypoints)},
            "mouth_center": pt,
            "mouth_width": {"type": "number"},
        },
        "required": ["keypoints", "mouth_center", "mouth_width"],
    }


_KP_LABELS = {
    "head_top": "top of the head", "neck": "neck (where the head joins the body)", "shoulder_l": "shoulder near the camera", "shoulder_r": "shoulder far from the camera",
    "elbow_l": "elbow near the camera", "elbow_r": "elbow far from the camera", "wrist_l": "wrist near the camera", "wrist_r": "wrist far from the camera",
    "hip": "hip (middle of the pelvis)", "knee_l": "knee near the camera", "knee_r": "knee far from the camera", "ankle_l": "ankle near the camera", "ankle_r": "ankle far from the camera",
    "nose": "tip of the nose", "nape": "nape (where the head joins the body)", "shoulder": "shoulder", "tail_root": "base of the tail", "tail_tip": "tip of the tail",
    "front_near_root": "base of the front leg near the camera", "front_near_foot": "front foot near the camera", "front_far_root": "base of the front leg far from the camera", "front_far_foot": "front foot far from the camera",
    "back_near_root": "base of the back leg near the camera", "back_near_foot": "back foot near the camera", "back_far_root": "base of the back leg far from the camera", "back_far_foot": "back foot far from the camera",
    "beak": "tip of the beak", "body_center": "centre of the body", "wing_root": "base of the wing", "wing_tip": "tip of the wing", "feet": "feet",
}


def rig_anchor_prompt(width: int, height: int, body: str, keypoints: list[str]) -> str:
    """Ask for keypoints + mouth anchor in PIXELS on the W×H image, in one call (rig spec §2.2)."""
    items = "; ".join(f"{k} = {_KP_LABELS.get(k, k)}" for k in keypoints)
    return (
        f"The image is a cartoon character ({body}, body={body}) on a magenta background, size {width}×{height} pixels. "
        f"Return JSON: keypoints = an object with the joints {items}, each joint is [x, y] in PIXELS (origin top-left, "
        f"0 ≤ x < {width}, 0 ≤ y < {height}); mouth_center = [x, y] mouth centre in PIXELS; mouth_width = mouth width in PIXELS. Return numbers only."
    )


def rig_anchor(vision: LLM, raw_path: Path, body: str, keypoints: list[str]) -> tuple[dict[str, tuple[float, float]], tuple[float, float], float]:
    """One vision call per rig. Takes pixels → normalises by the real image size; if every number is already ≤ 1 it takes
    them as they are. Missing keypoint / broken / out of frame → ProviderError (fail closed, D-034)."""
    with Image.open(raw_path) as im:
        iw, ih = im.size
    data, _ver = vision.generate_json(rig_anchor_prompt(iw, ih, body, keypoints), rig_schema(keypoints), 0.0, (raw_path,))
    try:
        kp_raw = {k: (float(v[0]), float(v[1])) for k, v in data["keypoints"].items()}
        cx, cy = (float(v) for v in data["mouth_center"])
        mw = float(data["mouth_width"])
    except (KeyError, TypeError, ValueError, IndexError) as e:
        raise ProviderError(f"rig anchor: broken response {str(data)[:200]!r} — {raw_path.name}") from e
    missing = [k for k in keypoints if k not in kp_raw]
    if missing:
        raise ProviderError(f"rig anchor: missing keypoints {missing} — {raw_path.name}")
    vals = [v for p in kp_raw.values() for v in p] + [cx, cy, mw]
    if max(vals) > 1:  # pixels → normalise
        kp = {k: (x / iw, y / ih) for k, (x, y) in kp_raw.items()}
        cx, cy, mw = cx / iw, cy / ih, mw / iw
    else:
        kp = kp_raw
    bad = {k: v for k, v in kp.items() if not (0 <= v[0] <= 1 and 0 <= v[1] <= 1)}
    if bad or not (0 <= cx <= 1 and 0 <= cy <= 1 and 0 < mw <= 1):
        raise ProviderError(f"rig anchor out of frame: {bad or ''} mouth=({cx:.3f}, {cy:.3f}, {mw:.3f}) — {raw_path.name}")
    return {k: kp[k] for k in keypoints}, (cx, cy), mw


def needed_chars(script: Script) -> list[str]:
    """Characters present in the scenes, in order of appearance, without duplicates."""
    return list(dict.fromkeys(c.id for s in script.scenes for c in s.chars))


def _rig_from_meta(char: str, body: str, d: Path, m: dict, mm: dict) -> RigAsset:
    return RigAsset(
        char, body, d / "rig.raw.png", d / "rig.png", d / "rig.json",
        {k: (float(v[0]), float(v[1])) for k, v in m["keypoints"].items()}, tuple(m["mouth_center"]), float(m["mouth_width"]),
        m["raw_sha1"], mm["attempts"], mm["ladder_step"],
    )


def load_rig_asset(char: str, body: str, chars_root: Path, slug: str) -> RigAsset | None:
    """Read an existing rig (no generation). None if a file is missing, the body differs, or raw was replaced behind its back."""
    d = chars_root / slug / char
    raw, out, meta = d / "rig.raw.png", d / "rig.png", d / "rig.json"
    manifest = _load_manifest(d)
    if not (raw.exists() and out.exists() and meta.exists() and "rig" in manifest):
        return None
    m = json.loads(meta.read_text(encoding="utf-8"))
    if m.get("body") != body or m.get("raw_sha1") != _sha1_8(raw):
        log.warning("rig %s: meta (body=%s, sha1=%s) does not match raw/body → cache rejected", char, m.get("body"), m.get("raw_sha1"))
        return None
    return _rig_from_meta(char, body, d, m, manifest["rig"])


def generate_rig(
    char: str, body: str, look: str, sheet_refs: tuple[Path, ...], slug: str, gems: GemsStyleCfg, palette: PaletteDef,
    cfg: ImagesConfig, gen: ImageGen, vision: LLM, chars_root: Path, *, force: bool = False, note: str = "",
) -> RigAsset | None:
    """Generate on magenta → key → vision keypoints + mouth anchor → rig.png/rig.json. None = escalation ladder exhausted.
    Atomic (I1): raw/keyed are written to `.tmp.png`, vision runs on the tmp; only when valid is it `os.replace`d, then meta + manifest are written."""
    from storyforge.core.config import load_rig

    keypoints = load_rig().bodies[body].keypoints
    d = _char_dir(chars_root, slug, char)
    raw, out, meta = d / "rig.raw.png", d / "rig.png", d / "rig.json"
    if not force:
        cached = load_rig_asset(char, body, chars_root, slug)
        if cached is not None:
            return cached
    manifest = _load_manifest(d)
    attempts = manifest.get("rig", {}).get("attempts", 0) if force else 0
    meta.unlink(missing_ok=True)
    if manifest.pop("rig", None) is not None:
        _save_manifest(d, manifest)
    raw_tmp, out_tmp = d / "rig.raw.tmp.png", d / "rig.tmp.png"
    prompt = ""
    ladders = gems.ladders.rig
    for step, ladder in enumerate(ladders):
        prompt = rig_prompt(look, body, gems, palette, ladder, note)
        attempts += 1
        try:
            data = gen.generate(GenRequest(cfg.models.asset, prompt, sheet_refs, "1:1", cfg.sizes.asset))
        except SafetyBlocked as e:
            log.warning("rig %s blocked (step %d/%d): %s", char, step + 1, len(ladders), e)
            continue
        try:
            png_bytes_to_file(data, raw_tmp)
            with Image.open(raw_tmp) as im:
                keying.key_color(im, gems.keying).save(out_tmp, "PNG")
            kps, center, width = rig_anchor(vision, raw_tmp, body, keypoints)
        except BaseException:
            raw_tmp.unlink(missing_ok=True)
            out_tmp.unlink(missing_ok=True)
            raise
        sha = _sha1_8(raw_tmp)
        os.replace(raw_tmp, raw)
        os.replace(out_tmp, out)
        m = {"body": body, "facing": "right", "raw_sha1": sha, "keypoints": {k: list(v) for k, v in kps.items()}, "mouth_center": list(center), "mouth_width": width}
        meta.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest["rig"] = {
            "prompt": prompt, "attempts": attempts, "ladder_step": step, "note": note, "raw_sha1": sha, "body": body,
            "refs": [str(p) for p in sheet_refs], "model": cfg.models.asset, "vision": getattr(vision, "model", "?"),
            "created_at": datetime.now(UTC).isoformat(),
        }
        _save_manifest(d, manifest)
        return _rig_from_meta(char, body, d, m, manifest["rig"])

    manifest["rig"] = {"prompt": prompt, "attempts": attempts, "ladder_step": None, "blocked": True}
    _save_manifest(d, manifest)
    return None


def build_rigs(
    script: Script, tale: TaleConfig, sheets: dict[str, CharSheet], gems: GemsStyleCfg, palette: PaletteDef,
    cfg: ImagesConfig, gen: ImageGen, vision: LLM, chars_root: Path, human_queue_dir: Path,
) -> dict[str, RigAsset]:
    out: dict[str, RigAsset] = {}
    blocked: list[str] = []
    for char in needed_chars(script):
        body = script.characters[char].body
        r = generate_rig(char, body, character_look(script, tale, char), _refs(sheets, char), script.slug, gems, palette, cfg, gen, vision, chars_root)
        if r is None:
            blocked.append(f"{char}/rig")
        else:
            out[char] = r
    if blocked:
        path = queue_for_human(script, [], human_queue_dir, reason="safety_ladder_exhausted", prompts={}, assets=blocked)
        raise ImagesNeedHuman(path, [], assets=blocked)
    return out
```

`build_mouths`: replace `chars = list(dict.fromkeys(c for c, _ in needed_poses(script)))` with `chars = needed_chars(script)`. Update the module docstring (rig instead of pose).

- [ ] **Step 4: Clean up stubs/config** — `stubs.py`: drop the `POSE_PREFIX` import + the `_pose` branch + the `_pose` method; in `StubVision.generate_json` drop the last two branches (old mouth anchor) — after the `keypoints` branch, if nothing matches → `raise ValueError(f"StubVision: unknown prompt {prompt[:60]!r}")`. In `style.yaml` delete the `ladders.pose` line; `AssetLadders` drops `pose`. `test_produce_pure.py`: in `test_fake_gems_gen_draws_each_asset_kind` drop the POSE_PREFIX/`check_pose` part (keep background, mouth, sheet).

- [ ] **Step 5: Run** `pytest tests/test_gems_assets.py tests/test_produce_pure.py tests/test_script_parser.py -q` → green. (`test_gate_assets`, `test_compose`, `test_render_e2e` stay red until Task 6/11/12 — note it.)

- [ ] **Step 6: Commit**

```bash
git add storyforge/produce/gems_assets.py storyforge/produce/stubs.py config/style.yaml storyforge/core/config.py tests/test_gems_assets.py tests/test_produce_pure.py tests/test_script_parser.py tests/test_measure_assets.py
git commit -F <file>   # "gems_assets: rig replaces poses — generate_rig/build_rigs, rig_anchor fail closed, rig ladder"
```

---

### Task 6: `check_rig` and the G1 asset tier on rigs

**Files:**
- Modify: `storyforge/animate/asset_check.py` (replace `check_pose` → `check_rig`)
- Modify: `storyforge/core/config.py` `AssetCheckCfg` (add `kp_tol_px`, `limb_gap_min_frac`), `config/style.yaml` `asset_check`
- Modify: `storyforge/comply/gate_assets.py`
- Modify: `storyforge/produce/pipeline.py:259-262, 268-269, 295-298` (rigs replace poses; `gems_assets.json`)
- Test: `tests/test_asset_check.py`, `tests/test_gate_assets.py`

**Interfaces:**
- Produces: `asset_check.check_rig(raw_path: Path, rgba_path: Path, keypoints: dict[str, tuple[float, float]], body: BodyCfg, cfg: AssetCheckCfg) -> list[str]`; `gate_assets.screen_assets(bgs, rigs: dict[str, RigAsset], mouths, gems, rs, attempt)`; `gate_assets.run(script, tale, sheets, bgs, rigs, mouths, deps) -> AssetGateOutcome(verdict, backgrounds, rigs, mouths, attempts, history, human_queue_path)`; reason code `asset_rig`, rule `"<char>/rig"`.

- [ ] **Step 1: Failing test** — `tests/test_asset_check.py`: delete `test_check_pose_good_passes`, `test_check_pose_too_small_touching_edge_and_too_many_colors`; add:

```python
def _stub_rig(tmp_path, body="humanoid"):
    from storyforge.animate import keying
    from storyforge.produce.gems_assets import rig_prompt
    from storyforge.produce.imagegen import GenRequest, png_bytes_to_file
    from storyforge.produce.stubs import STUB_KEYPOINTS, FakeGemsGen

    st = load_style()
    g = st.gems("gems-cutout")
    pal = g.palette("warm-ochre")
    raw = png_bytes_to_file(FakeGemsGen(pal, g.key_color).generate(GenRequest("m", rig_prompt("x", body, g, pal), (), "1:1", "1K")), tmp_path / "rig.raw.png")
    with Image.open(raw) as im:
        keying.key_color(im, g.keying).save(tmp_path / "rig.png")
    return raw, tmp_path / "rig.png", dict(STUB_KEYPOINTS[body]), g.asset_check


@pytest.mark.parametrize("body", ["humanoid", "quadruped", "bird"])
def test_check_rig_stub_passes(tmp_path, body):
    from storyforge.core.config import load_rig

    raw, rgba, kps, a = _stub_rig(tmp_path, body)
    assert asset_check.check_rig(raw, rgba, kps, load_rig().bodies[body], a) == []


def test_check_rig_keypoint_off_alpha_and_glued_limb_fail(tmp_path):
    from storyforge.core.config import load_rig

    raw, rgba, kps, a = _stub_rig(tmp_path)
    body = load_rig().bodies["humanoid"]
    bad = dict(kps, wrist_l=(0.98, 0.98))  # off the drawn strokes
    reasons = asset_check.check_rig(raw, rgba, bad, body, a)
    assert any("wrist_l" in r and "outside alpha" in r for r in reasons)
    # arm stuck to the torso: fill the area between the near forearm and the torso
    with Image.open(rgba) as im:
        im = im.convert("RGBA")
        w, h = im.size
        im.paste((90, 60, 40, 255), (int(0.50 * w), int(0.28 * h), int(0.80 * w), int(0.60 * h)))
        im.save(tmp_path / "glued.png")
    reasons = asset_check.check_rig(raw, tmp_path / "glued.png", kps, body, a)
    assert any("limb gap" in r and "forearm_near" in r for r in reasons)
```

`tests/test_gate_assets.py`: in `build()` replace `build_poses` → `build_rigs` (variable `rigs`), `gate_assets.run(..., bgs, rigs, mouths, deps)`; change the two `monkeypatch.setattr(gate_assets.asset_check, "check_pose", ...)` calls to `"check_rig", lambda raw, rgba, kps, body, cfg: ["character touches the frame edge"] if "soi" in str(raw) else []`; assert reason code `asset_rig` and rule `soi/rig` in the matching test (`test_bad_pose_reason_names_asset` renamed to `test_bad_rig_reason_names_asset`).

- [ ] **Step 2: Run** `pytest tests/test_asset_check.py tests/test_gate_assets.py -q` → FAIL.

- [ ] **Step 3: `asset_check.py`** — replace `check_pose` with:

```python
def _sample_alpha(a: np.ndarray, x: float, y: float, r: int) -> bool:
    h, w = a.shape
    x0, x1 = max(0, int(x) - r), min(w, int(x) + r + 1)
    y0, y1 = max(0, int(y) - r), min(h, int(y) + r + 1)
    return bool(a[y0:y1, x0:x1].any())


def _gap_fraction(a: np.ndarray, p: tuple[float, float], q: tuple[float, float]) -> float:
    """Fraction of TRANSPARENT points on a 3 px wide band between 25–75% of segment p→q (midpoints of two bones)."""
    n = 40
    dx, dy = q[0] - p[0], q[1] - p[1]
    length = max(1e-6, (dx * dx + dy * dy) ** 0.5)
    nx, ny = -dy / length, dx / length
    h, w = a.shape
    clear = total = 0
    for i in range(n):
        s = 0.25 + 0.5 * i / (n - 1)
        for off in (-1, 0, 1):
            x, y = int(p[0] + s * dx + off * nx), int(p[1] + s * dy + off * ny)
            if 0 <= x < w and 0 <= y < h:
                total += 1
                clear += 0 if a[y, x] else 1
    return clear / total if total else 0.0


def check_rig(raw_path: Path, rgba_path: Path, keypoints: dict[str, tuple[float, float]], body: BodyCfg, cfg: AssetCheckCfg) -> list[str]:
    """raw = Gemini image on magenta (colour count); rgba = keyed (alpha/bbox/keypoint/limb gap). Rig spec §2.4."""
    reasons: list[str] = []
    rgba = Image.open(rgba_path).convert("RGBA")
    st = alpha_stats(rgba, cfg.pose_edge_margin_px)
    if not cfg.pose_alpha_min <= st.coverage <= cfg.pose_alpha_max:
        reasons.append(f"alpha covers {st.coverage:.0%}, outside [{cfg.pose_alpha_min:.0%}, {cfg.pose_alpha_max:.0%}]")
    if st.touches_edge:
        reasons.append(f"character touches the frame edge (bbox {st.bbox}, margin {cfg.pose_edge_margin_px}px)")
    n = count_dominant_colors(raw_path, cfg.pose_quantize_colors, merge_distance=cfg.pose_merge_distance)
    if n > cfg.pose_max_colors + 1:  # +1: magenta
        reasons.append(f"{n - 1} colors > {cfg.pose_max_colors} — has gradient/shading")
    a = np.asarray(rgba.getchannel("A")) > 127
    w, h = rgba.size
    px = {k: (x * w, y * h) for k, (x, y) in keypoints.items()}
    for k, (x, y) in px.items():
        if not _sample_alpha(a, x, y, cfg.kp_tol_px):
            reasons.append(f"keypoint {k} outside alpha (±{cfg.kp_tol_px}px) — vision anchored it wrongly")
    for b1, b2 in body.gap_pairs:
        mids = []
        for name in (b1, b2):
            bone = body.bones[name]
            (x0, y0), (x1, y1) = px[bone.from_], px[bone.to]
            mids.append(((x0 + x1) / 2, (y0 + y1) / 2))
        frac = _gap_fraction(a, mids[0], mids[1])
        if frac < cfg.limb_gap_min_frac:
            reasons.append(f"limb gap {b1}/{b2}: only {frac:.0%} empty < {cfg.limb_gap_min_frac:.0%} — limb stuck to the body, will tear a hole when it moves")
    return reasons
```

Also import `from storyforge.core.config import AssetCheckCfg, BodyCfg`. `AssetCheckCfg` gains `kp_tol_px: int = Field(ge=0, default=12)` and `limb_gap_min_frac: float = Field(ge=0, le=1, default=0.3)`; `style.yaml` `asset_check` gains `kp_tol_px: 12` and `limb_gap_min_frac: 0.30` with a comment.

- [ ] **Step 4: `gate_assets.py`** — change every `poses: dict[tuple[str, str], PoseAsset]` → `rigs: dict[str, RigAsset]`; in `screen_assets`:

```python
    from storyforge.core.config import load_rig

    bodies = load_rig().bodies
    for char, r in rigs.items():
        for why in asset_check.check_rig(r.raw_path, r.path, r.keypoints, bodies[r.body], a):
            reasons.append(Reason("asset_rig", 0, f"{char}/rig", why))
```

`_texts`: `out += [(f"{char}/rig", str(r.path)) for char, r in rigs.items()]`. In `run`: `failed_assets` filters on codes `("asset_rig", "asset_mouth")`; regeneration branch: keep `if what == "mouth": …`; `else:` calls `gems_assets.generate_rig(char, cur_rigs[char].body, look, refs, script.slug, deps.gems, deps.palette, deps.images_cfg, deps.gen, deps.vision, deps.chars_root, force=True, note=note)` → `cur_rigs[char] = r`. `_version` appends `-kp{a.kp_tol_px}-gap{a.limb_gap_min_frac:g}` to the `asset_check` string. Update the docstring at the top of the file.

- [ ] **Step 5: `pipeline.py`** — `poses = gems_assets.build_poses(...)` → `rigs = gems_assets.build_rigs(script, tale, sheets, gems, palette, images_cfg, gen, vision, chars_root, comply_cfg.human_queue_dir)`; `gate_assets.run(script, tale, sheets, bgs, rigs, mouths, adeps)`; `bgs, rigs, mouths = ga.backgrounds, ga.rigs, ga.mouths`; `gems_assets.json` writes `"rigs": {c: {"path": str(r.path), "body": r.body, "raw_sha1": r.raw_sha1} for c, r in rigs.items()}`. `compose.build_scene_job(..., poses, mouths, ...)` is **temporarily** still called with `rigs` in the `poses` position → compose will break when running gems (Task 11/12 fixes it); the gems e2e test is temporarily red.

- [ ] **Step 6: Run** `pytest tests/test_asset_check.py tests/test_gate_assets.py tests/test_gems_assets.py -q` → green; `ruff check storyforge/`.

- [ ] **Step 7: Commit**

```bash
git add storyforge/animate/asset_check.py storyforge/comply/gate_assets.py storyforge/produce/pipeline.py storyforge/core/config.py config/style.yaml tests/test_asset_check.py tests/test_gate_assets.py
git commit -F <file>   # "G1 asset tier: check_rig (keypoints inside alpha, limb gap) replaces check_pose; gate_assets runs on rigs"
```

---
### Task 7: `animate/ground.py` — background ground via vision, grid fallback

**Files:**
- Create: `storyforge/animate/ground.py`
- Modify: `storyforge/core/config.py` `AnimateConfig` (add `ground: GroundCfg`), `config/animate.yaml`
- Test: `tests/test_ground.py` (new)

**Interfaces:**
- Produces: `Surface(kind: str, top: list[tuple[float, float]])`; `Ground(horizon_y, floor: list[(x, y)], surfaces: list[Surface], fallback: bool = False)` with `Ground.default()`, `floor_span(x) -> (ymin, ymax)`, `feet_y(x, depth_frac) -> float`, `scale_at(x, y_feet) -> float`, `surface_y(x, kinds: tuple[str, ...]) -> float | None`, `clamp_x(x) -> float`, `to_dict()`, `Ground.from_dict(d)`; `validate_ground(d: dict) -> Ground` (raises `ValueError`); `GROUND_SCHEMA`; `ground_prompt(width, height) -> str` (contains `horizon_y`, `W×H`); `ask_ground(vision, bg_path) -> Ground`; `load_or_build(bg: Background, vision, scenes_root, story_id, fmt) -> Ground` (cache `bg_XX.ground.json` keyed by `bg_sha1`; error → `Ground.default()` with `fallback=True` + `log.warning`); `build_grounds(bgs, vision, scenes_root, story_id, fmt) -> dict[int, Ground]`; `GroundCfg(depth_frac: dict[str, float])`, `SURFACE_KINDS`, `SIT_KINDS`, `LIE_KINDS`.
- Coordinates are normalised 0–1 by **canvas** (the background is scaled to cover a canvas of the same aspect ratio, so this equals normalising by the background).

- [ ] **Step 1: Failing test** — `tests/test_ground.py`:

```python
"""animate/ground.py: ground geometry, local checks, cache + fallback."""

import json
import logging

import pytest
from PIL import Image

from storyforge.animate import ground
from storyforge.comply.llm import FakeLLM
from storyforge.comply.models import ProviderError
from storyforge.core.config import load_animate
from storyforge.produce.gems_assets import Background


def test_default_ground_matches_old_grid():
    g = ground.Ground.default()
    assert g.horizon_y == 0.45 and g.floor_span(0.5) == (pytest.approx(0.60), pytest.approx(1.0)) and g.fallback is False
    fr = load_animate().ground.depth_frac
    assert g.feet_y(0.5, fr["near"]) > g.feet_y(0.5, fr["mid"]) > g.feet_y(0.5, fr["far"]) > g.horizon_y
    assert g.scale_at(0.5, 1.0) == pytest.approx(1.0) and 0.15 <= g.scale_at(0.5, 0.62) < 0.5


def test_sloped_floor_and_surfaces():
    g = ground.Ground(0.4, [(0.0, 0.7), (1.0, 0.55), (1.0, 1.0), (0.0, 1.0)], [ground.Surface("bed", [(0.1, 0.72), (0.5, 0.70)])])
    ymin_l, _ = g.floor_span(0.0)
    ymin_r, _ = g.floor_span(1.0)
    assert ymin_l == pytest.approx(0.7) and ymin_r == pytest.approx(0.55)
    assert g.feet_y(0.5, 0.0) == pytest.approx(0.625)  # frac 0 = top edge of the floor at x
    assert g.surface_y(0.3, ("bed", "chair")) == pytest.approx(0.71) and g.surface_y(0.3, ("chair",)) is None
    assert g.surface_y(0.9, ("bed",)) == pytest.approx(0.70)  # clamped to the end of the polyline
    # column does not cross the floor → clamp x into the floor's range
    g2 = ground.Ground(0.4, [(0.2, 0.6), (0.8, 0.6), (0.8, 1.0), (0.2, 1.0)], [])
    assert g2.clamp_x(0.05) == pytest.approx(0.2) and g2.floor_span(0.05) == g2.floor_span(0.2)


def test_validate_rejects_bad_geometry():
    ok = {"horizon_y": 0.4, "floor": [[0, 0.6], [1, 0.6], [1, 1], [0, 1]], "surfaces": []}
    g = ground.validate_ground(ok)
    assert g.floor[0] == (0.0, 0.6)
    for bad in (
        dict(ok, horizon_y=0.7),  # horizon below the floor
        dict(ok, floor=[[0, 0.6], [1, 0.6]]),  # < 3 points
        dict(ok, floor=[[0, 0.98], [1, 0.98], [1, 1], [0, 1]]),  # area < 10%
        dict(ok, surfaces=[{"kind": "cloud", "top": [[0, 0.5], [1, 0.5]]}]),
        dict(ok, floor=[[0, 0.6], [2, 0.6], [1, 1], [0, 1]]),  # outside 0–1
    ):
        with pytest.raises(ValueError):
            ground.validate_ground(bad)


def test_ask_ground_normalises_pixels(tmp_path):
    p = tmp_path / "bg.png"
    Image.new("RGB", (200, 400), (1, 2, 3)).save(p)
    v = FakeLLM({"horizon_y": 160, "floor": [[0, 240], [200, 240], [200, 400], [0, 400]], "surfaces": [{"kind": "bed", "top": [[20, 300], [100, 296]]}]})
    g = ground.ask_ground(v, p)
    assert g.horizon_y == pytest.approx(0.4) and g.floor[1] == (pytest.approx(1.0), pytest.approx(0.6)) and g.surfaces[0].top[0] == (pytest.approx(0.1), pytest.approx(0.75))


def test_load_or_build_caches_by_bg_sha1_and_falls_back(tmp_path, caplog):
    root = tmp_path / "scenes"
    d = root / "s-01" / "vertical"
    d.mkdir(parents=True)
    p = d / "bg_03.png"
    Image.new("RGB", (100, 200), (1, 2, 3)).save(p)
    bg = Background(3, p, "p", 1, 0)
    v = FakeLLM({"horizon_y": 80, "floor": [[0, 120], [100, 120], [100, 200], [0, 200]], "surfaces": []})
    g = ground.load_or_build(bg, v, root, "s-01", "vertical")
    assert g.fallback is False and (d / "bg_03.ground.json").exists()
    assert json.loads((d / "bg_03.ground.json").read_text(encoding="utf-8"))["bg_sha1"]
    n = len(v.calls)
    ground.load_or_build(bg, v, root, "s-01", "vertical")
    assert len(v.calls) == n  # cache
    Image.new("RGB", (100, 200), (9, 9, 9)).save(p)  # background regenerated → ask again

    class Boom:
        model = "boom"
        calls = []

        def generate_json(self, *a, **k):
            raise ProviderError("vision is down")

    with caplog.at_level(logging.WARNING):
        g2 = ground.load_or_build(bg, Boom(), root, "s-01", "vertical")
    assert g2.fallback is True and g2.horizon_y == 0.45 and "fallback" in caplog.text
    assert not (d / "bg_03.ground.json").exists()  # the fallback is not cached
```

(Check `FakeLLM` in `storyforge/comply/llm.py`: if it takes a list of responses or has a different `calls` attribute, edit the test to match; the point is that the fake vision returns a fixed dict.)

- [ ] **Step 2: Run** `pytest tests/test_ground.py -v` → FAIL (import).

- [ ] **Step 3: Config** — `config.py` after `CameraCfg`:

```python
class GroundCfg(StrictModel):
    """Ground anchoring (rig spec §4.2): depth → feet position between the floor's top edge (0) and bottom edge (1)."""

    depth_frac: dict[str, float]

    @field_validator("depth_frac")
    @classmethod
    def _depths(cls, v):
        if set(v) != set(vocab.DEPTHS):
            raise ValueError(f"ground.depth_frac must have exactly {list(vocab.DEPTHS)}, got {sorted(v)}")
        bad = {k: f for k, f in v.items() if not 0 <= f <= 1}
        if bad:
            raise ValueError(f"ground.depth_frac must be in [0, 1]: {bad}")
        return v
```

`AnimateConfig` gains the field `ground: GroundCfg`. In `config/animate.yaml` add after `parallax`:

```yaml
ground:                    # anchors the feet to the background floor (ground.py): frac between the floor's top edge (0) and bottom edge (1)
  depth_frac: {near: 0.85, mid: 0.60, far: 0.35}
```

- [ ] **Step 4: Write `storyforge/animate/ground.py`**

```python
"""Background ground (spec 2026-09-22-rig-cutout §4): vision returns horizon + floor polygon + sit/lie surfaces,
normalised 0–1 by canvas. Vision error or bad geometry → `Ground.default()` (the old grid) with `fallback=True`
and a warning — this is layout, NOT screening, so it does not fail closed; the pipeline records `ground_fallback`
in render_log. Cache `bg_XX.ground.json` is keyed by the background's sha1 (background regenerated at G1 → ask again).
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from storyforge.comply.llm import LLM
from storyforge.comply.models import ProviderError
from storyforge.produce.gems_assets import Background

log = logging.getLogger(__name__)

SURFACE_KINDS = ("bed", "chair", "rock", "table")
SIT_KINDS = ("chair", "bed", "rock")
LIE_KINDS = ("bed", "rock")
MIN_FLOOR_AREA = 0.10
SCALE_MIN = 0.15

GROUND_SCHEMA = {
    "type": "object",
    "properties": {
        "horizon_y": {"type": "number"},
        "floor": {"type": "array", "items": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}, "minItems": 3},
        "surfaces": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": list(SURFACE_KINDS)},
                    "top": {"type": "array", "items": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}, "minItems": 2},
                },
                "required": ["kind", "top"],
            },
        },
    },
    "required": ["horizon_y", "floor", "surfaces"],
}


@dataclass(frozen=True)
class Surface:
    kind: str
    top: list[tuple[float, float]]  # polyline of the top edge, x increasing


def _polygon_area(pts: list[tuple[float, float]]) -> float:
    s = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        s += x0 * y1 - x1 * y0
    return abs(s) / 2


def _interp(poly: list[tuple[float, float]], x: float) -> float:
    """y on the polyline at x (clamped to both ends)."""
    pts = sorted(poly)
    if x <= pts[0][0]:
        return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


@dataclass(frozen=True)
class Ground:
    horizon_y: float
    floor: list[tuple[float, float]]
    surfaces: list[Surface] = field(default_factory=list)
    fallback: bool = False

    @staticmethod
    def default(fallback: bool = False) -> Ground:
        """The old grid: horizon at 45%, the floor is the bottom 40% of the frame."""
        return Ground(0.45, [(0.0, 0.60), (1.0, 0.60), (1.0, 1.0), (0.0, 1.0)], [], fallback)

    def clamp_x(self, x: float) -> float:
        xs = [p[0] for p in self.floor]
        return min(max(x, min(xs) + 1e-6), max(xs) - 1e-6)

    def floor_span(self, x: float) -> tuple[float, float]:
        """(ymin, ymax) of the floor polygon on column x; column outside the polygon → clamp x into the floor's range."""
        x = self.clamp_x(x)
        ys: list[float] = []
        n = len(self.floor)
        for i in range(n):
            x0, y0 = self.floor[i]
            x1, y1 = self.floor[(i + 1) % n]
            if x0 == x1:
                if abs(x - x0) < 1e-9:
                    ys += [y0, y1]
                continue
            lo, hi = min(x0, x1), max(x0, x1)
            if lo <= x <= hi:
                ys.append(y0 + (y1 - y0) * (x - x0) / (x1 - x0))
        if len(ys) < 2:
            return (self.horizon_y, 1.0)
        return (min(ys), max(ys))

    def feet_y(self, x: float, depth_frac: float) -> float:
        ymin, ymax = self.floor_span(x)
        return ymin + (ymax - ymin) * depth_frac

    def scale_at(self, x: float, y_feet: float) -> float:
        """1 at the bottom edge of the floor, decreasing linearly towards the horizon; clamped to [SCALE_MIN, 1]."""
        _, ymax = self.floor_span(x)
        denom = max(1e-6, ymax - self.horizon_y)
        return min(1.0, max(SCALE_MIN, (y_feet - self.horizon_y) / denom))

    def surface_y(self, x: float, kinds: tuple[str, ...]) -> float | None:
        """Top edge of the surface of `kinds` nearest to column x (horizontal distance to the polyline's x range)."""
        best: tuple[float, Surface] | None = None
        for s in self.surfaces:
            if s.kind not in kinds:
                continue
            xs = [p[0] for p in s.top]
            d = 0.0 if min(xs) <= x <= max(xs) else min(abs(x - min(xs)), abs(x - max(xs)))
            if best is None or d < best[0]:
                best = (d, s)
        return None if best is None else _interp(best[1].top, x)

    def to_dict(self) -> dict:
        return {"horizon_y": self.horizon_y, "floor": [list(p) for p in self.floor], "surfaces": [{"kind": s.kind, "top": [list(p) for p in s.top]} for s in self.surfaces]}

    @staticmethod
    def from_dict(d: dict) -> Ground:
        return validate_ground(d)


def validate_ground(d: dict) -> Ground:
    try:
        hy = float(d["horizon_y"])
        floor = [(float(p[0]), float(p[1])) for p in d["floor"]]
        surfaces = [Surface(str(s["kind"]), sorted((float(p[0]), float(p[1])) for p in s["top"])) for s in d.get("surfaces", [])]
    except (KeyError, TypeError, ValueError, IndexError) as e:
        raise ValueError(f"ground JSON broken: {e}") from e
    pts = floor + [p for s in surfaces for p in s.top]
    if not 0 <= hy <= 1 or any(not (0 <= x <= 1 and 0 <= y <= 1) for x, y in pts):
        raise ValueError("ground: coordinates outside 0–1")
    if len(floor) < 3:
        raise ValueError("ground: floor needs ≥ 3 points")
    if hy >= min(y for _, y in floor):
        raise ValueError(f"ground: horizon {hy:.2f} must be above every floor point")
    if _polygon_area(floor) < MIN_FLOOR_AREA:
        raise ValueError(f"ground: floor covers {_polygon_area(floor):.0%} < {MIN_FLOOR_AREA:.0%} of the frame")
    for s in surfaces:
        if s.kind not in SURFACE_KINDS or len(s.top) < 2:
            raise ValueError(f"ground: surface {s.kind!r} is not valid")
    return Ground(hy, floor, surfaces)


def ground_prompt(width: int, height: int) -> str:
    return (
        f"The image is a cartoon scene background without characters, size {width}×{height} pixels (origin top-left). Return JSON in PIXELS: "
        f"horizon_y = y of the horizon line (or where the ground meets the wall/far background); "
        f"floor = a polygon of 3–8 vertices [x, y] around the area where a character can STAND or WALK (footpath, house floor, grass), in order around the perimeter; "
        f"surfaces = list of surfaces one can sit/lie on, each item {{kind: bed|chair|rock|table, top: polyline [x, y] along the TOP edge of the surface, 2–4 points}}; "
        f"if there are none, surfaces = []. Return only numbers and the keywords above."
    )


def _normalise(d: dict, w: int, h: int) -> dict:
    vals = [float(d["horizon_y"])] + [float(v) for p in d["floor"] for v in p] + [float(v) for s in d.get("surfaces", []) for p in s["top"] for v in p]
    if max(vals) <= 1:
        return d
    return {
        "horizon_y": float(d["horizon_y"]) / h,
        "floor": [[float(x) / w, float(y) / h] for x, y in d["floor"]],
        "surfaces": [{"kind": s["kind"], "top": [[float(x) / w, float(y) / h] for x, y in s["top"]]} for s in d.get("surfaces", [])],
    }


def ask_ground(vision: LLM, bg_path: Path) -> Ground:
    """One vision call per background. Pixels → normalised; bad geometry → ValueError (the caller decides the fallback)."""
    with Image.open(bg_path) as im:
        w, h = im.size
    data, _ver = vision.generate_json(ground_prompt(w, h), GROUND_SCHEMA, 0.0, (bg_path,))
    try:
        return validate_ground(_normalise(data, w, h))
    except (KeyError, TypeError, ValueError, IndexError) as e:
        raise ValueError(f"ground {bg_path.name}: {e}") from e


def _sha1_8(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()[:8]


def load_or_build(bg: Background, vision: LLM, scenes_root: Path, story_id: str, fmt: str) -> Ground:
    """Cache `bg_XX.ground.json` (key `bg_sha1`). Vision error / bad geometry → default(fallback=True), NOT cached."""
    cache = scenes_root / story_id / fmt / f"bg_{bg.idx:02d}.ground.json"
    sha = _sha1_8(bg.path)
    if cache.exists():
        try:
            d = json.loads(cache.read_text(encoding="utf-8"))
            if d.get("bg_sha1") == sha:
                return validate_ground(d)
        except (ValueError, OSError):
            pass
    try:
        g = ask_ground(vision, bg.path)
    except (ProviderError, ValueError) as e:
        log.warning("ground scene %d (%s): %s → fixed-grid fallback", bg.idx, fmt, e)
        return Ground.default(fallback=True)
    cache.write_text(json.dumps({**g.to_dict(), "bg_sha1": sha, "vision": getattr(vision, "model", "?")}, ensure_ascii=False, indent=2), encoding="utf-8")
    return g


def build_grounds(bgs: list[Background], vision: LLM, scenes_root: Path, story_id: str, fmt: str) -> dict[int, Ground]:
    return {bg.idx: load_or_build(bg, vision, scenes_root, story_id, fmt) for bg in bgs}
```

- [ ] **Step 5: Run** `pytest tests/test_ground.py tests/test_produce_pure.py -k "ground or animate" -q` → green (`test_animate_config…` may need `ground` added to the test dict — edit the test to match).

- [ ] **Step 6: Commit**

```bash
git add storyforge/animate/ground.py storyforge/core/config.py config/animate.yaml tests/test_ground.py tests/test_produce_pure.py
git commit -F <file>   # "ground.py: background ground via vision (horizon, floor, surfaces), cached by background sha1, grid fallback"
```

---

### Task 8: `layout.py` by ground and perspective

**Files:**
- Modify: `storyforge/animate/layout.py`
- Modify: `storyforge/core/config.py` `LayoutFmt` (drop `baseline`), `config/animate.yaml` (drop `baseline`)
- Test: `tests/test_animate_layout.py` (rewrite), `tests/test_produce_pure.py` (drop `baseline`)

**Interfaces:**
- Consumes: `Ground` (Task 7), `SceneChar.x` (Task 1).
- Produces: `Placement(x_center: float px, feet_y: float px, height: float px, parallax: float, flip: bool)`; `place(char: SceneChar, fmt, output, cfg: AnimateConfig, ground: Ground) -> Placement`; `ground_fn(char, fmt, output, cfg, ground) -> Callable[[float], tuple[float, float]]` (canvas x px → `(feet_y px, height px)`, surfaces for sitting/lying already applied); `column_x(pos: str, fmt, output, cfg) -> float px`; `canvas_size`, `even`, `sprite_size` unchanged.

- [ ] **Step 1: Failing test** — replace the contents of `tests/test_animate_layout.py`:

```python
"""layout: feet on the background floor, size by perspective, sit/lie surfaces."""

import pytest

from storyforge.animate import layout
from storyforge.animate.ground import Ground, Surface
from storyforge.core.config import load_animate
from storyforge.ingest.script_parser import SceneChar

ACFG = load_animate()
OUT = (1080, 1920)


def test_canvas_size_scales_and_stays_even():
    assert layout.canvas_size(OUT, 1.2) == (1296, 2304)
    assert layout.canvas_size((1001, 999), 1.0) == (1000, 998)


def test_place_near_is_bigger_and_lower_than_far_on_default_ground():
    g = Ground.default()
    near = layout.place(SceneChar(id="a", depth="near"), "vertical", OUT, ACFG, g)
    far = layout.place(SceneChar(id="a", depth="far"), "vertical", OUT, ACFG, g)
    assert near.feet_y > far.feet_y and near.height > far.height and near.parallax > far.parallax
    lay = ACFG.layout_for("vertical")
    assert OUT[1] * lay.height["far"] <= far.height < near.height <= OUT[1] * lay.height["near"]


def test_height_follows_perspective_of_real_ground():
    cw, ch = layout.canvas_size(OUT, ACFG.canvas_scale)
    g = Ground(0.30, [(0.0, 0.50), (1.0, 0.50), (1.0, 1.0), (0.0, 1.0)], [])
    f = layout.ground_fn(SceneChar(id="a", depth="near"), "vertical", OUT, ACFG, g)
    y_left, h_left = f(0.2 * cw)
    y_far, h_far = layout.ground_fn(SceneChar(id="a", depth="far"), "vertical", OUT, ACFG, g)(0.2 * cw)
    assert y_left == pytest.approx(ch * (0.5 + 0.5 * 0.85)) and y_far < y_left and h_far < h_left
    # sloped floor: walking right goes up and gets smaller
    g2 = Ground(0.30, [(0.0, 0.80), (1.0, 0.50), (1.0, 1.0), (0.0, 1.0)], [])
    f2 = layout.ground_fn(SceneChar(id="a", depth="mid"), "vertical", OUT, ACFG, g2)
    (y0, h0), (y1, h1) = f2(0.1 * cw), f2(0.9 * cw)
    assert y1 < y0 and h1 < h0


def test_sitting_lands_on_surface_and_x_override():
    g = Ground(0.4, [(0.0, 0.6), (1.0, 0.6), (1.0, 1.0), (0.0, 1.0)], [Surface("bed", [(0.1, 0.72), (0.6, 0.70)])])
    cw, ch = layout.canvas_size(OUT, ACFG.canvas_scale)
    sit = layout.place(SceneChar(id="a", pose="sitting", pos="left"), "vertical", OUT, ACFG, g)
    assert sit.feet_y == pytest.approx(ch * (0.72 + (0.70 - 0.72) * (0.30 - 0.1) / 0.5), rel=1e-3)
    stand = layout.place(SceneChar(id="a", pose="standing", pos="left"), "vertical", OUT, ACFG, g)
    assert stand.feet_y != sit.feet_y
    custom = layout.place(SceneChar(id="a", x=0.9), "vertical", OUT, ACFG, g)
    assert custom.x_center == pytest.approx(0.9 * cw)


def test_facing_defaults_toward_center_and_explicit_override():
    g = Ground.default()
    assert layout.place(SceneChar(id="a", pos="right"), "vertical", OUT, ACFG, g).flip is True
    assert layout.place(SceneChar(id="a", pos="left"), "vertical", OUT, ACFG, g).flip is False
    assert layout.place(SceneChar(id="a", pos="right", facing="right"), "vertical", OUT, ACFG, g).flip is False


def test_sprite_size_keeps_aspect_and_even():
    assert layout.sprite_size((200, 400), 301) == (150, 300)
```

- [ ] **Step 2: Run** → FAIL (`place()` is missing the `ground` parameter).

- [ ] **Step 3: Rewrite `layout.py`**

```python
"""Cut-out layout by ground (spec 2026-09-22-rig-cutout §4.2): `pos` → column x; feet go on the background floor at
that column (`Ground.feet_y`), height follows perspective (1 at the floor's bottom edge → shrinking towards the horizon), clamped to
[height.far, height.near] from `animate.yaml layout`. `sitting`/`lying` go on the nearest surface if the background has one.
All of it is pure functions on numbers — motion/render read `ground_fn` every frame when a character moves.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from storyforge.animate.ground import LIE_KINDS, SIT_KINDS, Ground
from storyforge.core.config import AnimateConfig
from storyforge.ingest.script_parser import SceneChar


def even(v: float) -> int:
    """Round down to even, at least 2 — ffmpeg yuv420p and scale need even sizes."""
    return max(2, int(v) // 2 * 2)


def canvas_size(output: tuple[int, int], canvas_scale: float) -> tuple[int, int]:
    w, h = output
    return even(w * canvas_scale), even(h * canvas_scale)


@dataclass(frozen=True)
class Placement:
    x_center: float  # px canvas
    feet_y: float  # canvas px, bottom of the character
    height: float  # px, character height
    parallax: float
    flip: bool  # True = mirrored horizontally (facing left)


def column_x(pos: str, fmt: str, output: tuple[int, int], cfg: AnimateConfig) -> float:
    cw, _ = canvas_size(output, cfg.canvas_scale)
    return cw * cfg.layout_for(fmt).x[pos]


def ground_fn(char: SceneChar, fmt: str, output: tuple[int, int], cfg: AnimateConfig, ground: Ground) -> Callable[[float], tuple[float, float]]:
    """Canvas x px → (feet_y px, height px). A sit/lie surface beats the floor when the background has one."""
    lay = cfg.layout_for(fmt)
    cw, ch = canvas_size(output, cfg.canvas_scale)
    h_near, h_far = output[1] * lay.height["near"], output[1] * lay.height["far"]
    frac = cfg.ground.depth_frac[char.depth]
    kinds = SIT_KINDS if char.pose == "sitting" else LIE_KINDS if char.pose == "lying" else ()

    def at(x_px: float) -> tuple[float, float]:
        xn = ground.clamp_x(x_px / cw)
        y = ground.surface_y(xn, kinds) if kinds else None
        if y is None:
            y = ground.feet_y(xn, frac)
        h = min(h_near, max(h_far, h_near * ground.scale_at(xn, y)))
        return y * ch, h

    return at


def place(char: SceneChar, fmt: str, output: tuple[int, int], cfg: AnimateConfig, ground: Ground) -> Placement:
    cw, _ = canvas_size(output, cfg.canvas_scale)
    x = cw * char.x if char.x is not None else column_x(char.pos, fmt, output, cfg)
    feet_y, height = ground_fn(char, fmt, output, cfg, ground)(x)
    facing = char.facing or ("left" if char.pos == "right" else "right")
    return Placement(x, feet_y, height, cfg.parallax[char.depth], facing == "left")


def sprite_size(rgba_size: tuple[int, int], height: float) -> tuple[int, int]:
    """Target size when prescaling a sprite: keep the ratio, even, ≥ 2."""
    w0, h0 = rgba_size
    h = even(height)
    w = even(math.floor(w0 * h / h0)) if h0 else 2
    return w, h
```

`config.py` `LayoutFmt`: drop `baseline` and the validator lines mentioning `baseline`. `animate.yaml`: delete the two `baseline:` lines and fix the comment. `test_produce_pure.py`: `set(lay.height) == set(lay.baseline)` → `set(lay.height) == set(vocab.DEPTHS)`.

- [ ] **Step 4: Run** `pytest tests/test_animate_layout.py tests/test_produce_pure.py -q` → green.

- [ ] **Step 5: Commit**

```bash
git add storyforge/animate/layout.py storyforge/core/config.py config/animate.yaml tests/test_animate_layout.py tests/test_produce_pure.py
git commit -F <file>   # "layout: feet placed on the background's floor, height by perspective, sitting/lying on surfaces; drop baseline"
```

---
### Task 9: `animate/motion.py` — layered frame planning (path, cycle, breathing, talk/listen, effects, actions)

**Files:**
- Create: `storyforge/animate/motion.py`
- Test: `tests/test_motion.py` (new)

**Interfaces:**
- Consumes: `RigConfig`, `BodyCfg` (Task 2); `vocab.resolve_motion` (Task 1); `layout.column_x`, `layout.ground_fn` (Task 8).
- Produces:
  - `TalkWindow(start, end, line_idx)`; `ActionAt(at: float, do: str)`; `CharSpec(char, body, pose, motion, actions: list[ActionAt], pos, x_rest: float px, columns: dict[str, float] px, facing_left, talk: list[TalkWindow], others_talk: list[(s, e)], visemes: list[(s, e, viseme)], vlen)`
  - `Frame(t, angles: dict[str, float], x, y, scale, torso_sy, viseme: str | None)` — `x, y` = root pivot on the canvas (px), `scale` = canvas px / rig px
  - `resolve_at(at: float | str, line_starts: dict[int, float], vlen, tween_s) -> float` (raises `ValueError` when past the scene / `line:N` does not exist)
  - `eval_keys(keys: list[tuple[float, float]], phase: float) -> float`; `cosine(u) -> float`
  - `plan_char(spec: CharSpec, body: BodyCfg, cfg: RigConfig, geom: tuple[float, float] (height_rig, feet_dy_rig), ground_at: Callable[[float], tuple[float, float]], canvas_w: float) -> list[Frame]`
  - `scene_specs(k, scene, plan, span, timeline, clips, mouth_cues, script, acfg, style: StyleConfig) -> tuple[list[CharSpec], float]` (list of specs + `video_start`; `style` already `for_format`)

Convention: all times in `CharSpec`/`Frame` are **local seconds within the scene video** (`video_start` already subtracted, as `compose._windows_for` does today). Angles in `Frame.angles` are CANONICAL angles (right-facing rig); `fk` negates them itself when the puppet is flipped.

- [ ] **Step 1: Failing test** — `tests/test_motion.py`:

```python
"""motion: path + phase by distance, pose tween, breathing/talk/listen layers, actions, viseme."""

import math

import pytest

from storyforge.animate import motion
from storyforge.core.config import load_rig

RCFG = load_rig()
HUM = RCFG.bodies["humanoid"]
GEOM = (800.0, 350.0)  # height_rig, feet_dy_rig
CW = 1296.0


def flat_ground(x):
    return (2000.0, 900.0)  # feet_y px, height px — independent of x


def spec(**kw):
    base = dict(
        char="a", body="humanoid", pose="standing", motion=None, actions=[], pos="left", x_rest=388.8,
        columns={"left": 388.8, "center": 648.0, "right": 907.2}, facing_left=False, talk=[], others_talk=[], visemes=[], vlen=4.0,
    )
    base.update(kw)
    return motion.CharSpec(**base)


def test_eval_keys_periodic_cosine():
    keys = [(0.0, 10.0), (0.5, -10.0), (1.0, 10.0)]
    assert motion.eval_keys(keys, 0.0) == 10 and motion.eval_keys(keys, 0.5) == -10 and motion.eval_keys(keys, 1.0) == 10
    assert motion.eval_keys(keys, 0.25) == pytest.approx(0.0) and motion.eval_keys(keys, 1.25) == pytest.approx(0.0)
    assert motion.cosine(0) == 0 and motion.cosine(1) == 1 and motion.cosine(0.5) == pytest.approx(0.5)


def test_resolve_at():
    ls = {0: 0.4, 1: 1.7}
    assert motion.resolve_at(1.2, ls, 4.0, 0.4) == 1.2 and motion.resolve_at("line:1", ls, 4.0, 0.4) == 1.7
    assert motion.resolve_at("end", ls, 4.0, 0.4) == pytest.approx(4.0 - 0.4 - 0.6)
    with pytest.raises(ValueError, match="line:2"):
        motion.resolve_at("line:2", ls, 4.0, 0.4)
    with pytest.raises(ValueError, match="exceeds"):
        motion.resolve_at(5.0, ls, 4.0, 0.4)


def test_standing_idle_only_breathes_and_stays_put():
    fr = motion.plan_char(spec(), HUM, RCFG, GEOM, flat_ground, CW)
    assert len(fr) == math.ceil(4.0 * RCFG.fps)
    assert all(f.x == pytest.approx(388.8) for f in fr)
    assert all(f.scale == pytest.approx(900 / 800) for f in fr)
    assert all(f.y == pytest.approx(2000 - 350 * 900 / 800) for f in fr)  # feet on the ground
    sy = [f.torso_sy for f in fr]
    assert max(sy) > 1.0 > min(sy) and all(abs(f.angles.get("thigh_near", 0)) < 1e-9 for f in fr)
    assert {k for f in fr for k in f.angles} <= {"head", "torso"}  # breathing only


def test_walk_in_phase_follows_distance_and_settles():
    fr = motion.plan_char(spec(motion="walk_in_right", vlen=6.0), HUM, RCFG, GEOM, flat_ground, CW)
    xs = [f.x for f in fr]
    assert xs[0] > CW and xs[-1] == pytest.approx(388.8)  # from beyond the right edge into the left column
    assert all(b <= a for a, b in zip(xs, xs[1:]))  # moves steadily left, never back
    stride = HUM.cycles["walk"].stride_frac * 900
    v = stride / HUM.cycles["walk"].cycle_s
    assert abs(xs[0] - xs[1]) == pytest.approx(v / RCFG.fps, rel=0.05)  # constant velocity
    # walking: thighs swing; stopped ≥ move_ramp_s: back to the rest pose
    moving = [f for f in fr if f.t < 0.5]
    assert max(abs(f.angles["thigh_near"]) for f in moving) > 15
    assert abs(fr[-1].angles.get("thigh_near", 0.0)) < 1e-6
    # phase ∝ distance: the two thighs are always in antiphase
    for f in moving:
        assert f.angles["thigh_near"] == pytest.approx(-f.angles["thigh_far"], abs=1e-6)


def test_walk_out_and_walk_to_from_action():
    fr = motion.plan_char(spec(motion="walk_out_left"), HUM, RCFG, GEOM, flat_ground, CW)
    assert fr[0].x == pytest.approx(388.8) and fr[-1].x < 0
    fr = motion.plan_char(spec(actions=[motion.ActionAt(1.0, "walk_to_right")]), HUM, RCFG, GEOM, flat_ground, CW)
    assert fr[0].x == pytest.approx(388.8) and fr[-1].x == pytest.approx(907.2)
    assert all(f.x == pytest.approx(388.8) for f in fr if f.t < 1.0)


def test_pose_action_tweens_and_sitting_lowers_root():
    fr = motion.plan_char(spec(actions=[motion.ActionAt(1.0, "sitting")]), HUM, RCFG, GEOM, flat_ground, CW)
    before = next(f for f in fr if f.t < 1.0)
    mid = next(f for f in fr if 1.15 < f.t < 1.25)
    after = next(f for f in fr if f.t > 1.0 + RCFG.tween_s + 0.1)
    assert before.angles.get("thigh_near", 0) == 0 and after.angles["thigh_near"] == pytest.approx(-80)
    assert -80 < mid.angles["thigh_near"] < 0
    assert after.y == pytest.approx(before.y + HUM.poses["sitting"].root_dy * 900)


def test_talk_layer_gestures_nods_and_listen():
    tw = [motion.TalkWindow(0.5, 1.5, 0), motion.TalkWindow(2.0, 3.0, 1)]
    fr = motion.plan_char(spec(talk=tw, others_talk=[(3.2, 3.9)]), HUM, RCFG, GEOM, flat_ground, CW)
    talking = [f for f in fr if 0.9 < f.t < 1.2]
    silent = [f for f in fr if 1.7 < f.t < 1.95]
    assert any(abs(f.angles.get("upper_arm_near", 0)) + abs(f.angles.get("upper_arm_far", 0)) > 10 for f in talking)
    assert all(abs(f.angles.get("upper_arm_near", 0)) + abs(f.angles.get("upper_arm_far", 0)) < 1e-6 for f in silent)
    # nod at the start of a sentence: head goes further negative right after 0.5 s than with breathing alone
    nod = next(f for f in fr if 0.6 < f.t < 0.7)
    assert nod.angles["head"] < -1.0  # 5° nod overrides ±2° breathing
    # listening: head turns when someone else speaks
    listen = next(f for f in fr if 3.5 < f.t < 3.6)
    assert listen.angles["head"] > 2.0


def test_gesture_choice_is_deterministic_and_varies_by_line():
    a = motion.plan_char(spec(talk=[motion.TalkWindow(0.5, 1.5, 0)]), HUM, RCFG, GEOM, flat_ground, CW)
    b = motion.plan_char(spec(talk=[motion.TalkWindow(0.5, 1.5, 0)]), HUM, RCFG, GEOM, flat_ground, CW)
    assert [f.angles for f in a] == [f.angles for f in b]
    picks = {motion.gesture_index("a", i, 3) for i in range(20)}
    assert len(picks) == 3 and motion.gesture_index("a", 0, 3) == motion.gesture_index("a", 0, 3)


def test_breath_phase_differs_between_characters():
    a = motion.plan_char(spec(char="a"), HUM, RCFG, GEOM, flat_ground, CW)
    b = motion.plan_char(spec(char="b"), HUM, RCFG, GEOM, flat_ground, CW)
    assert a[3].torso_sy != pytest.approx(b[3].torso_sy)


def test_visemes_half_open_windows():
    fr = motion.plan_char(spec(visemes=[(0.5, 1.0, "B"), (1.0, 1.5, "C")]), HUM, RCFG, GEOM, flat_ground, CW)
    at = {round(f.t, 4): f.viseme for f in fr}
    assert at[0.0] is None and at[0.5] == "B" and at[1.0] == "C" and at[1.5] is None


def test_bird_flies_with_flying_pose_and_time_phase():
    bird = RCFG.bodies["bird"]
    fr = motion.plan_char(spec(body="bird", motion="fly_in_left", x_rest=648.0, pos="center"), bird, RCFG, (400.0, 150.0), flat_ground, CW)
    flying = [f for f in fr if f.t < 0.3]
    assert all(f.angles.get("legs", 0) > 0 for f in flying)  # flying pose while airborne
    assert max(abs(f.angles["wing"]) for f in flying) > 20
    assert flying[0].y < fr[-1].y  # higher while flying (negative root_dy)


def test_legacy_motions_map_to_layers():
    fr = motion.plan_char(spec(motion="enter_left"), HUM, RCFG, GEOM, flat_ground, CW)
    assert fr[0].x < 0 and fr[-1].x == pytest.approx(388.8)
    fr = motion.plan_char(spec(motion="hop"), HUM, RCFG, GEOM, flat_ground, CW)
    ys = [f.y for f in fr]
    assert max(ys) - min(ys) > 10
    fr = motion.plan_char(spec(motion="lean"), HUM, RCFG, GEOM, flat_ground, CW)
    assert max(f.angles["torso"] for f in fr) > 2
```

- [ ] **Step 2: Run** `pytest tests/test_motion.py -q` → FAIL (import).

- [ ] **Step 3: Write `storyforge/animate/motion.py`**

```python
"""Motion frame planning for one character in one scene (spec 2026-09-22-rig-cutout §3.3).

Layers ADD angles in this order: (1) base pose + tween when `actions` changes the pose; (2) movement — path
x(t) from walk_*/fly_*, cycle phase advances by DISTANCE (walking) or time (flying), amplitude ramps up/down over
`move_ramp_s`; (3) breathing — torso scale_y, head, phase offset by crc32(char); (4) talk/listen — hand gestures by
crc32(char, line_idx), nod at the start of a sentence, lean towards frame centre, head turns when others speak; (5) the old
shake/hop/lean effects. The character root is placed by `ground_at(x)` EVERY FRAME (walking a diagonal path goes up and
gets smaller). All times are local seconds within the scene video. Deterministic: crc32, no hash().
Angles are canonical (right-facing rig) — `rig.fk` negates them when the puppet is flipped.
"""

from __future__ import annotations

import math
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field

from storyforge.core import vocab
from storyforge.core.config import AnimateConfig, BodyCfg, RigConfig, StyleConfig

NOD_S = 0.3
LISTEN_EASE_S = 0.3
MAX_MOVE_FRAC = 0.6  # walk_in may not take more than 60% of the scene: speed up if the entrance is too slow
END_MARGIN_S = 0.6  # "end" = vlen − tween_s − END_MARGIN_S


@dataclass(frozen=True)
class TalkWindow:
    start: float
    end: float
    line_idx: int


@dataclass(frozen=True)
class ActionAt:
    at: float
    do: str


@dataclass
class CharSpec:
    char: str
    body: str
    pose: str
    motion: str | None
    actions: list[ActionAt]
    pos: str
    x_rest: float  # canvas px, character centre at rest
    columns: dict[str, float]  # pos → canvas px (targets of walk_to_*)
    facing_left: bool
    talk: list[TalkWindow]
    others_talk: list[tuple[float, float]]
    visemes: list[tuple[float, float, str]]
    vlen: float


@dataclass
class Frame:
    t: float
    angles: dict[str, float]
    x: float  # canvas px of the root pivot
    y: float
    scale: float  # px canvas / px rig
    torso_sy: float
    viseme: str | None


@dataclass
class _Segment:
    t0: float
    t1: float
    x0: float
    x1: float


def cosine(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return 0.5 - 0.5 * math.cos(math.pi * u)


def eval_keys(keys: list[tuple[float, float]], phase: float) -> float:
    """Keyframes [phase, degrees] cyclic 0–1, cosine interpolation between adjacent keys."""
    p = phase % 1.0
    for (p0, v0), (p1, v1) in zip(keys, keys[1:]):
        if p0 <= p <= p1:
            return v0 if p1 == p0 else v0 + (v1 - v0) * cosine((p - p0) / (p1 - p0))
    return keys[-1][1]


def gesture_index(char: str, line_idx: int, n: int) -> int:
    return zlib.crc32(f"{char}:{line_idx}".encode()) % n


def _breath_phase(char: str) -> float:
    return (zlib.crc32(char.encode()) % 1000) / 1000.0


def resolve_at(at: float | str, line_starts: dict[int, float], vlen: float, tween_s: float) -> float:
    if isinstance(at, str):
        if at == "end":
            t = vlen - tween_s - END_MARGIN_S
        else:
            n = int(at.split(":", 1)[1])
            if n not in line_starts:
                raise ValueError(f"actions.at {at!r}: the scene only has lines {sorted(line_starts)}")
            t = line_starts[n]
    else:
        t = float(at)
    if t < 0 or t > vlen:
        raise ValueError(f"actions.at {at!r} exceeds the scene length {vlen:.2f}s")
    return t


# ---------------------------------------------------------------- path


def _off_x(side: str, cfg: RigConfig, height: float, canvas_w: float) -> float:
    return -cfg.off_canvas_frac * height if side == "left" else canvas_w + cfg.off_canvas_frac * height


def _path(spec: CharSpec, body: BodyCfg, cfg: RigConfig, height: float, canvas_w: float) -> tuple[list[_Segment], float]:
    """Linear (constant velocity) movement segments and the initial x."""
    cyc = body.cycles[body.locomotion]
    v = cyc.stride_frac * height / cyc.cycle_s
    segs: list[_Segment] = []
    x_start = spec.x_rest
    moves: list[tuple[float, str]] = []  # (start t, motion)
    motion = vocab.resolve_motion(spec.motion, spec.body) if spec.motion else None
    if motion is None and spec.pose == "walking":
        motion = "walk_in_right" if spec.pos == "left" else "walk_in_left"
    if motion in vocab.WALK_MOTIONS or motion in vocab.FLY_MOTIONS:
        kind = motion.split("_", 1)[1]  # in_left, out_right, to_center
        if kind.startswith("in_"):
            side = kind[3:]
            x_start = _off_x(side, cfg, height, canvas_w)
            d = abs(spec.x_rest - x_start)
            dur = min(d / v, MAX_MOVE_FRAC * spec.vlen)
            segs.append(_Segment(0.0, dur, x_start, spec.x_rest))
        elif kind.startswith("out_"):
            moves.append((-1.0, motion))
        else:
            moves.append((0.0, motion))
    for a in spec.actions:
        if a.do in vocab.MOTIONS:
            m = vocab.resolve_motion(a.do, spec.body)
            if m in vocab.WALK_MOTIONS or m in vocab.FLY_MOTIONS:
                moves.append((a.at, m))
    x_cur = spec.x_rest
    t_cur = segs[-1].t1 if segs else 0.0
    for t_at, m in sorted(moves, key=lambda p: (p[0] < 0, p[0])):
        kind = m.split("_", 1)[1]
        if kind.startswith("out_"):
            target = _off_x(kind[4:], cfg, height, canvas_w)
        elif kind.startswith("in_"):
            continue  # walk_in in actions is meaningless (already entered at the start)
        else:
            target = spec.columns[kind[3:]]
        d = abs(target - x_cur)
        dur = d / v
        if t_at < 0:  # walk_out without a time mark: ends exactly at the end of the scene
            t0 = max(t_cur, spec.vlen - dur)
        else:
            t0 = max(t_cur, t_at)
        t1 = min(spec.vlen, t0 + dur)
        if t1 - t0 < 0.05 and d > 1:
            raise ValueError(f"{spec.char}: {m} at {t0:.2f}s has no time left in the {spec.vlen:.2f}s scene")
        segs.append(_Segment(t0, t1, x_cur, target))
        x_cur, t_cur = target, t1
    return segs, x_start


def _x_at(segs: list[_Segment], x_start: float, t: float) -> tuple[float, bool]:
    x = x_start
    for s in segs:
        if t < s.t0:
            return x, False
        if t <= s.t1:
            u = 0.0 if s.t1 == s.t0 else (t - s.t0) / (s.t1 - s.t0)
            return s.x0 + (s.x1 - s.x0) * u, True
        x = s.x1
    return x, False


# ---------------------------------------------------------------- base pose


def _pose_track(spec: CharSpec, body: BodyCfg) -> list[tuple[float, str]]:
    track = [(0.0, spec.pose)] + [(a.at, a.do) for a in spec.actions if a.do in vocab.POSES]
    return sorted(track, key=lambda p: p[0])


def _base_pose(track: list[tuple[float, str]], body: BodyCfg, t: float, tween_s: float, override: str | None) -> tuple[dict[str, float], float]:
    """(angles, root_dy) at t: cosine tween from the previous pose to the current one. `override` (flying) replaces the current pose."""
    cur_i = max(i for i, (ts, _) in enumerate(track) if ts <= t)
    t_sw, name = track[cur_i]
    if override:
        name = override
    cur = body.poses[name]
    if cur_i == 0 and not override:
        return dict(cur.angles), cur.root_dy
    prev = body.poses[track[cur_i - 1][1]] if cur_i > 0 else body.poses[track[0][1]]
    u = cosine((t - t_sw) / tween_s) if not override else 1.0
    bones = set(prev.angles) | set(cur.angles)
    angles = {b: prev.angles.get(b, 0.0) + (cur.angles.get(b, 0.0) - prev.angles.get(b, 0.0)) * u for b in bones}
    return angles, prev.root_dy + (cur.root_dy - prev.root_dy) * u


# ---------------------------------------------------------------- frame planning


def plan_char(
    spec: CharSpec, body: BodyCfg, cfg: RigConfig, geom: tuple[float, float],
    ground_at: Callable[[float], tuple[float, float]], canvas_w: float,
) -> list[Frame]:
    height_rig, feet_dy_rig = geom
    _, h_rest = ground_at(spec.x_rest)
    segs, x_start = _path(spec, body, cfg, h_rest, canvas_w)
    cyc = body.cycles[body.locomotion]
    stride_px = cyc.stride_frac * h_rest
    is_bird = spec.body == "bird"
    track = _pose_track(spec, body)
    lay = body.layers
    motion = vocab.resolve_motion(spec.motion, spec.body) if spec.motion else None
    n = math.ceil(spec.vlen * cfg.fps)
    dt = 1.0 / cfg.fps
    frames: list[Frame] = []
    phase = 0.0
    env = 0.0
    x_prev = x_start
    bphase = _breath_phase(spec.char)
    for i in range(n):
        t = i * dt
        x, moving = _x_at(segs, x_start, t)
        # (2) cycle: phase by distance (walking) or time (flying); amplitude ramps up/down
        if is_bird and moving:
            phase += dt / cyc.cycle_s
        else:
            phase += abs(x - x_prev) / stride_px
        x_prev = x
        target = 1.0 if moving else 0.0
        step = dt / cfg.move_ramp_s
        env = min(target, env + step) if env < target else max(target, env - step)
        # (1) base pose (+ tween); an airborne bird uses the flying pose
        angles, root_dy = _base_pose(track, body, t, cfg.tween_s, "flying" if (is_bird and moving) else None)
        if env > 0:
            for bone, keys in cyc.keys.items():
                angles[bone] = angles.get(bone, 0.0) + eval_keys(keys, phase) * env
        # (3) breathing
        br = lay.breath
        s = math.sin(2 * math.pi * (t / br.period_s + bphase))
        torso_sy = 1.0 + br.scale_y * s
        angles[body.head_bone] = angles.get(body.head_bone, 0.0) + br.head_deg * s
        # (4) talk / listen
        talking = False
        for w in spec.talk:
            if w.start <= t < w.end:
                talking = True
                g = lay.talk.gestures[gesture_index(spec.char, w.line_idx, len(lay.talk.gestures))]
                e = cosine((t - w.start) / g.rise_s) * cosine((w.end - t) / g.rise_s)
                for bone, deg in g.angles.items():
                    angles[bone] = angles.get(bone, 0.0) + deg * e
                angles[body.lean_bone] = angles.get(body.lean_bone, 0.0) + lay.talk.torso_lean_deg * e
                if t - w.start < NOD_S:
                    angles[body.head_bone] -= lay.talk.head_nod_deg * math.sin(math.pi * (t - w.start) / NOD_S)
        if not talking:
            for s0, e0 in spec.others_talk:
                if s0 <= t < e0:
                    angles[body.head_bone] += lay.listen.head_deg * cosine((t - s0) / LISTEN_EASE_S) * cosine((e0 - t) / LISTEN_EASE_S)
        # (5) old effects
        dx = dy = 0.0
        if motion == "shake":
            for w in spec.talk:
                if w.start <= t < w.start + lay.shake.dur_s:
                    dx += lay.shake.amp_frac * h_rest * math.sin(2 * math.pi * lay.shake.rate_hz * t)
        elif motion == "hop":
            dy -= lay.hop.amp_frac * h_rest * abs(math.sin(math.pi * t / lay.hop.period_s))
        elif motion == "lean":
            angles[body.lean_bone] = angles.get(body.lean_bone, 0.0) + lay.lean.deg * math.sin(2 * math.pi * t / lay.lean.period_s)
        # root: feet on the ground at x, scale by perspective, root_dy by pose, bob while walking
        feet_y, h = ground_at(x)
        scale = h / height_rig
        y = feet_y - feet_dy_rig * scale + root_dy * h + dy
        if env > 0:
            y -= cyc.root_bob_frac * h * abs(math.sin(2 * math.pi * phase)) * env
        viseme = next((v for s1, e1, v in spec.visemes if s1 <= t < e1), None)
        frames.append(Frame(round(t, 6), angles, x + dx, y, scale, torso_sy, viseme))
    return frames


# ---------------------------------------------------------------- from timeline to CharSpec


def scene_specs(k, scene, plan, span, timeline, clips, mouth_cues, script, acfg: AnimateConfig, style: StyleConfig) -> tuple[list[CharSpec], float]:
    """Build a CharSpec for every character in scene k (same time convention as compose: video_start = span.start_s − xfade/2)."""
    from storyforge.animate import layout
    from storyforge.core.config import load_rig

    fmt, output = style.render.format, tuple(style.render.output)
    xfade = style.ken_burns.xfade_s if len(timeline.scenes) > 1 else 0.0
    video_start = span.start_s - (xfade / 2 if k > 0 else 0.0)
    vlen = plan.video_len_s
    rcfg = load_rig()
    cw, _ = layout.canvas_size(output, acfg.canvas_scale)
    columns = {p: layout.column_x(p, fmt, output, acfg) for p in vocab.POSITIONS}
    # line start marks (everyone speaking) for actions.at "line:N"; talking windows per sentence with line_idx
    line_starts: dict[int, float] = {}
    talk_by_char: dict[str, list[TalkWindow]] = {}
    for cue, clip in zip(timeline.cues, clips):
        if cue.scene_idx != scene.idx:
            continue
        line_starts.setdefault(clip.line_idx, cue.start_s - video_start)
        if cue.speaker != vocab.NARRATOR:
            talk_by_char.setdefault(cue.speaker, []).append(TalkWindow(cue.start_s - video_start, cue.end_s - video_start, clip.line_idx))
    specs: list[CharSpec] = []
    for ch in scene.chars:
        body = script.characters[ch.id].body
        talk = talk_by_char.get(ch.id, [])
        others = [(w.start, w.end) for c, ws in talk_by_char.items() if c != ch.id for w in ws]
        visemes = [(round(m.start_s - video_start, 3), round(m.end_s - video_start, 3), m.viseme) for m in mouth_cues if m.scene_idx == scene.idx and m.char == ch.id]
        actions = [ActionAt(resolve_at(a.at, line_starts, vlen, rcfg.tween_s), a.do) for a in ch.actions]
        x_rest = cw * ch.x if ch.x is not None else columns[ch.pos]
        facing = ch.facing or ("left" if ch.pos == "right" else "right")
        specs.append(CharSpec(ch.id, body, ch.pose, ch.motion, actions, ch.pos, x_rest, columns, facing == "left", talk, others, visemes, vlen))
    return specs, video_start
```

- [ ] **Step 4: Run** `pytest tests/test_motion.py -v` → PASS (12). If `test_talk_layer…` is off because of angle thresholds, adjust the **test threshold** to `rig.yaml` (do not change the algorithm). `ruff check storyforge/animate/motion.py`.

- [ ] **Step 5: Commit**

```bash
git add storyforge/animate/motion.py tests/test_motion.py
git commit -F <file>   # "motion.py: frames built in layers — walk path with phase by distance, pose tween, breathing/talking/listening, actions"
```

---
### Task 10: `animate/puppet_render.py` — draw the RGBA PNG sequence for one character (the mouth is a child of the head)

**Files:**
- Create: `storyforge/animate/puppet_render.py`
- Test: `tests/test_puppet_render.py` (new)

**Interfaces:**
- Consumes: `rig.Puppet`, `rig.fk`, `rig.translate` (Task 4); `motion.Frame` (Task 9); `MouthSet` (gems_assets).
- Produces:
  - `SeqInfo(char, pattern: str, fps: int, frames: int, x: int, y: int, w: int, h: int, parallax: float)` — `pattern` like `…/%04d.png`, `x, y` = top-left corner of the box on the canvas.
  - `world_matrix(puppet, frame) -> np.ndarray` (px rig → px canvas)
  - `sequence_box(puppet, frames, canvas: (cw, ch), margin: int = 8) -> tuple[int, int, int, int]` (x, y, w, h even, clipped to the canvas)
  - `render_frame(puppet, frame, mouths: dict[str, Image.Image], box) -> Image.Image` (RGBA the size of the box)
  - `render_char(puppet, frames, mouths, canvas, out_dir: Path, fps: int, parallax: float, key: str) -> SeqInfo` (cached by `meta.json["key"]`)
  - `sequence_key(puppet, frames, canvas) -> str` (sha1 of raw_sha1, flipped, canvas, frames rounded to 3 decimals)
  - `load_mouths(mset: MouthSet, flip: bool) -> dict[str, Image.Image]`

- [ ] **Step 1: Failing test** — `tests/test_puppet_render.py`:

```python
"""puppet_render: sequence box, frames of the right size, mouth follows the head, cache by key."""

import json

import numpy as np
import pytest
from PIL import Image

from storyforge.animate import keying, motion, puppet_render, rig
from storyforge.core.config import load_rig, load_style
from storyforge.produce.gems_assets import rig_prompt
from storyforge.produce.imagegen import GenRequest, png_bytes_to_file
from storyforge.produce.stubs import STUB_KEYPOINTS, STUB_MOUTH, FakeGemsGen

CANVAS = (648, 1152)


@pytest.fixture(scope="module")
def puppet(tmp_path_factory):
    st = load_style()
    g = st.gems("gems-cutout")
    pal = g.palette("warm-ochre")
    d = tmp_path_factory.mktemp("p")
    raw = png_bytes_to_file(FakeGemsGen(pal, g.key_color).generate(GenRequest("m", rig_prompt("x", "humanoid", g, pal), (), "1:1", "1K")), d / "rig.raw.png")
    with Image.open(raw) as im:
        keying.key_color(im, g.keying).save(d / "rig.png")
    (mx, my), mw = STUB_MOUTH["humanoid"]
    meta = {"keypoints": {k: list(v) for k, v in STUB_KEYPOINTS["humanoid"].items()}, "mouth_center": [mx, my], "mouth_width": mw}
    return rig.build_puppet(d / "rig.png", meta, "humanoid", load_rig().bodies["humanoid"], 6, False, raw_sha1="abc")


def mouths():
    out = {}
    for k in "ABCDEF":
        m = Image.new("RGBA", (40, 20), (0, 0, 0, 0))
        m.paste((255, 0, 0, 255), (4, 4, 36, 16))
        out[k] = m
    return out


def frame(t=0.0, angles=None, x=324.0, y=700.0, scale=0.4, viseme=None):
    return motion.Frame(t, angles or {}, x, y, scale, 1.0, viseme)


def test_sequence_box_is_even_inside_canvas_and_covers_motion(puppet):
    frs = [frame(x=100.0), frame(x=500.0)]
    bx, by, bw, bh = puppet_render.sequence_box(puppet, frs, CANVAS)
    assert bx % 2 == 0 and by % 2 == 0 and bw % 2 == 0 and bh % 2 == 0
    assert 0 <= bx and bx + bw <= CANVAS[0] and 0 <= by and by + bh <= CANVAS[1]
    assert bw > 400  # covers the whole walk 100 → 500


def test_render_frame_draws_body_and_mouth_moves_with_head(puppet):
    box = puppet_render.sequence_box(puppet, [frame()], CANVAS)
    img = puppet_render.render_frame(puppet, frame(), {}, box)
    assert img.size == (box[2], box[3]) and np.asarray(img)[..., 3].max() == 255
    a = puppet_render.render_frame(puppet, frame(viseme="C"), mouths(), box)
    b = puppet_render.render_frame(puppet, frame(viseme="C", angles={"head": 40}), mouths(), box)
    ra, rb = (np.asarray(im)[..., :3] for im in (a, b))
    red_a = np.argwhere((ra[..., 0] > 200) & (ra[..., 1] < 50))
    red_b = np.argwhere((rb[..., 0] > 200) & (rb[..., 1] < 50))
    assert len(red_a) > 50 and len(red_b) > 50
    assert np.linalg.norm(red_a.mean(axis=0) - red_b.mean(axis=0)) > 5  # the mouth moved with the head
    # closed mouth (None) → no red
    c = puppet_render.render_frame(puppet, frame(viseme=None), mouths(), box)
    rc = np.asarray(c)[..., :3]
    assert not ((rc[..., 0] > 200) & (rc[..., 1] < 50)).any()


def test_subpixel_motion_changes_pixels_smoothly(puppet):
    box = puppet_render.sequence_box(puppet, [frame(x=300.0), frame(x=301.0)], CANVAS)
    a = np.asarray(puppet_render.render_frame(puppet, frame(x=300.0), {}, box)).astype(int)
    b = np.asarray(puppet_render.render_frame(puppet, frame(x=300.4), {}, box)).astype(int)
    diff = np.abs(a - b)[..., 3]
    assert 0 < diff.max() < 255  # there is a change but only at soft edges (no whole-pixel jump)


def test_render_char_writes_sequence_and_caches(puppet, tmp_path):
    frs = [frame(t=i / 12, x=300.0 + i) for i in range(6)]
    key = puppet_render.sequence_key(puppet, frs, CANVAS)
    info = puppet_render.render_char(puppet, frs, mouths(), CANVAS, tmp_path / "seq", 12, 1.2, key)
    assert info.frames == 6 and info.fps == 12 and info.pattern.endswith("%04d.png") and info.parallax == 1.2
    assert (tmp_path / "seq" / "0001.png").exists() and (tmp_path / "seq" / "0006.png").exists()
    meta = json.loads((tmp_path / "seq" / "meta.json").read_text(encoding="utf-8"))
    assert meta["key"] == key and (meta["x"], meta["y"], meta["w"], meta["h"]) == (info.x, info.y, info.w, info.h)
    m1 = (tmp_path / "seq" / "0003.png").stat().st_mtime_ns
    info2 = puppet_render.render_char(puppet, frs, mouths(), CANVAS, tmp_path / "seq", 12, 1.2, key)
    assert info2 == info and (tmp_path / "seq" / "0003.png").stat().st_mtime_ns == m1  # cache-hit
    (tmp_path / "seq" / "0006.png").unlink()  # missing file → redraw
    puppet_render.render_char(puppet, frs, mouths(), CANVAS, tmp_path / "seq", 12, 1.2, key)
    assert (tmp_path / "seq" / "0006.png").exists()
    assert puppet_render.sequence_key(puppet, frs[:5], CANVAS) != key
```

- [ ] **Step 2: Run** → FAIL (import).

- [ ] **Step 3: Write `storyforge/animate/puppet_render.py`**

```python
"""Draws the RGBA PNG sequence for ONE character in ONE scene (spec 2026-09-22-rig-cutout §3.4).

Each frame: FK (rig.fk) → per-part affine with `Image.transform(AFFINE, BICUBIC)` in real coordinates
(sub-pixel — no more stair-stepping from the ffmpeg overlay) → composited by z onto a transparent box. The mouth is a child of the
head bone: the viseme sprite sits at `mouth_center`, scaled by `mouth_width`, and follows the head when it nods/tilts.
The box is fixed for the whole sequence = union of every frame's bbox (computed with FK, without drawing) + margin, even, clipped to the canvas.
Cache: `meta.json["key"]` = sha1(raw_sha1, flip, canvas, frames) — a changed rig or script means a redraw.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from storyforge.animate.layout import even
from storyforge.animate.motion import Frame
from storyforge.animate.rig import Puppet, fk, translate
from storyforge.produce.gems_assets import MouthSet

MOUTH_TAG = "__mouth__"


@dataclass(frozen=True)
class SeqInfo:
    char: str
    pattern: str
    fps: int
    frames: int
    x: int
    y: int
    w: int
    h: int
    parallax: float


def world_matrix(puppet: Puppet, frame: Frame) -> np.ndarray:
    px, py = puppet.root_pivot
    return translate(frame.x, frame.y) @ np.diag([frame.scale, frame.scale, 1.0]) @ translate(-px, -py)


def _corners(m: np.ndarray, w: int, h: int) -> np.ndarray:
    pts = np.array([[0, 0, 1], [w, 0, 1], [0, h, 1], [w, h, 1]], dtype=float).T
    return (m @ pts)[:2].T


def frame_bbox(puppet: Puppet, frame: Frame) -> tuple[float, float, float, float]:
    g = world_matrix(puppet, frame)
    t = fk(puppet, frame.angles, frame.torso_sy)
    pts = np.concatenate([_corners(g @ t[n] @ translate(*p.origin), p.image.width, p.image.height) for n, p in puppet.parts.items()])
    return float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max())


def sequence_box(puppet: Puppet, frames: list[Frame], canvas: tuple[int, int], margin: int = 8) -> tuple[int, int, int, int]:
    bb = np.array([frame_bbox(puppet, f) for f in frames])
    x0, y0 = int(np.floor(bb[:, 0].min())) - margin, int(np.floor(bb[:, 1].min())) - margin
    x1, y1 = int(np.ceil(bb[:, 2].max())) + margin, int(np.ceil(bb[:, 3].max())) + margin
    x0, y0 = max(0, x0 // 2 * 2), max(0, y0 // 2 * 2)
    x1, y1 = min(canvas[0], x1), min(canvas[1], y1)
    return x0, y0, even(max(2, x1 - x0)), even(max(2, y1 - y0))


def _paste_affine(dst: Image.Image, src: Image.Image, m: np.ndarray) -> None:
    """m: source px → box px. Only transforms the region of the box the source reaches (many times faster than the whole box)."""
    c = _corners(m, src.width, src.height)
    ox, oy = max(0, int(np.floor(c[:, 0].min()))), max(0, int(np.floor(c[:, 1].min())))
    ex, ey = min(dst.width, int(np.ceil(c[:, 0].max()))), min(dst.height, int(np.ceil(c[:, 1].max())))
    if ex <= ox or ey <= oy:
        return
    inv = np.linalg.inv(m)
    a, b, cc = inv[0]
    d, e, f = inv[1]
    data = (a, b, cc + a * ox + b * oy, d, e, f + d * ox + e * oy)
    sub = src.transform((ex - ox, ey - oy), Image.Transform.AFFINE, data, resample=Image.Resampling.BICUBIC)
    dst.alpha_composite(sub, (ox, oy))


def render_frame(puppet: Puppet, frame: Frame, mouths: dict[str, Image.Image], box: tuple[int, int, int, int]) -> Image.Image:
    bx, by, bw, bh = box
    g = translate(-bx, -by) @ world_matrix(puppet, frame)
    t = fk(puppet, frame.angles, frame.torso_sy)
    img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    order: list[tuple[int, int, str]] = [(p.z, 0, n) for n, p in puppet.parts.items()]
    if frame.viseme and frame.viseme in mouths:
        order.append((puppet.parts[puppet.head].z, 1, MOUTH_TAG))
    for _, _, name in sorted(order):
        if name == MOUTH_TAG:
            m = mouths[frame.viseme]
            s = puppet.mouth_width_rig / m.width
            cx, cy = puppet.mouth_center
            _paste_affine(img, m, g @ t[puppet.head] @ translate(cx - m.width * s / 2, cy - m.height * s / 2) @ np.diag([s, s, 1.0]))
        else:
            p = puppet.parts[name]
            _paste_affine(img, p.image, g @ t[name] @ translate(*p.origin))
    return img


def sequence_key(puppet: Puppet, frames: list[Frame], canvas: tuple[int, int]) -> str:
    h = hashlib.sha1()
    h.update(f"{puppet.raw_sha1}|{puppet.flipped}|{canvas}|".encode())
    for f in frames:
        h.update(json.dumps([round(f.t, 3), {k: round(v, 2) for k, v in sorted(f.angles.items())}, round(f.x, 2), round(f.y, 2), round(f.scale, 4), round(f.torso_sy, 4), f.viseme]).encode())
    return h.hexdigest()[:16]


def load_mouths(mset: MouthSet, flip: bool) -> dict[str, Image.Image]:
    out: dict[str, Image.Image] = {}
    for k, p in mset.cells.items():
        with Image.open(p) as im:
            m = im.convert("RGBA")
        out[k] = m.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if flip else m
    return out


def render_char(
    puppet: Puppet, frames: list[Frame], mouths: dict[str, Image.Image], canvas: tuple[int, int],
    out_dir: Path, fps: int, parallax: float, key: str,
) -> SeqInfo:
    meta_path = out_dir / "meta.json"
    pattern = str(out_dir / "%04d.png")
    if meta_path.exists():
        try:
            m = json.loads(meta_path.read_text(encoding="utf-8"))
        except ValueError:
            m = {}
        if m.get("key") == key and all((out_dir / f"{i + 1:04d}.png").exists() for i in range(len(frames))):
            return SeqInfo(m["char"], pattern, m["fps"], m["frames"], m["x"], m["y"], m["w"], m["h"], m["parallax"])
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_path.unlink(missing_ok=True)  # I1: never leave new meta with old frames if it dies halfway
    box = sequence_box(puppet, frames, canvas)
    for i, f in enumerate(frames):
        render_frame(puppet, f, mouths, box).save(out_dir / f"{i + 1:04d}.png", "PNG", compress_level=1)
    info = SeqInfo(out_dir.name, pattern, fps, len(frames), box[0], box[1], box[2], box[3], parallax)  # char = directory name puppets/<idx>/<char>
    meta_path.write_text(json.dumps({**asdict(info), "key": key}, ensure_ascii=False, indent=2), encoding="utf-8")
    return info
```

- [ ] **Step 4: Run** `pytest tests/test_puppet_render.py -v` → PASS (4). Time it: with `python -c`, rendering 60 frames of 1 character on a 1296×2304 canvas must take < 10 s; if slower, `compress_level` is already at 1 — report the measurement.

- [ ] **Step 5: Commit**

```bash
git add storyforge/animate/puppet_render.py tests/test_puppet_render.py
git commit -F <file>   # "puppet_render: sub-pixel RGBA PNG sequence, mouth as child of the head, fixed box, cached by key"
```

---

### Task 11: `compose.py` overlays PNG sequences; `presets.py` is camera only; remove `MotionsCfg`

**Files:**
- Modify: `storyforge/animate/compose.py`
- Modify: `storyforge/animate/presets.py` (delete `windows_expr`, `_ease_*`, `_clamp01`, `char_xy`, `char_rotate`, `default_motion`; keep `_f`, `_zoom_on`, `_pan_x`, `camera_quad`, `camera_pan_offset_t`, `default_camera`)
- Modify: `storyforge/core/config.py` (delete `IdleCfg…MotionsCfg`, the `motions` field of `AnimateConfig`), `config/animate.yaml` (delete the `motions` block)
- Modify: `storyforge/animate/lipsync.py` if it imports `presets.windows_expr` (check with `grep`)
- Test: `tests/test_animate_presets.py` (cut down to the camera), `tests/test_compose.py` (rewrite), `tests/test_produce_pure.py` (drop the `a.motions…` asserts)

**Interfaces:**
- Produces: `compose.Layer(char, seq_pattern: str, seq_fps: int, x: int, y: int, parallax: float)`; `compose.SceneJob(idx, out_path, vlen, fps, output, canvas, bg_path, bg_color, layers, quad, crf)` (field names unchanged); `compose.build_scene_job(k, scene, plan, span, timeline, seqs: dict[str, SeqInfo], bgs, style, gems, acfg, out_dir) -> SceneJob`; `compose.scene_filter(job) -> (inputs, graph)`; `compose_scene`, `compose_all`, `extract_frame` unchanged. Delete `prepare_sprite`, `_windows_for`, `_line_starts`.

- [ ] **Step 1: Failing test** — replace `tests/test_compose.py`:

```python
"""compose: job from character PNG sequences, pure filter_complex (no mouth/rotate/enable); small e2e running real ffmpeg."""

import os
from pathlib import Path

import pytest
from PIL import Image

from storyforge.animate import compose
from storyforge.animate.puppet_render import SeqInfo
from storyforge.core import media
from storyforge.core.config import load_animate, load_style
from storyforge.core.media import probe_video
from storyforge.ingest.script_parser import load_script
from storyforge.produce import assemble
from storyforge.produce.gems_assets import Background
from storyforge.produce.timeline import Cue, SceneSpan, Timeline

ROOT = Path(__file__).resolve().parents[1]
ACFG = load_animate()


@pytest.fixture
def world(tmp_path):
    style = load_style()
    gems = style.gems("gems-cutout")
    script = load_script(ROOT / "tests" / "fixtures" / "gems-script.json")
    st = style.for_format("vertical").model_copy(update={"render": style.for_format("vertical").render.model_copy(update={"fps": 10})})
    bgs = []
    for sc in script.scenes:
        p = tmp_path / f"bg_{sc.idx:02d}.png"
        Image.new("RGB", (108, 192), (200, 150, 80)).save(p)
        bgs.append(Background(sc.idx, p, "p", 1, 0))
    cues = [Cue(1, 0, "a.", 0.5, 1.5), Cue(2, 0, "c.", 3.65, 4.65), Cue(2, 1, "d?", 5.1, 6.1, "soi"), Cue(3, 0, "g.", 9.7, 11.7, "ba")]
    tl = Timeline(cues=cues, scenes=[SceneSpan(1, 0, 3.25), SceneSpan(2, 3.25, 9.3), SceneSpan(3, 9.3, 12.7)], total_s=12.7)
    plans = assemble.plan_scenes(tl, st)

    def seqs_for(k):
        out = {}
        for ch in script.scenes[k].chars:
            d = tmp_path / "puppets" / f"{k + 1:02d}" / ch.id
            d.mkdir(parents=True, exist_ok=True)
            n = int(plans[k].video_len_s * 12) + 1
            for i in range(n):
                im = Image.new("RGBA", (40, 80), (0, 0, 0, 0))
                im.paste((120, 80, 40, 255), (5 + i % 3, 5, 35, 75))
                im.save(d / f"{i + 1:04d}.png")
            out[ch.id] = SeqInfo(ch.id, str(d / "%04d.png"), 12, n, 30 + 10 * len(out), 100, 40, 80, 1.2 if ch.depth == "near" else 1.0)
        return out

    return {"script": script, "style": st, "gems": gems, "bgs": bgs, "tl": tl, "plans": plans, "tmp": tmp_path, "seqs_for": seqs_for}


def _job(w, k):
    sc = w["script"].scenes[k]
    return compose.build_scene_job(k, sc, w["plans"][k], w["tl"].scenes[k], w["tl"], w["seqs_for"](k), w["bgs"], w["style"], w["gems"], ACFG, w["tmp"] / "scenes")


def test_job_geometry_and_layers(world):
    j = _job(world, 1)
    assert j.canvas == (1296, 2304) and j.output == (1080, 1920) and j.fps == 10 and len(j.layers) == 2
    assert [l.char for l in j.layers] == ["co-be", "soi"] and j.layers[1].parallax == 1.2 and j.layers[0].seq_fps == 12
    assert j.vlen == pytest.approx(world["plans"][1].video_len_s)


def test_scene_filter_shape_has_no_mouth_or_rotate(world):
    inputs, graph = compose.scene_filter(_job(world, 1))
    assert inputs.count("-i") == 4  # canvas + background + 2 sequences
    assert "-framerate" in inputs and "12" in inputs and "%04d.png" in " ".join(inputs)
    assert graph.count("overlay=") == 3 and "perspective=" in graph and "[vout]" in graph
    assert "enable=" not in graph and "rotate=" not in graph
    assert "overlay=x='30':y='100'" in graph  # numeric position, no expression


def test_pan_adds_parallax_term(world):
    sc = world["script"].scenes[1].model_copy(update={"camera": "pan_left"})
    j = compose.build_scene_job(1, sc, world["plans"][1], world["tl"].scenes[1], world["tl"], world["seqs_for"](1), world["bgs"], world["style"], world["gems"], ACFG, world["tmp"] / "s")
    _, graph = compose.scene_filter(j)
    assert "eval=frame" in graph and "0.200*" in graph  # near: −(1.2−1)·offset(t)


def test_filter_script_flag_follows_ffmpeg_major(monkeypatch):
    p = Path("x.txt")
    monkeypatch.setattr(media, "ffmpeg_major", lambda: 7)
    assert media.filter_script_args(p) == ["-/filter_complex", str(p)]
    monkeypatch.setattr(media, "ffmpeg_major", lambda: 6)
    assert media.filter_script_args(p) == ["-filter_complex_script", str(p)]


def test_camera_default_alternates_and_exit(world):
    assert compose.presets.default_camera(0) == "push_in" and compose.presets.default_camera(1) == "pull_out"


@pytest.mark.skipif(not media.have_ffmpeg(), reason="needs ffmpeg")
def test_compose_scene_renders_correct_length(world):
    j = _job(world, 1)
    out = compose.compose_scene(j, world["tmp"] / "logs")
    info = probe_video(out)
    assert abs(info["duration"] - j.vlen) < 0.15 and info["width"] == 1080 and info["height"] == 1920


def test_compose_all_keeps_order_and_propagates_errors(world, monkeypatch):
    jobs = [_job(world, k) for k in range(3)]
    calls = []

    def fake(job, log_dir):
        calls.append(job.idx)
        if job.idx == 2:
            raise RuntimeError("boom")
        return job.out_path

    monkeypatch.setattr(compose, "compose_scene", fake)
    with pytest.raises(RuntimeError):
        compose.compose_all(jobs, 2, world["tmp"] / "logs")
    assert 2 in calls
    monkeypatch.setattr(compose, "compose_scene", lambda job, log_dir: job.out_path)
    assert [p.name for p in compose.compose_all(jobs, 2, world["tmp"] / "logs")] == ["01.mp4", "02.mp4", "03.mp4"]
```

(Keep `test_ffmpeg_major_parses_real_binary_and_rejects_git_builds` from the old file if it does not touch pose. `media.have_ffmpeg` — check the real function name in `core/media.py`; reuse whatever the old file used.)

`tests/test_animate_presets.py`: keep `test_camera_quad_keys_and_balance`, `test_hold_is_centered_window`, change `test_defaults` to only `default_camera`; delete the motion part.

- [ ] **Step 2: Run** → FAIL.

- [ ] **Step 3: Rewrite `compose.py`** (docstring + `Layer` + `build_scene_job` + `scene_filter`; `compose_scene`, `compose_all`, `extract_frame`, `_palette_bg`, `_q` unchanged):

```python
"""Assembles ONE gems-cutout scene with one `filter_complex` (D-035; rig spec §5.2).

Graph: colour canvas (lavfi) → background covering the canvas → overlay of each character's RGBA PNG SEQUENCE (puppet_render has already drawn
limbs, mouth and position at rig.fps; ffmpeg holds frames up to render.fps — "on twos") at fixed coordinates
(plus a parallax term in t when the camera pans) → perspective camera (D-028) → scale to the frame → yuv420p.
No more mouth overlay, rotate or enable: the filter chain is short (≈ 6 + one line per character). The graph is still written to
a file and read with the flag that depends on the ffmpeg version (`media.filter_script_args`).

Local time: the video of scene k is `ScenePlan.video_len_s` long; the PNG sequence has ceil(vlen × rig.fps) frames,
`-t vlen` cuts the excess; overlay `eof_action=repeat` holds the last frame if the sequence is a few ms short.
"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from storyforge.animate import layout, presets
from storyforge.animate.puppet_render import SeqInfo
from storyforge.core.config import AnimateConfig, GemsStyleCfg, StyleConfig
from storyforge.core.media import filter_script_args, run_ffmpeg
from storyforge.ingest.script_parser import Scene
from storyforge.produce.assemble import ScenePlan
from storyforge.produce.gems_assets import Background
from storyforge.produce.timeline import SceneSpan, Timeline

log = logging.getLogger(__name__)


@dataclass
class Layer:
    char: str
    seq_pattern: str  # …/%04d.png
    seq_fps: int
    x: int  # top-left corner of the box on the canvas
    y: int
    parallax: float


@dataclass
class SceneJob:
    idx: int
    out_path: Path
    vlen: float
    fps: int
    output: tuple[int, int]
    canvas: tuple[int, int]
    bg_path: Path
    bg_color: str  # hex without '#'
    layers: list[Layer]
    quad: dict[str, str]
    pan_offset_t: str  # X(t) − Xc while panning, "0" otherwise
    crf: int


def build_scene_job(
    k: int, scene: Scene, plan: ScenePlan, span: SceneSpan, timeline: Timeline, seqs: dict[str, SeqInfo],
    bgs: list[Background], style: StyleConfig, gems: GemsStyleCfg, acfg: AnimateConfig, out_dir: Path,
) -> SceneJob:
    output = tuple(style.render.output)
    canvas = layout.canvas_size(output, acfg.canvas_scale)
    bg = next(b for b in bgs if b.idx == scene.idx)
    camera = scene.camera or presets.default_camera(k)
    layers = [Layer(ch.id, seqs[ch.id].pattern, seqs[ch.id].fps, seqs[ch.id].x, seqs[ch.id].y, seqs[ch.id].parallax) for ch in scene.chars]
    quad = presets.camera_quad(camera, plan.frames, output, canvas, acfg.camera)
    off = presets.camera_pan_offset_t(camera, plan.video_len_s, output, canvas, acfg.camera)
    out_dir.mkdir(parents=True, exist_ok=True)
    return SceneJob(
        idx=scene.idx, out_path=out_dir / f"{scene.idx:02d}.mp4", vlen=plan.video_len_s, fps=style.render.fps, output=output,
        canvas=canvas, bg_path=bg.path, bg_color=_palette_bg(gems), layers=layers, quad=quad, pan_offset_t=off, crf=acfg.crf,
    )


def scene_filter(job: SceneJob) -> tuple[list[str], str]:
    """(-i args in order, filter_complex). Input 0 = colour canvas, 1 = background, 2.. = PNG sequence of each character."""
    cw, ch = job.canvas
    w, h = job.output
    inputs: list[str] = ["-f", "lavfi", "-i", f"color=c=0x{job.bg_color}:s={cw}x{ch}:r={job.fps}:d={job.vlen:.3f}"]
    inputs += ["-loop", "1", "-framerate", str(job.fps), "-t", f"{job.vlen:.3f}", "-i", str(job.bg_path)]
    parts: list[str] = [
        "[0:v]format=rgba[base]",
        f"[1:v]scale={cw}:{ch}:force_original_aspect_ratio=increase:flags=lanczos,crop={cw}:{ch},format=rgba[bg]",
        "[base][bg]overlay=0:0:format=auto[l0]",
    ]
    cur = "[l0]"
    for i, layer in enumerate(job.layers, start=1):
        inputs += ["-framerate", str(layer.seq_fps), "-start_number", "1", "-i", layer.seq_pattern]
        parts.append(f"[{i + 1}:v]format=rgba[s{i}]")
        x = f"{layer.x}"
        opts = ""
        if job.pan_offset_t != "0" and layer.parallax != 1.0:
            x = f"{layer.x}-{layer.parallax - 1:.3f}*{job.pan_offset_t}"
            opts = ":eval=frame"
        parts.append(f"{cur}[s{i}]overlay=x={_q(x)}:y={_q(str(layer.y))}{opts}:eof_action=repeat:format=auto[l{i}]")
        cur = f"[l{i}]"
    q = job.quad
    parts.append(
        f"{cur}format=yuv444p,perspective=x0={_q(q['x0'])}:y0={_q(q['y0'])}:x1={_q(q['x1'])}:y1={_q(q['y1'])}"
        f":x2={_q(q['x2'])}:y2={_q(q['y2'])}:x3={_q(q['x3'])}:y3={_q(q['y3'])}:interpolation=cubic:eval=frame,"
        f"scale={w}:{h}:flags=lanczos,setsar=1,format=yuv420p[vout]"
    )
    return inputs, ";\n".join(parts)
```

`compose_scene`, `compose_all`, `extract_frame`, `_palette_bg`, `_q` are copied verbatim from the old file. Delete the imports `math`, `Image`, `field`, `hflip_anchor`, `even`, `MouthCue`, `vocab`, `SentenceClip`, `MouthSet`, `PoseAsset`.

- [ ] **Step 4: `presets.py`** — delete the character functions and the `MotionsCfg` import; update the docstring ("Camera for gems-cutout; character motion is in motion.py/puppet_render.py"). `config.py`: delete `IdleCfg`, `BobCfg`, `EaseCfg`, `LeanCfg`, `ShakeCfg`, `HopCfg`, `MotionsCfg` and the `motions` field; delete the `motions` block from `animate.yaml` (comment pointing to `rig.yaml: layers`). `lipsync.py`: nothing to do unless it uses `presets.windows_expr` (check `grep -n presets storyforge/animate/lipsync.py`); the `stub` cue is unchanged.

- [ ] **Step 5: Run** `pytest tests/test_compose.py tests/test_animate_presets.py tests/test_produce_pure.py tests/test_lipsync.py -q` → green (e2e skips without ffmpeg; run it for real at least once with ffmpeg on PATH — record the result). `ruff check storyforge/`.

- [ ] **Step 6: Commit**

```bash
git add storyforge/animate/compose.py storyforge/animate/presets.py storyforge/core/config.py config/animate.yaml tests/test_compose.py tests/test_animate_presets.py tests/test_produce_pure.py
git commit -F <file>   # "compose: overlay character PNG sequences, drop mouth/rotate/enable; presets camera only; remove MotionsCfg"
```

---
### Task 12: Wire the pipeline — rigs → ground → plan → render → compose; e2e stub

**Files:**
- Modify: `storyforge/animate/puppet_render.py` (add `PuppetCache`, `render_scene`)
- Modify: `storyforge/produce/pipeline.py` (gems block in the format loop after G1; lang/format loop)
- Modify: `tests/fixtures/gems-script.json` (`soi` → `"body": "quadruped"`; scene 2 adds `actions` for `co-be`)
- Test: `tests/test_render_e2e.py::test_stub_render_gems_cutout_builds_assets_and_video` (update asserts), `tests/test_render_e2e.py::test_gated_gems_render_runs_both_g1_tiers` (assert rig instead of pose, if present)

**Interfaces:**
- Produces: `PuppetCache(rigs: dict[str, RigAsset], rcfg: RigConfig)` with `.get(char: str, flip: bool) -> Puppet` (thread-safe, cached by `(char, flip)`); `render_scene(k, scene, plan, span, timeline, clips, mouth_cues, script, rigs, mouths, ground: Ground, style, acfg, rcfg, cache: PuppetCache, out_dir: Path) -> dict[str, SeqInfo]`; `render_all(tasks: list[Callable[[], dict[str, SeqInfo]]], workers) -> list[dict[str, SeqInfo]]`.
- Pipeline writes: `render_log["ground_fallback"] = [idx…]`, `gems_assets.json["rigs"]`, `gems_assets.json["ground"][fmt] = {idx: {...}}`.

- [ ] **Step 1: Failing test** — edit `test_stub_render_gems_cutout_builds_assets_and_video`:

```python
    assert Image.open(a / "chars" / "co-be-quang-khan-do" / "co-be" / "rig.png").mode == "RGBA"
    rj = json.loads((a / "chars" / "co-be-quang-khan-do" / "soi" / "rig.json").read_text(encoding="utf-8"))
    assert rj["body"] == "quadruped" and "front_near_foot" in rj["keypoints"] and rj["mouth_width"] > 0
    assert all((a / "chars" / "co-be-quang-khan-do" / "soi" / f"mouth_{k}.png").exists() for k in "ABCDEF")
    gj = json.loads((a / "scenes" / "co-be-quang-khan-do-97" / "vertical" / "bg_01.ground.json").read_text(encoding="utf-8"))
    assert gj["horizon_y"] == pytest.approx(0.45) and gj["bg_sha1"]
```

replace the two `standing.png`/`standing.json` assert lines; and after the `scenes_dir` part:

```python
    pup = wl / "vertical" / "puppets" / "02"
    assert sorted(p.name for p in pup.iterdir()) == ["co-be", "soi"]
    meta = json.loads((pup / "soi" / "meta.json").read_text(encoding="utf-8"))
    assert meta["fps"] == 12 and meta["frames"] >= 12 and (pup / "soi" / f"{meta['frames']:04d}.png").exists()
    with Image.open(pup / "soi" / "0001.png") as im:
        assert im.mode == "RGBA" and im.size == (meta["w"], meta["h"])
    ftxt = (wl / "vertical" / "logs" / "scene-02.filter.txt").read_text(encoding="utf-8")
    assert ftxt.count("overlay=") == 3 and "enable=" not in ftxt
    rl = json.loads((wl / "vertical" / "render_log.json").read_text(encoding="utf-8"))
    assert rl["ground_fallback"] == []
```

(drop the old assert `count("overlay=") >= 3`). In `tests/fixtures/gems-script.json`: `"soi": {…, "body": "quadruped"}`; scene 2 `co-be`: `{"id": "co-be", "pose": "standing", "pos": "left", "actions": [{"at": "line:2", "do": "pointing"}]}`.

- [ ] **Step 2: Run** `pytest tests/test_render_e2e.py -k gems -q` → FAIL.

- [ ] **Step 3: `puppet_render.py`** — append at end of file:

```python
# ---------------------------------------------------------------- scene: from RigAsset/timeline to PNG sequences


class PuppetCache:
    """A puppet is built once per (character, flip) for the whole process; safe when scenes render in parallel."""

    def __init__(self, rigs: dict[str, RigAsset], rcfg: RigConfig):
        self.rigs = rigs
        self.rcfg = rcfg
        self._lock = threading.Lock()
        self._cache: dict[tuple[str, bool], Puppet] = {}

    def get(self, char: str, flip: bool) -> Puppet:
        with self._lock:
            key = (char, flip)
            if key not in self._cache:
                r = self.rigs[char]
                self._cache[key] = build_puppet(r.path, r.meta(), r.body, self.rcfg.bodies[r.body], self.rcfg.joint_overlap_px, flip, r.raw_sha1)
            return self._cache[key]


def render_scene(
    k: int, scene: Scene, plan: ScenePlan, span: SceneSpan, timeline: Timeline, clips: list[SentenceClip], mouth_cues: list[MouthCue],
    script: Script, rigs: dict[str, RigAsset], mouths: dict[str, MouthSet], ground: Ground, style: StyleConfig, acfg: AnimateConfig,
    rcfg: RigConfig, cache: PuppetCache, out_dir: Path,
) -> dict[str, SeqInfo]:
    """Plan frames + draw sequences for every character of scene k → `out_dir/<char>/%04d.png`."""
    fmt, output = style.render.format, tuple(style.render.output)
    canvas = layout.canvas_size(output, acfg.canvas_scale)
    specs, _ = scene_specs(k, scene, plan, span, timeline, clips, mouth_cues, script, acfg, style)
    by_id = {c.id: c for c in scene.chars}
    out: dict[str, SeqInfo] = {}
    for spec in specs:
        ch = by_id[spec.char]
        puppet = cache.get(spec.char, spec.facing_left)
        gfn = layout.ground_fn(ch, fmt, output, acfg, ground)
        frames = plan_char(spec, rcfg.bodies[spec.body], rcfg, (puppet.height_rig, puppet.feet_dy_rig), gfn, canvas[0])
        key = sequence_key(puppet, frames, canvas)
        out[spec.char] = render_char(puppet, frames, load_mouths(mouths[spec.char], spec.facing_left), canvas, out_dir / spec.char, rcfg.fps, acfg.parallax[ch.depth], key)
    return out


def render_all(tasks: list[Callable[[], dict[str, SeqInfo]]], workers: int) -> list[dict[str, SeqInfo]]:
    """Run scenes in parallel, keep order, errors propagate."""
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        return [f.result() for f in [ex.submit(t) for t in tasks]]
```

Also import: `threading`, `ThreadPoolExecutor`, `Callable`, `Scene`, `Script`, `ScenePlan`, `SceneSpan`, `Timeline`, `SentenceClip`, `MouthCue`, `RigAsset`, `Ground`, `StyleConfig`, `AnimateConfig`, `RigConfig`, `layout`, `plan_char`, `scene_specs`, `build_puppet`. (Check for import cycles: `puppet_render` → `motion` → `layout` → `ground` → `gems_assets`; `compose` → `puppet_render`. `gems_assets` does NOT import animate other than `asset_check`/`keying` — fine.)

- [ ] **Step 4: `pipeline.py`**

Once `gems_bgs[fmt]` exists (both the G1 branch and the `else`), in the `for fmt in formats:` loop add:

```python
            grounds[fmt] = ground.build_grounds(gems_bgs[fmt], vision, scenes_root, script.story_id, fmt)
            fb = sorted(i for i, g in grounds[fmt].items() if g.fallback)
            if fb:
                log.warning("ground (%s): scenes %s use the fixed grid (vision error/bad geometry)", fmt, fb)
            ground_fallback[fmt] = fb
```

(declare `grounds: dict[str, dict[int, ground.Ground]] = {}` and `ground_fallback: dict[str, list[int]] = {}` next to `gems_bgs`; import `from storyforge.animate import asset_check, compose, ground, lipsync, puppet_render` and `from storyforge.core.config import load_rig`). `gems_assets.json` gains `"ground": {fmt: {str(i): g.to_dict() | {"fallback": g.fallback} for i, g in gs.items()} for fmt, gs in grounds.items()}`.

Before the lang loop: `rcfg = load_rig()` and `puppets = puppet_render.PuppetCache(rigs, rcfg)` (only when `gems is not None`).

In the lang/format loop, replace the `jobs = [compose.build_scene_job(...)]` block with:

```python
                plans = assemble.plan_scenes(timeline, style)
                tasks = [
                    functools.partial(
                        puppet_render.render_scene, k, sc, plans[k], timeline.scenes[k], timeline, clips, mcues, script, rigs, mouths,
                        grounds[fmt][sc.idx], style, acfg, rcfg, puppets, wf / "puppets" / f"{sc.idx:02d}",
                    )
                    for k, sc in enumerate(script.scenes)
                ]
                seqs = puppet_render.render_all(tasks, workers)
                log.info("[%s/%s] drawing puppets for %d scenes at %d fps", lang, fmt, len(seqs), rcfg.fps)
                jobs = [
                    compose.build_scene_job(k, sc, plans[k], timeline.scenes[k], timeline, seqs[k], gems_bgs[fmt], style, gems, acfg, wf / "scenes")
                    for k, sc in enumerate(script.scenes)
                ]
```

Where `render_log.json` is written for gems (look for `"scene_videos"`), add `"ground_fallback": ground_fallback.get(fmt, [])` and `"rig_fps": rcfg.fps`.

- [ ] **Step 5: Run** `pytest tests/test_render_e2e.py -q` (with ffmpeg on PATH — a real run of at least `-k gems` is mandatory), then the whole `pytest tests/ -q` → green (apart from the `test_measure_assets` skip). Quick look: `python scripts/render_one.py tests/fixtures/gems-script.json --stub-images --stub-voice --skip-gates --out out/renders/gems-test/rig-vi.mp4 --work-dir out/renders/gems-test/rig-work`, extract a frame from the middle of scene 2 (`ffmpeg -ss 3 -i …/scenes/02.mp4 -frames:v 1 f.png`) and open it: two stick figures with limbs, the four-legged `soi` on the right mirrored to face left.

- [ ] **Step 6: Commit**

```bash
git add storyforge/animate/puppet_render.py storyforge/produce/pipeline.py tests/fixtures/gems-script.json tests/test_render_e2e.py
git commit -F <file>   # "gems pipeline: rigs → ground → plan/render puppets in parallel → compose PNG sequences; e2e stub"
```

---

### Task 13: `measure_assets.py` measures rigs; docs (D-037, D-038, 07-MOTION, old specs, CLAUDE.md); examples

**Files:**
- Modify: `scripts/measure_assets.py:60-100` (pose block → rig), `tests/test_measure_assets.py` (remove the skip, assert by rig)
- Modify: `docs/DECISIONS.md` (add D-037, D-038 at end of file), `docs/07-MOTION.md` (section "The deterministic animation path"), `docs/superpowers/specs/2026-09-21-gems-cutout-animation-design.md` (note at the top of §4, §5), `CLAUDE.md` (pitfalls + commands)
- Modify: `examples/co-be-quang-khan-do-gems.json` (`soi` `body: quadruped`; the lying-wolf scene keeps `lying`; add 1–2 `actions`)

- [ ] **Step 1: `measure_assets.py`** — replace the `for pose, raw in _pose_raws(cdir):` block with:

```python
        raw, rgba, meta = cdir / "rig.raw.png", cdir / "rig.png", cdir / "rig.json"
        if raw.exists():
            if not (rgba.exists() and meta.exists()):
                rep["rigs"].append({"char": cdir.name, "ok": False, "reasons": ["rig.png/rig.json missing — run --rekey or render again"]})
            else:
                m = json.loads(meta.read_text(encoding="utf-8"))
                body = load_rig().bodies[m["body"]]
                kps = {k: tuple(v) for k, v in m["keypoints"].items()}
                reasons = asset_check.check_rig(raw, rgba, kps, body, a)
                with Image.open(rgba) as im:
                    st = alpha_stats(im.convert("RGBA"), a.pose_edge_margin_px)
                n = count_dominant_colors(raw, a.pose_quantize_colors, merge_distance=a.pose_merge_distance)
                rep["rigs"].append({
                    "char": cdir.name, "body": m["body"], "coverage": round(st.coverage, 3), "bbox": st.bbox,
                    "touches_edge": st.touches_edge, "colors": n - 1, "ok": not reasons, "reasons": reasons,
                })
```

`rep` is initialised with `"rigs": []` instead of `"poses"`; `--rekey` re-keys `rig.raw.png` → `rig.png` (read the existing rekey part and rename the files). Delete `_pose_raws`. `tests/test_measure_assets.py`: remove the `pytestmark` skip; assert `{x["char"] for x in rep["rigs"]} == set(gems_assets.needed_chars(script))` in three places; keep the mouth/background parts.

Run: `pytest tests/test_measure_assets.py -q` → green.

- [ ] **Step 2: `docs/DECISIONS.md`** — append:

```markdown
## D-037 · Cut-out rig from ONE rig image; Python renderer for the character layer, ffmpeg assembles the scene
**2026-09-22**
A gems-cutout character is no longer N single-piece pose images but one "rig pose" image (limbs spread, not
covering each other) + one vision call returning keypoints and the mouth anchor. `animate/rig.py` assigns each alpha pixel to the nearest
bone (Voronoi by segment, with `weight`), dilates `joint_overlap_px`, despills edges; a pose is a set of joint angles in
`config/rig.yaml` (the old `POSES` map 1-to-1, plus `flying` for bird). `motion.py` adds layers: base pose + tween,
movement with phase by distance (no foot slide), breathing, talk/listen gestures, old effects; `puppet_render.py`
draws a 12 fps RGBA PNG sequence with affine bicubic (sub-pixel), the mouth is a child of the head. `compose.py` only overlays
PNG sequences on the background then `perspective` — still one `filter_complex` per scene (D-035), assemble unchanged.
Reason: the ffmpeg `overlay` rounds to pixels and cannot nest rotations; AI video for characters is still rejected
(07-MOTION). Image cost drops (1 image + 1 vision call per character). Deterministic: crc32 for picking gestures/breathing phase.
*Revisit if:* Gemini cannot draw the rig pose reliably (check_rig "limb gap" keeps failing beyond `max_attempts`)
→ consider a two-step prompt (sheet → rig) or a hand-drawn rig image; render > 15 s per character per scene →
lower `rig.fps` or cache the scaled parts.

## D-038 · Ground anchoring via vision; on error fall back to the fixed grid, not fail closed
**2026-09-22**
One vision call per background × format returns `horizon_y`, the `floor` polygon, `surfaces` (bed/chair/rock/table); cached in
`bg_XX.ground.json` keyed by the background sha1. `layout.py` puts the feet on the floor at column x, height by perspective (1 at
the floor's bottom edge → shrinking towards the horizon, clamped to the `layout.height` table), `sitting`/`lying` on a surface; while walking,
the root follows `ground_fn(x)` frame by frame. Vision error or bad geometry → `Ground.default()` (horizon 0.45,
floor the bottom 40%) with `fallback=True`, a warning and `render_log.ground_fallback` — this is layout, not
screening, so it does NOT block (unlike rig keypoints: missing → fail closed, D-034). Ground JSON does not go through the rubric.
*Revisit if:* vision returns the floor systematically wrong (characters standing on walls) → add a check on the composed frame comparing the feet
with `floor`; parallax should be derived from `y_feet` instead of `depth`.
```

- [ ] **Step 3: `docs/07-MOTION.md`** — at the end of the section "The deterministic animation path (phase 2)" add:

```markdown
**Done (2026-09-22, D-037):** neither python-lottie nor Synfig is used — the rig is our own numpy + Pillow
(`animate/rig.py`, `motion.py`, `puppet_render.py`): one rig image per character, keypoints from Gemini vision,
Voronoi by bone, FK affine, 12 fps PNG sequence; ffmpeg only overlays and does the camera. The "smooth is wrong"
point above applies to AI interpolation; cut-out motion on twos with held poses is still in style.
```

The section "But do not do it now" gets a new first line: *(Historical — done earlier than planned because a real render showed that motionless characters are unwatchable.)*

- [ ] **Step 4: Old specs + CLAUDE.md + examples**

`docs/superpowers/specs/2026-09-21-gems-cutout-animation-design.md`: right below the §4 and §5 headings add the line `> **Replaced by** `2026-09-22-rig-cutout-animation-design.md` (one-image rig, Python renderer, ground anchoring).`

Add to the "Known pitfalls" section of `CLAUDE.md`:

```markdown
- **Gemini vision returns PIXELS even when the prompt asks for 0–1.** `rig_anchor`, `ask_ground` ask for pixels directly and normalise themselves;
  do not write prompts asking for normalised coordinates.
- **Rig angles are canonical (right-facing rig).** For a flipped puppet `rig.fk` negates them itself — do not negate in motion.
- **12 fps character PNG sequences are overlaid on 30 fps video**: ffmpeg holds frames (`eof_action=repeat`) — deliberate,
  do not "fix" it with `fps=30` before the overlay.
```

Add to the "What to run" section: `python scripts/measure_assets.py … # measure rigs (check_rig) instead of poses`. In the "When adding a new story" section add step 4: `characters.<id>.body` for animals/birds.

`examples/co-be-quang-khan-do-gems.json`: `"soi": {…, "body": "quadruped"}`; keep scene 3 (`soi` `leaning`, `enter_right`); the scene where the little girl meets the wolf adds `"actions": [{"at": "line:1", "do": "pointing"}]` for `co-be`; the last scene's `co-be` adds `"actions": [{"at": "end", "do": "sitting"}]` if the background is indoors. `assets/voice/co-be-quang-khan-do/cast.json` is NOT touched.

- [ ] **Step 5: Check everything**

Run: `ruff check storyforge/ scripts/ && pytest tests/ -q` (with ffmpeg on PATH) → green. `python -m storyforge.ingest.validate examples/co-be-quang-khan-do-gems.json` (or the existing validate command — see `scripts/`) → valid.

- [ ] **Step 6: Commit**

```bash
git add scripts/measure_assets.py tests/test_measure_assets.py docs/DECISIONS.md docs/07-MOTION.md docs/superpowers/specs/2026-09-21-gems-cutout-animation-design.md CLAUDE.md examples/co-be-quang-khan-do-gems.json
git commit -F <file>   # "docs: D-037 cut-out rig + Python renderer, D-038 ground anchoring; measure_assets measures rigs; examples body"
```

---

### Task 14 (manual, after the plan): real render and tuning of `rig.yaml`

Not a code task — written down so it is not forgotten:

1. Delete old pose caches that are not needed (keep the files, the pipeline does not read them). Run `python scripts/render_one.py examples/co-be-quang-khan-do-gems.json --skip-g0 --format vertical` (D-036) with real keys. Expected: 4 rigs + 4 mouth grids + backgrounds; `check_rig` may fail "limb gap" the first time → see the regeneration notes in `out/screenings`.
2. `python scripts/measure_assets.py` → adjust `kp_tol_px`, `limb_gap_min_frac` if real images need it.
3. Look at `work/<lang>/vertical/puppets/<idx>/<char>/0001.png` and a mid-scene frame: adjust `joint_overlap_px`, bone `weight`, pose angles in `rig.yaml`; if feet slide, adjust `stride_frac`.
4. Ground: open `bg_XX.ground.json`, compare with the background; the bed scene (wolf `lying`) must be on `surfaces[bed]`.
5. Record the measurements + every threshold change in D-037/D-038 "Revisit if".
