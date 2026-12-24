"""render: find the Blender binary following the find_rhubarb pattern; if it can be called it must produce every frame."""

from pathlib import Path

import pytest

# tests/ is not a package; pytest adds tests/ to sys.path itself, so a direct import works.
from conftest import require_tool

from storyforge.core.config import ConfigError, load_stage
from storyforge.stage import render


def test_wrong_configured_path_gives_config_error(tmp_path):
    with pytest.raises(ConfigError, match="blender"):
        render.find_blender(str(tmp_path / "no-such-file"))


def test_without_config_the_environment_variable_is_read(monkeypatch, tmp_path):
    fake = tmp_path / "blender.exe"
    fake.write_text("", encoding="utf-8")
    monkeypatch.setenv("BLENDER_BIN", str(fake))
    assert render.find_blender(None) == str(fake)


def test_bad_environment_variable_also_raises(monkeypatch, tmp_path):
    monkeypatch.setenv("BLENDER_BIN", str(tmp_path / "no-such-blender"))
    with pytest.raises(ConfigError, match="BLENDER_BIN"):
        render.find_blender(None)


@pytest.mark.parametrize("config_overrides", [{}, {"engine": "CYCLES", "samples": 1, "device": "GPU"}], ids=["config", "cycles-gpu"])
def test_render_outputs_every_frame(tmp_path, config_overrides):
    """Render-tier test: slow, needs a real Blender. Without Blender it skips — and that skip MUST be visible.

    The `cycles-gpu` case: asking for a GPU must produce every frame on EVERY machine (use the GPU if there is one, else
    fall back to CPU). Before D-067 it died on macOS because `enable_gpu` assigned a backend that Blender build lacks."""
    binary = require_tool("blender", render.find_blender(load_stage().blender_bin))
    from pathlib import Path

    from storyforge.stage import plan as P

    cfg = load_stage().model_copy(update=config_overrides)
    sp = P.ScenePlan3D(
        plan_version=P.PLAN_VERSION, story_id="t", lang="vi", fmt="vertical", scene_idx=1,
        fps=25, duration_s=0.4, output=(128, 128), camera_move="hold", focal_mm=cfg.focal_mm,
        engine=cfg.engine, samples=cfg.samples, outline_m=cfg.outline_m, sensor_mm=cfg.sensor_mm,
        device=cfg.device, release_width=128,
        camera=[P.CameraKey(0.0, (0.0, 0.0, 1.55), (1.3, 0.0, 0.0))], backdrop=[],
        cast=[], provenance={},
    )
    plan_path = tmp_path / "scene_plan.json"
    sp.to_json(plan_path)
    frames = render.render_scene(sp, plan_path, Path("assets/cast/base"), tmp_path / "frames", cfg)
    assert len(frames) == 10
    assert all(f.exists() for f in frames)
    prov = render.blender_provenance(binary)
    assert "blender" in prov  # use the binary meaningfully: confirm provenance is readable from the very binary that just rendered


def test_require_tool_records_the_skip():
    """Guard the mechanism itself: a missing tool must both skip AND be RECORDED, never skip silently."""
    from conftest import SKIPPED_SUITES, require_tool

    fore = SKIPPED_SUITES.get("fake-tool", 0)
    with pytest.raises(BaseException) as ei:
        require_tool("fake-tool", None)
    assert "Skipped" in type(ei.value).__name__
    assert SKIPPED_SUITES["fake-tool"] == fore + 1
    SKIPPED_SUITES.pop("fake-tool", None)


def _dummy_figure_plan(tmp_path, *, include_mouth: bool, cues=None, duration_s: float = 0.04, file_suffix: str = "",
                   w: int = 512, h: int | None = None):
    """One-frame plan, one placeholder character standing still facing the camera.

    `include_mouth=False` drops `mouth_slot` — `mouth.apply` then builds no mouth block, so the two
    renders differ only in the mouth geometry.
    """
    from storyforge.core.config import load_archetype, load_stage
    from storyforge.stage import figure
    from storyforge.stage import plan as P

    cfg = load_stage()
    arche = load_archetype("placeholder")
    char_height_m, fps = 1.20, 25
    cp = P.CharPlan(
        char="mannequin", archetype="placeholder", mesh="builtin:blockman", height_m=char_height_m,
        materials=dict(arche.defaults), accessories=[],
        clip_actions=dict(arche.clips), bones=dict(arche.bones),
        # facing_deg = 0 → face turned to the camera; depth 4.60 m is `depth_m.mid` from config/stage.yaml.
        path=[P.PathKey(0.0, (0.0, 4.60), 0.0)],
        clips=[P.ClipRef("idle", 0.0, duration_s, 0.0, 1.0)],
        mouth=([P.MouthKey(*c) for c in cues] if cues else [P.MouthKey(0.0, 1.0, "E")]) if include_mouth else [],
        figure=figure.build_figure(char_height_m), actions=figure.build_actions(char_height_m, fps),
        stride_m=figure.walk_stride_m(char_height_m),
        mouth_slot="head" if include_mouth else None,
    )
    sp = P.ScenePlan3D(
        plan_version=P.PLAN_VERSION, story_id="t-mouth", lang="vi", fmt="vertical", scene_idx=1,
        fps=fps, duration_s=duration_s, output=(w, h or round(w / 0.5625)), camera_move="hold",
        focal_mm=cfg.focal_mm, engine=cfg.engine, samples=8, outline_m=cfg.outline_m,
        sensor_mm=cfg.sensor_mm, device=cfg.device, release_width=w,
        # The pitch is exactly that of the real plan build_scene_plan produces for the bundled stage.
        camera=[P.CameraKey(0.0, (0.0, 0.0, 1.55), (1.4909663410826592, 0.0, 0.0))],
        backdrop=[], cast=[cp], provenance={},
    )
    plan_path = tmp_path / f"plan_{file_suffix or ('with' if include_mouth else 'without')}.json"
    sp.to_json(plan_path)
    return sp, plan_path, cfg


def _count_dark_pixels(frame: Path) -> int:
    """Count of OPAQUE pixels darker than the skin colour — also catches a thin mouth block anti-aliased into a brown smear.

    `_count_ink_pixels` filters on "near grey", so it misses block `A` (closed): that is only ~0.007 m tall, and
    anti-aliasing against the skin colour gives brown, not grey. This is exactly the trap that made the first
    measurement on video misread "mouth missing for 13 consecutive frames" when only 1 frame was missing.
    """
    import numpy as np
    from PIL import Image

    a = np.asarray(Image.open(frame).convert("RGBA"), dtype=np.int16)
    return int(((a[..., :3].sum(axis=-1) < 430) & (a[..., 3] > 200)).sum())


def _count_ink_pixels(frame: Path) -> int:
    """Count of pixels with exactly the colour `build_scene.INK` (0.10 linear → #595959 in sRGB)."""
    import numpy as np
    from PIL import Image

    a = np.asarray(Image.open(frame).convert("RGBA"), dtype=np.int16)
    rgb, alpha = a[..., :3], a[..., 3]
    near_ink = (np.abs(rgb - 89).max(axis=-1) <= 6) & (rgb.max(axis=-1) - rgb.min(axis=-1) <= 4)
    return int((near_ink & (alpha > 200)).sum())


def test_mouth_block_produces_pixels_on_frame(tmp_path):
    """The mouth block must PRODUCE PIXELS in the rendered frame, not merely exist in the scene.

    Bug of 2026-09-25: `build_scene.py` passed the OUTLINE SHELL material (`ink_material`) to `mouth.apply`.
    That material is deliberately TRANSPARENT on the front face — the outline shell must reveal the character body
    inside it — while the mouth plane always faces the camera HEAD-ON (`mouth.py` rotates 90° about X so the normal
    points to −y), i.e. it is always a FRONT face. Result: an invisible mouth, characters came out with blank
    faces, and NO error was raised. No test at the time could catch it, because the mouth block was still built
    with all six blocks and still showed/hid on schedule — it just did not produce a single pixel.

    Compare the INK PIXEL COUNT of two renders differing only in `mouth_slot`. Counting ink in ONE frame does not
    work, because the outline shares the `INK` colour, so there are always hundreds of ink pixels whether the mouth
    shows or not — the very thing that made this bug invisible to a naive count.
    """
    from storyforge.stage import render

    cfg = load_stage()
    require_tool("blender", render.find_blender(cfg.blender_bin))

    tally = {}
    for include_mouth in (False, True):
        sp, plan_path, cfg = _dummy_figure_plan(tmp_path, include_mouth=include_mouth)
        folder = tmp_path / ("frames_with" if include_mouth else "frames_without")
        frames = render.render_scene(sp, plan_path, Path("assets/cast/base"), folder, cfg)
        assert len(frames) == 1
        tally[include_mouth] = _count_ink_pixels(frames[0])

    # The ink outline is there BOTH times, so the comparison is a difference, not "is there ink or not".
    assert tally[False] > 0, "no ink pixels at all, not even the outline — the outline shell is broken, see add_outline"
    assert tally[True] - tally[False] > 20, (
        f"the mouth block produces no pixels: ink WITH mouth_slot = {tally[True]}, WITHOUT = {tally[False]}; "
        "`mouth.apply` is almost certainly receiving the outline shell material instead of the flat ink material"
    )


def test_no_frame_loses_the_mouth_block_entirely(tmp_path):
    """Between two cues there must always be the resting block `A` — no frame may have an EMPTY mouth.

    Bug of 2026-09-25, countable on the Step 0-bis render (scene 02): 6 frames of `co-be` and 13 frames of
    `soi` had no mouth block at all. `mouth.apply` hid `A` at `f0 - 1` while the new viseme block only
    showed from `f0`; show/hide is keyed with CONSTANT interpolation, so the hide key at `f0 - 1` takes effect
    right on that frame, leaving exactly one mouthless frame before the other block appears. It violates the
    REST STATE CONTRACT written at the top of `mouth.py`, and no error is raised — just a 40 ms flash on video.

    Compare each frame with the OUTLINE INK baseline (the `mouth_slot=None` version, no mouth block built): every
    frame with a mouth must have more ink than the baseline. It cannot be done within one frame, as the outline shares `INK`.
    """
    from storyforge.stage import render

    cfg = load_stage()
    require_tool("blender", render.find_blender(cfg.blender_bin))

    # Two cues separated by a gap: f0=1..f1=4, then f0=8..f1=11 at 25 fps. Frames 4..7 are the gap,
    # where `A` must show; frame 7 (= the next cue's f0 - 1) is exactly the frame that had the hole before the fix.
    # Width 1296 px = the real canvas, because px/m is set by the WIDTH and block `A` (closed) is only
    # ~0.007 m tall: at 512 px it comes out 0.87 px, under one pixel so it cannot be counted. At 1296 px it is ~2.2 px,
    # exactly what the eye sees in the real video. To compensate, the frame height is cropped to 600 px (the camera aims
    # at the middle, the character's head is right on the optical axis) so rendering 13 frames stays fast.
    cues = [(0.0, 0.12, "C"), (0.28, 0.40, "C")]
    sp, plan_path, cfg = _dummy_figure_plan(tmp_path, include_mouth=True, cues=cues, duration_s=0.52,
                                        file_suffix="slit", w=1296, h=600)
    frames = render.render_scene(sp, plan_path, Path("assets/cast/base"), tmp_path / "slit", cfg)
    assert len(frames) == 13

    sp0, plan0, cfg = _dummy_figure_plan(tmp_path, include_mouth=False, duration_s=0.04, file_suffix="background",
                                     w=1296, h=600)
    background_frames = render.render_scene(sp0, plan0, Path("assets/cast/base"), tmp_path / "background", cfg)
    base_layer = _count_dark_pixels(background_frames[0])

    tally = [_count_dark_pixels(f) for f in frames]
    mouthless = [i for i, n in enumerate(tally) if n <= base_layer]
    assert not mouthless, (
        f"frames {mouthless} have no mouth block at all (ink = outline baseline {base_layer}); full counts: {tally} — "
        "see `mouth.apply`: `A` is hidden one frame before the viseme block appears"
    )
