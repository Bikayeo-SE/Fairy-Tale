# 01 — Technical spec

## 1. Architecture

Five layers, connected by one queue and one single Postgres. Each layer is its own worker
so that a failure in the render layer does not bring down the analytics schedule.

```
Layer 1 INGEST  → Layer 2 BUILD    → Layer 3 PUBLISH   → Layer 4 MEASURE  → Layer 5 DECIDE
script            images + voice     YouTube automatic   Reporting API      score health
split scenes      ffmpeg assembly    TikTok semi-auto    retention curve    diagnostic rules
translate VI/EN   Ken Burns          hourly schedule     TikTok diff        morning report
                                                         trend scan         suggest next topic
      ↑                                                                           │
      └──────────────────────────── feedback loop ───────────────────────────────┘

The COMPLIANCE LAYER cuts across layers 2 and 3 (see docs/03-COMPLIANCE.md)
```

## 2. Production pipeline, 7 steps

The order is the real dependency order. No step can run before the one preceding it.

### 01 — Script to structured JSON

```json
{
  "story_id": "tam-cam-01",
  "style_key": "textbook-2color",
  "spot_color": "#2E5FA3",
  "target_age_tier": "younger",
  "characters": ["tam", "cam", "bua"],
  "scenes": [
    {
      "idx": 1,
      "vi": "Ngày xửa ngày xưa…",
      "en": "Once upon a time…",
      "image_prompt": "a young woman beside the village well, dusk",
      "chars": ["tam"]
    }
  ]
}
```

This is the only step that must be approved by eye before money starts flowing.

Since 2026-09-21 (gems-cutout spec) a scene may carry `lines` instead of `vi`/`en`: each line is
`{speaker, vi, en, emotion}`; `speaker` is `narrator` or an id in `characters` (in which case
`characters` is a dict id → `{gender, age, personality, look, name_vi, name_en}`). An old scene with only
`vi`/`en` is equivalent to a single narrator line. G0 receives text with `[speaker]` labels for scenes with dialogue, and the
rewriter returns `lines` for dialogue scenes (D-063; before that the pipeline rejected scripts with dialogue when G0 was on, D-033).

### 02 — Character sheets, built once and used for the whole tale

Generate 2–4 reference images per character at 2K (front, three-quarter, profile),
**drawn from the start in exactly the project's style** (see `docs/05-ART-DIRECTION.md`).
Saved to `assets/chars/{story}/{char}.png`.

Model: `gemini-3-pro-image` — 5 character refs + 3 style refs + 6 objects.

Broken character consistency is the most common and most expensive failure, because it only shows once
the video has been assembled.

**gems-cutout.** Sheets are generated separately with the suffix `styles.gems-cutout.prompt_suffix + sheet_suffix`, cached in
`assets/chars/<slug>/gems/` (the textbook sheets are not overwritten). From the sheet the following are also generated, reused across all episodes:
- poses `assets/chars/<slug>/<char>/<pose>.raw.png` (on magenta) → `<pose>.png` (RGBA, HSV key
  around 300°, erode 1 px, feather 1 px) + `<pose>.json` (`mouth_center`, `mouth_width` normalised 0–1
  returned by Gemini vision, one call per pose; `facing: right`);
- a 2×3 mouth grid `mouth_grid.raw.png` → `mouth_A..F.png` (A closed … F pursed).
Only the `(char, pose)` pairs the script uses are generated. Stubs are written to `work/assets/`.

### 03 — Generate art per scene, once for both languages

Model: `gemini-3.1-flash-image`, `aspect_ratio: "9:16"`, 1K, **batch API at 50% off**.

Each call sends exactly that scene's set of reference images, plus a fixed style
suffix. Style drift ruins a video no less than character drift, and reference images alone
cannot hold the style.

**An escalation ladder for content blocks is mandatory:** on a safety block, retry automatically with a
progressively more abstract prompt (wider angle → seen from behind → silhouette), after 3 attempts push it into the human
queue. At 675 images/month there will be occasional blocks and the job must not be allowed to hang.

**gems-cutout.** Each scene × format gets one BACKGROUND without characters: `assets/scenes/<story>/<fmt>/bg_<idx>.png`
(prompt = `background` + `background_suffix`, model `images.yaml.models.asset`). Two-tier G1:
(1) assets, no model — background has texture (`local_std` ≥ `asset_check.bg_min_local_std`), pose alpha
15–70 % / not touching the edges / ≤ N colours, 6 mouth cells have strokes; fail → regenerate with the reason, at most
`asset_check.max_attempts` → human queue; (2) frames — VLM rubric with the gems `style_brief` (no colour
counting, `shading_or_gradient` not scored) on the background (phase 3: on the first frame of each scene after assembly). A background
that the frame tier forces to be regenerated goes back through the asset tier before being scored again (rule 2 for images). The safety escalation ladder
for assets is per kind: `styles.gems-cutout.ladders.{background,pose,mouth}`. In phase 2 the video is still
Ken Burns over the background.

### 04 — Voice-over, synthesised ONE SENTENCE at a time

The most important architectural decision of the whole pipeline.

Call the API once per sentence → write a separate WAV → read the duration with `ffprobe` → concatenate.
This gives three things for free: scene cut points accurate to the millisecond, the ability to re-render
exactly one broken sentence, and the freedom to insert controlled silence between scenes.

More importantly: it **completely decouples the timestamp problem from the TTS provider**.
The best voice for Vietnamese — Chirp 3: HD — happens not to return timepoints. Choosing a provider
by the timestamp criterion means choosing the wrong voice.

Model: Google Chirp 3: HD, `vi-VN` + `en-US`. Chirp 3: HD **does not accept SSML** — send plain
text sentence by sentence, silence is inserted with ffmpeg when concatenating (see `DECISIONS.md` D-013).

> ⚠️ Limit of 5000 **bytes** per request — Vietnamese is multi-byte, count bytes not characters.
> ⚠️ Google counts SSML tags in the billed character count (only relevant if switching to a voice with SSML).
> ⚠️ Chirp 3 is limited to 200 requests/minute.

**Multiple voices (D-033).** The narrator has one fixed voice (`voice.yaml: narrator`). Characters with
dialogue are assigned a voice by `produce/casting.py` from `cast_pool` by gender (hard), preferred timbre by
age/personality, rate = 1 + age + Σpersonality (+ emotion per line), clamped to `rate_clamp`. The result
`assets/voice/<slug>/cast.json` is shared across all episodes. One request per sentence with the speaker's voice;
each WAV has a `.json` sidecar (text, voice, rate) — if it matches, no new call is made. A change of speaker inserts
`pauses.between_lines`.

### 05 — Word-level alignment with local forced alignment

WhisperX on the concatenated audio file, checked against the text that already exists. Since the content is
known in advance, this is an alignment problem, not a recognition problem. Runs on CPU, free,
independent of the provider.

Export `.ass`, not `.srt` — font, outline and vertical margin need adjusting for the 9:16 frame.
Font: **Be Vietnam Pro**. Try `Nghiêng ngả tựa hồ` before settling, many fonts break stacked diacritics.

### 06 — Assemble the video with one single filter_complex

Use ffmpeg directly via `subprocess`, **MoviePy is not used**. MoviePy is readable but
pushes every frame through Python and NumPy; with 20 still images at 1080×1920 it is
5–20 times slower. At 90 videos/month that is the difference between a few minutes and a few hours per batch.

```
[0:v]scale=4320:-2,format=yuv444p,zoompan=z='min(zoom+0.0005,1.15)':d=250:s=1080x1920:fps=25,setsar=1
[music][voice]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400
loudnorm=I=-16:TP=-1.5:LRA=11
```

- **The default Ken Burns engine is `perspective` (D-028, 2026-09-21).** One image → `loop`
  to the full number of frames, `perspective=…:eval=frame` cuts the window `[X, X+W/z] × [Y, Y+H/z]` with
  **real** coordinates directly on the 1080×1920 image then interpolates cubically — there is no quantisation step so
  no prescale is needed. Measured with `scripts/measure_jitter.py` (12 s scene, pan ~0.27 px/frame,
  jitter = std of the residual after a quadratic fit ×√12):

  | engine | prescale | format | preset | jitter step (px) | time/12 s scene |
  |---|---|---|---|---|---|
  | zoompan | 4320 | yuv444p | medium | 0.33 | 31.3 s (filter 31.0 — x264 negligible) |
  | zoompan | 4320 | yuv444p | veryfast | 0.32 | 31.3 s |
  | perspective | — | yuv444p | medium | 0.16 | 9.1 s (filter 8.3) |
  | perspective | — | yuv444p | veryfast | 0.15 | 8.9 s |
  | perspective | — | yuv420p | medium | 0.16 | 5.7 s |
  | perspective | 2160 | yuv444p | medium | 0.16 | 29.2 s (perspective single-threaded, 4× pixels) |

  Conclusion: the time is in zoompan (single-threaded, scans 4320×7680 every frame), not in x264
  → changing `-preset` is pointless, keep `medium`. perspective is 3.4× faster with half the jitter. Keep
  `yuv444p` before perspective (adds 3 s/scene) so that edges of flat colour areas are not chroma-sampled
  twice. A whole tale of 8 scenes/126 s stub: 120 s total (before: ~295 s for 100 s).

  **Line art (B11, 2026-09-21, `scripts/compare_engines.py`).** Test image with 1–3 px ink lines, 1 px
  hatching spaced 6 px, Be Vietnam Pro text 22–48 px, flat spot areas; one mid-scene frame compared
  with a 4× lanczos reference. `mid_gray` below the reference = aliasing, above = blur:

  | engine | edge_grad (whole frame / 1 px hatching) | mid_gray % (whole frame / 1 px hatching) | filter 12 s |
  |---|---|---|---|
  | 4× lanczos reference | 111.9 / 112.4 | 82.0 / 58.4 | — |
  | perspective (default) | 103.5 / 98.9 | 79.7 / **47.4** | 11 s |
  | perspective + `perspective_prescale_width: 1620` | 104.8 / 100.2 | 81.5 / 57.5 | 21 s |
  | zoompan 4320 + yuv444p | 105.8 / 107.2 | 82.2 / 60.1 | 33 s |

  Text and lines ≥ 2 px: the three versions are indistinguishable by eye at 3×. **Hard 1 px** lines (hatching):
  perspective has no prefilter so they get slightly "broken into grains", visible only at 3× zoom; a 1.5× lanczos
  upscale beforehand removes it (on par with zoompan), at 2× the time but still 1.5× faster than zoompan. Gemini 1K images
  already have anti-aliased lines, so the hard 1 px case is the worst case; the default stays without prescale, enable
  `perspective_prescale_width: 1620` in `style.yaml` if real images show it is needed.
- The `zoompan` engine is kept for comparison (`ken_burns.engine: zoompan`). With it: upscale the image
  very large **before** it enters `zoompan`, so that `d` is high. The jitter comes from integer rounding, not
  from missing frames. The upscale width is at `style.yaml` → `ken_burns.prescale_width`.
- **`format=yuv444p` right before `zoompan`.** With chroma-subsampled formats
  (yuv420p — which ffmpeg will negotiate on its own because the output is yuv420p), zoompan forces x, y to even
  numbers so the jitter step doubles. Measured 2026-09-16 on a 12 s zoom-out scene, pan 0.65 px/frame:

  | prescale | format into zoompan | jitter step (px) | time/scene |
  |---|---|---|---|
  | 4320 | yuv420p (default) | 0.50 | 17 s |
  | 4320 | yuv444p | 0.25 | 33 s |
  | 8000 | yuv420p | 0.27 | 51 s |
  | 6000 | yuv444p | 0.18 | 61 s |
  | 8000 | yuv444p | 0.135 | 99 s |

  Jitter step = 1 source px mapped to the output = `1080 / (prescale / zoom)`. Time is proportional
  to the number of source pixels; yuv444p costs twice as much as yuv420p because chroma is at full resolution.
- Zoom range **1.0→1.15**, not 1.3 — reason in `docs/05-ART-DIRECTION.md`.
- Alternate zoom direction and pan direction between scenes, otherwise a 20-scene video feels mechanical.
- `loudnorm=I=-16` is YouTube's normalisation standard; reach it yourself and YouTube does not lower the gain.
  Run **two passes**: the measurement pass is a separate ffmpeg command with only the audio branch
  (`print_format=json`, `-f null`), the render pass feeds `measured_I/TP/LRA/thresh` + `offset`
  + `linear=true` into the main filter_complex. A single pass (dynamic) only gets close to −16 and the gain
  varies by section; the test `test_two_pass_loudnorm_hits_target` re-measures with `ebur128`:
  I within ±0.5 LU, TP ≤ −1.5. The measurements are stored in `render_log.loudnorm`.

**gems-cutout (D-035).** Each scene is ONE ffmpeg command, ONE `filter_complex` (the graph is written to a file: `-/filter_complex` with ffmpeg ≥ 7, `-filter_complex_script` with older versions — `media.filter_script_args`):
colour canvas = frame × `animate.yaml canvas_scale` → background covering the canvas → each character (RGBA sprite prescaled with Pillow
by `layout.height`, placed by `layout.x/baseline`, flipped if facing left) with `overlay=x='…':y='…':eval=frame` according to the
`motion` preset (`idle`/`bob`/`enter_*`/`exit_*`/`lean`(rotate)/`shake`/`hop`; default: `bob` when speaking, otherwise
`idle`) → mouth sprite `enable='gte(t,s)*lt(t,e)+…'` (half-open, no duplicated frame at boundaries) following `mouth_cues.json` (Rhubarb `--recognizer phonetic` on the WAV
of each dialogue sentence, mapped by `viseme_map`; no binary → stub A/B/C every 0.15 s; for a rotating character the mouth is overlaid before `rotate` so that the mouth rotates with the body) → `perspective` camera (`hold`,
`push_in`, `pull_out`, `pan_left`, `pan_right`; alternating push/pull by default) on the canvas, near/far layers are shifted by an extra
−(parallax−1)·offset when panning → scale down to the frame → yuv420p. The video of scene k is `ScenePlan.video_len_s` long, starting at
`span.start_s − xfade/2` (k>0) — the same table as xfade. `workers` scenes are assembled in parallel. Final step: `assemble`
with `scene_videos=True` — `trim/setpts/fps` replaces Ken Burns, the rest (xfade, subtitles, ducking, loudnorm) is
unchanged. Composite-frame G1: the MIDDLE frame of each scene (`enter_*` characters are not yet in frame at t=0), once per format with
the first language, no regeneration — a failure goes to the human queue.

### 07 — Publish, then record the identifier

YouTube: OAuth refresh token, upload **Private** → wait for Checks → publish if clean.
TikTok: stop at the confirmation queue (see `docs/03-COMPLIANCE.md`).

The one thing that must not be forgotten: **write `platform_video_id` into the DB at the moment of publishing**.
Without it, the analytics layer cannot connect the data back to the script that produced
it, and the whole feedback loop breaks.

## 3. Chosen providers

| Item | Choice | Why |
|---|---|---|
| TTS | Google Chirp 3: HD | Best `vi-VN` voice; 1 million characters/month free; clear commercial rights (no SSML — D-013) |
| Timestamps | Local WhisperX | Decouples the problem from the TTS provider |
| Art | Gemini 3.1 Flash Image | The only model line where character consistency is a **named API parameter**, not a prompt trick |
| Character sheets | Gemini 3 Pro Image | 5 character refs + 3 style refs |
| Music | Pixabay API | Free, a real API, no attribution required, monetisation allowed |
| Assembly | ffmpeg directly | 5–20 times faster than MoviePy |

**Rejected:** ElevenLabs (Vietnamese only runs on the Flash model, the least expressive),
Amazon Polly (no Vietnamese voice at all), viXTTS and F5-TTS-ViVoice (non-commercial
licences — a legal dead end, not a cost problem), self-hosted GPU
(7–75 times more expensive at this volume), Midjourney (no official API yet).

## 4. Data model

```sql
-- production core
stories        id, slug, title_vi, title_en, source_note,
               style_key, spot_color, series_key, target_age_tier,
               status, created_at
scenes         id, story_id, idx, text_vi, text_en,
               image_prompt, char_refs[], image_path
characters     id, story_id, name, ref_paths[]
renders        id, story_id, lang, duration_s, path,
               style_key, render_log, created_at

-- distribution
publications   id, render_id, platform, platform_video_id,
               published_at, caption, hashtags[],
               made_for_kids, is_aigc, contains_synthetic_media, status

-- observation
metrics_daily  publication_id, date, views, watch_minutes,
               avg_view_pct, impressions, ctr,
               likes, comments, shares, subs_gained
               UNIQUE (publication_id, date)
retention      publication_id, ratio_bucket, watch_ratio
tiktok_snap    publication_id, captured_at, view_count,
               like_count, comment_count, share_count

-- trends and advice
trend_raw      id, source, region, category, captured_at, payload jsonb
trend_scores   topic, date, growth, fit, saturation, channel_match, score
findings       id, date, rule_key, publication_id,
               severity, action_text, resolved_at

-- compliance
policy_sources id, name, url, kind, last_hash, last_seen_at, needs_headless
policy_alerts  id, source_id, detected_at, diff_summary,
               reviewed_by, reviewed_at, decision
rulesets       version, effective_from, rules jsonb, note, approved_at
screenings     id, story_id, lang, gate, ruleset_version,
               model_version, verdict, scores jsonb,
               blocked_by[], attempt, created_at
rewrites       id, screening_id, scene_id, level,
               text_before, text_after, rule_id, attempt, accepted
enforcement    publication_id, checked_at, upload_status,
               rejection_reason, yt_rating, blocked_regions[], tiktok_status

-- infrastructure
jobs           worker queue (migrations/002)
rate_limits    key, next_at — TTS rate limit shared between workers (migrations/003);
               without a DB it falls back to a per-process limiter
```

The join key used throughout is `publication_id`. Without it every number becomes an orphan number.

## 5. Source layout

```
storyforge/
├── ingest/       script_parser.py, translate.py
├── produce/      chars.py, images.py, voice.py, align.py, assemble.py
├── comply/       watcher.py, ruleset.py, rewriter.py,
│                 gate_script.py, gate_image.py, gate_upload.py,
│                 gate_assets.py, rubric.py, ip_check.py
├── animate/      rig.py, motion.py, lipsync.py, compose.py   # phase 2
├── publish/      youtube.py, tiktok.py
├── observe/      yt_reporting.py, yt_analytics.py, tiktok_poll.py,
│                 enforcement.py, trends.py
├── advise/       rules.py, score.py, report.py
└── core/         db.py, queue.py, config.py, retry.py
```

## 6. Schedule (systemd timers, Vietnam time)

| Time | Job | Note |
|---|---|---|
| 02:00 | `observe.yt_reporting` | download CSV, retry 3 times |
| 03:00 | `observe.yt_analytics` | retention curve |
| 03:30 | `observe.tiktok_poll` | snapshot for computing differences |
| 04:00 | `observe.trends` | multi-region scan |
| 05:00 | `advise.rules` | generate `findings` |
| 06:00 | `advise.report` | send the morning report |
| 07:00 | `comply.watcher` | RSS + diff, open items awaiting review |
| continuous | `produce.worker` | drain the queue, through G0/G1/G2 |
| continuous | `observe.enforcement` | G3 polling on new videos in their first 7 days |

systemd timers are used instead of cron because structured logs, clear failure states and
the ability to re-run a single job are needed.

## 7. Cost

Assumes 45 tales/month, ~3,500 characters of narration per language, 15 artworks per tale.
The artwork is shared between both versions → 45 tales yield **90 published videos**.

| Item | Volume | USD/month |
|---|---|---|
| TTS Chirp 3: HD | 315,000 characters | **0.00** (within the free quota) |
| WhisperX | 90 files, local CPU | **0.00** |
| Gemini 3.1 Flash Image art, batch | 675 images | **22.63** |
| Gemini 3 Pro Image character sheets | ~20 2K images | **2.68** |
| Screening and rewriting | 90 videos | **2.70** |
| Music Pixabay → Uppbeat if needed | — | **0.00 – 7.99** |
| ffmpeg assembly | 90 renders | **0.00** |
| VPS 4 vCPU / 8GB | continuous | **12.00 – 20.00** |
| **Total** | **90 videos** | **40.01 – 56.00** |

About **0.48 USD per published video**. Cost is not the constraint of this project —
audits, policy and content quality are.
