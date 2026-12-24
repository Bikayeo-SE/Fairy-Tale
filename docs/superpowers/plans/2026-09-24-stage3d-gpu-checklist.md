# 3D stage — checklist that must be run on a machine with a GPU (Task 8 handover)

The machine that wrote `storyforge/stage/blender/build_scene.py` (Task 8) **has no Blender, no GPU, and
no `assets/cast/base/child_girl.glb`**. All the code was written according to exactly what `scene_plan.json`
really contains (`storyforge/stage/plan.py`), but **the steps below have never been run, not once**, and
they must be run on a GPU machine before Task 8 counts as done. This is the exact list of commands + things to
observe, taken from Steps 2–4 of `task-8-brief.md`, plus the new observations drawn from the round of 9 fixes in
`task-8-report.md` (fix 1, 3, 5).

Since Task 7 (Phase 2) there is also **Step 0-bis**, run BEFORE all the steps below: one pass using a placeholder
character (`archetype: placeholder`, built entirely in code, with no mesh file at all). Step 0 onwards
(and Steps 1–6 in general) is the **CC0 mesh path** — it requires downloading the real `child_girl.glb`, run AFTER Step 0-bis.
With Step 0-bis there is a line of comparison: if the CC0 mesh misses a threshold, Step 0-bis tells you at once whether
that is a pipeline bug (`stage/plan.py`, `build_scene.py`, `measure_stage.py`) or something specific to the
CC0 mesh file itself — because the placeholder character is DELIBERATELY built to meet all three §6.4 thresholds.

## Step 0-bis — Trial run with the placeholder character, no mesh download needed

```bash
python scripts/render_one.py examples/stage3d-placeholder.json --stage3d --lang vi --format vertical \
    --stub-images --stub-voice --skip-gates --out out/renders/stage3d-holder/ep.mp4 --work-dir out/renders/stage3d-holder/work
```

**`--stub-images` is mandatory.** Without this flag, even with `--stage3d`, the command above still calls the real Gemini API
to generate character sheets and scene backgrounds (`pipeline.py`: the `stage3d` branch only skips
`build_rigs`/`build_mouths`, it does NOT skip `chars.build_sheets`/`gems_assets.build_backgrounds`) —
meaning this "no mesh download needed" step still silently requires a valid `GOOGLE_APPLICATION_CREDENTIALS`/Gemini
key in `.env` and costs money, even though the point of Step 0-bis is to run on a machine with nothing installed
besides Blender. `FakeGemsGen`/`StubVision` have been checked (used when `--stub-images` is set,
`storyforge/produce/stubs.py`): the fake background still has a clear sky/ground horizon (upper half is
sky, lower half is ground, plus grain noise) and the fake ground (`StubVision`) returns fixed coordinates — enough for the human
eye to judge whether the placeholder character stands correctly on the image floor (question 4 below), so we chose
to add `--stub-images` rather than keep real images: Step 0-bis then really needs nothing but Blender, just
as its name says.

When it finishes, open the video, watch it and answer four questions:

1. Does the character **take steps** (not slide sideways)?
2. Do the hands **change pose** between lines of dialogue?
3. Does the mouth **move**?
4. **How big** is the character in the frame?

Then measure with numbers:

```bash
python scripts/measure_stage.py out/renders/stage3d-holder/work/vi/vertical/stage/02/scene_plan.json
```

**The puppet is built to MEET all three §6.4 thresholds** (`foot_slide_px`, `stride_ratio`, `wrist_std_ratio`) —
that is the whole value of this step. If it misses, the fault is in the pipeline (`stage/plan.py`,
`build_scene.py`, `measure_stage.py`), not in the asset — quite unlike Step 6 below, where
`foot_slide_px` is EXPECTED to miss with the CC0 mesh because its `stride_m` has not been measured (see the Step 6 note).

**Known exception to "meets all three thresholds": a character that walks while talking gets foot slide — this is a
design decision still left open, NOT a bug to go hunting.** The talking gesture clips (`talk_a`–`talk_d`,
`storyforge/stage/figure.py`) only key arm/body bones (`upper_arm_r/l`, `hand_r/l`), and never
key `foot_r`/`foot_l`. When a talking window long enough (> `MIN_GESTURE_S`) overlaps a walk, `clip_track`
(`storyforge/stage/plan.py`) **REPLACES** the `walk` clip outright with the gesture clip over exactly that span instead of
running the two clips in parallel (the base track is split into two pieces, one each side, and the gesture takes the middle) — so while the
gesture plays, both legs fall through to the base NLA track underneath and are held still at the last pose of `walk`,
while the root bone keeps translating along `path`. `measure_stage.py` measures `foot_slide_px`
by taking the foot bone position in world space over the spans treated as "standing still" — a
frozen foot that is still drifting with the root reads as exactly the large slide this metric was made to
catch. If you see `foot_slide_px` fail in a scene with a character that walks while talking: this is a known behaviour, not
a bug in this run, and Step 6 has not created new debt — handling it (matching the feet to the root while the gesture
overrides the walk path, or not letting a gesture cut in while the character is walking) is Phase 2 work, not yet decided.

The `measure_stage.py` command just above measures scene 2 of `stage3d-placeholder.json`, where `co-be` both
has `motion: enter_left` and has dialogue — computed with `build_scene_plan`/`char_path` in pure Python (no
Blender needed): the distance walked into the scene in the shipped configuration (`pos: left`, `depth: mid`,
`WALK_SPEED_MPS = 1.1`) is about 1.42 m, finished at **≈ 1.6 s from the start of the scene's video**; `co-be`'s first
line of dialogue in this scene (based on the stub voice's estimated duration, `chars_per_second`
in `config/voice.yaml`) only starts at **≈ 10.3 s**. These two spans do NOT overlap (they are
~8.7 s of standing still apart) — so the `foot_slide_px` measurement in this exact command is NOT dominated by the exception above; missing the
threshold here is a real signal (see Step 4), not caused by walking while talking. You only need to remember the exception above
when building your own script/probe where a character talks while stepping.

### Install Rhubarb Lip Sync (mandatory before enabling publish)

The Phase 2 spec says it clearly: "real Rhubarb lip-sync (install the binary, drop the stub)".

**CORRECTION of a false statement in the previous checklist (re-checked in the code 2026-09-27):** the previous version said
"`gate_upload` (G2) blocks a build whose `mouth_cues.json` has `"stub": true` — so while it is a stub it cannot be
published". **That is wrong.** `gate_upload.run` currently only checks `g0_passed`/`g1_passed`, that subtitles match the approved
text, and sample frames — **`lipsync_stub` is not among them**. That flag is WRITTEN to
`gate_status.json` (`pipeline.py`) but nothing reads it to block yet; exactly as D-035, section *Reconsider if*, recorded:
"G2 must reject `lipsync_stub: true` once publish is enabled (currently only records the flag, does not block)", and the tightening sits
in Stage 4 (`2026-09-22-gems-stage5-real-render.md` item 649).

So Rhubarb is **debt against the Phase 2 spec, not a hard gate in the current code**. Install it because we do not
want to release fake lip-sync, not because you count on G2 to block it for you.

The four steps below only cover the **Windows** path. The project's dev machine is an Intel macOS (see the environment section at
the end of this file) — the version for both platforms, including removing quarantine and checking the architecture, is in
`docs/08-SETUP-KEYS.md` section 11. That is the authoritative version; the four steps below are kept for Windows machines.

1. Download the Windows build of [Rhubarb Lip Sync](https://github.com/DanielSWolf/rhubarb-lip-sync/releases)
   (`rhubarb-lip-sync-*-Windows.zip`), unzip it into a fixed folder (for example
   `C:\tools\rhubarb\rhubarb.exe`).
2. Put the path in `.env`:
   ```
   RHUBARB_BIN=C:\tools\rhubarb\rhubarb.exe
   ```
3. Check by rendering again **WITHOUT** `--stub-voice`:
   ```bash
   python scripts/render_one.py examples/stage3d-placeholder.json --stage3d --lang vi --format vertical \
       --stub-images --skip-gates --out out/renders/stage3d-holder/episode-rhubarb.mp4 --work-dir out/renders/stage3d-holder/work-rhubarb
   ```
   (still `--stub-images` — same reason as the smoke-test command above; only drop `--stub-voice` so Rhubarb runs on
   a real voice.)
4. Open `out/renders/stage3d-holder/work-rhubarb/vi/mouth_cues.json`, confirm `"stub": false` — if it is still
   `true`, `RHUBARB_BIN` does not point to the right place or the binary is not installed; go back to steps 1–2.

## Step 0 — Missing assets: mesh, licence, script declaration (HARD BLOCK, CC0 mesh path)

`assets/cast/base/` **does not exist in the repo** — without this folder every step below dies
right at `bpy.ops.import_scene.gltf` (file not found). Three things must be done before touching Step 1:

1. **Download the mesh.** You need a rigged character mesh, in `.glb` format, placed at
   `assets/cast/base/child_girl.glb`. Prefer true CC0 (e.g. Quaternius) over Mixamo — Mixamo is usable
   but the Adobe licence is not fully free CC0 (see
   `docs/superpowers/specs/2026-09-24-stage3d-design.md`, Phase 1 risk table: "Mesh and clip
   licence"). At least two actions are needed: walking (`walk`) and standing still (`idle`) — a missing `walk` is a hard block at
   Step 1 item 1 below.
2. **Record the licence.** Create `assets/cast/base/LICENSES.md` (does not exist yet) — `config/cast/child_girl.yaml`
   already has a comment pointing at exactly this path (`CC0 mesh — source and licence recorded in
   assets/cast/base/LICENSES.md`), and a missing file contradicts that very comment. Minimal template:

   ```markdown
   # 3D character mesh licence

   ## child_girl.glb
   - Source: <download URL>
   - Author / publisher: <name>
   - Licence: <CC0 1.0 / actual licence name>
   - Download date: 2026-XX-XX
   ```

3. **Declare `archetype` in the script.** The validator (`storyforge/ingest/script_parser.py`) has long allowed
   `characters.<id>.archetype`/`palette`/`accessories`, but **no script in the repo
   declares them** — including `tests/fixtures/gems-script.json` used in Steps 5/6 below. Running `--stage3d`
   on an unedited script blows up right at the planning layer (`build_scene_plan`, BEFORE it touches
   Blender, deliberately, in keeping with the pipeline's G0-before-everything):

   ```
   ValueError: scene 1, character 'co-be': missing `archetype` — declare characters.co-be.archetype
   (one of vocab.ARCHETYPES) to use the 3D path (--stage3d)
   ```

   Fix it by adding to the script's `characters.<id>` object (for example the character `co-be` in
   `tests/fixtures/gems-script.json`):

   ```json
   {
     "archetype": "child_girl",
     "palette": {"garment_main": 1},
     "accessories": ["rattan-basket"]
   }
   ```

   `palette`/`accessories` set to `{}`/`[]` are also valid (they do not override default colours/accessories) — only
   `archetype` is mandatory. Do this for EVERY character that appears in the script used for testing
   (`gems-script.json` has three characters: `co-be`, `ba`, `soi` — all three need an archetype if you want to run
   all three scenes).

## Step 1 — List the real action and bone names in the mesh file (HARD BLOCK, CC0 mesh path)

```bash
"/c/Program Files/Blender Foundation/Blender 4.2/blender.exe" -b --factory-startup --python-expr "
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath='assets/cast/base/child_girl.glb')
print('ACTIONS:', sorted(a.name for a in bpy.data.actions))
print('ARMATURES:', [o.name for o in bpy.context.scene.objects if o.type=='ARMATURE'])
print('BONES:', [b.name for o in bpy.context.scene.objects if o.type=='ARMATURE' for b in o.data.bones])
print('MATERIALS:', sorted({s.material.name for o in bpy.context.scene.objects if o.type=='MESH'
                             for s in o.material_slots if s.material}))
# The two lines below catch two 'produces output instead of failing' bugs that the build_scene.py fix round (task-8-report.md,
# fix 3 and fix 5) found — neither one reports an error by itself, it just renders wrong silently if skipped:
print('NLA_TRACKS_EXISTING:', [
    (o.name, [t.name for t in o.animation_data.nla_tracks])
    for o in bpy.context.scene.objects if o.type == 'ARMATURE' and o.animation_data
])  # a glTF with several animations creates a SEPARATE track for EACH animation — build_scene.py now removes them all
    # before laying down its own tracks (apply_clips); if this list is empty then child_girl.glb has no
    # extra animations and there is nothing more to worry about here, but you must still SEE the line printed empty, not
    # guess it.
import mathutils
zs = [
    (o.matrix_world @ mathutils.Vector(c)).z
    for o in bpy.context.scene.objects if o.type == 'MESH'
    for c in o.bound_box
]
print('HEIGHT_WORLD_M:', (max(zs) - min(zs)) if zs else None, '— compare with the declared height_m: 1.20')
"
```

Observe and fix in exactly this order:

1. **Does `ACTIONS` contain any name that can be mapped to `walk`?** The `clips` key in `config/cast/child_girl.yaml`
   is currently an **unverified assumption** (stated in that very file). If no action is
   plausible for walking (`Walk`, `Walking`, `walk_cycle`, …) → **STOP, do not go on to the later steps**.
   Handle it as the risk item "CC0 clip library lacks a clip" in
   `docs/superpowers/specs/2026-09-24-stage3d-design.md`: find another CC0 pack that has `walk`, or build the
   clip yourself with hand keyframes. This is a hard block because `apply_clips()` in `build_scene.py` will `SystemExit`
   as soon as it cannot find the action — there is no way around it.
2. Edit `clips:` in `config/cast/child_girl.yaml` to match the names printed under `ACTIONS`. A missing clip
   for a secondary pose (`sit_down`, `point`, `surprised`) can temporarily point to an `idle` action confirmed to exist,
   and be recorded as Phase 2 debt (not a hard block — the character still has a valid base clip, just not
   the right secondary pose).
3. Edit `bones:` to match the printed `BONES` — **`measure_stage.py` (Task 11) now requires reading
   `bones.foot_r` and `bones.hand_r`** to measure foot slide/wrist amplitude (spec §6.4): a wrong name here
   is no longer debt that can wait for Phase 2, it makes `measure_stage.py` blow up with `SystemExit` at once (`armature
   ... has no bone ...`) in the very Step 4 run below.
4. Compare the printed `MATERIALS` with the slots in `mats = {...}` that `build_scene.py` infers from names
   (`skin`, `hair`, `garment_main`, `garment_accent`, `shoes`). If the CC0 file's original material names
   do not contain these keywords as substrings (e.g. the mesh uses `Material.001` or another language),
   `build_scene.py` will print `WARNING ... matches no slot ... using fallback` straight to the console when
   Step 2 runs — read that log carefully, do not just see that the output has colour and call it done (the colours could all be
   fallbacks, happening to look "fine" while wrong against the tale's palette).
5. Read the `NLA_TRACKS_EXISTING` and `HEIGHT_WORLD_M` just printed. A non-empty `NLA_TRACKS_EXISTING` means
   `child_girl.glb` carries more than one animation — nothing needs fixing (fix 3 in `build_scene.py` removes
   all foreign tracks before laying down its own), but know it in advance so it is not a surprise. A `HEIGHT_WORLD_M`
   far from `1.20` (several tens of % or more) is a sign that the CC0 mesh is at an unusual scale — `build_scene.py`
   will rescale by this ratio (fix 5) and PRINT the scale factor at Step 2, but if the factor is too large (e.g. > 3× or
   < 0.3×) then also suspect the `height_m` declared in `config/cast/child_girl.yaml`, do not assume
   the scale factor is right.

## Step 2 — Run a minimal plan by hand, confirm it builds (CC0 mesh path)

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -c "
from pathlib import Path
from storyforge.core.config import load_archetype, load_stage
from storyforge.stage import plan as P
arche = load_archetype('child_girl')
scfg = load_stage()
sp = P.ScenePlan3D(
    plan_version=P.PLAN_VERSION, story_id='smoke', lang='vi', fmt='vertical', scene_idx=1,
    fps=25, duration_s=1.2, output=(128, 128), camera_move='hold', focal_mm=40.0,
    engine='CYCLES', samples=32, outline_m=0.012, sensor_mm=36.0,
    device=scfg.device, release_width=128,
    camera=[P.CameraKey(0.0, (0.0, 0.0, 1.55), (1.3, 0.0, 0.0))], backdrop=[],
    cast=[P.CharPlan(
        char='co-be', archetype='child_girl', mesh='child_girl.glb', height_m=1.2,
        materials={'skin': '#E8C49A'}, accessories=[], clip_actions=arche.clips, bones=arche.bones,
        path=[P.PathKey(0.0, (0.0, 4.0), 90.0)],
        clips=[P.ClipRef('walk', 0.0, 0.4, 0.1, 1.0),
               P.ClipRef('idle', 0.4, 0.8, 0.1, 1.0),
               P.ClipRef('walk', 0.8, 1.2, 0.1, 1.0)],
        mouth=[],
    )],
    provenance={})
sp.to_json(Path('out/smoke/scene_plan.json'))
print('ok')
"
"/c/Program Files/Blender Foundation/Blender 4.2/blender.exe" -b --factory-startup -P storyforge/stage/blender/build_scene.py -- out/smoke/scene_plan.json assets/cast/base out/smoke/frames
```

A note against the original brief: the `ScenePlan3D(...)` call here uses **keyword arguments for every field**, deliberately
— `CharPlan` (and `ScenePlan3D`) have changed field order several times across fix rounds (added `bones` between
`clip_actions` and `path` in v3; added `device`/`release_width` in v4), and calling them **positionally** with
a number of arguments that still matches is the most dangerous kind of bug: no `TypeError` is raised, arguments just
silently slide into the wrong slot (for example the `PathKey` list lands in `bones`, the `ClipRef` list lands in `path`) and
`to_json` still writes a JSON file that looks valid — only `build_scene.py` dies with `KeyError: 't'` when
reading it back, very far from where the real wrong call was. Keyword arguments are immune to field reordering.
`plan_version` is now **4** (see `storyforge/stage/plan.py`: v2 added `engine`/`samples`/`outline_m`/
`sensor_mm`, v3 added `bones`, v4 added `device`/`release_width`) — a missing mandatory field
raises `TypeError` right where `ScenePlan3D`/`CharPlan` is constructed, before it can touch Blender. An old
`plan_version` is blocked by `from_json` with a clear `ValueError` — not applicable here because this script
builds `ScenePlan3D` directly in Python, it does not read it back from old JSON.

Second note (second fix round, `task-8-report.md` section "Fix 2"): the original smoke plan had only ONE `ClipRef`,
so `track_hi` (NLA) never received any strip and the whole two-track crossfade path — the riskiest
mechanism, never observed experimentally even once — was never built or rendered. The three
`ClipRef`s above (`walk` 0.0–0.4 s, `idle` 0.4–0.8 s, `walk` 0.8–1.2 s) force both `track_lo` and
`track_hi` to hold real strips (alternating even/odd, see `apply_clips`), so only this run really tests
the blending (`blend_in`/`blend_out`) between `walk` → `idle` → `walk`.

Observe:

- The last line printed must be `BUILD_SCENE_OK 30` (1.2 s × 25 fps rounded = 30 frames).
- `out/smoke/frames/` must contain exactly 30 `.png` files.
- Read back the WHOLE console log above the `BUILD_SCENE_OK` line: every `WARNING build_scene: ...` line
  (material matching, empty slot) is a signal to go back to Step 1 item 4 — do not ignore it because the render still "runs
  through".
- If a `SystemExit` names a specific mesh/clip/action: that is a missing-data error (wrong mesh path,
  clip not fixed in Step 1), not a bug in the script — fix the config and rerun, do not edit
  `build_scene.py` to "let it through". The one exception, `the track does not have any space to accommodate this
  new strip` (if you still hit it despite the consistent rounding in `apply_clips`, see `task-8-report.md` Fix 2 item
  3), IS a bug in the script, not in the config — report it, do not widen `blend_s` on your own to dodge it.

## Step 3 — Open ONE PNG frame and look at it (HARD BLOCK, CC0 mesh path)

No automated check in this checklist can answer "can the character actually be SEEN, or
is it just a black silhouette?" — an ink outline (inverted hull, `add_outline`/`ink_material` in
`build_scene.py`) rendered with the wrong material still produces the RIGHT NUMBER of frames with the right motion (Step 4 below stays green),
only the colour is wrong: the whole ink shell covers the character instead of just a thin line at the edge. Open
`out/smoke/frames/` in any image viewer (or `Image.open(...).show()` in the same `python
-c` command as Step 2), and look at a frame in the middle of the range (not the first/last — the outline shows most clearly when the character
is in a pose with many silhouette contours, for example mid-step):

- **The character is visible with a THIN ink line around the edge** → correct.
- **A solid black blob/patch, with no skin/hair/clothing colour inside** → the ink outline is covering the character —
  check `ink_material` (mix of Emission/Transparent by `Backfacing`) for a broken link, and
  whether `use_backface_culling` is on for the ink material.
- Transparent (only the background, nothing visible) → the character renders in the wrong position/out of frame, or
  `film_transparent` leaves the whole frame empty — check `sensor_mm`/`focal_mm` and the camera position first.
- **Look closely for black speckles on the character's body (z-fighting).** The second fix round (`task-8-report.md`,
  Fix 2 item 8) reversed the polarity of `ink_material` (the ink is now on the front face after flipping normals, see the
  `ink_material` docstring) and left one question open: `sol.offset = 1.0` (in `add_outline`) makes the inner face
  of the shell coincide exactly with the body surface — in theory the depth test should still favour the body, so
  We did NOT change `offset` on that reasoning alone, but nobody has observed it on a real GPU. If you see real black
  speckles (different from the thin line at the edge, which is correct), that is the first evidence of z-fighting — the known
  fix is to lower to `sol.offset = 0.0` in `add_outline`.

## Step 4 — Confirm the character REALLY moves (HARD BLOCK, CC0 mesh path)

This is the case that broke the project's four previous render rounds (the 2D rig once slid sideways without the legs
stepping) — **do not skip this step even if Step 2 printed `BUILD_SCENE_OK`**, because printing the right frame count does not
prove the frames contain motion.

**Necessary but NOT sufficient:** the measurement below only counts pixels that differ between the first and last frame —
a solid black blob (exactly the Step 3 bug) that MOVES still gives a large `n` and passes this assert. So
Step 3 (opening a PNG and looking) cannot be skipped just because Step 4 is green, and Step 4 cannot replace Step 3.

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -c "
from pathlib import Path
from PIL import Image, ImageChops
fs = sorted(Path('out/smoke/frames').glob('*.png'))
a, b = Image.open(fs[0]).convert('L'), Image.open(fs[-1]).convert('L')
diff = ImageChops.difference(a, b)
n = sum(1 for p in diff.getdata() if p > 8)
print('pixels changed between first and last frame:', n)
assert n > 50, 'character does NOT move — the clip was not applied, see apply_clips'
print('OK: there is motion')
"
```

- `n > 50` is mandatory. A low or zero `n` → **HARD BLOCK, do not count Task 8 as done**. Possibilities to check
  in order: (a) has `apply_clips` been silently swallowed by a `SystemExit` (not possible, but check the
  full log, not just the last line); (b) is the armature found (`next(... o.type == "ARMATURE" ...)`) the
  object that carries the `Walk` action; (c) does the NLA strip have a `frame_end` beyond 30 frames, or has it been cut to 0
  frames by rounding (`f1 = max(f0 + 1, ...)` makes that unlikely, but still check by eye in the Blender
  GUI if in doubt).
- While at it, also check: is the character facing the right way, at the right place in the frame (try grabbing frame 5
  with the Blender GUI or open the PNG and look) — if it is off/zoomed wrong, the likely cause is the focal-length
  `sensor_fit` bug (see the comment at the top of `build_scene.py`). `sensor_mm` is now read straight from `PLAN["sensor_mm"]`
  (the plan carries it from `config/stage.yaml`, there is no longer a hard-coded constant to edit by hand) — if it is still off,
  compare `PLAN["sensor_mm"]` in `scene_plan.json` with `config/stage.yaml: sensor_mm` before
  suspecting anything else.

## Step 5 — Run a whole episode through the real pipeline (`render_one.py --stage3d`, CC0 mesh path)

> Rewritten 2026-09-28 from the real run of plan `2026-09-28-mesh-to-finished-video.md` (tier B).
> The old version of this step described Phase 1 (no lip-sync, `foot_slide_px` "expected to fail", a 1.20 m character)
> — all of that has changed, see D-049…D-058.

Steps 2–4 only build a minimal hand-written plan. This step runs the REAL 3D path through
`storyforge/produce/pipeline.py` (plan EVERY scene → call Blender per scene → assemble → mux), on a
three-scene script with two mesh archetypes and one puppet:

```bash
KEEP_PUPPETS=1 python scripts/render_one.py examples/stage3d-mesh-3scenes.json --stage3d --lang vi \
    --format vertical --stub-images --stub-voice --skip-gates \
    --out out/renders/stage3d-mesh-3scenes/ep.mp4 --work-dir out/renders/stage3d-mesh-3scenes/work
```

- Required on disk: `assets/cast/base/kenney_female_b.glb` (`child_girl`), `kenney_female_c.glb`
  (`elder_woman`), `Textures/colormap.png`, and `cube_pets/animal-fox.glb` + `cube_pets/Textures/colormap.png`
  (`wolf`, a SEPARATE FOLDER because the atlas is a different file with the same name) — source and sha256 in `assets/cast/base/LICENSES.md`.
- `--skip-gates`: the output must NOT be published. `KEEP_PUPPETS=1` keeps `stage/*/frames` (transparent PNGs, canvas
  resolution) — better evidence than the frames of the assembled video.
- **Time** (Intel Mac, Cycles CPU, 1296×2304 canvas): ~9 s/frame, a 1051-frame episode ≈ 1 hour 50 minutes.
  The pipeline does NOT resume from where it stopped — a failure in scene 3 loses the first two scenes too. Check the poses with a small
  plan (Step 2) first; `measure_stage.py` rebuilds a scene without rendering, so run it on the plan of all
  three scenes BEFORE rendering (get the plan by wrapping `stage_plan.build_scene_plan` and blocking
  `stage_render.render_scene` — the pipeline builds all the plans before calling Blender).

**Answer the four questions with extracted IMAGES, on every render** (do not substitute green tests or metrics):

1. **Are there footsteps, or a sideways slide — and does it MOVE FORWARD?** Use a FIXED crop on the PNG sequence
   of a scene with `walk`: the character must shift gradually across the crop, legs alternating. A crop that follows the bounding box
   of each frame will HIDE the marching-on-the-spot bug (D-058 — two renders were lost to this).
2. **Do the hands change pose between lines, and does the swing read as talking?** Compare the `idle` frame with `talk_*`.
   With a mesh, gesture angles are declared per archetype (`gesture_angles`, D-050).
3. **Does the mouth move?** Crop the face close on several consecutive frames within one line; count the differing pixels.
   The Kenney mesh has a painted mouth — `mouth_decal` erases it and builds the lip-sync shapes (D-051).
4. **How big is the character, and is it WHOLLY inside the frame?** Measure the bounding-box height on RELEASE frames (canvas
   ÷ `canvas_scale`), and inspect the `left`/`right` columns: the scene's moving camera (`push_in`/`pull_out`) zooms in up to
   `zoom_max`, so the visible area is only ~72% of the canvas (D-057).

And look at two more things no metric catches:
- **The `idle` phase after walking:** both legs must be together, not one leg drawn up (D-056 — a glTF clip missing channels leaks
  the `walk` pose).
- **A scene with two glTF characters:** both must move (D-055 — the action name gets renamed `.001` by Blender).

Known debt: `geometry.walkable_polygon` is still not used when placing characters — with a real background image, a character
may "float" relative to the ground painted in the picture; look at the assembled frame, not only the bare PNG.

## Step 6 — Check against the acceptance thresholds (`measure_stage.py`, CC0 mesh path)

```bash
python scripts/measure_stage.py out/renders/stage3d-mesh-3scenes/work/vi/vertical/stage/02/scene_plan.json
```

Measure a scene with a character that WALKS WHILE TALKING — in this script that is scene 2 (`co-be` and `soi` both walk in and then speak).
`check_thresholds` scores EVERY character in the scene, so a scene with someone standing still will fail `stride_ratio` —
that is not a bug. Exit code 0 = all four thresholds met (the three of §6.4 + `walk_track_ratio`, D-059); 1 = violation; 2 = could not run
Blender.

Results of the tier-B run 2026-09-28 (after D-058):

| | `foot_slide_px` (< 2,0) | `stride_ratio` (≥ 0,35) | `wrist_std_ratio` (≥ 0,015) | `walk_track_ratio` (< 0,8) |
|---|---|---|---|---|
| `co-be` (mesh `child_girl`, piston) | 0,0001 | 0,377 | 0,048 | 0,196 |
| `soi` (mesh `wolf`, Cube Pets, pace) | 0,0001 | 0,700 | 0,051 | 0,195 |

Reading the numbers correctly:
- **The three §6.4 metrics do not measure whether the character MOVES FORWARD** — `stride_ratio` is leg amplitude RELATIVE TO THE ROOT; a
  character that marches on the spot and then teleports still passes all three (D-054 drew the wrong conclusion for this reason).
  `walk_track_ratio` (D-059) fills that gap: the largest deviation of the root from the planned path within the
  `walk` window, divided by height — a real marching-on-the-spot case measured 2.45. Still pair it with question 1 of Step 5: the metric measures the root, not
  the shape of the gait.
- `foot_slide_px` ≈ 0 with a mesh is CORRECT, not suspicious: the pinned point (`pinning.floor_contact_end`) is exactly
  the point the metric tracks, and with piston legs the sole is always flat, so it is the true floor contact point (D-054, D-058).
- The puppet (`placeholder`) still measures 1.313 / 0.458 / 0.032 / 0.259 on the same scene — matching D-048, the puppet
  path did not change through the whole mesh fix round. The tier-B script now uses a real wolf (D-060).
- `measure_stage.py` rebuilds the scene from `scene_plan.json`, no render needed — run it BEFORE a long
  render, not only after.

## Step 7 — Commit

Only commit after Steps 1–4 are all green (Steps 5–6 are run to KNOW the real state, they are not blocking
conditions — `foot_slide_px` is expected to fail, as said in Step 6).

`storyforge/stage/blender/__init__.py` and `storyforge/stage/blender/build_scene.py` **were already committed
earlier** (including the round of 9 fixes in `task-8-report.md`) — do not `git add` them again as if they were
new files unless you REALLY changed `build_scene.py` while running this checklist (if so, that is a
new bug; record it in `task-8-report.md`, do not edit to "let it through" as said in Step 2). The ONLY thing
this checklist can still leave uncommitted is `config/cast/child_girl.yaml` (Step 1, items
2–3: fixing `clips:`/`bones:` to match the real mesh file) and the NEW file `assets/cast/base/LICENSES.md` (Step
0, item 2). The mesh file `assets/cast/base/child_girl.glb` is already excluded by `.gitignore` (item G of the last
fix round before handover) so it does NOT show up in `git status` — do not try to `git add -f` it. If you edited
`tests/fixtures/gems-script.json` to add `archetype` (Step 0, item 3), consider using a separate COPY
for probing instead of editing the fixture shared by the test suite — if you edit it directly anyway, that is also
a valid change to commit (the current tests inject `archetype` at run time, they do not read it from the fixture,
so editing the fixture breaks no existing test):

```bash
git add config/cast/child_girl.yaml assets/cast/base/LICENSES.md
git commit -m "stage: fix clips/bones in child_girl.yaml to match the real actions/bones of child_girl.glb; record mesh licence"
```

If `git status` shows any other file changed besides `config/cast/child_girl.yaml`, stop and work out
why — do not `git add -A`. Another session may be editing `storyforge/comply/*.py` and
`tests/test_gate_script.py` in parallel; check the real `git status` before adding, do not trust this list
once it is stale.

---

## RESULTS of Step 0-bis — first real run, 2026-09-25

Run on macOS 15.7 Intel (x86_64), Blender 4.5.14 LTS, Cycles/CPU, samples 32.
Test suite before the run: 653 passed / 14 skipped / 0 failed (all 14 skips need Postgres).

### Environment constraints found

- **An Intel Mac cannot install `torch`/`whisperx`** — PyPI no longer has `macosx_x86_64` wheels for torch
  (only `macosx_14_0_arm64`). `align_whisperx` therefore CANNOT run on this machine with a real voice;
  `--stub-voice` does not touch it, so Step 0-bis is unaffected. `cryptography` must be pinned `<49`
  for the same reason.
- Homebrew reports Intel macOS as `Tier 3`: `python@3.12`, `ffmpeg`, `x265` no longer have bottles and would build from
  source for hours. Use prebuilt binaries instead (uv for Python, evermeet.cx for ffmpeg).
- **Do not symlink `blender` into `/usr/local/bin`.** Blender locates its resource folder from the path of the
  executable file; through a symlink it cannot find `encodings` and dies with `Fatal Python error:
  init_fs_encoding`. Use a wrapper script `exec .../Blender.app/Contents/MacOS/Blender "$@"`.
- `plan_version` is actually **5**, not 4 as Step 2 says.

### Four observation questions — answered BEFORE fixing

1. **Footsteps?** No. The pose evaluated via depsgraph is identical at frames 1, 8, 150, 282.
2. **Hands change pose?** No, same reason.
3. **Mouth moving?** Cannot answer — the ink outline shell covers the face.
4. **How big?** Measured 268 px/2304 (11.6%), but that is a consequence of the pose bug (legs folded horizontal
   so the figure shrinks). After the fix: **380 px = 16.5%**, matching the 361 px Step 5 predicted.
   **The camera parameters in `config/stage.yaml` do NOT need adjusting.**

### Three bugs found

**Bug 1 — the ink outline shell covers the whole character (FIXED).** 100% of opaque pixels are `rgb(89,89,89)` = exactly the constant
`INK`. `Solidify` produces a closed shell with TWO skins (hull of a box: `v=16 f=12`, double the original box `v=8 f=6`), so
between the camera and the body there are always two shell faces facing opposite ways — whichever side you paint ink on, one face still screens
the body. Control experiment: flipping the polarity of `ink_material` gives a **byte-identical** image; deleting the shell entirely makes the
palette colours show correctly. Fix: `Displace` along normals (a single-skin shell), ink moved to the back face,
`use_backface_culling = False`. After the fix the shell is down to `v=8 f=6`, ink to 7.7% of pixels.

**Bug 2 — the base pose is authoring garbage (FIXED).** `_make_action` writes `pb.rotation_euler` so that
`keyframe_insert` can capture it, then never returns the rig to rest; that value becomes the armature's BASE POSE. An
NLA strip in REPLACE mode only overwrites the channels its action HAS, so the `idle` clip (only 3 fcurves, keys only `root`)
exposes that base pose: the character freezes in a HYBRID pose of `sitting` (thigh −85° → legs stretched out flat,
looking like it hangs 0.49 m above the floor), `talk_b`, `talk_c`, `talk_d` and `surprised`. Fix: zero out
`matrix_basis` of every pose bone after authoring each action.

**Bug 3 — two different FRONT AXES in one rig (NOT FIXED, NEEDS A DECISION).**
`foot_slide_px` = 115.84 (`co-be`) / 142.99 (`soi`), threshold < 2.0 — and **unchanged** after fixing bug 2,
so it does not share its cause.

Measured on Blender 4.5.14 at `facing_deg = 0`, character placed at y = 4.6:

| | measured | |
|---|---|---|
| `co-be_mouth_A` | y = 4.494 | face is on the **front** side |
| `co-be_back` (back accessory anchor) | y = 4.678 | back is on the **rear** side |
| leg swing amplitude | y: 0.494 m; x: ~0 | legs swing in the **Y–Z** plane |
| stance foot (z ≈ 0) | y 4.875 → 4.600 | goes **−Y**, i.e. body goes **+Y** |

The rig's facing direction is **−Y**, but the `walk` clip pushes the body towards **+Y** — opposite to its own facing.
As a result the STANCE foot drifts in the SAME direction as the root instead of the opposite one, sliding exactly 2× the stride per cycle.
Measured 0.448 m over 6/14 stance-phase frames → 1.04 m per loop ≈ 2 × 0.494; times 258 px/m at depth 4.6 (already divided by
`canvas_scale`) = 115.8 px, matching the `measure_stage.py` report exactly.

**The root cause is that `BONES` carries TWO front axes 90° apart, not a single sign error:**

- The Python FK model (`_rotate_xz`, `_leg_rest_vectors`, `_leg_toe_x`, `walk_stride_m`) computes stride
  in the **X–Z** plane, and the comment at the leg declaration line of `BONES` says "toes point to +x (rig
  faces right convention)". The front axis here is **+X**.
- The mouth is at negative y and the `back` anchor at positive y (see the comments on `PARTS`/`BONES`), `plan.py` maps
  `facing_deg` on exactly that assumption, and `mouth.py` locking `facing_deg` to 90/270 does too. The front axis
  here is **−Y**.
- The leg bones in Blender rotate about the local X axis, and local X coincides with world X, so the legs **really do
  swing in the Y–Z plane** — i.e. they follow the second group, not the FK model.

`walk_stride_m` still comes out right thanks to symmetry (same angle, same leg length gives the same amplitude
whichever plane it swings in) — measured 0.494 m/step, matching. But the FOOT TOES point sideways relative to the
walking direction, visible in the rendered frame.

**TRIED AND REMOVED — do not do it again: flipping the sign of `thigh` (and `arm_r`/`arm_l`) in `_walk_leg_schedule`.**
In Blender it works: `foot_slide_px` 115.84 → **24.15** and 142.99 → **30.63**, down ~4.8× for both
characters. But it turns `tests/test_stage_figure.py::test_foot_does_not_slide_in_stance` RED at
**244.97 px** — that test simulates `foot_slide_px` itself with pure Python FK in the X–Z plane and is
**self-consistent with the OLD sign**. In other words: the old sign is right for the Python model, the new sign for Blender,
and neither sign is right for both. Flipping the sign in one place just moves the error from one layer to the other.

**Fixing it properly is a DECISION:** choose ONE front axis and make everything follow it — the toe direction of `foot_*`
in `BONES`, the plane of `_rotate_xz`/`_leg_toe_x`, the `facing_deg` mapping in `plan.py`, and `mouth.py`.
The choice most consistent with the rest of the system is **−Y** (because the face, `facing_deg` and `mouth.py` all
already follow it, and the legs in Blender already swing in that plane) — in that case the work is to rotate the
`foot_*` toes to −y and move the FK model to the Y–Z plane, not to flip the angle sign. Per rule 7 in
`CLAUDE.md`, record it in `docs/DECISIONS.md` BEFORE fixing — `D-039` currently mentions the "rig faces right"
convention, so this decision must state clearly whether it replaces or narrows that convention.

**The residue after flipping the sign (~0.094 m) is also unsolved**, recorded so nobody hunts blind: forcing every
keyframe of the action to LINEAR interpolation in `_make_action` (by default `keyframe_insert` produces BEZIER —
the `walk` action was measured with 120/120 BEZIER keyframes, while the root path set by `key_path` is
LINEAR) gives a CONTRADICTORY result: `soi` 30.63 → 5.53 but `co-be` 24.15 → **52.66**. The only difference
between the two cases: `co-be` runs 1.4349 cycles so it CROSSES the NLA strip's repeat boundary, `soi` only 0.7999
cycles so it does not. The suspect is therefore the LOOP SEAM of the strip rather than interpolation — an
UNVERIFIED hypothesis.

RULED OUT by measurement, do not hunt again: `walk_cycles` is modulated exactly right (1.419 m / 0.98897 =
1.4348 = exactly the `cycles` value in the plan); `key_path` sets LINEAR interpolation so root speed is even; the
real stride amplitude measured 0.494 m/step, matching `walk_stride_m`; `facing_deg` is NOT off — it matches the
direction of travel for both characters (`co-be` goes +X with `facing_deg = 90`, `soi` goes −X with 270).

### The three §6.4 numbers (scene 02, after fixing bugs 1 and 2; bug 3 not fixed)

| character | `foot_slide_px` (< 2.0) | `stride_ratio` (≥ 0.35) | `wrist_std_ratio` (≥ 0.04) |
|---|---|---|---|
| `co-be` | **115,84** ✗ | 0,4491 ✓ | 0,0715 ✓ |
| `soi`   | **142,99** ✗ | 0,4852 ✓ | 0,0657 ✓ |

Stride and wrist amplitude PASS — the `walk` clip and the `talk_*` clips work correctly. Only `foot_slide_px`
fails, and the cause is bug 3 above.

### Verdict

**The flat-shaded 3D character CAN sit in the background painting.** After fixing bugs 1 and 2, the rendered frame is a
flat-coloured human figure in the correct palette, with a thin ink line around the edge, standing upright, feet touching the floor exactly (bottom at row
1520, floor by pinhole geometry at row 1512), the wicker basket in the right hand, 16.5% of frame height. Limbs read clearly.
Both blocking bugs were ONE-PLACE bugs — one material and one bone-keying convention — not faults in the
approach.
