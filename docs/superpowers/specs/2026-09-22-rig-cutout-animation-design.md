# Design: cut-out rig with limbs, a Python renderer for the character layer, ground anchoring

Date: 2026-09-22. Status: approved through brainstorming, awaiting an implementation plan.
Replaces §4 (pose assets) and §5 (character presets, mouth overlay) of
`2026-09-21-gems-cutout-animation-design.md`; the rest of that spec stays.

## 0. Problem

The real render of `co-be-quang-khan-do-gems-01` showed two faults:

1. **Characters stand still.** Each character is a single monolithic pose PNG; presets only move/rotate the whole
   block with ffmpeg `overlay` expressions. `overlay` rounds coordinates to integer pixels, so a
   3 px oscillation becomes a staircase; with no separate limbs there can be no walking or gestures.
2. **Placement is off the background.** `layout.py` puts the sprite bottom in a fixed slot (`baseline: near 0.84`) regardless
   of the background: the `lying` wolf floats above the bed, the girl stands off the path.

## 1. Goals

- Characters have **real body motion**: walking across the scene (stepping legs, swinging arms, no
  foot slide), gestures while talking, smooth breathing in place, animated pose changes (sitting down, pointing,
  startling) instead of hiding them behind a cut.
- Three body types: `humanoid`, `quadruped`, `bird`.
- **Smooth motion at a low fps** (12 fps "on twos"), real coordinates, no pixel staircase.
> Update 2026-09-23 (`2026-09-23-motion-grounding-design.md` §2.1): the rig runs at 25 fps, 1:1 with
> the video. The "on twos" part above no longer holds.
- Characters **stick to the background's ground**: stand on the path, sit/lie on the bed, shrink as they move away.
- Still deterministic, still ffmpeg via `subprocess` with one `filter_complex` per scene (D-035), still passes
  G0/G1/G2; `assemble` and `textbook-2color` unchanged.

### Out of scope

Facial expression other than the mouth (blinks, brows); finger rigs; interpolating between two Gemini images; AI
video for characters (keeps the conclusion of `07-MOTION.md`); parallax derived from ground position.

### Rejected approaches

- *Disassembled parts sheet drawn by Gemini*: cells not at the same scale, assembly doesn't fit,
  needs an extra trial-assembly check.
- *AI video of characters on magenta*: Veo blocks children, line boil, drifts toward realism, not deterministic.
- *Rig entirely in ffmpeg* (rotate + nested overlays): no sub-pixel, no multi-level nested
  rotation, the filter chain balloons.

## 2. Rig assets

### 2.1 Script

`characters.<id>.body: humanoid | quadruped | bird`, default `humanoid`. The validator checks against
`vocab.BODIES`.

### 2.2 Rig image

Each character gets **one** rig image on magenta instead of the `standing.png`, `walking.png`… images:

| body | Rig pose in the prompt | Keypoints vision returns |
|---|---|---|
| humanoid | 3/4 view facing right, both arms spread down at ~40°, legs slightly apart, full body, mouth closed | `head_top, neck, shoulder_l, shoulder_r, elbow_l, elbow_r, wrist_l, wrist_r, hip, knee_l, knee_r, ankle_l, ankle_r` (13) |
| quadruped | side view facing right, four legs clearly apart, tail clear of the body, mouth closed | `nose, nape, shoulder, hip, tail_root, tail_tip, front_near_root, front_near_foot, front_far_root, front_far_foot, back_near_root, back_near_foot, back_far_root, back_far_foot` (14) |
| bird | side view facing right, near wing raised, tail clear of the body | `beak, nape, body_center, wing_root, wing_tip, tail_root, tail_tip, feet` (8) |

`_l`/`_r` on humanoid is **draw layer order**, not anatomy: `_l` = the strokes in the RIGHT half of the image = the
NEAR layer (rig faces right). Vision is asked by image half — "the shoulder near the camera" is a question with no answer
on a front-on drawing (D-040); `rig_anchor` also FORCES the convention geometrically, swapping the whole limb chain
(`shoulder→elbow→wrist`, `knee→ankle`) when the model assigns them backwards. `near`/`far` on quadruped is the leg near/far from the camera.

Paths: `assets/chars/<slug>/<char>/rig.raw.png` (Gemini, magenta) → key (`keying.py`,
unchanged) → `rig.png` (RGBA) + `rig.json`:

```json
{"body": "humanoid", "facing": "right", "raw_sha1": "…", "anchor_version": 2,
 "keypoints": {"head_top": [0.51, 0.06], "neck": [0.50, 0.24], "…": "…"},
 "mouth_center": [0.53, 0.17], "mouth_width": 0.05}
```

Vision is **one call** per rig (keypoints + mouth anchor together), JSON schema per `body`. Each joint is asked
as an object `{"x": …, "y": …}` with named axes — a 2-number array makes the model return `[y, x]` for some joints
(D-039); the prompt states that the origin is top-left and the direction each axis increases. It takes pixels and normalises
to 0–1 by image size itself (lesson from `mouth_anchor` 2026-09-22). Missing keypoint, outside 0–1, or
broken JSON → **fail closed** (regenerate on the D-034 escalation ladder, then the human queue). `anchor_version`
(= `gems_assets.ANCHOR_VERSION`) is written into rig.json/manifest/`model_version`: change how you ask and old rigs
cache-miss by themselves. Failing G1 ONLY because of anchors ("outside alpha", "missing keypoint") → `reanchor_rig`
asks vision again on the old `rig.raw.png` (once per rig per run) instead of paying for a new image.
A cache miss from a stale anchor goes the same way: `generate_rig(force=False)` re-anchors the old image first, and only enters
the escalation ladder when there is no usable image left (missing file, broken image, different `body`) or when `force=True`.
The mouth set `mouth_A..F.png` is generated as before. The rig prompt is `RIG_PREFIX` + look + rig pose
description per `body` + `gems.rig_suffix` (flat magenta, full body, no shadow).

Old pose images (`<pose>.png/.json`) stay on disk, the pipeline no longer reads them; `needed_poses`,
`build_poses`, `check_pose` are removed.

### 2.3 Splitting into parts (`animate/rig.py`, no model)

Bones per `body` (declared in `config/rig.yaml`, §3.1). Every pixel with alpha > 0 is assigned to the **nearest
bone** by point-to-segment distance (Voronoi partition by segments): no orphan pixels,
props (a wicker basket) go to the nearest forearm by themselves. Each part mask is then **dilated by `joint_overlap_px`**
(default 6 px on a 1024 image) into neighbouring regions so joints don't gap when rotating; 1 px feathered edge as in
keying. Parts are cropped to the mask bbox, storing the pivot (root joint) in local coordinates.

| body | Parts (layer order, back to front) |
|---|---|
| humanoid (11) | `upper_arm_far, forearm_far, thigh_far, shin_far, torso, head, thigh_near, shin_near, upper_arm_near, forearm_near` — `forearm` includes the hand, `shin` includes the foot; `near` = `_l` |
| quadruped (7) | `front_far, back_far, tail, body, head, front_near, back_near` — single-segment legs |
| bird (5) | `tail, legs, body, head, wing` |

Pivots: `head` at `neck` (humanoid) / `nape` (quadruped, bird); `torso`/`body` at `hip`/`shoulder`
(rig root); limbs at their root joint; `tail`/`wing` at `tail_root`/`wing_root`.

`facing: left` → flip the image, keypoints `x → 1 − x`, swap `near`/`far` (flipped once, when building the Puppet).

Cache: `work/rig_parts/<char>/<part>.png` + `parts.json`, keyed by `raw_sha1` — a regenerated rig is
re-cut.

### 2.4 G1 asset tier: `check_rig` (replaces `check_pose`)

Kept: alpha covers 15–70 %, bbox doesn't touch the edges, colour count after quantisation ≤ `pose_max_colors`. Added:

- **keypoints inside alpha**: each keypoint has an alpha > 0 pixel within radius `kp_tol_px`;
- (removed) **near/far shoulder swapped**: `rig_anchor` already forces `_l` into the right half of the image at anchoring time, so the invariant
  cannot be violated; this check and the `shoulder_min_dx_frac` threshold are gone (D-040);
- **limb gap** (`gap_pairs`, background band — measures SEPARATION): a 3 px wide band at the midpoint between two bones must contain
  ≥ 30 % alpha = 0 pixels. Only for pairs whose inter-bone distance is stable across poses: the two
  **shins** (`shin_near`/`shin_far`, below the knee — clothing covers the space between the thighs even
  when the legs are clearly apart, D-040) on `humanoid`; near front/back legs on `quadruped`. Empty on `humanoid_robe`
  (the dress is one piece, no legs to measure) and on `bird` (wing/body moved to touch, see below).
- **stuck to the body** (`touch_pairs`, shared boundary after `rig.partition` — measures ADJACENCY): the background band measures the wrong
  invariant for arm/body pairs — the band direction depends on the arm angle per pose and can cross the coat flap without
  touching arm or body (D-040 addendum, four real rigs: the grandmother failed "limb gap" 0/22/4/0 % although her arms were clearly spread).
  Measures `boundary_touch_fraction` = the fraction of the 4-connected rim around the limb mask that falls in the body mask, must be
  ≤ `limb_touch_max_frac` (35 %; measured 0–20 % on four real rigs). Pairs: `humanoid`/`humanoid_robe` —
  `[forearm_near, torso]` + `[forearm_far, torso]`; `quadruped` — `[front_near, body]`; `bird` —
  `[wing, body]`. The two measurements complement each other (they don't replace each other): `check_rig` runs both independently.

Failing → regenerate with the reason (`note`) up to `asset_check.max_attempts` → human queue, as in D-034.
Thresholds in `style.yaml: gems-cutout.asset_check` (adds `kp_tol_px`, `limb_gap_min_frac`, `limb_touch_max_frac`).

**Cost**: 1 image + 1 vision per character (before: 3–5 images + 3–5 vision).

## 3. Puppet, poses, animation, renderer

### 3.1 `config/rig.yaml`

```yaml
version: 1
fps: 12                    # rig_fps: character frames per second; the camera stays at render.fps
joint_overlap_px: 6        # on a 1024 rig image
tween_s: 0.4               # pose change via actions
bodies:
  humanoid:
    bones:                 # name: {parent, from, to, z} — from/to are keypoints
      torso:         {parent: null, from: hip, to: neck, z: 4}
      head:          {parent: torso, from: neck, to: head_top, z: 5}
      upper_arm_near: {parent: torso, from: shoulder_l, to: elbow_l, z: 8}
      forearm_near:  {parent: upper_arm_near, from: elbow_l, to: wrist_l, z: 9}
      # … far, thigh, shin
    poses:                 # angles (degrees, relative to parent, positive = clockwise when facing right)
      standing:  {}
      walking:   {}        # walk cycle applied on top
      sitting:   {thigh_near: -80, thigh_far: -80, shin_near: 85, shin_far: 85, root_dy: 0.32}
      pointing:  {upper_arm_near: -70, forearm_near: -20}
      surprised: {upper_arm_near: -120, upper_arm_far: -110, torso: -6, head: -8}
      leaning:   {torso: 12, head: -6}
      lying:     {torso: 90, head: 0, thigh_near: 10, thigh_far: 10, root_dy: 0.55}
    cycles:
      walk:                # keyframes by phase 0–1, cosine interpolation; stride relative to height
        stride_frac: 0.45  # distance of one cycle / character height
        thigh_near: [[0, 25], [0.5, -25], [1, 25]]
        thigh_far:  [[0, -25], [0.5, 25], [1, -25]]
        shin_near:  [[0, 0], [0.25, 30], [0.5, 0], [0.75, 5], [1, 0]]
        upper_arm_near: [[0, -20], [0.5, 20], [1, -20]]
        upper_arm_far:  [[0, 20], [0.5, -20], [1, 20]]
        root_bob_frac: 0.015   # UPDATE: removed in 2026-09-23-motion-grounding-design.md §2.5 — body bob while
                                # walking now emerges from stance-foot pinning on the leg geometry, no more hand-tuned constant
    layers:
      breath: {torso_scale_y: 0.015, head_deg: 2, period_s: 3.0}
      talk:
        gestures:          # 3 patterns, chosen by hash (char, line_idx)
          - {upper_arm_near: -45, forearm_near: -30, rise_s: 0.3}
          - {upper_arm_near: -30, forearm_near: -60, rise_s: 0.25}
          - {upper_arm_far: -40, forearm_far: -35, rise_s: 0.35}
        head_nod_deg: 3
        torso_lean_deg: 3
      listen: {head_deg: 4}
      shake: {amp_px: 4, dur_s: 0.5, rate_hz: 12}
      hop:   {amp_frac: 0.05, period_s: 1.0}
  humanoid_robe: {…}   # ankle-length dress: see below
  quadruped: {…, cycles: {trot: …}}
  bird:      {…, poses: {standing: {}, flying: {…}}, cycles: {flap: …}}
```

`humanoid_robe` (D-040) for characters in ankle-length dresses/coats — in the drawing **the legs don't exist as
parts**, rigging thigh/shin would invent structure the drawing doesn't have. Differs from `humanoid`: drops `thigh_*`/`shin_*` and
the `knee_*`/`ankle_*` keypoints; adds keypoints `hem` (middle of the hem), `foot_near`, `foot_far`; bone `skirt`
(`parent: torso`, `hip → hem`, `weight: 1.5`) and two `foot_near`/`foot_far` (`parent: skirt`, `hem →
foot_*`, z above `skirt`). `cycles.walk` sways `skirt` ±6°, the two feet ±12° in antiphase, arms swing as in
humanoid, `root_bob_frac` 0.012 (UPDATE: removed together with `humanoid` — see
2026-09-23-motion-grounding-design.md §2.5). `sitting` = `skirt: -12` + `root_dy: 0.30`; `lying` = `torso: 90`,
`skirt: 10`. `gap_pairs: [[forearm_near, torso]]`. Arm/head bones and all of `layers` are **copied verbatim** from
`humanoid` so `layers.talk.gestures` (pointing at `upper_arm_near`, `forearm_near`…) and `motion.py` run identically —
`plan_char` only uses `body.cycles[body.locomotion].keys`, no need to know which body.

The existing `POSES` vocabulary maps 1-1 to each body's `poses`; adds `flying` (`bird` only).
Loader checks: every bone in `poses`/`cycles`/`layers` must be in `bones`; `from`/`to` must be
keypoints of that body.

### 3.2 `animate/rig.py` — `Puppet`

`Puppet.from_assets(rig_png, rig_json, body_cfg, facing)` → parts (RGBA numpy, local pivot,
parent, z), original height (rig px). Forward kinematics:
`world(bone) = world(parent) ∘ translate(pivot_parent→pivot_bone) ∘ rotate(angle)`; the root is
`torso`/`body`, placed at `(x_root, y_root)` with `scale`. Pure function: `fk(pose: dict[str, float],
root: (x, y, scale)) → dict[bone, Affine]`.

### 3.3 `animate/motion.py` — `plan_char(...) → list[Frame]`

Input: `SceneChar` (pose, motion, actions, pos/depth/facing), speaking windows, line start times,
others' line start times (for `listen`), `vlen`, `Ground` (§4), `BodyCfg`. Output: every frame at
`rig.fps`: `Frame(t, angles: dict[bone, deg], root: (x, y, scale), torso_scale_y, viseme)`.

Layers **add angles** in order, each with an ease (cosine) envelope in/out:

1. **Base pose** — from `pose`; `actions` changing pose → tween `tween_s`.
2. **Locomotion** — path `x(t)` from motion: `walk_in_*` (from outside the canvas into slot `pos`, constant
   velocity `stride_frac × height / cycle_s` — no position easing, since the footsteps make the rhythm; stops on
   arrival), `walk_out_*` (leaves slot `pos` off canvas at scene end), `walk_to_<pos>` (between
   two slots, starting at `actions.at` or t = 0), `fly_*` likewise for bird (flight path is a gentle arc,
   negative `root_dy`). **Cycle phase advances with distance**: `phase += |dx| / (stride_frac × height)`
   → the foot on the ground has velocity ≈ 0; velocity = 0 makes the cycle amplitude fade over 0.3 s. `y_root`,
   `scale` come from `Ground.at(x)` **every frame** (§4). Old `enter_*`/`exit_*` = `walk_in_*`/
   `walk_out_*` (humanoid, quadruped) or `fly_*` (bird).
3. **Breathing** — `torso_scale_y ± breath.torso_scale_y`, head `± head_deg`, phase offset by
   `hash(char_id) % period`.
4. **Talk / listen** — within a speaking window: arm raised per gesture pattern (chosen by
   `hash((char, line_idx)) % 3`, up over `rise_s`, hold, down at sentence end), head nod `head_nod_deg` in
   the first 0.3 s of each sentence, torso leans `torso_lean_deg` toward frame centre. While someone else talks: head turns
   `listen.head_deg` toward the speaker.
5. **Effects** — `shake` (x offset), `hop` (y offset), `lean` (torso angle) per `layers`.

Viseme per frame: Rhubarb cue (already shifted to local time) → `viseme_map` → sprite name or
`None`; a frame falling between two cues takes the cue containing `t` (half-open).

Defaults without `motion`: speaking → layer 4 on, otherwise breathing only; `pose: walking` without
a path → `walk_in_<side opposite pos>`.

### 3.4 `animate/puppet_render.py`

`render_char(puppet, frames, mouths, box) → seq_dir`: each frame → FK → `Image.transform(AFFINE,
BICUBIC)` per part (real coordinates, sub-pixel) → composite by z onto a transparent RGBA canvas.
**The mouth is composited here**: the viseme sprite is a child of `head` (pivot = `mouth_center` in head coordinates,
scaled by `mouth_width`), so it follows the head when nodding/tilting.

Output box fixed for the whole sequence = union of all frame bboxes (computed from FK before drawing) + 8 px margin, even
dimensions, clipped to the canvas. Writes `work/<lang>/<fmt>/puppets/<idx>/<char>/%04d.png` and `meta.json`
(box `x, y` on canvas, `fps`, `frames`, `raw_sha1`). Cache hit when `meta.json` matches
`(raw_sha1, hash(frames), box)`.

Parallel by scene (same `ThreadPoolExecutor` as compose; the renderer runs before that scene's
ffmpeg). Estimated ~50 ms/frame/character → a 10 s scene ≈ 6 s per character.

## 4. Ground anchoring (`animate/ground.py`)

### 4.1 One vision call per background

Runs right after the background passes the G1 background tier, per scene × format. Pixel results → normalised 0–1, saved
to `assets/scenes/<story>/<fmt>/bg_<idx>.ground.json`:

```json
{"horizon_y": 0.42,
 "floor": [[0.0, 0.62], [1.0, 0.60], [1.0, 1.0], [0.0, 1.0]],
 "surfaces": [{"kind": "bed", "top": [[0.05, 0.71], [0.55, 0.69]], "front_y": 0.86}]}
```

- `floor`: polygon of the standable/walkable area (path, floor). `surfaces[].kind ∈ {bed, chair, rock,
  table}`, `top` is the polyline of the top edge.
- Local check: `horizon_y` smaller than every `y` of `floor`; polygon ≥ 3 points within 0–1; `floor`
  area ≥ 10 % of the frame.
- Failing the check or an API error after tenacity → **does not fail closed** (layout, not screening):
  use `Ground.default()` = today's fixed grid (horizon 0.45, floor the bottom 40 %), record
  `ground_fallback: [idx…]` in `render_log` and `log.warning`. The stub returns `Ground.default()`.
- Ground JSON does not go through the VLM rubric.

### 4.2 `Ground` and `layout.py`

`Ground.at(x, depth) → (y_feet, scale)`; `Ground.surface_at(x, kinds) → y | None`.

- `x` still follows the `pos` column; a script may set `chars[].x: 0–1` to override.
- `y_feet(x, depth)` = `horizon_y + (floor_bottom_y(x) − horizon_y) × depth_frac[depth]`
  (`animate.yaml: ground.depth_frac: {near: 0.85, mid: 0.60, far: 0.35}`), clamped into the `floor`
  polygon along column `x` (column not intersecting `floor` → nearest column that does).
- **Size by perspective**: `height = height_near × (y_feet − horizon_y) /
  (floor_bottom_y(x) − horizon_y)`, clamped to `[layout.height.far, layout.height.near]` (existing table
  per format).
- `pose ∈ {sitting, lying}` and there are `surfaces` → bottom placed on the `top` of the surface nearest `x`
  (`kinds` by pose: sitting → bed/chair/rock; lying → bed/rock); none → floor.
- `walk_*`: the renderer calls `Ground.at(x)` every frame → walking a diagonal path keeps feet on it, shrinking
  with distance. A `walk_to_*` target outside `floor` → clamped to the nearest point in the polygon.
- `x` (the `pos` column or `chars[].x`) is the **drawing centre** (alpha bbox of the rig, `PuppetGeom.ext_left/right`), not
  the root pivot; `motion.plan_char` clamps the rest centre and the `walk_to_*` target column into the camera window at `zoom_min`
  (frame / zoom_min, centred on canvas) with margin `EDGE_MARGIN_PX` (16 px) — a standing character is not cut by the frame edge.
- `height` is also multiplied by `body.height_mult` of `rig.yaml` (humanoid 1.0; quadruped 0.55; bird 0.25).
- `Placement` is gone: only `layout.ground_fn(char, fmt, output, cfg, ground, body)` remains; `parallax` is taken from
  `depth` in `puppet_render`, `flip` from `motion.facing_left_for`.

## 5. Script and compose integration

### 5.1 Vocabulary (`core/vocab.py`)

- `BODIES = (humanoid, humanoid_robe, quadruped, bird)` (`humanoid_robe` = ankle-length dress/coat, D-040;
  same 7 poses and same `walk_*` as `humanoid`).
- `POSES` adds `flying` (`bird` only; humanoid/quadruped with `flying` → error). `bird` accepts only
  `standing`, `flying`.
- `MOTIONS` keeps the old 9, adds `walk_in_left/right`, `walk_out_left/right`,
  `walk_to_left/center/right`, `fly_in_left/right`, `fly_out_left/right`. `fly_*` on a non-`bird`
  body → error; `walk_*` on `bird` → error.
- `chars[].actions: [{"at": <seconds | "line:N" | "end">, "do": <pose | motion>}]`. `line:N` = start
  of the N-th dialogue line (0-based) **in the scene**; `end` = `vlen − tween_s − 0.6`. `at` beyond the scene
  length or a nonexistent `line:N` → error at planning (before rendering).
- `chars[].x: float 0–1` optional.

`Scene.text(lang)`, G0, the rewriter do not read `body`/`actions`/`x` — screening is untouched.

### 5.2 `compose.py`

`Layer` drops `pose_png, x_expr, y_expr, rotate_expr, mouth_*`; replaced by `seq_pattern, seq_fps, frames,
x, y (int), parallax`. Graph per scene:

```
[0] color canvas
[1] background scale/crop → overlay
[2..] -framerate <rig.fps> -i puppets/<idx>/<char>/%04d.png
      → overlay=x='X − (parallax−1)·pan_offset(t)':y=Y:eval=frame:format=auto
→ format=yuv444p → perspective camera (eval=frame) → scale → setsar → yuv420p
```

No more mouth overlay, `rotate`, `enable`. A 12 fps sequence on a `render.fps` background: ffmpeg holds
frames — exactly "on twos". The renderer always produces the full `ceil(vlen × rig.fps)` frames and compose cuts with
`-t vlen`, so no `-loop` is needed.

> Update 2026-09-23 (`2026-09-23-motion-grounding-design.md` §2.1): the rig runs at 25 fps, 1:1 with
> the video. The "on twos" part above no longer holds.

`presets.py` keeps only the camera (`camera_quad`, `camera_pan_offset_t`, `default_camera`); delete
`char_xy`, `char_rotate`, `windows_expr`, `default_motion` and the corresponding tests. `MotionsCfg`
in `config.py` removed; `animate.yaml` drops the `motions` block (moved to `rig.yaml: layers`), adds
`ground.depth_frac`.

### 5.3 `pipeline.py`

`build_poses` → `build_rigs` (once per character; vision keypoints + mouth anchor in one call; G1
`check_rig`). After the background passes the G1 background tier → `ground.build(bgs, vision)`. In the lang/format loop:
`motion.plan_scene` → `puppet_render.render_scene` → `compose.build_scene_job` (takes the sequence
folder). `mouth_cues` still computed once per lang, fed into `motion` instead of compose. The G1 composited-frame
tier grades the middle frame as in D-035. `gems_assets.json` also records `rigs`, `ground`.

`render_one.py --stub-images --stub-voice` runs the whole new path.

## 6. Screening, stubs, testing, docs

**The seven rules** are unchanged. G0/G2 untouched. G1: the asset tier replaces `check_pose` with `check_rig`;
the background tier and composited-frame tier stay (`ruleset_version`, `model_version` into `screenings`).

**Stubs**: `FakeGemsGen` receives `RIG_PREFIX` → draws a stick figure with separate colour blocks per body (reads
"humanoid/quadruped/bird" from the prompt); `StubVision` returns keypoints from the stub geometry and
`Ground.default()`.

**Unit tests** — `tests/test_rig.py`: union of masks = alpha (no orphans), neighbour overlap ≥
`joint_overlap_px`, flip → `x = 1 − x` and near/far swapped; FK rotating the arm 90° → wrist at the right coordinates;
`rig.yaml` references only real bones/keypoints. `tests/test_motion.py`: the foot on the ground has velocity ≈
0, phase ∝ distance, fades out on stopping; two characters breathe out of phase; `line:N` gives the right second; tween
`tween_s`; `at` beyond the scene → error; default motion. `tests/test_puppet_render.py`: correct frame count, even
dimensions, non-empty alpha, correct viseme per frame by cue, mouth follows the head when nodding.
`tests/test_ground.py`: `at(x)` inside the polygon, scale monotonic in y, sitting goes onto the surface, fallback
sets the flag, local check fails. `test_compose.py`: filter references the sequence, no `enable`/`rotate`.
`test_asset_check.py`: arm stuck to body → fail, keypoint outside alpha → fail.
`test_script_parser.py`: `body`, `flying`, `fly_*`, `actions`.

**E2e** (`requires ffmpeg`): a 3 s stub scene, 2 characters `walk_in` + talking → mp4 with correct duration, the middle
frame has characters; 3-scene stub story through `assemble`; `textbook-2color` comes out as before.

**Docs**: `DECISIONS.md` D-037 (rig from a single rig image + Voronoi; Python renderer for the character layer,
ffmpeg composites the scene; mouth composited in the renderer), D-038 (ground anchoring with vision, grid fallback, not
fail closed); update `07-MOTION.md` "Deterministic animation path"; gems-cutout spec §4–5 note
pointing to this spec; `CLAUDE.md` section "Known pitfalls" adds: vision returns pixels even when asked for 0–1.

## 7. Roadmap

After every step the pipeline still runs, `--stub-*` is green, `textbook-2color` doesn't break:

1. Rig: `vocab.BODIES`, prompt + vision keypoints/mouth, `rig.py` partition + FK, `check_rig`,
   stubs.
2. `rig.yaml` + `motion.py` + `puppet_render.py` (not wired into the pipeline yet; unit tests).
3. Wire up `compose`/`pipeline`, remove the ffmpeg mouth overlay, remove character presets, e2e stub.
4. Ground: vision + `ground.py` + `layout.py` + walking paths on the ground.
5. Real render of `co-be-quang-khan-do` gems, watch, tune `rig.yaml`; record D-037/D-038.
