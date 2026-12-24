# Implementation plan: visible walking, jitter-free frame pacing, characters that stick to the ground

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Characters in gems-cutout videos can walk and the viewer sees the walking, no frame-pacing stutter, standing figures stay alive, and feet touch the ground every frame with a contact shadow.

**Architecture:** All changes are in the frame-planning layer (`animate/motion.py`), PNG sequence drawing (`animate/puppet_render.py`), ground geometry (`animate/ground.py`) and config. No `ffmpeg` changes, nothing in `compose.py` beyond one fps line. The PNG sequence remains the only source of truth for character position and pose; `compose.py` only overlays.

**Tech Stack:** Python 3.12, numpy, Pillow, pydantic (`StrictModel`), pytest, ruff. No new libraries.

Spec: `docs/superpowers/specs/2026-09-23-motion-grounding-design.md`.

## Global Constraints

- Documentation and comments are written in **Vietnamese**; variable names, functions, config keys in English.
- Absolute determinism: use `zlib.crc32`, **never** `hash()`.
- No new dependencies. `scipy` and `skimage` must **not** be used (`scipy` is not in `requirements.txt`, only present because whisperx pulls it in).
- No `moviepy`; ffmpeg is called via `subprocess`.
- Every new config must be a field of a `StrictModel` in `storyforge/core/config.py` (`extra="forbid"`) — an extra YAML key is an error.
- The dev machine has **no ffmpeg on PATH**: every test in this plan must run without ffmpeg. `tests/test_render_e2e.py` will skip, that is normal.
- Run Python with `PYTHONUTF8=1` on a Windows dev machine, otherwise `print` of Vietnamese raises `UnicodeEncodeError`.
- Check commands after each task: `ruff check storyforge/` and `pytest tests/ -q`.
- Commit messages in Vietnamese.

---

## File structure

| File | Responsibility | Task |
|---|---|---|
| `config/style.yaml` | `default_formats` | 1 |
| `config/rig.yaml` | `fps`, `off_canvas_frac`, `shadow`, `layers.idle`, remove `root_bob_frac` | 1, 2, 5, 7 |
| `CLAUDE.md` | pitfall "12 fps overlay 30 fps" no longer true | 1 |
| `storyforge/core/config.py` | `IdleCfg`, `ShadowCfg`, `BodyCfg.foot_bones`, remove `CycleCfg.root_bob_frac` | 1, 4, 5, 7 |
| `storyforge/animate/motion.py` | `_off_x`, `ramp_profile`, `segment_time`, idle layer, stance-foot pinning, `Frame.contact_y` | 2, 3, 4, 5 |
| `storyforge/animate/rig.py` | split pure `fk_matrices` out of `fk(puppet, …)`, `Puppet.tips` | 4 |
| `storyforge/animate/ground.py` | `LazyFloorError`, tighter prompt, `GROUND_PROMPT_VERSION` | 6 |
| `storyforge/animate/puppet_render.py` | `PuppetGeom.from_puppet`, projected shadow, `sequence_box` covers shadow | 4, 7 |
| `storyforge/produce/pipeline.py` | pass `shadow_rgb` down to `render_scene` | 7 |

---

### Task 1: 1:1 frame pacing and horizontal demo default

Two config lines, but they immediately give a render to compare against every later task, so do them first.

**Files:**
- Modify: `config/rig.yaml:6` (`fps: 12`)
- Modify: `config/style.yaml:62` (`default_formats: [vertical]`)
- Modify: `CLAUDE.md` (section "Known pitfalls", last line about 12 fps)
- Modify: `docs/superpowers/specs/2026-09-22-rig-cutout-animation-design.md` (where it says "on twos")
- Test: `tests/test_rig_config.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `RigConfig.fps == StyleConfig.render.fps` becomes an invariant guarded by a test; every later task relies on 25 fps when counting frames.

- [ ] **Step 1: Write the fps invariant test**

Add to the end of `tests/test_rig_config.py`:

```python
def test_rig_fps_matches_render_fps():
    """The character PNG sequence must share the video's fps: with a non-integer ratio ffmpeg holds frames in
        an uneven pattern (12 into 25 gives a repeating 2,2,…,3) and the eye sees that stutter."""
    from storyforge.core.config import load_style

    assert load_rig().fps == load_style().render.fps
```

If `tests/test_rig_config.py` doesn't import `load_rig` yet, check the top of the file and add `from storyforge.core.config import load_rig`.

- [ ] **Step 2: Run the test to see it fail**

```bash
pytest tests/test_rig_config.py::test_rig_fps_matches_render_fps -q
```

Expected: FAIL, `assert 12 == 25`.

- [ ] **Step 3: Fix the config**

`config/rig.yaml` line 6:

```yaml
fps: 25                  # character frames/second — MUST equal render.fps of style.yaml (guarded by test),
                         # with a non-integer ratio ffmpeg holds frames unevenly and it visibly stutters
```

`config/style.yaml` line 62:

```yaml
default_formats: [horizontal]   # render_one --format overrides; horizontal + vi is the demo default
```

- [ ] **Step 4: Rerun the test**

```bash
pytest tests/test_rig_config.py -q
```

Expected: PASS.

- [ ] **Step 5: Update the two documentation spots saying the opposite**

In `CLAUDE.md`, section "Known pitfalls", replace the last line:

```markdown
- **The character PNG sequence runs EXACTLY at `render.fps`** (`rig.yaml fps` = `style.yaml render.fps`, guarded by a test).
    `eof_action=repeat` in `compose.py` is kept only to cover a few leftover ms at scene end, NOT to double
    frames. Before 2026-09-23 the rig ran 12 fps into 25 fps: the 2.083 ratio made ffmpeg hold frames in a
    repeating 2,2,…,3 pattern, visibly stuttering.
```

In `docs/superpowers/specs/2026-09-22-rig-cutout-animation-design.md`, find every place saying `12 fps` or `on twos` and add right below it:

```markdown
> Update 2026-09-23 (`2026-09-23-motion-grounding-design.md` §2.1): the rig runs at 25 fps, 1:1 with
> the video. The "on twos" part above no longer holds.
```

- [ ] **Step 6: Run the whole test suite**

```bash
pytest tests/ -q
```

Expected: PASS. If any test hard-codes `fps == 12` or counts frames at 12 fps, change it to read `load_rig().fps` instead of the constant.

- [ ] **Step 7: Commit**

```bash
git add config/rig.yaml config/style.yaml CLAUDE.md docs/superpowers/specs/2026-09-22-rig-cutout-animation-design.md tests/test_rig_config.py
git commit -m "rig 25 fps 1:1 with video, horizontal demo default

The 12/25 = 2.083 ratio made ffmpeg hold frames in a repeating 2,2,…,3 pattern. Add a test guarding
rig.fps == render.fps so it can't recur. The old pitfall in CLAUDE.md no longer holds."
```

---

### Task 2: Entry path computed from the camera window

**Files:**
- Modify: `storyforge/animate/motion.py` (`_off_x`, `_path`, `plan_char`)
- Modify: `config/rig.yaml` (`off_canvas_frac`)
- Test: `tests/test_motion.py`

**Interfaces:**
- Consumes: `RigConfig.off_canvas_frac`, `plan_char(..., view_w)` already exists.
- Produces: `motion._off_x(side, cfg, height, canvas_w, view_w, half_w) -> float` (adds parameter `view_w` between `canvas_w` and `half_w`); `motion._path(spec, body, cfg, height, canvas_w, view_w, half_w) -> tuple[list[_Segment], float]`.

- [ ] **Step 1: Write a test showing the anchor is the window, not the canvas**

Add to `tests/test_motion.py`:

```python
def test_off_x_is_anchored_on_camera_window():
    """A character starts outside the CAMERA WINDOW edge, not outside the canvas edge: the canvas is wider than
        the frame only so the camera can pan/zoom; anchoring on the canvas puts half the walk out of view."""
    canvas_w, view_w, half_w, height = 1200.0, 1000.0, 200.0, 800.0
    off = RCFG.off_canvas_frac * height + half_w
    assert motion._off_x("left", RCFG, height, canvas_w, view_w, half_w) == pytest.approx(100.0 - off)
    assert motion._off_x("right", RCFG, height, canvas_w, view_w, half_w) == pytest.approx(1100.0 + off)


def test_walk_in_is_mostly_inside_view():
    """≥ 90 % of a walk_in distance must be inside the camera window (the character appears when the drawing edge
        crosses the window edge). Before 2026-09-23 only 51 %."""
    canvas_w, view_w, half_w = 1296.0, 1080.0 / 1.0, 200.0
    lo = (canvas_w - view_w) / 2
    s = spec(pose="walking", motion="enter_left", vlen=8.0)
    frames = motion.plan_char(s, HUM, RCFG, GEOM, flat_ground, canvas_w, view_w)
    xs = [f.x for f in frames]
    total = sum(abs(b - a) for a, b in pairwise(xs))
    seen = sum(abs(b - a) for a, b in pairwise(xs) if max(a, b) + half_w > lo)
    assert total > 0 and seen / total >= 0.90
```

- [ ] **Step 2: Run the test to see it fail**

```bash
pytest tests/test_motion.py -q -k "off_x_is_anchored or inside_view"
```

Expected: FAIL — `_off_x() takes 5 positional arguments but 6 were given`.

- [ ] **Step 3: Fix `_off_x` and `_path`**

In `storyforge/animate/motion.py`, replace `_off_x`:

```python
def _off_x(side: str, cfg: RigConfig, height: float, canvas_w: float, view_w: float, half_w: float) -> float:
    """Drawing centre when out of VIEW: the whole drawing (± half_w) is beyond the camera window edge by another
        off_canvas_frac × height. The anchor is the camera window (width view_w, centred on the canvas), NOT
        the canvas: the canvas is wider than the frame only so the camera can pan/zoom; anchoring on the canvas the character
        must cross half the canvas margin before appearing — measured 2026-09-23 horizontal: 612/1240 px of the walk invisible."""
    off = cfg.off_canvas_frac * height + half_w
    return (canvas_w - view_w) / 2 - off if side == "left" else (canvas_w + view_w) / 2 + off
```

Change the `_path` signature and the two `_off_x` calls inside it:

```python
def _path(spec: CharSpec, body: BodyCfg, cfg: RigConfig, height: float, canvas_w: float, view_w: float, half_w: float) -> tuple[list[_Segment], float]:
```

```python
            x_start = _off_x(side, cfg, height, canvas_w, view_w, half_w)
```

```python
            target = _off_x(kind[4:], cfg, height, canvas_w, view_w, half_w)
```

In `plan_char`, at the `_path` call:

```python
    segs, x_start = _path(spec, body, cfg, h_rest, canvas_w, view_w, half_w)
```

- [ ] **Step 4: Rerun the test**

```bash
pytest tests/test_motion.py -q
```

Expected: the `off_x_lay_moc` test PASSes. The `tam_nhin` test may still FAIL because `off_canvas_frac` is still 0.6 — go to the next step.

- [ ] **Step 5: Lower `off_canvas_frac`**

`config/rig.yaml`:

```yaml
off_canvas_frac: 0.1     # out-of-view point = ±0.1 × height beyond the CAMERA WINDOW edge (not the canvas)
```

- [ ] **Step 6: Rerun everything**

```bash
pytest tests/ -q && ruff check storyforge/
```

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add storyforge/animate/motion.py config/rig.yaml tests/test_motion.py
git commit -m "walk_in anchors on the camera window, not the canvas edge

Measured horizontal: the character had to travel 612/1240 px before appearing because _off_x anchored on the
canvas edge (2304 px) while the viewer only sees the centred 1920 px window. 49 % of the walk was invisible.
Also off_canvas_frac 0.6 → 0.1."
```

---

### Task 3: Walk speed with acceleration

**Files:**
- Modify: `storyforge/animate/motion.py` (`_Segment`, `ramp_profile`, `segment_time`, `_path`, `_x_at`)
- Test: `tests/test_motion.py`

**Interfaces:**
- Consumes: `RigConfig.move_ramp_s`.
- Produces:
    - `motion.ramp_profile(u: float, r: float) -> float` — fraction of distance covered (0–1) at time fraction `u ∈ [0, 1]` of the segment, cosine ramps of length `r` (time fraction) at both ends.
    - `motion.segment_time(d: float, v: float, ramp_s: float) -> tuple[float, float]` — `(segment duration, ramp duration)`.
    - `motion._Segment` gains field `ramp: float = 0.0` (seconds).

- [ ] **Step 1: Write the tests**

Add to `tests/test_motion.py`:

```python
def test_ramp_profile_preserves_full_distance():
    """Cosine ramps at both ends: covers exactly 1 unit of distance, symmetric, monotonically increasing."""
    for r in (0.0, 0.1, 0.5):
        assert motion.ramp_profile(0.0, r) == pytest.approx(0.0)
        assert motion.ramp_profile(1.0, r) == pytest.approx(1.0)
        assert motion.ramp_profile(0.5, r) == pytest.approx(0.5)
        vals = [motion.ramp_profile(i / 50, r) for i in range(51)]
        assert all(b >= a - 1e-9 for a, b in pairwise(vals))


def test_segment_time_preserves_distance():
    """T = d/v + ra when the ramp fits; a segment shorter than the ramp gets a ramp of just half the segment."""
    assert motion.segment_time(1000.0, 500.0, 0.3) == (pytest.approx(2.3), pytest.approx(0.3))
    assert motion.segment_time(50.0, 500.0, 0.3) == (pytest.approx(0.2), pytest.approx(0.1))
    assert motion.segment_time(0.0, 500.0, 0.3) == (0.0, 0.0)


def test_velocity_starts_and_ends_at_zero():
    """No snap to full speed within one frame: the speed difference between adjacent frames is bounded by
        2 × v_max × dt / ramp (the upper bound of the cosine ramp derivative is π/2; take 2 for slack)."""
    s = spec(pose="walking", motion="enter_left", vlen=8.0)
    frames = motion.plan_char(s, HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    dt = 1.0 / RCFG.fps
    vel = [abs(b.x - a.x) / dt for a, b in pairwise(frames)]
    vmax = max(vel)
    assert vel[0] < vmax * 0.25
    bound = 2 * vmax * dt / RCFG.move_ramp_s
    assert max(abs(b - a) for a, b in pairwise(vel)) <= bound
```

- [ ] **Step 2: Run the tests to see them fail**

```bash
pytest tests/test_motion.py -q -k "ramp_profile or segment_time or velocity"
```

Expected: FAIL, `module 'storyforge.animate.motion' has no attribute 'ramp_profile'`.

- [ ] **Step 3: Add two pure functions**

In `motion.py`, right below `eval_keys`:

```python
def ramp_profile(u: float, r: float) -> float:
    """Fraction of distance covered (0–1) at time fraction u ∈ [0, 1] of a segment with cosine ramps of length
        r (time fraction) at both ends. r = 0 → linear. Normalised speed: rises over [0, r], equals 1
        over [r, 1−r], falls over [1−r, 1]; its integral is 1 − r so divide by 1 − r."""
    u = min(1.0, max(0.0, u))
    if r <= 0:
        return u
    r = min(r, 0.5)

    def area(x: float) -> float:  # ∫ normalised speed from 0 to x, x ≤ r
        return 0.5 * x - 0.5 * (r / math.pi) * math.sin(math.pi * x / r)

    if u <= r:
        a = area(u)
    elif u <= 1 - r:
        a = area(r) + (u - r)
    else:
        a = (1 - r) - area(1 - u)
    return a / (1 - r)


def segment_time(d: float, v: float, ramp_s: float) -> tuple[float, float]:
    """(segment duration, ramp duration) to cover distance `d` at peak speed `v` with cosine ramps at both ends.
        Distance = v × (T − ra) so T = d/v + ra; a ramp may not exceed half the segment, a short segment
        never reaches peak speed."""
    if d <= 0 or v <= 0:
        return 0.0, 0.0
    flat = d / v
    return (flat + ramp_s, ramp_s) if flat >= ramp_s else (2 * flat, flat)
```

- [ ] **Step 4: Let `_Segment` carry the ramp and `_x_at` use it**

```python
@dataclass
class _Segment:
    t0: float
    t1: float
    x0: float
    x1: float
    ramp: float = 0.0  # seconds, cosine ramp at EACH end of the segment
```

```python
def _x_at(segs: list[_Segment], x_start: float, t: float) -> tuple[float, bool]:
    x = x_start
    for s in segs:
        if t < s.t0:
            return x, False
        if t <= s.t1:
            dur = s.t1 - s.t0
            u = 0.0 if dur <= 0 else (t - s.t0) / dur
            return s.x0 + (s.x1 - s.x0) * ramp_profile(u, 0.0 if dur <= 0 else s.ramp / dur), True
        x = s.x1
    return x, False
```

- [ ] **Step 5: Make `_path` compute duration with `segment_time`**

In `_path`, the `walk_in` branch:

```python
        if kind.startswith("in_"):
            side = kind[3:]
            x_start = _off_x(side, cfg, height, canvas_w, view_w, half_w)
            d = abs(spec.x_rest - x_start)
            dur, ramp = segment_time(d, v, cfg.move_ramp_s)
            if dur > MAX_MOVE_FRAC * spec.vlen:  # entering too slowly: speed up, the ramp shrinks with it
                dur = MAX_MOVE_FRAC * spec.vlen
                ramp = min(ramp, dur / 2)
            segs.append(_Segment(0.0, dur, x_start, spec.x_rest, ramp))
```

In the loop `for t_at, m in sorted(moves, …)`:

```python
        d = abs(target - x_cur)
        dur, ramp = segment_time(d, v, cfg.move_ramp_s)
        if t_at < 0:  # walk_out records no time: ends exactly at scene end
            t0 = max(t_cur, spec.vlen - dur)
        else:
            t0 = max(t_cur, t_at)
        t1 = min(spec.vlen, t0 + dur)
        if t1 - t0 < 0.05 and d > 1:
            raise ValueError(f"{spec.char}: {m} at {t0:.2f}s has no time left in the {spec.vlen:.2f}s scene")
        segs.append(_Segment(t0, t1, x_cur, target, min(ramp, (t1 - t0) / 2)))
```

- [ ] **Step 6: Run the tests**

```bash
pytest tests/ -q && ruff check storyforge/
```

Expected: PASS. If an old test pins the `x` position at a specific time of `walk_in`, it will be off — that is right, update the expected value and record the reason in the test's comment.

- [ ] **Step 7: Commit**

```bash
git add storyforge/animate/motion.py tests/test_motion.py
git commit -m "walk speed uses cosine ramps at both ends instead of instant on/off

The step cycle phase already follows DISTANCE so when speed drops the stride shortens by itself —
nothing more is needed to keep feet from sliding at either end of a segment."
```

---

### Task 4: Pin the stance foot to the ground, remove `root_bob_frac`

The largest task of the plan. It splits FK into a pure function so `motion.py` can use it without bringing a whole `Puppet` (with PIL images) into tests.

**Files:**
- Modify: `storyforge/animate/rig.py` (`Puppet.tips`, `fk_matrices`, `fk`)
- Modify: `storyforge/animate/motion.py` (`PuppetGeom`, `Frame`, `plan_char`)
- Modify: `storyforge/animate/puppet_render.py` (building `PuppetGeom`)
- Modify: `storyforge/core/config.py` (`BodyCfg.foot_bones`, remove `CycleCfg.root_bob_frac`)
- Modify: `config/rig.yaml` (`foot_bones` for 4 bodies, remove `root_bob_frac` from 4 cycles)
- Test: `tests/test_motion.py`, `tests/test_rig.py`

**Interfaces:**
- Consumes: `motion._base_pose`, `rig.rotate_about`, `rig.scale_about`, `rig.translate`, `rig.apply`.
- Produces:
  - `rig.fk_matrices(parents: dict[str, str | None], pivots: dict[str, tuple[float, float]], angles: dict[str, float], flipped: bool, root: str, torso_sy: float = 1.0) -> dict[str, np.ndarray]`
    - `rig.fk(puppet, angles, torso_sy=1.0)` keeps its signature, becomes a wrapper.
    - `rig.Puppet.tips: dict[str, tuple[float, float]]` — the `to` point of each bone, rig px.
    - `motion.PuppetGeom` gains `root: str`, `flipped: bool`, `parents: dict[str, str | None]`, `pivots: dict[str, tuple[float, float]]`, `tips: dict[str, tuple[float, float]]` (required, no defaults).
  - `motion.PuppetGeom.from_puppet(puppet: Puppet) -> PuppetGeom`
    - `motion.Frame` gains `contact_y: float` — canvas px y of the ground where the character stands in that frame (Task 7 uses it to place the shadow).
  - `BodyCfg.foot_bones: list[str]`

- [ ] **Step 1: Write a test for the pure `fk_matrices`**

Add to `tests/test_rig.py`:

```python
def test_fk_matrices_are_pure_and_need_no_puppet():
    """FK runs on plain dicts (parents/pivots) so motion can use it without bringing a whole Puppet
        with PIL images. Rotating a child 90° around its pivot, the parent stays still."""
    import numpy as np

    from storyforge.animate import rig as rig_mod

    parents = {"torso": None, "arm": "torso"}
    pivots = {"torso": (0.0, 0.0), "arm": (10.0, 0.0)}
    m = rig_mod.fk_matrices(parents, pivots, {"arm": 90.0}, flipped=False, root="torso")
    assert rig_mod.apply(m["arm"], 20.0, 0.0) == (pytest.approx(10.0), pytest.approx(10.0))
    assert rig_mod.apply(m["torso"], 5.0, 5.0) == (pytest.approx(5.0), pytest.approx(5.0))
    mf = rig_mod.fk_matrices(parents, pivots, {"arm": 90.0}, flipped=True, root="torso")
    assert rig_mod.apply(mf["arm"], 20.0, 0.0) == (pytest.approx(10.0), pytest.approx(-10.0))
```

- [ ] **Step 2: Run the test to see it fail**

```bash
pytest tests/test_rig.py::test_fk_matrices_are_pure_and_need_no_puppet -q
```

Expected: FAIL, `has no attribute 'fk_matrices'`.

- [ ] **Step 3: Split `fk_matrices` out of `fk`**

In `storyforge/animate/rig.py`, replace the `fk` function with two functions:

```python
def fk_matrices(
    parents: dict[str, str | None], pivots: dict[str, tuple[float, float]], angles: dict[str, float],
    flipped: bool, root: str, torso_sy: float = 1.0,
) -> dict[str, np.ndarray]:
    """Rig px → rig px matrix per bone: world(b) = world(parent) · rotate(pivot_b, angle_b).
        The root also gets scale_y around its pivot (breathing) — children inherit (head, arms bob with the chest).
        PURE function on dicts so `motion.py` can run FK without bringing a whole `Puppet` (with PIL images).
        Angles are canonical (rig faces right); a flipped puppet negates them here, not in motion."""
    sign = -1.0 if flipped else 1.0
    out: dict[str, np.ndarray] = {}

    def world(name: str) -> np.ndarray:
        if name in out:
            return out[name]
        px, py = pivots[name]
        local = rotate_about(px, py, sign * angles.get(name, 0.0))
        if name == root and torso_sy != 1.0:
            local = local @ scale_about(px, py, 1.0, torso_sy)
        parent = parents[name]
        out[name] = (world(parent) @ local) if parent else local
        return out[name]

    for n in parents:
        world(n)
    return out


def fk(puppet: Puppet, angles: dict[str, float], torso_sy: float = 1.0) -> dict[str, np.ndarray]:
    """`fk_matrices` for a built `Puppet`."""
    return fk_matrices(
        {n: p.parent for n, p in puppet.parts.items()}, {n: p.pivot for n, p in puppet.parts.items()},
        angles, puppet.flipped, puppet.root, torso_sy,
    )
```

- [ ] **Step 4: Let `Puppet` carry `tips`**

Add a field to `Puppet` (after `flipped`, before `raw_sha1` so old positional arguments don't shift — putting it **after** `raw_sha1` with an empty default is safer):

```python
    raw_sha1: str = ""
    tips: dict[str, tuple[float, float]] = field(default_factory=dict)  # the `to` point of each bone, rig px
```

Add `from dataclasses import dataclass, field` at the top of the file if missing.

In `build_puppet`, in the `return Puppet(...)` at the end of the function, add a last keyword argument:

```python
        (((1.0 - mx) if flip else mx) * w, my * h), float(meta["mouth_width"]) * w, flip, raw_sha1,
        tips={n: b.b for n, b in bones.items()},
    )
```

- [ ] **Step 5: Run the FK test**

```bash
pytest tests/test_rig.py -q
```

Expected: PASS.

- [ ] **Step 6: Write the stance-foot pinning test**

Add to `tests/test_motion.py`. First replace the `GEOM` constant at the top of the file with a geom that has enough bones to run FK:

```python
# height_rig, feet_dy_rig, ext left/right from pivot, then bone geometry for FK stance-foot pinning.
# Fake rig: hip (0, 0) is the root pivot, knees ±40 px across and 200 px down, ankles another 200 px down.
GEOM = motion.PuppetGeom(
    height_rig=800.0, feet_dy_rig=350.0, ext_left_rig=200.0, ext_right_rig=200.0,
    root="torso", flipped=False,
    parents={"torso": None, "head": "torso", "thigh_near": "torso", "shin_near": "thigh_near",
             "thigh_far": "torso", "shin_far": "thigh_far", "upper_arm_near": "torso",
             "forearm_near": "upper_arm_near", "upper_arm_far": "torso", "forearm_far": "upper_arm_far"},
    pivots={"torso": (0.0, 0.0), "head": (0.0, -150.0), "thigh_near": (0.0, 0.0), "shin_near": (40.0, 200.0),
            "thigh_far": (0.0, 0.0), "shin_far": (-40.0, 200.0), "upper_arm_near": (30.0, -120.0),
            "forearm_near": (60.0, -20.0), "upper_arm_far": (-30.0, -120.0), "forearm_far": (-60.0, -20.0)},
    tips={"torso": (0.0, -150.0), "head": (0.0, -250.0), "thigh_near": (40.0, 200.0), "shin_near": (40.0, 400.0),
          "thigh_far": (-40.0, 200.0), "shin_far": (-40.0, 400.0), "upper_arm_near": (60.0, -20.0),
          "forearm_near": (90.0, 60.0), "upper_arm_far": (-60.0, -20.0), "forearm_far": (-90.0, 60.0)},
)
```

Then add two tests:

```python
def test_stance_foot_stays_grounded_through_walk_cycle():
    """The lowest limb tip must be at the same canvas y every frame while walking — otherwise thighs rotating ±25°
        lift the foot and the character looks like it is skiing."""
    from storyforge.animate import rig as rig_mod

    s = spec(pose="walking", motion="enter_left", vlen=6.0)
    frames = motion.plan_char(s, HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    feet = HUM.foot_bones
    lows = []
    for f in frames:
        m = rig_mod.fk_matrices(GEOM.parents, GEOM.pivots, f.angles, GEOM.flipped, GEOM.root, f.torso_sy)
        low_rig = max(rig_mod.apply(m[b], *GEOM.tips[b])[1] for b in feet)
        lows.append(f.y + (low_rig - GEOM.pivots[GEOM.root][1]) * f.scale)
    assert max(lows) - min(lows) < 1.0


def test_sitting_is_not_dragged_down_by_foot_pinning():
    """Pinning uses the DIFFERENCE from the base pose, so sitting's root_dy keeps its effect."""
    stand = motion.plan_char(spec(pose="standing", vlen=2.0), HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    sit = motion.plan_char(spec(pose="sitting", vlen=2.0), HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    dy = HUM.poses["sitting"].root_dy * flat_ground(0.0)[1]
    assert sit[0].y - stand[0].y == pytest.approx(dy, abs=1.0)


def test_frame_has_contact_y():
    """contact_y = the ground where the character stands, so Task 7 places the shadow correctly."""
    frames = motion.plan_char(spec(vlen=1.0), HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    assert all(f.contact_y == pytest.approx(flat_ground(f.x)[0]) for f in frames)
```

- [ ] **Step 7: Run the tests to see them fail**

```bash
pytest tests/test_motion.py -q -k "stance_foot or sitting_is_not or contact_y"
```

Expected: FAIL — `PuppetGeom` has no `parents`, `BodyCfg` has no `foot_bones`.

- [ ] **Step 8: Add `foot_bones` to config and YAML**

`storyforge/core/config.py`, in `BodyCfg` right below `keypoints`:

```python
    # Bones whose limb tip touches the ground — motion.plan_char pins the lowest one to the ground every frame
    # (replaces the removed cycles.*.root_bob_frac: body bob emerges from leg geometry).
    foot_bones: list[str] = Field(min_length=1)
```

In `BodyCfg._references`, add at the end, before `return self`:

```python
        bad_feet = [b for b in self.foot_bones if b not in self.bones]
        if bad_feet:
            raise ValueError(f"foot_bones {bad_feet} not in bones")
```

Remove `root_bob_frac` from `CycleCfg`:

```python
class CycleCfg(StrictModel):
    cycle_s: float = Field(gt=0)
    stride_frac: float = Field(gt=0)
    keys: dict[str, list[tuple[float, float]]]
```

`config/rig.yaml` — add `foot_bones` next to `keypoints` of each body and delete all 4 `root_bob_frac` lines:

```yaml
  humanoid:
    foot_bones: [shin_near, shin_far]
  humanoid_robe:
    foot_bones: [foot_near, foot_far]
  quadruped:
    foot_bones: [front_near, front_far, back_near, back_far]
  bird:
    foot_bones: [legs]
```

(Put the `foot_bones` line right below `keypoints` of the corresponding body; don't create a new block.)

- [ ] **Step 9: Extend `PuppetGeom` and `Frame`**

In `motion.py`:

```python
@dataclass(frozen=True)
class PuppetGeom:
    """Puppet geometry (rig px) that plan_char needs: drawing height, drawing bottom − root pivot, drawing extent left/right of the pivot,
        and the bone tree (parents/pivots/tips) to run FK stance pinning without bringing a whole `Puppet` with PIL images.
        The script/column `x` is the drawing CENTRE (ext_left + ext_right)/2, not the pivot — the wolf pivots at the shoulder so the body is off by 2/3."""

    height_rig: float
    feet_dy_rig: float
    ext_left_rig: float
    ext_right_rig: float
    root: str
    flipped: bool
    parents: dict[str, str | None]
    pivots: dict[str, tuple[float, float]]
    tips: dict[str, tuple[float, float]]

    @staticmethod
    def from_puppet(p) -> PuppetGeom:
        return PuppetGeom(
            p.height_rig, p.feet_dy_rig, p.ext_left_rig, p.ext_right_rig, p.root, p.flipped,
            {n: part.parent for n, part in p.parts.items()}, {n: part.pivot for n, part in p.parts.items()}, dict(p.tips),
        )
```

```python
@dataclass
class Frame:
    t: float
    angles: dict[str, float]
    x: float  # canvas px of the root pivot
    y: float
    scale: float  # px canvas / px rig
    torso_sy: float
    viseme: str | None
    contact_y: float = 0.0  # canvas px y of the ground where the character stands — puppet_render places the shadow here
```

Add imports at the top of `motion.py`:

```python
from storyforge.animate import rig as rig_mod
```

And a helper right above `plan_char`:

```python
def _lowest_tip_y(geom: PuppetGeom, angles: dict[str, float], torso_sy: float, feet: list[str]) -> float:
    """y (rig px) of the lowest limb tip after FK. `max` because y points DOWN on the image."""
    m = rig_mod.fk_matrices(geom.parents, geom.pivots, angles, geom.flipped, geom.root, torso_sy)
    return max(rig_mod.apply(m[b], *geom.tips[b])[1] for b in feet)
```

- [ ] **Step 10: Pin the stance foot in `plan_char`**

In the frame loop of `plan_char`, right after the base pose block (and after bird's `flying` blend block), **before** `if env > 0:`, snapshot the base pose:

```python
        base_angles = dict(angles)  # reference for pinning: only cancels what cycle/idle/talk just lifted
```

Delete the two old bob lines:

```python
        if env > 0:
            y -= cyc.root_bob_frac * h * abs(math.sin(2 * math.pi * phase)) * env
```

Replace the root computation block at the end of the loop:

```python
        # root: feet on the ground at x, scale by perspective, root_dy by pose
        feet_y, h = ground_at(x)
        scale = h / height_rig
        y = feet_y - feet_dy_rig * scale + root_dy * h + dy
        # stance pinning: compensate exactly what cycle/idle/talk lifted the limb tips RELATIVE to the base pose.
        # Difference, not absolute: sitting/lying are placed via root_dy, absolute pinning would drag a
        # sitting character down until the feet touch the floor. Walking bob emerges from here, so
        # cycles.*.root_bob_frac has been removed.
        y -= (_lowest_tip_y(geom, angles, torso_sy, body.foot_bones) - _lowest_tip_y(geom, base_angles, 1.0, body.foot_bones)) * scale
        viseme = next((v for s1, e1, v in spec.visemes if s1 <= t < e1), None)
        frames.append(Frame(round(t, 6), angles, x + dx - centre_dx_rig * scale, y, scale, torso_sy, viseme, feet_y + dy))
```

- [ ] **Step 11: Make `puppet_render` build the new geom**

In `render_scene`, replace:

```python
        geom = PuppetGeom(puppet.height_rig, puppet.feet_dy_rig, puppet.ext_left_rig, puppet.ext_right_rig)
```

with:

```python
        geom = PuppetGeom.from_puppet(puppet)
```

- [ ] **Step 12: Run everything**

```bash
pytest tests/ -q && ruff check storyforge/
```

Expected: PASS. Any test still building `PuppetGeom(800.0, 350.0, 200.0, 200.0)` with four positional arguments raises `TypeError` — change it to use the new `GEOM` constant.

- [ ] **Step 13: Commit**

```bash
git add storyforge/animate/rig.py storyforge/animate/motion.py storyforge/animate/puppet_render.py storyforge/core/config.py config/rig.yaml tests/test_rig.py tests/test_motion.py
git commit -m "pin the lowest limb tip to the ground every frame, remove root_bob_frac

feet_dy_rig is a constant measured in the drawn pose so thighs rotating ±25° in the walk cycle lift the foot
off the ground. Run FK every frame, compensate the DIFFERENCE from the base pose (absolute would drag a
sitting character down). Walking bob emerges from leg geometry so root_bob_frac disappears
from all four bodies. Split out a pure fk_matrices so motion runs FK without a Puppet with PIL images."
```

---

### Task 5: Idle layer — standing still is still alive

**Files:**
- Modify: `storyforge/core/config.py` (`IdleCfg`, `LayersCfg.idle`)
- Modify: `config/rig.yaml` (`layers.idle` for 4 bodies)
- Modify: `storyforge/animate/motion.py` (`plan_char`)
- Test: `tests/test_motion.py`

**Interfaces:**
- Consumes: `motion.gesture_index`, `motion._breath_phase`, `BodyCfg.lean_bone`, `BodyCfg.head_bone`.
- Produces: `LayersCfg.idle: IdleCfg` with fields `sway_deg`, `sway_period_s`, `arm_bones`, `arm_deg`, `arm_period_s`, `head_turn_deg`, `head_turn_period_s`, `talk_damp`.

- [ ] **Step 1: Write the tests**

```python
def test_idle_never_leaves_character_motionless():
    """A 12 s scene without movement: no 1 s window may have every limb angle equal to 0.
        Before 2026-09-23 the character stood like a statue for 8.9 of 12 s."""
    frames = motion.plan_char(spec(vlen=12.0), HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    limbs = [b for b in HUM.bones if b not in (HUM.root, HUM.head_bone)]
    n = RCFG.fps  # 1 s window
    dead = [i for i in range(len(frames) - n)
            if all(abs(frames[j].angles.get(b, 0.0)) < 1e-6 for j in range(i, i + n) for b in limbs)]
    assert not dead


def test_idle_is_off_while_walking_and_phase_shifted_between_characters():
    """env = 1 while walking so idle is 0; two chars with different names have different phases."""
    walking = motion.plan_char(spec(pose="walking", motion="enter_left", vlen=8.0), HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    mid = walking[len(walking) // 6]  # mid-walk
    assert abs(mid.angles.get(HUM.lean_bone, 0.0)) > 0  # step cycle still runs
    a = motion.plan_char(spec(char="a", vlen=4.0), HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    b = motion.plan_char(spec(char="zzz", vlen=4.0), HUM, RCFG, GEOM, flat_ground, CW, 1080.0)
    assert any(abs(x.angles[HUM.head_bone] - y.angles[HUM.head_bone]) > 0.1 for x, y in zip(a, b))
```

- [ ] **Step 2: Run the tests to see them fail**

```bash
pytest tests/test_motion.py -q -k idle
```

Expected: FAIL on `test_idle_never_leaves_character_motionless` (there is a dead window).

- [ ] **Step 3: Add `IdleCfg`**

`storyforge/core/config.py`, right above `LayersCfg`:

```python
class IdleCfg(StrictModel):
    """A standing character is still alive: weight shift, slight arm drift, occasional head turn. Three long,
        out-of-phase cycles so it doesn't become a machine rhythm. Off while walking (the step cycle covers it), damped
        while talking so it doesn't fight `talk.gestures`."""

    sway_deg: float = Field(ge=0)
    sway_period_s: float = Field(gt=0)
    arm_bones: list[str] = []
    arm_deg: float = Field(ge=0, default=0.0)
    arm_period_s: float = Field(gt=0, default=6.5)
    head_turn_deg: float = Field(ge=0)
    head_turn_period_s: float = Field(gt=0)
    talk_damp: float = Field(ge=0, le=1, default=0.35)
```

`LayersCfg` gains a field:

```python
class LayersCfg(StrictModel):
    breath: BreathCfg
    idle: IdleCfg
    talk: TalkCfg
    listen: ListenCfg
    shake: ShakeLayerCfg
    hop: HopLayerCfg
    lean: LeanLayerCfg
```

In `BodyCfg._references`, add before `return self`:

```python
        bad_idle = [b for b in self.layers.idle.arm_bones if b not in self.bones]
        if bad_idle:
            raise ValueError(f"layers.idle.arm_bones {bad_idle} not in bones")
```

- [ ] **Step 4: Add `idle` to the 4 bodies in `config/rig.yaml`**

Right below each body's `breath:` line:

```yaml
    # humanoid and humanoid_robe
      idle: {sway_deg: 2.0, sway_period_s: 5.0, arm_bones: [upper_arm_near, upper_arm_far], arm_deg: 3.0, arm_period_s: 6.5, head_turn_deg: 4.0, head_turn_period_s: 9.0}
    # quadruped — no arms; a gentle tail flick instead
      idle: {sway_deg: 1.5, sway_period_s: 5.5, arm_bones: [tail], arm_deg: 5.0, arm_period_s: 4.5, head_turn_deg: 3.0, head_turn_period_s: 8.0}
    # bird — small, faster; wings are handled by `flap` so arm_bones is empty
      idle: {sway_deg: 1.5, sway_period_s: 3.5, head_turn_deg: 5.0, head_turn_period_s: 6.0}
```

- [ ] **Step 5: Apply the idle layer in `plan_char`**

In the frame loop, **right after** the talk/listen block (after `if not talking: …`) and before the "(5) old effects" block:

```python
        # (4b) idle — a standing figure is still alive. Off while walking (step cycle covers it), damped while talking.
        # Three cycles out of phase by crc32(char) + a per-channel constant: two characters in one frame must
        # not bob in sync, and the three channels of one character must not peak together.
        idl = lay.idle
        w_idle = (1.0 - env) * (idl.talk_damp if talking else 1.0)
        if w_idle > 1e-3:
            tau = 2 * math.pi
            angles[body.lean_bone] = angles.get(body.lean_bone, 0.0) + idl.sway_deg * math.sin(tau * (t / idl.sway_period_s + bphase)) * w_idle
            for j, bone in enumerate(idl.arm_bones):
                sgn = 1.0 if j % 2 == 0 else -1.0
                angles[bone] = angles.get(bone, 0.0) + sgn * idl.arm_deg * math.sin(tau * (t / idl.arm_period_s + bphase + 0.37)) * w_idle
            angles[body.head_bone] = angles.get(body.head_bone, 0.0) + idl.head_turn_deg * math.sin(tau * (t / idl.head_turn_period_s + bphase + 0.71)) * w_idle
```

- [ ] **Step 6: Run the tests**

```bash
pytest tests/ -q && ruff check storyforge/
```

Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add storyforge/core/config.py config/rig.yaml storyforge/animate/motion.py tests/test_motion.py
git commit -m "idle layer: a standing character is no longer motionless

Simulating a 12 s scene showed that after walking in, every limb angle is exactly 0.0 for 8.9 s —
only breathing on head and chest. Three long cycles out of phase by crc32(char), off while walking, damped while talking."
```

---

### Task 6: A tighter floor, enforced not just requested

**Files:**
- Modify: `storyforge/animate/ground.py`
- Test: `tests/test_ground.py`

**Interfaces:**
- Consumes: `ground.validate_ground`, `ground.ask_ground`, `ground.load_or_build`.
- Produces:
  - `ground.LazyFloorError(ValueError)`
    - `ground.GROUND_PROMPT_VERSION: int` (starts at `2`)
  - `ground.ground_prompt(width, height, strict_note: str = "") -> str`

- [ ] **Step 1: Write the tests**

```python
def test_large_rectangular_floor_is_rejected():
    """Vision often returns the floor as a crude rectangle covering the whole lower half of the frame (bg_01/02/08 of the
        real story are exactly that). 'depth_frac 60 % of a shape like that' lands in mid-air."""
    lazy = {"horizon_y": 0.40, "floor": [[0.0, 0.42], [1.0, 0.42], [1.0, 1.0], [0.0, 1.0]], "surfaces": []}
    with pytest.raises(ground.LazyFloorError):
        ground.validate_ground(lazy)
    assert issubclass(ground.LazyFloorError, ValueError)


def test_real_footpath_floor_still_passes():
    """A polygon hugging a path (many vertices, slanted edges) is not wrongly blocked by the new rule."""
    path = {
        "horizon_y": 0.41,
        "floor": [[0.75, 0.42], [0.69, 0.47], [0.52, 0.55], [0.33, 0.73], [0.20, 1.0],
                  [0.85, 1.0], [0.78, 0.87], [0.85, 0.73], [0.85, 0.47]],
        "surfaces": [],
    }
    assert ground.validate_ground(path).fallback is False


def test_lazy_floor_is_asked_again_once_then_falls_back(tmp_path, caplog):
    """LazyFloorError → ask again ONCE with a stronger note; still the same → fallback, not cached."""
    lazy = {"horizon_y": 0.40, "floor": [[0.0, 0.42], [1.0, 0.42], [1.0, 1.0], [0.0, 1.0]], "surfaces": []}
    prompts: list[str] = []

    def handler(p, s, i):
        prompts.append(p)
        return lazy

    bg_path = tmp_path / "bg_01.png"
    Image.new("RGB", (100, 100), "white").save(bg_path)
    bg = Background(idx=1, path=bg_path)
    g = ground.load_or_build(bg, FakeLLM(handler), tmp_path, "s", "vertical")
    assert len(prompts) == 2 and prompts[0] != prompts[1]
    assert g.fallback is True
    assert not (tmp_path / "s" / "vertical" / "bg_01.ground.json").exists()


def test_cache_misses_when_prompt_version_changes(tmp_path):
    """The cache key is (bg_sha1, prompt_version): editing the prompt with an unchanged background must ask again."""
    good = {"horizon_y": 0.40, "floor": [[0.1, 0.5], [0.9, 0.55], [0.95, 1.0], [0.05, 1.0]], "surfaces": []}
    bg_path = tmp_path / "bg_01.png"
    Image.new("RGB", (100, 100), "white").save(bg_path)
    bg = Background(idx=1, path=bg_path)
    calls = []
    llm = FakeLLM(lambda p, s, i: (calls.append(1), good)[1])
    ground.load_or_build(bg, llm, tmp_path, "s", "vertical")
    ground.load_or_build(bg, llm, tmp_path, "s", "vertical")
    assert len(calls) == 1
    cache = tmp_path / "s" / "vertical" / "bg_01.ground.json"
    d = json.loads(cache.read_text(encoding="utf-8"))
    d["prompt_version"] = ground.GROUND_PROMPT_VERSION - 1
    cache.write_text(json.dumps(d), encoding="utf-8")
    ground.load_or_build(bg, llm, tmp_path, "s", "vertical")
    assert len(calls) == 2
```

Check the top of `tests/test_ground.py` imports `json` and `Image`; add if missing. `Background` is a dataclass — check its real signature with `grep -n "class Background" -A 5 storyforge/produce/gems_assets.py` and fix the call to match.

- [ ] **Step 2: Run the tests to see them fail**

```bash
pytest tests/test_ground.py -q -k "rectangular or footpath or lazy_floor or prompt_version"
```

Expected: FAIL, `has no attribute 'LazyFloorError'`.

- [ ] **Step 3: Add `LazyFloorError` and the blocking rule**

In `storyforge/animate/ground.py`, below the constants at the top of the file:

```python
GROUND_PROMPT_VERSION = 2  # bump when changing text in ground_prompt or the LazyFloor rule (cache invalidates itself)
LAZY_FLOOR_AREA = 0.55     # an axis-aligned rectangle covering more of the frame than this = vision didn't bother looking
LAZY_EDGE_TOL = 3.0        # degrees: an edge off by less than this counts as axis-aligned


class LazyFloorError(ValueError):
    """Vision returned the floor as a crude rectangle covering the whole lower half instead of hugging the real walkable area.
        Inherits ValueError so every place catching ValueError (Ground.from_dict, broken cache reads) runs unchanged."""
```

The check function, placed next to `_polygon_area`:

```python
def _is_axis_rectangle(pts: list[tuple[float, float]]) -> bool:
    """Every edge nearly axis-aligned (horizontal or vertical) and ≤ 5 vertices."""
    if len(pts) > 5:
        return False
    tol = math.tan(math.radians(LAZY_EDGE_TOL))
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        dx, dy = abs(x1 - x0), abs(y1 - y0)
        if dx < 1e-9 and dy < 1e-9:
            continue
        if not (dy <= tol * dx or dx <= tol * dy):
            return False
    return True
```

Add `import math` at the top of the file if missing.

In `validate_ground`, right after the `MIN_FLOOR_AREA` check:

```python
    if _is_axis_rectangle(floor) and _polygon_area(floor) > LAZY_FLOOR_AREA:
        raise LazyFloorError(
            f"ground: floor is an axis-aligned rectangle covering {_polygon_area(floor):.0%} of the frame "
            f"(> {LAZY_FLOOR_AREA:.0%}) — vision wrapped the whole frame instead of hugging the walkable area"
        )
```

- [ ] **Step 4: Tighten the prompt and allow one retry**

Replace `ground_prompt`:

```python
STRICT_FLOOR_NOTE = (
    "YOUR PREVIOUS ANSWER WAS WRONG: the floor polygon was a rectangle around the whole lower half of the frame. "
    "Look at the picture again and enclose only the ground area where a character can set foot."
)


def ground_prompt(width: int, height: int, strict_note: str = "") -> str:
    """Vision prompt for one background. Keep the words `horizon_y` and `W×H` — StubVision recognises it by them."""
    return (
        f"The image is a cartoon scene background without characters, size {width}×{height} pixels (origin top-left). "
        f"Return JSON in PIXELS: horizon_y = y of the horizon line (or where the ground meets the wall/far background); "
        f"floor = a polygon of 3–8 vertices [x, y] around the area where a character can STAND or WALK (footpath, house floor, grass), "
        f"in order around the perimeter. The polygon must FOLLOW the really walkable area CLOSELY: if the path is a narrow strip, the polygon "
        f"must be that narrow strip; do NOT return a rectangle covering the whole lower half of the frame, do NOT enclose sky, walls, water "
        f"or tree canopy. {strict_note} "
        f"surfaces = list of surfaces one can sit/lie on, each item {{kind: bed|chair|rock|table, "
        f"top: polyline [x, y] along the TOP edge of the surface, 2–4 points}}; "
        f"if there are none, surfaces = []. Return only numbers and the keywords above."
    )
```

`ask_ground` takes an extra note:

```python
def ask_ground(vision: LLM, bg_path: Path, strict_note: str = "") -> Ground:
    """One vision call per background. Pixels → normalised; wrong geometry → ValueError (caller decides fallback)."""
    with Image.open(bg_path) as im:
        w, h = im.size
    data, _ver = vision.generate_json(ground_prompt(w, h, strict_note), GROUND_SCHEMA, 0.0, (bg_path,))
    try:
        return validate_ground(_normalise(data, w, h))
    except LazyFloorError:
        raise
    except (KeyError, TypeError, ValueError, IndexError) as e:
        raise ValueError(f"ground {bg_path.name}: {e}") from e
```

- [ ] **Step 5: `load_or_build` — double cache key and one retry**

```python
def load_or_build(bg: Background, vision: LLM, scenes_root: Path, story_id: str, fmt: str) -> Ground:
    """Cache `bg_XX.ground.json` (key `bg_sha1` + `prompt_version`). Lazy floor → ask again ONCE with a stronger
        note. Vision error / wrong geometry → default(fallback=True), NOT cached (an old cache with a mismatched key is
        deleted so next time asks again instead of using it by mistake)."""
    cache = scenes_root / story_id / fmt / f"bg_{bg.idx:02d}.ground.json"
    sha = _sha1_8(bg.path)
    if cache.exists():
        try:
            d = json.loads(cache.read_text(encoding="utf-8"))
            if d.get("bg_sha1") == sha and d.get("prompt_version") == GROUND_PROMPT_VERSION:
                return validate_ground(d)
        except (ValueError, OSError):
            pass
    try:
        try:
            g = ask_ground(vision, bg.path)
        except LazyFloorError as e:
            log.warning("ground scene %d (%s): %s → asking once more", bg.idx, fmt, e)
            g = ask_ground(vision, bg.path, STRICT_FLOOR_NOTE)
    except (ProviderError, ValueError) as e:
        log.warning("ground scene %d (%s): %s → fallback to fixed grid", bg.idx, fmt, e)
        cache.unlink(missing_ok=True)
        return Ground.default(fallback=True)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(
        json.dumps({**g.to_dict(), "bg_sha1": sha, "prompt_version": GROUND_PROMPT_VERSION,
                    "vision": getattr(vision, "model", "?")}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return g
```

- [ ] **Step 6: Run the tests**

```bash
pytest tests/ -q && ruff check storyforge/
```

Expected: PASS. Old `bg_XX.ground.json` caches in `assets/scenes/` will cache-miss by themselves on the next render — intended, don't delete by hand.

- [ ] **Step 7: Commit**

```bash
git add storyforge/animate/ground.py tests/test_ground.py
git commit -m "ground: block whole-frame rectangular floors, ask once more, key cache by prompt version

bg_01/02/08 of the real story are exactly four axis-aligned vertices from the horizon to the frame bottom,
so depth_frac 0.6 puts feet in mid-air. Asking for a tighter prompt isn't enough — add a mandatory
LazyFloorError. The old cache keyed only bg_sha1 so changing the prompt did not invalidate it."
```

---

### Task 7: Projected shadow following the character silhouette

**Files:**
- Modify: `storyforge/core/config.py` (`ShadowCfg`, `RigConfig.shadow`)
- Modify: `config/rig.yaml` (`shadow` block)
- Modify: `storyforge/animate/puppet_render.py`
- Modify: `storyforge/produce/pipeline.py` (pass `shadow_rgb`)
- Test: `tests/test_puppet_render.py`

**Interfaces:**
- Consumes: `motion.Frame.contact_y` (Task 4), `puppet_render._paste_affine`, `puppet_render.frame_bbox`.
- Produces:
    - `RigConfig.shadow: ShadowCfg` with `squash`, `shear`, `alpha`, `color_index`.
  - `puppet_render.shadow_matrix(cfg: ShadowCfg, contact_y: float) -> np.ndarray` — 3×3, px canvas → px canvas.
  - `puppet_render.shadow_rgb(palette: PaletteDef, index: int) -> tuple[int, int, int]`
  - `render_frame(puppet, frame, mouths, box, shadow=None, rgb=(0, 0, 0))`
  - `render_char(..., shadow=None, rgb=(0, 0, 0))`, `render_scene(..., shadow_rgb)`
  - `sequence_extra(rig, mset, rcfg, shadow_rgb)`

- [ ] **Step 1: Write the tests**

```python
def test_shadow_matrix_pins_the_ground_contact_point():
    """The shadow is squashed and sheared AROUND the contact point: a point right on the ground doesn't move, a point h high
        shifts sideways shear × h and lands squash × h below the ground."""
    from storyforge.animate import puppet_render as pr
    from storyforge.core.config import load_rig

    cfg = load_rig().shadow
    m = pr.shadow_matrix(cfg, contact_y=500.0)
    assert pr_apply(m, 100.0, 500.0) == (pytest.approx(100.0), pytest.approx(500.0))
    x, y = pr_apply(m, 100.0, 300.0)   # 200 px above the ground
    assert x == pytest.approx(100.0 + cfg.shear * 200.0)
    assert y == pytest.approx(500.0 + cfg.squash * 200.0)


def test_shadow_rgb_takes_the_darkest_colour():
    from storyforge.animate import puppet_render as pr
    from storyforge.core.config import PaletteDef

    p = PaletteDef(key="k", name_vi="t", colors=["#C8973E", "#8C5A2B", "#E8D6A8", "#4F3A1E", "#A34A2A"])
    assert pr.shadow_rgb(p, -1) == (0x4F, 0x3A, 0x1E)
    assert pr.shadow_rgb(p, 0) == (0xC8, 0x97, 0x3E)
```

Add a helper at the top of `tests/test_puppet_render.py`:

```python
def pr_apply(m, x, y):
    import numpy as np

    v = m @ np.array([x, y, 1.0])
    return float(v[0]), float(v[1])
```

- [ ] **Step 2: Run the tests to see them fail**

```bash
pytest tests/test_puppet_render.py -q -k shadow
```

Expected: FAIL, `has no attribute 'shadow_matrix'`.

- [ ] **Step 3: Add `ShadowCfg`**

`storyforge/core/config.py`, above `RigConfig`:

```python
class ShadowCfg(StrictModel):
    """Projected shadow: the character silhouette squashed + sheared around the contact point, filled with ONE flat colour at a
        fixed alpha. No band blur, no gradient — still within the "no gradients, no volumetric shading" rule
        of style.yaml (this is a PROJECTED shadow, not volumetric shading). The shadow is added only to the PNG sequence at
        render time, NOT to assets, so asset_check.count_dominant_colors and G1 are unaffected."""

    squash: float = Field(gt=0, le=1)
    shear: float
    alpha: float = Field(gt=0, le=1)
    color_index: int = -1  # colour index in the story palette; -1 = darkest by luminance
```

`RigConfig` gains `shadow: ShadowCfg` after `move_ramp_s`.

`config/rig.yaml`, after `move_ramp_s`:

```yaml
shadow:                  # projected shadow under the feet — see ShadowCfg in core/config.py
  squash: 0.18
  shear: 0.55
  alpha: 0.30
  color_index: -1
```

- [ ] **Step 4: Add `shadow_matrix` and `shadow_rgb`**

In `puppet_render.py`, below `world_matrix`:

```python
def shadow_matrix(cfg: ShadowCfg, contact_y: float) -> np.ndarray:
    """canvas px → canvas px: squash in y and shear in x AROUND the ground line y = contact_y.
        A point on the ground stays; a point h above the ground shifts sideways shear × h and falls to
        squash × h below the ground."""
    return np.array([
        [1.0, -cfg.shear, cfg.shear * contact_y],
        [0.0, -cfg.squash, contact_y * (1.0 + cfg.squash)],
        [0.0, 0.0, 1.0],
    ])
```

> **Fix 2026-09-23**: the first draft above had the shear sign wrong —
> `[1.0, cfg.shear, -cfg.shear * contact_y]`. With that sign, algebra gives `x' = x + shear × (contact_y - y)`,
> meaning a point HIGHER than the ground (y < contact_y) shifts **left** when `shear > 0`, contrary to the description
> "shifts sideways shear × h" and contrary to `test_shadow_matrix_pins_the_ground_contact_point`. The correct formula (matching code
> and test) is `[1.0, -cfg.shear, cfg.shear * contact_y]`, fixed in the code block above. Anyone copying this formula
> for something else should take the fixed one, not the original brief verbatim.

```python


def shadow_rgb(palette: PaletteDef, index: int) -> tuple[int, int, int]:
    """Shadow colour from the story palette; index -1 = darkest by luminance."""
    cols = [tuple(int(c.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) for c in palette.colors]
    if index >= 0:
        return cols[index]
    return min(cols, key=lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2])
```

Add `from storyforge.core.config import AnimateConfig, PaletteDef, RigConfig, ShadowCfg, StyleConfig` (extend the existing import line).

- [ ] **Step 5: The sequence box must cover the shadow**

```python
def frame_bbox(puppet: Puppet, frame: Frame, shadow: ShadowCfg | None = None) -> tuple[float, float, float, float]:
    """bbox (canvas px) of the union of all parts after FK — computed from crop corners, no drawing. With `shadow` it
        also covers the four corners of that bbox after the shadow projection."""
    g = world_matrix(puppet, frame)
    t = fk(puppet, frame.angles, frame.torso_sy)
    pts = np.concatenate([_corners(g @ t[n] @ translate(*p.origin), p.image.width, p.image.height) for n, p in puppet.parts.items()])
    if shadow is not None:
        s = shadow_matrix(shadow, frame.contact_y)
        h = np.concatenate([pts, np.ones((len(pts), 1))], axis=1)
        pts = np.concatenate([pts, (s @ h.T)[:2].T])
    return float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max())


def sequence_box(puppet: Puppet, frames: list[Frame], canvas: tuple[int, int], margin: int = 8,
                 shadow: ShadowCfg | None = None) -> tuple[int, int, int, int]:
    """Fixed box for the whole sequence: union of all frame bboxes (with shadow) + margin, even coordinates and size, clipped to canvas."""
    bb = np.array([frame_bbox(puppet, f, shadow) for f in frames])
    x0, y0 = int(np.floor(bb[:, 0].min())) - margin, int(np.floor(bb[:, 1].min())) - margin
    x1, y1 = int(np.ceil(bb[:, 2].max())) + margin, int(np.ceil(bb[:, 3].max())) + margin
    x0, y0 = max(0, x0 // 2 * 2), max(0, y0 // 2 * 2)
    x1, y1 = min(canvas[0], x1), min(canvas[1], y1)
    return x0, y0, even(max(2, x1 - x0)), even(max(2, y1 - y0))
```

- [ ] **Step 6: Draw the shadow in `render_frame`**

```python
def render_frame(
    puppet: Puppet, frame: Frame, mouths: dict[str, Image.Image], box: tuple[int, int, int, int],
    shadow: ShadowCfg | None = None, rgb: tuple[int, int, int] = (0, 0, 0),
) -> Image.Image:
    """One RGBA frame of box size. The projected shadow (if any) is drawn BEFORE every part; the mouth (if a viseme)
        right after the head in z order, using the head matrix."""
    bx, by, bw, bh = box
    g = translate(-bx, -by) @ world_matrix(puppet, frame)
    t = fk(puppet, frame.angles, frame.torso_sy)
    img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    if shadow is not None:
        sil = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        for name, p in puppet.parts.items():
            _paste_affine(sil, p.image, g @ t[name] @ translate(*p.origin))
        # shadow matrix in canvas px; convert to box px by shifting to box origin and back
        s = translate(-bx, -by) @ shadow_matrix(shadow, frame.contact_y) @ translate(bx, by)
        flat = Image.new("RGBA", (bw, bh), (*rgb, 0))
        flat.putalpha(sil.getchannel("A").point(lambda a: int(a * shadow.alpha)))
        _paste_affine(img, flat, s)
    order: list[tuple[int, int, str]] = [(p.z, 0, n) for n, p in puppet.parts.items()]
    ...
```

The rest of `render_frame` (loop `for _, _, name in sorted(order)`) stays.

- [ ] **Step 7: Thread `shadow`/`rgb` through `render_char`, `sequence_extra`, `render_scene`, pipeline**

`render_char` takes two more keyword parameters `shadow: ShadowCfg | None = None, rgb: tuple[int, int, int] = (0, 0, 0)`; pass into `sequence_box(puppet, frames, canvas, shadow=shadow)` and `render_frame(puppet, f, mouths, box, shadow, rgb)`.

`sequence_extra` takes a parameter and hashes it:

```python
def sequence_extra(rig: RigAsset, mset: MouthSet, rcfg: RigConfig, shadow_rgb: tuple[int, int, int]) -> str:
```

```python
    h.update(f"|shadow{shadow_rgb}".encode())
```

`render_scene` takes a last parameter `shadow_rgb: tuple[int, int, int]`, used in two places:

```python
        key = sequence_key(puppet, frames, canvas, extra=sequence_extra(rigs[spec.char], mouths[spec.char], rcfg, shadow_rgb))
        out[spec.char] = render_char(
            puppet, frames, load_mouths(mouths[spec.char], spec.facing_left), canvas, out_dir / spec.char,
            rcfg.fps, acfg.parallax[ch.depth], key, shadow=rcfg.shadow, rgb=shadow_rgb,
        )
```

`storyforge/produce/pipeline.py`, in `functools.partial(puppet_render.render_scene, …)` add the last argument:

```python
                        grounds[fmt][sc.idx], style, acfg, rcfg, puppets, wf / "puppets" / f"{sc.idx:02d}", specs_by_scene[k],
                        puppet_render.shadow_rgb(palette, rcfg.shadow.color_index),
```

- [ ] **Step 8: Run everything**

```bash
pytest tests/ -q && ruff check storyforge/
```

Expected: PASS. Old PNG sequences in `out/**/work/puppets/` will cache-miss since `sequence_extra` changed — intended.

- [ ] **Step 9: Commit**

```bash
git add storyforge/core/config.py config/rig.yaml storyforge/animate/puppet_render.py storyforge/produce/pipeline.py tests/test_puppet_render.py
git commit -m "flat projected shadow under the character's feet

A repo-wide grep found no contact shadow anywhere; flat-colour cut-outs without a shadow always read
as 'pasted over the background'. Silhouette squashed + sheared around contact_y, filled with one flat colour at fixed
alpha — still within the no-gradient rule because it is a PROJECTED shadow not volumetric shading. Added only
to the PNG sequence at render time so asset_check/G1 are unaffected."
```

---

### Task 8: Visual regression on the real story

No numeric threshold — this step is for **looking**.

**Files:**
- No files changed. Only run and record.

**Interfaces:**
- Consumes: everything from Task 1–7.
- Produces: an mp4 to compare, and an entry in `docs/DECISIONS.md` if parameters must be tuned.

- [ ] **Step 1: Render the Vietnamese horizontal version**

```bash
PYTHONUTF8=1 python scripts/render_one.py examples/co-be-quang-khan-do-gems.json --format horizontal --lang vi
```

If the machine reports missing ffmpeg, install it or set `FFMPEG_BIN` in `.env` — this step must really run, it can't be skipped.

- [ ] **Step 2: Compare with the old version**

Open `out/renders/co-be-quang-khan-do/01/co-be-quang-khan-do-01-vi-horizontal.mp4` next to the 2026-09-22 version and check four things:

1. Scenes 3 and 6: you can see characters walking in, not popping up and standing.
2. Every scene: standing characters still move slightly, not frozen.
3. No more regular stutter when characters move.
4. Feet touch the ground, there is a shadow, it follows the character and lies on the seat in scene 8 (seated character).

- [ ] **Step 3: Record and tune if needed**

If `shadow.squash`/`shear`/`alpha` or `idle` amplitude need tuning to look right, adjust in `config/rig.yaml`, rerun, then record the final values and reasons in `docs/DECISIONS.md` as a new D entry.

- [ ] **Step 4: Commit**

```bash
git add config/rig.yaml docs/DECISIONS.md
git commit -m "tune shadow and idle parameters from the real horizontal/vi render"
```

---

## Notes for the implementer

- **Task order cannot be swapped.** Task 7 (shadow) uses `Frame.contact_y` created by Task 4, and the shadow only makes sense once the foot placement is right (Task 4 + Task 6). Doing the shadow first only emphasises a wrong foot placement.
- **Caches invalidate themselves, don't delete by hand.** `sequence_extra` hashes `rcfg.model_dump_json()` so any change to `config/rig.yaml` redraws PNG sequences. `bg_XX.ground.json` invalidates via `GROUND_PROMPT_VERSION` from Task 6.
- **Any test counting frames at 12 fps will fail after Task 1.** Change it to read `load_rig().fps`, don't change the constant to 25.
