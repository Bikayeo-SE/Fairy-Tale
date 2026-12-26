# FairyTale

A toolkit that turns a fairy tale script into a screened, animated children's video, in Vietnamese and English.

It covers the whole path: choosing a genre, writing and directing with a crew of AI roles, screening every script and
image before it can move on, recording voices, animating in 2D or 3D, assembling the film, publishing, and reading the channel's results.

**This repo holds the tool only.** You write your own scripts and keep them on your machine, in `examples/` (outside git).
The template is in [examples/README.md](examples/README.md).

## How a film moves through it

```
script → G0 script gate → images / animation → G1 image gate → voice, subtitles, assembly → G2 upload gate → publish → G3 enforcement watch
```

The gates **fail closed**: an API error or a timeout counts as a block. A rewritten script goes through every check again,
and after three rounds it waits for a person.

There are three ways to make the pictures:

| Path | What you get | Needs | Start with |
|---|---|---|---|
| Illustrated | still artwork with camera moves, or cut-out puppets | Gemini key | `scripts/render_one.py` |
| Staged 3D | mesh characters on a planned stage | Blender, meshes you download | `render_one.py --stage3d`, [design](docs/superpowers/specs/2026-09-24-stage3d-design.md) |
| 3D workshop | ink-outlined cartoon, every shot built whole in Blender | Blender and a GPU, shot code you write | `storyforge.toon.workshop`, [guide](docs/12-WORKSHOP-3D.md) |

## Status

| Part | State |
|---|---|
| Script and image gates, voices, 3D workshop, film crew | used for real on a full demo film (3 min 52 s, 69 shots), on a developer machine |
| Policy watcher, Postgres queue and worker | run for real on a developer machine |
| YouTube and TikTok publishing, enforcement watch, analytics | written and tested against fakes only, no platform keys yet |

Films are built horizontal, 16:9. The renderer can still produce vertical 9:16 when asked.

## Quick start

You need Python 3.12 and `ffmpeg` on your PATH.

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Render the bundled sample with placeholder images and voice. It needs no keys and takes about a minute:

```bash
python scripts/render_one.py tests/fixtures/gems-script.json --stub-images --stub-voice --skip-gates --out out/renders/sample/sample.mp4 --work-dir out/renders/sample/work
```

`--skip-gates` is for trying the tool. A video made with it must never be published.

### For real work

1. Copy `.env.example` to `.env` and fill in the keys you need: [docs/08-SETUP-KEYS.md](docs/08-SETUP-KEYS.md).
2. Add the tale's content rules in `config/tales/<slug>.yaml`, and write the script in `examples/`.
3. Optional tools: Blender (set `BLENDER_BIN`) for 3D, Rhubarb (set `RHUBARB_BIN`) for lip-sync, `playwright install chromium` for 2D drawing.

By default the gates are scored by Claude, with OpenAI moderation as a second opinion. A run may stop at
"waiting for an answer at `out/claude_llm/<key>/`": have a **separate** agent read `request.json` and write `answer.json`,
then run the same command again. Whoever builds the film never answers for the gate.

## Everyday commands

```bash
# write and direct
python -m storyforge.direct.genre choose <tale_slug>            # which genre suits the tale
python -m storyforge.direct.genre check examples/<film>.json    # does the script follow its genre
python -m storyforge.direct.crew run examples/<film>.json       # film crew: moves to whoever is next, decides by itself, stops at the finished film
python -m storyforge.direct.crew status examples/<film>.json

# build
python scripts/render_one.py examples/<film>.json --lang vi     # illustrated path, through G0 and G1
python -m storyforge.toon.workshop c15 --inspect 9              # 3D workshop: a contact sheet of one shot
python -m storyforge.toon.workshop c15 --clip --full            # 3D workshop: the whole shot at 1920×1080
python -m storyforge.toon.workshop --film                       # 3D workshop: assemble the film and score G1

# publish and observe (needs platform keys and PUBLISH_ENABLED=true)
python scripts/publish_one.py out/work/<story_id> --lang vi --platform youtube   # G2, then upload as Private
python scripts/publish_one.py --check                                           # later: make it public once ready
docker compose up -d db && python -m storyforge.core.db migrate                 # Postgres for the queue and reports
python -m storyforge.advise.report --dry-run

# maintain
python -m storyforge.comply.watcher                             # did a platform policy change?
python -m storyforge.comply.regression                          # 35 screening cases, run after any model change (needs keys)
ruff check storyforge/ && pytest tests/
```

## What is where

| Folder | Content |
|---|---|
| `storyforge/comply/` | gates G0–G2, rubric, rewriter, policy watcher |
| `storyforge/direct/` | genres, screenwriter and director, the film crew |
| `storyforge/produce/`, `animate/` | images, voices, subtitles, cut-out animation, assembly |
| `storyforge/stage/`, `toon/` | staged 3D, 2D cartoon, the 3D workshop, synthesised sound |
| `storyforge/publish/`, `observe/`, `advise/` | upload, enforcement watch and analytics, daily advice |
| `config/` | content rules, tales, genres, crew, styles, voices |
| `tests/regression/` | sample tales that check the screening gate |

Prompts, configuration and docs are in English. The banned-word lexicon, the narration and the sample tales are Vietnamese data: they are what the gate screens and what the voices read.

## Documentation

| Document | Content |
|---|---|
| [01-SPEC](docs/01-SPEC.md) | architecture, pipeline, data model, cost |
| [03-COMPLIANCE](docs/03-COMPLIANCE.md), [04-CONTENT-RULES](docs/04-CONTENT-RULES.md) | the gates and the content ruleset |
| [05-ART-DIRECTION](docs/05-ART-DIRECTION.md), [07-MOTION](docs/07-MOTION.md) | the printed look and deterministic motion |
| [06-COPYRIGHT](docs/06-COPYRIGHT.md) | adapting old tales safely |
| [08-SETUP-KEYS](docs/08-SETUP-KEYS.md) | how to get each API key |
| [10-GENRES](docs/10-GENRES.md), [11-CREW](docs/11-CREW.md), [12-WORKSHOP-3D](docs/12-WORKSHOP-3D.md) | genres, the film crew, the 3D workshop |
| [DECISIONS](docs/DECISIONS.md) | every decision with its reason |

Contributors and coding agents: read [CLAUDE.md](CLAUDE.md) first, it lists the seven rules that must not be broken.

## Three constraints behind the design

- **TikTok does not allow fully automatic posting.** A person must confirm each post on a real screen.
- **Original fairy tales often break children's content policies.** The ruleset decides what gets written, it is not an afterthought.
- **Platforms demonetise mass-produced look-alikes.** Each film needs its own genre, visual device, voices and look.
