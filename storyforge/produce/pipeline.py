"""The core that renders one story — shared by scripts/render_one.py and produce/worker.py.

The step order follows CLAUDE.md: G0 → chars → [images → G1] per format → voice → align
→ assemble per (lang, format). There is no sys.exit here; the result is a `RenderOutcome`
and the caller decides the exit code.

gems-cutout (D-035, rig-cutout): after G1 on the backgrounds comes ground (vision measures the ground of each background, per format); after align comes
lipsync (once per lang) → puppet_render per scene in parallel (rig → puppet → frames → PNG sequence)
→ compose per scene in parallel (per lang/format) → G1 composited-frame tier (middle frame of each scene, first lang only,
no regeneration) → assemble takes the scene videos. Extra directories:
    out/work/<story_id>/<lang>/            mouth_cues.json ({"stub": bool, "cues": [...]})
    out/work/<story_id>/<lang>/<format>/   puppets/<idx>/<char>/%04d.png+meta.json (deleted after compose unless
                                           KEEP_PUPPETS=1), scenes/<idx>.mp4,
                                           logs/scene-XX.filter.txt, frames/<idx>.png
    Each format's render_log.json also has `ground_fallback` (scenes using the fixed grid) and `rig_fps`.
    Each format's gate_status.json also has `lipsync_stub` (fake lip-sync → G2 must block when publishing is on).

Formats (docs/superpowers/specs/2026-09-21-render-formats-publish-flag-design.md): each format
(vertical 9:16, horizontal 16:9) has its own scene image set and its own G1; voice + timeline
+ WhisperX are shared by all formats of one lang. Directories:
    out/work/<story_id>/<lang>/            voice/, voice.wav, timeline.json, words.json
    out/work/<story_id>/<lang>/<format>/   subs-<lang>.ass, filter_complex.txt, render_log.json, gate_status.json
    out/renders/<slug>/<chapter>/<story_id>-<lang>-<format>.mp4
"""

from __future__ import annotations

import functools
import json
import logging
import os
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from storyforge.animate import (
    asset_check,
    compose,
    ground,
    lipsync,
    motion,
    puppet_render,
)
from storyforge.comply import gate_assets, gate_image, gate_script
from storyforge.comply.llm import LLM, build_llm
from storyforge.comply.ruleset import load_ruleset
from storyforge.core.config import (
    ROOT,
    ConfigError,
    GemsStyleCfg,
    ImagesConfig,
    PaletteDef,
    StyleConfig,
    load_animate,
    load_comply,
    load_images,
    load_music,
    load_rig,
    load_settings,
    load_stage,
    load_style,
    load_tale,
    load_voice,
)
from storyforge.ingest.script_parser import Scene, Script, load_script
from storyforge.produce import (
    align,
    assemble,
    casting,
    chars,
    gems_assets,
    images,
    music,
    stubs,
    voice,
)
from storyforge.produce.imagegen import FakeImageGen, GeminiImageGen, ImageGen
from storyforge.produce.stubs import FakeGemsGen, StubVision
from storyforge.stage import plan as stage_plan
from storyforge.stage import render as stage_render

log = logging.getLogger(__name__)
SCROLL_FRAMES = 4  # number of frames G1 scores per sliding-camera scene (D-070)

RENDERS_DIR = ROOT / "out" / "renders"  # <slug>/<chapter>/<story_id>-<lang>-<format>.mp4


def _amend_render_log(work_dir: Path, extra: dict) -> None:
    """Write the extra gems fields (ground_fallback, rig_fps) into the render_log.json that assemble just wrote."""
    p = work_dir / "render_log.json"
    rl = json.loads(p.read_text(encoding="utf-8"))
    p.write_text(json.dumps(rl | extra, ensure_ascii=False, indent=2), encoding="utf-8")


def _gems_regen_background(
    scene: Scene, note: str, *, script: Script, gems: GemsStyleCfg, palette: PaletteDef, style: StyleConfig,
    images_cfg: ImagesConfig, gen: ImageGen, scenes_root: Path,
) -> images.SceneImage | None:
    """A background regenerated at the request of the frame tier (VLM) must go back through the asset tier (rule 2 for images, C2):
    check grain locally right away; fail → regenerate with the reason, at most `asset_check.max_attempts` attempts.
    None = the safety ladder was blocked OR still flat after every attempt — gate_image queues it for a person."""
    a = gems.asset_check
    cur_note = note
    for _ in range(a.max_attempts):
        b = gems_assets.generate_background(scene, script.story_id, gems, palette, style, images_cfg, gen, scenes_root, force=True, note=cur_note)
        if b is None:
            return None
        reasons = asset_check.check_background(b.path, a)
        if not reasons:
            return images.SceneImage(b.idx, b.path, b.prompt, b.attempts, b.ladder_step)
        cur_note = note + "; " + "; ".join(reasons)
    log.warning("scene %d background regenerated from the frame tier is still flat after %d attempts", scene.idx, a.max_attempts)
    return None


@dataclass
class RenderOptions:
    script_path: Path
    langs: list[str] = field(default_factory=lambda: ["vi"])
    formats: list[str] | None = None  # None = style.default_formats
    stub_images: bool = False
    stub_voice: bool = False
    skip_gates: bool = False
    skip_g0: bool = False
    music: Path | None = None
    out: Path | None = None  # a file (one lang, one format) or a directory
    work_dir: Path | None = None
    prescale: int | None = None
    stage3d: bool = False  # build characters with Blender 3D (parallel path, replaces 2D puppet_render)


@dataclass
class RenderOutcome:
    status: str  # "done" | "human_queue"
    script: Script
    work_dir: Path
    outputs: dict[str, Path]  # "lang/format" → mp4
    gate_status: dict
    human_queue_path: Path | None = None
    seconds: float = 0.0

    @property
    def ok(self) -> bool:
        return self.status == "done"

    @property
    def langs(self) -> list[str]:
        return sorted({k.split("/")[0] for k in self.outputs})


def output_name(script: Script, lang: str, fmt: str) -> str:
    return f"{script.story_id}-{lang}-{fmt}.mp4"


def _out_path(opts: RenderOptions, script: Script, lang: str, fmt: str) -> Path:
    name = output_name(script, lang, fmt)
    if opts.out is None:
        return RENDERS_DIR / script.slug / script.chapter / name
    single = len(opts.langs) == 1 and len(opts.formats or []) == 1
    if single and opts.out.suffix != "":
        return opts.out
    return opts.out / name


def render_story(opts: RenderOptions) -> RenderOutcome:
    t0 = time.monotonic()
    langs = opts.langs
    if any(lang not in ("vi", "en") for lang in langs):
        raise ConfigError(f"lang only accepts vi/en, got {langs}")
    if opts.skip_gates and opts.skip_g0:
        raise ConfigError("--skip-g0 and --skip-gates are mutually exclusive: --skip-g0 still runs G1, --skip-gates drops both")

    base_style = load_style()
    formats = list(opts.formats or base_style.default_formats)
    styles = {f: base_style.for_format(f) for f in formats}  # ConfigError on an unknown name
    opts.formats = formats
    if opts.prescale:
        for f, st in styles.items():
            kb = st.ken_burns.model_copy(update={"prescale_width": opts.prescale})
            styles[f] = st.model_copy(update={"ken_burns": kb})
    voice_cfg = load_voice()
    comply_cfg = load_comply()
    music_cfg = load_music()
    images_cfg = load_images()
    acfg = load_animate()
    load_settings()
    script = load_script(opts.script_path)
    # I4(a): a missing `en` (or a scene with no sentences) must blow up here, before any paid step and before the work dir is created
    for lang in langs:
        script.sentence_units(lang)
    tale = load_tale(script.slug)

    spot = base_style.spot(tale.spot_color_key)
    if script.spot_color != spot.hex:
        raise ConfigError(
            f"spot_color {script.spot_color} in the script differs from colour {spot.key} ({spot.hex}) set by tales/{tale.slug}.yaml"
        )
    if script.style_key not in base_style.known_styles():
        raise ConfigError(f"style_key {script.style_key!r} is not in style.yaml; available: {base_style.known_styles()}")
    # gems-cutout: gems/palette are used to build asset prompts (branch below); check palette_key early —
    # before the work dir and any paid step — so ConfigError fires at once if palette_key is missing or unknown.
    gems = base_style.gems(script.style_key) if script.style_key in base_style.styles else None
    palette = gems.palette(script.palette_key) if gems is not None else None
    if opts.stage3d and gems is None:
        # The 3D path (stage) only REPLACES the PNG sequence source of the gems-cutout path (Blender draws instead of
        # puppet_render) — it still needs all gems assets (background, ground, mouth_cues). Without a check
        # here the error would surface late as an obscure KeyError when looking up `gems_bgs[fmt]`.
        raise ConfigError(
            f"--stage3d only works with style gems-cutout, the script uses style_key={script.style_key!r}"
        )
    # I3: real voice + gems → check Rhubarb RIGHT AWAY, before the work dir and any paid step (sheets, poses, backgrounds, TTS).
    # A wrongly configured path → ConfigError propagates (fail loud); absent → just a warning, mouth_cues will stub.
    if gems is not None and not opts.stub_voice:
        rb = lipsync.find_rhubarb(acfg.rhubarb_bin)
        if rb is None:
            log.warning("rhubarb not available (RHUBARB_BIN/PATH) → stub lip-sync — this video may not be published")
        else:
            log.info("rhubarb: %s", rb)

    work = opts.work_dir or ROOT / "out" / "work" / script.story_id
    work.mkdir(parents=True, exist_ok=True)
    log.info("%s · %d scenes · lang=%s · format=%s", tale.title_vi, len(script.scenes), ",".join(langs), ",".join(formats))

    gate_status: dict = {
        "g0_passed": False, "g1_passed": dict.fromkeys(formats, False),
        "skip_gates": opts.skip_gates, "skip_g0": opts.skip_g0,
    }
    # gems-cutout: G1 composited-frame tier (after compose) — textbook has no such tier, keep False
    gate_status["g1_frame_passed"] = dict.fromkeys(formats, False)
    g0deps = None
    run_g0 = not (opts.skip_gates or opts.skip_g0)
    if opts.skip_gates:
        log.warning("=" * 70)
        log.warning("SKIPPING G0/G1 (--skip-gates). This render has NOT BEEN SCREENED and may not be published.")
        log.warning("=" * 70)
    else:
        # G0 can score and rewrite scripts with dialogue (D-063): `Scene.text` adds [speaker] labels, the rewriter
        # returns `lines` for dialogue scenes. The old block ("phase 4") has been removed.
        if opts.skip_g0:
            log.warning("=" * 70)
            log.warning("SKIPPING G0 (--skip-g0): the script is NOT screened; G1 still runs. g0_passed=false → may not be published (D-036).")
            log.warning("=" * 70)
        g0deps = gate_script.build_deps(comply_cfg)

    # ---- G0
    if g0deps is not None and run_g0:
        outcome = gate_script.run(script, tale, langs, g0deps)
        if outcome.verdict == "error":
            raise ConfigError("G0 provider error → fail closed, stopping. See out/screenings/screenings.jsonl")
        if outcome.verdict == "human_queue":
            log.error("G0: %d rewrite rounds did not pass → human queue: %s", outcome.attempts, outcome.human_queue_path)
            return RenderOutcome("human_queue", script, work, {}, gate_status, outcome.human_queue_path, time.monotonic() - t0)
        script = outcome.script
        # A rewritten version may have new scenes lacking image_prompt (the rewriter builds `image_prompt=ip_new or ""`):
        # check again as at file load, before paying for image generation.
        script.check_visuals()
        gate_status["g0_passed"] = True
        (work / "script.gated.json").write_text(json.dumps(script.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
        log.info("G0 PASS after %d rewrite rounds", outcome.attempts)

    # ---- chars (shared by all formats) + images + G1 per format
    sheets: dict = {}
    image_paths: dict[str, list[Path]] = {}
    gems_bgs: dict[str, list[gems_assets.Background]] = {}  # backgrounds per format (past the gate if any) for compose
    grounds: dict[str, dict[int, ground.Ground]] = {}  # ground per format/scene (vision on backgrounds past the gate) for plan_char
    ground_fallback: dict[str, list[int]] = {}  # scenes using the fixed grid (vision error) — written to render_log, not fail closed
    if gems is not None:
        # gems-cutout: gems sheet → poses + mouths (shared by formats) → background per format → two-tier G1.
        # Characters are composed onto the background in the lang/format loop below (needs the timeline); the composited-frame tier scores after compose.
        assets_root = work / "assets" if opts.stub_images else ROOT / "assets"
        chars_root, scenes_root = assets_root / "chars", assets_root / "scenes"
        if opts.stub_images:
            gen = FakeGemsGen(palette, gems.key_color)
            vision: LLM = StubVision()
        else:
            gen = GeminiImageGen(images_cfg.timeout_s)
            vision = g0deps.llm if g0deps is not None else build_llm(comply_cfg.llm)
            suffix = f"{gems.style_text(palette)} {gems.sheet_suffix}"
            # refs=(): the anchors in assets/style/ are two-colour textbook, sending them would skew the gems sheet (I2).
            # descriptions: the sheet is the reference image for rig/mouth (build_rigs/build_mouths use character_look)
            # → the same `look` description, not the textbook character_sheets of tales/*.yaml (C2).
            descriptions = {c: gems_assets.character_look(script, tale, c) for c in script.characters}
            sheets = chars.build_sheets(
                tale, list(script.characters), script.spot_color, base_style, images_cfg, gen,
                suffix=suffix, subdir="gems", chars_root=chars_root, refs=(), descriptions=descriptions,
            )
        if opts.stage3d:
            # stage3d only REPLACES the source of the character PNG sequence (Blender, not 2D puppet_render) — the rig sheet
            # (2D pose) and the magenta mouth table are never opened: puppet_render/2D compose are the only
            # readers (rig → PuppetCache → frames; mouth table → mouth overlay). Generating and scoring
            # (G1 asset tier, gate_assets) them here spends Gemini money + time on assets
            # nobody uses (task-10, item "Fix 6"). Background/ground/mouth_cues (lip-sync from audio, unlike the mouth
            # image table) are still generated as usual below — Blender needs all three.
            rigs: dict = {}
            mouths: dict = {}
        else:
            # one rig per character (body per script); vision anchors keypoints + mouth — the G1 asset tier checks check_rig
            rigs = gems_assets.build_rigs(script, tale, sheets, gems, palette, images_cfg, gen, vision, chars_root, comply_cfg.human_queue_dir)
            mouths = gems_assets.build_mouths(script, tale, sheets, gems, palette, images_cfg, gen, chars_root, comply_cfg.human_queue_dir)
        for fmt in formats:
            style = styles[fmt]
            bgs = gems_assets.build_backgrounds(script, gems, palette, style, images_cfg, gen, scenes_root, comply_cfg.human_queue_dir)
            if g0deps is not None:
                adeps = gate_assets.AssetGateDeps(g0deps.log, g0deps.rs, comply_cfg, gems, palette, images_cfg, gen, vision, style, scenes_root, chars_root)
                ga = gate_assets.run(script, tale, sheets, bgs, rigs, mouths, adeps)
                if ga.verdict == "human_queue":
                    log.error("G1 assets (%s): did not pass after %d attempts → human queue: %s", fmt, ga.attempts, ga.human_queue_path)
                    return RenderOutcome("human_queue", script, work, {}, gate_status, ga.human_queue_path, time.monotonic() - t0)
                bgs, rigs, mouths = ga.backgrounds, ga.rigs, ga.mouths
                # frame tier on backgrounds: VLM rubric with the gems brief; no colour count, no shading score. A regenerated
                # background goes back through the asset tier (C2). COMPOSITED frames (characters on background) are scored once more after compose.
                scene_images = [images.SceneImage(b.idx, b.path, b.prompt, b.attempts, b.ladder_step) for b in bgs]
                regen = functools.partial(
                    _gems_regen_background, script=script, gems=gems, palette=palette, style=style,
                    images_cfg=images_cfg, gen=gen, scenes_root=scenes_root,
                )
                g1deps = gate_image.build_deps(
                    g0deps, style, images_cfg, gen, check_colors=False, regenerate=regen,
                    style_brief=gems.vlm_brief(palette), regen_hint=gems.regen_hint,
                )
                g1 = gate_image.run(script, scene_images, sheets, g1deps)
                if g1.verdict == "error":
                    raise ConfigError(f"G1 ({fmt}) provider error → fail closed, stopping. See out/screenings/screenings.jsonl")
                if g1.verdict == "human_queue":
                    log.error("G1 (%s): background did not pass after %d regenerations → human queue: %s", fmt, g1.attempts, g1.human_queue_path)
                    return RenderOutcome("human_queue", script, work, {}, gate_status, g1.human_queue_path, time.monotonic() - t0)
                # the background may have been regenerated at the frame tier → keep the post-gate version for compose
                gems_bgs[fmt] = [gems_assets.Background(im.idx, im.path, im.prompt, im.attempts, im.ladder_step) for im in g1.images]
                gate_status["g1_passed"][fmt] = True
                log.info("G1 (%s) PASS: assets %d attempts, frames %d attempts", fmt, ga.attempts, g1.attempts)
            else:
                gems_bgs[fmt] = bgs
            image_paths[fmt] = [b.path for b in gems_bgs[fmt]]  # keep for checking/logging as textbook does
            # ask vision for the ground (horizon, floor, sit/lie surfaces) on the background that ALREADY passed the gate — bg_XX.ground.json cached by background sha1
            grounds[fmt] = ground.build_grounds(gems_bgs[fmt], vision, scenes_root, script.story_id, fmt)
            fb = sorted(i for i, g in grounds[fmt].items() if g.fallback)
            if fb:
                log.warning("ground (%s): scenes %s use the fixed grid (vision error/bad geometry)", fmt, fb)
            ground_fallback[fmt] = fb
        (work / "gems_assets.json").write_text(json.dumps({
            "rigs": {c: {"path": str(r.path), "body": r.body, "raw_sha1": r.raw_sha1} for c, r in rigs.items()},
            "mouths": {c: {k: str(v) for k, v in m.cells.items()} for c, m in mouths.items()},
            "ground": {fmt: {str(i): g.to_dict() | {"fallback": g.fallback} for i, g in gs.items()} for fmt, gs in grounds.items()},
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        if opts.stub_images:
            gen = FakeImageGen(base_style.palette.paper, base_style.palette.ink, script.spot_color)
        else:
            gen = GeminiImageGen(images_cfg.timeout_s)
            sheets = chars.build_sheets(tale, list(script.characters), script.spot_color, base_style, images_cfg, gen)

        for fmt in formats:
            style = styles[fmt]
            if opts.stub_images:
                paths = stubs.stub_images(script, style, work / "scenes" / fmt)
                scene_images = [images.SceneImage(sc.idx, p, "stub", 0, 0) for sc, p in zip(script.scenes, paths)]
            else:
                scene_images = images.generate_all(script, sheets, style, images_cfg, gen, comply_cfg.human_queue_dir)

            if g0deps is not None:
                g1 = gate_image.run(script, scene_images, sheets, gate_image.build_deps(g0deps, style, images_cfg, gen))
                if g1.verdict == "error":
                    raise ConfigError(f"G1 ({fmt}) provider error → fail closed, stopping. See out/screenings/screenings.jsonl")
                if g1.verdict == "human_queue":
                    log.error("G1 (%s): images did not pass after %d regenerations → human queue: %s", fmt, g1.attempts, g1.human_queue_path)
                    return RenderOutcome("human_queue", script, work, {}, gate_status, g1.human_queue_path, time.monotonic() - t0)
                scene_images = g1.images
                gate_status["g1_passed"][fmt] = True
                log.info("G1 (%s) PASS after %d regenerations", fmt, g1.attempts)
            image_paths[fmt] = [im.path for im in scene_images]
    (work / "gate_status.json").write_text(json.dumps(gate_status, ensure_ascii=False), encoding="utf-8")

    # ---- background music: --music > rotating manifest (D-027) > stub sine; one track for all langs/formats
    music_path = opts.music
    if music_path is None:
        avoid = load_ruleset(ROOT / "config" / comply_cfg.ruleset_file).variation_checks.same_music_track_max_streak
        track = music.pick_track(
            script.story_id,
            music.recent_tracks_from_work(work.parent, avoid * 2),
            tracks=music.load_manifest(music_cfg.manifest_path, moods=music_cfg.moods),
            moods=music_cfg.moods_for(tale.target_age_tier, tale.music_mood),
            avoid_recent=avoid,
        )
        if track is not None:
            music_path = track.path
            log.info("background music: %s (%s, %s)", track.file, track.mood, track.license)

    # ---- per language: voice + timeline + WhisperX ONCE; per format: subtitles + assemble
    outputs: dict[str, Path] = {}
    workers = acfg.effective_workers()
    if gems is not None:
        rcfg = load_rig()
        if not opts.stage3d:
            # PuppetCache builds 2D puppets from `rigs` — stage3d has no rig sheet (see above) and never
            # reads `puppets`; building it would still cost 2D images (if rigs is non-empty) or be meaningless (rigs
            # empty), so skip it entirely instead of building a cache nobody uses.
            puppets = puppet_render.PuppetCache(rigs, rcfg)  # shared by all langs/formats
    for lang in langs:
        wl = work / lang
        wl.mkdir(parents=True, exist_ok=True)
        units = script.sentence_units(lang)
        # Casting: real → assets/voice/<slug>/cast.json (voices kept across all episodes); stub → only inside work
        cast_path = (wl if opts.stub_voice else ROOT / "assets" / "voice" / script.slug) / "cast.json"
        cast = casting.cast_story(script, lang, voice_cfg, cast_path)
        if cast_path != wl / "cast.json":
            # the assets file is shared by all langs, so the copy in work/<lang>/ holds both vi and en — intentional, for checking
            shutil.copyfile(cast_path, wl / "cast.json")
        for sp, ch in cast.items():
            log.info("[%s] cast %s → %s rate %.2f", lang, sp, ch.name, ch.rate)
        if opts.stub_voice:
            clips = stubs.stub_voice(units, voice_cfg, wl / "voice")
        else:
            clips = voice.synthesize_sentences(units, lang, voice_cfg, wl / "voice", cast)
        voice_wav = wl / "voice.wav"
        timeline = voice.concat_voice(clips, voice_cfg.pauses, voice_cfg.sample_rate_hz, voice_wav)
        # align_whisperx only records cue times in place without reordering → `clips` stays paired with timeline.cues
        timeline = align.align_timeline(timeline, wl, voice_wav=voice_wav, lang=lang, stub=opts.stub_voice)
        timeline.to_json(wl / "timeline.json")
        # gems-cutout: lip-sync once per lang (shared by formats). The stub voice is a silent WAV → Rhubarb is meaningless,
        # so stub too; a real voice without Rhubarb (not configured, not in PATH) → mouth_cues stubs itself
        # with a warning; the stub flag is written into each format's gate_status.json so G2 blocks when publishing is on (D-035).
        # A Rhubarb path that IS configured but wrong → ConfigError raised here (fail loud).
        lipsync_stub = False
        if gems is not None:
            mcues = lipsync.mouth_cues(timeline, clips, acfg, stub=opts.stub_voice, out_json=wl / "mouth_cues.json")
            lipsync_stub = lipsync.lipsync_was_stub(wl / "mouth_cues.json")
        else:
            mcues = []
        by_idx_scene = {s.idx: s for s in script.scenes}

        for fmt in formats:
            style = styles[fmt]
            wf = wl / fmt
            wf.mkdir(parents=True, exist_ok=True)
            ass_path = align.write_subtitles(timeline, style, wf, lang=lang)
            music_wav = music_path or stubs.stub_music(timeline.total_s, voice_cfg.sample_rate_hz, wf / "music.wav")
            out_mp4 = _out_path(opts, script, lang, fmt)
            if opts.stage3d:
                scfg = load_stage()
                binary = stage_render.find_blender(scfg.blender_bin)
                if binary is None:
                    raise ConfigError("stage3d: Blender not found — set blender_bin in config/stage.yaml or BLENDER_BIN in .env")
                prov = stage_render.blender_provenance(binary)
                plans2d = assemble.plan_scenes(timeline, style)
                # Build plans for EVERY scene first (sequentially): planning errors (a path that cannot be walked in time,
                # a missing archetype — build_scene_plan checks both) blow up HERE, before minutes are spent calling
                # Blender — the same invariant as specs_by_scene of the 2D path in the branch below.
                scene_plans = [
                    stage_plan.build_scene_plan(
                        k, sc, timeline.scenes[k], plans2d[k].video_len_s, timeline, clips, mcues, script,
                        grounds[fmt][sc.idx], scfg, style, acfg, lang, prov,
                    )
                    for k, sc in enumerate(script.scenes)
                ]
                jobs = []
                stage_dirs = []
                for k, sp in enumerate(scene_plans):
                    sdir = wf / "stage" / f"{sp.scene_idx:02d}"
                    stage_dirs.append(sdir)
                    pp = sdir / "scene_plan.json"
                    sp.to_json(pp)
                    frames = stage_render.render_scene(
                        sp, pp, ROOT / "assets" / "cast" / "base", sdir / "frames", scfg,
                    )
                    # The Blender sequence must cover EXACTLY the number of frames compose/assemble will ask for (plans2d[k], already
                    # padded for crossfade — see the build_scene_plan docstring). If shorter, the overlay in compose.py
                    # (eof_action=repeat) repeats the last frame right in the transition window: the character freezes
                    # at every xfade with nothing raising an alarm (task-10, item "Fix 1") — check here, naming
                    # the scene, instead of trusting a `len()` that goes into SeqInfo.frames and is never read again.
                    # The two frame-count calculations can differ by exactly 1 frame due to rounding: Blender uses
                    # duration_s (rounded to 4 decimals) then rounds again, assemble uses the unrounded
                    # vlen. A ≤1 frame difference is 40ms at 25fps within a 500ms transition —
                    # invisible, so allow it, but raise if off by more than 1 frame.
                    if len(frames) < plans2d[k].frames - 1:
                        raise stage_render.BlenderError(
                            f"scene {sp.scene_idx}: Blender rendered only {len(frames)} frames but "
                            f"{plans2d[k].frames} frames are needed ({plans2d[k].video_len_s:.2f}s, crossfade padding included) "
                            "— the character would freeze at the scene transition"
                        )
                    # The whole scene is ONE layer: Blender (Phase 1) draws one PNG sequence for the entire scene, not one
                    # sequence per character as 2D puppet_render does, so there is no layered parallax — use a shared
                    # parallax = 1.0. This is intentional, not an omission: Phase 3 moves the camera
                    # fully into 3D, and parallax then is a CONSEQUENCE of real depth (each character at a different Y
                    # on the floor), so rebuilding layered parallax in the compose layer now would be building
                    # something about to be deleted (see .superpowers/sdd/task-10-brief.md).
                    # SeqInfo size is the CANVAS size (frame × canvas_scale), not the frame:
                    # build_scene_plan (Task 7) sets ScenePlan3D.output = canvas because compose.py still
                    # pans/zooms (Ken Burns) on the canvas after receiving this PNG sequence — exactly like the 2D path.
                    seq = puppet_render.SeqInfo(
                        char="__stage__", pattern=str(sdir / "frames" / "%04d.png"),
                        fps=sp.fps, frames=len(frames), x=0, y=0,
                        w=sp.output[0], h=sp.output[1], parallax=1.0,
                    )
                    jobs.append(compose.build_scene_job(
                        k, script.scenes[k], plans2d[k], {}, gems_bgs[fmt], style, gems, acfg,
                        wf / "scenes", layers_override=[compose.Layer(
                            seq.char, seq.pattern, seq.fps, seq.x, seq.y, seq.parallax)],
                        scroll=[round(c.loc[0] * sp.world_px_per_m) for c in sp.camera] if sp.world_px_per_m else None,
                    ))
                scene_videos = compose.compose_all(jobs, workers, wf / "logs")
                log.info("[%s/%s] Blender rendered + composed %d scenes", lang, fmt, len(scene_videos))
                # The Blender PNG sequence has gone into the scene video (compose_all just read it through SeqInfo.pattern
                # above): delete to save disk — ~2500 RGBA frames at 1296×2304 per lang×format, several GB.
                # Check the same KEEP_PUPPETS (not a separate variable): the 2D path already uses this key for exactly the
                # meaning "keep frames to inspect/reuse the cache"; the 3D path has no cache of its own, so it only borrows
                # the meaning "keep to inspect" — do not add a second key for the same idea.
                if os.environ.get("KEEP_PUPPETS") == "1":
                    log.info("[%s/%s] keeping stage/*/frames (KEEP_PUPPETS=1)", lang, fmt)
                else:
                    for sdir in stage_dirs:
                        shutil.rmtree(sdir / "frames", ignore_errors=True)
                    log.info("[%s/%s] deleted stage/*/frames (set KEEP_PUPPETS=1 to keep)", lang, fmt)
                # G1 composited-frame tier (spec stage3d §3.2): identical to the 2D path below — the middle frame of each
                # scene, once per format (first lang), no regeneration (Blender cannot "regenerate the background
                # and continue scoring" as gems_assets does; on failure only the human queue remains). Without this step
                # `gate_status["g1_frame_passed"]` is never set True by a real score, but
                # `gate_upload` (G2) only reads g0_passed/g1_passed (already True from the asset/background tier) — D-035
                # was once safe ONLY because every gems render ran this frame tier; the 3D path would break that invariant
                # by skipping it (task-10, item "Fix 2"): an episode could go live with no rubric ever having looked
                # at a frame with characters in it.
                if g0deps is not None and lang == langs[0]:
                    # A sliding-camera scene passes through several places: score SCROLL_FRAMES evenly spread frames, not just the middle one (D-070).
                    frames3d = []
                    for j, v, sp in zip(jobs, scene_videos, scene_plans):
                        sc = by_idx_scene[j.idx]
                        if not sp.world_px_per_m:
                            picture = compose.extract_frame(v, j.vlen / 2, wf / "frames" / f"{j.idx:02d}.png")
                            frames3d.append(images.SceneImage(j.idx, picture, gems_assets.frame_description(sc), 0, 0))
                            continue
                        for n in range(SCROLL_FRAMES):
                            t = j.vlen * (n + 0.5) / SCROLL_FRAMES
                            picture = compose.extract_frame(v, t, wf / "frames" / f"{j.idx:02d}-{n + 1}.png")
                            frames3d.append(images.SceneImage(j.idx, picture, stage_plan.describe_frame(sp, script, sc, t), 0, 0))
                    gf = gate_image.run(script, frames3d, sheets, gate_image.build_deps(
                        g0deps, style, images_cfg, gen, check_colors=False, regenerate=None,
                        style_brief=gems.vlm_brief(palette), regen_hint=gems.regen_hint, max_attempts=0,
                        prompt_from_image=True,
                    ))
                    if gf.verdict == "error":
                        raise ConfigError(f"G1 composited frames ({fmt}) provider error → fail closed, stopping.")
                    if gf.verdict == "human_queue":
                        log.error("G1 composited frames (%s): frames did not pass → human queue: %s", fmt, gf.human_queue_path)
                        return RenderOutcome("human_queue", script, work, outputs, gate_status, gf.human_queue_path, time.monotonic() - t0)
                    gate_status["g1_frame_passed"][fmt] = True
                assemble.assemble(scene_videos, voice_wav, music_wav, ass_path, timeline, style,
                                   out_mp4, wf, scene_videos=True)
                # rig_fps (2D path) is meaningless here (no PuppetCache/rig.yaml fps); only carry over
                # ground_fallback — observe.enforcement reads this field whatever the render path.
                _amend_render_log(wf, {"ground_fallback": ground_fallback.get(fmt, [])})
            elif gems is None:
                assemble.assemble(image_paths[fmt], voice_wav, music_wav, ass_path, timeline, style, out_mp4, wf)
            else:
                # rig → puppet → frame layout from timeline/mouth_cues/ground → PNG sequence per character (parallel per scene),
                # then compose only overlays the sequences on background + camera. Sequences are cached by key (rig, meta, rig.yaml, mouth, frames).
                plans = assemble.plan_scenes(timeline, style)
                # CharSpec for EVERY scene first (sequentially): wrong actions.at / walk running out of time → ValueError here, before any PNG is drawn
                specs_by_scene = [
                    motion.scene_specs(k, sc, plans[k], timeline.scenes[k], timeline, clips, mcues, script, acfg, style, rcfg)[0]
                    for k, sc in enumerate(script.scenes)
                ]
                tasks = [
                    functools.partial(
                        puppet_render.render_scene, k, sc, plans[k], timeline.scenes[k], timeline, clips, mcues, script, rigs, mouths,
                        grounds[fmt][sc.idx], style, acfg, rcfg, puppets, wf / "puppets" / f"{sc.idx:02d}", specs_by_scene[k],
                        puppet_render.shadow_rgb(palette, rcfg.shadow.color_index),
                    )
                    for k, sc in enumerate(script.scenes)
                ]
                seqs = puppet_render.render_all(tasks, workers)
                log.info("[%s/%s] drawing puppets for %d scenes at %d fps", lang, fmt, len(seqs), rcfg.fps)
                jobs = [
                    compose.build_scene_job(k, sc, plans[k], seqs[k], gems_bgs[fmt], style, gems, acfg, wf / "scenes")
                    for k, sc in enumerate(script.scenes)
                ]
                scene_videos = compose.compose_all(jobs, workers, wf / "logs")
                log.info("[%s/%s] composing %d scenes (workers=%d)", lang, fmt, len(scene_videos), workers)
                # the PNG sequences are in the scene videos now: delete to save disk (hundreds of MB per lang/format); KEEP_PUPPETS=1 keeps them
                # to inspect frames / reuse the cache on the next render.
                if os.environ.get("KEEP_PUPPETS") == "1":
                    log.info("[%s/%s] keeping puppets/ (KEEP_PUPPETS=1)", lang, fmt)
                else:
                    shutil.rmtree(wf / "puppets", ignore_errors=True)
                    log.info("[%s/%s] deleted puppets/ (set KEEP_PUPPETS=1 to keep)", lang, fmt)
                # G1 composited-frame tier: the middle frame of each scene, once per format (first lang), no regeneration.
                # The rubric compares the frame with the description of background + characters present (frame_description), not an empty background (I2).
                if g0deps is not None and lang == langs[0]:
                    frames = [
                        images.SceneImage(
                            j.idx, compose.extract_frame(v, j.vlen / 2, wf / "frames" / f"{j.idx:02d}.png"),
                            gems_assets.frame_description(by_idx_scene[j.idx]), 0, 0,
                        )
                        for j, v in zip(jobs, scene_videos)
                    ]
                    gf = gate_image.run(script, frames, sheets, gate_image.build_deps(
                        g0deps, style, images_cfg, gen, check_colors=False, regenerate=None,
                        style_brief=gems.vlm_brief(palette), regen_hint=gems.regen_hint, max_attempts=0,
                        prompt_for=gems_assets.frame_description,
                    ))
                    if gf.verdict == "error":
                        raise ConfigError(f"G1 composited frames ({fmt}) provider error → fail closed, stopping.")
                    if gf.verdict == "human_queue":
                        log.error("G1 composited frames (%s): frames did not pass → human queue: %s", fmt, gf.human_queue_path)
                        return RenderOutcome("human_queue", script, work, outputs, gate_status, gf.human_queue_path, time.monotonic() - t0)
                    gate_status["g1_frame_passed"][fmt] = True
                assemble.assemble(scene_videos, voice_wav, music_wav, ass_path, timeline, style, out_mp4, wf, scene_videos=True)
                _amend_render_log(wf, {"ground_fallback": ground_fallback.get(fmt, []), "rig_fps": rcfg.fps})
            # lipsync_stub: fake lip-sync (stub voice or no Rhubarb) — G2 must refuse when publishing is on (D-035)
            (wf / "gate_status.json").write_text(json.dumps({
                "g0_passed": gate_status["g0_passed"], "g1_passed": gate_status["g1_passed"][fmt],
                "g1_frame_passed": gate_status["g1_frame_passed"][fmt],
                "skip_gates": opts.skip_gates, "skip_g0": opts.skip_g0, "format": fmt, "lipsync_stub": lipsync_stub,
            }), encoding="utf-8")
            outputs[f"{lang}/{fmt}"] = out_mp4
            log.info("[%s/%s] done → %s", lang, fmt, out_mp4)

    # write again to have g1_frame_passed (the composited-frame tier scores after the first record, inside the lang/format loop)
    (work / "gate_status.json").write_text(json.dumps(gate_status, ensure_ascii=False), encoding="utf-8")
    return RenderOutcome("done", script, work, outputs, gate_status, None, time.monotonic() - t0)
