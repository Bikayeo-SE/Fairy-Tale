# TODO

Updated 2026-09-21. Every module in `docs/01-SPEC.md` section 5 now has code and tests with fakes;
Postgres, the policy watcher and the queue/worker have run for real on the dev machine. The rest falls into three groups.

## A. Needs new API keys (per docs/LOOP-FINISH.md)
- [ ] G0/G1/G2 with real APIs: `python -m storyforge.comply.regression` — check whether the 6 euphemism cases are
      blocked; adjust the `comply/rubric.py` prompt, do not loosen thresholds. Case `tam-cam-boiling-water` declares
      `lexicon_miss` → decide on ruleset v2 (add "nước sôi", boiling water), record in DECISIONS.
- [ ] Gemini images + G1: check the model names in `config/images.yaml`; run `render_one --stub-voice`;
      look over `assets/chars/`, `assets/scenes/` by eye; calibrate `MIN_COLOR_FRACTION`/`max_distinct_colors`
      on real images; pick ≤3 anchor images into `assets/style/` (D-019).
- [ ] Chirp 3 HD TTS + WhisperX: `pip install whisperx google-cloud-texttospeech`; check the voice names
      in `config/voice.yaml`; check `words.json`.
- [ ] YouTube: `yt_auth.py` → `yt_reporting create-jobs` RIGHT AWAY → audit form → real upload → `--check`
      → G3. Check that `GoogleYouTube._translate` recognises 429 correctly on a real error.
- [ ] Reporting API: check `yt_reporting.COLUMN_MAP` against the real CSV on the first download.
- [ ] TikTok: `tiktok_auth.py` → app audit → `publish_one --platform tiktok` (confirmation screen).
- [ ] Telegram/email: `advise.report` sends for real.
- [ ] After 30 days of data: tune the `advise/rules.py` thresholds (0.6× CTR, 0.7× retention, 3× breakout,
      3 days stale, 48 h/100 TikTok views) and the `trends.yaml` weights (D-026).

## B. Technical debt that can be done without keys
- [x] Background music: `assets/music/manifest.json` + `config/music.yaml`, rotated per ruleset (D-027).
      Still missing: download real music and fill in the manifest (see `manifest.example.json`).
- [x] Two-pass `loudnorm` (`measure_loudness` → measured_* + linear=true); ebur128 test ±0.5 LU.
- [x] `assemble`: `perspective` engine replaces zoompan (D-028) — 120 s for a 126 s stub video, 0.16 px jitter.
      The x264 preset has no effect (measured with `scripts/measure_jitter.py`). Line art measured with
      `scripts/compare_engines.py`: only hard 1 px lines alias slightly → option `perspective_prescale_width: 1620`.
      Remaining: check on real Gemini images.
- [x] TTS rate limiter shared via the `rate_limits` table (FOR UPDATE, DB clock); no DB → per-process.
- [x] G0 providers run in parallel per scene (`providers_parallelism: 4` in comply.yaml), order preserved,
      any error still fails closed.
- [ ] The lexicon is Vietnamese only; the en version relies on providers + rubric. Ruleset v2 could add `lexicon.en_*`
      (a human decision — rule 6). The proposal is recorded in DECISIONS.md P-001, waiting for real regression data.
- [ ] Google NL `FLAG_CATEGORIES`/threshold 0.5 is a guess — calibrate on real data.
- [x] Watcher: the `review <alert_id> --by --decision` command writes to alerts.jsonl, sync updates `policy_alerts`,
      the morning report counts only `decision IS NULL`. Real run 2026-09-21: 3/3 alerts were noise → `_NOISE_LINE`
      (a date/number standing alone) + `keywords` for blog/newsroom (docs/03-COMPLIANCE.md). Those 3 alerts still
      await a person's `review` in `out/policy/alerts.jsonl`.
- [x] `retention_cliff`: `renders.render_log` missing → read `out/work/<story>/<lang>/render_log.json`; only when
      neither exists is it reported by % mark. The scene is attributed by the midpoint of the drop interval.
- [x] Manually posted videos: `python -m storyforge.publish.publications add --platform tiktok --lang vi --video-id <id> --story <id>`
      → `extra.post_ids` for tiktok_poll; G3 checks with video.query (there is no publish_id).
- [ ] Batch API for images (50 % cheaper) once volume makes image cost significant (D-020).
- [ ] Publishing time by audience: `queue enqueue --run-after` exists; automatic time selection from
      `metrics_daily` data (peak viewing hour) is not done.
- [ ] VPS deployment: `deploy/systemd/README.md` — not tried on a real Linux machine. `scripts/check_units.py`
      + `tests/test_deploy_units.py` already check unit ↔ module ↔ schedule table (found a literal line-break bug
      in the enable command in the README).

## C. Rendering multiple frame formats (D-032, 2026-09-21)
- [x] `PUBLISH_ENABLED` (.env) — off = render only. `--format vertical,horizontal`; output in
      `out/renders/<slug>/<chapter>/`. Each format has its own image set + G1; voice is shared.
- [x] Real render of `co-be-quang-khan-do-01` vi, both formats, through G0 (1 rewrite round) + G1 (1 regeneration
      per format) — 2026-09-21. Horizontal layout matches `layout_hint`, characters consistent, subtitle margins
      correct, −16.0 LUFS. Fixed along the way: G1 counts colours by cluster (`merge_distance`), Vertex 429 waits
      ≥ 20 s, `NO_IMAGE` = refusal, Gemini 1K image = 768×1376 → cover the frame before perspective, pinned
      scikit-learn 1.5.2 (App Control).
- [x] The en version of the same tale, both formats (2026-09-21): G0 en scored separately — round 0 blocked by
      B-4@5, Google NL@7, OpenAI@4–6 (English is flagged harder than Vietnamese), passed after one rewrite
      round; 116 s, −16.3 LUFS; horizontal subtitles 25 cues vs 32 vertical. Fix: Google NL REST needs
      `x-goog-user-project` when using user ADC.
- [ ] Shorts ≤ 60 s: not available; if needed, "format" must also carry the length (see D-032).

## Phase 2 (docs/07-MOTION.md, D-012)
- Deterministic animation (python-lottie, Rhubarb lip sync) — only after the daily report shows which kind of
  scene retains viewers best (week 8+ of the plan).
- AI video for non-character elements (clouds, water, fire) — after deterministic animation.
