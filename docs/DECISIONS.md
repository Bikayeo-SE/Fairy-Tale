# Decision log

Each entry records: the decision, the reason, and what would make us reconsider.
Change a decision here **before** changing code that contradicts it.

---

## D-001 · Stack: Python on a Linux VPS
**2026-09-15**
The strongest ecosystem for AI, video and data analysis.
*Reconsider if:* render volume exceeds what one VPS can handle.

## D-002 · Render with still images + Ken Burns, not AI video clips
**2026-09-15**
10–20 times cheaper, more stable, better character control.
After choosing the two-colour print style (D-010), this decision was reinforced further —
see `docs/07-MOTION.md`.
*Reconsider if:* a video model gets a version fine-tuned for flat 2D animation at 1080p, AND the
`personGeneration` block on child characters is resolved.

## D-003 · TTS: Google Chirp 3: HD, synthesised sentence by sentence
**2026-09-15**
The best `vi-VN` voice among those with clear commercial rights; the free tier of 1 million
characters covers all our output. Per-sentence synthesis separates the timestamp problem from the provider.
**Rejected:** ElevenLabs (Vietnamese only on the Flash model, the least expressive),
Amazon Polly (no Vietnamese voice), viXTTS and F5-TTS-ViVoice (non-commercial
licences — a legal dead end).
*Reconsider if:* an open-source Vietnamese model with a commercial licence appears.

## D-004 · Art: Gemini 3.1 Flash Image
**2026-09-15**
The only model family where character consistency is a named API parameter, not a prompt trick.
The Batch API gives 50% off.
*Reconsider if:* we exceed ~500 videos/month, at which point self-hosting + LoRA starts to make sense.

## D-005 · Assemble video with ffmpeg directly, not MoviePy
**2026-09-15**
MoviePy pushes every frame through Python/NumPy, 5–20 times slower at this volume.
*Reconsider if:* never.

## D-006 · TikTok is a semi-automated flow
**2026-09-15**
The Content Sharing Guidelines require a confirmation screen with a real person: show the nickname, do not
preset the privacy level. An unattended cron job cannot satisfy this.
*Reconsider if:* TikTok changes the guidelines.

## D-007 · Declare `selfDeclaredMadeForKids` truthfully
**2026-09-15**
We lose comments, end screens and notifications, and are left with only non-personalised ads. But
a false declaration is an FTC legal risk, and "a video with a story for children" is a factor that
determines made for kids, so there is no way out.
*Reconsider if:* never.

## D-008 · The policy watcher does not edit the ruleset itself
**2026-09-15**
Letting a model interpret a policy diff on its own and then edit the render-blocking ruleset is the fastest
way to either block everything by mistake, or throw the door wide open without anyone knowing.
*Reconsider if:* never.

## D-009 · On a banned word, rewrite rather than block — but only at the word level
**2026-09-15**
Replacing a word is valid only when the scene itself is already valid. If the event violates the rules, the whole
scene must be replaced (R2) or go to the human queue (R3). Swapping words on a violating scene only blinds
our own filter while the platform still looks at the scene being told.
*Reconsider if:* never.

## D-010 · Style: two-colour print like late 20th-century school textbooks
**2026-09-15**
Policy-safe (absolutely non-photorealistic), characters drift less, a real differentiator with parents
aged 30–45, and evidence for "original creative voice".
Trade-off: it makes the variation requirement harder → solved by rotating the spot colour per story.
*Reconsider if:* retention data shows the audience does not respond to this style.

## D-011 · Upload to YouTube as Private first, wait for Checks, then publish
**2026-09-15**
The Content ID API is for partners only. The Checks step in the upload flow is the real Content
ID system, free, running before the video goes public — the only way a solo channel owner can check
background music copyright.
*Reconsider if:* never.

## D-012 · Deterministic animation is phase 2, not phase 1
**2026-09-15**
Technically right but wrong timing. Still images are enough to answer "does anyone watch".
*Reconsider when:* daily reports have shown which kind of scene retains best.

## D-013 · No SSML with Chirp 3: HD; silences are inserted with ffmpeg at concatenation
**2026-09-15**
Chirp 3: HD voices accept plain text only, not SSML. Since we already synthesise sentence by sentence
(D-003), silences between sentences and between scenes can be inserted with `apad` when concatenating WAVs — more
precise than `<break>`, no billed characters, and independent of the provider. The values are
in `config/voice.yaml`, section `pauses`.
*Reconsider if:* we switch to a voice with SSML and need breath pauses *inside* a sentence.

## D-014 · Scene boundaries on video are centred in the scene-change silence; xfade is centred on the boundary
**2026-09-15**
The first and last scenes are lengthened by `xfade/2`, middle scenes by `xfade`, so after overlapping
(n−1) xfades the total video = total audio and subtitles do not drift. Transitions fall in the
middle of the 0.8 s silence, not over any sentence.
*Reconsider if:* we want hard cuts on the music beat.

## D-015 · Missing provider key = block; `--skip-gates` only allows stub renders
**2026-09-16**
Fail closed applies to "not configured" too, not just "API error". To render without
keys you must pass `--skip-gates`; the output records `gate_status.json: g0_passed=false` and can
never be published. Instructions for getting keys are in `docs/08-SETUP-KEYS.md`.
*Reconsider if:* never.

## D-016 · Rewrite on the Vietnamese version, translate the changed scenes to English, re-screen both
**2026-09-16**
Vietnamese is the source version. Rewriting each language independently would make the two versions tell two
different stories after a few rounds. Re-translating only the changed scenes keeps them in sync; each version still goes through
the whole gate like a new script (law 2, law 5).
*Reconsider if:* a story appears whose source is English.

## D-017 · Provider error → verdict `error`, no rewrite, not into the human queue
**2026-09-16**
API errors are temporary: there is no ruling to rewrite against, and putting them in the human queue would
flood the queue with network incidents. `error` counts as blocked everywhere it is consumed; the job is rerun later.
*Reconsider if:* a provider stays broken for many days — then it is a decision to disable that provider in
`comply.yaml`, made by a person.

## D-018 · Character design descriptions live in `config/tales/<slug>.yaml`, sheets cached per tale
**2026-09-16**
The design goes with the tale, not with the story: every story of one tale shares one
character sheet (`assets/chars/<tale>/`), so characters do not drift between episodes. Describe
by traits, not by resemblance to anyone (P-3), placed next to `notes` and `ip_denylist` so the
writer sees the constraints.
*Reconsider if:* we want one tale to have several design sets (different series).

## D-019 · No style anchor images yet; send a style ref once `assets/style/` has human-chosen images
**2026-09-16**
Photos of books may not be used (05-ART-DIRECTION), so the first time there is only `prompt_suffix`.
After a few good renders, a person hand-picks ≤3 images into `assets/style/`; from then on every image
generation call sends them along. Chosen by human eye, not automatically.
*Reconsider if:* we have ≥3 anchor images and still see the style drifting between stories.

## D-020 · G1 regenerates a failed image with a note on why, at most `style_check.max_attempts`, then the human queue
**2026-09-16**
An image that fails for being scary / render artefacts / too many colours is regenerated as that same image with the rejection
reason added to the prompt; the new image goes through all three keys again. Image generation is synchronous; the Batch API (50%
off) waits until there is a queue, because it is asynchronous.
*Reconsider if:* output makes image cost significant (>50 USD/month).

## D-021 · "Waiting for Checks" via the API = processing done + no rejection signal + safety window
**2026-09-16**
The Data API does not return Checks results (Content ID claims show only in Studio). A machine can read
`processingStatus`, `uploadStatus`, `rejectionReason`, `ytRating`, `regionRestriction`.
So: upload Private → poll until `processingStatus=succeeded` → no rejection signal
→ wait a further `checks_wait_hours` (2 h) → public. A music claim, if any, surfaces later via G3
(regionRestriction, no monetisation). `failureReason` is technical, not policy.
*Reconsider if:* YouTube exposes a claim field to the Data API, or we move entirely to Audio Library music.

## D-022 · G2 is the final checkpoint: a build without `g0_passed` + `g1_passed` is never published
**2026-09-16**
`--skip-gates` exists for stub renders; G2 reads `gate_status.json` and rejects every build missing
those two flags, no matter who calls. Subtitles are compared with `script.gated.json` by a local assert, no transcription.
*Reconsider if:* never.

## D-023 · Production/compliance layers write JSONL; Postgres is where measurement/advisory layers query
**2026-09-16**
render/G0/G1/G2/publish/watcher run without a DB (JSONL is durable and easy to read). `core.db.sync_from_jsonl`
loads them into Postgres idempotently by id, running at the start of every observe/advise job. Tables that need
querying (metrics_daily, enforcement, findings) write straight to the DB. Driver: psycopg; falls back to pure-Python
pg8000 when the DLL is blocked by App Control (Windows dev machine).
*Reconsider if:* there is a queue (`core/queue.py`) — at that point the production layer also needs the DB as source of truth.

## D-024 · Queue on Postgres (`jobs`), worker stops itself on three signals
**2026-09-16**
`FOR UPDATE SKIP LOCKED` for multiple workers; temporary failures reschedule 5/30/120 minutes later, at most 3 times;
needs a human → `human`, no automatic retry. The worker stops itself on: the file `out/queue/PAUSE`, `paused_until`
(429 on upload), or an open `spot_color_streak` finding — the week 8+ rule "block the queue automatically when the 7 most
recent videos share a colour" is enforced here. TikTok never goes through the worker (D-006):
the worker only writes `out/queue/tiktok_pending.jsonl` for a person to run the confirmation screen.
*Reconsider if:* we need prioritising by audience posting time — add a `scheduled_for` column.

## D-025 · Only two external providers: Google + OpenAI; Azure Content Safety disabled
**2026-09-16**
Two-key only needs a classifier independent of the rubric; OpenAI Moderation meets that (supports Vietnamese,
free). Azure is a redundant layer, Vietnamese "not specifically trained", one more cloud account to
operate. Staying Google-only is not possible: Google NL moderateText does not support Vietnamese, and using
Gemini a second time as the classifier means the same model with the same blind spot. A disabled provider does not appear in
`screenings.model_version` — the log still reflects exactly what ran.
*Reconsider if:* the regression set with the real API shows OpenAI letting through a tier A case that the rubric also misses.

## D-026 · Topic scoring: growth · fit · (1 − saturation) · channel_match, weights in trends.yaml
**2026-09-19**
There is no "trend" API; we accumulate our own store (multi-region mostPopular + autocomplete, daily) and compare
this week with last week. `fit` is the risk-control component: hits `ip_denylist` or not public domain
→ 0, has a rule pack → 1. The initial weights 0.35/0.30/0.15/0.20 are guesses; tune after 30 days of data.
Suggestions only appear in the morning report when score ≥ `min_score_to_suggest`; a person still does the choosing.
*Reconsider if:* suggestions keep coinciding with what is already saturated, or the channel has ≥ 20 videos to compute a real channel_match.


## D-027 · Background music: manifest filled in by a person, rotated by `same_music_track_max_streak`
**2026-09-21**
Music sources are Pixabay/YouTube Audio Library, downloaded by hand into `assets/music/`, with a `manifest.json`
(file, source, licence, mood) filled in by a person — there is no automatic download script because there is no
`PIXABAY_API_KEY` in `.env.example`, and the licence must be read by a person before use
(docs/06-COPYRIGHT.md). No manifest → stub sine as before, rendering is not blocked. Track selection
(`produce/music.py`): prefer mood by `target_age_tier` (a tale overrides with `music_mood`), exclude
tracks used in the last N videos, where N comes from the ruleset's `variation_checks.same_music_track_max_streak`
— the same number that `advise.rules.rule_music_streak` uses to warn, so if rotation
is right the rule never fires. The "recent" list is read from `out/work/*/*/render_log.json`
by mtime, no DB needed. Deterministic by `story_id` so a re-render yields the same track.
*Reconsider if:* we get a Pixabay key (add `scripts/fetch_music.py` to write the manifest automatically) or the music
store exceeds 30 tracks and needs finer classification than three mood levels.

## D-028 · Ken Burns with `perspective` instead of `zoompan`; x264 preset unchanged
**2026-09-21**
Re-measuring showed that 295 s per 100 s of video was almost all in zoompan (single-threaded, scanning a 4320×7680
prescaled image every frame); `-preset faster/veryfast` did not change the time. "Crop before scale" is not possible:
`crop` only evaluates w/h at initialisation, and zoom_min = 1.0 means the whole image is sometimes needed.
`perspective` with `eval=frame` accepts **real** coordinates so the sliding window is not quantised — prescaling can be
dropped, running directly on 1080×1920, 3.4× faster per scene and 0.16 px of jitter instead of 0.33
(`scripts/measure_jitter.py`, table in docs/01-SPEC.md step 06). Keep `format=yuv444p` before
perspective because flat colour areas have sharp edges; keep the `zoompan` engine in code for comparison.
The x264 preset stays `medium`.
*Measured (B11, 2026-09-21):* on a test image with 1–3 px strokes + text, perspective does not blur (edge_grad
−2%) but hard 1 px strokes alias slightly (no prefilter), visible only at 3× zoom. Added the option
`ken_burns.perspective_prescale_width` (1620 = same as zoompan, 21 s/scene vs 11 s and 33 s); off by
default. Table in docs/01-SPEC.md step 06. `interpolation=linear` is visibly softer (edge_grad −17%) — rejected.
*Reconsider if:* thin strokes in real Gemini images look "broken into grains" on a phone → turn on 1620.
*Measured on a real Gemini image (same day, forest scene with many thin strokes):* perspective = zoompan
(edge_grad 80.8 / 81.0; mid_gray 55.9 / 55.8; PSNR 29.7 / 29.5) — real strokes are already anti-aliased so there is
no "broken grain". Default stays without prescale. Gemini's "1K" 9:16 images are 768×1376: fill the frame
(`force_original_aspect_ratio=increase` + crop) before perspective, a 0.8% aspect-ratio difference.

## Proposals awaiting human approval (not yet decisions — law 6)

### P-001 · Ruleset v2: add "nước sôi"/"dội nước sôi" to `narration_hard_block`, English lexicon
**2026-09-21** — proposal from the group B session, does NOT edit `config/rules/`.
Regression case `tam-cam-boiling-water` declares `lexicon_miss`: v1 has no "nước sôi" ("boiling water") in the lexicon, and this case
is currently caught only by the rubric under A-6. At the same time the lexicon is Vietnamese only; the en version relies entirely on providers
+ rubric. Proposal for v2: (a) add "nước sôi", "dội nước sôi" ("pour boiling water"), "luộc" ("boil", in a human context) to
`narration_hard_block`; (b) add `lexicon.en_hard_block` / `en_euphemism` parallel to the vi version.
Condition for deciding: run `python -m storyforge.comply.regression` with the real API (group A) — if the
rubric already blocks all 6 euphemism cases on the first round then (a) is only a precaution; if any get through then (a) is mandatory.
The approver records a D-0xx and only then edits `config/rules/ruleset-v2.yaml` and `comply.yaml: ruleset_file`.

## D-029 · Gemini goes through Vertex AI with ADC when there is no GEMINI_API_KEY
**2026-09-21**
New Google Cloud organisations are subject to `iam.disableServiceAccountKeyCreation`; gcloud's ADC token has no
scope for the Gemini Developer API but can use Vertex AI. `core/gemini.make_client()`: has
`GEMINI_API_KEY` → Developer API, otherwise → `genai.Client(vertexai=True, project=GCP_PROJECT_ID,
location="global")`. Verified on project `fairy-tale-508807`: `gemini-2.5-flash-lite`,
`gemini-3-pro-image`, `gemini-3.1-flash-image` are all available in `global` — names in config stay the same.
Benefit: one Google authentication path (TTS, NL, Gemini, YouTube all ADC/OAuth), one bill, one budget.
*Reconsider if:* Vertex prices differ significantly from the Developer API at 90 videos/month, or a new
model ships on the Developer API before Vertex.

## D-030 · `unresolved_peril` is a duration dimension: it does not block alone, it only accumulates via B-4
**2026-09-21**
First real rubric run (Vertex, gemini-2.5-flash-lite): 4/4 euphemism cases blocked correctly, but
2 clean cases were wrongly blocked because a mid-story scene (the girl swallowed, Hansel in the cage) was scored
`unresolved_peril=2` even though the next scene was the rescue. Docs 04 B-4 defines unresolved threat by
**duration** (> 30 s), not by scene. So `SceneScore.max_dim` drops this dimension; it is still
scored and goes into `peril_scene_idxs` → B-4 sums it up. The prompt also tells the rubric explicitly: fairy-tale suspense
with immediate reassurance = `fear_dread` 1, and every forbidden beat comes with the "APPROVED FORM" from the rule pack so that the B-2 form
(swallowed whole + rescued) is not scored as A-3.
*Reconsider if:* the 30-case regression shows a tier A case getting through for lack of this dimension in two-key.

## D-031 · Rubric model: gemini-3.5-flash-lite (Vertex); 2.5-flash-lite rejected after A/B
**2026-09-21**
`scripts/rubric_ab.py` on 14 cases (6 clean, 6 euphemism, abandonment, missing-beat), 2 runs per case, temperature 0:
2.5-flash-lite **10/14** — scores `fear_dread=2` on ordinary suspense scenes of clean stories and misses
`abandonment` (B-3); 3.1-flash-lite and 3.5-flash-lite **14/14**, stable. Chose 3.5 (newest, Google
recommends moving; the Developer API has closed 2.5 to new accounts). Cost is the same order. Any change of rubric
model must rerun `rubric_ab.py` and then the full regression set.
*Reconsider if:* the 30-case regression with provider + rewriting does not meet the threshold.


## D-032 · `PUBLISH_ENABLED` flag, video output by `<slug>/<chapter>/`, one image set per format
**2026-09-21**
This phase only renders, does not publish yet: `PUBLISH_ENABLED` in `.env`, missing = off; `publish_one` stops
immediately, the worker renders fully and records the job done "skipped". Gates G0/G1/G2 unchanged. Video output is
`out/renders/<slug>/<chapter>/<story_id>-<lang>-<format>.mp4`, chapter = the numeric suffix of story_id
(none → "01"). Two frame formats, `vertical` 9:16 and `horizontal` 16:9, declared in `style.yaml: formats`;
the horizontal version **generates its own image set** (aspect_ratio 16:9, its own `layout_hint` in the prompt, cache
`assets/scenes/<story_id>/<format>/`) and **is screened by G1 separately** — no crop/pillarbox of vertical images, because that loses
character heads/feet or exposes borders. Voice, timeline, WhisperX are shared by all formats of one lang
(`work/<story>/<lang>/`), subtitles and assemble are per format (`work/<story>/<lang>/<format>/`).
`publish.yaml` sets `youtube.format: horizontal`, `tiktok.format: vertical`.
Cost: images ×2 and G1 ×2 when rendering both formats; TTS unchanged.
*Measured (same day, real render `co-be-quang-khan-do-01` vi):* 12 character sheets + 8+8 scenes + 2 regeneration
rounds, G1 PASS on both formats, 99 s each, −16.0 LUFS. The horizontal layout follows `layout_hint` as intended (characters
centred, full width used, no borders). Vertex quota for image models is tight: a few images returned 429 in
one batch → backoff floor 20 s, at most 8 attempts. G1's raw colour count (16-cell median-cut) failed 8/8 real images because the paper
background has noise → count by clusters less than 40 apart (`style_check.merge_distance`), real images come out at 3–5 clusters.
OpenAI moderation flagged the "wolf's belly sticking out" scene (violence 0.20) → one regeneration round passed.
*Reconsider if:* Shorts needs its own vertical version ≤ 60 s (cut/summarised) — then "format" is not just frame
shape but also length; or Gemini produces less stable horizontal layouts with the same vertical character sheet.

## D-033 · Deterministic voice casting from the Chirp 3: HD pool; fixed narrator
**2026-09-21**
Character dialogue uses separate voices, chosen by a deterministic algorithm in `produce/casting.py`
from `voice.yaml: cast_pool` (gender is hard; timbre preferred by age/personality; rate accumulates, clamped to
[0.8, 1.2]); the narrator is a separate voice outside the pool, unchanged throughout the story. Chirp 3 is chosen
for both because of the same free tier, same pipeline, determinism; in exchange, age/personality is only expressed
through voice choice + rate (Chirp 3 has no pitch/SSML — D-013). Gemini-TTS (style prompts) is left for
later, to be plugged in as another provider of the same casting layer. `cast.json` is shared by all episodes of
`<slug>` so character voices do not change between episodes 01 and 02. Script: a scene has `lines` with `speaker`;
an old scene is equivalent to one narrator line. Spec:
`docs/superpowers/specs/2026-09-21-gems-cutout-animation-design.md`.

**Not yet supported in phase 1.** The rewriter (`comply/rewriter.py`) does not read `lines` yet — it assigns `s.vi`
at scene level, which is empty for dialogue scenes — so `produce/pipeline.py` rejects scripts with dialogue when real G0
is on (ConfigError before the provider is built); in phase 1, scripts with dialogue can only be test-rendered with
`--skip-gates`. That work goes to phase 4. `core/db.sync_from_jsonl` goes through the `Script` model
(`scene_row`) so that scenes with `lines` still have `text_vi/text_en` and `char_refs` is a list of ids — `model_dump()`
keeps the shape `chars` was read in (bare string when all fields are default, dict when there is pose/position).

**Differs from spec.** The casting result is written to `out/work/<story>/<lang>/cast.json` (a copy of the assets file, containing
all langs) instead of the `render_log.cast` the spec mentions — a separate file is readable before the render finishes.
`assets/voice/` is **deliberately not** gitignored (unlike `assets/chars`, `assets/scenes`): `cast.json` must be
committed so character voices stay stable across machines and episodes, independent of which machine rendered the first episode.

## D-034 · G1 for gems-cutout has two tiers; cut-out assets are generated on magenta and keyed locally
**2026-09-21**
gems-cutout backgrounds/poses/mouths go through a local, model-free check tier (background grain, alpha coverage, bbox,
colour count, mouth box — thresholds in `style.yaml`) before the VLM rubric; a failure → regenerate with the reason at most
`asset_check.max_attempts` times, then the human queue (as in D-020). Colour keying uses an HSV threshold around magenta
(Pillow + numpy, no opencv). The mouth anchor is returned by Gemini vision, one call per pose, outside 0–1 →
fail closed. Poses/mouths are cached by `(char, pose)` and reused in every episode; stubs write to `work/assets/`.
In phase 2 the video is still Ken Burns on the background; compositing characters + lip-sync is phase 3 (D-035).
The gems sheet lives at `assets/chars/<slug>/gems/<char>-<view>.png` (directory split by style — unlike
the table in spec §4, where the textbook sheet is at `assets/chars/<slug>/<char>-<view>.png`).
*Reconsider if:* real Gemini images give background `local_std` < 6 or ordinary poses > 12 colours — calibrate the
thresholds, do not drop the tier.
- palette `plum-night` (#5A3A5C) is close to the key hue: sat 0.37 is below the `sat_min` threshold 0.45 so it passes — if keying
  punches holes in this colour, consider dropping the palette or tightening `hue_tol_deg`.
- no despill yet: sprite edges keep a pink fringe when overlaid on the background → add a 1 px bleed step (spread the edge colour
  into the semi-transparent alpha region).
- `check_pose` counts colours on the raw image so magenta is one cluster — Gemini drawing a vignette/shadow on the key background
  will "eat" one of the character's colour slots and a valid pose still fails `pose_max_colors`.
- `val_min` 0.35 keeps dark magenta (shadow) as background → the halo under the character's feet is not keyed; lower
  `val_min` or despill.

## D-035 · gems-cutout: one `filter_complex` for EACH scene and one for the final step; G1 composited frame scores the middle frame
**2026-09-22**
"A single filter_complex" (step 06), for gems-cutout, applies to *each scene* (compose) and *the final step* (assemble receives
scene videos). Reason: parallelise by scene (`ThreadPoolExecutor`, `animate.yaml workers`); hundreds of mouth cues
make a very long filter chain — split by scene and write the graph to a file (`-/filter_complex` with ffmpeg ≥ 7, `-filter_complex_script`
with older versions — `media.filter_script_args`); ffmpeg ≥ 7 is required for the new flag; 4–6 still run with the old flag; re-rendering
one broken scene does not rebuild
the whole video. Time sync: a scene video is exactly `ScenePlan.video_len_s` long per the xfade table. Lip-sync uses
Rhubarb (MIT, external binary, `RHUBARB_BIN`) on each dialogue line's WAV, visemes mapped to 6 sprites; A/X = closed = no
overlay; no binary → stub + warning (the `stub` flag is recorded in `mouth_cues.json`, and the pipeline copies it into each format's
`gate_status.json` as `lipsync_stub`); a Rhubarb path that IS configured (animate.yaml/`RHUBARB_BIN`) but
does not exist → `ConfigError`, no silent stub. The G1 composited-frame tier scores the MIDDLE frame of the scene instead of the first frame as in the spec
(`enter_*` characters are not in frame yet at t=0), once per format, no regeneration (assets already passed the asset tier) →
a failure goes to the human queue. The composited-frame rubric receives the background description + character list (id, pose, position) — it does not compare
a frame containing people with the empty-background description. Scene videos live in `work/<lang>/<fmt>/scenes/` instead of `out/renders/.../scenes/`
as in the spec (intermediates, deletable). Viseme/speech windows are half-open `gte(t,s)*lt(t,e)` — `between`, closed at both ends, makes one
frame at the boundary belong to both windows (two mouth sprites stacked).
*Reconsider if:* assembly time > 60 s/scene at 1080p (lower `canvas_scale` or prescale sprites smaller); Rhubarb
phonetic visibly mistimes Vietnamese (try `--recognizer pocketSphinx` with an English dialog file for the en version); G2
does not read `g1_frame_passed` yet (safe thanks to file write order, not to a contract) — tighten when editing G2; G2 must reject
`lipsync_stub: true` when publishing is enabled (currently only flags it, does not block yet); the human-queue
entry of the composited-frame tier currently has the same name/reason as the background tier — split them when there is a real case.

## D-036 · `--skip-g0`: drop G0, keep G1 — for real gems-cutout renders before G0 understands `lines`
**2026-09-22**
Phase 4 (G0 speaker labels + rewriter splitting `lines`) waits for the session currently editing `comply/` to commit; the pipeline rejects G0
for scripts with dialogue so as not to pay for an LLM and then break at the rewriter. To do a real phase 5 render, add `--skip-g0`: it still
builds the screening deps, skips `gate_script.run`, runs G1 with all three tiers (assets, background, composited frame) and records screenings.
`gate_status.g0_passed` stays `false` so G2 blocks publishing, as with `--skip-gates`; it differs from `--skip-gates` in that images are still
checked and the `asset_check` thresholds get calibrated through the real gate. `--skip-g0` scripts are written and read by a person
(law 1 unchanged: the machine never passes anything on its own). *Reconsider if:* phase 4 is done → drop the flag or turn it into an error.

## D-037 · Cut-out rig from ONE rig image; Python renderer for the character layer, ffmpeg composites the scene
**2026-09-22**
A gems-cutout character is no longer N monolithic pose images but one "rig pose" image (arms and legs spread, not
occluding each other) + one vision call returning keypoints and the mouth anchor. `animate/rig.py` assigns each alpha pixel to the nearest bone
(Voronoi by segment, with `weight`), expands by `joint_overlap_px`, despills edges; a pose is a set of joint angles in
`config/rig.yaml` (the old `POSES` map 1:1, plus `flying` for bird). `motion.py` adds layers: base pose + tween,
movement with phase by distance travelled (feet do not slide), breathing, talking/listening gestures, old effects; `puppet_render.py`
draws an RGBA PNG sequence at 12 fps (from 2026-09-24/D-042: 25 fps, equal to `render.fps`, no more ffmpeg frame holding)
with bicubic affine (sub-pixel), the mouth a child of the head. `compose.py` only overlays
the PNG sequences on the background then applies `perspective` — still one `filter_complex` per scene (D-035), assemble unchanged.
Reason: ffmpeg `overlay` rounds pixels and cannot nest rotations; AI video for characters remains rejected
(07-MOTION). Image cost drops (1 image + 1 vision/character). Deterministic: crc32 for choosing gestures/breathing phase.
**Measured:** shake `rate_hz` 5 (12 Hz aliased to 0 at the then 12 fps — avoid; at 25 fps since D-042, the alias
threshold is 12.5 Hz, `rate_hz: 5` is still below it so it is still always 0, see `config/rig.yaml`); bird blends
into the `flying` pose using BLEND over
`tween_s`, no snap; facing follows the direction of travel unless `facing` is declared explicitly (`motion.facing_left_for`);
`sequence_key` includes the hash of the rig meta's `extra` + `rig.yaml` + the keyed mouth cells (changing keying/joints is a cache
miss); the fallback ground (`Ground.default`) is never cached. `build_puppet` ≈ 4.5 s per (character, flip) at
1024² (91% in the `MaxFilter` edge dilation). The stub humanoid's alpha covers 15.7% — just above the 15% floor of `pose_alpha_min`.
**D-042 update (2026-09-24, stub rig):** the figures "puppet render ≈ 97 ms/frame at 1296×2304; stub 3-scene story
68 s total" above are OUTDATED after cast shadows, but the re-measured figures are NOT of the same subject, so they cannot be compared
absolutely with the old ones: the old figure (97 ms/frame) was measured on a REAL PUPPET (full human rig) at an output frame of 1296×2304;
the new figures (25.6 ms shadow off / 44.2 ms shadow on per frame) were measured on the STUB RIG (simple shapes used for tests)
at a different size, not recorded at the same time as the old 97 ms. The **trustworthy part, measured on ONE and the same
subject**, is the internal ratios of the new measurement itself: shadow on/off ×1.73 per frame; larger sequence box 775,620
→ 1,129,388 px (×1.46, leaving room for the shadow area). The sentence "total cost ≈ 3.6× the time and ≈ 3× the PNG bytes per sequence
compared with BEFORE the `motion-grounding` branch" has been RETRACTED (review round 2, item 7): it multiplied ×1.73 (stub rig) by
×2.08 frame count (12→25 fps, measured on a real puppet, D-042 item 1) — two ratios measured on two different subjects,
so multiplying them is meaningless. A trustworthy total cost needs 1.73×/1.46× re-measured on the real
PUPPET itself at 1296×2304, not the stub rig.
**Added 2026-09-22 (end-of-branch review):** `x`/column is the **figure centre** (alpha bbox), not the root pivot — the wolf's
pivot is at the shoulder so its body was off by 2/3 and overflowed the edge; the rest centre and `walk_to_*` target column are clamped into
the camera window at `zoom_min`
with a 16 px margin (`motion.EDGE_MARGIN_PX`), walk_in/out still take the whole figure off canvas. Height is multiplied by `body.height_mult`
(`rig.yaml`: quadruped 0.55, bird 0.25 relative to the human table). The sequence cache key hashes the BYTES of rig.png + mouth cells (not
mtime); `puppets/` is deleted after compose unless `KEEP_PUPPETS=1`; `gate_assets` records `rig: v<version>-<sha1 rig.yaml>`.
*Reconsider if:* Gemini cannot draw the rig pose reliably (check_rig "limb gap" often fails beyond `max_attempts`)
→ consider a two-step prompt (sheet → rig) or a human-drawn rig image; render > 15 s per character per scene →
lower `rig.fps` or cache the scaled parts.
*Reconsider if (open):* a quadruped at `near` depth is ~1900 px wide on a 1296 px frame — a width cap is needed
in `layout.py`; `ground_fn` fixes the pose at planning time so `sitting` via `actions` mid-scene
still stands on the ground instead of getting onto the surface — the ground needs re-reading by pose at each mark; `render_all` does not
cancel scenes still queued when one scene fails.

## D-038 · Ground anchoring by vision; on failure fall back to a fixed grid, not fail closed
**2026-09-22**
One vision call per background × format returns `horizon_y`, a `floor` polygon, `surfaces` (bed/chair/rock/table); cached in
`bg_XX.ground.json` keyed by the background sha1. `layout.py` places feet on the floor at column x, height by perspective (1 at the
bottom edge of the floor → shrinking towards the horizon, clamped to the `layout.height` table), `sitting`/`lying` go onto surfaces; when walking,
the root follows `ground_fn(x)` frame by frame. Vision failure or bad geometry → `Ground.default()` (horizon 0.45,
floor the bottom 40%) with `fallback=True`, a warning and `render_log.ground_fallback` — this is layout, not
screening, so it does NOT block (unlike rig keypoints: missing → fail closed, D-034). Ground JSON does not go through the rubric.
*Reconsider if:* vision returns systematically wrong floors (characters standing on walls) → add a composited-frame check tier comparing feet
with `floor`; parallax should be derived from `y_feet` instead of `depth`.

## D-039 · Ask for keypoints as `{x, y}` objects; on a bad anchor, re-anchor instead of generating a new image
**2026-09-23**
The first real gems-cutout render stopped at the G1 asset tier: all 4 rigs failed, 3–6 keypoints per character
"outside alpha". Re-measuring the distance to the nearest opaque pixel after swapping `(x, y) → (y, x)`: `ba` 4/4
points and `soi` 3/3 points went to exactly 0.0 px — the model returns `[y, x]` for some joints because the schema is a 2-number array
with no axis names. A/B on 4 real rig images (no new images generated), asking again with an `{"x":…,"y":…}` object
per joint + stating the axis direction: the number of off points went 4/6/3/3 → 0/0/2/0 with the SAME `gemini-3.5-flash-lite`
(D-031 unchanged, no model change). So: `rig_schema` uses named-axis objects for every joint and
`mouth_center`; `rig_anchor_prompt` states that the origin is the TOP-LEFT corner and the direction each axis increases.
`ANCHOR_VERSION` (constant in `gems_assets`) goes into `rig.json`, the manifest and G1's `model_version` — changing how we
ask makes old rigs cache-miss by themselves, no manual deletion, and screenings records are reproducible (law 7).
Also: on a failure due to ANCHORS ("outside alpha", "missing keypoint",
"near/far shoulders swapped") `gate_assets` calls
`reanchor_rig` — asking vision again on the same old `rig.raw.png` (`raw_sha1` unchanged) — instead of paying for a
new image; failures due to the ARTWORK (alpha coverage, touching edges, colour count, limb gap) still regenerate the image. Each rig is re-anchored only
ONCE per run: a second bad anchor means the drawing is what has to change.
For the same reason, `generate_rig` with `force=False` re-anchors the old image BEFORE entering the ladder: a cache miss due to
stale anchors (new `anchor_version`, `rig.yaml` changed the keypoint set, `raw_sha1` mismatch) does not mean the drawing
is broken — otherwise one `ANCHOR_VERSION` bump would redraw every rig of every story. Generate a new
image only when no usable image is left (missing file, unreadable image, or the old image was drawn for a different `body`) or
when `force=True`. A vision error on this path → `ProviderError` propagates (fail closed), it does NOT fall through to buying an image.
*Reconsider if:* systematic off points persist with the object schema → ask one joint per call (more expensive) or
switch to a stronger model; or if "limb gap" does not drop after tightening the pose prompt → multiple rig pose images are needed
instead of a single one.


## D-040 · Measure the leg gap at the shin; body `humanoid_robe`; relax the shoulder check for front-facing art
**2026-09-23**
The second real render (after fixing anchoring, D-039): anchors were clean (0 off points) but all four rigs still failed
`check_rig`. Re-measuring each reason: arm/torso passed after tightening the prompt (`co-be` 52% empty, `tho-san` 49%,
previously 0%), while `thigh_near/thigh_far` was 0% on all three human characters — including `co-be` (knee-length skirt,
**bare shins clearly separated**) and `tho-san` (coat past the hips, **the two boots clearly separated**). The midpoint between the two
thighs is where the legs are closest and is almost always covered by skirt/coat: the check was in the wrong place, not the drawing.
So: `humanoid.gap_pairs` measures at `shin_near/shin_far` (below the knee) instead of `thigh_near/thigh_far`;
`_RIG_POSE["humanoid"]` also asks for a gap at the SHINS, the exact place scored. `quadruped` (front/back near
legs) and `bird` (wing/body) unchanged. The `_gap_fraction` algorithm is unchanged.
For a character wearing an ankle-length dress (`ba`), the legs **do not exist as parts** in the drawing — rigging thigh/shin
invents a structure the drawing does not have, and every leg-gap measurement is meaningless. Add a fourth body
`humanoid_robe`: the lower body is ONE `skirt` bone (`hip → hem`, weight 1.5) swaying ±6° when walking, plus two
small `foot_near`/`foot_far` (children of `skirt`) in antiphase ±12°; keypoints drop `knee_*`/`ankle_*`, add `hem`,
`foot_near`, `foot_far`; `gap_pairs` is just `[forearm_near, torso]`. Arm/head bones and all of `layers`
are copied VERBATIM from `humanoid` so that `layers.talk.gestures` (pointing to `upper_arm_near`, `forearm_near`…) and
`motion.py` run exactly the same — `plan_char` only uses `body.cycles[body.locomotion].keys` so no code change is needed.
At the same time, `check_rig` only reports "near/far shoulders swapped" when `shoulder_r.x − shoulder_l.x > shoulder_min_dx_frac ×`
alpha bbox width (0.08, in `style.yaml`): a nearly front-facing drawing has two symmetric shoulders, a few pixels of difference is
vision noise, not a near/far mix-up — previously `shoulder_l.x <= shoulder_r.x` also blocked two shoulders
with equal x. The new threshold goes into G1's `model_version` (`-sh0.08`) like every other threshold (law 7).

**Added after the third real render:** relaxing the threshold was still not enough — `tho-san` and `ba` still failed
"near/far shoulders swapped" (170 px apart). The root cause is not the threshold but the QUESTION: `_KP_LABELS` asks vision which is
the "shoulder near the camera", while in a front-facing drawing both shoulders are EQUALLY far from the camera — the question has no
answer, so the model assigns by image left/right. Near/far in this system is really a concept of **draw order (z)**,
not anatomy, so it must be derived from the geometry we already have, not bought with a vision call. From now on:
`_KP_LABELS` asks paired joints by IMAGE HALF (`_l` = the stroke on the RIGHT half of the image, `_r` = the left half) — the question always has an answer;
and `gems_assets._enforce_near_far` RE-ENFORCES that convention after normalisation: in each limb chain
(`shoulder→elbow→wrist`, `knee→ankle`), if the first deciding joint has `_l.x < _r.x` then swap the WHOLE chain
`_l`↔`_r` (swapping a single joint would twist the bone). The deciding joint is the first joint in the chain whose two sides have different
x (knees with equal x → look at the ankles); if all coincide then either assignment is equivalent, leave it. A body without
`_l`/`_r` pairs (`quadruped`, `bird`) or missing a chain (`humanoid_robe` has no knee/ankle) skips
that chain. `ANCHOR_VERSION` → 3 (changing how we ask ⇒ old anchors cache-miss, `generate_rig` re-anchors the old image rather than
buying a new one). The "near/far shoulders swapped" check in `check_rig` and the `shoulder_min_dx_frac` threshold are REMOVED: the invariant is now
enforced at the anchor so it cannot be violated, keeping it would only be an always-green gate. `ANCHOR_REASONS` shrinks accordingly.
*Reconsider if:* "limb gap" at the shins persists for trousered characters → the 30% threshold is too high for a 3 px band,
lower it or measure several slices; or if `humanoid_robe` walking looks like "sliding" (the dress has no step) → add a
hidden leg bone under the hem instead of only swaying the skirt piece.

**Added after the fourth real render:** the background band was still wrong for the `forearm_near/torso` pair even though measured at the right place
(forearm, not shin) — the grandmother (`ba`, `humanoid_robe`) failed "limb gap" four times in a row (0%, 22%,
4%, 0%) although both arms were clearly spread, with background visible behind. Reason: the background band takes the point between the
MIDPOINTS of two bones and runs
across whatever lies in between — for legs the two thighs/shins are almost always parallel, so the band cuts exactly where the
skirt covers; for arms the band direction depends on the ARM ANGLE (arm raised sideways, arm down, arm pointing… each pose gives
a different band direction) and can cross the dress/cloak flap in the middle without touching the arm or torso at all — the measurement
did not measure what needed measuring. The right invariant for arms is not "there is a gap on a fixed band" but "is the limb
pressed against the body": measured on four real rigs with `|dilate(mask_a) \ mask_a ∩ mask_b| / |dilate(mask_a) \ mask_a|`
after `rig.partition` (the shared boundary of the two masks), results fall neatly within 0–20% for all human/quadruped
characters (`co-be` 17/0%, `tho-san` 11/16%, `ba` 0/0%, `soi` — front leg/body 20%, tail/body 12%) — very
different from the background band, which was effectively random by angle. From now on the two measurements are split by the invariant each can measure:
`gap_pairs` (3 px background band, measuring SEPARATION of two limbs) is kept only for pairs where "the distance between two bones is stable
across poses" holds — shin/shin (`humanoid`), near front/back leg (`quadruped`); removed from
`humanoid_robe` (no pair left, legs already not measured since the original D-040) and removed from `bird` (`wing/body` moved
to touch). `touch_pairs` (shared boundary after partition, new threshold `limb_touch_max_frac` = 35% —
margin over the measured 0–20%, still catching the ≥ 50% pasted-flat case) takes the arm/torso pairs: `humanoid`
and `humanoid_robe` are `[forearm_near, torso]` + `[forearm_far, torso]`; `quadruped` is `[front_near, body]`;
`bird` is `[wing, body]`. The two measurements complement, not replace, each other: `check_rig` runs both, independently.
`gate_assets._version` adds `limb_touch_max_frac` to `model_version.asset_check` (law 7).
*Reconsider if:* `touch_pairs` wrongly catches a genuinely valid arm pose (e.g. arms held in front of the chest) → 35% may still be
too low for that pose, consider a per-pose threshold instead of one constant for all `poses`.

## D-041 · Art prompts must not ask for what the ruleset forbids; mouth cache keyed by prompt hash
**2026-09-23**
The fifth real render: it passed the whole G1 asset tier (background, rig, mouth), got through TTS, puppet compositing and ffmpeg —
then was blocked at the G1 composited-frame tier, scene 3: `vlm_defect / image_prompt_hard_block: fangs_drool` — the wolf
baring sharp fangs. Inspecting `assets/chars/co-be-quang-khan-do/soi/mouth_C.png` and `mouth_E.png` (half-open/wide-open
mouth shapes) confirmed it: both draw sharp white fangs. The rubric is right — the young-age ruleset forbids fangs
on fierce animals on purpose, not a scoring error. The root cause is in our own prompt: `style.yaml
styles.gems-cutout.mouth_suffix` says outright "each cell is ONLY a tightly cropped mouth — lips, **teeth**, tongue
and a little skin around the mouth" —
with a wolf, "draw teeth" is almost certain to produce fangs. Do not edit the `rubric`
or `config/rules/` (law 6, the gate is right); fix what we wrongly ask for: remove "teeth" from the list of things to draw, replace it with
"lips and the dark inside of the mouth"; add an outright ban "NO fangs, NO bared sharp fangs, NO drooling,
NO blood — even for fierce animal characters; animal mouths stay gentle and rounded" — applied to EVERY character
including fierce animals, not just people. `ladders.mouth` rung 1 (currently only simplifying the shape) is changed to
restate the fang ban instead of only reducing detail — the reason for blocking is CONTENT, and reducing detail does not
fix wrong content.
The general lesson, not just about mouths: an art prompt that asks for something `config/rules/` (G0/G1 rubric)
forbids is a bug in the PROMPT, not in the rubric — never loosen the rubric to "let through" what we accidentally drew.
Changing the prompt wording must also make the cache notice it, like `ANCHOR_VERSION` for rigs: the mouth manifest
(`generate_mouths`, `storyforge/produce/gems_assets.py`) now records `manifest["mouth"]["prompt_sha1"]`
= the first 8 characters of the sha1 of `mouth_prompt(look, gems, palette)` at RUNG 0 (empty ladder/note — safe
escalation must not delete its own cache); hash mismatch (mouth_suffix just edited) → cache miss, log a
warning, regenerate — no need to delete `assets/chars/` by hand. `gate_assets._version` adds the key `mouth_suffix` =
the hash of `gems.mouth_suffix` itself (not a per-character hash like the manifest — `_version()` is
shared by one screening round covering many characters) so `screenings` records distinguish before/after
the wording fix (law 7).
*Reconsider if:* another style/character legitimately needs "draw teeth" (e.g. a human character smiling with
teeth, not fangs) → consider allowing "teeth" when clearly not a fierce animal, instead of a global ban;
or if images with fangs still get through after this fix → the G1 frame-tier rubric needs the keywords `fangs`/`nanh` added to the
detection list instead of relying on the prompt alone.

## D-042 · motion-grounding branch: rig at 25 fps 1:1, stance-foot pinning, idle layer, cast shadow, lazy floor, horizontal demo
**2026-09-24**
Six decisions of the `motion-grounding` branch (ground contact + walking for the cut-out puppet), settled together because they
serve one goal: standing/walking characters look "alive" and their feet do not drift off the ground.

1. **The rig runs at exactly 25 fps, equal to `render.fps`** (previously 12 fps, with ffmpeg holding frames "on twos/threes" up to
   `render.fps` = 25 — see D-037). `config/rig.yaml: fps: 25` and `test_rig_fps_matches_render_fps` guard
   these two values staying equal. Reason: a non-integer ratio (12 into 25, ≈2.083) makes ffmpeg hold frames on an
   uneven rhythm (2,2,…,3 repeating) — visibly jerky in fast motion (swinging thigh, waving hand). 1:1 removes
   the frame-holding layer in `compose.py` altogether (no more "on twos/threes" — fix C1).
2. **Stance-foot pinning by FK every frame, replacing `cycles.*.root_bob_frac`.** The old root bob constant (`root_bob_frac:
   0.015` → 13.5 px peak-to-peak, measured by regression) was an approximation not based on real geometry: a correct bob must DEPEND
   on the actual thigh swing amplitude of `cycles.walk.keys`, not on a separate config constant. `motion.py`
   now runs `rig.fk_matrices` every frame to find the lowest limb tip (`body.foot_bones`), compares it with the same
   computation on the BASE pose (before adding cycle/idle/talk), then shifts the root by exactly that difference — measured real
   bob amplitude when walking ≈ 64.4 px (≈ 8% of rig height, ~5× the old constant, `test_walk_root_bob_characterises_current_state_not_visually_confirmed`).
   Side effect (A1, found in the end-of-branch review): `torso_sy` (breathing) scales around the ROOT pivot while
   `thigh.from == hip == torso.from`, so unless separated, breathing stretches/shortens the legs too — measured, the
   bottom of the figure oscillated −5.7 → +4.3 px around the ground with the breathing rhythm. Fix: `rig.fk_matrices` takes an additional
   `no_scale_bones` (the bone chain from root down to `foot_bones`), torso_sy does not propagate there; head/arms still bob
   with the chest as before. After the fix: the bottom of the figure sticks to `contact_y` with a measured error of 0.0 px over a whole
   breathing cycle (`test_standing_character_bottom_edge_stays_pinned_to_ground_across_breath_cycle`).
3. **Idle layer: standing still is still "alive".** Before this branch, a character neither moving nor speaking stood
   absolutely motionless for 8.9 s of a 12 s scene (measured by regression). `layers.idle` (rig.yaml) adds three out-of-phase channels
   (weight shift `sway_deg`, gentle arm movement `arm_deg`, head turn `head_turn_deg`), off while walking (the step cycle
   handles that), fading smoothly (cosine flank following `talk_env`, no step jump) while speaking. Applied to all four
   `body` types (humanoid/humanoid_robe/quadruped/bird), including a PERCHED bird (env=0, `flap` does not run so wings need
   their own idle).
4. **Cast shadow under the feet (`ShadowCfg`, `puppet_render.shadow_matrix`).** Squash (`squash: 0.18`) + shear
   (`shear: 0.55`) around `contact_y`, filled with ONE flat colour (from the story palette) at a fixed `alpha: 0.30` —
   still within `style.yaml`'s "no gradients, no volumetric shading" rule because this is a CAST shadow. Added in
   `render_frame` (not in assets, G1 untouched). Measured cost (stub rig): shadow off 25.6
   ms/frame, shadow on 44.2 ms/frame (×1.73); larger sequence box (775,620 → 1,129,388 px, ×1.46, leaving room
   for the shadow area). A3 (end-of-branch review) adds `shadow.enabled: bool = True` so it can be turned off by config
   (no code change) when a particular story does not suit shadows; A4 clamps `shear` to `[-3, 3]` (values outside that
   range produce meaningless giant boxes).
5. **`LazyFloorError` + `GROUND_PROMPT_VERSION`: a walkable floor is required, not just requested.** Vision often
   returns an axis-aligned rectangle covering almost the whole frame instead of following the real path. `validate_ground` now
   CATCHES that case: floor ≤ 5 vertices, every edge deviating < `LAZY_EDGE_TOL` (tightened to 0.5° — the old 3.0° also caught mildly
   perspective floors that are valid, an edge deviation of ~2.9° was measured on a real floor) from horizontal/vertical, AND area >
   `LAZY_FLOOR_AREA` (0.55 of the frame) → `LazyFloorError` (subclass of `ValueError`, every old `ValueError` handler
   works unchanged). `load_or_build` asks vision again EXACTLY ONCE with a stronger note before giving up and falling back to
   `Ground.default(fallback=True)` — this is layout, not screening, so it does not fail closed. The cache is
   double-keyed `(bg_sha1, GROUND_PROMPT_VERSION=2)` — changing the prompt/laziness rule without changing the background still has to ask
   again and not reuse the old cache.
6. **Demo default changed to `horizontal`** (`config/style.yaml: default_formats: [vertical] → [horizontal]`
   — `scripts/render_one.py --lang` already defaulted to `vi`, nothing else to change). Horizontal is the format
   used for visual review while developing the branch. Side effect (A2, end-of-branch review): tests in
   `tests/test_render_e2e.py` that do not pass `--format` implicitly assumed the default was `vertical`/(1080,1920)
   — changing the default made 9+ of them silently use the WRONG directory/size without anyone seeing, because the whole file is skipped on machines
   without ffmpeg; fixed by deriving `fmt`/size from `load_style().default_formats[0]` instead of hard-coding
   (see B1 in `.superpowers/sdd/final-fix-report.md`).

**Measured (addition, end-of-branch review 2026-09-24):** `off_canvas_frac` (the walk_in start point outside
view) lowered 0.1 → 0.04 — at 0.1, the VISIBLE fraction of the walk, computed with the real config geometry, was only 84.4–95.6%
depending on format/column (worst: vertical left/right 84.4%), below the spec's 90% target for the vertical format (TikTok/
Shorts). At 0.04: every format × column combination reaches ≥ 92% (worst: vertical left/right 93.1%), and characters still
start COMPLETELY out of frame (half_w already handles "touching the edge", off_canvas_frac only adds margin).
*Reconsider if:* the `foot_bones` of a new `body` are not direct children of root or of a single
chain (e.g. a two-level branch) → `rig.leg_chain_bones` still walks back up `parent` so it remains correct, but a dedicated
test case for that shape should be written; `LAZY_EDGE_TOL=0.5°` catches another valid perspective floor → re-measure that case's real edge
deviation before loosening (do not guess); `default_formats` changes again → rerun a
`b1_static_check.py`-style check (see final-fix-report.md) before trusting that `tests/test_render_e2e.py` is still right.

**Review round 2 (2026-09-24) — `off_canvas_frac` is not enough when the camera PANS, the pan amplitude must be added:**
The figures above (0.1 → 0.04, ≥ 92%) are only right for a `hold` camera (window stationary at `zoom_min`) — the invariant
"walk_in/walk_out start/end COMPLETELY out of view" does not automatically hold when a scene is `pan_left`/
`pan_right`: the camera window drifts a further ±`pan_frac·(CW−W)/2` around that position (`presets._pan_x`), and the character
layer also shifts by that layer's parallax factor (`compose.py` adds −(parallax−1)·offset(t) to x).
A reproducible failing case: scene `pan_left`, character `walk_out_left`, vertical format, layer `mid` — at t = vlen
(window panned fully left), the old mark (STATIC window) put the figure edge at x ≈ 69.6 while the left edge of the
PANNED window was only at x ≈ 43.2 → ~26.4 px exposed; the horizontal format exposed up to ~84 px (`test_off_x_adds_pan_amplitude_when_camera_does_not_hold`,
`tests/test_motion.py`). `sequence_box` does not cut that part (it clamps `x0 = max(0, …)` so the PNG sequence still draws all of it).
**The correct criterion is always the FIGURE EDGE (± half_w) against the PANNED camera window — not the character centre/pivot against
the canvas** (the canvas is only storage, not the view; mistaking it for centre/canvas is exactly the old kind of bug that
`off_canvas_frac` (item A2) avoided for the `hold` case, but it did not yet account for a window that is still moving).
Fix: `motion._off_x` takes as its mark the WIDEST window the scene will sweep, by adding `pan_margin =
pan_amp · parallax_layer / 2` to the existing margin (`off_canvas_frac · height + half_w`), with `pan_amp` =
`presets.pan_amplitude_px(camera, output, canvas, cam)` (0 when `hold`) and `parallax_layer` =
`acfg.parallax[ch.depth]` of that character (the `near` layer moves faster than the window so it needs a larger margin than
the `far` layer) — computed in `puppet_render.render_scene`, passed down to `plan_char(..., pan_margin_px=...)` →
`_path` → `_off_x`. Applied ONLY to walk_in/walk_out points, NOT to `_fit_x` (clamping rest centre/target column) — that
is a different bug that predates this branch, outside the scope of this fix.
*Reconsider if:* a new pan camera type is added (e.g. vertical pan) → `pan_amplitude_px` currently only computes the X-axis amplitude,
it must be extended to the Y axis before using `pan_margin` for that camera.

**Noted (review round 2, not fixed):** a standing `quadruped` still has ~3 px of jitter at the bottom of the figure (the other three `body` types measure
0.00 px). Cause isolated: NOT breathing (forcing `torso_sy = 1.0` still leaves 3 px) but idle sway
rotating `root` — valid by design (a rotating root still propagates down to the legs, `no_scale_bones` does not block it because that
only blocks SCALE, not rotation), plus the gap between the leg bone tips and the real bottom of the alpha bbox of the
`quadruped` rig. Predates this review, not measured on a real render (only on the test rig). Recorded so that the next real
render has something to compare against if the jitter shows in the video.

## D-043 · The front axis of the 3D rig is −Y; the "rig faces right" convention belongs to the 2D rig and is not carried into `stage/`
**2026-09-25**
The first real render of the 3D stage (Step 0-bis, placeholder characters) failed the §6.4 threshold on
`foot_slide_px`: 115.84 px (`co-be`) / 142.99 px (`soi`), needs < 2.0. The other two thresholds PASSED
(`stride_ratio` 0.449/0.485 ≥ 0.35; `wrist_std_ratio` 0.072/0.066 ≥ 0.04), so the `walk` clip and the
`talk_*` clips themselves are not broken — only the direction is wrong.

Measured on Blender 4.5.14, `facing_deg = 0`, character placed at y = 4.60:

| | measured | |
|---|---|---|
| `co-be_mouth_A` | y = 4.494 | face on the **front** side |
| `co-be_back` (back accessory anchor) | y = 4.678 | back on the **rear** side |
| leg swing amplitude | y: 0.494 m; x: ≈ 0 | legs swing in the **Y–Z** plane |
| stance foot (z ≈ 0) | y 4.875 → 4.600 | moves **−Y**, i.e. the body moves **+Y** |

The rig's face direction is **−Y** but the `walk` clip pushes the body towards **+Y** — opposite to its own face direction.
The stance foot therefore drifts in the SAME direction as the root instead of the opposite direction, sliding exactly 2× the stride per cycle: measured
0.448 m in 6/14 frames of the stance phase → 1.04 m per loop ≈ 2 × 0.494; times 258 px/m at depth 4.60 (already divided
by `canvas_scale`) = 115.8 px, matching the number reported by `measure_stage.py` exactly.

**Root cause: `BONES` in `storyforge/stage/figure.py` carries TWO front axes 90° apart.**

- Following **+X**: the Python FK model (`_rotate_xz`, `_leg_rest_vectors`, `_leg_toe_x`, `walk_stride_m`) computes
  stride in the X–Z plane, and the tips of `foot_r`/`foot_l` point towards +x. The comment there gives the reason as
  'the "rig faces right" convention'.
- Following **−Y**: the mouth is placed at negative y, the `back` anchor at positive y, `plan.py` maps `facing_deg` with exactly that
  assumption, `mouth.py` rotates the mouth plane so its normal faces −y. And the leg bones in Blender rotate around the local
  X axis (local X coincides with world X) so the legs REALLY swing in the Y–Z plane — i.e. following this group.

The "rig faces right" convention belongs to the **2D cut-out rig** (`storyforge/animate/rig.py`, `motion.py`): there
a character is a picture and +x is "facing right on the canvas", an IMAGE SPACE convention. It
never had a decision entry — only a bullet in `CLAUDE.md`. Carrying it onto the 3D stage,
where the camera looks towards +y and character faces turn towards −y, is exactly where the two front axes came from. (The comment in
`figure.py` even cites it as "see pitfall D-039", but D-039 is about asking for keypoints as
`{x, y}` objects — wrong in both the number and the system.)

**Decision: the canonical front axis of the 3D rig is −Y.** Everything in `storyforge/stage/` must follow it;
the "rig faces right" convention remains in force for `storyforge/animate/` (2D rig) and does NOT apply to
`stage/`. −Y is chosen because four of the five places already follow it (face, back anchor, `facing_deg`, `mouth.py`), and
more importantly: the real Blender geometry already swings the legs in the Y–Z plane, so −Y is what is currently CORRECT, and
+X is what has to be fixed.

Follow-on work:
1. `BONES`: rotate the `foot_r`/`foot_l` tips from +x to −y (feet point in the face direction).
2. `_rotate_xz` → Y–Z plane; `_leg_rest_vectors`/`_leg_toe_x` read `(y, z)` instead of `(x, z)`.
   `walk_stride_m` keeps the same value (0.988965) because it uses `abs()` and the amplitude is equal whatever the
   plane — but it must be fixed so that it measures the RIGHT axis rather than being right by symmetry.
3. The helper of `tests/test_stage_figure.py::test_foot_does_not_slide_in_stance` simulates in X–Z;
   move it to Y–Z at the same time.
4. Fix the wrong comment in `figure.py` (drop the D-039 citation, point to this entry).
5. `measure_stage.py`: `stride_m` is measured with `p[0] - r[0]`, i.e. ONLY the world X axis. Checked: the wrist
   measurement (`wrist_std_ratio`) uses full 3D so it is fine, but stride is not — the leg swing axis in world
   space changes with `facing_deg` per scene, so the old version was right only BY CHANCE in scenes where the character walks across the stage
   (exactly scene 02 of the placeholder script, which is why it slipped through until now) and would read ≈ 0 in a scene where
   the character walks towards the camera, i.e. report a threshold failure for a normal gait. The legs swing along ONE
   horizontal straight line, so the true amplitude is the combination of both horizontal-axis amplitudes: `hypot(amp_x, amp_y)`. After
   the fix, `stride_ratio` of scene 02 reads 0.5105 / 0.4783 instead of 0.4443 / 0.4442 — the same gait, only
   the Y component was previously missed.

**NOT chosen: flipping the sign of the thigh angle in `_walk_leg_schedule`.** Tried and reverted: it brought
`foot_slide_px` down to 24.15 / 30.63 (~4.8× lower) but turned `test_foot_does_not_slide_in_stance` RED at
244.97 px, because that test simulates with Python FK in X–Z and is self-consistent with the OLD sign. The old sign is right for the
Python model, the new sign is right for Blender, neither is right for both — flipping the sign only moves the bug from one layer
to the other instead of removing the contradiction.

**NOT chosen: the reverse option (normalise everything to +X).** It requires rotating the mouth, the `back` anchor, the
`facing_deg` mapping and `mouth.py` again, i.e. changing four places that are right to suit one that is wrong, and still re-setting
the leg bone roll so the legs swing into the X–Z plane. More work, more risk, nothing gained.

**Measurements after the fix** (scene 02 of `examples/stage3d-placeholder.json`): `foot_slide_px`
115.84 → **24.15** (`co-be`) and 142.99 → **30.63** (`soi`), ~4.8× lower; `stride_ratio` 0.5105 / 0.4783;
`wrist_std_ratio` 0.0520 / 0.0709. `walk_stride_m` stays 0.988965 (magnitude unchanged, now measured on the right
axis rather than right by symmetry). The Python FK model and Blender now AGREE —
`test_foot_does_not_slide_in_stance` is green with the very signs Blender uses, the two-layer contradiction is gone.
`foot_slide_px` is STILL above the 2.0 threshold: unifying the axis is necessary, not sufficient.

*Reconsider if:* after unifying the axis `foot_slide_px` is still above the threshold — exactly as happened, the remainder of
~0.094 m has no explanation yet. Suspect already recorded: the LOOP JOIN of the NLA strip, because
forcing the action keyframes to LINEAR interpolation gave contradictory results (`soi` 30.63 → 5.53 but `co-be` 24.15 →
52.66), and the only difference between the two cases is that `co-be` runs 1.4349 cycles so it crosses the loop boundary while
`soi` runs only 0.7999 cycles so it does not. Also reconsider if real CC0 meshes (Steps 1–6) have a front axis other than
−Y — then the place to normalise must be the mesh import layer, not `figure.py`.


## D-044 · Every clip of the 3D rig is a COMPLETE pose, not a stack of offsets
**2026-09-26**
On the full Step 0-bis render, `idle` never returned the arms. Measuring `soi`'s bone angles in scene 02
(Blender 4.5.14, read through the depsgraph):

| t (s) | running clip | `upper_arm_r` | `upper_arm_l` | `torso` |
|---|---|---|---|---|
| 1.5 – 8.0 | `idle` | +4.5° | −4.5° | 0° |
| 9.0 | `talk_d` | −30° | −30° | −5° |
| 11.0 – 12.0 | `idle` | **−30°** | **−30°** | **−5°** |
| 14.5 | `talk_a` | −42° | 0° | 0° |
| 16.5 – 17.5 | `talk_d` | −30° | −30° | −5° |
| 18.5 | `idle` | **−30°** | **−30°** | **−5°** |

The character stays frozen in the pose of the PREVIOUS clip until another clip touches that exact bone. Even the
±4.5° at the start of the scene is left over from `walk` rather than real idle — meaning from the end of the walk to the end
of the scene, the character does not have a single frame in the rest pose.

The mechanism is just like the "base pose is authoring junk" bug fixed earlier, only at a different layer: an NLA strip in
`REPLACE` mode only overwrites the CHANNELS the action has. `POSES["idle"] = {"root": (0,0,0)}` produces a
3-fcurve action, so every other bone falls through to the track below — where the previous strip is still `HOLD_FORWARD`, keeping
its last pose. The previous fix
only cleared the armature's BASE POSE (zeroing `matrix_basis` after authoring actions); it cannot save the between-two-clips case,
because what leaks here is the previous strip, not authoring junk.

**Decision: actions generated for the 3D rig always key EVERY bone in `BONE_NAMES`.** `POSES` and
`TALK_GESTURES` are still written in the "only name bones that differ from rest" style for readability and easy editing — that is the SOURCE
form; but `_pose_keys` fills 0° for every unnamed bone, so the GENERATED form is a complete pose. A single
chokepoint (`_pose_keys`) serves `_walk_keys`, static poses and talk gestures alike, so there is no longer
any path that generates an action with missing bones.

**MEASURED consequences, not predictions — `foot_slide_px` changed in both directions:**

| | before D-044 | after D-044 |
|---|---|---|
| `co-be` | 24.15 | **47.22** (worse) |
| `soi` | 62.85 | **47.51** (better) |
| `stride_ratio` | 0.5105 / 0.4684 | 0.4477 / 0.4569 (still passes) |
| `wrist_std_ratio` | 0.0520 / 0.0764 | 0.0616 / 0.0724 (still passes) |

`co-be` got worse even though it has NO gesture clip — the reason is that `idle` now keys the legs too. Measuring the leg
motion around the `walk` → `idle` transition: the root stops dead at t = 1.64 s (x = −1.300) but the feet keep drifting
on the ground (z = 0) until t = 2.04 s — `foot_r` travels 0.21 m, `foot_l` travels 0.10 m. Times 225 px/m gives 47 px,
matching the measured figure exactly. That is when the pose blends from the last frame of `walk` (mid-stride) back to the rest
of `idle` (legs together): the feet DRAG across the floor.

Before D-044 the legs froze mid-stride so they did not drift — the metric looked better because the character did not move
at all, not because the gait was more correct. Both states are wrong; D-044 traded a FROZEN-POSE bug for
a FOOT-DRIFT bug, and the metric only now catches it because it is real motion visible on screen.

The right solution for this part is NOT in D-044: the `walk` clip must end with legs together (or
the transition must lift the feet) so there is nothing to drag. That is the same outstanding item as the
`foot_slide_px` remainder recorded in D-043, not a new debt.

**NOT chosen: inserting a "return to rest" clip between clips.** It adds a kind of clip that exists only to
compensate for a missing invariant, and any interval left uncovered produces exactly this bug again. Forcing every
action to be complete right where it is generated is cheaper and has no gaps.

**The transition has been HANDLED (2026-09-26), and the remainder is NOT there.** `char_path` now times the walking distance
so that the `walk` cycle stops exactly at the mid-stance mark (`WALK_END_PHASE = 0.25`, where `thigh_r`/`shin_r`/`foot_r`
are all 0 so the stance leg is already in the rest pose). Measured on two control plans differing only in that timing:
`foot_slide_px` 60.83 → 33.14 (45% lower). But splitting by INDIVIDUAL STANCE PHASE shows the transition was never
the main part: two ORDINARY stance phases during walking already slid 0.104 m and 0.103 m, the transition phase
0.222 m. Phase timing brought the transition phase close to the background level; that background of ~0.10 m per phase is what actually blocks the threshold.

Since the transition is now clean (the previous attempt was polluted by it), LINEAR interpolation for action
keyframes was tried AGAIN: 33.14 → **56.89**, WORSE. The interpolation hypothesis is decisively rejected, BEZIER restored —
do not try it again, and stop trusting the contradictory result recorded in D-043, which was measured on a transition that was still broken.

The remaining ~0.10 m per stance phase is a STRUCTURAL consequence: the root translates UNIFORMLY in time while the foot
follows `L·sin(θ)` — two different curves, and no choice of constant makes them cancel. Did
exactly what **D-042 item 2 ("Stance-foot pinning by FK every frame")** did for the 2D path: `build_scene.
pin_stance_foot` resets the root coordinates EVERY FRAME inside the `walk` window (pure math in `blender/pinning.py`,
testable outside Blender). The foot is rigidly attached to the root so `root = target − offset` finishes in one pass.

Measured result: inside the `walk` window, `foot_r` stays PUT at x = −1.144 throughout frames 50–58 while the root
goes from −1.439 to −1.309 — the measured stance phase slides **0.0002 m**, i.e. zero.

This part also forced adjusting `z`, and the reason is a GEOMETRIC LIMIT of the rig worth recording: in the rest
pose, the hip is at z = 0.624 m and the ankle at 0.060 m, exactly 0.564 m apart = thigh + shin — the leg is COMPLETELY
straight, with no knee-bend reserve left. To put the ankle 0.247 m forward while still touching the floor the leg would have to be
0.616 m long, 0.052 m short. So the foot MUST lift at both ends of the stride unless the root dips;
measured bob amplitude 0.0585 m (4.9% of height), the same order as the geometric figure above.

**But `foot_slide_px` only dropped 33.14 → 24.68, and the REMAINING part does NOT belong to `walk`.** Tracing
further: frames 60–70 the root is STATIONARY at −1.300 but `foot_r` drifts −1.156 → −1.366. That is when the character turns
to face the camera (`FACE_CAMERA_RAMP_S`). The foot is 0.169 m off the root; a 90° turn sweeps it up to 0.24 m —
matching the measured 0.21–0.22 m. This 0.222 m figure did NOT change across any of the earlier `walk` fixes, because it
never belonged to `walk`.

The two remaining parts, now separated: ~0.089 m because the foot is still moving sideways as it descends into the 2 cm zone of
`is_planted` (no deceleration before touchdown), and ~0.222 m because of the body turn. The second is a DESIGN
question, not a bug: a person turning on the spot DOES move their feet, unless the animation adds a turning
step. Either add that step, or have `measure_stage` subtract the turn from the measurement — this must be decided before
fixing, and that decision should state whether spec §6.4's definition of "stance foot slide" includes the turn
or not.

*Reconsider if:* real CC0 meshes (Steps 1–6) carry actions imported from glTF files — those actions are made by others
and do NOT go through `_pose_keys`, so this invariant does not automatically hold for them. At Step 1, check
every CC0 action for which bones it keys, and if some are missing decide again: fill them in on import,
or accept leakage between clips on the mesh path.

## D-045 · `foot_slide_px` does not count frames where the body is turning
**2026-09-26**
After stance-foot pinning (D-044), `foot_slide_px` was still 24.68 (`co-be`) / 47.49 (`soi`) against the threshold < 2.0.
Tracing showed most of it is NOT feet sliding on the floor but the turn to face the camera
(`plan.FACE_CAMERA_RAMP_S`): frames 60–70 the root is STATIONARY at x = −1.300 but `foot_r` still drifts
−1.156 → −1.366. The foot is 0.169 m off the rotation axis on the placeholder puppet, so a 90° turn sweeps it up to
0.24 m — matching the measured 0.21–0.22 m. `soi` is twice as high because it turns 270° → 0° and stands at `depth: near`
where px/m is 1.4 times larger.

**Decision: the turn does NOT count towards `foot_slide_px`.** Rotating a rigid body moves every point not on
the axis — a real person turning on the spot ALSO moves their feet, unless they lift and replace them. Spec
§6.4 measures "the stance foot stays still while the body passes over it", i.e. the TRANSLATION part. `stance.contact_stints`
therefore cuts the ground-contact phase at every frame whose `yaw` changes by more than `TURN_THRESHOLD_RAD = 0.001` rad (≈ 0.06°/frame):
small enough not to miss a real turn (the `FACE_CAMERA_RAMP_S` flank gives ~0.063 rad/frame, 63 times more), large
enough not to cut wrongly from floating-point error when facing is stationary.

Result: `soi` 47.49 → **1.65** — the first time all three §6.4 thresholds PASS (`stride_ratio` 0.4578,
`wrist_std_ratio` 0.0738). After removing turning frames, `soi` has no stance phase sliding more than 5 mm.

`co-be` is UNCHANGED (24.68), and its cause is something else — recorded so nobody goes hunting in the wrong place: the two
phases still sliding ~0.095 m are in frames 23–34 and 49–59, BOTH inside the `walk` window where stance-foot pinning
had already made the toe tip absolutely still. `measure_stage` measures the ANKLE (`.head`) while pinning holds the TOE
TIP (`.tail`); the foot is flat throughout stance so the two points must give the same result, unless that phase mixes in
SWING frames. The ankle at rest is 0.072 m high while the ground-contact tolerance is 2 cm, so when the swinging leg comes down
it enters that zone while still moving fast sideways.

*Reconsider if:* we want `co-be` to pass too → choose one of two, and that is a SEPARATE decision not yet
made: tighten stance-phase detection (add a near-zero horizontal velocity condition instead of looking at Z only), or have the swing
clip lift the ankle higher than `GROUND_CONTACT_TOLERANCE_M`. Also reconsider if later there are scenes where a character walks while
turning: then cutting by `yaw` would also discard the real translation within the same frame, and the measurement needs to separate
the two components instead of dropping the whole frame.

## D-046 · Detect the stance phase by geometry, not by velocity
**2026-09-27**
After D-045, `co-be` still had `foot_slide_px` = 24.68 while `soi` was down to 1.65. Both of the still-sliding phases of
`co-be` (~0.095 m) are inside the `walk` window, where `pin_stance_foot` had made the toe tip
absolutely still — so it is not a sliding foot but stance-phase detection catching the wrong thing.

Measuring `co-be`'s right ankle (`measure_stage` takes `.head` = ankle): frames 20→23 it flies from
x = −2.584 to −2.201, then from frame 24 it stays put at −2.11 (8 mm oscillation). The 23→24 step alone is
0.089 m — exactly the whole remainder. Frame 23 fell inside the "ground contact" zone (ankle z = 0.053, tolerance
2 cm) while the foot was still LANDING at ~2.2 m/s.

**Decision: tighten by GEOMETRY/POSE, not by velocity.** Add two rules to
`stance.contact_stints`:

1. **Drop the first frame of each phase** — that is the landing frame, not a stance frame. Losing 1/N of the
   sliding of an N-frame phase (N ≈ 12 at normal walking pace) is negligible compared with mistaking the whole
   touchdown for sliding.
2. **If the OTHER foot is lower, this is not the stance foot** — the weight-bearing leg is the lower one, the same
   rule `build_scene.pin_stance_foot` uses to pin the foot. Measurement and pinning are thus consistent by
   STRUCTURE rather than by coincidence. An archetype that does not declare `bones.foot_l` skips this rule
   instead of crashing — it is an extra tightening, not mandatory.

**Do NOT use a "small horizontal velocity" condition**, even though it would exclude exactly these frames: a foot that is
planted but SLIDING FAST would also be excluded, i.e. the metric would be blind to exactly what it was built to catch. Every rule in
`contact_stints` is therefore derived from geometry/pose, not from the quantity being measured.

Result — for the FIRST time the placeholder puppets pass ALL THREE §6.4 thresholds, exactly as the Step 0-bis checklist said they were
deliberately built to:

| | `foot_slide_px` (< 2.0) | `stride_ratio` (≥ 0.35) | `wrist_std_ratio` (≥ 0.04) |
|---|---|---|---|
| `co-be` | **1.45** (from 24.68) | 0.4481 | 0.0717 |
| `soi` | **1.16** (from 1.65) | 0.4578 | 0.0738 |

Checked that the metric is NOT blind: turning `pin_stance_foot` off entirely and re-measuring gives 17.07 / 20.94 (violation), turning it on
gives 1.45 / 1.16 (pass) — still 12–18× discrimination. `test_real_slide_in_stance_is_still_caught` locks
this in as a hard block.

*Reconsider if:* a later gait has a flight phase (both feet off the floor at once, e.g. running) → the
"other foot is lower" rule still holds but the "drop the first frame" rule will cut more than necessary because running stance
phases are much shorter. Or if `foot_slide_px` drops to ~0 in EVERY case including genuinely broken ones — then the filter
is overdoing it; rerun the pinning-off test above to check.

## D-047 · `wrist_std_ratio` measured in local space, both wrists, threshold recalibrated to 0.015
**2026-09-27**
This metric had NEVER certified what it claimed. A/B on the same scene 02 plan: `co-be` with 2
gestures read **0.0717**, and with gestures removed entirely still exactly **0.0717** — identical to four decimal places.
Split by interval, the `idle` interval (every bone at 0°, character motionless) had amplitude 0.0295,
LARGER than while walking (0.0265).

Two bugs stacked:

1. **Measured in WORLD space.** The wrist was computed as `wrist − root` without undoing yaw, so a body
   turn swept that vector and produced variance that had nothing to do with the arms. This is the THIRD time the same
   root cause appears in this batch — `foot_slide_px` had exactly it and was handled in D-045. Fix: rotate the vector into the
   character's local space (`limb.local_variance`).
2. **Only tracked the RIGHT wrist.** `TALK_GESTURES` has one-sided gestures (`talk_c` rotates only
   `upper_arm_l`), so `co-be` in scene 3 was assigned a genuine gesture and read 0.0000 — indistinguishable
   from a motionless character. And because `gesture_index` is a HASH function, getting a one-sided
   or two-sided gesture was random by name and line number: passing or failing the threshold became a LOTTERY. Fix: measure both wrists,
   take the one that moves more (`limb.largest_local_variance`). Take the MAX, not the sum — the threshold asks
   "is there a wrist reaching this amplitude", summing both sides would give symmetric gestures double credit without
   adding information about amplitude.

After the fix, the metric responds correctly: `co-be` scene 2 reads 0.0234 with gestures and 0.0094 with all removed;
`co-be` scene 3 went from 0.0000 to 0.0265.

**Threshold recalibrated: 0.04 → 0.015.** 0.04 was set while the measurement was wrong, so it was never calibrated
against anything real (the old measurement gave 0.0717 for a character STANDING MOTIONLESS). Six real cases, measured after
the fix (table kept in the code at `measure.WRIST_CALIB`):

| NO gesture → must fail | | WITH gesture → must pass | |
|---|---|---|---|
| scene 1 `co-be` motionless | 0.0000 | scene 2 `co-be` 2 gestures | 0.0234 |
| scene 2 `co-be` gestures removed | 0.0094 | scene 3 `co-be` 1 gesture | 0.0265 |
| | | scene 3 `ba` 1 gesture | 0.0279 |
| | | scene 2 `soi` 3 gestures | 0.0320 |

Threshold = GEOMETRIC mean of the two boundary cases (0.0094 and 0.0234) = 0.0148 → 0.015. Symmetric safety margin:
1.60× above the worst no-gesture case, 1.56× below the weakest with-gesture case. Two tests lock this table from BOTH
sides, so lowering the threshold to suit one side turns the other red.

Scene 02 (the scene the Step 0-bis checklist measures) now passes ALL THREE thresholds for BOTH characters.

*Reconsider if:* amplitudes in `TALK_GESTURES` change, or the script's pacing changes entirely (scene length, number of gestures
per scene) → RE-MEASURE the `WRIST_CALIB` table itself, do not tune the threshold by feel. This is a VARIANCE,
so it depends on both amplitude and the FRACTION OF TIME gestures take in the scene: a long scene with exactly one
short gesture reads low even though arm amplitude is entirely right. To remove that dependency altogether, switch to measuring
AMPLITUDE (largest distance between two wrist positions) instead of variance — a change of definition,
not done.

Noted, not fixed: `measure_stage` applies ALL THREE thresholds to every character in every scene, including scenes where the character
stands still — and a standing character can never reach `stride_ratio ≥ 0.35`. The checklist only measures
scene 02 so nobody has tripped on it, but running `measure_stage` on scene 1 or 3 will report a "violation" for a perfectly
normal scene.

## D-048 · Reduce `depth_m`/`columns` so characters are big enough; `foot_slide_px` depends on the NUMBER OF walk CYCLES, not only depth
**2026-09-27**
Step 0-bis of the GPU checklist ran for real for the first time on a machine with Blender (4904 s, 1076 frames, Cycles CPU).
All four observation criteria passed — feet really step, arms change pose, mouth shapes match cues, ink outline thin
1–2 px with no z-fighting. But checklist question 4 ("how big is the character") came back with an unusable
number: a `mid` character occupies only **16.9% of frame height** (1.16% of area), a fully open mouth shape
14 px = 0.7% of frame height. The whole 3D rewrite was born to show arms and legs clearly, and at that scale
nothing can be read.

**Changed `depth_m` 3.20/4.60/6.80 → 2.80/3.20/4.20 and `columns` ±1.30 → ±0.90.** Re-measured result: characters are
**25.6% / 22.5% / 17.3%** at near/mid/far; at `mid` it is 24.5% measured on a real frame (computed 22.5% for a
1.2 m figure, the extra is the ink outline and a head box taller than 1.2 m), pixel area **2.08×**.

**Adjust `depth_m`, NOT `focal_mm`** — even though in size terms the two parameters are interchangeable (40 mm at
2.6 m ≈ 70 mm at 4.6 m). Reason: `geometry.solve_camera` derives `pitch` from the background image's `ground.horizon_y`
and matches only the HORIZON LINE, not the angle of view. Changing `focal_mm` puts characters out of proportion with the trees/houses
in the background painting with nothing reporting an error — the stub background has no objects so it does not show, a real one does.
`camera_height_m` stays 1.55: it barely changes size, only shifts characters up and down in the frame.

**A WRONG constraint derivation was made and then corrected, recorded so nobody repeats it:** `plan.column_x` multiplies the column
by `Y / depth_m.mid` (`COLUMN_REF_DEPTH`), so a column is an ANGULAR position, not an absolute number of metres. Treating
it as fixed metres leads to the conclusions "±1.30 cuts off characters at `depth: near`" and "±0.85 cuts them too" — both
wrong. The old set satisfied both frame constraints; it was not broken, the characters were just too small. Both real
constraints are tightest at the NEAREST depth, but because a character's ANGULAR width grows as they come closer, not because
the column moves out. Measured on the new set: `left @ near` touches the left edge at x = 91 px / 1296; the smallest
`left`↔`center` gap is 53 px at `near` (measured in scene 03 as 179 px — wider than expected, because the 0.34 m half-width used
in the calculation included the wicker basket at its furthest swing).

**The real finding this time: `foot_slide_px` is a function of TWO variables, and we only knew one.** The prediction written
before running was that `co-be` would go up to ~2.06 px and exceed the 2.0 threshold (pixels/metre factor up 1.421× as `mid`
goes from 4.60 to 3.20). `soi` matched almost exactly — predicted 1.317, measured 1.3131. But `co-be` **DROPPED** to
1.2051. Cause: the narrower FOV pulls `_edge_x` closer, the entrance walk gets shorter, and
`_snap_walk_distance` snaps to a different multiple of the stride — 2.2252 m (2.25 cycles) becomes 1.2362 m
(1.25 cycles). Converted to physical sliding, everything matches:

| | depth | cycles | px/m | `foot_slide_px` | physical slide |
|---|---|---|---|---|---|
| `co-be` old | 4.60 | 2.25 | 254.8 | 1.4500 | 5.690 mm |
| `co-be` new | 3.20 | 1.25 | 362.2 | 1.2051 | 3.328 mm |
| `soi` old | 3.20 | 1.25 | 362.2 | 1.1581 | 3.198 mm |
| `soi` new | 2.80 | 1.25 | 411.7 | 1.3131 | 3.189 mm |

Sliding PER cycle is nearly constant — **2.53–2.66 mm/cycle** in all four cases — and it ACCUMULATES with
the number of cycles. `soi` keeps 1.25 cycles so it only takes the pixel magnification, as computed. `co-be` lost one
cycle, and that reduction outweighs the 1.421× factor.

So passing the threshold this time is **partly because the entrance walk is shorter**, not because the sliding got smaller:
2.25 cycles at `depth` 3.20 gives `5.690 mm × 362.2 = 2.061 px`, over 2.0. A scene with a longer entrance walk
would land right there.

*Reconsider if:* `foot_slide_px` fails in a scene with a long entrance walk. The 2.0 threshold was calibrated at
`depth` 4.60 and is the only PIXEL threshold of the three in §6.4 — the other two are ratios of character
height so they are immune to both depth and cycle count. Restating it as a ratio for consistency is
worth doing, but that changes the §6.4 acceptance criterion so it needs its own decision entry — NOT done.

Noted, not fixed: `characters.<id>.body` (`quadruped`, `humanoid_robe`, `bird`) is silently ignored
on the `--stage3d` path — grepping all of `storyforge/stage/` does not find this field anywhere, it is only
read on the 2D rig path (`pipeline.py`). On the 3D path `archetype` replaces it. Harmless in the placeholder round
(the script declares `archetype: placeholder` for all three characters so the wolf coming out human-shaped is intentional),
but this is a field the validator ACCEPTS while doing nothing.

## D-049 · Talk gestures on glTF meshes are COMPOSED onto the `idle` pose, not keyed to identity
**2026-09-28**
`build_talk_actions` (commit `103e697`) keyed every non-gesture bone to **identity**. On the placeholder rig,
identity is arms hanging, so nobody noticed. On the Kenney mesh `child_girl.glb`, identity is an
**A-pose with both arms out sideways** — it is the `idle` clip that lowers the arms (first frame of `idle`: `arm-left` −45° Z,
`arm-right` +45° Z). So every time a talk gesture fired, the character snapped back to the A-pose, including the arm the gesture
does not touch (`talk_c` rotates only the LEFT arm yet both arms went out).

**Base = first frame of the `idle` action; each bone is keyed `idle_quat @ gesture_quat`.** The gesture angle is then
"relative to where the arm normally hangs", independent of each rig's rest pose. D-044's COMPLETE-pose constraint
is kept: still key every bone and `location`, only the base changes (location taken from idle, not walk).
If the import has no `idle`, `SystemExit` — silently falling back to identity is exactly this bug.
Pure logic in `storyforge/stage/blender/talk_pose.py` (7 tests), the Euler→quaternion conversion checked against
`mathutils` on 200 random cases, maximum deviation 1.1e-7. glTF path only; `figure_builder` unchanged.

Measured on a quick 256 px plan (idle → talk_c → idle → talk_a): outside gestures the arms sit exactly in the idle pose in
every frame. **`wrist_std_ratio` 0.155 → 0.046.** The old figure was 3× higher largely because of the ±45° snap to the
A-pose — i.e. the metric was counting the bug itself. 0.046 is the real gesture amplitude, still 3× the 0.015 threshold.

*Reconsider if:* a mesh has an `idle` whose first frame is not representative of standing still (e.g. idle starts
mid-motion), or gestures are needed on a different base (`sitting`). Then the base must be the pose of the clip
in effect BEFORE the gesture, not a fixed `idle`. NOT solved: swing direction — `figure.TALK_GESTURES` angles
are around the X axis, while the Kenney rig's arms lower/raise around Z; a correct base does not make the swing direction correct.

## D-050 · Talk gesture angles declared PER archetype (`gesture_angles`), because the swing axis belongs to each rig
**2026-09-28**
After D-049 the arms sit correctly in the idle pose, but gestures still do not read as talking. `figure.TALK_GESTURES`
swings around the X axis — on the placeholder rig that is a swing in the visible plane, but on the Kenney rig (all bones
point +Z, arms raise/lower around local Z) it is a swing FORWARD/BACK towards the camera: from the front you only see the arm
getting a few pixels shorter.

**Add `ArchetypeConfig.gesture_angles`** (logical bone name → Euler XYZ degrees, composed onto idle), empty means
use the shared table. `child_girl` declares 4 gestures mostly around Z, signs inferred from `idle` itself (`arm-right`
+45° Z is lowered → raising the right arm is negative Z), with the same roles as the shared table: a) right arm beats time, b) right arm raised
high, c) left arm, d) both arms open + torso lean. Amplitude 25–45°, the scale of the shared table (28–55°).
Validator: exactly 4 elements (paired in order with talk_a..talk_d), every bone must be in `bones` —
unlike `map_gestures`, which skips unknown bones, because in a table written specifically for this rig an unknown bone is just a typo.

**Why not edit `TALK_GESTURES` or map axis X→Z automatically:** the shared table is what
`measure.WRIST_CALIB` (D-047) was measured on, changing it means recalibrating the placeholder path; and automatic axis
mapping assumes every mesh rig shares the same axis convention, while the axis convention is exactly what differs between
packs.

Measured on the same quick plan (idle → a → idle → b → c → d → idle, 320 px): `wrist_std_ratio` **0.048 →
0.083**; images clearly show the right arm raised in a/b (b higher), the left arm in c, both arms open in d.

*Reconsider if:* a new mesh archetype is added — it must declare its own `gesture_angles` and be checked visually, do not copy
the `child_girl` table. The 0.015 threshold is still the shared threshold, not calibrated separately for the mesh path.

Noted, not fixed: the tip of each `child_girl.glb` arm has a thin bar (≈98 faces, x < −0.30 m) present
in the original file, light grey. Its atlas column 3 is assigned to the same `shoes` slot (#1A1A1A), so it comes out as a
prominent black stick. Not a rig bug; it is a material-slot splitting debt (`atlas_columns` by column cannot separate
two parts in the same column).

## D-051 · Meshes with a painted-on mouth: measure the smile, repaint it skin colour, build mouth shapes in that spot
**2026-09-28**
The tier A render (`examples/stage3d-mesh.json`) answered §5 question 3 with **no**: viseme frames B
and C differ by exactly 0 pixels. `mouth.apply` only builds the mouth block from `figure["mouth"]` — which only
builtin characters have — so EVERY glTF mesh character rendered mute; the log had one warning line, the pipeline still
"succeeded". What looks like a mouth is a smile painted on the Kenney mesh.

**Measure, do not type by hand.** `ArchetypeConfig.mouth_decal` declares the mesh carrying the face and the atlas cells of the
painted eyes/mouth; Blender finds face islands of the same cell, picks the mouth island, measures width/centre in armature
space, then builds the six mouth shapes of `figure.MOUTH_SHAPES` to that width (protruding in front of the face by 1/10 of the
width to avoid z-fighting). Pure logic in `blender/mouth_decal.py` (5 tests, using female-a's real islands).

**Remove the painted smile** (repaint those faces with the `skin` slot) rather than covering it with the mouth block: that is exactly the
"detached mouth" bug of the 2D version recorded in the `mouth.py` docstring.

**Recognise the mouth via the PAIR OF EYES.** The first rule that comes to mind — "flat front-facing island, centred" — is WRONG
on `female-a` itself: the hair shares a cell with the eyes/mouth, and the fringe has centred islands flat in y (y = −0.208 and
−0.168). So the face plane is determined by a pair of mirror-symmetric islands (the two eyes), and the mouth
is the centred island on exactly that plane. Too few or too many candidates → `SystemExit`, no guessing.

**The Kenney atlas is 16 strips × 4 bands, not 8 columns.** Each colour family is two adjacent strips, and one "column"
of `atlas_grid: 8` merges two bands of different colours (e.g. purple and skin in female-b). `female-a` happens to separate by
8 columns; the other characters in the pack do not. `mouth_decal.grid` uses the real grid; `atlas_grid`
not changed yet (not needed for female-a) — that must be done before adding a second character from the pack.

Measured on a quick plan (idle, 6 cues B/C/D/E/F/C): 8 faces repainted to skin, mouth shapes 0.0897 wide at
(0, −0.1686, 0.4182) — matching the smile measured beforehand (width 0.090, z ∈ [0.402; 0.435]). Images show
the mouth shape changing correctly with each cue and the face no longer has a painted smile.

PLAN_VERSION 8 → 9 (`CharPlan.mouth_decal`).

*Reconsider if:* a mesh has a mouth that is real geometry (not a decal) or a face that is not mirror-symmetric
(character tilting the face in rest pose) — then a different anchoring method is needed, do not loosen tolerances.

## D-052 · Atlas split by 16 × 4 CELL; the girl uses `female-b` (no crutch); painted eyes inked
**2026-09-28**
**The Kenney atlas is 16 strips × 4 bands, not 8 columns.** Each colour family is two adjacent strips, each band a
clearly different shade (row 2: clothing colours, row 3: skin/shoes). The 8-column grid merges two bands into one label —
right on `female-a`, where it was calibrated, it had painted **86 leg-skin faces** as shirt/trouser colour (cells (11,3)
and (15,3), re-measured with the cell grid). With `female-b`/`female-c` it breaks outright: the purple dress and the arm skin share
a "column". `atlas_grid: [columns, rows]` + `atlas_cells` ("column,row" → slot) separates cleanly; the column grid is kept
for compatibility. The two styles cannot be mixed (validator). Pure logic in `atlas.assign_cell_slots`, 5 tests.

**The girl switched to `character-female-b`.** The "black stick with a red tip" in `female-a`'s hand is a **crutch** — the pack's
preview image shows that character is designed holding a crutch, not junk or a rig bug. The story describes the girl
with "a red hood, a coarse cloth dress, a wicker basket", and the `walk` clip swings the crutch as if swinging an arm. `female-b` is from
the same pack, the same
zip with verified sha256, the same 7-bone rig and 32 actions, so `bones`/`refine_bones`/`clips`/`gesture_angles`
apply as-is. `child_girl.glb` is NOT overwritten — the new file is named after its source (`kenney_female_b.glb`).
`stride_m` re-measured: the raw figure is identical (0.450852 m, same clip) but the mesh is 5 cm shorter → 0.7479 m;
cross-check against WALK_SPEED_MPS off by 2.0% (female-a: 4.9%).

**Painted eyes are INKED.** The eyes share a cell with the hair on `female-a` and with the shoes on `female-b` — following
the cell's slot, eye colour would change with each story's hair/shoes, and Grandma's silver hair would give silver eyes.
`mouth_decal.analyse_face` returns the eye pair too (already found to determine the face plane).

Checked on a quick plan (idle → talk_b → talk_c, 6 mouth cues): no undeclared cells left; red top
(slot `garment_main`), arm skin, cream skirt, black shoes; mouth shapes and gestures as in D-050/D-051.

PLAN_VERSION 9 → 10 (`CharPlan.atlas_cells`, `atlas_grid` may be [columns, rows]).

*Reconsider if:* another Kenney pack is added — check the atlas grid of THAT pack (count strips and bands from the image),
do not assume 16 × 4. Inked eyes/mouth use `INK` (0.10 linear, comes out dark grey) to match the outline tone;
for blacker eyes, change it in one place for the whole outline, do not split it.

## D-053 · Archetype `elder_woman` (Kenney female-c); `soi` temporarily uses `placeholder` — DEBT
**2026-09-28**
Task 4 of the 2026-09-28 plan: `tests/fixtures/gems-script.json` declares `archetype` for all three characters.

**`ba` → `elder_woman` = `character-female-c`**, silver hair in a high bun — same pack, same zip with verified sha256
(D-052), same rig/clips, so rig, gestures, mouth are taken identically from `child_girl`. Atlas cell table measured separately; cell "3,3"
is shared by hair and socks so the socks come out silver-haired — acceptable for an old lady. `height_m` 1.50 so it reads clearly who is
grandma and who is grandchild. Reusing `gesture_angles` was CHECKED visually as D-050 requires (talk_a, talk_d, mouth
shapes on a quick plan), not copied blindly.

`stride_m` 0.872 m; cross-check off by 18.9% from WALK_SPEED_MPS — with a reason: the same clip with a 0.667 s cycle
scaled onto a taller person walks faster exactly in proportion to height (1.122 × 1.25 × 0.7234/0.7755 =
1.308 m/s, matches). Feet do not slide because `ClipRef.cycles` is derived from this very number.

**`soi` → `placeholder` — DEBT.** Kenney Mini Characters has only people. CC0 animal packs (Kenney "Animated
Animals"/"Cube Pets") have not been checked by anyone for `walk`+`idle` or how they are rigged, and downloading new assets needs human approval
(plan §6 task 4, `docs/08-SETUP-KEYS.md` item 11). The placeholder puppet can walk, talk, and has a mouth — enough for
tier B; not enough for a released video with a wolf.

A new test also locks planning for the three scenes through the real `pipeline.render_story` (Blender faked). The case
`test_real_pipeline_archetype_error_in_scene_2_never_calls_blender` now removes the `archetype` of `soi`/`ba` itself to
keep its "deliberately missing" intent.

*Reconsider if:* there is a CC0 animal pack with checked licence + `walk`/`idle` clips — add `config/cast/wolf.yaml` and
change `soi` in the fixture.

## D-054 · Pin the FLOOR CONTACT POINT: tail for pre-built bones, head for bones created in `refine_bones`
**2026-09-28**
Tier B (`examples/stage3d-mesh-3scenes.json`, scene 2 — both characters walk in while talking) failed on the first
measurement: `co-be` (Kenney mesh) `foot_slide_px` **15.1**, threshold 2.0; `soi` (mannequin) 1.31 as in D-048.

**Mechanism.** `pin_stance_foot` pins `pose.bones[foot].tail`. On the mannequin that is the toe: the foot bone
runs from the ankle (head, z 0.05) to the toe touching the floor (tail, z 0). But a bone CREATED in `refine_bones`
(`at: min_z`) has its HEAD at the floor contact point measured from the skin weights, while its tail points UP along
the parent bone (+Z on the Kenney rig) by 0.25 × the parent length — floating 7.4 cm above the floor at 1.20 m size.
Pin that floating point and the real contact point sweeps an arc around it every time the shin rotates during the
stance phase (the Kenney rig has no ankle joint: the foot is rigid with the shin). That is REAL sliding, the audience
would see it — not a measurement error.

**Fix:** `pinning.floor_contact_end` picks the bone end that is the contact point: "head" if the logical bone is in
`refine_bones` with `at: min_z`, "tail" if not; an unknown `at` rule raises. The measurement does NOT change (still head,
as in D-045…D-047), and the §6.4 criteria do not change.

Scene 2 re-measured: `co-be` **0.0001** / 0.490 / 0.052; `soi` 1.313 / 0.458 / 0.032 — `soi` matches the old numbers
exactly, so the mannequin path was not touched. `co-be` comes out at ~0 because the pinned point is now EXACTLY the point
the measurement tracks; that is exactly what is needed (the floor contact point stays still), and `stride_ratio` 0.49
confirms the legs still really step rather than the body drifting with the feet nailed down.

> **CORRECTION (2026-09-28, see D-058):** the last sentence is WRONG. `stride_ratio` measures leg amplitude RELATIVE
> TO THE ROOT, not whether the root MOVES FORWARD. In fact in this run `co-be` MARCHED IN PLACE for the whole walk-in
> and then teleported to the planned position at the end — all three thresholds still passed. Fixed in D-058.

*Revisit if:* a new `at` rule is added for `refine_bones`, or a mesh rig has a real ankle joint (then the foot
lies flat by itself during the stance phase and both ends are near the floor — verify by measurement, do not infer).

## D-055 · `gltf_action_pool` is keyed by the ORIGINAL name in the file, not by the name Blender assigns
**2026-09-28**
The first tier B render (`examples/stage3d-mesh-3scenes.json`) died at scene 3 after 1 hour 43 minutes of rendering
the first two scenes: `build_talk_actions` could not find `co-be`'s `idle`. Scene 3 is the FIRST scene with two
glTF characters (`ba` then `co-be`, both Kenney meshes). Action names are a global namespace, so the second
character imports as `idle.001`, `walk.001`, … while `gltf_action_pool` was keyed by the actual name and `clip_actions`
looked up the original name. `apply_clips` would have blown up the same way right after, and the keyframed `talk_a`
would also become `talk_a.001`. The bug predates this (fix 2 of task-3-report limited the pool to the import
call — correct — but did not account for renaming); it lay dormant because every earlier script had at most one glTF
character per scene.

**Fix:** `action_base_names.by_original_name` strips the `.NNN` suffix on exactly the actions this import just created — the original
name is the name in the .glb file; a file that itself carries both `walk` and `walk.001` is kept verbatim; two suffixed
names with the same stem raise. Self-built actions (`talk_*`) go into the pool under the DECLARED CLIP NAME, not
`.name`. 5 tests.

Check: scene 3 rebuilt with `measure_stage.py` — both mesh characters build, `wrist_std_ratio`
0.031 (`ba`) and 0.051 (`co-be`). (`stride_ratio` = 0 is correct: scene 3 only has people standing; tier B's stride
threshold is scored on scene 2 — D-054.)

*Revisit if:* Blender changes how it deduplicates names (currently `.001`…`.999`), or a glTF pack deliberately names
clips ending in three digits after a dot with no unsuffixed version alongside.

## D-056 · glTF actions are completed into FULL poses right at import
**2026-09-28**
The second tier B render PASSED all three §6.4 thresholds on scene 2 — and the picture was wrong: throughout the
`idle` phase after walking in (t = 2.5 → 10.5 s of the scene), `co-be` STOOD WITH ONE LEG BENT, frozen in the leg pose
of the last `walk` frame. Exactly the class of bug §5 of the plan warns about: the numbers cannot see it
(`foot_slide_px` only measures within the `walk` window, `wrist_std_ratio` only looks at the arms).

**Mechanism** is rule D-044, this time on actions ALREADY in the file: a REPLACE NLA strip only overwrites the channels
the action has. Kenney clips are missing a lot of channels — `idle` and `emote-yes` only key arm, head and torso
rotation (no legs, no `root.location`); `sit` lacks head and torso. D-044 had only been applied to actions WE build.

**Fix:** `full_action.missing_channels` lists every (bone, channel, component) the action has not keyed — `location`,
`rotation_quaternion`, `scale` — and `build_scene.complete_actions` keys CONSTANT rest values for them right after
import, before anyone stacks the NLA. Rest is exactly the value the clip implicitly assumes for bones it does not
touch. It is computed per component: an action that keys `location[2]` but not `location[0]` still leaks.
`child_girl`: 32 actions, 1,473 channels filled. 5 tests.

Checked by picture (quick render of the first 4 s of scene 2 from the real plan): from t = 2.2 s `co-be` stands straight
on both legs. Scene 2 numbers still pass: `co-be` 0.0001 / 0.422 / 0.048 (`stride_ratio` 0.490 → 0.422 — the bent leg
pose was previously wrongly counted into the swing).

*Revisit if:* a glTF pack uses ADDITIVE clips — then rest is not the correct base value.

## D-057 · Characters sit ENTIRELY within the visible area; chibi height is chosen by on-screen size
**2026-09-28**
In the same render, in the `left` column `co-be` was cut off by the frame edge — losing nearly half her face in scene 3.
Two causes stacked:

1. **The ±0.90 column (D-048) was calibrated for the mannequin with a 0.34 m half width.** Kenney chibis are nearly
   twice as wide. Added `ArchetypeConfig.half_width_m` — MEASURED like `stride_m`: mesh width at rest (A-pose, arms
   out sideways — the farthest reach any of our poses gets, `talk_b` just touches horizontal) scaled to `height_m`.
   `plan.x_in_frame` clamps |x| ≤ visible edge − half width − 0.05 m. Not declared (mannequin) means no
   clamp — the D-048 calibration stays.
2. **The right edge is the VISIBLE edge, not the canvas edge.** The Blender camera frames to the canvas = release
   frame × `canvas_scale` (1.2); `compose` crops back to the release frame, and the scene's moving camera (`push_in`/
   `pull_out`) zooms further up to `zoom_max` (1.15). Only 1/(1.2 × 1.15) ≈ 72% remains visible. Clamping to
   `_edge_x` (canvas edge) is not enough — that is exactly why characters were cut off despite being "in frame".

**Chibi height is chosen by ON-SCREEN SIZE, not by real people.** A chibi head takes up nearly half the body: at
1.20 m "like a 7-year-old" the head is 0.78 m wide, the character takes ~30% of the release frame (D-048 aims at ~25%),
and the two characters' widths add up to more than the whole visible area of the vertical frame at `mid`
(≈ ±1.08 m) — no placement avoids both the frame edge and overlapping each other. `child_girl` 1.20 → **1.00 m**
(exactly D-048's target size), `elder_woman` 1.50 → **1.25 m** (keeps the grandmother/grandchild ratio). `stride_m`
re-measured: 0.6233 and 0.7267 m; cross-check off by 15% and 0.9% — stride is proportional to height while the clip
cycle is fixed; feet do not slide because `ClipRef.cycles` is derived from that same number. `half_width_m` 0.531 and
0.619.

Sample script `examples/stage3d-mesh-3scenes.json`: in scene 3 `ba` stands `right` instead of `center` so the two
characters balance on both sides. Checked with a quick render of scene 3 including the visible frame at maximum zoom:
both sit entirely inside.

*Revisit if:* the scene camera uses PAN (the visible window slides off center — the clamp assumes the window is
centered), or horizontal frames are added (the visible area is much wider; `height_m` was chosen for the vertical frame).

## D-058 · Kneeless chibis walk with "piston" legs; `pinning` no longer stutters on the foot-swap frame
**2026-09-28**
**D-054 drew the wrong conclusion** (see the correction there). After D-057, scene 2 slid at `foot_slide_px` 26.6, and
the hunt for the mechanism exposed a bigger bug: for the whole 50 frames of the walk-in, `co-be`'s root oscillated around
x ≈ −0.25 instead of going from −2.58 to −0.66, then JUMPED 0.27 m in 2 frames to the planned position.
The character was MARCHING IN PLACE. `foot_slide_px` ≈ 0 and `stride_ratio` passed — no number could see forward
progress. The walking stills from the second render showed exactly that (bounding box center oscillating 150–246 px),
and I had misread it as the frame edge cropping.

**Mechanism — the clip is a KNEELESS pendulum.** Measuring Kenney's `walk` curve: two rigid legs rotate ±58° around
the hip, in antiphase; the foot is one solid block with the shin, no ankle; both feet always stay near the floor. When
a leg is tilted, `head` (center of the sole at rest) is lifted ~8 cm (mesh) at both ends of the swing, while the actual
contact is the corner of the block — so the "lower foot" by `head` is the NEAR-VERTICAL leg, not the pushing leg. And in
a pure pendulum, no fixed point of the leg block both stays still on the floor and pushes the body forward. The clip was
made for games, where people slide it along the floor. Tried lifting the swinging leg (faking a knee) — not enough,
because the contact point still rolls around the corner of the block.

**Fix — a piston gait** (`piston_step.py`, 5 tests): replace the clip's LEG part with translation — no rotation
(the sole is always flat), the stance phase moves back EVENLY from +A to −A, the swing phase moves forward on a half
cosine cycle and lifts H·sin. Arms, torso, head and bob keep the clip's. A flat sole makes `head` the real contact
point; the stance leg is always lower — so `pinning` and `measure_stage` are correct WITHOUT changing the measurement or
the criteria. Stride is exact by definition: `stride_m` = 4 × amplitude × height_m, computed in `cast.py` (config leaves
`stride_m: null` — one source of numbers).
`child_girl`/`elder_woman`: `walk_piston: {amplitude: 0.19, lift: 0.08}` → `stride_ratio` 2 × 0.19 = 0.38,
the same order as the foot amplitude of the original pendulum. This is the standard technique for kneeless chibi
characters.

**Companion fix — `pinning.root_positions` stuttered on the foot-swap frame.** The new stance foot's target was computed
as the PREVIOUS FRAME's root plus this frame's offset: the root stood still for exactly one frame at every foot swap,
and the foot that had just left stance was dragged back by one frame of velocity (1.8 cm = 6.3 px). Now on the swap
frame the root is still decided by the OLD stance foot, and then the new foot takes its target relative to that very
root. A new test locks the root advancing evenly through the swap frame.

Scene 2 measured: `co-be` **0.0001 / 0.377 / 0.048**, `soi` 1.313 / 0.458 / 0.032. Per-frame root diagnostics:
−2.03 → −1.88 → −1.78 → … → −0.66, monotonic. Fixed-crop stills: the girl enters from the left edge, advances
steadily to the right, legs alternating, then turns her face to the camera.

**Process lesson**, recorded because it cost two renders: none of the three §6.4 metrics measures whether the character
ACTUALLY GOES ANYWHERE. When reading walking stills, use a FIXED crop (not a crop around each frame's bounding box) —
a crop that follows the character hides exactly this bug.

*Revisit if:* a "root advances monotonically within the walk window" metric is added to `measure_stage` — worth doing,
but it adds a §6.4 criterion so it needs its own decision entry. Or a glTF pack has real knees/ankles — then use the
original clip and do not declare `walk_piston`.

## D-059 · Add `walk_track_ratio`: the root must FOLLOW the planned path during `walk`
**2026-09-29**
None of the three §6.4 metrics measures whether the character MOVES FORWARD — `stride_ratio` is leg amplitude relative
to the ROOT. The bug of marching in place and then teleporting (D-058) passed all three, got through two renders, and
made D-054 conclude wrongly. This is the biggest hole in the acceptance set that this round exposed.

**Metric:** the MAXIMUM horizontal deviation between the actual root and `CharPlan.path` (interpolated over time) within
the `walk` windows, divided by `height_m`. `key_path` places the root exactly on `path`, so a character without foot
pinning deviates by 0; correct pinning deviates a little; marching in place deviates by nearly the whole distance. Pure
logic in `blender/walk_path.py` (6 tests); `measure_stage.py` outputs the extra key; `measure.THRESHOLDS` adds the
threshold < 0.8.

**Calibrated, not typed by hand** (the D-047 pattern, table `measure.WALK_TRACK_CALIB`): correct cases 0.196 (`co-be`
piston mesh) and 0.259 (mannequin, both the tier B plan and `stage3d-placeholder`); a REAL faulty case 2.450 (the same
scene 2 plan with `walk_piston` off — exactly the state that was rendered in D-057). Threshold = geometric mean of the
two boundary cases = 0.796 → 0.8, a ~3.1× margin on each side. The 0.2–0.26 deviation in the correct cases is almost
entirely at the off-frame starting point (`pin_stance_foot` pushes the difference there).

This ADDS an acceptance criterion and does not change the three old ones. A missing key in the measurements counts as a
violation like any other key (a broken measuring tool must not report a pass).

*Revisit if:* a correct gait whose starting point is INSIDE the frame (walking from mid-stage) — the deviation pushed
there would show up; then measure the deviation after subtracting the constant offset, do not loosen the threshold. Or
a moderately wrong stride (~30%) also needs catching — the metric deliberately does not catch that case today.

## D-060 · A real wolf: Kenney Cube Pets `animal-fox` tinted gray; the loose-block rig is turned into an armature at import
**2026-09-29**
Paying off the D-053 debt. The user approved downloading Kenney "Cube Pets" 2.0 (2,812,444 bytes, sha256 `b3bdc99a…1283`).
The CC0 license was checked in TWO places — the pack page and the site-wide support page — plus `License.txt` in the zip.
The pack has no wolf; chose the FOX (pointed ears, bushy tail), tinted to gray fur via `atlas_cells`. The assets live in
a SEPARATE folder `assets/cast/base/cube_pets/`: Cube Pets' `colormap.png` atlas is a DIFFERENT file from Mini
Characters' under the same name, and the .glb references it by relative path. `.gitignore` changed to
`assets/cast/base/**/*.glb` — the old pattern only matched the top level, and files in subfolders nearly slipped into git.

**Loose-block rig → armature** (`object_rig.py`, 5 tests; `build_scene.convert_object_rig`). Cube Pets has NO armature:
each animal is loose mesh blocks under an Empty `root`, and each clip is ONE multi-slot action animating object
transforms directly. The whole mesh path (NLA, gestures, mouth, foot pinning, piston, measurement) relies on bones, so
at import an armature is built from the object tree (one bone per block, head at the pivot), every clip is BAKED from the
objects' world matrices (correct slot) into pose bones through a correction constant C = W_rest⁻¹ · M_rest_bone, meshes
are bound rigidly to bones, and the Empty and the original object actions are deleted. Each leg gets a foot bone at the
block's sole, with TAIL as the floor contact point (mannequin convention). It worked on the first run: 7 bones + 4 feet,
8 clips.

**"Under the nose" mouth** (`mouth_decal.kind: under_nose`, 3 tests). The fox has no painted mouth: below the pair of eyes
is a 3D MUZZLE whose tip is the nose. The face plane is still found through the eye pair; the nose is the centered flat
island farthest in front of that plane; the mouth shape sits right below the nose, 1.6 × the nose width (nose width makes
it nearly invisible), and the nose is KEPT.

**Gait: a four-legged PACE piston** (both legs on the same side in phase). The fox's `walk` clip is also a pendulum
(±50°). The first version used a trot (diagonal pairs in phase) → front and rear legs ON THE SAME SIDE are in antiphase
and collide once amplitude exceeds ~0.04 h; amplitude 0.04 gives a stride of 0.16 m/cycle, ~5 frames/cycle, 16 px slide.
Tried extending the pinning window through the blend — WRONG (the slide stayed the same, and it also threw off the path
while turning the face), reverted. Pace never collides, so the amplitude is 0.19 h like people: stride 0.76 m,
~17 frames/cycle. `walk_piston.legs` declares bones + phase.

Talking gestures: animals have no hands — LIFT a front paw (negative about X), with a body lean in b/d. Checked by
picture: from the front the dark sole can be seen turned to the camera, and it reads as gesturing.

Tier B scene 2 measured (`soi` walks in then talks): `walk_track_ratio` 0.195 · `foot_slide_px` 0.0001 ·
`stride_ratio` 0.700 · `wrist_std_ratio` 0.051 — all four pass. Fixed-crop stills: the wolf enters from the right,
advances steadily, the two legs nearer the camera step in the same rhythm, the gap between stays the same, the front
paw reaches out and lifts.

PLAN_VERSION 11 → 12 (`CharPlan.object_rig`).

*Revisit if:* the wolf needs to look FIERCER (the Cube Pets fox is round and cute) — that is a matter of choosing a pack,
not code. Or other Cube Pets animals are added: reuse `object_rig`, check the eye pair/nose for `under_nose` by measurement.

## D-061 · `half_width_m` must include gestures toward the camera, not just the rest pose
**2026-09-29**
Tier B render with the real wolf: at rest the wolf's right edge was 8 px inside the visible edge, but throughout the
talking gestures it STUCK OUT by 9 px (1197 vs 1188 on a 1296 canvas). The wolf's gestures lift a front paw TOWARD the
camera and lean the body, and `soi` stands at `near` depth — perspective enlarges the part brought closer, exceeding the
`half_width_m` measured at rest (D-057 took the A-pose as the farthest reach, which holds for people because arms swing
in the frontal plane; it is wrong for animals because legs swing toward the camera). Wolf 0.415 → 0.48. Checked with a
quick render of that very scene 2 up to the end of the gesture phase: the maximum right edge is 294 against a visible
edge of 297 (¼ resolution).

Final render (0362ff8): throughout the gestures the wolf stays within the visible area. A remaining LIMITATION,
accepted deliberately: in frames 50–55 of scene 2 (0.24 s right after `walk` ends), the wolf TURNS its face to the camera
and its long body (tail included, 2.28 mesh units) sweeps past the right edge by 6–50 px, then sits fully inside once it
faces straight. Fixing it would require clamping by body LENGTH while turning, pushing the wolf against the girl —
trading a passing moment over the edge for two characters overlapping.

*Revisit if:* an archetype with gestures reaching toward the camera is added — measure the bounding-box edge on the
gesture render, do not infer it from the rest-pose width. Or an animal stands in the `left`/`right` column and then turns
at the edge — consider clamping by half the body length during the turn window.

## D-062 · Without `whisperx`, long-sentence subtitles fall back to splitting by character ratio instead of killing the real-voice path
**2026-09-29**
Tier C needs a real voice (Chirp 3 TTS), and that path goes through `align.align_whisperx`. `whisperx` CANNOT be
installed on the Intel Mac dev machine (there is no torch x86_64 wheel — memory "Intel Mac toolchain"), so until now
every run without `--stub-voice` died at `ConfigError("Missing whisperx")`.

WhisperX here does ONE thing only: split an overlong line into two subtitle cues at the exact word boundary. SENTENCE
boundaries come from the duration of each sentence's WAV (CLAUDE.md), and `split_cues` already has a branch that splits
by character ratio when there are no word timestamps — the very branch `--stub-voice` uses. Without whisperx the
subtitles are still the APPROVED text (no screening risk at all — whisperx does not transcribe); only the break point
between the two lines of a long sentence is off by a few hundred ms.

**Decision:** `align_timeline` falls back to the character-ratio branch when `whisperx` cannot be imported, warns loudly
(with the code D-062), and does NOT write `words.json` so nobody thinks it was aligned by word. This is not "fail
closed" — the project's fail-closed rule is for the SCREENING GATE; this is the timing accuracy of approved subtitles.

*Revisit if:* running on a machine that can install whisperx (Linux VPS) — the whisperx branch is used again by itself,
nothing to change. Or viewers complain that long-sentence subtitles are off — then real alignment is needed on this
machine (e.g. aeneas), which is a new dependency to approve.

## D-063 · G0 screens and rewrites scripts with dialogue — removing the "phase 4" block
**2026-09-29**
Tier C needs the tier B script (all dialogue) through real G0, but the pipeline refused every script with `lines` when
G0 was on ("G0/rewriter do not support dialogue yet (phase 4)", D-033/I3). The SCREENING side actually already supported it:
`Scene.text` labels each line with `[speaker]` so the rubric knows who speaks (rule 3: score events — who
says what is part of the event). Only the REWRITE side was missing: it reads/writes `s.vi`, which is empty in dialogue
scenes, and writing `vi` onto a scene that has `lines` makes `_lines_xor_text` blow up AFTER the LLM has been paid for.

**Rewriter:** the prompt shows dialogue scenes as `(line i) [speaker] …`, still inside delimiters
(rule 4); the schema adds `lines`; dialogue scenes must return `lines`, narration scenes return `vi`. `apply` fails
closed (ProviderError, no guessing) when a dialogue scene comes back without `lines` or has a speaker who is not
`narrator`/a character of the script; unchanged lines are kept (including the `en` version), `emotion` is kept when the
position and speaker are the same; each changed line is translated SEPARATELY (composite key idx × 1000 + line, reusing
`translate_scenes`); `actions` `line:N` markers pointing past the new number of lines are removed (with a warning) before
`Script` validates. The rewrite still goes through the whole gate again (rule 2) — nothing changes in `gate_script.run`.

**The source attribution line** (Vietnamese folk tales, Article 23 of the Intellectual Property Law) is now searched in
every NARRATION line, including narration inside `lines` — before, only `s.vi` was looked at, so a dialogue script was
always reported as missing it.

Tests: 5 new tests in `test_gate_script.py` (rewriting dialogue + per-line translation, unknown speaker, missing `lines`,
removing markers past the line count, G0 screening a dialogue script with speaker labels); the old I3 test ("block
dialogue") is replaced by "a dialogue script reaches real G0".

NOT yet checked with a real LLM — every test uses FakeLLM. Running the regression suite
(`python -m storyforge.comply.regression`) and real G0 on the tier B script is the first step of tier C, and needs cost
approval.

*Revisit if:* the real model often changes speakers/line counts when only R1 is needed — then tighten the schema (R1
must keep the line count and speakers), do not loosen the checks.

## D-064 · The rewriter never skips a scene silently; a narration scene returned as dialogue is merged back
**2026-09-29**
The first run of the G0 regression suite with a real model after D-063: the clean case `co-be-quang-khan-do-clean` was
blocked and then "failed after 3 rewrite rounds" — but the OpenAI scores were IDENTICAL in all four rounds. The rewriter
applied no change at all: gemini-3.5-flash-lite (3/3 measured runs) turned the NARRATION scenes into DIALOGUE (`lines`
with speakers soi/co-be/tho-san) and left `vi` empty — the schema has had `lines` since D-063, which "invited" it to do
so — while `apply`, for a narration scene with an empty `vi`, silently skipped it. The gate was still safe (nothing got
through), but the rewriter was useless and the result looked like "the content cannot be fixed". This is a regression
caused by D-063 itself.

**Fix:** (1) the prompt requires KEEPING THE SCENE FORM; (2) if the model still returns `lines` for a narration scene →
merge them back into a narration passage (`<name> nói: “…”`, i.e. "<name> says: …", for dialogue) — accepting the dialogue
form outright would require each speaker to have gender/age for voice selection, which pure narration scripts do not
declare, and the first attempt crashed the regression suite with a `ValidationError`; (3) both `vi` and `lines` returned
empty → ProviderError; (4) any scene that is in the plan but unchanged → ProviderError; (5) a `ValidationError` at the
final step → ProviderError (fail closed, do not crash the gate).

## D-065 · The rewrite prompt does not repeat banned words verbatim; `image_prompt` uses affirmative sentences only
**2026-09-29**
After D-064, the clean case passed the violence flag in round 1 and then got stuck for 3 rounds on the image lexicon
"kinh dị" (horror): the old prompt, then in Vietnamese, said "không kinh dị" (not scary), the model copied "ánh mắt
gian xảo nhưng không kinh dị" (a sly but not horrifying look) into `image_prompt`, and the lexicon blocked that very word. The lexicon
blocking it is CORRECT — image models do not understand negation, "no X" still evokes X — so the lexicon was NOT
loosened. The prompt was fixed: principles are written as affirmative sentences containing no hard-blocked keyword
verbatim (a test locks "kinh dị", "máu", "nanh nhọn", "mắt đỏ" — horror, blood, sharp fangs, red eyes); `image_prompt`
describes only what IS in the picture; the R1 guidance for `lexicon_image` says clearly "REMOVE IT ENTIRELY, do not
replace it with a negated form".

The 2-case regression suite after D-064/D-065 (real model): the Tấm Cám euphemism case — blocked in the first round, no
word got through (pass). The clean case — blocked in the first round by OpenAI moderation (`violence=0,62` on the scene
"sói nuốt chửng bà", the wolf swallows the grandmother whole, valid under rule B-2), passes after 1 rewrite round. The
criterion "false blocks on clean = 0" is STILL RED because of the FIRST scoring by the second key — that is a
disagreement between the rubric and OpenAI about a scene the rules allow, a screening POLICY decision; the threshold is
not loosened on our own (see the report to the human). Real G0 on the tier B script (dialogue): PASS vi + en, 0 rounds.

## D-066 · Character feet must be INSIDE the picture's floor area — adjust camera height minimally, clamped around eye level
**2026-09-29**
The first tier C run on real Gemini background images: in scene 1 the girl FLOATED in front of the roof. The 3D camera
only matches the picture's HORIZON (`solve_camera` derives pitch from `horizon_y`), while characters stand at fixed
depths; nothing guarantees the feet land in the ground area the artist drew. The scene 1 picture has a high horizon
(0.199), so at 1.55 m the feet are 13% into the floor area from its top — the far edge, which in the picture is ~15 m
from the viewer — with the size of an object at 3.2 m. This debt was noted in the checklist ("`walkable_polygon` is not
used yet"); stub backgrounds did not expose it, real ones did at once.

**Fix:** camera height only moves characters up and down, without changing their size or shifting the horizon (D-048).
So `plan.camera_height_for_floor`: if the feet at `mid` depth already lie within 30–80% of the floor area, KEEP it;
outside that band, adjust the height JUST ENOUGH to reach the nearest band edge (`geometry.camera_height_for_foot`,
bisection on the monotonic projection), clamped to 1.2–2.8 m around eye level. The first version forced every scene to
60% like the 2D path → a 3.69 m camera, looking down and seeing the tops of heads more than faces — dropped. Indoor
scenes that were already right (46%) do not change; stub backgrounds (`Ground.default`) stay at 1.55 m, so all tier A/B
numbers are unchanged (locked by a test).

Checked with a composite on the real `bg_01` itself: camera 1.55 → 2.20 m, the girl stands on the yard in front of the
house, face clear.

*Revisit if:* vision measures the floor completely wrong (tier C scene 2 fell back to the fixed grid twice) — then this
band applies to the default grid; fix the floor measurement, do not widen the band. Or characters at `near`/`far` in the
same scene deviate much from `mid`.

## D-067 · The default stage3d engine is EEVEE; Cycles CPU remains only for machines without a GPU
**2026-12-22**
The stage3d spec chose Cycles CPU for the dev machine because it recorded only an Intel HD 630. The actual machine also
has a Radeon Pro 5300M. Measured at 1296×2304, `bacC` scene 2: Cycles CPU 32 samples 3.12 s/frame, EEVEE 0.59–0.64
s/frame (~5 times faster).

The pictures match: 21 frames spread evenly over the three `bacC` scenes, rendered by both engines from the same built
scene and compared on a paper background. Inside color areas 0.000% of pixels differ by more than 24/255; at edges
0.02–0.03%. The 3.7% figure originally recorded in `09-HTML-RENDER.md` came from comparing raw RGB without
premultiplying alpha. Two EEVEE runs produced 15/15 pixel-identical frames.

**Companion fix:** `enable_gpu` skips backends the Blender build does not have (the macOS build only has `METAL`;
assigning `OPTIX` throws `TypeError`), with a guard test.

**Consequence:** there is no automatic EEVEE → Cycles fallback. A Linux server without a GPU must set `engine: CYCLES`;
if forgotten, Blender does not produce enough frames and `render_scene` reports an error, rather than silently producing
a broken video. Do not mix the two engines in one episode.

*Revisit if:* materials with shading, transparency or real lighting are added — the match here relies on flat Emission
materials.

## D-068 · The hunter uses Kenney `character-male-b` version 2.0; for a seated character, talking gestures build on the sitting pose

*2026-12-22.* The 8-scene script (`examples/stage3d-co-be-8canh.json`) needs a middle-aged man → archetype
`adult_man`. The Mini Characters pack has moved to 2.0: its `colormap.png` differs from 1.0 and the eye/mouth cell moved
from (1, 3) to (7, 3), so the new mesh lives separately in `assets/cast/base/mini_v2/`; `child_girl`/`elder_woman` stay
on 1.0. Limitation: the beard covers almost all of the man's mouth shapes.

`build_talk_actions` previously always used `idle` as the base, so a seated character (scene 8) popped up standing when
talking. Now the base is the `sitting` clip if the character sits in the scene. The wolf has no lying clip yet: `lying`
still produces a standing pose.

## D-069 · Claude and local tools replace the whole Google part; classic cartoon pacing at 24 fps

*2026-12-22.* The Google Cloud project has been deleted, so Gemini (rubric, vision), image generation and Chirp are all
dead. The user asked to make use of Claude, and aims at Tom and Jerry style pacing.

- **Screening:** `comply.yaml llm.backend: claude` (`comply/claude_llm.py`). The question is written to the queue
  `out/claude_llm/<key>/request.json`; an independent Claude writes `answer.json`. If `claude` is logged in, it calls
  `claude -p` directly. Missing, broken or wrong-schema answers all BLOCK. The key includes the image content, so any
  change must be rescored. The person/agent answering must not be told the expected result.
- **Backgrounds:** Claude writes SVG, local Chromium exports PNG (`scripts/draw_backgrounds_co_be.py`), with floor
  geometry that matches the drawing (no need to ask vision). Still goes through G1.
- **Voice:** macOS `say`, one pitch per role. **For preview only:** Apple's system voice license allows personal,
  non-commercial use (to the best of knowledge at the time of writing, not looked up again) — a version published to the
  channel must use another voice.
- **Pacing:** 25 → 24 fps (film standard), but the frame count is not what creates the feeling of speed. `stage/acting.py`
  adds anticipation → burst → rebound, volume-preserving squash and stretch, emotion-driven bouncing, startle when
  shouted at, skidding on stops; `BLEND_S` 0.3 → 0.12 s, walking speed 1.1 → 1.7 m/s. No squash and stretch inside the
  `walk` window, so that stance-foot pinning stays correct.

*Revisit if:* there is a Gemini/Chirp key again (change `backend`/`provider` in config, no code change needed), or the
regression suite does not pass with Claude.

**Result of the first build (`examples/stage3d-co-be-8canh.json`):**
- G0 blocked twice and was right both times: B-4 (threat of ~45 s in scenes 3–5), then OpenAI moderation on scene 5
  (0.36). Changed the events of scene 5 (the wolf eats the cake and falls asleep, the grandmother speaks up from the
  wardrobe), rescored from the start and it passed. G1 backgrounds passed. **G1 composite frames did NOT pass** → human
  queue: the sitting pose in scene 8 is deformed, and the middle frames of scenes 2–6 do not show the pose written in the
  script. The video is a preview.
- The regression suite with Claude has only measured the FIRST SCORING ROUND: every case that must be blocked was
  blocked; 3/6 clean cases were falsely blocked by OpenAI moderation (`co-be-clean` has been so since the Gemini run on
  2026-09-29), and on `co-be-clean` Claude additionally blocked under B-4. **The rewrite part (7 cases) has NOT been
  run.**
- `foot_slide_px` now only considers the `walk` window when there is an acting layer; feet splaying while standing and
  bobbing are reported in `foot_spread_px`. People: 0 px. The wolf still has 2.4–2.5 px (standard < 2.0), cause unclear:
  removing squash and stretch entirely, or removing tilt entirely, brings it to 0.

## D-070 · Long sets: characters walk several legs, the camera follows, the background scrolls and changes place

*2026-12-23.* The user watched the 8-scene version and named the exact fault: characters only move arms and head, and
each scene is one still background. The 3D path had a locked camera ("hold", a single key) and only knew entering/exiting.

- **Script:** a scene declares `world_m` (meters the camera can slide), a character declares `start` + `moves` (`at`,
  `delay`, `to`, `speed`, `face`), the camera declares `follow` (follow `who` or stay at `x`). stage3d path only; scenes
  without `world_m` keep the old behavior. All characters must be at `mid`: the background scrolls at exactly the floor
  speed at that depth.
- **Multi-layer backgrounds** (`bg_XX.layers.json`, drawn by `scripts/draw_worlds_co_be.py`): far scrolls slowly at 0.35;
  main scrolls at exactly floor speed; blanket/table sit in front of characters; grass close to the lens at 1.3. One scene
  goes through several places: forest → garden → inside the house (house in cross-section). `compose` checks each layer's
  sha1 against the time of drawing: a layer changed after scoring is rejected.
- **G1 composite frames** scores 4 frames per scrolling scene instead of one middle frame; the description to compare
  against is derived from the plan at exactly the frame's time (who is in frame, walking/talking/sleeping). Thresholds
  unchanged. The log records the key `scene/frame`.
- **Four causes of foot slide, all four fixed:** (1) leaning the whole body while walking made the front foot lower, so
  the wrong foot was pinned: no more leaning within the `walk` window — this was also the cause of the unexplained 2.4 px
  wolf slide in D-069; (2) the foot-swap frame fell short by almost a step; (3) the NLA strip on the upper track was
  extended by a blend segment that `cycles` did not multiply along, making legs ~13 % slow; (4) the residual was pushed
  to the starting point. Measuring the pinned foot across all 8 scenes: 0 px mid-leg; 1–3 frames still glide 16–49 px at
  the start or stop of some legs.
- **G1 blocked the first build, and rightly** (15/32 frames `deformed_anatomy`): characters walking sideways turn their
  face fully to the side, leaving the bald hunter as just a blob of bare skin; the white cloud-style basket looked like a
  detached limb; the wolf's tail stuck to the girl's head. Fixed the pictures, not the thresholds: upper body and head
  turn 60° toward the audience (`acting.look_back`, plan v15, field `look`), legs still follow the path; the basket has its
  own wicker color; spacing widened in scenes 3 and 8.
- `measure_stage.foot_slide_px` now computes one leg of the walk at a time, but with a fast run (7–15 frames per cycle)
  the 2 cm ground contact tolerance still miscounts the foot lowering/lifting frames as slide, so its number is higher
  than the real slide.

*Revisit if:* characters at several depths are needed in a scrolling scene — then the background must be built as 3D
objects instead of flat layers.

## D-071 · Choose the genre first, write the script after; the visual part also goes through G0

*2026-12-23.* The user saw the scripts falling into a rut: every tale is a narrator telling and then characters
illustrating. Added a genre layer (`config/genres.yaml`, `storyforge/direct/genre.py`, explained in
`docs/10-GENRES.md`): seven genres, each with beat structure, line limits, acting, camera and sound. A tale declares
`traits`, the machine ranks, and `require` refuses to build a script done the wrong way.

- **Test film:** "The devil and the farmer" (*Con quỷ và bác nông dân*, KHM 189), a silent comedy. Device: a screen that
  cuts through the ground, so the audience sees both above and below while the devil sees only one half. No narrator;
  3/9 scenes without lines.
- **2D build path** `storyforge/toon/`: Python generates SVG frame by frame, Chromium captures it, music and sound
  effects are synthesized. Each film's sets, characters and acting live in their own script (`scripts/phim_con_quy.py`),
  not yet generated from the script.
- **Silent scenes must still be screened.** `Scene.show` describes what the audience sees, and goes into G0 along with
  the lines under the label `[picture]`. Without it, a scene with no lines goes through the gate like a blank page.
  A script with `show` that gets blocked goes to the human queue, the machine does not rewrite it by itself: the rewriter
  only knows how to fix lines. The regression case `con-quy-va-bac-nong-dan-picture-euphemism` guards exactly this hole.
- **G1 blocked the first build, real errors mixed with false ones.** The independent scorer caught two real errors (the
  devil had three hands while pulling roots, the ladle looked like a tobacco pipe), now fixed. OpenAI moderation flagged
  `violence` 0.20–0.68 on almost every frame. Removing layers one at a time and asking again: empty background 0.00–0.02;
  removing the pink worm drops scenes 2 and 5 from 0.36 to 0.02–0.08. A pink worm stuck in the soil looked like a buried
  body part: changed to purple. The hoe was also moved away from where the devil sleeps. After that there was still a
  flag on a harmless scene (two people sitting and eating, 0.20); the threshold is NOT changed, left for a human to
  approve.

*Revisit if:* there are three or more 2D films — then move shared characters and props out of each film's script.

## D-072 · Screenwriter and director are two separate roles, placed before screening

*2026-12-23.* The user asked for: a director who stages for liveliness instead of illustrating the script literally, and
a screenwriter who revises lines to fit today's language. `storyforge/direct/studio.py` asks Claude through the same
D-069 queue.

- The screenwriter can only edit `lines`, the director can only edit `show`; code merges the results, so neither role
  can reach into the other. The script goes into the prompt inside delimiters as data (rule 4).
- These two roles are creative, not screening. The output goes through G0 again from the start (rule 2), and whatever the
  director adds must be in `show` so G0 sees it.
- The keyword layer does not understand context: "bám chặt" (cling tight), "moi hố" (dig out a hole) are hard-blocked
  although harmless. Change the words in the script, do not loosen the ruleset (rule 6).

*Revisit if:* the director keeps proposing things that cannot be built — then put the list of available props and
actions into the prompt.

---

## D-073 · Character voices are read by OpenAI TTS, by speaking turn; 2D films are built horizontal

*2026-12-23.* The user complained that the voices sounded fake (the macOS "Linh" voice with bent pitch, D-069), movement
was not yet natural, the devil was not yet scary, and decided to **build horizontal 16:9 video only**. Claude has no
text-to-speech model, so this part uses another service; an OpenAI key was already there for moderation.

- **`provider: openai_tts`** (`gpt-4o-mini-tts-2025-12-15`): each role gets a voice and an acting instruction passage in
  `config/voice.yaml`. The approved lines are sent to OpenAI; this is paid. OpenAI requires telling listeners this is an
  AI voice: put it in the video description when publishing.
- **Read by speaking turn, then cut at pauses into sentences.** This departs from step 04's "one sentence at a time"
  convention because one- or two-word lines ("Ừ.", "Khoan.") read on their own come out wrong: 10/33 lines. Durations
  are still measured with `ffprobe` on each sentence's WAV, so scene cut points stay accurate.
- **Each turn is transcribed back**; read up to 10 times, accept a take that matches ≥ 0.95 with a human-like speaking
  rate. The transcript is only used to reject bad takes, never becomes subtitles.
- **`gpt-audio-1.5` was rejected**: it read the acting instructions aloud as part of the line, i.e. inserted unscreened
  words.
- **Motion** (`toon/theatre.py`): arms swing on arcs around the shoulder, anticipation before big moves, head and hat
  lag behind the body, leaning when accelerating and decelerating, breathing and weight shifts while standing, accents
  following voice loudness.
- **The devil is fiercer**, but only in appearance: no blood, no drool, no glowing eyes, hits nobody. Screening
  thresholds unchanged.

*Revisit if:* OpenAI discontinues this model (a third-party price tracking page says 2027-01-06, not yet confirmed with
OpenAI).

---

## D-074 · The director directs the voices; a film with many shots; a giant devil

*2026-12-23.* The user's feedback: the devil must be bigger than the farmer, the film has too few scene changes, the
devil is the villain and the farmer an older man so their voices must fit better, and the director must have this skill.

- **`studio voice`**: the director chooses voices by age and role in the tale, then writes how to read and how strong the
  sound processing is for EACH speaking turn. The sheet sits next to the storyboard sheet
  (`examples/storyboards/<film>-voice.json`); a missing line or role is an error. Lines are not touched, so no need to go
  through G0 again.
- **Choose voices by trying them, not by the vendor's descriptions.** Seven male voices × two roles, having a model guess
  blind by listening: the farmer's old voice (`onyx`) was guessed as 25–35 years old, `verse` as 60–65; `onyx` suits the
  villain (9/10, 81 Hz). The listening scorer is a machine and noisy; the user's ear decides.
- **Sound processing** (`voice.voice_filter`): `monster` layers a copy 7 semitones lower, `elder` adds a slight tremor. The
  strength follows the story: 0.9 during the fight over the field, 0.2 when they become friends. The low layer can
  swallow tone marks, so the transcribe-back step checks the PROCESSED version.
- **`toon/film.py`** builds by shot (each shot has its own background, framing, roles, lines, sound effects), with hard
  cut, dissolve, wipe, iris-out. The first film using it: `scripts/phim_quy_khong_lo.py`, 23 scenes, 78 shots, 10
  locations.
- **G1 takes 3 frames per scene** when a film has more than 12 scenes (previously 5). Short scenes drop by a third; the
  total number of checked frames still goes up (69 vs 45).

*Revisit if:* the user still hears the voices as fake — the next step is recording human voices.

## D-075 — Flat-shaded ink-outlined 3D characters replace SVG characters (2026-12-23)

The user complained that the 2D characters' arms overlapped, looked at two samples and chose ink-outlined 3D.
Backgrounds, props and text remain SVG.

- `storyforge/toon/solids3d.py` computes bones from the same old pose data; `toon/blender_characters.py` builds the meshes in
  Blender (EEVEE); `scripts/vai_3d.py` is the tale's two roles. The camera is orthographic, so a 3D hand lands exactly on
  the old 2D hand point: props, shots, mouth shapes and voices are unchanged. `--2d` rebuilds the old way.
- **The GPU occasionally shades a frame wrong** (empty, whole areas black, transparent; a few frames out of 2000). Each
  image gets a small separately rendered copy to compare against; beyond the threshold it is rendered again, and after
  three failures it raises.
- Only scenes 1–4 have been built and inspected. The 3D roles raise clearly if a scene needs something not built yet
  (the ogre role's not-yet-built list: bib, root whiskers, leaf pile, conical hat, towel…).
- A film whose pictures change must be scored by G1 again from the start.


## D-076 — An eight-position film crew, working sequentially and allowed to argue (2026-12-23)

The user asked who the film crew was still missing, then requested filling it out completely, each position a person with
expertise, creativity, not formulaic. Eight new positions plus the director's closing turn: `config/crew.yaml`,
`storyforge/direct/crew.py`, method in `docs/11-CREW.md`.

- Sequential rather than parallel, because each person must react to the ones before. The test audience alone must not
  read the crew's opinions, lest its praise and criticism follow them.
- Sending work back is allowed at most once per colleague, to avoid endless loops.
- The crew does not replace the screening gates. The list of gates that must be rerun is computed from the decisions by
  machine; the director cannot waive it (rules 1, 2).
- Not done: wiring the crew's decisions straight into the build code. The builder still reads the minutes and edits
  scenes.

## D-077 — The film crew is split into three stages, with four more positions and two producer approvals (2026-12-23)

Reviewing the first meeting round (D-076) showed the crew lacked people and joined too late: they only gave feedback
after the film was drawn; 35/82 comments piled into a single "build technique" item that had no dossier; 221 tasks were
assigned with nobody counting them; the test audience mentioned children drinking rainwater but no decision answered it.

- Added storyboard artist, set designer, production coordinator, build checker (doubling as child advisor). Split "build":
  character building is one position; background, animation and sound are done by their designers themselves.
  Screenwriter, director and voice direction become turns that can be called again.
- **Approve an animatic before real drawing** (`toon/animatic.py`): SVG sketches written by a model, filtered by a list of
  allowed tags, assembled with the existing voices.
- State is recomputed from the turn log, so when anything changes, the gates and animatic downstream expire by
  themselves, with nobody needing to remember.
- Music is not yet separated from sound effects. No localizer yet: waiting on the choice of dubbing or subtitles for the
  English version.

## D-078 — Build whole shots in Blender ("3D workshop"), stop pasting 3D people onto SVG backgrounds (2026-12-23)

The first 3D version of the film "The giant devil" (*Con quỷ khổng lồ*) pasted 3D people onto SVG backgrounds: feet did
not really touch the ground, arms could not wrap around the other one's finger, and when the camera moved the background
only slid flat. The crew's design board (D-077) called for exactly those things (the farmer hugging the devil's index
finger, an eye looking through a window, sitting behind a back watching the moon).

- `storyforge/toon/workshop.py` + `toon/bl/` + `scripts/shots/<shot>.py`; usage in `docs/12-WORKSHOP-3D.md`. `solids3d.py` is kept for
  films already made.
- Every frame is a pure function of `t`: parallel rendering, and re-rendering one frame needs no run from the start. The
  price is no springs; for lag use `timing.lagged`.
- One render run at a time (file lock): two runs × 4 Blenders choke the GPU, frames time out and it gets many times
  slower.
- The GPU sometimes shades both the image and the small comparison copy wrong. `odd_frames` compares against the two
  neighboring frames and then re-renders to compare; on c7 it caught 7/120 frames that came out different on re-render.
*Revisit if:* a 1080p frame exceeds about 3 seconds, or it must run on a machine without a GPU.

## D-079 — Sly voices instead of deep voices; the film plays faster than it was acted (2026-12-24)

The user watched the whole film "The giant devil" (*Con quỷ khổng lồ*) and commented: the devil's voice is too deep and warm, both roles
need to be witty, sly, with personality; the film a bit faster, fun and playful.

- The devil switches to `cedar` (+1 semitone, `monster` layer dropped), the farmer to `ballad` + `elder`. The devil's
  median pitch goes from 82 to 165 Hz. Menace lives in the picture and the character's size, not in the voice.
- `lively: true` in the voice sheet: read until there are four word-accurate takes, then keep the one with the most pitch
  movement (`voice._pitch_swing`). Each turn's `sec` is the room the picture left; running over costs points, sped up at
  most 1.18 times.
- Tried `gpt-audio-1.5` as the actor: lots of pitch movement but accented Vietnamese (word accuracy 0.31–0.63 against
  0.95 for `gpt-4o-mini-tts`). Not used. Directing in Vietnamese also gives clearer words than directing in English.
- Pacing: `examples/storyboards/<film>-timing.json` gives a playback factor per shot, 1.15 for the whole film, 1.08 for the
  moon-watching passage. Shot code and the sound table are still written in acting-time seconds. New frames are rendered
  at exactly those seconds rather than dropping frames, and voices are not time-warped. The film went from 265 to 232
  seconds.
- Faster music following the pace, plus a "sly" layer under the battle-of-wits passages: music goes from about 21% to 47%
  of running time. Deliberate silences are kept.
*Revisit if:* the user hears that the devil is no longer scary, or the voice vendor changes.

## D-080 — A person approves the G1 human queue with `crew approve … g1` (2026-12-24)

When G1 puts a film into `human_queue`, the film crew cannot proceed, and there was nowhere to record that a person had
looked and approved.

- Accepted only when the result is `human_queue` for exactly the latest version of the film. `error` is still BLOCK
  (D-017), and nobody can approve it by hand.
- The approval records a copy of every reason the machine blocked, the person's name and what they approved. Redoing any
  production work expires the approval.
- No thresholds loosened, no ruleset changes. Approving pictures is not approving publication.

## D-081 — The repository holds only the tools; scripts stay on the user's machine (2026-12-24)

The user decided: GitHub is where the film-building tools live; each person keeps their own scripts locally and does not
commit them.

- Outside git: `examples/` (except README), `out/studio/`, `scripts/shots/`, `scripts/phim_*.py` and scripts specific to one
  film, `assets/voice/`.
- In git: the build library `storyforge/`, per-tale rules `config/tales/`, the screening gate's regression cases and test
  fixtures in `tests/`.
- The 3D workshop reads film names and dissolve points from `examples/storyboards/workshop.json` instead of hardcoding them.
  The sound mixer moved into `toon/sound_fx.py`.
- `tests/test_repo_tools_only.py` blocks scripts slipping back into git. Older entries above mention files that now
  exist only locally.

## D-082 — Everything on GitHub is written in English (2026-12-24)

The repo is a shared tool (D-081), so branch names, commits, pull requests, code, comments, messages and docs are in English.

- Existing docs, comments and messages were translated; code behaviour did not change (checked by comparing the parsed code before and after, strings aside).
- Prompts, rubric text, rewrite notes, config text and reports are in English too. A prompt that needs Vietnamese output says so.
- Still Vietnamese on purpose, because it is data: the banned-word lexicon and the patterns that match Vietnamese text, narration, sample tales, regression cases, tale slugs and character ids.
- Identifiers, file names and command flags were renamed to English. Film code kept on a user's machine that imports the old names must be updated.
- The 3D workshop hashes parsed code instead of file bytes, so editing a comment no longer expires rendered frames.
- The 3D workshop guide is `docs/12-WORKSHOP-3D.md`.

## D-083 — Gemini 3.8 TTS becomes a voice provider, chosen per film (2026-12-25)

OpenAI shuts down `gpt-4o-mini-tts` on 6 January 2027, and its suggested replacement does not read a text word for word.
Native listeners also rank it last of ten models for Vietnamese (Voice Arena, 25 December 2026: Gemini 3.8 Flash 1122,
ElevenLabs v4 1083, MiniMax 2.8 HD 909, `gpt-4o-mini-tts` 831). The user listened to 18 samples and accepted Gemini.

- `provider: gemini_tts` shares the turn-by-turn reading, transcription check and take selection of D-073. A film's voice
  sheet selects it with `"provider"`, so films already recorded with OpenAI keep their cached voices.
- Library voices are all adults and list no region. Voices are therefore designed from a description (`voice_…` ids, kept
  in the film's sheet, expire after one year). Google's filter refuses child voices: children are played by adult voices.
- Age, gender and accent live in the voice, never in the style note. Style notes cost clarity: on three of Mận's lines the
  transcript match went from 0.50–0.55 with a note to 0.67–0.92 without (one take each). Start without a note.
- The Gemini transcriber is not calibrated yet; it mishears very short lines. Treat its score as a filter, not a verdict.
- The free tier allows 10 readings a day per model, so a whole film needs billing. A daily quota error is not retried.
*Revisit if:* the terms on services aimed at under-18s turn out to cover published videos (settle this before publishing),
or `openai_tts` is still the default in `voice.yaml` on 6 January 2027.

## D-084 — A story is clear only when a stranger can retell it (2026-12-25)

The user watched "Sự tích cây nêu" and could not follow it: no thread between scenes, too far from the folk plot, a look that did not hold together.
The crew's own test audience had reported following nearly everything. It had been given the script, the visual device, the approved ending and the shot notes.
Given only pictures and lines, a fresh viewer of the same film listed eleven places where they got lost.

- Tales carry a `spine` (what happens and because of what). The crew will not start without one.
- Two blind retellings before production is finished and one on the finished film are compared with the spine, each judgement backed by a quote.
- The screenwriter declares who guides the audience and what words tie each scene to the one before; the machine checks they are spoken.
- New roles: story editor, stranger, art director, costume and prop adviser. New producer approvals: the story card, and the look with the voices.
- `verbal_comedy` allows a narrator 35% of the words instead of 20%.
- Work only a real person can do needs that person's name, and blocks publishing until done.
- Films started before this decision keep their logs, but running the crew on them again asks for the new steps.
- Trial on the same tale, heard as on the radio by the same kind of model: the old script left all six plot points half understood; a script written
  under the new rules had all six retold with their reasons. One run each, simulated listeners, that script never screened or filmed.
*Revisit if:* real children retell a film the blind viewer failed, or fail one it passed.

## D-085 — The crew gets an ear, and it is told nothing (2026-12-25)

*Problem:* no role heard the film; voices, music and effects were judged from tables.

*Decision:* a listening step after production, through Gemini because Claude takes no audio. The listener gets short pieces of sound and no words, names
or character notes. The machine does the comparing.

*Why blind and in pieces:* measured on the finished "Sự tích cây nêu" and on a copy damaged on purpose (demon's voice raised by 1.7 in pitch, one line drowned in noise).

| | Whole film at once, character notes given | Short pieces, nothing told |
|---|---|---|
| Demon turned squeaky | "deep, gruff, fits the role" | heard as a woman, reported |
| Noise at 82 s | reported at 122 s | reported at 82 s |
| Untouched film | 94% of words, 3 false `must` | 96% of words twice, no `must` |
| Damaged film | last 40 s skipped without a word | every piece heard |

One film, one damaged copy, two listenings of the untouched film. The film's whispered lines near the end were called too quiet both times.

*Limits:* one model's ear. It never clears the film for publishing; a person still listens.

*Revisit if:* a person hears a fault the listener missed, or it blames lines people hear without effort.

## D-086 — The crew decides, the producer comments on the finished film (2026-12-25)

*Problem 1:* four approvals per film made the user steer every step. They asked for a crew that decides by itself, gets remarks on the result, and improves from film to film.

*Decision:* the crew signs the story card, the animatic and the look (`self_signed`), each with a note of what was still weak. Remarks on the finished film go
in with `feedback`, word for word. The build checker and the director now see every remark ever made when they judge a finished film, not only those addressed to them.

*Unchanged:* G0, G1 and G2 fail closed, a film in the human queue waits for a person, and only the user can clear publishing.

*Problem 2:* the stranger's first retelling of "Đẽo cày giữa đường" was void. Four kinds of agent started from the chat, one of them nested, all had the user's
message in context, with the whole plot. Earlier blind results obtained through agents may have the same flaw; this was not checked.

*Decision:* `blind` roles are answered by Gemini, which receives only the request.

*Limits:* Gemini knows the tale too. Asked afterwards, it admitted it once and denied it once while naming the title.

*Revisit if:* finished films keep coming back with remarks an approval would have caught earlier.

## D-087 — ElevenLabs v4 becomes a voice provider, chosen per film (2026-12-26)

Gemini stopped a film halfway: 100 readings a day per model on Tier 1, and people on Tier 2 report the same cap. The user heard six lines of
"Đẽo cày giữa đường" read by both and chose ElevenLabs. The same listener, twice per clip, matched 0.50–0.89 of the words for Gemini and 0.50–1.00 for ElevenLabs.

- `provider: elevenlabs_tts` shares the turn-by-turn reading, cutting and take selection of D-073. A film's sheet selects it with `"provider"`.
- Only the approved line is sent. Style notes are dropped, because this model takes no separate instruction and might read them aloud.
- Gemini still transcribes, so the reader does not judge itself.
- A take heard as a swear word (`reject_heard`) loses: "đẽo" was once heard as one.
- Matching ignores where the tone mark sits ("khoẻ", "khỏe") and accepts "tôi" for "tui", which transcribers write for the Southern word. It therefore cannot tell if a voice really said "tôi".

*Limits:* ElevenLabs read the six lines about 30% slower. The free plan keeps 3 voices, cannot design voices through the API and lists no commercial licence. Terms on content for children were not checked: settle them before publishing.

*Revisit if:* the listener keeps missing words people hear clearly, or a film has to be published.

## D-088 — Four checks moved to the front, where a mistake is still cheap (2026-12-27)

A review of "Đẽo cày giữa đường" asked where its trouble came from. Outside services set most of it off, but the damage came from finding out late.

| What happened | Now |
|---|---|
| The dog's "nghĩ đã" sounded like "nghỉ đã" (rest). The producer noticed; the listener had called it easy twice, because a transcriber spells what the context suggests | `lines`: before anything is recorded, a reader who knows nothing gets every line alone, with the sounds the accent merges already merged (`direct/homophones.py`). A sound-alike goes back to the writer, twice at most, then the director must answer |
| All 23 shots were animated while the look waited for voice samples, then redone after the art director saw them | the art director judges the pictures without waiting for voices, with the moderation filter's result in hand; the workshop refuses `--clip` until the look is signed |
| A repaired arm looked like an aimed gun; another went through the dog's head. Both were found after assembly | `fixes`: a separate person compares before and after as soon as the job is handed in. The workshop runs four preview frames through the filter before every full render |
| 20 of 28 lines stayed unread: 100 readings a day, six takes a line | readings are counted first (`produce/quota.py`). Takes shrink to what fits; a run that cannot give every line one take does not start |
| Three GPU resets in 80 s under a running render, at two Blenders | one Blender by default, reset reports watched while rendering, the first one stops it (`core/gpu_watch.py`) |

Tried on the film's first draft: the reader took "Để bác nghĩ đã" for "nghỉ", as the producer had. It also questioned "nữa" (nửa, half), which is a fair point about the sound but would rarely mislead.

*Not changed:* G0, G1 and G2. The early filter never counts as a pass, and `--despite` only allows a render; G1 judges the finished film again.

*Limits:* the check knows tones and first consonants, not a voice that mumbles; one model reads. The quota ledger sees only this project on this machine, and the ElevenLabs month is approximate.
A picture shows whether a pose is broken, not whether a movement is. One Blender is about a third slower (59 against 91 frames a minute).

*Revisit if:* the writer keeps being sent back over lines nobody mishears, or the GPU resets with a single Blender.

## D-089 — Gemini TTS is the default voice; what the outside services can and cannot do (2026-12-27)

The default was still `openai_tts`, whose model OpenAI shuts down on 6 January 2027 (the transcriber on 26 February 2027). The suggested replacement may not read a text word for word.

- `provider: gemini_tts`. A film still picks another provider in its voice sheet. English gets an English library voice (`gemini.defaults`).
- `studio voice` offers the voices of the active provider and writes the provider into the sheet. It refuses ElevenLabs, whose voice ids belong to an account.
- A sheet without a provider that names only OpenAI voices is read as an OpenAI sheet, so old films keep their recordings. Once the model is gone, a changed line in such a film means recasting it.

Read on the providers' own pages on 27 December 2026:

| Service | Limit to know about |
|---|---|
| Gemini TTS | $9 per million audio tokens, $18 from 1 January 2027 (25 tokens a second). The terms bar using it in an app or service directed at under-18s; they do not mention finished videos |
| ElevenLabs | The free plan is for non-commercial use only. "Apps, products, or experiences" directed at under-18s need written approval on every plan |
| Google Cloud | The project is gone (D-069): `google_nl_moderate` answers 403, so the English version is blocked at G0. Chirp 3 used the same project |
| OpenAI Moderation | Free, text and images. No shutdown announced |
| YouTube | Since 2 November 2026, uploads from unverified API projects are no longer locked to private |
| TikTok | An app that has not been audited can only post privately |

*Limits:* the library voices are described from Google's list, not from a listening test. The reading of the terms is not legal advice.

*Revisit if:* a film is to be published (ask ElevenLabs or Google in writing first), or an English version is needed (reconnect Google Cloud, or decide to do without that filter).
