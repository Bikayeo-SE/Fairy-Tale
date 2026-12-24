# G0 design — the script screening gate (2026-09-16)

Approved. Follows `docs/03-COMPLIANCE.md`, `docs/04-CONTENT-RULES.md`, the seven rules in `CLAUDE.md`.

## Decisions settled with the user
- Missing provider key → **block** (fail closed) and print how to get the key (`docs/08-SETUP-KEYS.md`).
  `--skip-gates` is only for stub renders, warns loudly, writes "NOT THROUGH G0" to render_log.
- Rewrite on the **vi** version (the original), translate the changed scenes into en, then **each language** goes through the whole gate again.
- All four providers written in full: OpenAI Moderation, Google NL moderateText (en), Azure Content Safety, Gemini rubric.
- Regression: runner + 8 cases; the rest written gradually once keys are available.

## Modules
| File | Job |
|---|---|
| `comply/ruleset.py` | strict loading of `config/rules/ruleset-v1.yaml`; lexicon matching on syllable boundaries; `ruleset_version` |
| `comply/providers.py` | `Provider` protocol + 3 classifiers; error/timeout → `ProviderError` |
| `comply/rubric.py` | Gemini Flash-Lite, JSON schema: 9 dimensions 0–3/scene, `forbidden_beat` matching, `required_beats`, peril |
| `comply/ip_check.py` | denylist of names/studios/titles in narration + image_prompt |
| `comply/rewriter.py` | R1 word swap (only if the scene is clean) · R2 Gemini rewrite per replacement/rule · cut_scene/cut_ending · R3 human queue |
| `comply/gate_script.py` | G0: each lang → lexicon → providers → rubric → two-key → rewrite → rescreen from scratch; max 3 rounds |
| `comply/screenings.py` | JSONL `out/screenings/` with exactly the columns of the `screenings` and `rewrites` tables |
| `comply/regression.py` | `python -m storyforge.comply.regression` |
| `ingest/translate.py` | translates scenes vi→en with Gemini |
| `config/comply.yaml` | model ids, provider on/off, timeouts |

## Verdicts
`pass` · `blocked` (with reasons tied to scene + rule) · `error` (provider failure — treated as a block, no rewrite, not queued) · `human_queue` (after 3 rounds).

Two-key: block if *any* of: hard lexicon · banned euphemism · IP · provider flag · rubric ≥2 in any dimension · missing required_beat · B-4 peril > 30 s estimated.

## Testing
Unit tests with fake providers/rubric/LLM: fail closed, two-key, 3 rounds → human_queue, per-lang screening, logs carry ruleset_version + model_version + text before/after.
8 regression cases: co-be-quang-khan-do clean, tam-cam clean, tam-cam-raw, tam-cam-euphemism, nang-tien-ca-raw, nang-tien-ca-euphemism, co-be-quang-khan-do-belly-cut (B, rewritable), co-be-quang-khan-do-missing-beat.
