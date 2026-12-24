# Design: publish flag, per-chapter paths, horizontal/vertical render

Date 2026-09-21. Approved by the user after brainstorming (three questions: chapter = the trailing number of story_id;
the horizontal version generates its own image set; the publish flag lives in `.env`, default false).

## 1. Publish flag

- `.env`: `PUBLISH_ENABLED=false`. `Settings.publish_enabled: bool = False`; accepts `true/1/yes`.
- `scripts/publish_one.py`: stops at the very top of `main` with a `ConfigError` saying how to enable it.
- `produce.worker.process`: renders everything; if the flag is off, does not call `publish_render`, does not write
  `tiktok_pending`; job `done`, `result.publish = {"*": "skipped: PUBLISH_ENABLED=false"}`.
- G0/G1/G2, the queue, render unchanged. `.env.example` has the variable.

## 2. Chapter and output paths

- `story_id` has the form `<slug>-<NN>`; `Script.chapter` = the number part, kept as a string (`"01"`). No
  numeric suffix (regression case `tam-cam-raw`) → `"01"`. `Script.slug` as before.
- Default output video: `out/renders/<slug>/<chapter>/<story_id>-<lang>-<format>.mp4`.
  `--out` still overrides: a file (one lang, one format) or a folder (default naming inside it).
- Intermediate folders: `out/work/<story_id>/<lang>/` holds `voice/`, `voice.wav`, `timeline.json`
  (shared by all formats); `out/work/<story_id>/<lang>/<format>/` holds `subs-<lang>.ass`,
  `filter_complex.txt`, `measure.ffmpeg.log`, `assemble.ffmpeg.log`, `music.wav` (stub),
  `render_log.json`, `gate_status.json`. `out/work/<story_id>/gate_status.json` (story level) also
  records `g1_passed` per format: `{"g1_passed": {"vertical": true, ...}}` — G2 reads the file in
  the format folder.
- Readers of `render_log.json` change their glob: `core/db.sync_from_jsonl` (`*/*/render_log.json` under
  `work/<story>`), `produce/music.recent_tracks_from_work` (`*/*/*/render_log.json`),
  `advise/rules.resolve_scene_ends` (looks for `<story>/<lang>/*/render_log.json`, prefers the file whose
  `output` equals `render_path`, otherwise takes `vertical`). `render_log.json` gains `format`.

## 3. Format

`config/style.yaml`:
```yaml
formats:
  vertical:
    output: [1080, 1920]
    aspect_ratio: "9:16"
    layout_hint: "vertical composition, characters in the middle of the frame, leave empty space above and below"
    subtitles: {font_size: 64, margin_v: 300, max_chars_per_line: 40}
  horizontal:
    output: [1920, 1080]
    aspect_ratio: "16:9"
    layout_hint: "horizontal composition, characters in the middle of the frame, leave empty space on both sides"
    subtitles: {font_size: 56, margin_v: 90, max_chars_per_line: 60}
default_formats: [vertical]
```
- `render.output`/`render.aspect_ratio` are removed from `style.yaml`; `StyleConfig.for_format(name)`
  returns a copy with `render.output`, `render.aspect_ratio`, `subtitles.*` replaced per format, and
  `render.format = name`. Downstream code (`stubs`, `align`, `assemble`, `images`) keeps reading
  `style.render.output` the same way. `load_style()` no longer has a direct `render`; anywhere that needs a concrete
  `StyleConfig` calls `for_format`. `prompt_suffix` has a `{layout_hint}` slot; `style_prompt`
  fills it per format.
- Scene images: `assets/scenes/<story_id>/<format>/NN.png` + `manifest.json`; `GenRequest.aspect_ratio`
  comes from `style.render.aspect_ratio`. Character sheets are shared (unchanged). `FakeImageGen`
  returns sizes by `aspect_ratio` (`16:9` → 1920×1080).
- G1 runs separately for each image set (one `gate_image.run` per format).
- Pipeline: G0 → chars → for each format: images → G1 → for each lang: voice/align/timeline (once
  per lang, cached in `work/<lang>/` if present) → .ass subtitles per format → music → assemble.
  `RenderOptions.formats: list[str]` (default `default_formats`); `render_one --format
  vertical,horizontal`; job payload `formats`. `RenderOutcome.outputs` keyed `f"{lang}/{format}"`.
- `publish.yaml`: `youtube.format: horizontal`, `tiktok.format: vertical`;
  `publish_render(work_dir, lang, platform)` reads the format from there, missing render → `ConfigError`.
  Unused while the publish flag is off.

## Tests

- Pure: `Script.chapter` + rejecting a story_id without a number; `for_format` changes exactly the right fields and keeps
  the rest; `style_prompt` contains layout_hint; default output paths; `scene dir` per format;
  FakeImageGen 16:9.
- e2e stub: `--format vertical,horizontal` for 1 lang → two mp4s of exactly 1080×1920 and 1920×1080,
  two `.ass` files with different `PlayResX`, correct `render_log.format`, voice synthesised only once
  (one `voice/` set).
- Worker: flag off → `publish` not called, job `done`, result has `skipped`.
- DB sync/music/retention read the new layout (fix existing tests).

## Out of scope

Changing the character sheet ratio; Shorts ≤ 60 s; real publishing; changes to Ken Burns/loudnorm/music.
