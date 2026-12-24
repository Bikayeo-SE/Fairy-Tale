# 09 — Rendering HTML to video: seek2mp4 and similar libraries

**Status:** option A (EEVEE) has been done, see D-067. The HTML part is still research, with no code; once decided,
record it in `DECISIONS.md` first. Surveyed and measured on 2026-12-22.

## Conclusions

1. **Do not adopt seek2mp4 as the main builder.** It does not replace any step that is currently slow.
2. **Do borrow its contract**: an HTML page declares `window.seek(t)` as a pure function of `t`. Use it for things
   the pipeline does not have yet: tale title cards, end cards, falling leaf, rain, firefly effects.
3. **Capture frames with Playwright first** (already in `requirements.txt`). A page written to this contract
   runs on seek2mp4 without changes, so swapping the capturer later is cheap.
4. **The really slow spot is Blender Cycles, and the cheapest cure is EEVEE**, not an HTML library:
   about 5 times faster on the dev machine, changing only one config key.

## What seek2mp4 is

[TongDucThanhNam/seek2mp4](https://github.com/TongDucThanhNam/seek2mp4), Apache-2.0, Node ≥ 22.12,
with Electron 45. It opens an HTML page, calls `seek(t)` for each frame, and exports H.264 MP4.

| Point | Reality | Effect on us |
|---|---|---|
| Speed | The fastest path exists only on Windows + NVIDIA GPU; on Linux CPU it is 1.8–3.4× faster than Playwright (author's own measurement) | Neither our dev machine nor server takes the fastest path |
| macOS Intel | The documentation says untested | Exactly the current dev machine type |
| Transparent background | Not available, only proposed ([PR 2](https://github.com/TongDucThanhNam/seek2mp4/pull/2)) | Cannot make overlays on top of scenes |
| Audio | Only copies audio from `<video>` in the page | No problem, audio is still assembled by ffmpeg |
| Repeatability | Same machine gives the same bytes for light pages and WebGL | Fits how we cache |
| Security | Runs pages WITHOUT a sandbox | Pages must be written by people, see "Constraints" |
| Maturity | Repo created 2026-12-11, nearly a one-person project, 10 releases in 4 days | Must pin the version if used |

## Compared with other libraries

| Library | License | Transparent background | Remarks |
|---|---|---|---|
| **Playwright + ffmpeg** (self-written) | Apache-2.0 | ✅ PNG | Already a dependency; slowest but enough for clips of a few seconds |
| **[HyperFrames](https://github.com/heygen-com/hyperframes)** | Apache-2.0 | ✅ PNG, WebM, ProRes | The top candidate if a whole framework is needed. Has a Docker mode. New releases almost daily; has telemetry, turned off with `DO_NOT_TRACK` |
| seek2mp4 | Apache-2.0 | ❌ | Suits many opaque clips, especially on NVIDIA machines |
| [Remotion](https://github.com/remotion-dev/remotion) | Custom, large organizations must pay | ✅ | Requires writing React; see also `07-MOTION.md` |
| [Motion Canvas](https://github.com/motion-canvas/motion-canvas), [Revideo](https://github.com/midrender/revideo) | MIT | not checked | Latest code push was July 2026 |
| [html-to-video](https://github.com/wx4766/html-to-video) | MIT | ✅ | Same approach as a self-written Playwright one; worth reading for reference |

## Measurements on the dev machine

Intel i7-9750H, Radeon Pro 5300M, Intel UHD 630. Frame 1296×2304, transparent background.
The three Blender rows use the real `scene_plan.json` of `bacC` scene 2.

| Drawing method | Seconds/frame (median) | 1076 frames (extrapolated) |
|---|---|---|
| Blender Cycles CPU, 32 samples (default before D-067) | 3.12 | ~56 minutes |
| **Blender EEVEE, default 64 samples** | **0.59–0.64** | **~11 minutes** |
| Blender Cycles GPU | does not run, see the bug below | — |
| WebGL in Chromium, PNG via Playwright | 0.20 | ~4 minutes |

Limits of the measurement:

- Each run was cut off after 17–110 seconds; no whole scene has been built.
- The WebGL row is a sphere of 180 thousand triangles, not a real scene, so it only shows the capture cost.
- Two EEVEE runs gave 15/15 first frames identical pixel for pixel, including a few still-empty frames.
- EEVEE and Cycles match on 21 frames of three scenes: inside color areas 0%, at edges 0.02–0.03% of pixels differ by more than 24/255.

**Bug found (fixed in D-067):** `device: GPU` kills `build_scene.py` on macOS. `enable_gpu` tries assigning `OPTIX`, but
Blender on Mac only has `NONE` and `METAL`, so it throws `TypeError` instead of probing further. Worse, Blender still exits
with code 0. `render_scene` still catches it by checking for the `BUILD_SCENE_OK` line.

The stage3d spec records that the dev machine only has an Intel HD 630. In fact it also has a Radeon, so the reason for skipping
EEVEE on the dev machine no longer holds. A Linux server without a GPU still has to use Cycles CPU.

## The options

### A. EEVEE for stage3d — DONE (D-067)

`engine: BLENDER_EEVEE_NEXT` in `config/stage.yaml`; machines without a GPU set it back to `CYCLES`.

### B. An HTML layer for cards and effects — worth doing if these are needed

```
templates/html/<name>.html + JSON data
        → capturer (Playwright; later possibly HyperFrames or seek2mp4)
        ├─ transparent PNG → add a Layer in animate/compose.py          (effects, overlays)
        └─ opaque MP4      → splice into the scene_videos list          (tale title card, end card)
```

Both plug-in points exist: `compose.Layer` takes a PNG sequence, `assemble(..., scene_videos=True)` takes an MP4
per scene. Effects are easier because they do not change durations. A card must appear in `Timeline`, because `assemble`
requires the number of videos to equal the number of scenes and total picture to match total audio.

Do an effect first, about 1–2 days: a capture module, a falling-leaves page, caching by hash of the page and
data, a test that two captures give the same hash. A 5-second clip is 125 frames, about half a minute to capture.

### C. three.js instead of Blender — not advisable

About 3 times faster than EEVEE by the numbers above, but more than 3,000 lines in `stage/blender/` would have to be rewritten:
foot pinning, lip-sync, armatures for loose blocks, plus the calibrated measurement thresholds. Revisit if EEVEE is still too
slow, or the server has a GPU that Blender cannot use.

### D. Move the whole assembly step to HTML — not advisable

ffmpeg is doing camera, xfade, subtitles and loudnorm well. Moving them would break the "assemble with one
`filter_complex`" rule for no gain.

## Constraints if doing B

- **Pages are written by people and live in the repo.** Do not render LLM-generated HTML or external URLs. The capturer blocks the network.
- **Text taken from the script is data** (rule 4): pass it as JSON, assign it via `textContent`, do not use `innerHTML`.
- **Text shown on screen must go through G0**, per language (rule 5). Cards and effects must be inside the frames that
  G1 scores; G1 currently only takes the middle frame of a scene and only scores the first language, so effects that exist only at
  the start of a scene and the second language's text cards would slip through. G1 must be extended before doing text cards.
- **Exactly `render.fps`** (25), no frame doubling.
- **Load the Be Vietnam Pro font from a file in the repo**, wait for `document.fonts.ready` before capturing.
- **No `Date.now()`, no `Math.random()`** in pages; randomness comes from a seed.
- **Pin the Chromium version**, because changing versions can change pixels at line edges.
