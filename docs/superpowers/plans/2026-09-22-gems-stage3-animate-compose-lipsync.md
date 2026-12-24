# Stage 3 — `animate/`: layout, motion presets, lip-sync (Rhubarb), scene assembly; `assemble` takes scene videos

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A `gems-cutout` script produces a real "cutout" video: each scene is an ffmpeg video (gouache background + RGBA characters placed by `pos/depth` + preset motion + mouth sprites driven by lip-sync + multi-layer camera with parallax), then `assemble` joins the scene videos with xfade, voice, music, subtitles, loudnorm as before. Rhubarb produces lip-sync from the WAV of each dialogue line; without the binary, stub. The G1 frame tier also checks the middle frame of each assembled scene. `textbook-2color` is unchanged.

**Architecture:** `config/animate.yaml` → `AnimateConfig` (canvas, per-format layout, parallax, preset parameters, viseme table, Rhubarb). `animate/layout.py` (pure function: `(pos, depth, format)` → position/size/flip), `animate/presets.py` (pure functions → ffmpeg expressions in `t`/`on`), `animate/lipsync.py` (Rhubarb TSV → absolute `MouthCue` from `Cue.start_s`; stub A/B/C every 0.15 s), `animate/compose.py` (builds `SceneJob` → one `filter_complex` per scene, written via `-filter_complex_script`, run in parallel with `ThreadPoolExecutor`). `assemble.build_filter_graph(..., scene_videos=True)` replaces Ken Burns with `trim/setpts/fps` on the scene videos; the xfade/subtitle/audio part is shared. Time inside a scene: scene k's video starts at `span.start_s − xfade/2` (k>0), length `ScenePlan.video_len_s` — the same `plan_scenes` table xfade uses, so shifting mouth cues/talking windows to local t is exact.

**Tech Stack:** Python 3.12, pydantic v2, Pillow (sprite prescale), ffmpeg/ffprobe via subprocess (`overlay` with `eval=frame`, `rotate`, `perspective` D-028, `-filter_complex_script`), Rhubarb Lip Sync (MIT, external binary, optional), pytest, ruff.

Spec: `docs/superpowers/specs/2026-09-21-gems-cutout-animation-design.md` sections 5, 6 (frame tier), 7. Stages 1–2 are done (`7334537..2e221f9`): `SceneChar(pose,pos,depth,motion,facing)`, `Scene.camera`, `Timeline(cues,scenes,total_s)` with `Cue.speaker`, `SentenceClip(path,speaker,line_idx)`, `PoseAsset(path RGBA, mouth_center, mouth_width)`, `MouthSet.cells[A..F]`, `Background(idx,path)`, `assemble.plan_scenes` (video_len_s, frames), `ImageGateDeps(check_colors, regenerate, style_brief, regen_hint)`.

## Global Constraints

- Docs, comments, docstrings, error messages: Vietnamese. Variable/function/config key names: English.
- No `moviepy`. **One** `filter_complex` per scene (written to a file, `-filter_complex_script`), **one** `filter_complex` for the final step (D-035). No joining with several intermediate ffmpeg commands beyond these two places (the loudnorm first-pass measurement stays as before).
- Pipeline order: `… → G1 → voice → align → (lipsync → compose) → assemble → G2`. Compose comes AFTER voice because it needs the timeline; the G1 assembled-frame tier checks the middle frame of the scene (not the first frame — `enter_*` characters are not yet in frame at t=0; recorded in D-035), once per format with the first language, no regeneration (the assets already passed the asset tier) → a fail goes to the human queue.
- Source sprite poses face **right**; placed on the right side of the frame (or `facing: left`) then `hflip` both pose and mouth, anchor x → 1 − x (`keying.hflip_anchor`).
- Rhubarb: `--recognizer phonetic`, run on the WAV of **each dialogue line**; not run for the narrator. Without the binary (`RHUBARB_BIN` in `.env`/env or PATH) → stub A/B/C every 0.15 s + warning. Viseme `X` (and `A` = closed) = no overlay.
- Default `motion`: the speaking character → `bob`, the rest → `idle`. No `camera` → alternate `push_in`/`pull_out` by scene order (like Ken Burns).
- Parallax by depth: near 1.2 · mid 1.0 · far 0.8; canvas = frame × `canvas_scale` (1.2). Preset parameters (amplitude, period, ease) are read from `animate.yaml`, not hard-coded in the expressions.
- All e2e tests need ffmpeg — run in PowerShell: `$env:PYTHONUTF8 = "1"; $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User"); python -m pytest <files> -v`; `skipped` must be 0.
- `.py`/`.yaml`/`.md` files containing Vietnamese: use the Write/Edit tool, not bash heredoc.
- Commit: message goes to `.superpowers/sdd/task-N-commit.txt`, `git commit -F`. No `git add -A`. Another session has unfinished edits in `storyforge/comply/gate_script.py`, `ip_check.py`, `rewriter.py`, `ruleset.py`, `tests/test_gate_script.py` — **do not touch**; `gate_image.py` may be edited (read `docs/04-CONTENT-RULES.md` first).
- After every task: textbook e2e (`test_stub_render_end_to_end`), dialogue e2e, gems stub e2e and gated gems (`test_gated_gems_render_runs_both_g1_tiers`) still pass; `ruff check storyforge/ tests/ scripts/` clean; `git status` shows nothing new in `assets/`.

## File map

| File | Role |
|---|---|
| `config/animate.yaml` (new) | canvas_scale, workers, crf, rhubarb_bin, stub_viseme_step_s, viseme_map, per-format layout, parallax, motions, camera. |
| `storyforge/core/config.py` | `LayoutFmt`, `MotionsCfg` (+ `IdleCfg`, `BobCfg`, `EaseCfg`, `LeanCfg`, `ShakeCfg`, `HopCfg`), `CameraCfg`, `AnimateConfig`, `load_animate()`. |
| `storyforge/animate/layout.py` (new) | `Placement`, `canvas_size`, `place`, `sprite_size`, `even`. |
| `storyforge/animate/presets.py` (new) | `windows_expr`, `char_xy`, `char_rotate`, `camera_quad`, `camera_pan_offset_t`, `default_camera`, `default_motion`. |
| `storyforge/animate/lipsync.py` (new) | `MouthCue`, `find_rhubarb`, `parse_tsv`, `intervals`, `run_rhubarb`, `stub_visemes`, `mouth_cues`. |
| `storyforge/animate/compose.py` (new) | `Layer`, `SceneJob`, `prepare_sprite`, `build_scene_job`, `scene_filter`, `compose_scene`, `compose_all`, `extract_frame`. |
| `storyforge/produce/assemble.py` | `build_filter_graph(..., scene_videos=False)`, `assemble(..., scene_videos=False)`. |
| `storyforge/comply/gate_image.py` | `ImageGateDeps.max_attempts: int | None` (0 = no regeneration). |
| `storyforge/produce/pipeline.py` | Gems branch: lipsync → compose per lang×fmt → assemble scene videos; G1 assembled frames. |
| `.env.example` | `RHUBARB_BIN=`. |
| `tests/test_animate_layout.py`, `tests/test_animate_presets.py`, `tests/test_lipsync.py`, `tests/test_compose.py` (new), `tests/test_produce_pure.py`, `tests/test_images_g1.py`, `tests/test_render_e2e.py` | Tests. |
| `docs/01-SPEC.md` (step 06), `docs/DECISIONS.md` (D-035), `docs/06-COPYRIGHT.md` (Rhubarb MIT) | Docs. |

---

### Task 1: `config/animate.yaml` and `AnimateConfig`

**Files:**
- Create: `config/animate.yaml`
- Modify: `storyforge/core/config.py` (add a block before `# ---- voice.yaml`; add `load_animate` next to `load_style`)
- Test: `tests/test_produce_pure.py`

**Interfaces:**
- Produces: `LayoutFmt(x: dict[str,float], height: dict[str,float], baseline: dict[str,float])`; `IdleCfg(amp_px, period_s)`, `BobCfg(amp_px, rate_hz)`, `EaseCfg(ease_s)`, `LeanCfg(deg, period_s)`, `ShakeCfg(amp_px, dur_s, rate_hz)`, `HopCfg(amp_px, period_s)`; `MotionsCfg(idle, bob, enter, exit, lean, shake, hop)`; `CameraCfg(zoom_min, zoom_max, pan_frac)`; `AnimateConfig(version, canvas_scale, workers, crf, rhubarb_bin, stub_viseme_step_s, viseme_map, layout: dict[str, LayoutFmt], parallax: dict[str,float], motions, camera)` with `.layout_for(fmt)`, `.effective_workers()`; `load_animate(path=CONFIG_DIR/"animate.yaml")`.

- [ ] **Step 1: Failing test** — add to `tests/test_produce_pure.py`:

```python
def test_animate_config_loads_and_covers_vocab():
    from storyforge.animate.asset_check import MOUTH_KEYS
    from storyforge.core import vocab
    from storyforge.core.config import load_animate, load_style

    a = load_animate()
    assert a.canvas_scale == 1.2 and a.effective_workers() >= 1
    for fmt in load_style().formats:
        lay = a.layout_for(fmt)
        assert set(lay.x) == set(vocab.POSITIONS)
        assert set(lay.height) == set(lay.baseline) == set(vocab.DEPTHS)
    assert set(a.parallax) == set(vocab.DEPTHS) and a.parallax == {"near": 1.2, "mid": 1.0, "far": 0.8}
    assert set(a.viseme_map) == set("ABCDEFGHX")
    assert all(v is None or v in MOUTH_KEYS for v in a.viseme_map.values())
    assert a.viseme_map["X"] is None and a.viseme_map["A"] is None
    assert a.motions.enter.ease_s == 0.8 and a.motions.lean.deg == 4
    assert a.camera.zoom_min < a.camera.zoom_max


def test_animate_config_rejects_bad_layout_and_viseme():
    from storyforge.core.config import AnimateConfig, load_animate

    d = load_animate().model_dump()
    d["layout"]["vertical"]["x"].pop("left")
    with pytest.raises(ValueError, match="left"):
        AnimateConfig.model_validate(d)
    d = load_animate().model_dump()
    d["viseme_map"]["B"] = "Z"
    with pytest.raises(ValueError, match="viseme"):
        AnimateConfig.model_validate(d)
```

- [ ] **Step 2: Run, confirm it fails**

Run: `python -m pytest tests/test_produce_pure.py -k animate_config -v`
Expected: FAIL `ImportError: load_animate`.

- [ ] **Step 3: Create `config/animate.yaml`**

```yaml
# gems-cutout cutout animation — spec 2026-09-21 section 5. px units are FRAME px (1080×1920 / 1920×1080),
# ratios are relative to canvas or frame as noted on each key.
version: 1

canvas_scale: 1.2          # world canvas = frame × 1.2 (room for camera pan/zoom and parallax)
workers: 0                 # number of ffmpeg processes run in parallel per scene; 0 = cpu_count // 2
crf: 18                    # scene video (intermediate) sharper than the final (crf 20)
rhubarb_bin: null          # null = read RHUBARB_BIN (.env) then PATH; absent → stub + warning
stub_viseme_step_s: 0.15   # stub: change mouth shape every 0.15 s within the line's window

# Rhubarb (A..H, X) → our mouth sprites (A closed, B slightly open, C half open, D round, E wide, F pursed).
# null = no overlay (the closed mouth is already drawn on the pose). A (M/B/P) and X (rest) are both closed.
viseme_map: {A: null, B: B, C: C, D: E, E: D, F: D, G: B, H: C, X: null}

# Per-format layout. x: sprite centre / CANVAS width. height: sprite height / FRAME height.
# baseline: sprite bottom / CANVAS height. near is big and low, far is small and high.
layout:
  vertical:
    x:        {left: 0.30, center: 0.50, right: 0.70}
    height:   {near: 0.50, mid: 0.42, far: 0.34}
    baseline: {near: 0.84, mid: 0.78, far: 0.72}
  horizontal:
    x:        {left: 0.27, center: 0.50, right: 0.73}
    height:   {near: 0.72, mid: 0.60, far: 0.48}
    baseline: {near: 0.90, mid: 0.85, far: 0.80}

parallax: {near: 1.2, mid: 1.0, far: 0.8}   # shift factor with camera pan; background = 1.0

motions:
  idle:  {amp_px: 3,  period_s: 3.0}        # breathing: y + amp·sin(2πt/period)
  bob:   {amp_px: 10, rate_hz: 2.5}         # bounce while speaking: y − amp·|sin(2π·rate·t)| within the talking window
  enter: {ease_s: 0.8}                      # enter_left/right: from outside the canvas inwards, ease-out
  exit:  {ease_s: 0.8}                      # exit_left/right: leave the canvas in the last ease_s of the scene, ease-in
  lean:  {deg: 4, period_s: 4.0}            # rotate ±deg·sin(2πt/period)
  shake: {amp_px: 4, dur_s: 0.5, rate_hz: 12}   # horizontal shake for the first dur_s of each of the character's lines
  hop:   {amp_px: 24, period_s: 1.0}        # y − amp·|sin(πt/period)|

camera:
  zoom_min: 1.0
  zoom_max: 1.15
  pan_frac: 0.6              # share of the available pan range (canvas − frame) used for pan_left/right
```

- [ ] **Step 4: Add to `storyforge/core/config.py`** (before `# ---- voice.yaml`)

```python
# ---------------------------------------------------------------- animate.yaml


class LayoutFmt(StrictModel):
    x: dict[str, float]
    height: dict[str, float]
    baseline: dict[str, float]

    @model_validator(mode="after")
    def _covers_vocab(self):
        if set(self.x) != set(vocab.POSITIONS):
            raise ValueError(f"layout.x must have exactly {list(vocab.POSITIONS)}, has {sorted(self.x)}")
        for name, d in (("height", self.height), ("baseline", self.baseline)):
            if set(d) != set(vocab.DEPTHS):
                raise ValueError(f"layout.{name} must have exactly {list(vocab.DEPTHS)}, has {sorted(d)}")
        for name, d in (("x", self.x), ("height", self.height), ("baseline", self.baseline)):
            bad = {k: v for k, v in d.items() if not 0 < v <= 1}
            if bad:
                raise ValueError(f"layout.{name} must be in (0, 1]: {bad}")
        return self


class IdleCfg(StrictModel):
    amp_px: float = Field(ge=0)
    period_s: float = Field(gt=0)


class BobCfg(StrictModel):
    amp_px: float = Field(ge=0)
    rate_hz: float = Field(gt=0)


class EaseCfg(StrictModel):
    ease_s: float = Field(gt=0)


class LeanCfg(StrictModel):
    deg: float = Field(ge=0)
    period_s: float = Field(gt=0)


class ShakeCfg(StrictModel):
    amp_px: float = Field(ge=0)
    dur_s: float = Field(gt=0)
    rate_hz: float = Field(gt=0)


class HopCfg(StrictModel):
    amp_px: float = Field(ge=0)
    period_s: float = Field(gt=0)


class MotionsCfg(StrictModel):
    idle: IdleCfg
    bob: BobCfg
    enter: EaseCfg
    exit: EaseCfg
    lean: LeanCfg
    shake: ShakeCfg
    hop: HopCfg


class CameraCfg(StrictModel):
    zoom_min: float = Field(gt=0)
    zoom_max: float = Field(gt=0)
    pan_frac: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def _order(self):
        if not self.zoom_min < self.zoom_max:
            raise ValueError("camera.zoom_min must be < zoom_max")
        return self


RHUBARB_VISEMES = ("A", "B", "C", "D", "E", "F", "G", "H", "X")
MOUTH_SPRITE_KEYS = ("A", "B", "C", "D", "E", "F")  # same as asset_check.MOUTH_KEYS; kept here so config does not import animate


class AnimateConfig(StrictModel):
    version: int
    canvas_scale: float = Field(ge=1.0, le=2.0)
    workers: int = Field(ge=0)
    crf: int = Field(ge=0, le=51)
    rhubarb_bin: str | None = None
    stub_viseme_step_s: float = Field(gt=0)
    viseme_map: dict[str, str | None]
    layout: dict[str, LayoutFmt] = Field(min_length=1)
    parallax: dict[str, float]
    motions: MotionsCfg
    camera: CameraCfg

    @field_validator("viseme_map")
    @classmethod
    def _visemes(cls, v: dict[str, str | None]) -> dict[str, str | None]:
        if set(v) != set(RHUBARB_VISEMES):
            raise ValueError(f"viseme_map must have exactly the Rhubarb keys {list(RHUBARB_VISEMES)}, has {sorted(v)}")
        bad = {k: s for k, s in v.items() if s is not None and s not in MOUTH_SPRITE_KEYS}
        if bad:
            raise ValueError(f"viseme_map points to a sprite that does not exist (only {list(MOUTH_SPRITE_KEYS)} or null): {bad}")
        return v

    @field_validator("parallax")
    @classmethod
    def _parallax(cls, v: dict[str, float]) -> dict[str, float]:
        if set(v) != set(vocab.DEPTHS):
            raise ValueError(f"parallax must have exactly {list(vocab.DEPTHS)}, has {sorted(v)}")
        return v

    def layout_for(self, fmt: str) -> LayoutFmt:
        if fmt not in self.layout:
            raise ConfigError(f"animate.yaml layout is missing format {fmt!r}; has {list(self.layout)}")
        return self.layout[fmt]

    def effective_workers(self) -> int:
        if self.workers > 0:
            return self.workers
        return max(1, (os.cpu_count() or 2) // 2)
```

Does the top of the file already have `from storyforge.core import vocab`? If not (the stage-2 config.py already imports `vocab` for `CastingCfg`) — check; add `import os` if missing. Add the loader next to `load_style`:

```python
def load_animate(path: Path = CONFIG_DIR / "animate.yaml") -> AnimateConfig:
    return _parse(AnimateConfig, _read_yaml(path), path)
```

- [ ] **Step 5: Run the tests**

Run: `python -m pytest tests/test_produce_pure.py -k animate_config -v`
Expected: PASS.

- [ ] **Step 6: ruff + commit**

```bash
ruff check storyforge/ tests/ scripts/
git add config/animate.yaml storyforge/core/config.py tests/test_produce_pure.py
git commit -F .superpowers/sdd/task-1-commit.txt   # "animate.yaml + AnimateConfig: canvas, layout per format, parallax, preset, viseme_map, Rhubarb"
```

---

### Task 2: `animate/layout.py` — position, size, flip

**Files:**
- Create: `storyforge/animate/layout.py`
- Test: `tests/test_animate_layout.py`

**Interfaces:**
- Consumes: `SceneChar(id, pose, pos, depth, motion, facing)`, `AnimateConfig`, `vocab`.
- Produces: `even(v: float) -> int` (round down to an even number ≥ 2); `canvas_size(output: tuple[int,int], canvas_scale: float) -> tuple[int,int]` (even); `Placement(x_center: float, baseline: float, height: float, parallax: float, flip: bool)` (canvas px; frozen); `place(char: SceneChar, fmt: str, output, cfg: AnimateConfig) -> Placement`; `sprite_size(rgba_size: tuple[int,int], height: float) -> tuple[int,int]` (keeps aspect ratio, even); `Placement.top_left(w, h) -> tuple[float,float]` (x_center − w/2, baseline − h).

- [ ] **Step 1: Failing test** — create `tests/test_animate_layout.py`:

```python
"""Cutout layout: (pos, depth, format) → canvas coordinates; flip by facing direction."""

from storyforge.animate import layout
from storyforge.core.config import load_animate
from storyforge.ingest.script_parser import SceneChar

CFG = load_animate()
V = (1080, 1920)
H = (1920, 1080)


def test_canvas_size_scales_and_stays_even():
    assert layout.canvas_size(V, 1.2) == (1296, 2304)
    assert layout.canvas_size((1001, 999), 1.2) == (1200, 1198)
    assert layout.even(3.9) == 2 and layout.even(4.1) == 4 and layout.even(1.0) == 2


def test_place_near_is_bigger_and_lower_than_far():
    near = layout.place(SceneChar(id="a", pos="left", depth="near"), "vertical", V, CFG)
    far = layout.place(SceneChar(id="a", pos="left", depth="far"), "vertical", V, CFG)
    assert near.height > far.height and near.baseline > far.baseline
    assert near.parallax == 1.2 and far.parallax == 0.8
    cw, _ = layout.canvas_size(V, CFG.canvas_scale)
    assert near.x_center == cw * CFG.layout_for("vertical").x["left"]
    assert near.height == V[1] * CFG.layout_for("vertical").height["near"]


def test_facing_defaults_toward_center_and_explicit_override():
    assert layout.place(SceneChar(id="a", pos="left"), "vertical", V, CFG).flip is False
    assert layout.place(SceneChar(id="a", pos="center"), "vertical", V, CFG).flip is False
    assert layout.place(SceneChar(id="a", pos="right"), "vertical", V, CFG).flip is True
    assert layout.place(SceneChar(id="a", pos="right", facing="right"), "vertical", V, CFG).flip is False
    assert layout.place(SceneChar(id="a", pos="left", facing="left"), "vertical", V, CFG).flip is True


def test_sprite_size_keeps_aspect_and_even():
    assert layout.sprite_size((500, 1000), 806.4) == (402, 806)
    assert layout.sprite_size((1000, 1000), 3.0) == (2, 2)
    p = layout.place(SceneChar(id="a", pos="center", depth="mid"), "horizontal", H, CFG)
    x, y = p.top_left(300, 600)
    assert x == p.x_center - 150 and y == p.baseline - 600
```

- [ ] **Step 2: Run, confirm it fails**

Run: `python -m pytest tests/test_animate_layout.py -v`
Expected: FAIL `ModuleNotFoundError: storyforge.animate.layout`.

- [ ] **Step 3: Create `storyforge/animate/layout.py`**

```python
"""Cutout layout (spec section 5, `layout.py`): (pos, depth, format) → sprite position and size
on the world canvas = frame × canvas_scale. `near` is big and low, `far` small and high. Source sprites face
right; by default they face the frame centre, so `pos: right` flips horizontally; `facing` overrides.

All pure functions on numbers — compose reads the results and does not recompute.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from storyforge.core.config import AnimateConfig
from storyforge.ingest.script_parser import SceneChar


def even(v: float) -> int:
    """Round down to an even number, minimum 2 — ffmpeg yuv420p and scale need even sizes."""
    return max(2, int(v) // 2 * 2)


def canvas_size(output: tuple[int, int], canvas_scale: float) -> tuple[int, int]:
    w, h = output
    return even(w * canvas_scale), even(h * canvas_scale)


@dataclass(frozen=True)
class Placement:
    x_center: float  # px canvas
    baseline: float  # canvas px, sprite bottom
    height: float  # px, sprite height (FRAME height × layout.height)
    parallax: float
    flip: bool  # True = flip horizontally (facing left)

    def top_left(self, w: float, h: float) -> tuple[float, float]:
        return self.x_center - w / 2, self.baseline - h


def place(char: SceneChar, fmt: str, output: tuple[int, int], cfg: AnimateConfig) -> Placement:
    lay = cfg.layout_for(fmt)
    cw, ch = canvas_size(output, cfg.canvas_scale)
    facing = char.facing or ("left" if char.pos == "right" else "right")
    return Placement(
        x_center=cw * lay.x[char.pos],
        baseline=ch * lay.baseline[char.depth],
        height=output[1] * lay.height[char.depth],
        parallax=cfg.parallax[char.depth],
        flip=facing == "left",
    )


def sprite_size(rgba_size: tuple[int, int], height: float) -> tuple[int, int]:
    """Target size when prescaling a sprite: keeps aspect ratio, even, ≥ 2."""
    w0, h0 = rgba_size
    h = even(height)
    w = even(math.floor(w0 * h / h0)) if h0 else 2
    return w, h
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest tests/test_animate_layout.py -v`
Expected: PASS. (`sprite_size((500,1000), 806.4)`: h = even(806.4) = 806; w = floor(500·806/1000) = 403 → even → 402.)

- [ ] **Step 5: ruff + commit**

```bash
ruff check storyforge/ tests/
git add storyforge/animate/layout.py tests/test_animate_layout.py
git commit -F .superpowers/sdd/task-2-commit.txt   # "animate/layout: (pos, depth, format) → canvas coordinates, parallax, flip by facing"
```

---

### Task 3: `animate/presets.py` — ffmpeg expressions for characters and camera

**Files:**
- Create: `storyforge/animate/presets.py`
- Test: `tests/test_animate_presets.py`

**Interfaces:**
- Consumes: `MotionsCfg`, `CameraCfg`, `vocab.MOTIONS/CAMERAS`.
- Produces: `windows_expr(windows: list[tuple[float,float]]) -> str` (`between(t,s,e)+…` or `"0"`); `char_xy(motion, x0, y0, sw, canvas_w, vlen, talk_windows, line_starts, m: MotionsCfg) -> tuple[str, str]` (x, y expressions in `t`, canvas px, coordinates of the sprite's top-left corner); `char_rotate(motion, m) -> str | None` (angle in radians as a function of `t` for `rotate`); `camera_quad(camera, frames, output, canvas, cam: CameraCfg) -> dict[str, str]` (keys `x0,y0,x1,y1,x2,y2,x3,y3`, expressions in `on`, canvas px); `camera_pan_offset_t(camera, vlen, output, canvas, cam) -> str` (offset X(t) − Xc in `t`, px; `"0"` when not panning); `default_camera(k: int) -> str` (`push_in` even, `pull_out` odd); `default_motion(is_speaking: bool) -> str`. No expression contains a `,` outside function parentheses, or a `'`.

- [ ] **Step 1: Failing test** — create `tests/test_animate_presets.py`:

```python
"""Preset → ffmpeg expression. Syntax is checked by comparing shapes, and once with real ffmpeg in e2e."""

import re

import pytest

from storyforge.animate import presets
from storyforge.core import vocab
from storyforge.core.config import load_animate

A = load_animate()
M, C = A.motions, A.camera
OUT, CAN = (1080, 1920), (1296, 2304)


def _balanced(expr: str) -> bool:
    return expr.count("(") == expr.count(")") and "'" not in expr


def test_windows_expr():
    assert presets.windows_expr([]) == "0"
    assert presets.windows_expr([(1.0, 2.5), (3.0, 4.0)]) == "between(t,1.000,2.500)+between(t,3.000,4.000)"


@pytest.mark.parametrize("motion", vocab.MOTIONS)
def test_every_motion_yields_balanced_expressions(motion):
    x, y = presets.char_xy(motion, 100.0, 800.0, 300, CAN[0], 6.0, [(1.0, 2.0)], [1.0], M)
    assert _balanced(x) and _balanced(y)
    r = presets.char_rotate(motion, M)
    assert r is None or _balanced(r)


def test_idle_and_bob_shapes():
    x, y = presets.char_xy("idle", 100.0, 800.0, 300, CAN[0], 6.0, [], [], M)
    assert x == "100.000" and y == f"800.000+{M.idle.amp_px:g}*sin(2*PI*t/{M.idle.period_s:g})"
    x, y = presets.char_xy("bob", 100.0, 800.0, 300, CAN[0], 6.0, [(1.0, 2.0)], [], M)
    assert x == "100.000"
    assert y == f"800.000-{M.bob.amp_px:g}*abs(sin(2*PI*{M.bob.rate_hz:g}*t))*(between(t,1.000,2.000))"


def test_enter_exit_reach_base_and_leave_canvas():
    x, _ = presets.char_xy("enter_left", 100.0, 800.0, 300, CAN[0], 6.0, [], [], M)
    assert "t/0.8" in x and "-300.000" in x  # starts off the left edge (−sw), ease-out to 100
    x, _ = presets.char_xy("enter_right", 100.0, 800.0, 300, CAN[0], 6.0, [], [], M)
    assert f"{CAN[0]}" in x
    x, _ = presets.char_xy("exit_right", 100.0, 800.0, 300, CAN[0], 6.0, [], [], M)
    assert "(t-5.200)/0.8" in x  # last ease_s of a 6 s scene
    assert presets.char_rotate("lean", M) == f"{M.lean.deg:g}*PI/180*sin(2*PI*t/{M.lean.period_s:g})"
    assert presets.char_rotate("idle", M) is None


def test_shake_uses_line_starts():
    x, _ = presets.char_xy("shake", 100.0, 800.0, 300, CAN[0], 6.0, [], [1.0, 3.5], M)
    assert "between(t,1.000,1.500)+between(t,3.500,4.000)" in x


@pytest.mark.parametrize("camera", vocab.CAMERAS)
def test_camera_quad_keys_and_balance(camera):
    q = presets.camera_quad(camera, 150, OUT, CAN, C)
    assert set(q) == {"x0", "y0", "x1", "y1", "x2", "y2", "x3", "y3"}
    assert all(_balanced(v) for v in q.values())
    assert ("on" in q["x0"]) == (camera != "hold")
    off = presets.camera_pan_offset_t(camera, 6.0, OUT, CAN, C)
    assert _balanced(off)
    if camera.startswith("pan"):
        assert "t/6.000" in off
    else:
        assert off == "0"


def test_hold_is_centered_window():
    q = presets.camera_quad("hold", 150, OUT, CAN, C)
    assert q["x0"] == "108.000" and q["y0"] == "192.000" and q["x1"] == "1188.000" and q["y3"] == "2112.000"


def test_defaults():
    assert [presets.default_camera(k) for k in range(3)] == ["push_in", "pull_out", "push_in"]
    assert presets.default_motion(True) == "bob" and presets.default_motion(False) == "idle"
    with pytest.raises(ValueError, match="motion"):
        presets.char_xy("fly", 0, 0, 10, 100, 1.0, [], [], M)
```

- [ ] **Step 2: Run, confirm it fails**

Run: `python -m pytest tests/test_animate_presets.py -v`
Expected: FAIL `ModuleNotFoundError`.

- [ ] **Step 3: Create `storyforge/animate/presets.py`**

```python
"""Motion presets → ffmpeg expressions (spec section 5, `presets.py`).

Characters: expressions in `t` (seconds, local to the scene video) for `overlay=x=…:y=…:eval=frame`
and `rotate=a=…`. Camera: window [X, X+W/z]×[Y, Y+H/z] on the canvas for `perspective` (D-028),
expressions in `on` (output frame number) like the existing Ken Burns. Parallax: near/far layers shift an extra
−(parallax−1)·(X(t)−Xc) when the camera pans — compose adds it to the character's x.

Only ffmpeg expr functions used: sin, abs, min, max, pow, between, PI. No quotes, no commas
outside function parentheses — the string is placed inside '…' in the filter graph.
"""

from __future__ import annotations

from storyforge.core import vocab
from storyforge.core.config import CameraCfg, MotionsCfg


def _f(v: float) -> str:
    return f"{v:.3f}"


def windows_expr(windows: list[tuple[float, float]]) -> str:
    """1 inside the windows, 0 outside — used for bob (talking windows) and the mouth sprite's enable."""
    if not windows:
        return "0"
    return "+".join(f"between(t,{_f(s)},{_f(e)})" for s, e in windows)


def _ease_out(u: str) -> str:
    return f"(1-pow(1-{u},2))"


def _ease_in(u: str) -> str:
    return f"pow({u},2)"


def _clamp01(expr: str) -> str:
    return f"min(max({expr},0),1)"


def char_xy(
    motion: str, x0: float, y0: float, sw: int, canvas_w: int, vlen: float,
    talk_windows: list[tuple[float, float]], line_starts: list[float], m: MotionsCfg,
) -> tuple[str, str]:
    """(x, y) of the sprite's top-left corner as a function of t. x0, y0 = rest position (canvas px), sw = sprite width."""
    if motion not in vocab.MOTIONS:
        raise ValueError(f"motion {motion!r} is not one of {list(vocab.MOTIONS)}")
    x, y = _f(x0), _f(y0)
    if motion == "idle":
        y = f"{y}+{m.idle.amp_px:g}*sin(2*PI*t/{m.idle.period_s:g})"
    elif motion == "bob":
        y = f"{y}-{m.bob.amp_px:g}*abs(sin(2*PI*{m.bob.rate_hz:g}*t))*({windows_expr(talk_windows)})"
    elif motion in ("enter_left", "enter_right"):
        u = _clamp01(f"t/{m.enter.ease_s:g}")
        start = -sw if motion == "enter_left" else canvas_w
        # x = start + (x0 − start)·ease_out(u)
        x = f"{_f(start)}+{_f(x0 - start)}*{_ease_out(u)}"
    elif motion in ("exit_left", "exit_right"):
        t0 = max(0.0, vlen - m.exit.ease_s)
        u = _clamp01(f"(t-{_f(t0)})/{m.exit.ease_s:g}")
        end = -sw if motion == "exit_left" else canvas_w
        x = f"{x}+{_f(end - x0)}*{_ease_in(u)}"
    elif motion == "lean":
        pass  # rotation is in char_rotate; rest position
    elif motion == "shake":
        wins = [(s, s + m.shake.dur_s) for s in line_starts]
        x = f"{x}+{m.shake.amp_px:g}*sin(2*PI*{m.shake.rate_hz:g}*t)*({windows_expr(wins)})"
    elif motion == "hop":
        y = f"{y}-{m.hop.amp_px:g}*abs(sin(PI*t/{m.hop.period_s:g}))"
    return x, y


def char_rotate(motion: str, m: MotionsCfg) -> str | None:
    """Angle (radians) as a function of t for `rotate`, only for `lean`."""
    if motion != "lean":
        return None
    return f"{m.lean.deg:g}*PI/180*sin(2*PI*t/{m.lean.period_s:g})"


def _zoom_on(camera: str, frames: int, cam: CameraCfg) -> str:
    prog = f"(on/{max(1, frames - 1)})"
    zr = round(cam.zoom_max - cam.zoom_min, 6)
    if camera == "push_in":
        return f"({cam.zoom_min}+{zr}*{prog})"
    if camera == "pull_out":
        return f"({cam.zoom_max}-{zr}*{prog})"
    return f"{cam.zoom_min}"


def _pan_x(camera: str, prog: str, output: tuple[int, int], canvas: tuple[int, int], cam: CameraCfg) -> str:
    """Window X when panning (z = zoom_min): oscillates around the centre with amplitude pan_frac·(CW−W)."""
    w = output[0]
    cw = canvas[0]
    xc = (cw - w / cam.zoom_min) / 2
    amp = cam.pan_frac * (cw - w / cam.zoom_min)
    if camera == "pan_left":
        return f"({_f(xc + amp / 2)}-{_f(amp)}*{prog})"
    return f"({_f(xc - amp / 2)}+{_f(amp)}*{prog})"


def camera_quad(camera: str, frames: int, output: tuple[int, int], canvas: tuple[int, int], cam: CameraCfg) -> dict[str, str]:
    """Four window corners on the canvas for perspective, as a function of `on`. `hold` = concrete numbers (no on)."""
    if camera not in vocab.CAMERAS:
        raise ValueError(f"camera {camera!r} is not one of {list(vocab.CAMERAS)}")
    w, h = output
    cw, ch = canvas
    if camera == "hold":
        ww, hh = w / cam.zoom_min, h / cam.zoom_min
        x, y = (cw - ww) / 2, (ch - hh) / 2
        return {"x0": _f(x), "y0": _f(y), "x1": _f(x + ww), "y1": _f(y), "x2": _f(x), "y2": _f(y + hh), "x3": _f(x + ww), "y3": _f(y + hh)}
    prog = f"(on/{max(1, frames - 1)})"
    z = _zoom_on(camera, frames, cam)
    x = _pan_x(camera, prog, output, canvas, cam) if camera in ("pan_left", "pan_right") else f"(({cw}-{w}/{z})/2)"
    y = f"(({ch}-{h}/{z})/2)"
    ww, hh = f"{w}/{z}", f"{h}/{z}"
    return {"x0": x, "y0": y, "x1": f"{x}+{ww}", "y1": y, "x2": x, "y2": f"{y}+{hh}", "x3": f"{x}+{ww}", "y3": f"{y}+{hh}"}


def camera_pan_offset_t(camera: str, vlen: float, output: tuple[int, int], canvas: tuple[int, int], cam: CameraCfg) -> str:
    """X(t) − Xc as a function of t (seconds) — the character layer's parallax adds −(parallax−1)·offset to x."""
    if camera not in ("pan_left", "pan_right"):
        return "0"
    prog = f"(t/{_f(vlen)})"
    w, cw = output[0], canvas[0]
    amp = cam.pan_frac * (cw - w / cam.zoom_min)
    return f"({_f(amp / 2)}-{_f(amp)}*{prog})" if camera == "pan_left" else f"({_f(-amp / 2)}+{_f(amp)}*{prog})"


def default_camera(k: int) -> str:
    """No camera given → alternate push_in / pull_out by scene order (like Ken Burns)."""
    return "push_in" if k % 2 == 0 else "pull_out"


def default_motion(is_speaking: bool) -> str:
    return "bob" if is_speaking else "idle"
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest tests/test_animate_presets.py -v`
Expected: PASS. `test_hold_is_centered_window`: (1296−1080)/2 = 108, (2304−1920)/2 = 192, x1 = 1188, y3 = 2112 ✓.

- [ ] **Step 5: ruff + commit**

```bash
ruff check storyforge/ tests/
git add storyforge/animate/presets.py tests/test_animate_presets.py
git commit -F .superpowers/sdd/task-3-commit.txt   # "animate/presets: ffmpeg expressions for idle/bob/enter/exit/lean/shake/hop and camera hold/push/pull/pan"
```

---

### Task 4: `animate/lipsync.py` — Rhubarb, stub, mouth cues on the timeline

**Files:**
- Create: `storyforge/animate/lipsync.py`
- Create: `tests/fixtures/rhubarb-sample.tsv`
- Modify: `.env.example` (add `RHUBARB_BIN=`)
- Test: `tests/test_lipsync.py`

**Interfaces:**
- Consumes: `Timeline.cues`, `SentenceClip(path, speaker, line_idx)` (same order as cues), `AnimateConfig.viseme_map/stub_viseme_step_s/rhubarb_bin`, `vocab.NARRATOR`.
- Produces: `MouthCue(scene_idx, char, start_s, end_s, viseme)` (frozen; `viseme` ∈ sprite A..F after mapping, absolute on the audio axis); `find_rhubarb(cfg_bin: str | None) -> str | None` (order: cfg → env `RHUBARB_BIN` → `shutil.which("rhubarb")`); `parse_tsv(text: str) -> list[tuple[float, str]]`; `intervals(events, duration) -> list[tuple[float, float, str]]`; `run_rhubarb(bin, wav) -> list[tuple[float, str]]` (subprocess, `-f tsv --recognizer phonetic`); `stub_visemes(duration, step) -> list[tuple[float,float,str]]` (cycles A,B,C); `mouth_cues(timeline, clips, cfg, *, stub: bool, out_json: Path | None = None) -> list[MouthCue]` (narrator skipped; `stub=True` or no binary → stub + one `log.warning`).

- [ ] **Step 1: Fixture** `tests/fixtures/rhubarb-sample.tsv` (Rhubarb `-f tsv` format: start time and viseme, the last line is `X` at the end time):

```
0.00	X
0.15	B
0.30	D
0.55	C
0.80	A
0.95	X
```

(Tab between the two columns.)

- [ ] **Step 2: Failing test** — create `tests/test_lipsync.py`:

```python
"""Lip-sync: parse Rhubarb, stub, shift cues by the timeline, map viseme → sprite."""

import json
from pathlib import Path

from storyforge.animate import lipsync
from storyforge.core.config import load_animate
from storyforge.produce.timeline import Cue, SceneSpan, SentenceClip, Timeline

CFG = load_animate()
TSV = Path("tests/fixtures/rhubarb-sample.tsv").read_text(encoding="utf-8")


def test_parse_and_intervals():
    ev = lipsync.parse_tsv(TSV)
    assert ev[:2] == [(0.0, "X"), (0.15, "B")] and ev[-1] == (0.95, "X")
    iv = lipsync.intervals(ev, duration=1.2)
    assert iv == [(0.0, 0.15, "X"), (0.15, 0.30, "B"), (0.30, 0.55, "D"), (0.55, 0.80, "C"), (0.80, 0.95, "A"), (0.95, 1.2, "X")]


def test_stub_visemes_cycle():
    iv = lipsync.stub_visemes(0.5, 0.15)
    assert [v for _, _, v in iv] == ["A", "B", "C", "A"]
    assert iv[-1] == (0.45, 0.5, "A")


def test_find_rhubarb_order(monkeypatch, tmp_path):
    exe = tmp_path / "rhubarb.exe"
    exe.write_bytes(b"")
    monkeypatch.delenv("RHUBARB_BIN", raising=False)
    monkeypatch.setattr(lipsync.shutil, "which", lambda name: None)
    assert lipsync.find_rhubarb(None) is None
    monkeypatch.setenv("RHUBARB_BIN", str(exe))
    assert lipsync.find_rhubarb(None) == str(exe)
    monkeypatch.delenv("RHUBARB_BIN")
    assert lipsync.find_rhubarb(str(tmp_path / "other")) is None  # cfg points to a missing file → warning, nothing on PATH either → None


def _tl_and_clips(tmp_path):
    clips = [
        SentenceClip(1, 0, "Ngày xưa.", 1.0, tmp_path / "01-00.wav"),
        SentenceClip(2, 0, "Sói hỏi.", 1.0, tmp_path / "02-00.wav"),
        SentenceClip(2, 1, "Cháu đi đâu?", 1.2, tmp_path / "02-01.wav", "soi", 1),
        SentenceClip(2, 2, "Đi thăm bà.", 0.9, tmp_path / "02-02.wav", "co-be", 2),
    ]
    cues = [
        Cue(1, 0, "Ngày xưa.", 0.5, 1.5), Cue(2, 0, "Sói hỏi.", 2.0, 3.0),
        Cue(2, 1, "Cháu đi đâu?", 3.45, 4.65, "soi"), Cue(2, 2, "Đi thăm bà.", 5.1, 6.0, "co-be"),
    ]
    tl = Timeline(cues=cues, scenes=[SceneSpan(1, 0, 1.75), SceneSpan(2, 1.75, 6.5)], total_s=6.5)
    return tl, clips


def test_mouth_cues_stub_skips_narrator_and_shifts(tmp_path):
    tl, clips = _tl_and_clips(tmp_path)
    out = tmp_path / "mouth_cues.json"
    mc = lipsync.mouth_cues(tl, clips, CFG, stub=True, out_json=out)
    assert {c.char for c in mc} == {"soi", "co-be"}
    first = [c for c in mc if c.char == "soi"][0]
    # stub A,B,C every 0.15 s: A → None (dropped), so the first cue is B at 3.45+0.15
    assert first.viseme == "B" and abs(first.start_s - 3.60) < 1e-6 and abs(first.end_s - 3.75) < 1e-6
    assert all(c.scene_idx == 2 for c in mc)
    assert all(c.viseme in "BCDEF" for c in mc)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data[0]["char"] == "soi"


def test_mouth_cues_real_maps_visemes(tmp_path, monkeypatch):
    tl, clips = _tl_and_clips(tmp_path)
    monkeypatch.setattr(lipsync, "find_rhubarb", lambda b: "rhubarb")
    monkeypatch.setattr(lipsync, "run_rhubarb", lambda b, wav: lipsync.parse_tsv(TSV))
    mc = [c for c in lipsync.mouth_cues(tl, clips, CFG, stub=False) if c.char == "soi"]
    # X→dropped, B→B, D→E, C→C, A→dropped, X→dropped (per viseme_map)
    assert [c.viseme for c in mc] == ["B", "E", "C"]
    assert abs(mc[0].start_s - 3.60) < 1e-6 and abs(mc[1].start_s - 3.75) < 1e-6


def test_run_rhubarb_builds_command(monkeypatch, tmp_path):
    calls = []

    class P:
        returncode = 0
        stdout = TSV
        stderr = ""

    monkeypatch.setattr(lipsync.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or P())
    ev = lipsync.run_rhubarb("rhubarb", tmp_path / "x.wav")
    assert ev[1] == (0.15, "B")
    assert calls[0][:1] == ["rhubarb"] and "--recognizer" in calls[0] and "phonetic" in calls[0] and "-f" in calls[0] and "tsv" in calls[0]
```

- [ ] **Step 3: Run, confirm it fails**

Run: `python -m pytest tests/test_lipsync.py -v`
Expected: FAIL `ModuleNotFoundError`.

- [ ] **Step 4: Create `storyforge/animate/lipsync.py`**

```python
"""Lip-sync with Rhubarb Lip Sync (MIT; docs/06-COPYRIGHT.md) — spec section 5, `lipsync.py`.

Run on the WAV of EACH DIALOGUE LINE (not for the narrator), `--recognizer phonetic` (language
independent). The result (time, Rhubarb viseme A..H/X) is shifted by `Cue.start_s` into absolute
`MouthCue`s, visemes mapped to our mouth sprites via `animate.yaml viseme_map` (null = closed,
no overlay). No binary → stub A/B/C every `stub_viseme_step_s` + warning.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

from storyforge.core import vocab
from storyforge.core.config import AnimateConfig
from storyforge.produce.timeline import SentenceClip, Timeline

log = logging.getLogger(__name__)

STUB_CYCLE = ("A", "B", "C")


class LipsyncError(RuntimeError):
    pass


@dataclass(frozen=True)
class MouthCue:
    scene_idx: int
    char: str
    start_s: float  # absolute on the audio axis
    end_s: float
    viseme: str  # sprite A..F (mapped)


def find_rhubarb(cfg_bin: str | None) -> str | None:
    """Order: animate.yaml → RHUBARB_BIN environment variable → PATH. Configured path that does not exist → None + warning."""
    for src, cand in (("animate.yaml", cfg_bin), ("RHUBARB_BIN", os.environ.get("RHUBARB_BIN"))):
        if cand:
            if Path(cand).is_file():
                return cand
            log.warning("rhubarb: %s points to %s but there is no file", src, cand)
    return shutil.which("rhubarb")


def parse_tsv(text: str) -> list[tuple[float, str]]:
    """`-f tsv`: each line `<seconds>\t<viseme>`; the time is when the viseme STARTS, the last line X = end."""
    out: list[tuple[float, str]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        t, v = line.split("\t")
        out.append((float(t), v.strip()))
    return out


def intervals(events: list[tuple[float, str]], duration: float) -> list[tuple[float, float, str]]:
    out: list[tuple[float, float, str]] = []
    for i, (t, v) in enumerate(events):
        end = events[i + 1][0] if i + 1 < len(events) else duration
        if end > t:
            out.append((t, end, v))
    return out


def run_rhubarb(bin_path: str, wav: Path) -> list[tuple[float, str]]:
    cmd = [bin_path, "-f", "tsv", "--recognizer", "phonetic", "--machineReadable", str(wav)]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=False)
    if proc.returncode != 0:
        raise LipsyncError(f"rhubarb failed (code {proc.returncode}) on {wav.name}:\n{proc.stderr[-2000:]}")
    return parse_tsv(proc.stdout)


def stub_visemes(duration: float, step: float) -> list[tuple[float, float, str]]:
    out: list[tuple[float, float, str]] = []
    t, i = 0.0, 0
    while t < duration:
        out.append((round(t, 6), round(min(t + step, duration), 6), STUB_CYCLE[i % len(STUB_CYCLE)]))
        t = round(t + step, 6)
        i += 1
    return out


def mouth_cues(
    timeline: Timeline, clips: list[SentenceClip], cfg: AnimateConfig, *, stub: bool, out_json: Path | None = None,
) -> list[MouthCue]:
    """Mouth cues for every dialogue line. `clips` in the same order as `timeline.cues` (plan_timeline keeps the order)."""
    if len(clips) != len(timeline.cues):
        raise LipsyncError(f"{len(clips)} clips but {len(timeline.cues)} cues")
    bin_path = None if stub else find_rhubarb(cfg.rhubarb_bin)
    if not stub and bin_path is None:
        log.warning("no rhubarb (RHUBARB_BIN/PATH) → stub A/B/C lip-sync — this video is for preview only")
    out: list[MouthCue] = []
    for cue, clip in zip(timeline.cues, clips):
        if cue.speaker == vocab.NARRATOR:
            continue
        dur = cue.end_s - cue.start_s
        if bin_path is None:
            iv = stub_visemes(dur, cfg.stub_viseme_step_s)
        else:
            iv = intervals(run_rhubarb(bin_path, clip.path), dur)
        for s, e, v in iv:
            sprite = cfg.viseme_map.get(v)
            if sprite is None:
                continue
            out.append(MouthCue(cue.scene_idx, cue.speaker, round(cue.start_s + s, 6), round(cue.start_s + min(e, dur), 6), sprite))
    if out_json is not None:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps([asdict(c) for c in out], ensure_ascii=False, indent=2), encoding="utf-8")
    return out
```

Add a line to `.env.example`:

```
# Rhubarb Lip Sync (MIT) — lip-sync for gems-cutout. Leave empty = search PATH; absent = stub
RHUBARB_BIN=
```

- [ ] **Step 5: Run the tests**

Run: `python -m pytest tests/test_lipsync.py -v`
Expected: PASS.

- [ ] **Step 6: ruff + commit**

```bash
ruff check storyforge/ tests/
git add storyforge/animate/lipsync.py tests/test_lipsync.py tests/fixtures/rhubarb-sample.tsv .env.example
git commit -F .superpowers/sdd/task-4-commit.txt   # "animate/lipsync: Rhubarb TSV → MouthCue along the timeline; stub A/B/C; map viseme → sprite"
```

---

### Task 5: `animate/compose.py` — one `filter_complex` per scene, run in parallel

**Files:**
- Create: `storyforge/animate/compose.py`
- Test: `tests/test_compose.py` (pure + one small e2e that needs ffmpeg)

**Interfaces:**
- Consumes: `layout.place/sprite_size/canvas_size/even`, `presets.*`, `keying.hflip_anchor`, `MouthCue`, `PoseAsset`, `MouthSet`, `Background`, `assemble.ScenePlan`, `SceneSpan`, `Cue`, `SentenceClip`, `AnimateConfig`, `StyleConfig` (already `for_format`), `GemsStyleCfg` (canvas colour = first palette), `run_ffmpeg`, `probe_video`.
- Produces:
  - `Layer(char, pose_png: Path, w, h, x_expr, y_expr, rotate_expr: str | None, mouth_png: dict[str, Path], mouth_w, mouth_h, mouth_dx, mouth_dy, mouth_windows: dict[str, list[tuple[float,float]]])`;
  - `SceneJob(idx, out_path, vlen, fps, output, canvas, bg_path, bg_color, layers, quad: dict[str,str], crf)`;
  - `prepare_sprite(src: Path, size: tuple[int,int], flip: bool, dst: Path) -> Path` (Pillow LANCZOS, writes if missing or the size differs);
  - `build_scene_job(k, scene, plan, span, timeline, clips, mouth_cues, bgs, poses, mouths, style, gems, acfg, sprites_dir, out_dir) -> SceneJob` (`video_start = span.start_s − (xfade/2 if k>0 else 0)`);
  - `scene_filter(job) -> tuple[list[str], str]` (`-i` args in order, and the filter string with the final label `[vout]`);
  - `compose_scene(job, log_dir) -> Path`; `compose_all(jobs, workers, log_dir) -> list[Path]` (`ThreadPoolExecutor`, keeps order, any error propagates);
  - `extract_frame(video: Path, t: float, dst: Path) -> Path`.

- [ ] **Step 1: Failing test** — create `tests/test_compose.py`:

```python
"""compose: pure job and filter_complex building; one small e2e running real ffmpeg."""

import json
from pathlib import Path

import pytest
from PIL import Image

from storyforge.animate import compose, lipsync
from storyforge.core.config import load_animate, load_style
from storyforge.core.media import probe_video
from storyforge.ingest.script_parser import load_script
from storyforge.produce import assemble
from storyforge.produce.gems_assets import Background, MouthSet, PoseAsset
from storyforge.produce.timeline import Cue, SceneSpan, SentenceClip, Timeline

ROOT = Path(__file__).resolve().parents[1]
ACFG = load_animate()


@pytest.fixture
def world(tmp_path):
    style = load_style()
    gems = style.gems("gems-cutout")
    script = load_script(ROOT / "tests" / "fixtures" / "gems-script.json")
    st = style.for_format("vertical").model_copy(update={"render": style.for_format("vertical").render.model_copy(update={"fps": 10})})
    # fake assets: 108×192 background, 200×400 RGBA pose, 60×30 mouth
    bgs = []
    for sc in script.scenes:
        p = tmp_path / f"bg_{sc.idx:02d}.png"
        Image.new("RGB", (108, 192), (200, 150, 80)).save(p)
        bgs.append(Background(sc.idx, p, "p", 1, 0))
    poses, mouths = {}, {}
    for char in ("co-be", "soi", "ba"):
        d = tmp_path / char
        d.mkdir()
        for pose in ("walking", "standing", "leaning", "sitting"):
            img = Image.new("RGBA", (200, 400), (0, 0, 0, 0))
            img.paste((120, 80, 40, 255), (40, 20, 160, 380))
            img.save(d / f"{pose}.png")
            poses[(char, pose)] = PoseAsset(char, pose, d / f"{pose}.raw.png", d / f"{pose}.png", d / f"{pose}.json", (0.5, 0.15), 0.25, 1, 0)
        cells = {}
        for k in "ABCDEF":
            m = Image.new("RGBA", (60, 30), (0, 0, 0, 0))
            m.paste((60, 20, 20, 255), (10, 5, 50, 25))
            m.save(d / f"mouth_{k}.png")
            cells[k] = d / f"mouth_{k}.png"
        mouths[char] = MouthSet(char, d / "grid.png", cells, 1, 0)
    clips = [
        SentenceClip(1, 0, "a.", 1.0, tmp_path / "1.wav"), SentenceClip(1, 1, "b.", 1.0, tmp_path / "2.wav"),
        SentenceClip(2, 0, "c.", 1.0, tmp_path / "3.wav"), SentenceClip(2, 1, "d?", 1.0, tmp_path / "4.wav", "soi", 1),
        SentenceClip(2, 2, "e.", 1.0, tmp_path / "5.wav", "co-be", 2), SentenceClip(2, 3, "f.", 1.0, tmp_path / "6.wav", "co-be", 2),
        SentenceClip(3, 0, "g.", 2.0, tmp_path / "7.wav", "ba", 0),
    ]
    cues = [
        Cue(1, 0, "a.", 0.5, 1.5), Cue(1, 1, "b.", 1.85, 2.85), Cue(2, 0, "c.", 3.65, 4.65),
        Cue(2, 1, "d?", 5.1, 6.1, "soi"), Cue(2, 2, "e.", 6.55, 7.55, "co-be"), Cue(2, 3, "f.", 7.9, 8.9, "co-be"),
        Cue(3, 0, "g.", 9.7, 11.7, "ba"),
    ]
    tl = Timeline(cues=cues, scenes=[SceneSpan(1, 0, 3.25), SceneSpan(2, 3.25, 9.3), SceneSpan(3, 9.3, 12.7)], total_s=12.7)
    mc = lipsync.mouth_cues(tl, clips, ACFG, stub=True)
    plans = assemble.plan_scenes(tl, st)
    return dict(script=script, style=st, gems=gems, bgs=bgs, poses=poses, mouths=mouths, clips=clips, tl=tl, mc=mc, plans=plans, tmp=tmp_path)


def _job(w, k):
    sc = w["script"].scenes[k]
    return compose.build_scene_job(
        k, sc, w["plans"][k], w["tl"].scenes[k], w["tl"], w["clips"], w["mc"], w["bgs"], w["poses"], w["mouths"],
        w["style"], w["gems"], ACFG, w["tmp"] / "sprites", w["tmp"] / "scenes",
    )


def test_job_geometry_and_defaults(world):
    job = _job(world, 1)  # scene 2: co-be standing on the left, wolf leaning on the right with enter_right, camera hold
    assert job.canvas == (1296, 2304) and job.fps == 10 and job.crf == ACFG.crf
    assert abs(job.vlen - world["plans"][1].video_len_s) < 1e-9
    assert [layer.char for layer in job.layers] == ["co-be", "soi"]
    cb, soi = job.layers
    assert cb.h == 806 and soi.h == 960  # mid 0.42·1920, near 0.50·1920
    assert Image.open(cb.pose_png).size == (cb.w, cb.h)
    assert "sin(2*PI*" in cb.y_expr and "between(t," in cb.y_expr  # speaking → bob with window
    assert soi.x_expr.startswith("1296.000+")  # enter_right from the right edge of the canvas
    assert soi.rotate_expr is None  # only the `lean` motion rotates; the leaning pose is a pre-drawn image
    assert job.quad["x0"] == "108.000"  # hold


def test_job_flip_and_mouth_anchor(world):
    job = _job(world, 1)
    cb, soi = job.layers
    # girl on the left is not flipped: anchor x = 0.5·w; wolf on the right is flipped: anchor x = (1−0.5)·w = 0.5·w
    assert cb.mouth_dx == round(0.5 * cb.w - cb.mouth_w / 2, 3)
    assert cb.mouth_w == compose.even(0.25 * cb.w)
    assert set(cb.mouth_windows) <= set("BCDEF") and all(cb.mouth_windows.values())
    # local window: co-be's cue starts at 6.55 absolute; scene 2's video starts at 3.25 − 0.25 = 3.0
    first = min(s for wins in cb.mouth_windows.values() for s, _ in wins)
    assert abs(first - (6.55 + 0.15 - 3.0)) < 1e-6


def test_scene_filter_shape(world):
    job = _job(world, 1)
    inputs, graph = compose.scene_filter(job)
    assert inputs[:2] == ["-f", "lavfi"] and "color=c=0x" in inputs[3]
    assert inputs.count("-i") == 2 + len(job.layers) + sum(len(layer.mouth_windows) for layer in job.layers)
    assert graph.count("overlay=") == 1 + len(job.layers) + sum(len(layer.mouth_windows) for layer in job.layers)
    assert "perspective=x0='108.000'" in graph and graph.endswith("[vout]")
    assert "enable='between(t," in graph and "eval=frame" in graph
    assert "scale=1080:1920" in graph and "format=yuv420p" in graph


def test_camera_default_alternates_and_exit(world):
    j0, j2 = _job(world, 0), _job(world, 2)
    assert "on/" in j0.quad["x0"] and j0.quad["x0"] != j2.quad["x0"]  # push_in vs pull_out
    assert j2.layers[0].rotate_expr is None


def test_compose_scene_renders_correct_length(world):
    job = _job(world, 1)
    inputs, graph = compose.scene_filter(job)
    out = compose.compose_scene(job, world["tmp"] / "logs")
    info = probe_video(out)
    assert (info["width"], info["height"]) == (1080, 1920)
    assert abs(info["duration"] - job.vlen) < 0.15
    frame = compose.extract_frame(out, job.vlen / 2, world["tmp"] / "mid.png")
    assert Image.open(frame).size == (1080, 1920)


def test_compose_all_keeps_order_and_propagates_errors(world, monkeypatch):
    jobs = [_job(world, k) for k in range(3)]
    monkeypatch.setattr(compose, "compose_scene", lambda job, log_dir: job.out_path)
    assert compose.compose_all(jobs, 2, world["tmp"] / "logs") == [j.out_path for j in jobs]

    def boom(job, log_dir):
        raise RuntimeError("fake ffmpeg error")

    monkeypatch.setattr(compose, "compose_scene", boom)
    with pytest.raises(RuntimeError, match="fake ffmpeg error"):
        compose.compose_all(jobs, 2, world["tmp"] / "logs")
```

- [ ] **Step 2: Run, confirm it fails**

Run: `python -m pytest tests/test_compose.py -v`
Expected: FAIL `ModuleNotFoundError`.

- [ ] **Step 3: Create `storyforge/animate/compose.py`**

```python
"""Assemble ONE gems-cutout scene with one `filter_complex` (spec section 5, `compose.py`; D-035).

Graph: colour canvas (lavfi) → background covering the canvas → each character (RGBA sprite already prescaled with Pillow,
position by preset, may rotate) → mouth sprites (enabled by viseme windows, position = character
expression + anchor) → camera perspective (D-028) → scale to frame → yuv420p. Written via
`-filter_complex_script` because hundreds of mouth cues make the string very long.

Local time: scene k's video has length `ScenePlan.video_len_s`, starting at `span.start_s − xfade/2`
(k > 0) — the same table as xfade in assemble, so absolute cue minus `video_start` is correct.
"""

from __future__ import annotations

import logging
import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from storyforge.animate import layout, presets
from storyforge.animate.keying import hflip_anchor
from storyforge.animate.layout import even
from storyforge.animate.lipsync import MouthCue
from storyforge.core import vocab
from storyforge.core.config import AnimateConfig, GemsStyleCfg, StyleConfig
from storyforge.core.media import run_ffmpeg
from storyforge.ingest.script_parser import Scene
from storyforge.produce.assemble import ScenePlan
from storyforge.produce.gems_assets import Background, MouthSet, PoseAsset
from storyforge.produce.timeline import SceneSpan, SentenceClip, Timeline

log = logging.getLogger(__name__)


@dataclass
class Layer:
    char: str
    pose_png: Path  # RGBA, prescaled (and flipped if needed)
    w: int
    h: int
    x_expr: str
    y_expr: str
    rotate_expr: str | None
    mouth_png: dict[str, Path]  # viseme → prescaled/flipped sprite
    mouth_w: int
    mouth_h: int
    mouth_dx: float  # mouth sprite's top-left corner relative to the pose's top-left corner
    mouth_dy: float
    mouth_windows: dict[str, list[tuple[float, float]]] = field(default_factory=dict)  # viseme → local windows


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
    crf: int


def prepare_sprite(src: Path, size: tuple[int, int], flip: bool, dst: Path) -> Path:
    """Prescale with Pillow (LANCZOS) to the exact target size, flip if needed. Cached by size."""
    if dst.exists():
        with Image.open(dst) as im:
            if im.size == size:
                return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        out = im.convert("RGBA").resize(size, Image.Resampling.LANCZOS)
        if flip:
            out = out.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        out.save(dst, "PNG")
    return dst


def _windows_for(char: str, scene_idx: int, timeline: Timeline, video_start: float) -> list[tuple[float, float]]:
    return [(c.start_s - video_start, c.end_s - video_start) for c in timeline.cues if c.scene_idx == scene_idx and c.speaker == char]


def _line_starts(char: str, scene_idx: int, timeline: Timeline, clips: list[SentenceClip], video_start: float) -> list[float]:
    seen: set[int] = set()
    out: list[float] = []
    for cue, clip in zip(timeline.cues, clips):
        if cue.scene_idx == scene_idx and cue.speaker == char and clip.line_idx not in seen:
            seen.add(clip.line_idx)
            out.append(cue.start_s - video_start)
    return out


def build_scene_job(
    k: int, scene: Scene, plan: ScenePlan, span: SceneSpan, timeline: Timeline, clips: list[SentenceClip],
    mouth_cues: list[MouthCue], bgs: list[Background], poses: dict[tuple[str, str], PoseAsset], mouths: dict[str, MouthSet],
    style: StyleConfig, gems: GemsStyleCfg, acfg: AnimateConfig, sprites_dir: Path, out_dir: Path,
) -> SceneJob:
    output = tuple(style.render.output)
    canvas = layout.canvas_size(output, acfg.canvas_scale)
    fps = style.render.fps
    xfade = style.ken_burns.xfade_s if len(timeline.scenes) > 1 else 0.0
    video_start = span.start_s - (xfade / 2 if k > 0 else 0.0)
    vlen = plan.video_len_s
    fmt = style.render.format
    speaking = {c.speaker for c in timeline.cues if c.scene_idx == scene.idx and c.speaker != vocab.NARRATOR}
    bg = next(b for b in bgs if b.idx == scene.idx)

    layers: list[Layer] = []
    for ch in scene.chars:
        pose = poses[(ch.id, ch.pose)]
        pl = layout.place(ch, fmt, output, acfg)
        with Image.open(pose.path) as im:
            w, h = layout.sprite_size(im.size, pl.height)
        png = prepare_sprite(pose.path, (w, h), pl.flip, sprites_dir / f"{ch.id}-{ch.pose}-{fmt}{'-flip' if pl.flip else ''}.png")
        x0, y0 = pl.top_left(w, h)
        motion = ch.motion or presets.default_motion(ch.id in speaking)
        talk = _windows_for(ch.id, scene.idx, timeline, video_start)
        x_expr, y_expr = presets.char_xy(motion, x0, y0, w, canvas[0], vlen, talk, _line_starts(ch.id, scene.idx, timeline, clips, video_start), acfg.motions)
        camera = scene.camera or presets.default_camera(k)
        off = presets.camera_pan_offset_t(camera, vlen, output, canvas, acfg.camera)
        if off != "0" and pl.parallax != 1.0:
            x_expr = f"{x_expr}-{pl.parallax - 1:.3f}*{off}"
        # mouth: anchored to the pose (flipped → x = 1 − x), width from mouth_width
        mx = hflip_anchor(pose.mouth_center[0]) if pl.flip else pose.mouth_center[0]
        my = pose.mouth_center[1]
        mw = even(pose.mouth_width * w)
        mset = mouths[ch.id]
        with Image.open(mset.cells["A"]) as im:
            mh = even(mw * im.size[1] / im.size[0])
        mouth_png = {
            key: prepare_sprite(p, (mw, mh), pl.flip, sprites_dir / f"{ch.id}-mouth_{key}-{mw}{'-flip' if pl.flip else ''}.png")
            for key, p in mset.cells.items()
        }
        windows: dict[str, list[tuple[float, float]]] = {}
        for mc in mouth_cues:
            if mc.scene_idx == scene.idx and mc.char == ch.id:
                windows.setdefault(mc.viseme, []).append((round(mc.start_s - video_start, 3), round(mc.end_s - video_start, 3)))
        layers.append(Layer(
            ch.id, png, w, h, x_expr, y_expr, presets.char_rotate(motion, acfg.motions),
            mouth_png, mw, mh, round(mx * w - mw / 2, 3), round(my * h - mh / 2, 3), windows,
        ))

    camera = scene.camera or presets.default_camera(k)
    quad = presets.camera_quad(camera, plan.frames, output, canvas, acfg.camera)
    out_dir.mkdir(parents=True, exist_ok=True)
    return SceneJob(
        idx=scene.idx, out_path=out_dir / f"{scene.idx:02d}.mp4", vlen=vlen, fps=fps, output=output, canvas=canvas,
        bg_path=bg.path, bg_color=_palette_bg(gems),
        layers=layers, quad=quad, crf=acfg.crf,
    )


def _palette_bg(gems: GemsStyleCfg) -> str:
    """Canvas colour that shows where the background does not cover (never happens since the background is scaled to cover) — the lightest of the first palette."""
    return gems.palettes[0].colors[-1].lstrip("#")


def _q(expr: str) -> str:
    return f"'{expr}'"


def scene_filter(job: SceneJob) -> tuple[list[str], str]:
    """Return (-i args in order, filter_complex). Input 0 = colour canvas, 1 = background, 2.. = poses then mouth sprites."""
    cw, ch = job.canvas
    w, h = job.output
    inputs: list[str] = ["-f", "lavfi", "-i", f"color=c=0x{job.bg_color}:s={cw}x{ch}:r={job.fps}:d={job.vlen:.3f}"]
    inputs += ["-loop", "1", "-framerate", str(job.fps), "-t", f"{job.vlen:.3f}", "-i", str(job.bg_path)]
    parts: list[str] = [
        "[0:v]format=rgba[base]",
        f"[1:v]scale={cw}:{ch}:force_original_aspect_ratio=increase:flags=lanczos,crop={cw}:{ch},format=rgba[bg]",
        "[base][bg]overlay=0:0:format=auto[l0]",
    ]
    n = 2
    cur = "[l0]"
    step = 1
    for layer in job.layers:
        inputs += ["-loop", "1", "-framerate", str(job.fps), "-t", f"{job.vlen:.3f}", "-i", str(layer.pose_png)]
        src = f"[{n}:v]"
        n += 1
        x, y = layer.x_expr, layer.y_expr
        if layer.rotate_expr:
            d = even(math.hypot(layer.w, layer.h))
            parts.append(f"{src}format=rgba,rotate=a={_q(layer.rotate_expr)}:c=none:ow={d}:oh={d}[s{step}]")
            x = f"({x})-{(d - layer.w) / 2:.3f}"
            y = f"({y})-{(d - layer.h) / 2:.3f}"
            src = f"[s{step}]"
        else:
            parts.append(f"{src}format=rgba[s{step}]")
            src = f"[s{step}]"
        out = f"[l{step}]"
        parts.append(f"{cur}{src}overlay=x={_q(x)}:y={_q(y)}:eval=frame:format=auto{out}")
        cur = out
        step += 1
        for viseme, wins in sorted(layer.mouth_windows.items()):
            inputs += ["-loop", "1", "-framerate", str(job.fps), "-t", f"{job.vlen:.3f}", "-i", str(layer.mouth_png[viseme])]
            msrc = f"[{n}:v]"
            n += 1
            parts.append(f"{msrc}format=rgba[m{step}]")
            mx = f"({layer.x_expr})+{layer.mouth_dx:.3f}"
            my = f"({layer.y_expr})+{layer.mouth_dy:.3f}"
            out = f"[l{step}]"
            parts.append(f"{cur}[m{step}]overlay=x={_q(mx)}:y={_q(my)}:enable={_q(presets.windows_expr(wins))}:eval=frame:format=auto{out}")
            cur = out
            step += 1
    q = job.quad
    parts.append(
        f"{cur}format=yuv444p,perspective=x0={_q(q['x0'])}:y0={_q(q['y0'])}:x1={_q(q['x1'])}:y1={_q(q['y1'])}"
        f":x2={_q(q['x2'])}:y2={_q(q['y2'])}:x3={_q(q['x3'])}:y3={_q(q['y3'])}:interpolation=cubic:eval=frame,"
        f"scale={w}:{h}:flags=lanczos,setsar=1,format=yuv420p[vout]"
    )
    return inputs, ";\n".join(parts)


def compose_scene(job: SceneJob, log_dir: Path) -> Path:
    inputs, graph = scene_filter(job)
    log_dir.mkdir(parents=True, exist_ok=True)
    script = log_dir / f"scene-{job.idx:02d}.filter.txt"
    script.write_text(graph, encoding="utf-8")
    args = [
        *inputs,
        "-filter_complex_script", str(script),
        "-map", "[vout]", "-an",
        "-c:v", "libx264", "-crf", str(job.crf), "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(job.fps), "-t", f"{job.vlen:.3f}",
        str(job.out_path),
    ]
    job.out_path.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(args, log_path=log_dir / f"scene-{job.idx:02d}.ffmpeg.log")
    return job.out_path


def compose_all(jobs: list[SceneJob], workers: int, log_dir: Path) -> list[Path]:
    """Run ffmpeg per scene in parallel; keeps order; any scene's error propagates (no video with missing scenes)."""
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        futures = [ex.submit(compose_scene, job, log_dir) for job in jobs]
        return [f.result() for f in futures]


def extract_frame(video: Path, t: float, dst: Path) -> Path:
    """One PNG frame at t (seconds) — the G1 assembled-frame tier checks the middle frame of the scene."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(["-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", str(dst)])
    return dst
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest tests/test_compose.py -v`
Expected: 6 tests PASS (the e2e `test_compose_scene_renders_correct_length` needs ffmpeg — it must run, not skip). If ffmpeg reports a filter syntax error, read `logs/scene-02.ffmpeg.log`: usually it is the quoting around an expression containing `,` or `:` — every expression is wrapped in `'…'`; `enable` must be wrapped too. If `perspective` rejects an expression containing `on`: it is the engine assemble already uses — compare with `_perspective` in `assemble.py`.

- [ ] **Step 5: ruff + commit**

```bash
ruff check storyforge/ tests/
git add storyforge/animate/compose.py tests/test_compose.py
git commit -F .superpowers/sdd/task-5-commit.txt   # "animate/compose: one filter_complex per scene — background, characters, mouths, camera parallax; run in parallel"
```

---

### Task 6: `assemble` takes scene videos

**Files:**
- Modify: `storyforge/produce/assemble.py:219-268` (`build_filter_graph`), `:270-340` (`assemble`)
- Test: `tests/test_produce_pure.py`

**Interfaces:**
- Produces: `build_filter_graph(plans, style, ass_path, fonts_dir, *, voice_input, music_input, total_s, measured=None, scene_videos: bool = False)` — with `scene_videos`, each scene's part is `[i:v]trim=duration={vlen:.3f},setpts=PTS-STARTPTS,fps={fps},format=yuv420p[v{i}]` instead of Ken Burns; xfade/subtitles/audio unchanged; `assemble(inputs, voice_wav, music_wav, ass_path, timeline, style, out_mp4, work_dir, *, scene_videos: bool = False)` — for video: `-i` without `-loop`; check each video ≥ `video_len_s − 0.05` with `probe_video` before building (`AssembleError` if short); `render_log.json` adds `"scene_videos": [...]` when used.

- [ ] **Step 1: Failing test** — add to `tests/test_produce_pure.py` (next to the assemble tests):

```python
def test_build_filter_graph_scene_videos_uses_trim_not_kenburns():
    style = load_style().for_format("vertical")
    plans = assemble.plan_scenes(_timeline([4.0, 5.0]), style)
    g = assemble.build_filter_graph(plans, style, Path("s.ass"), Path("f"), voice_input=2, music_input=3, total_s=9.0, scene_videos=True)
    assert f"[0:v]trim=duration={plans[0].video_len_s:.3f},setpts=PTS-STARTPTS,fps={style.render.fps},format=yuv420p[v0]" in g
    assert "perspective=" not in g and "zoompan" not in g
    assert "xfade=transition=fade" in g and "subtitles=filename=" in g and "[aout]" in g


def test_assemble_rejects_short_scene_video(tmp_path, monkeypatch):
    style = load_style().for_format("vertical")
    tl = _timeline([4.0, 5.0])
    monkeypatch.setattr(assemble, "probe_video", lambda p: {"width": 1080, "height": 1920, "duration": 1.0, "fps": 25})
    monkeypatch.setattr(assemble, "measure_loudness", lambda *a, **k: {"measured_I": -20, "measured_TP": -1, "measured_LRA": 5})
    with pytest.raises(assemble.AssembleError, match="shorter than"):
        assemble.assemble([tmp_path / "1.mp4", tmp_path / "2.mp4"], tmp_path / "v.wav", tmp_path / "m.wav", tmp_path / "s.ass", tl, style, tmp_path / "o.mp4", tmp_path, scene_videos=True)
```

- [ ] **Step 2: Run, confirm it fails**

Run: `python -m pytest tests/test_produce_pure.py -k "scene_video" -v`
Expected: FAIL (`scene_videos` is not a parameter).

- [ ] **Step 3: Edit `storyforge/produce/assemble.py`**

`build_filter_graph`: add the parameter `scene_videos: bool = False`; replace the `# --- video: per-scene Ken Burns` block with:

```python
    # --- video: per-scene Ken Burns (images) or assembled scene videos (gems-cutout, D-035)
    fps = style.render.fps
    engine = _perspective if kb.engine == "perspective" else _zoompan
    for i, p in enumerate(plans):
        if scene_videos:
            parts.append(f"[{i}:v]trim=duration={p.video_len_s:.3f},setpts=PTS-STARTPTS,fps={fps},format=yuv420p[v{i}]")
        else:
            parts.append(f"[{i}:v]{engine(p, style)}[v{i}]")
```

`assemble`: rename the first parameter `images` → `inputs` (same position), add `*, scene_videos: bool = False`. After `plans = plan_scenes(...)`:

```python
    if scene_videos:
        for v, p in zip(inputs, plans):
            d = probe_video(v)["duration"]
            if d < p.video_len_s - 0.05:
                raise AssembleError(f"scene video {p.idx} is {d:.2f}s long, shorter than the planned {p.video_len_s:.2f}s")
```

Pass `scene_videos=scene_videos` to `build_filter_graph`. The loop `for img in images: args += ["-i", str(img)]` stays (rename the variable). `render_log.json` gains the key `"scene_videos": [str(v) for v in inputs] if scene_videos else None`. The file's top docstring gains one sentence: gems-cutout feeds in scene videos instead of images (D-035).

- [ ] **Step 4: Run the tests**

Run: `python -m pytest tests/test_produce_pure.py tests/test_render_e2e.py -v`
Expected: PASS (textbook e2e unchanged since the default is `scene_videos=False`).

- [ ] **Step 5: ruff + commit**

```bash
ruff check storyforge/ tests/
git add storyforge/produce/assemble.py tests/test_produce_pure.py
git commit -F .superpowers/sdd/task-6-commit.txt   # "assemble: take scene videos (trim/setpts/fps instead of Ken Burns), check duration — D-035"
```

---

### Task 7: Wire the pipeline — lipsync, compose, assemble video, G1 assembled frames

**Files:**
- Modify: `storyforge/comply/gate_image.py` (`ImageGateDeps.max_attempts`, `build_deps`)
- Modify: `storyforge/produce/pipeline.py` (gems branch: keep `bgs` per format; lang/format loop)
- Test: `tests/test_images_g1.py`, `tests/test_render_e2e.py`

Read `docs/04-CONTENT-RULES.md` before editing `gate_image.py`.

**Interfaces:**
- Produces: `ImageGateDeps.max_attempts: int | None = None` (None → `style.style_check.max_attempts`; 0 → no regeneration, first fail goes to the human queue with reason `gate_image`); `build_deps(..., max_attempts=None)`. Pipeline gems: `work/<lang>/mouth_cues.json`; `work/<lang>/<fmt>/scenes/<idx:02d>.mp4`; `work/<lang>/<fmt>/sprites/`; `work/<lang>/<fmt>/logs/scene-XX.filter.txt`; `work/<lang>/<fmt>/frames/<idx:02d>.png` (middle frame, first lang only when gates are on); `gate_status["g1_frame_passed"][fmt]`.

- [ ] **Step 1: Failing test**

Add to `tests/test_images_g1.py`:

```python
def test_g1_max_attempts_zero_queues_human_without_regeneration(g1, tmp_path):
    script, imgs, sheets, deps, gen = g1(llm=make_vlm(scary_for=(1,)))
    deps.max_attempts = 0
    calls = []
    deps.regenerate = lambda scene, note: calls.append(scene.idx)
    out = gate_image.run(script, imgs, sheets, deps)
    assert out.verdict == "human_queue" and out.attempts == 0 and calls == []
    assert json.loads(out.human_queue_path.read_text(encoding="utf-8"))["reason"] == "gate_image"
```

Add to `tests/test_render_e2e.py` (extend the existing gems stub test `test_stub_render_gems_cutout_builds_assets_and_video` with the following asserts, right after the asset asserts):

```python
    wl = work / "vi"
    mc = json.loads((wl / "mouth_cues.json").read_text(encoding="utf-8"))
    assert {c["char"] for c in mc} == {"soi", "co-be", "ba"} and all(c["viseme"] in "BCDEF" for c in mc)
    scenes_dir = wl / "vertical" / "scenes"
    assert sorted(p.name for p in scenes_dir.glob("*.mp4")) == ["01.mp4", "02.mp4", "03.mp4"]
    assert (wl / "vertical" / "logs" / "scene-02.filter.txt").read_text(encoding="utf-8").count("overlay=") >= 3
    rl = json.loads((wl / "vertical" / "render_log.json").read_text(encoding="utf-8"))
    assert rl["scene_videos"] and len(rl["scene_videos"]) == 3
    info = probe_video(out)
    assert abs(info["duration"] - tl["total_s"]) < 0.25
```

(`tl` is the timeline.json already read in the test; add `from storyforge.core.media import probe_video`.) And in `test_gated_gems_render_runs_both_g1_tiers`: assert `gate_status.json` has `g1_frame_passed.vertical` true, `work/vi/vertical/frames/02.png` exists, and `screenings.jsonl` has ≥ 2 records with `gate=G1, lang=img` (background + assembled frame), the last one with a `text_snapshot` pointing into `frames/`.

- [ ] **Step 2: Run, confirm it fails**

Run: `python -m pytest tests/test_images_g1.py -k max_attempts_zero tests/test_render_e2e.py -k gems -v`
Expected: FAIL (`max_attempts` is not a field; no `mouth_cues.json`/`scenes/`).

- [ ] **Step 3: Edit `storyforge/comply/gate_image.py`**

`ImageGateDeps` gains a final field `max_attempts: int | None = None` with a Vietnamese comment saying: "None = style_check.max_attempts; 0 = no regeneration (gems assembled frame: the assets already passed the asset tier, a fail → human review)". `build_deps(..., max_attempts: int | None = None)` passes it in. In `run`: `max_attempts = deps.max_attempts if deps.max_attempts is not None else deps.style.style_check.max_attempts`.

- [ ] **Step 4: Edit `storyforge/produce/pipeline.py`**

Extra imports: `from storyforge.animate import compose, lipsync` and `load_animate` from config. In the gems branch (the `if gems is not None:` block): replace `image_paths[fmt] = [im.path for im in g1.images]` / `image_paths[fmt] = [b.path for b in bgs]` by storing the backgrounds per format in `gems_bgs: dict[str, list[gems_assets.Background]] = {}` (initialised before the `for fmt` loop): after the frame tier `gems_bgs[fmt] = [Background(im.idx, im.path, im.prompt, im.attempts, im.ladder_step) for im in g1.images]` (with gates on, backgrounds may have been regenerated) and `gems_bgs[fmt] = bgs` (no gates). Keep the `image_paths[fmt] = [b.path for b in gems_bgs[fmt]]` declaration for log compatibility. Add `gate_status["g1_frame_passed"] = dict.fromkeys(formats, False)` and `acfg = load_animate()` next to the other `load_*`.

In the `for lang in langs:` loop after `timeline.to_json(...)`, and in the `for fmt in formats:` loop replace the `assemble.assemble(image_paths[fmt], ...)` call with:

```python
            if gems is None:
                assemble.assemble(image_paths[fmt], voice_wav, music_wav, ass_path, timeline, style, out_mp4, wf)
            else:
                plans = assemble.plan_scenes(timeline, style)
                jobs = [
                    compose.build_scene_job(
                        k, sc, plans[k], timeline.scenes[k], timeline, clips, mcues, gems_bgs[fmt], poses, mouths,
                        style, gems, acfg, wf / "sprites", wf / "scenes",
                    )
                    for k, sc in enumerate(script.scenes)
                ]
                scene_videos = compose.compose_all(jobs, acfg.effective_workers(), wf / "logs")
                log.info("[%s/%s] composing %d scenes (workers=%d)", lang, fmt, len(scene_videos), acfg.effective_workers())
                # G1 assembled-frame tier: middle frame of each scene, once per format (first lang), no regeneration
                if g0deps is not None and lang == langs[0]:
                    frames = [
                        images.SceneImage(j.idx, compose.extract_frame(v, j.vlen / 2, wf / "frames" / f"{j.idx:02d}.png"), by_idx_scene[j.idx].visual_prompt, 0, 0)
                        for j, v in zip(jobs, scene_videos)
                    ]
                    gf = gate_image.run(script, frames, sheets, gate_image.build_deps(
                        g0deps, style, images_cfg, gen, check_colors=False, regenerate=None,
                        style_brief=gems.vlm_brief(palette), regen_hint=gems.regen_hint, max_attempts=0,
                    ))
                    if gf.verdict == "error":
                        raise ConfigError(f"G1 assembled frames ({fmt}) provider error → fail closed, stopping.")
                    if gf.verdict == "human_queue":
                        log.error("G1 assembled frames (%s): frame did not pass → human queue: %s", fmt, gf.human_queue_path)
                        return RenderOutcome("human_queue", script, work, outputs, gate_status, gf.human_queue_path, time.monotonic() - t0)
                    gate_status["g1_frame_passed"][fmt] = True
                assemble.assemble(scene_videos, voice_wav, music_wav, ass_path, timeline, style, out_mp4, wf, scene_videos=True)
```

Before the `for fmt` loop (inside the lang loop, after `timeline.to_json`), add:

```python
        mcues = lipsync.mouth_cues(timeline, clips, acfg, stub=opts.stub_voice, out_json=wl / "mouth_cues.json") if gems is not None else []
        by_idx_scene = {s.idx: s for s in script.scenes}
```

(`clips` is an existing variable — the list of `SentenceClip` in the same order as `timeline.cues`; `align.align_timeline` does not change cue order — check in `align.py`; if it creates a new timeline with re-sorted cues then use the pre-align timeline for lipsync, and say so in the report.) `gate_status.json` written after G1 finishes is currently before the lang loop → write `gate_status.json` once more at the end of `render_story` (before `return RenderOutcome("done", ...)`) to include `g1_frame_passed`; `wf / "gate_status.json"` gains the key `"g1_frame_passed": gate_status["g1_frame_passed"][fmt]`.

`opts.stub_voice` decides stub lip-sync (with silent WAVs Rhubarb is meaningless); real voice + no Rhubarb → `mouth_cues` stubs by itself and warns.

- [ ] **Step 5: Run e2e + all tests**

Run:
```powershell
$env:PYTHONUTF8 = "1"; $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User"); python -m pytest tests/ -v
```
Expected: all PASS, 0 skipped. `git status` shows nothing new in `assets/`. Run by hand and look:

```powershell
python scripts/render_one.py tests/fixtures/gems-script.json --lang vi --format vertical --stub-images --stub-voice --skip-gates --out out/renders/gems-test/gems-vi-animated.mp4 --work-dir out/renders/gems-test/work3 -v
```

Record in the report the assembly time per scene (from the log) and the total.

- [ ] **Step 6: ruff + commit**

```bash
ruff check storyforge/ tests/ scripts/
git add storyforge/comply/gate_image.py storyforge/produce/pipeline.py tests/test_images_g1.py tests/test_render_e2e.py
git commit -F .superpowers/sdd/task-7-commit.txt   # "Gems pipeline: lipsync → compose scenes in parallel → assemble scene videos; G1 assembled frames (no regeneration)"
```

---

### Task 8: Docs — 01-SPEC step 06, D-035, Rhubarb in 06-COPYRIGHT

**Files:**
- Modify: `docs/01-SPEC.md` (step 06), `docs/DECISIONS.md` (D-035), `docs/06-COPYRIGHT.md`, `CLAUDE.md` ("Known pitfalls" + run commands)

- [ ] **Step 1: `docs/01-SPEC.md` step 06** — add a paragraph after the Ken Burns part:

```markdown
**gems-cutout (D-035).** Each scene is ONE ffmpeg command, ONE `filter_complex` (written to a file, `-filter_complex_script`):
colour canvas = frame × `animate.yaml canvas_scale` → background covering the canvas → each character (RGBA sprite prescaled with Pillow
by `layout.height`, placed by `layout.x/baseline`, flipped if facing left) with `overlay=x='…':y='…':eval=frame` per the
`motion` preset (`idle`/`bob`/`enter_*`/`exit_*`/`lean`(rotate)/`shake`/`hop`; default: speaking `bob`, the rest
`idle`) → mouth sprites `enable='between(t,s,e)+…'` per `mouth_cues.json` (Rhubarb `--recognizer phonetic` on the WAV
of each dialogue line, mapped by `viseme_map`; no binary → stub A/B/C every 0.15 s) → camera `perspective` (`hold`,
`push_in`, `pull_out`, `pan_left`, `pan_right`; by default alternating push/pull) on the canvas, near/far layers shifting an extra
−(parallax−1)·offset when panning → scale to frame → yuv420p. Scene k's video has length `ScenePlan.video_len_s`, starting at
`span.start_s − xfade/2` (k>0) — the same table as xfade. `workers` scenes are assembled in parallel. Final step: `assemble`
with `scene_videos=True` — `trim/setpts/fps` instead of Ken Burns, the rest (xfade, subtitles, ducking, loudnorm) as
before. G1 assembled-frame tier: the MIDDLE frame of each scene (`enter_*` characters are not yet in frame at t=0), once per format with
the first language, no regeneration — a fail goes to the human queue.
```

- [ ] **Step 2: `docs/DECISIONS.md`** add at the end:

```markdown
## D-035 · gems-cutout: one `filter_complex` for EACH scene and one for the final step; G1 assembled frames check the middle frame
**2026-09-22**
"A single filter_complex" (step 06), for gems-cutout, applies to *each scene* (compose) and to *the final step* (assemble takes the
scene videos). Reasons: parallelism per scene (`ThreadPoolExecutor`, `animate.yaml workers`); hundreds of mouth cues
make the filter string very long — split per scene and write `-filter_complex_script`; re-rendering one broken scene does not rebuild
the whole video. Time sync: each scene video is exactly `ScenePlan.video_len_s` of the xfade table. Lip-sync by
Rhubarb (MIT, external binary, `RHUBARB_BIN`) on the WAV of each dialogue line, visemes mapped to 6 sprites; A/X = closed = no
overlay; no binary → stub + warning. The G1 assembled-frame tier checks the MIDDLE frame of the scene instead of the first frame as in the spec
(`enter_*` characters are not yet in frame at t=0), once per format, no regeneration (the assets already passed the asset tier) →
a fail goes to the human queue. Scene videos live in `work/<lang>/<fmt>/scenes/` instead of `out/renders/.../scenes/`
as in the spec (intermediate, deletable).
*Reconsider if:* assembly time > 60 s/scene at 1080p (lower `canvas_scale` or prescale sprites smaller); Rhubarb
phonetic is clearly off the rhythm of Vietnamese (try `--recognizer pocketSphinx` with an English dialog file for the en build).
```

- [ ] **Step 3: `docs/06-COPYRIGHT.md`** — add the entry "Rhubarb Lip Sync — MIT (Daniel Wolf). Binary called via subprocess, not distributed with the repo; credit the source when packaging."

- [ ] **Step 4: `CLAUDE.md`** — in the "Known pitfalls" section add: "**ffmpeg expressions in overlay/perspective must be wrapped in `'…'`** because they contain `,` and `:`; `perspective` only has `on` (no `t`), `overlay` has `t` — presets.py keeps the two kinds separate." In the "What to run" section add the gems stub render line used in Task 7.

- [ ] **Step 5: Commit**

```bash
git add docs/01-SPEC.md docs/DECISIONS.md docs/06-COPYRIGHT.md CLAUDE.md
git commit -F .superpowers/sdd/task-8-commit.txt   # "docs: step 06 gems-cutout, D-035 filter_complex per scene + G1 middle frame, Rhubarb MIT"
```

---

## After stage 3

- Stage 4: G0 speaker labels in the rubric + `lines` rewriter (waiting for the `comply/` session to commit); `same_palette_max_streak`; migration `stories.palette_key`; G2 with scene videos unchanged.
- Stage 5: rewrite `co-be-quang-khan-do` with `lines`/`background`/`chars`, real render (real Gemini + Chirp + Rhubarb), watch/listen, calibrate `asset_check`, `layout`, presets, voice pool.
- Debt left behind: despill of the magenta fringe; `check_pose` when the magenta has vignetting; pose interpolation between scenes (not done — the cut hides it); `exit_*` + xfade overlap (a character leaves the frame inside the xfade overlap — accepted).
