# Prompt for a new session — the "render only" phase, no publishing yet

> Paste into a new Claude Code session, cwd = `D:\projects\Mine\FairyTale`:
>
> `Read docs/PROMPT-GROUP-B.md and follow it.`

## State as of 2026-09-21 (end of day)

- `main` at `46e594d`, local repo not pushed. 199 tests pass (when ffmpeg is on PATH — see "Check
  before starting"), ruff clean, Postgres Docker running, migrations 001–003 applied.
- `.env` has `DATABASE_URL`, `GEMINI_API_KEY`, `OPENAI_API_KEY`, `GCP_PROJECT_ID`; Google TTS/NL and
  Gemini go through ADC/Vertex (D-029). **`PUBLISH_ENABLED` not set = off** — the user said clearly: this
  phase focuses on rendering, **nothing gets posted to any platform yet**.
- **The first tale has been rendered for real, all 4 versions through G0/G1** (D-032 "Measured"):
  `out/renders/co-be-quang-khan-do/01/co-be-quang-khan-do-01-{vi,en}-{vertical,horizontal}.mp4`
  — vi 99 s / en 116 s, −16.0 / −16.3 LUFS. G0 scores each language separately: vi 1 rewrite round; en round 0
  was blocked by B-4, Google NL, OpenAI (English flagged more strongly) then rewritten and passed. 12 character
  sheets + 16 scenes cached in `assets/chars/`, `assets/scenes/<story>/<format>/`. Music still a stub sine.
- Group B (technical debt needing no keys) B1–B11 done — table at the end of the file.
- **Another session is halfway through** work in `comply/` (`gate_script.py`, `ip_check.py`, `rewriter.py`,
  `ruleset.py`, `tests/test_gate_script.py`, `out/regression-run.log`) — the regression with the real API.
  If `git status` still shows those files: **do not touch, no `git add -A`, no reset**; only
  `git add` exactly the files you changed.

### Six things that only showed up with the real APIs (fixed, tested — do not redo)
1. G1 color count: a 16-bin median cut failed 8/8 real images (noisy paper background) → count by clusters
   `style_check.merge_distance: 40`, real images have 3–5 clusters.
2. Vertex 429 for the image model is very tight (a few images per burst) → `imagegen` only retries 429/5xx, waiting 20–120 s
   × 8 attempts. One tale in two formats took ~25 minutes the first time, mostly waiting; the second language ~15 minutes.
3. `FinishReason.NO_IMAGE` when regenerating a sensitive scene → `SafetyBlocked` (the escalation ladder changes the prompt).
4. Gemini "1K" 9:16 images are **768×1376** → assemble covers the frame + center crops before perspective.
5. The `scikit-learn` 1.9 `.pyd` is blocked by App Control → `import whisperx` dies; pinned 1.5.2.
6. Google NL `moderateText` (only runs for `en`) called via hand-made REST with user ADC needs the header
   `x-goog-user-project`; missing → 403 → G0 fails closed. Now attached from ADC/`GCP_PROJECT_ID`.

## What to do in this session

1. **Start-of-session check** (section below), `git status` to see whether the comply session has committed.
2. **Second tale: Tấm Cám** — to check spot color rotation (`blue`, different from the first tale's `rust`)
   and the whole chain on a Vietnamese folk tale (which has the source attribution rule `required_attribution`):
   - Write `examples/tam-cam.json` with `story_id: tam-cam-01`, `tale_slug` not needed (inferred from the id).
     Source: `tests/regression/cases/tam-cam-clean.json` (8 clean scenes, but `characters: []` and
     scenes have no `chars` yet) — add `characters` per `config/tales/tam-cam.yaml: character_sheets`
     and `chars` for each scene; `spot_color` must be exactly the hex of `blue` in `style.yaml`;
     the vi version must contain the ruleset's `required_attribution.text_vi` sentence (see `config/rules/ruleset-v1.yaml`).
   - `python scripts/render_one.py examples/tam-cam.json --lang vi --format vertical,horizontal`
     run in the background (`run_in_background`). No `--skip-gates`. G0 goes to the human queue → stop, report.
   - Look at sheets + scenes by eye as for the first tale (PIL contact sheet → Read); check that `spot_color_streak`
     does not fire (`python -m storyforge.advise.rules` needs a DB with publications — none yet, skip).
3. **Review the real video at scene marks** (any tale): grab frames at `scenes[k].end_s ± 0,25 s`
   from `timeline.json` to see the xfade falling across the boundary; one mid-scene frame to see the Ken Burns
   drift; record remarks in `TODO.md` section C. The user should listen once themselves (voice, ducking).
4. **Real background music** if the user has filled in `assets/music/manifest.json`: re-render one format
   of the first tale (cached images), check `render_log.music` ≠ "stub", loudness still −16.

**Do not**: turn on `PUBLISH_ENABLED`; `--skip-gates` with real images/voice; edit `config/rules/`
(rule 6); Shorts ≤ 60 s; touch files the comply session is editing; regenerate cached images (costs money and
429 waits) unless the user asks.

## Required context

1. `CLAUDE.md` — seven rules, pipeline order, pitfalls.
2. `docs/DECISIONS.md` (D-001…D-032, P-001) — when changing design, record a D-0xx before editing code.
3. Project memory (loaded automatically): ffmpeg is not on the PATH of either the Bash or PowerShell tool → e2e skips
   silently; Bash heredocs unescape `\` and break on long strings → patch with a Python file written via
   the Write tool; commit with `git commit -F <file in scratchpad>`; `git add` exact files; real renders
   run in the background because > 10 minutes; read render logs with `tr -d '\0' < out/render-*.log | grep -a`.

Check before starting (PowerShell tool, must show **0 skipped**):
```powershell
$env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")
$env:PYTHONUTF8 = 1
python -m pytest tests -q; python -m ruff check storyforge scripts tests; python -m storyforge.core.db check
python -c "import whisperx; from google.cloud import texttospeech; print('ok')"
```

## How to do each item
1. Read the related files first; keep the style (English comments and names, tenacity for APIs).
2. Tests first or alongside; `pytest` + `ruff` before committing.
3. Commit item by item, message in English. No push.
4. Tick `TODO.md`, record D-0xx if it is a decision, update memory if there is a new quirk,
   **update this file** for the next session.

## Done (do not redo)

| Item | Commit | Notes |
|---|---|---|
| B1 background music: manifest + rotation per ruleset | `abe1146` | D-027; `assets/music/manifest.json` **filled in by a human**, not there yet |
| B2 two-pass loudnorm | `17171e1` | ebur128 test ±0.5 LU; real measurement −16.0 |
| B3 faster assemble: `perspective` engine instead of zoompan | `5d26e2f` | D-028; measured on real lines = zoompan |
| B4 watcher `review` | `7e86bf1` | sync `ON CONFLICT DO UPDATE` |
| B5 `publications add` for hand-posted videos | `89cede0` | G3 checks hand-posted TikTok with video.query |
| B6 G0 providers in parallel | `b1b0611` | `providers_parallelism: 4` |
| B7 shared TTS rate limiter | `0a48b54` | table `rate_limits`, migration 003 |
| B8 watcher run for real, noise filtering | `1da9882` | `_NOISE_LINE` dates/numbers, `keywords` blog/newsroom; 3 real alerts waiting for human review |
| B9 retention_cliff fallback render_log.json | `bb4b232` | `resolve_scene_ends` |
| B10 check systemd units without Linux | `1a3511a` | `scripts/check_units.py` + test |
| B11 measure perspective on line art | `ce9e547` | `scripts/compare_engines.py`; option `perspective_prescale_width` |
| Publish flag | `1599687` | `Settings.publish_enabled`; worker/publish_one |
| Vertical/horizontal format + chapter | `8414549` | D-032; `StyleConfig.for_format` |
| Real vi render + 5 fixes | `b10f2e0` | merge_distance, 429 backoff, NO_IMAGE, 768×1376, sklearn 1.5.2 |
| Real en render + Google NL quota project | `46e594d` | `x-goog-user-project`; `tests/test_providers.py` |
