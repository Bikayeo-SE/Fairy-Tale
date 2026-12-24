# Design: the `gems-cutout` style, cut-out animation and multi-voice dubbing

Date: 2026-09-21. Status: approved through brainstorming, awaiting an implementation plan.

## 1. Goal

The system renders **one complete story** (not split into parts) in a 2D cut-out animation
style like "Gem Mountain" (flat thin-outlined characters on brush-textured gouache backgrounds),
with:

- a narrator with **one fixed voice** from start to end;
- character dialogue with **its own voices**, chosen by gender, age, personality;
- characters with **simple cut-out motion** (enter/leave the frame, bounce while talking, lean,
  breathe) and **lip-sync** while talking; multi-layer camera (push/pull/pan + depth parallax);
- still passing G0/G1/G2, still deterministic, still `ffmpeg` via `subprocess`.

The old style `textbook-2color` **stays as is and is selectable per story**.

### Out of scope

Splitting videos by length; Gemini-TTS; nested joints; walking, gestures, facial
expressions; AI video for side effects.

### Source of inspiration (for human readers only)

The episode *Птичья нога* of the series *Гора самоцветов* (Pilot studio). Do **not** put the studio,
series or director names in prompts; do not use frames of the video as reference images — see
section 6.

## 2. Script format (step 01)

```json
{
  "story_id": "co-be-quang-khan-do-01",
  "style_key": "gems-cutout",
  "palette_key": "warm-ochre",
  "target_age_tier": "younger",
  "characters": {
    "red":  {"name_vi": "Cô bé", "name_en": "Little Red", "gender": "female", "age": "child",
             "personality": ["cheerful", "curious"], "look": "girl in a red headscarf, brown dress, wicker basket"},
    "wolf": {"name_vi": "Sói", "name_en": "Wolf", "gender": "male", "age": "adult",
             "personality": ["sly", "menacing"], "look": "…"}
  },
  "scenes": [{
    "idx": 3,
    "background": "forest path, big tree trunks, early sunlight",
    "chars": [
      {"id": "red",  "pose": "standing", "pos": "left",  "depth": "mid"},
      {"id": "wolf", "pose": "leaning",  "pos": "right", "depth": "near", "motion": "enter_right"}
    ],
    "camera": "push_in",
    "lines": [
      {"speaker": "narrator", "vi": "Sói cất tiếng hỏi:", "en": "The wolf asked:"},
      {"speaker": "wolf", "vi": "Cháu đi đâu đấy?", "en": "Where are you going?", "emotion": "sly"}
    ]
  }]
}
```

Vocabulary (declared in `config/animate.yaml`, checked by the validator):

| Field | Values |
|---|---|
| `gender` | `female`, `male` |
| `age` | `child`, `young`, `adult`, `elder` |
| `personality` | `cheerful`, `curious`, `calm`, `energetic`, `sly`, `menacing`, `gentle`, `grumpy` |
| `emotion` (per line) | `neutral`, `sly`, `scared`, `angry`, `happy`, `sad` |
| `pose` | `standing`, `walking`, `sitting`, `pointing`, `surprised`, `leaning`, `lying` |
| `pos` / `depth` | `left`, `center`, `right` / `near`, `mid`, `far` |
| `motion` | `idle`, `bob`, `enter_left`, `enter_right`, `exit_left`, `exit_right`, `lean`, `shake`, `hop` |
| `camera` | `hold`, `push_in`, `pull_out`, `pan_left`, `pan_right` |

Rules:

- **Backward compatibility.** A scene with only `vi`/`en` → `lines = [{"speaker": "narrator", …}]`.
  `characters` as a list of strings remains valid for `textbook-2color`; a character without
  `gender/age` **must not** be a `speaker` (the validator reports it).
- `image_prompt` is used by `textbook-2color`; `gems-cutout` requires `background` and
  `chars[].pose`.
- Every `speaker`, `chars[].id` must be in `characters`.
- A script may set `voice: {vi: {name, rate}, en: {…}}` on a character to bypass casting.
- A character may set `facing: "left"|"right"` in `chars[]`; the default faces the frame centre.

**The unit downstream is still the sentence.** Each line is split into sentences with `split_sentences`; `SentenceClip`
gains `speaker`, `line_idx`. The timeline adds a `between_lines` silence when the speaker changes.
Subtitles, scene cuts and lip-sync all read from the timeline.

**Text for G0.** `Scene.text(lang)` returns a labelled form, one text line per line:

```
[narrator] Sói cất tiếng hỏi:
[wolf] Cháu đi đâu đấy?
```

The rewriter rewrites the whole scene in this form; `tagged_text_to_lines` splits it back. A missing label,
an unknown label, or a changed line count without labels → that rewrite round **fails** (fail closed).

## 3. Voice casting (step 04)

`config/voice.yaml`:

```yaml
narrator:                      # fixed, not part of the pool
  vi: {name: vi-VN-Chirp3-HD-Aoede, rate: 1.0}
  en: {name: en-US-Chirp3-HD-Aoede, rate: 1.0}
cast_pool:
  vi:
    - {name: vi-VN-Chirp3-HD-Leda,   gender: female, timbre: light}
    - {name: vi-VN-Chirp3-HD-Kore,   gender: female, timbre: neutral}
    - {name: vi-VN-Chirp3-HD-Puck,   gender: male,   timbre: light}
    - {name: vi-VN-Chirp3-HD-Charon, gender: male,   timbre: deep}
    # add more after listening; the list of vi-VN/en-US Chirp 3 voices comes from the voices.list API
  en: [...]
casting:
  age:
    child: {timbre: light,   rate: +0.08}
    young: {timbre: neutral, rate: 0}
    adult: {timbre: neutral, rate: 0}
    elder: {timbre: deep,    rate: -0.10}
  personality:
    energetic: {rate: +0.05}
    calm:      {rate: -0.05}
    menacing:  {timbre: deep, rate: -0.05}
    sly:       {rate: -0.03}
    cheerful:  {rate: +0.03}
    grumpy:    {timbre: deep, rate: -0.03}
    gentle:    {rate: -0.02}
    curious:   {rate: +0.02}
  emotion:                       # per line, only changes rate
    sly: -0.03
    scared: +0.06
    angry: +0.04
    happy: +0.03
    sad: -0.05
    neutral: 0
  rate_clamp: [0.8, 1.2]
  reuse_rate_offset: 0.05        # when the pool runs out, a reused voice shifts rate to stay distinct
pauses:
  between_sentences: 0.35
  between_lines: 0.45            # speaker change
  between_scenes: 0.8
  lead_in: 0.5
  tail: 1.0
```

`produce/casting.py` — deterministic algorithm:

1. Order characters by first appearance in the script (only characters with dialogue).
2. For each character: filter the pool by `gender` (hard). Score the timbre: matching the preference of
   `age` +2, matching the preference of one `personality` +1. Pick the highest-scoring **unused** one;
   ties go by pool order. Pool exhausted → reuse the highest-scoring voice, adding
   `reuse_rate_offset` with alternating sign.
3. `rate = clamp(1.0 + age.rate + Σ personality.rate)`. At synthesis time, each line also adds
   `emotion` and is clamped again.
4. An explicit `voice` in the script beats the algorithm.

Result: `assets/voice/<slug>/cast.json` (shared by every episode of the story; if it exists, do
**not** recast, new characters are appended) and `render_log.cast`.

`synthesize_sentences` takes `(text, voice_name, rate)` per sentence; the cache key includes
`voice_name`, `rate`, text. Limiter, the 5000-byte limit, tenacity unchanged.

## 4. Image assets (steps 02/03)

> **Superseded by** `2026-09-22-rig-cutout-animation-design.md` (single-image rig, Python renderer, ground anchoring).

| Asset | Generated when | Path | Notes |
|---|---|---|---|
| Character sheet | each character, once per `<slug>` | `assets/chars/<slug>/<char>/sheet_*.png` | Pro Image, gems-cutout style |
| Scene background | each scene × each format | `assets/scenes/<story>/<fmt>/bg_<idx>.png` | no characters, no text |
| Pose | each `(char, pose)`, reused across scenes and episodes | `assets/chars/<slug>/<char>/<pose>.png` (RGBA) + `<pose>.json` | facing **right**, mouth closed, generated on magenta `#FF00FF` |
| Mouth set | each character | `assets/chars/<slug>/<char>/mouth_<A..F>.png` | a 2×3 grid generated once, cut into sprites |

**Colour key** (`animate/keying.py`): HSV threshold around magenta → alpha; erode 1 px, feather
1 px. Magenta is banned from every palette. Checked right after keying: alpha covers 15–70 % of the frame; bbox
does not touch the edges; every mouth cell has strokes. Failing → regenerate (D-020).

**Mouth anchor**: one Gemini vision call per pose returns
`{"mouth_center": [x, y], "mouth_width": w}` normalised 0–1, saved in `<pose>.json`.
The mouth sprite is scaled by `mouth_width`.

**Facing**: when placed on the right of the frame, `hflip` both the pose and the mouth (anchor x → 1 − x).

**Escalation ladder when blocked**: the existing mechanism (3 attempts, increasingly abstract prompts, then the human
queue) applies to all four kinds.

**Style prompt** (`config/style.yaml` → `styles.gems-cutout`): described by technical
traits — 2D cut-out animation, characters as flat colour shapes with thin dark outlines, simple round
faces; gouache painted backgrounds with clear brush texture; earth palette per `palette_key`; no text.
Separate suffixes for backgrounds ("no characters, no creatures") and for poses ("perfectly flat magenta
background, full body, no shadow cast on the background").

**Palette** (`config/style.yaml`): `warm-ochre`, `teal-dusk`, `olive-moss`, `plum-night`,
`slate-blue`, `rust-clay` — each with 5–6 colour codes; the variation rule reads `palette_key`.

**Cost per story** (3 characters, 15 scenes, 2 formats): 30 backgrounds + ~9 poses + 3 mouth grids ≈
42 flash images (currently 30); poses and mouths are reused in later episodes.

## 5. Animation and compositing (`storyforge/animate/`, step 06)

> **Superseded by** `2026-09-22-rig-cutout-animation-design.md` (single-image rig, Python renderer, ground anchoring).

| Module | Role |
|---|---|
| `layout.py` | `(pos, depth, format)` → `x, y, scale` on the world canvas = frame × 1.2. `near` is big and low, `far` small and high. Parallax factor: near 1.2 · mid 1.0 · far 0.8. |
| `presets.py` | preset → ffmpeg expression over `t` (seconds within the scene). Characters: `idle` (`y + 3*sin(2*PI*t/3)`), `bob` (bounce within the speaking window, window taken from the timeline), `enter_*`/`exit_*` (ease-out 0.8 s), `lean` (`rotate` ±4°), `shake` (first 0.5 s of the line), `hop`. Camera: `hold`, `push_in`, `pull_out`, `pan_left`, `pan_right` via `perspective` (D-028). |
| `lipsync.py` | Wraps Rhubarb (`--recognizer phonetic`) over the WAV of **each dialogue sentence**; not run for the narrator. Cues `(start, end, viseme)` shifted by `Cue.start_s`. No binary (`RHUBARB_BIN` or PATH) → closed-mouth stub + warning. `X` = closed mouth = no overlay. |
| `compose.py` | Builds the `filter_complex` for **one scene**: `color` canvas → `overlay` background → `overlay` each character (prescaled with Pillow to target size) → `overlay` mouth sprite `enable='between(t,s,e)+…'`, position = character expression + anchor → camera `perspective` → `format=yuv420p`. Written via `-filter_complex_script`. Outputs `out/renders/<slug>/<chapter>/scenes/<lang>-<fmt>-<idx>.mp4`, no audio, x264 crf 18, fps from config. (see D-035: half-open window `gte*lt`, flags per ffmpeg version, scene videos in `work/`) |

Defaults when the script sets no `motion`: the speaking character `bob`, the others `idle`.
No `camera` set: alternate `push_in`/`pull_out` like the current Ken Burns.

Parallelism: `ThreadPoolExecutor(max_workers=animate.workers, default cpu//2)` runs ffmpeg
per scene.

`assemble.py` keeps the final-assembly role; with `gems-cutout` its input is scene videos instead of images:
`concat` + xfade + voice + ducked music + `.ass` + two-pass loudnorm in **one**
`filter_complex`. Subtitles come from the approved text; dialogue lines are prefixed `– `. The
`textbook-2color` path (images + Ken Burns) is unchanged, chosen by `style_key`.

A pose change between scenes is not interpolated — the scene cut hides the transition.

`config/animate.yaml`: `fps`, `canvas_scale`, `workers`, `rhubarb_bin`, parameters for each
preset (amplitude, ease time), the `layout` table (slot coordinates per format), the vocabulary of section 2.

**DECISIONS D-033**: "a single `filter_complex`" now applies to *each scene* and to *the final assembly step*.
Reason: parallelise by scene; limit filter length when there are hundreds of mouth cues; re-render
one broken scene without rebuilding the whole video.

## 6. Compliance

The seven rules stay as they are. The change is in *what gets checked*:

- **G0**: text labelled by speaker (section 2). The rubric prompt adds: *a character's dialogue
  is an event being told — a villain uttering a threat is still a threatening scene; grade the scene, not
  the speaker.* The rewriter returns labelled text; labels that don't match → that round fails. Each
  language is screened separately as before.
- **G1** for `gems-cutout`, two tiers:
  - *Assets (no model)*: background has texture (local standard deviation ≥ threshold), no
    text; poses: alpha 15–70 %, bbox not touching the edges, colour count after quantisation ≤ N; mouths:
    all 6 cells have strokes. Failing → regenerate per D-020, then the human queue.
  - *Composited frame (existing rubric)*: runs on **the first frame of each scene after compositing** (see D-035:
    in practice the middle frame is graded, reference description = background + characters) — what
    the viewer sees. `ruleset_version`, `model_version` recorded in `screenings` as before.
- **Variation**: `same_spot_color_max_streak` for `textbook-2color`;
  `same_palette_max_streak` for `gems-cutout`, reading `stories.palette_key` (a migration adds the
  column, nullable). Both styles share one channel sequence.
- **Copyright**: `05-ART-DIRECTION` gets a gems-cutout section; `06-COPYRIGHT` adds Rhubarb
  (MIT). Prompts describe technique only; no reference images from the sample video.
- **Platform labels**, **watcher**: unchanged.

## 7. Testing, stubs, roadmap

**Stubs** (no keys, no binaries): images — Pillow draws a textured-noise background + characters as colour
blobs on magenta + a 6-cell mouth grid; vision — returns the centre of the upper part of the blob; Rhubarb —
cues alternating A/B/C every 0.15 s within the dialogue sentence window.

**Unit tests**: parser (`lines` normalisation, backward compatibility, vocabulary validator, speaker
without a profile → error); casting (deterministic, hard gender, no duplicates while the pool lasts,
`cast.json` stable across two episodes, override); keying on synthetic images; layout inside
the canvas; presets generate syntactically valid expressions; parsing Rhubarb cues from a fixture; timeline has
`between_lines`; G1 asset tier (flat background fails, character touching the edge fails); ruleset
`same_palette_max_streak`; `tagged_text_to_lines` (missing label → error).

**e2e tests** (`requires ffmpeg`): a 3 s scene on a small canvas, 2 characters + mouths → mp4 with correct
duration/fps; 3-scene stub story → mp4 with audio, `.ass`, loudnorm passes; `textbook-2color` comes out
as before.

**Comply regression**: add a case with a villain's threat written "softly" to `tests/regression/`.

**Roadmap** (the pipeline still runs after every step, the old style doesn't break):

1. Script with `lines` + casting + multi-voice (video still Ken Burns).
2. Background/pose/mouth assets + keying + G1 asset tier (stubs first, real later).
3. `animate/` compose + lipsync; `assemble` takes scene videos; e2e.
4. G0 speaker labels + rewriter (after the session currently editing `comply/` commits) + palette
   variation + docs/DECISIONS.
5. Real render of `co-be-quang-khan-do` into gems-cutout (rewrite the script with dialogue),
   watch/listen, tune presets and the voice pool.
