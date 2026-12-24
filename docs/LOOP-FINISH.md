# LOOP-FINISH — prompt for the product completion loop

> Use: `/loop Read docs/LOOP-FINISH.md and follow the process in it exactly.`
> Each wake-up is one turn. State between turns is recorded in `docs/LOOP-STATE.md`.

## 0. Read first, every turn

1. `CLAUDE.md` (seven rules, pipeline order, pitfalls) — do not violate them, do not reorder.
2. `docs/LOOP-STATE.md` — which work is done, what is being waited on, how much has been spent.
3. `TODO.md` — remaining debt.
4. Project memory (loaded automatically) — especially dev machine quirks.

## 1. Goal — the "final product" (Definition of Done)

The loop ENDS (call `stop`) when ALL the boxes below are ticked in `LOOP-STATE.md`, each with evidence (command run + output/path):

- [ ] **DoD-1** Reporting API: `jobs.create()` has created all 4 report types for both the vi and en channels (evidence: output of `yt_reporting create-jobs`).
- [ ] **DoD-2** The 30-case regression suite runs with the real API and **meets the thresholds** (`tests/regression/report.json` → `passed: true`): 0 false blocks on clean, 0 leaks on tier_a_raw/euphemism, ≥80 % of tier_b successfully rewritten.
- [ ] **DoD-3** One tale (default `examples/co-be-quang-khan-do.json`) goes through the whole REAL chain: character sheet + Gemini images through G1, Chirp 3 HD voice, WhisperX, both vi/en versions in `out/renders/`, `gate_status.json` has `g0_passed` and `g1_passed` = true. The images and one frame with subtitles have been looked at by eye (Read PNG) and remarks recorded.
- [ ] **DoD-4** Both vi/en versions are on YouTube via G2 (`out/publications.jsonl` has `platform_video_id`), switched to **public** after the safety window (`publish_one --check`), G3 (`observe.enforcement`) run at least once with no alarm.
- [ ] **DoD-5** TikTok: at least the vi version has been posted through the confirmation screen with a person (the loop CANNOT do this itself — see §4.6).
- [ ] **DoD-6** The operations loop run fully for real once: `yt_reporting fetch` (after the first report appears, usually ≥ 1 day after creating the job), `advise.rules`, `advise.report` **actually sent to Telegram** (no `--dry-run`), watcher.
- [ ] **DoD-7** Whole `pytest` green, `ruff` clean, `TODO.md` has no item left saying "not yet run for real"; items that cannot be done are moved to the "Phase 2" section with a one-line reason.
- [ ] **DoD-8** (if turns remain) Week 8+: `observe/trends.py` + `advise/score.py` per `docs/02-PLAN.md`, with tests, and topic suggestions appear in the morning report.

## 2. Delegated authority — may be done WITHOUT asking again

- Spend API money for: the 30-case regression, at most 2 real tale renders, regenerating images per G1. **Cap 5 USD** — record the estimate for every paid call in `LOOP-STATE.md`; at 4 USD stop and ask.
- Upload YouTube Private and switch to public when `publish_one --check` says the conditions are met (still through the 2 h window + G3).
- Propose **and apply** ruleset v2 (`config/rules/ruleset-v2.yaml`, point `config/comply.yaml → ruleset_file` to it), for example adding "nước sôi" (boiling water), "dội nước sôi" (pouring boiling water) to `narration_hard_block`. Mandatory: record a D-0xx entry in `docs/DECISIONS.md`, bump `version`, rerun the regression, update `tests/regression/cases/tam-cam-boiling-water.expect.json` (drop `lexicon_miss`).
- Edit rubric/rewriter/VLM prompts, model names in `config/*.yaml`, the color count threshold, `imagegen.py` if the SDK differs from assumptions — as long as tests stay green and it is recorded in DECISIONS if it is a decision.
- Install missing Python packages (`whisperx`, `google-cloud-texttospeech`, …).

## 3. MUST ask / MUST stop

- A missing key or outside permission (YouTube audit not finished, TikTok app not approved, broken refresh token): **stop the loop** (`stop`), list exactly the `.env` variables / outside tasks needed, with the section in `docs/08-SETUP-KEYS.md`. No simulating, no `--skip-gates` to "get it done".
- Regression below thresholds after 3 rounds of prompt adjustment: stop, present which cases leak/are falsely blocked and the options, ask.
- G3 alarm (rejectionReason, ytAgeRestricted, region block): stop immediately, post nothing more, report.
- Anything outside the §2 authority, or exceeding the money cap.
- Posting to TikTok: needs a person to type at the confirmation screen — the loop only prepares and hands over the command.

## 4. Order of work (do in sequence; each turn works until it has to wait)

### 4.1 Preflight (every turn, quick)
```bash
python -c "import os,dotenv;dotenv.load_dotenv();print([k for k in ['GEMINI_API_KEY','OPENAI_API_KEY','GOOGLE_APPLICATION_CREDENTIALS','YT_CLIENT_ID','YT_REFRESH_TOKEN_VI','YT_REFRESH_TOKEN_EN','TIKTOK_CLIENT_KEY','TELEGRAM_BOT_TOKEN','DATABASE_URL'] if not os.environ.get(k)])"
python -m storyforge.core.db check && python -m storyforge.core.db migrate
python -m pytest tests -q && python -m ruff check storyforge scripts tests
```
Missing keys → §3. On the Windows dev machine: ffmpeg is on PowerShell's PATH (see memory), `PYTHONUTF8=1`.

### 4.2 Reporting jobs — DO IT NOW, before everything else (the 30-day backfill counts from creation)
```bash
python -m storyforge.observe.yt_reporting create-jobs
```

### 4.3 Regression with the real API
```bash
python -m storyforge.comply.regression --cases co-be-quang-khan-do-clean,tam-cam-euphemism   # quick try
python -m storyforge.comply.regression                                                       # all 30
```
Read `tests/regression/report.json`. A euphemism case leaks → adjust `comply/rubric.py` (rule 1 of the prompt), do NOT loosen thresholds. A clean case is blocked → look at `initial_blocked_by`: if it is due to the lexicon (a harmless word such as "chặt chẽ", meaning tight/rigorous) then R1 must be able to rewrite it, and the case still `pass`es on the first round only when the lexicon does not hit — consider editing that case's script or ruleset v2. Apply v2 per §2 if needed.

### 4.4 Real render
1. Images only first, cheap: `python scripts/render_one.py examples/co-be-quang-khan-do.json --stub-voice --lang vi`
   - SDK/model name errors → edit `config/images.yaml`, `produce/imagegen.py`.
   - Look at `assets/chars/co-be-quang-khan-do/*.png` and `assets/scenes/<story>/*.png` with Read: characters consistent? exactly two colors? lines thick enough? Record remarks in LOOP-STATE. If the style looks good, choose ≤3 images and copy them into `assets/style/` (D-019).
   - G1 blocks a lot → adjust the color count threshold or the prompt, record in DECISIONS.
2. With full audio: `pip install whisperx google-cloud-texttospeech` then `python scripts/render_one.py examples/co-be-quang-khan-do.json --lang vi,en`
   - Check: `ffprobe` 1080×1920, duration matches `timeline.json`, extract one frame with subtitles (Read); if you cannot listen, check that `words.json` has reasonable timestamps.

### 4.5 Publish to YouTube
```bash
python scripts/publish_one.py out/work/co-be-quang-khan-do-01 --lang vi --platform youtube
python scripts/publish_one.py out/work/co-be-quang-khan-do-01 --lang en --platform youtube
```
Then **ScheduleWakeup ~2 hours 10 minutes** (do not poll early), on waking run `publish_one --check` and `python -m storyforge.observe.enforcement`. YouTube audit not finished (video stuck Private) → §3.

### 4.6 TikTok — needs a human
Record in LOOP-STATE and tell the user the exact command:
`python scripts/publish_one.py out/work/co-be-quang-khan-do-01 --lang vi --platform tiktok`
Then carry on with other work; next turn check whether `out/publications.jsonl` has platform tiktok.

### 4.7 Operations loop
- `python -m storyforge.comply.watcher` (already baselined; rerun to make sure there are 0 false alarms).
- `python -m storyforge.observe.yt_reporting fetch` — the first report usually appears after ~1 day; if not there yet, ScheduleWakeup to ~03:00 the next day (Vietnam time), do not repeat hourly.
- `python -m storyforge.observe.yt_analytics` after the video has been public ≥ 2 days.
- `python -m storyforge.observe.trends` then `python -m storyforge.advise.score` — the first time growth = 0.5 for every topic (no previous week yet); meaningful from day 8.
- `python -m storyforge.advise.rules` → `python -m storyforge.advise.report` (real Telegram). Read what was sent: does it really "tell you what to do once read"? Fix `render()` if not.
- `python -m storyforge.core.db import-jsonl` already ran by itself in the jobs above.

### 4.8 Week 8+ — CODE EXISTS (2026-09-19, D-026)
`observe/trends.py`, `advise/score.py`, the "Next week's topics" section in the report are written and tested. What remains: run for real in 4.7 and see whether the suggestions make sense; adjust the weights in `config/trends.yaml` if not.

### 4.9 Close out
- `TODO.md`: each item → tick with the date, or move to "## Phase 2" with a reason.
- `README.md` status; tick `docs/02-PLAN.md`.
- Save to memory: what has been verified with the real APIs (correct model names, real CSV columns, calibrated color threshold).
- One last `pytest` + `ruff`. Tick DoD-7. `stop`.

## 5. Process for each turn

1. Read §0. Run 4.1.
2. In LOOP-STATE, find the first step that is not done and not blocked. Work on it until done or until you have to wait.
3. Every command with a result → record it in LOOP-STATE (command, one-line result, estimated money if any).
4. On errors → superpowers:systematic-debugging; fix the root cause, add a test if it is a logic bug; do not cover it with stub/skip.
5. End of turn: update LOOP-STATE (the "Waiting on" + "What the next turn does" sections), then:
   - work can continue right away → ScheduleWakeup 60–120 s (`noop:false`);
   - waiting on time (the 2 h window, tomorrow's report) → ScheduleWakeup for exactly that interval (at most 3600 s, repeat until the time);
   - waiting on a human (§3) → say clearly what is needed, `stop`;
   - DoD complete → final summary + `stop`.
6. Never: edit `config/rules/` outside the §2 authority, transcribe audio into subtitles, post a version with `g0_passed=false`, retry 429 continuously, reorder the gates.
