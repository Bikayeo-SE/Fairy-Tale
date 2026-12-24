"""Assemble the video with ONE ffmpeg command, ONE filter_complex. No MoviePy.

Each scene: Ken Burns with z range 1.0→1.15 (docs/05-ART-DIRECTION.md), alternating
zoom and pan direction between scenes. The default engine is `perspective` (D-028): the crop window
uses real coordinates directly on the source image, no quantisation so no prescale needed. The
`zoompan` engine is kept for comparison: upscale very large BEFORE zoompan + yuv444p.
Gems-cutout feeds in scene videos instead of images (D-035).

Joined with xfade centred on the scene boundary on the audio axis, .ass subtitles burnt in, background
music ducked with sidechaincompress, two-pass loudnorm normalisation I=-16: the measure pass
(`measure_loudness`, a separate audio-only ffmpeg command, `-f null`) gets measured_*
and the render pass feeds them into loudnorm `linear=true` — the final render is still a
single filter_complex.

The whole filter chain is built by a pure function (`build_filter_graph`) so it can be tested
without running ffmpeg.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from storyforge.core.config import ROOT, AudioMixCfg, StyleConfig
from storyforge.core.media import probe_video, run_ffmpeg
from storyforge.produce.music import render_log_label
from storyforge.produce.timeline import Timeline

log = logging.getLogger(__name__)


class AssembleError(RuntimeError):
    pass


def ffmpeg_filter_path(path: Path) -> str:
    """Path used inside a filter graph: / instead of \\, escape ':' and '''."""
    s = str(path).replace("\\", "/")
    return s.replace(":", "\\:").replace("'", "\\'")


@dataclass(frozen=True)
class ScenePlan:
    idx: int
    audio_len_s: float  # the scene's span on the audio axis
    video_len_s: float  # longer than audio_len to make up for the xfade overlap
    frames: int
    zoom_in: bool
    pan_left_to_right: bool


def plan_scenes(timeline: Timeline, style: StyleConfig) -> list[ScenePlan]:
    """The first/last scene is extended by xfade/2, middle scenes by xfade.

    After overlapping xfade (n-1) times, total video = total audio, and every transition
    sits exactly on the scene boundary on the audio axis.
    """
    kb = style.ken_burns
    fps = style.render.fps
    n = len(timeline.scenes)
    x = kb.xfade_s if n > 1 else 0.0

    plans: list[ScenePlan] = []
    for k, span in enumerate(timeline.scenes):
        if span.duration_s <= x:
            raise AssembleError(
                f"scene {span.scene_idx} is {span.duration_s:.2f}s long, shorter than xfade {x}s"
            )
        extra = x / 2 if k in (0, n - 1) else x
        if n == 1:
            extra = 0.0
        vlen = span.duration_s + extra
        zoom_in = (k % 2 == 0) if kb.alternate_direction else True
        plans.append(
            ScenePlan(
                idx=span.scene_idx,
                audio_len_s=span.duration_s,
                video_len_s=vlen,
                frames=max(2, round(vlen * fps)),
                zoom_in=zoom_in,
                pan_left_to_right=zoom_in,
            )
        )
    return plans


def _motion(p: ScenePlan, style: StyleConfig) -> tuple[str, str]:
    """(zoom(on), pan progress(on)) — expressions over the output frame `on`, shared by both engines."""
    kb = style.ken_burns
    prog = f"(on/{p.frames - 1})"
    zr = round(kb.zoom_max - kb.zoom_min, 6)
    z = f"({kb.zoom_min}+{zr}*{prog})" if p.zoom_in else f"({kb.zoom_max}-{zr}*{prog})"
    px = (prog if p.pan_left_to_right else f"(1-{prog})") if kb.prefer_pan_over_zoom else "0.5"
    return z, px


def _perspective(p: ScenePlan, style: StyleConfig) -> str:
    """Ken Burns with `perspective` (D-028): one image → `loop` into enough frames, window
    [X, X+W/z] × [Y, Y+H/z] in real coordinates → no quantisation steps, no prescale needed.
    perspective is single-threaded so it runs at output resolution by default; yuv444p keeps chroma at enough
    resolution through interpolation (flat colour areas have sharp edges). `perspective_prescale_width` (B11):
    hard 1 px strokes alias slightly under cubic interpolation without a prefilter — lanczos-upscaling 1.5×
    first and then downscaling matches zoompan, at 2.2× the time; enable when real images show the need."""
    fps = style.render.fps
    w, h = style.render.output
    d = p.frames
    z, px = _motion(p, style)
    x = f"((W-W/{z})*{px})"
    y = f"((H-H/{z})/2)"
    pre = style.ken_burns.perspective_prescale_width
    # Gemini "1K" 9:16 images are 768×1376 (not 1080×1920): cover the output frame then centre-crop (ratio off by
    # 0.8 % → ~4 px lost at the edges), because perspective keeps input size = output size. Measured 2026-09-21 on real images.
    fit = f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h},"
    head = fit + (f"scale={pre}:-2:flags=lanczos," if pre else "")
    tail = f"scale={w}:{h}:flags=lanczos," if pre else ""
    return (
        f"{head}loop=loop={d - 1}:size=1:start=0,setpts=N/({fps}*TB),format=yuv444p,"
        f"perspective=x0='{x}':y0='{y}':x1='{x}+W/{z}':y1='{y}'"
        f":x2='{x}':y2='{y}+H/{z}':x3='{x}+W/{z}':y3='{y}+H/{z}'"
        f":interpolation=cubic:eval=frame,{tail}setsar=1,format=yuv420p"
    )


def _zoompan(p: ScenePlan, style: StyleConfig) -> str:
    kb = style.ken_burns
    w, h = style.render.output
    fps = style.render.fps
    d = p.frames
    z, px = _motion(p, style)
        # horizontal pan: sweep the whole range available at the current zoom; vertical stays centred.
    x = f"(iw-iw/zoom)*{px}"
    y = "(ih-ih/zoom)/2"
    # format=yuv444p BEFORE zoompan is mandatory: with chroma-subsampled formats
    # (yuv420p) zoompan forces x, y to even numbers → the jitter step doubles and prescaling cannot fix it.
    # Measured 2026-09-16: 4320+yuv444p jitters 0.25 px, on par with the default 8000 and 1.5 times faster.
    return (
        f"scale={kb.prescale_width}:-2:flags=lanczos,format=yuv444p,"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={d}:s={w}x{h}:fps={fps},"
        f"setsar=1,format=yuv420p"
    )


# ---------------------------------------------------------------- audio / two-pass loudnorm

_LOUDNORM_KEYS = ("measured_I", "measured_TP", "measured_LRA", "measured_thresh", "offset")


def _loudnorm(mix: AudioMixCfg, measured: dict | None, *, print_json: bool = False) -> str:
    args = mix.loudnorm
    if measured is not None:
        # linear=true: one fixed gain for the whole track, no pumping/dipping per passage as with dynamic
        args += "".join(f":{k}={measured[k]}" for k in _LOUDNORM_KEYS) + ":linear=true"
    if print_json:
        args += ":print_format=json"
    return f"[mix]loudnorm={args}[aout]"


def _audio_parts(
    mix: AudioMixCfg, voice_input: int, music_input: int, total_s: float,
    measured: dict | None, *, print_json: bool = False,
) -> list[str]:
    """Audio branch: music looped + trimmed to exact length, gain lowered, ducked under the voice, mixed, loudnorm.
    Shared by the measure and render passes so both see exactly the same signal."""
    fade_out = min(2.0, total_s / 4)
    parts = [f"[{voice_input}:a]aformat=channel_layouts=mono,asplit=2[vkey][vmix]"]
    parts.append(
        f"[{music_input}:a]atrim=duration={total_s:.3f},asetpts=PTS-STARTPTS,"
        f"aformat=channel_layouts=mono,volume={mix.music_gain_db}dB,"
        f"afade=t=out:st={total_s - fade_out:.3f}:d={fade_out:.3f}[mus]"
    )
    parts.append(f"[mus][vkey]sidechaincompress={mix.sidechain}[duck]")
    parts.append("[vmix][duck]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mix]")
    parts.append(_loudnorm(mix, measured, print_json=print_json))
    return parts


def build_measure_graph(style: StyleConfig, *, voice_input: int, music_input: int, total_s: float) -> str:
    """Pass 1: audio only, loudnorm prints the measurements as JSON to stderr."""
    return ";\n".join(_audio_parts(style.audio_mix, voice_input, music_input, total_s, None, print_json=True))


def parse_loudnorm_stats(stderr: str) -> dict:
    """Read the JSON block loudnorm printed in the measure pass → measured_* parameters for the render pass."""
    m = re.search(r'\{[^{}]*"input_i"[^{}]*\}', stderr)
    if not m:
        raise AssembleError("the loudnorm measure pass printed no JSON — see measure.ffmpeg.log")
    try:
        d = json.loads(m.group(0))
        return {
            "measured_I": float(d["input_i"]),
            "measured_TP": float(d["input_tp"]),
            "measured_LRA": float(d["input_lra"]),
            "measured_thresh": float(d["input_thresh"]),
            "offset": float(d["target_offset"]),
        }
    except (KeyError, ValueError, json.JSONDecodeError) as e:
        raise AssembleError(f"loudnorm JSON is missing field: {e}") from e


def measure_loudness(
    voice_wav: Path, music_wav: Path, style: StyleConfig, total_s: float, work_dir: Path
) -> dict:
    """Pass 1 of loudnorm: run exactly the audio branch of the render with `-f null`, read measured_*.
    A separate ffmpeg command that does not touch video — the final render is still one filter_complex."""
    graph = build_measure_graph(style, voice_input=0, music_input=1, total_s=total_s)
    stderr = run_ffmpeg(
        ["-i", str(voice_wav), "-stream_loop", "-1", "-i", str(music_wav),
         "-filter_complex", graph, "-map", "[aout]", "-t", f"{total_s:.3f}", "-f", "null", "-"],
        log_path=work_dir / "measure.ffmpeg.log", loglevel="info",
    )
    return parse_loudnorm_stats(stderr)


# ---------------------------------------------------------------- filter_complex of the render


def build_filter_graph(
    plans: list[ScenePlan],
    style: StyleConfig,
    ass_path: Path,
    fonts_dir: Path,
    *,
    voice_input: int,
    music_input: int,
    total_s: float,
    measured: dict | None = None,
    scene_videos: bool = False,
) -> str:
    """Return the filter_complex string. Images are inputs 0..n-1, voice and music after them.
    `measured` is the result of `measure_loudness` (pass 1); None → single-pass loudnorm (dynamic)."""
    kb = style.ken_burns
    parts: list[str] = []

    # --- video: Ken Burns per scene (images) or the composited scene video (gems-cutout, D-035)
    fps = style.render.fps
    engine = _perspective if kb.engine == "perspective" else _zoompan
    for i, p in enumerate(plans):
        if scene_videos:
            parts.append(f"[{i}:v]trim=duration={p.video_len_s:.3f},setpts=PTS-STARTPTS,fps={fps},format=yuv420p[v{i}]")
        else:
            parts.append(f"[{i}:v]{engine(p, style)}[v{i}]")

    # --- xfade chain, accumulating offsets
    n = len(plans)
    if n == 1:
        last = "[v0]"
    else:
        chain_len = plans[0].video_len_s
        prev = "[v0]"
        for i in range(1, n):
            offset = chain_len - kb.xfade_s
            out = f"[x{i}]"
            parts.append(
                f"{prev}[v{i}]xfade=transition=fade:duration={kb.xfade_s}:"
                f"offset={offset:.3f}{out}"
            )
            chain_len += plans[i].video_len_s - kb.xfade_s
            prev = out
        last = prev

    # --- burnt-in subtitles; font read from fontsdir, no install needed
    parts.append(
        f"{last}subtitles=filename='{ffmpeg_filter_path(ass_path)}'"
        f":fontsdir='{ffmpeg_filter_path(fonts_dir)}'[vout]"
    )

    # --- audio
    parts += _audio_parts(style.audio_mix, voice_input, music_input, total_s, measured)

    return ";\n".join(parts)


def assemble(
    inputs: list[Path],
    voice_wav: Path,
    music_wav: Path,
    ass_path: Path,
    timeline: Timeline,
    style: StyleConfig,
    out_mp4: Path,
    work_dir: Path,
    *,
    scene_videos: bool = False,
) -> Path:
    if len(inputs) != len(timeline.scenes):
        raise AssembleError(f"{len(inputs)} images but {len(timeline.scenes)} scenes")

    plans = plan_scenes(timeline, style)
    fonts = ROOT / style.subtitles.fonts_dir
    n = len(inputs)

    if scene_videos:
        for v, p in zip(inputs, plans):
            d = probe_video(v)["duration"]
            if d < p.video_len_s - 0.05:
                raise AssembleError(f"scene video {p.idx} is {d:.2f}s long, shorter than the planned {p.video_len_s:.2f}s")

    measured = measure_loudness(voice_wav, music_wav, style, timeline.total_s, work_dir)
    log.info(
        "loudnorm measure pass: I=%s TP=%s LRA=%s",
        measured["measured_I"], measured["measured_TP"], measured["measured_LRA"],
    )
    graph = build_filter_graph(
        plans, style, ass_path, fonts,
        voice_input=n, music_input=n + 1, total_s=timeline.total_s, measured=measured,
        scene_videos=scene_videos,
    )
    (work_dir / "filter_complex.txt").write_text(graph, encoding="utf-8")

    r = style.render
    args: list[str] = []
    for img in inputs:
        args += ["-i", str(img)]
    args += ["-i", str(voice_wav)]
    args += ["-stream_loop", "-1", "-i", str(music_wav)]
    args += [
        "-filter_complex", graph,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", r.video_codec, "-crf", str(r.crf), "-preset", "medium",
        "-pix_fmt", "yuv420p", "-r", str(r.fps),
        "-c:a", "aac", "-b:a", r.audio_bitrate, "-ar", "48000",
        "-movflags", "+faststart",
        "-t", f"{timeline.total_s:.3f}",
        str(out_mp4),
    ]
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(args, log_path=work_dir / "assemble.ffmpeg.log")

    info = probe_video(out_mp4)
    if (info["width"], info["height"]) != tuple(r.output):
        raise AssembleError(f"wrong output size {info['width']}x{info['height']}")
    if abs(info["duration"] - timeline.total_s) > 0.2:
        raise AssembleError(
            f"video duration {info['duration']:.2f}s differs from audio {timeline.total_s:.2f}s"
        )

    (work_dir / "render_log.json").write_text(
        json.dumps(
            {
                "output": str(out_mp4),
                "format": style.render.format,
                # music used — the same_music_track rule reads this field (stub = "stub")
                "music": render_log_label(music_wav, work_dir),
                "probe": info,
                "loudnorm": measured,
                "scenes": [p.__dict__ for p in plans],
                "timeline_total_s": timeline.total_s,
                "scene_videos": [str(v) for v in inputs] if scene_videos else None,
            },
            ensure_ascii=False, indent=2,
        ),
        encoding="utf-8",
    )
    return out_mp4
