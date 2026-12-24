# LOOP-STATE — state of the completion loop (docs/LOOP-FINISH.md)

Last updated: 2026-09-21  ·  API money spent (estimate): ~0.10 USD (≈100 Flash-Lite rubric calls) / cap 5.00

## Definition of Done
- [ ] DoD-1 Reporting jobs vi + en
- [ ] DoD-2 30-case regression meets thresholds with the real API
- [ ] DoD-3 Real render of one tale, both versions, through G0/G1, watched by eye
- [ ] DoD-4 YouTube vi/en public, G3 clean
- [ ] DoD-5 TikTok vi through the confirmation screen (human)
- [ ] DoD-6 Operations loop run for real (reporting fetch, rules, Telegram report, watcher)
- [ ] DoD-7 Tests/lint green, TODO clean
- [x] DoD-8 Week 8+ trends — code + tests done 2026-09-19 (not yet run for real; run `observe.trends` + `advise.score` in 4.7)

## Steps (per LOOP-FINISH §4)
| Step | Status | Evidence / notes |
|---|---|---|
| 4.1 Preflight | partial | 2026-09-21: Google ADC OK, 8 APIs enabled, billing ON, TTS Chirp3 OK, Vertex Gemini OK; OPENAI_API_KEY wrong (401) → waiting on a human |
| 4.2 create-jobs | not yet | |
| 4.3 Regression | rubric-only 14/14 | `scripts/rubric_ab.py` with gemini-3.5-flash-lite (D-030, D-031); the full 30-case suite waits for OPENAI_API_KEY |
| 4.4 Image render (stub voice) | not yet | |
| 4.4 Full render vi,en | not yet | |
| 4.5 YouTube upload vi/en | not yet | |
| 4.5 --check → public | not yet | |
| 4.6 TikTok (human) | not yet | |
| 4.7 Operations | not yet | |
| 4.8 Trends | code done | trends.py, score.py, report section; only needs a real run |
| 4.9 Close out | not yet | |

## Waiting on
- A valid OPENAI_API_KEY (currently 401) → run `python -m storyforge.comply.regression`
- YT_CLIENT_ID/SECRET + yt_auth.py → create-jobs

## Turn log
<!-- each turn: date time · what was done · result · money · what the next turn does -->

## What the next turn does
4.1 then 4.2.
