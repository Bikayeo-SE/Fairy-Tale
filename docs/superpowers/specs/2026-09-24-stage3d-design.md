# Design: 3D stage — CC0 characters, multiplane backgrounds, headless Blender

Date: 2026-09-24. Status: approved through brainstorming, awaiting an implementation plan.

Replaces the whole character animation path of `2026-09-21-gems-cutout-animation-design.md`,
`2026-09-22-rig-cutout-animation-design.md`, `2026-09-23-limb-cut-natural-rig-design.md` and
`2026-09-23-motion-grounding-design.md`. Those four specs describe a puppet cut from a flat image; this spec
drops that approach entirely. Script, voice, alignment, screening and publishing are unchanged.

## 0. Problem — measured evidence

The real render `co-be-quang-khan-do-gems-01-vi-vertical.mp4` (2026-09-24 13:49, 102.68 s) still has all
three faults that the previous four rounds of fixes could not touch:

1. **No walking.** `assets/chars/co-be-quang-khan-do/co-be/rig.json`: `hip` at y = 0.726,
   `knee_l` 0.768, `ankle_l` 0.841. Both legs take **11.5 %** of the rig image height, the thigh alone
   **4.2 %** (≈ 43 px on a 1024 image). The walk cycle rotates thighs ±25° (`config/rig.yaml`) → the knee tip moves
   ~18 px of the rig image → **~11 px on a 1920 frame**, mostly hidden under the dress hem. The walking engine
   runs correctly; the drawing has no legs to step with.
2. **One arm pose.** Talking gestures DO run (`upper_arm_near: -45` as configured), but the Voronoi
   partition assigned **the basket to the forearm bone**, so the basket flies up, sweeps across and covers the face. While walking,
   arms swinging ±20° on an arm ~110 px long on the rig image → a few pixels at release size.
3. **Detached lip-sync.** The mouth sprite is pasted over a face that **already has a painted mouth**. Also
   `out/work/co-be-quang-khan-do-gems-01/vi/mouth_cues.json` has `"stub": true` — Rhubarb isn't installed,
   lip-sync runs a mechanical A/B/C loop, unrelated to the dialogue.

**Common denominator:** we are trying to pull an articulated puppet out of a flat picture drawn in one specific
pose. Cutting by pixel distance cannot create a limb that doesn't exist in the picture, doesn't know what
is a prop, and has nothing behind a limb to reveal when it moves. **The limit is in the asset contract,
not in `motion.py`.**

## 1. Goals

- Characters with **full anatomy**: real walking, real hands, faces with a mouth as geometry.
- The stage is **real 3D space**: 3D camera, 3D floor, multiplane parallax, real shadows.
- Marginal cost per episode ~0 USD (rendered locally on the dev machine's GPU).
- Still passes G0/G1/G2/G3; still ffmpeg for the final assembly; still deterministic at the decision layer.

### Out of scope

Separate finger rigs; facial expression beyond the mouth (blinks, brows) in Phase 1–3; cloth/hair simulation;
changing the background style (still Gemini gouache paintings); AI video (see §9).

### Rejected approaches

- *Keep the cut-out rig and keep fixing*: four rounds proved the limit is in the assets.
- *Pose-driven video model (Wan 2.2 Animate)*: ~135 USD/month at 45 stories, ~3×
  the whole current cost, not deterministic, and **still needs 3D motion built first** to produce the driving
  video — i.e. doing almost all the work of this direction and then paying extra. Kept as the upgrade path (§9).
- *2D limited animation with a set of pre-drawn poses*: cheap and safe but the quality ceiling is limited
  animation, no camera angle changes. Kept as the fallback if Phase 0 fails.
- *Veo for the character layer*: hard block because `personGeneration` excludes children (`docs/07-MOTION.md`).

## 2. Central principle

**Blender is the renderer, not the source of truth.**

Every decision — who stands where, when they walk, which clip, how the camera moves, which mouth shape on which frame
— is computed in pure Python and written to `scene_plan.json`. The script running in Blender only reads that file and
rebuilds it, deciding nothing itself.

Three things this principle buys:

- Tests run **without Blender**: assert on `scene_plan.json`, as fast as the current test suite.
- Determinism at the decision layer, inspectable by a human when needed.
- A free upgrade path to Direction B: that same `scene_plan.json` is what produces the driving video.

## 3. Architecture

### 3.1 New module `storyforge/stage/`

| Module | Job |
|---|---|
| `cast.py` | Assembles characters: CC0 archetype + story palette + accessories → `CastSpec` |
| `plan.py` | Plans the acting: clip choice, floor paths, talk/listen windows, gestures → `scene_plan.json` |
| `backdrop.py` | Splits the background into `far`/`near` plates, checks the registration invariant, sets depth |
| `camera.py` | 3D camera (hold / pan_left / pan_right / push_in), two formats from one scene |
| `mouth.py` | `lipsync.py`'s `MouthCue` → mouth shape keys on the face |
| `render.py` | Calls headless Blender via `subprocess`, outputs a PNG sequence per scene |
| `blender/build_scene.py` | Runs **inside** Blender. Reads `scene_plan.json`, builds, renders. No business logic |
| `blender/measure_stage.py` | Runs inside Blender. Builds the scene then **samples bone positions per frame to JSON**, no render. Source of numbers for the Blender-tier acceptance criteria (§6.4) — takes the role of `scripts/measure_assets.py` from the 2D rig path |

### 3.2 Call order in the pipeline

```
ingest → comply.gate_script (G0)
       → stage.cast (assembled from config, NO AI call)
       → produce.images (background painting + split plates) → comply.gate_image (G1, image tier)
       → produce.voice → produce.align → animate.lipsync
       → stage.plan → stage.render (Blender)
       → comply.gate_image (G1, frame tier — grades rendered still images)
       → produce.assemble → comply.gate_upload (G2) → publish → observe.enforcement (G3)
```

G0 still precedes every paid call. `stage.cast` calls no AI so it can sit before `produce.images`.

### 3.3 What lives, what dies

**Lives unchanged:** `produce/timeline.py`, `produce/voice.py`, `produce/align.py`,
`animate/lipsync.py` (already returns the right `MouthCue`, only the consumer changes), `produce/assemble.py`,
`animate/keying.py` (now used to split background plates), all of `comply/` and the 30-script regression suite.

**Lives with a new role:**

- `animate/ground.py` — the floor quad vision returns is no longer a 2D baseline but the **floor plane
  in 3D**, derived by a 4-point homography with the camera focal length locked in `config/stage.yaml`.
  `LazyFloorError`, `GROUND_PROMPT_VERSION` and the ask-again-once mechanism stay.
- `animate/motion.py` — keeps the scheduling layer (`resolve_at`, `gesture_index`, `segment_time`,
  `_pose_track`, `talk`/`others_talk` windows, `cosine`, `ramp_profile`), drops the FK layer. The kept part
  moves to `stage/plan.py`.
- `animate/layout.py` — the semantics of columns `left`/`center`/`right` and depth `near`/`mid`/`far` **stay
  in the script**, but are no longer translated to frame px: `stage/plan.py` translates them to metre
  coordinates on the floor plane. The old file is deleted, the column table moves to `config/stage.yaml`.

**Dies (≈ 2,000 lines with tests):** `animate/rig.py`, `animate/puppet_render.py`, `animate/compose.py`,
`animate/presets.py`, `animate/layout.py`, the FK layer of `animate/motion.py`, rig image and magenta
mouth sheet generation in `produce/gems_assets.py`, rig checks in `animate/asset_check.py`
(`check_rig`, `gap_pairs`, `touch_pairs`), and `config/rig.yaml`.

Don't keep two paths in parallel. A second "just in case" path means two systems to maintain.

### 3.4 `scene_plan.json` schema

```json
{
  "plan_version": 1,
  "story_id": "co-be-quang-khan-do-gems-01", "lang": "vi", "format": "vertical",
  "scene_idx": 3, "fps": 25, "duration_s": 12.4, "output": [1080, 1920],
  "camera": {"move": "pan_left", "focal_mm": 40,
             "keys": [{"t": 0.0, "loc": [0.0, -8.0, 1.6], "rot_deg": [88.0, 0.0, 0.0]}]},
  "ground": {"quad_px": [[120, 1410], [960, 1380], [1010, 1880], [70, 1900]],
             "plane_z": 0.0, "solved_ok": true},
  "backdrop": {"mode": "multiplane",
               "layers": [{"image": "bg_03.far.png",  "y": -42.0, "size_m": [46.0, 26.0]},
                          {"image": "bg_03.near.png", "y": -5.5,  "size_m": [7.4, 4.2]}],
               "registration_diff": 3.1},
  "cast": [
    {"char": "co-be", "archetype": "child_girl",
     "materials": {"skin": "#E8C49A", "hair": "#1A1A1A", "garment_main": "#A6462E"},
     "accessories": [{"name": "rattan-basket", "slot": "hand_r"},
                     {"name": "triangle-scarf", "slot": "head"}],
     "path": [{"t": 0.0, "xy": [-4.2, 1.1], "facing_deg": 90.0},
              {"t": 3.4, "xy": [-0.6, 1.1], "facing_deg": 90.0}],
     "clips": [{"name": "walk",  "start_s": 0.0, "end_s": 3.4,  "blend_s": 0.3, "speed": 1.0},
               {"name": "talk_a","start_s": 3.9, "end_s": 7.2,  "blend_s": 0.3, "speed": 1.0},
               {"name": "idle",  "start_s": 7.2, "end_s": 12.4, "blend_s": 0.4, "speed": 1.0}],
     "mouth": [{"start_s": 4.08, "end_s": 4.23, "viseme": "B"}]}
  ],
  "provenance": {"blender": "5.2.1", "engine": "BLENDER_EEVEE_NEXT",
                 "cast_lib": 3, "plan_version": 1, "gpu": "…"}
}
```

Units: `xy`/`loc`/`size_m` are metres in Blender space; `t` is seconds from scene start; angles are degrees.
Axes: the floor lies on the plane `z = 0`, the camera looks toward `+y`.

## 4. Assets

### 4.1 Archetypes and how a character is assembled

`assets/cast/base/<archetype>.blend` — a rigged CC0 mesh, **shared skeleton**. Starting list:
`child_girl`, `child_boy`, `elder_woman`, `elder_man`, `adult_man`, `adult_woman`, `wolf`, `bird`.

The shared skeleton is what makes 45 stories/month feasible: **one clip library reused for every human
character**. Starting clips: `idle`, `walk`, `talk_a`, `talk_b`, `talk_c`, `point`, `sit_down`, `sitting`,
`surprised`, `listen`.

`config/cast/<archetype>.yaml` holds: the bone name mapping, standard height (metres), the accessory slot list,
the material slot list (`skin`, `hair`, `garment_main`, `garment_accent`, `shoes`), and the clip mapping.

The script changes `characters.<id>` from `body: humanoid` to:

```json
{"id": "ba", "archetype": "elder_woman",
 "palette": {"garment_main": "accent", "hair": "ink"},
 "accessories": ["crow-beak-scarf", "round-glasses"]}
```

The validator checks against `vocab.ARCHETYPES` and `vocab.ACCESSORIES` just like `body` today.

Gemini character sheets are **no longer rendered**, but are kept as **design reference** for choosing
archetype, colours and accessories. This also removes a whole family of problems: vision rig anchoring, `ANCHOR_VERSION`,
character magenta keying, mouth sheets, and case D-041 (the wolf drawn with fangs failing G1).

### 4.2 Vietnamese accessories — built in code

A CC0 library won't have the khăn mỏ quạ (crow-beak headscarf), nón lá (conical hat), áo bà ba (southern blouse), wicker basket. This is the price of choosing CC0.

`assets/cast/props/<name>.py` — each accessory is **a Python function building a mesh from parameters** (hat = truncated
cone; scarf = a plane wrapped around the head with a modifier; basket = cylinder + torus handle). With a flat-colour
thin-outline style simple solids are enough, and it is deterministic, 0 USD, and **testable by measurement** (bbox, vertex
count, attach slot) without looking.

Each accessory attaches to a **bone slot**: `head`, `hand_r`, `hand_l`, `back`. The basket-sweeping-across-the-face
bug disappears here by definition — not by patching, but because the basket *belongs to* the hand.

### 4.3 Appearance: pulling low-poly toward the gouache painting

Four layers, all runnable on both Cycles CPU and EEVEE. **No Shader-to-RGB** because it hard-locks to
EEVEE and we need Cycles CPU for the development path and for tests.

1. **Flat fill** — one colour per material, no gradient, no specular.
2. **Ink outline** — inverted hull (Solidify + backface + `ink` material), thickness compensated by distance so
   lines are as even as print.
3. **Palette lock** — every material takes from the story `palette`.
4. **Paper grain** — an overlay at compositing, so characters and background share one paper.

This is the **number one risk of the whole direction**, and there is no way to know in advance except a test render: that is the
content of Phase 0 (§7).

### 4.4 Multiplane background

Keep the **original painting intact** as today (one Gemini call, the G1 image tier grades exactly what it grades now).
From the original, two edit calls produce two plates:

- **`near`** — only the foreground elements, the rest magenta `#FF00FF`.
- **`far`** — the original with foreground removed and **the hidden parts painted in**.

Magenta keyed with the existing `animate/keying.py` (same `keying` config of the style).

**Size of each plate** follows from its depth and the camera field of view **at rest**: a plate at
distance `d` is set `2·d·tan(fov_v/2)` tall with width by frame ratio, so at rest it covers
exactly the frame. The farther the plate, the bigger it must be — that is the mechanism producing parallax as the camera moves.

**Registration invariant:** with the camera at rest, compositing `far` + `near` must reproduce the original within
tolerance: mean absolute difference per channel **≤ 6/255**, and **≤ 2 %** of pixels off by more than 24/255.
Not met → **fall back to `mode: "flat"` (one plate, no parallax for that scene)**, record `registration_diff` in the
plan and log a warning. This is layout, not screening, so it **does not fail closed**.

**Split layers only for scenes where the camera actually moves.** `hold` scenes use one plate. Estimated 1/3 of scenes:
450 edit images/month ≈ **+15 USD/month**, taking the total from 40–56 to **55–71 USD/month** (~0.7 USD/video).

### 4.5 3D floor

`ground.py`'s floor quad → plane `z = 0` by a 4-point homography, with the camera focal length locked in
`config/stage.yaml` (`focal_mm`). Consequence: characters walking on that plane **stick to the background in correct perspective for
free** — shrinking with distance follows from the camera, no more hand-tuned `depth_frac` table; and **shadows are
real shadows cast on the floor**, no more parallelogram forced by `squash`/`shear`.

A 4-point homography for one plane needs the focal length; we lock it and solve, accepting the error.
Solve failure (degenerate quad) → `solved_ok: false` and fall back to a default plane like
today's `Ground.default(fallback=True)`.

## 5. New config

- `config/stage.yaml` — `engine` (`BLENDER_EEVEE_NEXT` | `CYCLES`), `samples`, `focal_mm`,
  `outline_px`, `paper_grain`, `blender_bin`, `workers`, the `columns` table (`left`/`center`/`right`
  → metres) and `depth` table (`near`/`mid`/`far` → metres on the floor).
- `config/cast/<archetype>.yaml` — as in §4.1.
- `config/animate.yaml` — keeps `viseme_map`, `rhubarb_bin`, and camera preset names; **drops `layout`,
  `ground.depth_frac` and `parallax`**. Parallax is no longer a multiplier: it follows from depth
  in metres. Each camera preset amplitude (`zoom_max`, `pan_frac`) is reinterpreted as metres and degrees
  in `config/stage.yaml`.
- `config/rig.yaml` — deleted.

The Blender path follows the same convention as `rhubarb_bin`: `config` → env var `BLENDER_BIN` → PATH.
A path **configured but with no file → `ConfigError`** (fail loud), no silent fallback to anything.

## 6. Screening, determinism, tests

### 6.1 Screening

**Characters are no longer AI-generated content.** The G1 part grading characters moves from "per story" to
**once per archetype and per accessory**, versioned (`cast_lib`). Less AI surface means fewer
places for things to slip through.

The `G1 frame tier` (which caught the wolf fangs in D-041) keeps its role, only the image source changes: grade Blender-rendered
frames instead of ffmpeg-composited ones. The seven rules in `CLAUDE.md` stay; rule 7
(`ruleset_version` + `model_version`) is satisfied by the provenance string in §3.4.

### 6.2 Determinism

No byte-for-byte promise between two machines — a different GPU driver may shift a colour step. What is guaranteed:

- Every decision is in `scene_plan.json`; **that** is what tests compare, and it is pure Python.
- Same machine + same version → identical frames. Provenance goes into the manifest for tracing.
- Fixed seed on both engines; every time-based randomness source off (motion blur, TAA jitter).

### 6.3 Tests

- **Plan tier (most):** assert on `scene_plan.json`. No Blender needed, as fast as the current suite.
- **Render tier (few):** run Blender at 128×128, Cycles CPU, 1 sample; assert on measurements (alpha
  bbox, every colour in the palette ± tolerance, correct frame count).
- **Skips must be loud.** The lesson of `ffmpeg` missing from PATH making the whole e2e suite skip silently must not
  repeat: without Blender the test run **prints clearly which suite was skipped**, and a dedicated test guards exactly
  that.

### 6.4 Acceptance criteria — tied directly to the three reported faults

The "where measured" column is mandatory: a criterion that doesn't say where to measure can't be enforced.

| Fault | Measurement | Threshold | Where measured |
|---|---|---|---|
| No walking | Stance foot bone slide against the floor during the stance phase | < 2 px equivalent at 1080×1920 | Blender tier: script `measure_stage.py` samples bone positions per frame, exports JSON |
| No walking | Stride of one cycle / character height | ≥ 0.35 | Blender tier, same script |

`foot_slide_px` can now be constrained at the plan tier thanks to `walk_cycles` (Task 4, `storyforge/stage/plan.py`):
the number of `walk` clip cycles played on each path segment is computed from the real distance divided by the clip's own
`stride_m`, instead of guessing from `WALK_SPEED_MPS`. The placeholder character (`archetype: placeholder`,
`figure.py`) derives `stride_m` directly from the geometry of the action it builds itself so it always matches — a CC0 mesh wanting that
benefit must measure its real `stride_m` and write it into `config/cast/<archetype>.yaml` (see the GPU checklist,
Step 6): without the measurement `stride_m` is `null` and Blender keeps the clip's original pace, and feet will slide.
| One arm pose | Number of **distinct** gesture clips used in one episode | ≥ 4 | Plan tier: counted on `scene_plan.json` |
| One arm pose | Every talk window longer than 1.5 s has at least one gesture clip over it | 100 % of windows | Plan tier |
| One arm pose | Standard deviation of wrist position in a scene with dialogue / character height | ≥ 0.04 | Blender tier, same script |
| Detached lip-sync | The mouth is head geometry (no pasted sprite) | true by construction | Plan tier: the mouth sprite pasting path no longer exists |
| Detached lip-sync | `mouth_cues.json` of the published version | `stub == false` | Already blocked by G2 |

## 7. Phasing

**Phase 0 — Spike, and a blocking gate.** Install Blender; one CC0 character; toon + outline; one walk cycle;
render 3 s at 600×900 with Cycles CPU; composite onto exactly
`assets/scenes/co-be-quang-khan-do-gems-01/vertical/bg_02.png`. Grade two questions: *does it sit inside the gouache
painting*, and *how many seconds per frame*. Time threshold: ≤ 2 s/frame at 600×900 Cycles CPU 32
samples; above that a GPU is mandatory before going further. **Failing on appearance → stop and rediscuss,
fall back to 2D limited animation; don't carry on by inertia.**

**Phase 1 — Backbone.** Survey and settle the CC0 source for each archetype, record it in
`docs/06-COPYRIGHT.md`. `scene_plan.json`, `build_scene.py`, 3D camera, floor from `ground.py`, one background
plate. Render one whole episode.

**Phase 2 — Acting.** Clip library, talking gestures, bone-attached props, real Rhubarb lip-sync
(install the binary, drop the stub).

Added beyond the original plan: **a placeholder character** (`archetype: placeholder`, `storyforge/stage/figure.py`
+ `config/cast/placeholder.yaml`), built entirely in code, reading no mesh file. Reason: the machine writing
Tasks 8–11 had no Blender/GPU/CC0 mesh, so the whole acting chain (paths, gestures, lip-sync,
props) was only checked by plan-tier tests, and nobody had SEEN or MEASURED a real rendered frame
running through `--stage3d`. The placeholder separates two kinds of failure: if a §6.4 threshold fails on the CC0 mesh
but the placeholder (deliberately built to meet all three thresholds) stays green, the fault is in the mesh file itself (missing
`stride_m` measurement, wrong bone names, …); if the placeholder fails too, the fault is in the chain
(`stage/plan.py`/`build_scene.py`/`measure_stage.py`). Sample script:
`examples/stage3d-placeholder.json`, trial checklist: `docs/superpowers/plans/2026-09-24-stage3d-gpu-checklist.md`
Step 0-bis.

**Phase 3 — Multiplane.** Generate `far`/`near` plates, the registration invariant, real camera movement.

**Phase 4 — Cleanup.** Delete the 2D rig path (§3.3), update `docs/DECISIONS.md`, `docs/07-MOTION.md`,
`docs/06-COPYRIGHT.md`, `CLAUDE.md`; rerun `python -m storyforge.comply.regression`.

## 8. Open risks

| Risk | Closed by |
|---|---|
| Low-poly look clashes with the gouache painting | Phase 0 is a blocking gate; on failure fall back to 2D limited animation |
| ~~No GPU on the dev machine (Intel HD 630)~~ Dev machine has a Radeon Pro 5300M, EEVEE default since D-067 | Machine without GPU: Cycles CPU. **EEVEE runs only on GPU, and headless EEVEE is not supported on Windows** — the machine needs a logged-in session, the daily schedule can't be set up as a service |
| CC0 lacks some archetypes (wolf, bird) | First job of Phase 1; if missing, build in code like accessories |
| CC0 clip library lacks `sit_down`, `point` | Build with keyframes in Blender Python — still deterministic, still in `scene_plan.json` |
| Mesh and clip licences | Prefer CC0 (Quaternius) for both over Mixamo; record each source in `docs/06-COPYRIGHT.md` |
| Registration invariant fails often | Fall back to one plate; if the failure rate is high, consider generating backgrounds by layer from the start instead of editing from the original |

## 9. Upgrade path to Direction B (not doing now)

If higher motion quality is wanted later: `scene_plan.json` + the built Blender scene is exactly what
produces the **driving video** for Wan 2.2 Animate (open weights Apache-2.0; fal.ai 0.04 USD/s @480p,
0.06 @580p, 0.08 @720p). Render one mannequin/skeleton pass from the existing scene, supply the character image as
reference. Nothing in this spec needs redoing. Estimated cost ~135 USD/month at 45 stories,
so only open it with a clear reason.

## 10. Decisions to update before writing code

1. **D-035** ("one single `filter_complex` per scene") — no longer true for the 3D path: layer compositing
   moves into Blender, ffmpeg only encodes + subtitles + audio. The original rule in `CLAUDE.md` (no
   `moviepy`, assemble with ffmpeg) still holds for the final assembly.
2. **D-037, D-039 → D-043** (cut-out rig, vision anchoring, rig fps, `pan_margin`) — mark as superseded.
3. **`docs/07-MOTION.md`** — the conclusion "cut-out rig is the right upgrade" must be re-recorded with the measured
   evidence in §0.
4. **`docs/06-COPYRIGHT.md`** — add a section on mesh and motion clip licences.
5. **`CLAUDE.md`** — section "Known pitfalls": remove cut-out rig pitfalls, add Blender pitfalls
   (EEVEE has no CPU mode; headless EEVEE doesn't run on Windows; `--factory-startup` to ignore user
   config when run automatically).

## 11. Phase 1 results (Task 11 — §6.4 measuring tools)

**No real scene measured yet.** The machine doing Task 11 had no Blender, no GPU, no mesh files —
couldn't run `scripts/measure_stage.py` on any scene. No number in this section is a real
measurement; what follows only records what is done and what is still owed, so the first run with Blender knows
at once what to do, instead of rereading the whole task.

Done, verifiable without Blender (543 → 553 tests green, increase exactly equal to the new tests added):

- `storyforge/stage/measure.py::check_thresholds` — checks the three §6.4 thresholds, full TDD
  (`tests/test_stage_measure.py`, 9 cases, including exactly-at-threshold and "missing key is a violation").
- `CastSpec.bones` / `CharPlan.bones` — the mesh's real bone names (from `ArchetypeConfig.bones`, already
  in `config/cast/child_girl.yaml`) now travel the same route `clip_actions` did, all the way to the JSON
  `measure_stage.py` reads. `PLAN_VERSION` 2 → 3.
- `storyforge/stage/blender/measure_stage.py` — code readable, not yet runnable. Three things fixed relative to
  the brief's draft (no guessing bone names, searching the whole subtree for the armature, metre→pixel conversion derived
  directly from `geometry.project_point` instead of a made-up ratio) — details in `task-11-report.md`.
- `scripts/measure_stage.py` — CLI shell; smoke-tested the part NOT needing Blender (reads the plan, no
  Blender found → exit code 2, no crash).

Still owed, only doable on a machine with Blender:

- Run `scripts/measure_stage.py` on a real `scene_plan.json` from Task 10 and write the real numbers into
  this very section (replacing this whole text).
- Confirm `_find_armature` finds the right armature with a real glTF structure (not just by reading the code).
- Confirm the bone names `bones.foot_r`/`bones.hand_r` in `config/cast/child_girl.yaml` match the real CC0
  mesh — the `bones`/`clips` tables in that file are still UNVERIFIED ASSUMPTIONS from Task 8.

## 12. Long backgrounds and the follow camera (D-070, 2026-12-23)

A scene with `world_m` lets the camera slide with the character. Contract between three parts:

- `plan.camera_track` produces one x for EVERY frame, rounded to whole canvas pixels; `build_scene` takes `camera_move: follow` with
  exactly one key per frame and refuses if any is missing.
- `compose` scrolls each background layer by `x × world_px_per_m × rate`. Layers `main` and `do` have rate 1 so the ground stays still under the stance foot.
- `scripts/draw_worlds_co_be.py` draws by the constant `M` = `world_px_per_m` / 1.2. Changing camera angle, focal length or `depth_m.mid` means
  redrawing backgrounds; `tests/test_long_backdrop.py` guards this number.

Known limits: only one character depth (`mid`); 1–3 frames of foot slide remain at start-up or stop in some legs.
