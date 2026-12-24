# Design: visible walking, jitter-free frame pacing, characters that stick to the ground

Date: 2026-09-23. Status: approved through brainstorming, awaiting an implementation plan.
Extends §3.3 (motion frame planning), §4 (ground) and §5.2 (scene compositing) of
`2026-09-22-rig-cutout-animation-design.md`; the rest of that spec stays.

In parallel with `2026-09-23-limb-cut-natural-rig-design.md` (spec A). The two specs **don't touch each other's
files**: spec A is in `animate/rig.py`, `animate/asset_check.py`, `produce/gems_assets.py`; this spec is in
`animate/motion.py`, `animate/ground.py`, `animate/puppet_render.py`, `animate/compose.py`,
`config/animate.yaml`, `config/rig.yaml` (`layers`/`fps` blocks), `config/style.yaml`. The only
overlap is `config/rig.yaml` — spec A edits the `cut`/`bodies.*.bones` blocks, this spec edits
`fps`/`bodies.*.layers`/`bodies.*.cycles`.

## 0. Problem

The real render of `co-be-quang-khan-do-gems-01` already has moving limbs, but four things are still wrong. Measured
2026-09-23, simulating `plan_char` on a 12 s scene and reading the real `bg_XX.ground.json` cache:

1. **Standing like a statue.** A character walks in from 0 → 3.1 s then is motionless for the remaining 8.9 s: every limb angle
   is exactly `0.0`, only `layers.breath` still acts on `head` and `torso_sy`. No layer keeps
   a standing figure alive.
2. **Half the walk is out of view.** `_off_x` puts the start point outside the **canvas** edge
   (2304 px horizontal), while the viewer only sees the **camera window** (1920 px, centred on the
   canvas). The character must walk 192 px of canvas margin + `off_canvas_frac × height` = 420 px, i.e. 612 px
   of a 1240 px total, **before appearing**. 49 % of the walk is invisible.
3. **Evenly stuttering frame pacing.** `rig.fps = 12` into `render.fps = 25` gives a ratio of 2.083: the PNG sequence is
   held by `eof_action=repeat` in a repeating 2,2,2,…,3 pattern. On top of that `_Segment` is absolutely
   linear — the character snaps to full speed within one frame, and stops the same way; only the
   leg amplitude fades (`move_ramp_s`), the speed does not.
4. **Floating.** Three causes add up:
   - **No contact shadow anywhere in the repo.** Flat-colour cut-outs without a shadow always read as
     "pasted over the background".
   - `depth_frac` puts feet at 60 % of the floor polygon height, but vision often returns the floor as a **crude
     rectangle**: `bg_01`, `bg_02`, `bg_08` of the real story are exactly four axis-aligned vertices spanning from
     the horizon to the frame bottom. "60 % of a rectangle like that" lands in mid-air.
   - `feet_dy_rig` is a constant measured in the drawn pose. When thighs rotate ±25° in the walk cycle, the feet lift
     off the `feet_y` mark and the root doesn't compensate — it looks like skiing.

## 1. Goals

- The viewer **sees the walking**: ≥ 90 % of a `walk_in` distance is within the camera window.
- A standing character is **still alive**: no frame stretch over 1 s with all limb angles at 0.
- **No more uneven frame holding** between the PNG sequence and the video.
- Feet **touch the ground every frame**, including mid-step, with a contact shadow.
- The demo default is **horizontal + Vietnamese**.
- Still deterministic (`crc32`, not `hash()`), still one `filter_complex` per scene (D-035).

### Out of scope

Blinks, brows, finger rigs; curved paths (all movement stays horizontal straight segments); multiple
light sources or shadows on walls; character-following camera.

### Rejected approaches

- *Lower `render.fps` to 24 to divide by 12*: changing the whole product's fps to suit one animation
  detail puts the cart before the horse.
- *`rig.fps_div` derived from `render.fps`* (12.5 fps, holding exactly 2 frames): cheaper but still frame
  holding; 1:1 chosen for real smoothness.
- *Flat ellipse shadow under the feet*: cheaper, but silhouette-projected shadows were chosen because they follow
  the character better across pose changes.
- *Set `depth_frac` deeper*: pure guesswork; any background where vision draws the floor correctly would then stick to
  the bottom edge.
- *Ask vision for extra `stand_lines` for near/mid/far*: adds fields to the existing ground call, but
  tightening floor polygon quality was chosen over adding a new concept.

## 2. Changes

### 2.1 1:1 frame pacing (`config/rig.yaml`, `animate/compose.py`)

`rig.yaml: fps: 12 → 25`, equal to `render.fps`. Each character frame matches exactly one video frame, no
more holding so no more stutter.

Cache invalidates itself, no manual deletion: `puppet_render.sequence_extra` already hashes `rcfg.model_dump_json()`
so changing `fps` in `rig.yaml` makes every PNG sequence cache-miss.

The price: 2.08× as many PNGs per scene, drawing time and `work/` size grow accordingly. Accepted
deliberately.

**Final branch review update (2026-09-24):** the "2.08×" above covers ONLY the fps part —
after adding projected shadows (§2.6) the real measured cost (stub rig) is ×1.73 per frame (shadow
off 25.6 ms/frame, on 44.2 ms/frame) and the sequence box is ×1.46 wider (775,620 → 1,129,388 px,
making room for the shadow area), TIMES the ×2.08 frame count above → total cost versus BEFORE this whole branch
≈ 3.6× drawing time and ≈ 3× PNG size per sequence. See `docs/DECISIONS.md` D-042.

**Two documentation spots saying the opposite must be updated:**
- `CLAUDE.md`, section "Known pitfalls": the line "12 fps character PNG sequence over 30 fps video:
  ffmpeg holds frames (`eof_action=repeat`) — deliberate, don't 'fix' it with `fps=30` before overlay". This pitfall
  is no longer true; replace with a new note: the PNG sequence runs exactly at `render.fps`, `eof_action=repeat`
  is kept **only to cover a few leftover ms at scene end**, not to double frames.
- `2026-09-22-rig-cutout-animation-design.md` §5.2 and the "on twos" part.

### 2.2 Speed with acceleration (`animate/motion.py`)

`_Segment` currently interpolates `x` linearly with `u = (t − t0) / (t1 − t0)`. Replace with a speed profile
with cosine ramps at both ends, length `ramp = min(cfg.move_ramp_s, (t1 − t0) / 2)`, constant speed in
the middle. Total distance must remain `|x1 − x0|`, so the segment duration is recomputed as
`dur = d / v + ramp` (each cosine ramp covers half the distance of constant speed over the same time).

The key point that means nothing else is needed: the step cycle phase already follows **distance** not
time (`phase += abs(x − x_prev) / stride_px`). When speed drops, the stride shortens with it,
so feet don't slide at either end of the segment. That is why phase computation doesn't change.

`MAX_MOVE_FRAC` keeps its meaning but applies to the new `dur`.

### 2.3 Entry path computed from the camera window (`animate/motion.py`, `config/rig.yaml`)

`_off_x(side, cfg, height, canvas_w, half_w)` anchors on `0` and `canvas_w`. Change it to also take
`view_w` and anchor on the **camera window edges** — `(canvas_w − view_w) / 2` and
`(canvas_w + view_w) / 2` — the same frame of reference `_fit_x` already uses. `plan_char` already has `view_w`,
it only needs passing down to `_path`.

Also: `off_canvas_frac: 0.6 → 0.1`. After these two changes the visible part of the walk rises to
~95 % (computed horizontal: the character appears as soon as the drawing edge crosses the window edge).

### 2.4 Idle layer (`config/rig.yaml`, `animate/motion.py`)

Add key `layers.idle` per body, next to `breath`:

```yaml
idle:
  sway_deg: 2.0          # lean_bone shifts weight back and forth
  sway_period_s: 5.0
  arm_deg: 3.0           # arms drift slightly, opposite phase on each side
  arm_period_s: 6.5
  head_turn_deg: 4.0     # occasional head turn
  head_turn_period_s: 9.0
```

Applied in `plan_char` as layer (4b), AFTER talk/listen — not (3b) right after breathing as the initial
plan said. It must come later: the talk damping factor (`talk_damp`) needs the
`talking` flag/`talk` window that only block (4) talk/listen computes; placed before at (3b), the flag
doesn't yet exist when idle runs.

- Phase offset by `crc32(char)` like `_breath_phase`, and each channel uses its own offset constant so the three
  cycles don't peak together — two characters in one frame must not bob in sync.
- Multiplied by `(1 − env)`: fully off while walking, since the step cycle covers that.
- Further multiplied by a damping factor (`talk_damp`, default `0.35`) inside a `talk` window, so it doesn't fight
  `layers.talk.gestures` — this factor rises/falls on a COSINE ramp easing INTO each
  speaking window from both edges (`LISTEN_EASE_S`; exactly 0 at the edge, saturated mid-window), no instant
  step (a step once measured a 1.25° jolt on `torso` and 0.76 px on root `y`, ~10× the largest step while
  silent).
- All three cycles are pure sines, no keyframes — deterministic and cheap.

`bird` has no meaningfully separate `lean_bone`; give `bird` smaller sway/head_turn amplitudes. As for
`arm_bones`: the initial plan meant to drop it entirely thinking `flap` covers the `wing` bone, but `flap` only runs
when `env > 0` (flying) — a PERCHED bird (`env = 0`) would have `wing` absolutely still without
its own idle. So `bird` still has `arm_bones: [wing]`, just with a smaller `arm_deg` (`2.5`, small bird).

### 2.5 Stance-foot pinning, remove `root_bob_frac` (`animate/motion.py`, `animate/rig.py`, `config/rig.yaml`)

Add to `BodyCfg` a `foot_bones` list (humanoid: `shin_near`, `shin_far`; humanoid_robe:
`foot_near`, `foot_far`; quadruped: all four legs; bird: `legs`). Every frame, after adding all angle
layers:

1. Run `rig.fk` with the frame's angles → per-part matrices.
2. Take the `y` of the `to` point (limb tip) of each bone in `foot_bones` after FK; call
   `y_low(t)` the largest of them (lowest on the image).
3. Do the same with the **base pose's own angles** at the same moment (`_base_pose`, without
   cycle/idle/talk) → `y_low_base(t)`.
4. Shift the root by `−(y_low(t) − y_low_base(t)) × scale`.

Taking the **difference from the base pose** rather than absolute is the important part: `sitting` and `lying`
are placed via `root_dy`; absolute pinning would drag a sitting character down until the feet touch the floor.
With the difference, any base pose keeps its intent, and the compensation only removes exactly what the step cycle
and idle just lifted.

Consequence: body bob while walking **emerges by itself** from leg geometry, so the `root_bob_frac` constant is removed
from all three (four) bodies in `rig.yaml` and from `plan_char`. One fewer hand-tuned parameter,
not one more.

Cost: one extra FK pass per frame. FK is a few 3×3 matrix multiplications over ≤ 10 bones, negligible
next to `_paste_affine`.

### 2.6 Projected shadow (`animate/puppet_render.py`, `config/rig.yaml`)

Add a config block:

```yaml
shadow:
  squash: 0.18        # shadow height / character height
  shear: 0.55         # horizontal skew, positive = falls to the right
  alpha: 0.30
  color_index: -1     # colour index in the story palette; -1 = darkest colour
```

`color_index` looks into the story palette, which `puppet_render.render_scene` currently does **not** receive —
the palette is in `GemsStyleCfg.palettes` and only `compose.py` is given `gems`. The shadow colour
(already resolved to hex) must be threaded down to `render_scene` → `render_char` → `render_frame`, and put into
`sequence_key` so changing the palette redraws.

In `render_frame`, before drawing any part:

1. Draw every part into a temporary alpha mask (no colour) using exactly the computed matrices — no
   FK recomputation.
2. Transform that mask with a squash + shear affine **around the contact point**: x is the character's
   vertical axis, y is `Frame.contact_y` = `ground_at(x)` (the REAL ground at the frame's drawing-centre
   column, NOT adding hop/shake `dy`) — **not** the `y_low(t)` that §2.5 computes with FK.

   **Final branch review update (2026-09-24):** the first draft of this item meant to share `y_low(t)`
   for both foot pinning (§2.5) AND the shadow y, "because both items use one number". The actual code
   (`motion.plan_char`, last line of the function) sets `contact_y = feet_y` (the result of `ground_at(x)`),
   NOT `y_low(t)` — and that is the CORRECT choice, not a deviation to revert:
   - **Hop/jump** adds `dy` to the ROOT after pinning — if the shadow followed `y_low(t)` (which includes
     the hop), the shadow would BOUNCE WITH the character when jumping. A real projected shadow stays on the ground however
     high the character jumps — `ground_at(x)` doesn't change with `dy`, matching physical intuition.
   - **Breathing** is a POSE DEFORMATION (`torso_sy` scales around the root pivot), not a translation
     of the whole body — after A1 (2026-09-24, see D-042 item 2), `rig.fk_matrices` fully blocks
     `torso_sy` from propagating to `foot_bones`, so in theory `y_low(t)` is now perfectly stable
     when standing; but idle (§ idle layer, D-042 item 3) still leaves a tiny residual in
     `y_low(t)` from torso ROTATION (not scale) — using `ground_at(x)` (no FK recompute, no
     residual) keeps the shadow perfectly still on the ground whatever the breath/idle phase, matching
     the fact that a PROJECTED shadow doesn't depend on pose, only on the ground.

   In practice, after A1, `y_low(t)` and `ground_at(x)` coincide when the character is NOT hopping
   (as foot pinning is designed — feet stick to the ground), so the two differ visibly only during a hop; that
   is why `ground_at(x)` must be chosen, not a harmless coincidence.
3. Fill **a single flat colour** at fixed `alpha`. No band blur, no gradient — so still
   within the "no gradients, no volumetric shading" rule of `style.yaml`. A uniform 1 px feather is allowed
   as `cut_part` does, since that is anti-aliasing, not a light/dark band.

The shadow sits at the frame's contact `y`, so a `sitting` character on a chair/bed casts a shadow on the seat
rather than dropping to the floor — reusing the `Ground.surface_y` that `layout.ground_fn` already chose.

`sequence_box` must widen to cover the shadow: `frame_bbox` adds the four corners of the shadow mask after the affine.

The shadow is added only to the **render-time PNG sequence**, not to assets, so `asset_check.count_dominant_colors`
and G1 are unaffected. State this in the docstring so no one edits the wrong thing later.

### 2.7 Tighter floor, enforced not just requested (`animate/ground.py`)

**Prompt.** `ground_prompt` adds clear requirements: the polygon must hug the real walkable area; if the path is a
narrow strip the polygon must be that strip; **never** return a rectangle covering the whole lower half of the frame
when the picture only has a path.

**Mandatory check.** Asking isn't enough — add to `validate_ground`: a floor with ≤ 5 vertices, nearly
axis-aligned (every edge within 3° of horizontal/vertical) **and** area > 0.55 of the frame means vision didn't
bother looking → `LazyFloorError`, **inheriting `ValueError`** so every place catching `ValueError`
(`Ground.from_dict`, reading a broken cache) still works as before.

**Handling.** `load_or_build` catches `LazyFloorError` and asks again **once** with a stronger note
appended to the prompt; still the same → `Ground.default(fallback=True)` as now. This is layout, not
screening, so still not fail closed — the existing principle stays.

**Cache.** Add constant `GROUND_PROMPT_VERSION` written to `bg_XX.ground.json` next to `bg_sha1`; the cache
key is the pair `(bg_sha1, prompt_version)`. Today it keys only `bg_sha1`, so changing the prompt without changing
the background still accepts the old cache — wrong. Same pattern as `ANCHOR_VERSION` of `gems_assets`.

### 2.8 Demo default (`config/style.yaml`)

`default_formats: [vertical] → [horizontal]`. `scripts/render_one.py --lang` already defaults to `vi`,
no change needed.

## 3. Testing

Unit, pure numeric, no ffmpeg (the dev machine has no ffmpeg on PATH — e2e would skip silently):

- `_off_x` with `view_w < canvas_w`: start point outside the **window** edge, and the distance inside
  the window ≥ 90 % of the total.
- Speed profile: the integral of speed over the segment equals `|x1 − x0|` within 0.5 px; speed at
  `t0` and `t1` is 0; speed difference between adjacent frames at most `2 × v_max × dt / ramp` (upper
  bound of the cosine ramp derivative, the real factor is π/2 — take 2 for slack). Don't set the threshold as a
  percentage of speed: at 25 fps a 0.3 s ramp is only 7.5 frames, so up to ~20 % per frame is right.
- Idle layer: in a 12 s scene without movement, no 1 s window has every limb angle
  equal to 0; two different `char`s have offset phases.
- Foot pinning: with pose `walking`, the lowest limb-tip `y` after FK plus root is constant within
  1 px over the whole cycle. With `sitting`, `root_dy` keeps its effect (root not dragged down).
- `validate_ground`: axis-aligned rectangle covering 0.60 of the frame → `LazyFloorError`; the real
  path polygon of `bg_03` (13 vertices) → passes. Cache with a different `GROUND_PROMPT_VERSION` → ask again.
- `sequence_box` covers the shadow: new bbox ⊇ old bbox, and contains all four shadow mask corners.

Visual regression: rerun
`python scripts/render_one.py examples/co-be-quang-khan-do-gems.json --format horizontal --lang vi`
and compare by eye with the 2026-09-22 version. No numeric threshold for this step — it is for looking.

## 4. Order of work

2.8 and 2.1 first (one line each, gives an early comparison version), then 2.3 → 2.2 → 2.5 → 2.4 → 2.7 →
2.6. Shadow last because it depends on a correct contact mark (2.5, 2.7); doing the shadow first would only
emphasise a wrong foot placement.
