# Put your scripts here

Every file in this directory (except this one) is outside git: the repo contains tooling only, and everyone keeps their scripts on their own machine (D-081).

| Put it in | What it is |
|---|---|
| `examples/<slug>-01.json` | script |
| `examples/storyboards/<film>.json`, `-voice.json`, `-timing.json`, `-marks.json` | director's sheets: storyboard, voice, screening pace, line timing marks |
| `examples/storyboards/workshop.json` | which film the 3D workshop is building: `{"script": "examples/<film>.json", "dir": "<film>", "dissolves": [["c1", "c2", 12, "head"]]}` |
| `scripts/shots/`, `scripts/phim_*.py`, `scripts/tieng_*.py` | the film's own build code (docs/12-WORKSHOP-3D.md) |
| `out/studio/<film>/` | the film crew's records |

## Script template

```json
{
  "story_id": "tale-name-01",
  "tale_slug": "tale-name",
  "style_key": "textbook-2color",
  "spot_color": "#A6462E",
  "target_age_tier": "younger",
  "characters": ["character-id"],
  "scenes": [
    {"idx": 1, "vi": "Lời kể tiếng Việt.", "en": "English narration.", "image_prompt": "description of the scene picture", "chars": ["character-id"]}
  ]
}
```

`tale_slug` must have tale rules at `config/tales/<slug>.yaml`. For scripts with dialogue, a genre and `show`: see docs/10-GENRES.md and
the sample `tests/fixtures/lines-script.json`. Quick try without keys: `python scripts/render_one.py tests/fixtures/gems-script.json --stub-images --stub-voice --skip-gates`.
