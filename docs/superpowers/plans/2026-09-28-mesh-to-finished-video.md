# From CC0 mesh to a finished video — work brief for running as a loop

Read `CLAUDE.md` first. Then read this whole file once BEFORE editing the first line.

This is the brief for an agent running a **self-paced loop**: each round does one small job, measures,
reports, commits if green, then moves to the next. There is no deadline; there are clear **stop conditions** in §7.

## 1. Goal, precise definition

"The system is ready to produce a finished video" is split into **three tiers**. Only tiers A and B are within
the scope of this loop. Tier C needs a person to decide because it costs money and hits machine limits.

**Tier A — stub video on the CC0 mesh path.** One command, no API calls, produces a complete `.mp4` in which
the character is a real CC0 mesh:

```bash
python scripts/render_one.py examples/stage3d-mesh.json --stage3d --lang vi --format vertical \
    --stub-images --stub-voice --skip-gates --out out/renders/stage3d-mesh/ep.mp4 \
    --work-dir out/renders/stage3d-mesh/work
```

Passes when: the command exits 0, `ep.mp4` probes at the right timeline duration, **and** the four observation questions in §5 are answered
with extracted images, not by inference from the code.

**Tier B — a whole three-scene episode, several characters.** Like tier A but on a three-scene script with at least two
characters of different archetypes, and `measure_stage.py` meets all three §6.4 thresholds in a scene with a character who walks while
talking.

**Tier C — a PUBLISHABLE video.** Outside the loop's scope. Needs: `GOOGLE_APPLICATION_CREDENTIALS` (not yet
in `.env`), the Rhubarb binary (`RHUBARB_BIN` is empty), real Gemini background images (costs money), and G0/G1
running against the real API. Plus one hard block of the machine: `torch`/`whisperx` **cannot be installed on an Intel Mac**
so `align_whisperx` does not run here (see the environment section at the end of
`2026-09-24-stage3d-gpu-checklist.md`). When you hit tier C, **STOP and ask the user**, do not buy/download on your own.

## 2. Current state — facts, not assumptions

`main` = `103e697`. Test suite **733 passed / 14 skipped**. `ruff check storyforge/` clean.
`PLAN_VERSION = 8`.

The CC0 mesh path has passed Steps 0–4 of `2026-09-24-stage3d-gpu-checklist.md`:

- `assets/cast/base/child_girl.glb` = Kenney "Mini Characters" `character-female-a`, **true CC0 1.0**.
  Source/sha256/required texture recorded in `assets/cast/base/LICENSES.md`. The asset does NOT go into git.
  **Quaternius has been ruled out** — since 28/08/2026 their site-wide licence is QAL v1.0, no longer CC0.
- The real rig has only **7 bones**; `foot_*`/`hand_*` are GENERATED in `refine_bones`, placed at a point measured from
  the skin weights (`at: min_z`). See `storyforge/stage/blender/rig_refine.py`.
- Materials are split by **texture atlas column** (the mesh has only one material, `colormap`). See `atlas.py`.
- `stride_m = 0.6976` m, MEASURED (`python scripts/measure_stride.py child_girl`), cross-check off by
  4.9% from `WALK_SPEED_MPS`.
- Talking gestures `talk_a`..`talk_d` are BUILT with keyframes (the CC0 pack has no talking animation).

`examples/stage3d-mesh.json` already exists but is **not committed** — one scene, one character `co-be`
`archetype: child_girl`, three long lines. Use it as the quick test case.

## 3. FIRST JOB — a bug that IS SITTING ON `main`

`build_talk_actions` (in `build_scene.py`, commit `103e697`) keys every non-gesture bone to
**identity**. On the puppet rig identity is the correct rest pose so nobody noticed. On the CC0 mesh
**identity is an A-pose with both arms held out** — measured:

```
REST (identity)   arm-left   0°       arm-right   0°
IDLE first frame  arm-left  −45° Z    arm-right  +45° Z    ← idle itself is what lowers the arms
```

So every time a talking gesture plays, the character snaps back to the A-pose. This is exactly **"NLA blend dissolves to T-pose"**, which the
handover checklist already listed as the "frame looks plausible but is wrong" class of bug. Observed directly
on the frame at t=1.56 s of the `stage3d-mesh` render: both arms held out during `talk_c` — while
`talk_c` only rotates the LEFT arm.

The "FULL pose" constraint of D-044 **still holds**, do not drop it: every bone must be keyed. What is wrong is keying to
*identity*.

**Decided fix:** take the `idle` pose as the BASE instead of identity, then COMPOSE the gesture angle on top of it
(`idle_quat @ gesture_quat`). "−38°" then means "38° from where the arm naturally hangs" — the right meaning
for a gesture, and independent of each rig's axis convention. **Change only the glTF path**; the puppet path
(`figure_builder`) must stay as it is.

A second problem, found at the same time, **with no decided fix yet**: the angles in `figure.TALK_GESTURES`
are about the **X** axis, while this rig's arms lower/raise about the **Z** axis. Composing onto idle fixes the base pose but does
NOT by itself fix the swing direction. After fixing the base, render and then LOOK; if the swing direction still does not
read as talking, that is an art decision — tell the user, with pictures, do not choose new angles yourself and then
silently overwrite a constant that `measure.WRIST_CALIB` (D-047) depends on.

## 4. Fast loop — READ BEFORE RENDERING

Rendering the mesh at `vertical` costs **21 s/frame** (measured), i.e. a 17 s scene = 418 frames ≈ **2.4 hours**.
5× slower than the puppet path because the mesh has more geometry, plus the doubled outline shell and 6 material slots.

**Do not use `render_one.py` to check a pose.** Fast check loop: build a small plan in Python
(`ScenePlan3D` with `output` around 256–384, `samples` 8, `duration_s` 2–3 s) then call
`build_scene.py` directly. A full example is in Step 2 of `2026-09-24-stage3d-gpu-checklist.md` — remember to use
**keyword arguments for every field**, the reason is given there.

Only run `render_one.py` once you trust the pose is right, and run it in the BACKGROUND.

`KEEP_PUPPETS=1` keeps `stage/*/frames` (transparent PNGs, native resolution) — much better evidence than
assembled frames. By default the pipeline deletes them.

## 5. Four questions to answer with IMAGES, on every real render

Must not be replaced by "tests are green" or "BUILD_SCENE_OK". A green test suite tells nobody what the video
looks like — that is why the project's four previous render rounds let bugs through.

1. Does the character **take steps**, or slide sideways?
2. Do the hands **change pose** between lines, and does the swing direction read as talking?
3. Does the mouth **move**?
4. **How big** is the character in the frame?

## 6. Jobs in order, with pass conditions

| # | Job | Passes when |
|---|---|---|
| 1 | Fix the A-pose bug of §3 (compose onto `idle`) | a fast render shows the arms in a natural hanging pose outside gestures; `wrist_std_ratio` still ≥ 0.015 |
| 2 | Commit job 1 + `examples/stage3d-mesh.json` | tests green, `ruff` clean |
| 3 | Render tier A, answer the four §5 questions | extracted images exist, `ep.mp4` probes at the right duration |
| 4 | Declare `archetype` for `tests/fixtures/gems-script.json` | `build_scene_plan` does not blow up; for `soi` see the note below |
| 5 | Tier B: three scenes, ≥ 2 archetypes | `measure_stage.py` meets all three thresholds in a walking-while-talking scene |
| 6 | Update `2026-09-24-stage3d-gpu-checklist.md` Steps 5–6 to match reality | checklist matches the code |

**Job 4 has a hard asset block:** `soi` needs `archetype: wolf`, while Kenney Mini Characters only has
humans. Kenney has `Animated Animals`/`Cube Pets` (CC0) but **nobody has checked whether they have `walk`+`idle`
and what their rigs look like**. Do not download a new mesh and record the licence on your own — follow the proper process: check the licence
on the pack page AND the site-wide licence page (Quaternius is the lesson), tell the user the file name +
size + licence, and only then download. Or temporarily give `soi` a human archetype and state clearly that it is debt.

## 7. Rules of the loop

- **One round = one job.** When done, measure, report, commit if green. Do not put two jobs in one commit.
- **Do not commit directly to `main`.** Create a branch, commit, fast-forward merge, push, delete the branch —
  this repo's `main` history is perfectly linear, there is not a single merge commit.
- **If you change `PLAN_VERSION`, wait for the test suite to be green before committing.** All old plans will be blocked by
  `from_json`.
- **Significant work comes with a `D-0xx` entry in `docs/DECISIONS.md`** in the D-045…D-048 format (with a section
  *Reconsider if*). That is this repo's convention.
- **Separate the decision part into a PURE module and lock it with tests.** `storyforge/stage/blender/` cannot
  import `storyforge`, so the existing pattern is: pure logic in sibling modules (`stance.py`,
  `pinning.py`, `limb.py`, `rig_refine.py`, `atlas.py`), the `bpy` part in `build_scene.py`. Silent bugs
  always hide in the decision part.
- **STOP and ask the user** when: you need to download assets/binaries from an external source; you need API keys or money; you need to change
  a §6.4 acceptance criterion; you need to change a constant that `WRIST_CALIB` depends on; or you meet an art
  decision (arm swing direction, character proportions). `docs/08-SETUP-KEYS.md` section 11 says outright: Claude
  does not download or run binaries from external sources.
- **Report accurately first, do not patch repeatedly until the red is gone.** A failure on the first run is valuable
  information — it shows where the static reasoning was wrong. For visual bugs, find the mechanism in
  `build_scene.py`/`figure_builder.py` and EXPLAIN it before fixing.
- **Stop the loop** when tiers A and B pass, or when all remaining work falls under "STOP and ask the user".

## 8. Known pitfalls — time was lost to them, do not lose it again

- **Stale comments are the worst debt.** Last round, comments still saying bones are generated "at the
  tail of the limb bone" had to be fixed three times after the rule had changed. When you change a mechanism, `grep` all of `storyforge/`, `config/`,
  `tests/` for old descriptions.
- **JSON has no numeric keys.** A plan going through `json.dumps` turns `{5: ...}` into `{"5": ...}`, and
  `build_scene.py` reads the plan with its OWN `json.loads`, not via `plan.from_json`. One round was lost
  because the `atlas_columns` lookup matched no column while the path still "succeeded". Normalise keys inside the
  pure module itself, do not trust the caller.
- **`bpy.data.objects.remove()` invalidates every remaining Python reference.** Reading `.name` afterwards raises
  `ReferenceError: StructRNA of type Object has been removed`. Split the keep/delete lists BEFORE deleting.
- **CC0 mesh files may carry junk.** `child_girl.glb` has an `Icosphere` with `parent=None` spanning
  z ∈ [−1, +1] that makes the height measurement read 2.0 m instead of 0.7755 m → the character is scaled wrong by 2.6×, while the scale factor
  0.6 is still within the "healthy" range. `rig_refine.stray_objects` takes care of removing it; read the warning it prints.
- **glTF mesh bones are in QUATERNION mode.** `figure_builder._make_action` forces `rotation_mode = "XYZ"`
  — safe with an armature it built itself, but it makes every `rotation_quaternion` fcurve of `walk`/`idle`
  stop driving rotation, i.e. the character freezes without any error appearing.
- **`pgrep -f "pytest tests/"` also matches the command line of the waiting loop itself.** A loop
  `while pgrep -f "pytest tests/"; do sleep; done` waits for itself forever, and reports "tests are
  running" long after pytest has finished. Use the exit code of the background process, or a `ps` filtered to the actual
  Python process.
- **`stride_m` must be derived from the clip geometry.** And with an IN-PLACE clip both `pinning.root_positions` (picks
  the stance foot by "the lower foot" — wrong when there is a phase with both feet off the floor) and `stance.contact_stints` (2
  cm tolerance, wrong for a clip that lifts the feet high) measure close to 0. Use `stance.stride_and_step`, and always run
  the cross-check against `WALK_SPEED_MPS`.
- **The test suite takes 12–40 minutes** depending on machine load; most of it is e2e tests calling real `ffmpeg`, so
  the parent pytest process shows 0% CPU while the child is running. 0% CPU in the parent does NOT mean it is hung.
