"""Compose ONE gems-cutout scene with one `filter_complex` (D-035; rig spec §5.2).

Graph: colour canvas (lavfi) → background covering the canvas → overlay each character's RGBA PNG SEQUENCE (puppet_render has already drawn
limbs, mouth, position at rig.fps == render.fps == 25 — D-042, no longer 12 fps held "on twos/threes"
up to render.fps as before D-042) at fixed coordinates (plus the parallax term in t when the camera pans) →
perspective camera (D-028) → scale to the frame → yuv420p. No more mouth overlay, rotate, enable: a short
filter chain (≈ 6 + number of characters lines). The graph is still written to a file and read with the ffmpeg-version flag
(`media.filter_script_args`).

Local time: the video of scene k lasts `ScenePlan.video_len_s`; the PNG sequence has the full ceil(vlen × rig.fps) frames,
`-t vlen` cuts the excess; overlay `eof_action=repeat` holds the last frame if the sequence is a few ms short.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from storyforge.animate import layout, presets
from storyforge.animate.puppet_render import SeqInfo
from storyforge.core.config import AnimateConfig, ConfigError, GemsStyleCfg, StyleConfig
from storyforge.core.media import filter_script_args, run_ffmpeg
from storyforge.ingest.script_parser import Scene
from storyforge.produce.assemble import ScenePlan
from storyforge.produce.gems_assets import Background

log = logging.getLogger(__name__)


@dataclass
class Layer:
    char: str
    seq_pattern: str  # …/%04d.png
    seq_fps: int
    x: int  # top-left corner of the box on the canvas
    y: int
    parallax: float


@dataclass
class Plate:
    """One long background sheet: scrolls at `rate` × the camera slide; `front` = lies IN FRONT of the characters."""

    path: Path
    rate: float
    front: bool


def load_plates(bg_path: Path) -> list[Plate]:
    """`bg_XX.layers.json` next to `bg_XX.png`. Each sheet and the background itself carry a sha1: if the background passed the gate and a layer was changed afterwards
    it must NOT be used — what goes on screen must be what was scored. No file → a single sheet, the background itself."""
    meta = bg_path.with_name(f"{bg_path.stem}.layers.json")
    if not meta.exists():
        return [Plate(bg_path, 1.0, False)]
    m = json.loads(meta.read_text(encoding="utf-8"))

    def verify_sha(p: Path, sha: str) -> Path:
        if hashlib.sha1(p.read_bytes()).hexdigest() != sha:
            raise ConfigError(f"{p.name}: differs from the record in {meta.name} — redraw the background and screen it again")
        return p

    verify_sha(bg_path, m["bg_sha1"])
    return [Plate(verify_sha(bg_path.with_name(x["file"]), x["sha1"]), float(x["rate"]), bool(x["front"])) for x in m["layers"]]


@dataclass
class SceneJob:
    idx: int
    out_path: Path
    vlen: float
    fps: int
    output: tuple[int, int]
    canvas: tuple[int, int]
    bg_path: Path
    bg_color: str  # hex without '#'
    layers: list[Layer]
    quad: dict[str, str]
    pan_offset_t: str  # X(t) − Xc when panning, "0" otherwise
    crf: int
    # Long setting (D-070): camera slide (canvas px) per frame, and the sheets that scroll with it. Empty = single-sheet background as before.
    scroll: list[int] = field(default_factory=list)
    plates: list[Plate] = field(default_factory=list)


def build_scene_job(
    k: int, scene: Scene, plan: ScenePlan, seqs: dict[str, SeqInfo],
    bgs: list[Background], style: StyleConfig, gems: GemsStyleCfg, acfg: AnimateConfig, out_dir: Path,
    layers_override: list[Layer] | None = None, scroll: list[int] | None = None,
) -> SceneJob:
    """Character position and timing are already in the PNG sequence (puppet_render); compose only needs the plan (length,
    frame count) and the scene index k (alternating default camera).

    `layers_override`: the 3D path (stage). Blender (Phase 1) renders the WHOLE SCENE as one single PNG
    sequence — not one sequence per character like the 2D rig-cutout — so there is no `seqs` by `ch.id` to look up;
    the pipeline passes the layer list (one layer) straight in here instead of building it from `scene.chars`. That layer
    uses `parallax = 1.0` ON PURPOSE: Phase 3 moves the camera fully into 3D, and parallax then becomes
    a consequence of real depth (each character at a different Y on the floor), so rebuilding layered
    parallax in the compose layer now would be building something about to be deleted (task-10-brief.md). The 2D path does not
    pass this parameter — the default None keeps the old behaviour bit for bit."""
    output = tuple(style.render.output)
    canvas = layout.canvas_size(output, acfg.canvas_scale)
    bg = next(b for b in bgs if b.idx == scene.idx)
    camera = scene.camera or presets.default_camera(k)
    layers = layers_override if layers_override is not None else [
        Layer(ch.id, seqs[ch.id].pattern, seqs[ch.id].fps, seqs[ch.id].x, seqs[ch.id].y, seqs[ch.id].parallax)
        for ch in scene.chars
    ]
    quad = presets.camera_quad(camera, plan.frames, output, canvas, acfg.camera)
    off = presets.camera_pan_offset_t(camera, plan.video_len_s, output, canvas, acfg.camera)
    out_dir.mkdir(parents=True, exist_ok=True)
    return SceneJob(
        idx=scene.idx, out_path=out_dir / f"{scene.idx:02d}.mp4", vlen=plan.video_len_s, fps=style.render.fps, output=output,
        canvas=canvas, bg_path=bg.path, bg_color=_palette_bg(gems), layers=layers, quad=quad, pan_offset_t=off, crf=acfg.crf,
        scroll=scroll or [], plates=load_plates(bg.path) if scroll else [],
    )


def _palette_bg(gems: GemsStyleCfg) -> str:
    """Canvas colour that shows when the background does not cover everything (does not happen because the background is scaled to cover) — the lightest colour of the first palette."""
    return gems.palettes[0].colors[-1].lstrip("#")


def _q(expr: str) -> str:
    return f"'{expr}'"


def scene_filter(job: SceneJob) -> tuple[list[str], str]:
    """(-i args in order, filter_complex). Input 0 = colour canvas, 1 = background, 2.. = each character's PNG sequence."""
    if job.scroll:
        return _scroll_filter(job)
    cw, ch = job.canvas
    w, h = job.output
    inputs: list[str] = ["-f", "lavfi", "-i", f"color=c=0x{job.bg_color}:s={cw}x{ch}:r={job.fps}:d={job.vlen:.3f}"]
    inputs += ["-loop", "1", "-framerate", str(job.fps), "-t", f"{job.vlen:.3f}", "-i", str(job.bg_path)]
    parts: list[str] = [
        "[0:v]format=rgba[base]",
        f"[1:v]scale={cw}:{ch}:force_original_aspect_ratio=increase:flags=lanczos,crop={cw}:{ch},format=rgba[bg]",
        "[base][bg]overlay=0:0:format=auto[l0]",
    ]
    cur = "[l0]"
    for i, layer in enumerate(job.layers, start=1):
        inputs += ["-framerate", str(layer.seq_fps), "-start_number", "1", "-i", layer.seq_pattern]
        parts.append(f"[{i + 1}:v]format=rgba[s{i}]")
        x = f"{layer.x}"
        opts = ""
        if job.pan_offset_t != "0" and layer.parallax != 1.0:
            x = f"{layer.x}{-(layer.parallax - 1):+.3f}*{job.pan_offset_t}"  # explicit sign: far layer (0.8) → "+0.200*", not "--"
            opts = ":eval=frame"
        parts.append(f"{cur}[s{i}]overlay=x={_q(x)}:y={_q(str(layer.y))}{opts}:eof_action=repeat:format=auto[l{i}]")
        cur = f"[l{i}]"
    q = job.quad
    parts.append(
        f"{cur}format=yuv444p,perspective=x0={_q(q['x0'])}:y0={_q(q['y0'])}:x1={_q(q['x1'])}:y1={_q(q['y1'])}"
        f":x2={_q(q['x2'])}:y2={_q(q['y2'])}:x3={_q(q['x3'])}:y3={_q(q['y3'])}:interpolation=cubic:eval=frame,"
        f"scale={w}:{h}:flags=lanczos,setsar=1,format=yuv420p[vout]"
    )
    return inputs, ";\n".join(parts)


def _scroll_filter(job: SceneJob) -> tuple[list[str], str]:
    """Long background scrolling with the camera: each sheet is read ONCE, looped in memory, a cw×ch window cut and moved per frame (sendcmd)."""
    cw, ch = job.canvas
    w, h = job.output
    inputs = ["-f", "lavfi", "-i", f"color=c=0x{job.bg_color}:s={cw}x{ch}:r={job.fps}:d={job.vlen:.3f}"]
    parts = ["[0:v]format=rgba[l0]"]
    cur, n_in = "[l0]", 1

    def temp_plate(i: int, p: Plate) -> None:
        nonlocal cur, n_in
        cmd = _scroll_cmd_path(job, i)
        inputs.extend(["-framerate", str(job.fps), "-i", str(p.path)])
        x0 = round(job.scroll[0] * p.rate)
        parts.append(
            f"[{n_in}:v]scale=-2:{ch}:flags=lanczos,format=rgba,loop=loop=-1:size=1:start=0,setpts=N/({job.fps}*TB),"
            f"sendcmd=f='{cmd}',crop@p{i}=w={cw}:h={ch}:x={x0}:y=0:exact=1[p{i}]"
        )
        parts.append(f"{cur}[p{i}]overlay=0:0:shortest=0:eof_action=repeat:format=auto[lp{i}]")
        cur, n_in = f"[lp{i}]", n_in + 1

    for i, p in enumerate(job.plates):
        if not p.front:
            temp_plate(i, p)
    for i, layer in enumerate(job.layers):
        inputs += ["-framerate", str(layer.seq_fps), "-start_number", "1", "-i", layer.seq_pattern]
        parts.append(f"[{n_in}:v]format=rgba[s{i}]")
        parts.append(f"{cur}[s{i}]overlay={layer.x}:{layer.y}:eof_action=repeat:format=auto[lc{i}]")
        cur, n_in = f"[lc{i}]", n_in + 1
    for i, p in enumerate(job.plates):
        if p.front:
            temp_plate(i, p)
    q = job.quad
    parts.append(
        f"{cur}format=yuv444p,perspective=x0={_q(q['x0'])}:y0={_q(q['y0'])}:x1={_q(q['x1'])}:y1={_q(q['y1'])}"
        f":x2={_q(q['x2'])}:y2={_q(q['y2'])}:x3={_q(q['x3'])}:y3={_q(q['y3'])}:interpolation=cubic:eval=frame,"
        f"scale={w}:{h}:flags=lanczos,setsar=1,format=yuv420p[vout]"
    )
    return inputs, ";\n".join(parts)


def _scroll_cmd_path(job: SceneJob, i: int) -> Path:
    return job.out_path.with_name(f"{job.out_path.stem}.p{i}.cmd")


def _write_scroll_cmds(job: SceneJob) -> None:
    cw, ch = job.canvas
    for i, p in enumerate(job.plates):
        with Image.open(p.path) as im:
            width = im.width * ch / im.height
        can = max(job.scroll) * p.rate + cw
        if width + 1 < can:
            raise ConfigError(f"scene {job.idx}: sheet {p.path.name} is {width:.0f} px wide, the camera needs {can:.0f} px — draw a longer background")
        # the cue is half a frame early so the command is certain to hit frame k despite pts rounding
        rows = [f"{max(0.0, (k - 0.5) / job.fps):.5f} crop@p{i} x {round(s * p.rate)};" for k, s in enumerate(job.scroll)]
        _scroll_cmd_path(job, i).write_text("\n".join(rows), encoding="utf-8")


def compose_scene(job: SceneJob, log_dir: Path) -> Path:
    if job.scroll:
        job.out_path.parent.mkdir(parents=True, exist_ok=True)
        _write_scroll_cmds(job)
    inputs, graph = scene_filter(job)
    log_dir.mkdir(parents=True, exist_ok=True)
    script = log_dir / f"scene-{job.idx:02d}.filter.txt"
    script.write_text(graph, encoding="utf-8")
    args = [
        *inputs,
        *filter_script_args(script),
        "-map", "[vout]", "-an",
        "-c:v", "libx264", "-crf", str(job.crf), "-preset", "medium", "-pix_fmt", "yuv420p",
        "-r", str(job.fps), "-t", f"{job.vlen:.3f}",
        str(job.out_path),
    ]
    job.out_path.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(args, log_path=log_dir / f"scene-{job.idx:02d}.ffmpeg.log")
    return job.out_path


def compose_all(jobs: list[SceneJob], workers: int, log_dir: Path) -> list[Path]:
    """Run ffmpeg for scenes in parallel; keep the order; any scene's error propagates (no video with missing scenes).

    When one scene fails, the queued scenes are cancelled (no more ffmpeg minutes spent on a video that will be discarded):
    the `stop` flag halts workers right in the failing thread, `cancel_futures` removes what has not been picked up.
    Scenes already running still finish (ffmpeg is not killed)."""
    stop = threading.Event()

    def run(job: SceneJob) -> Path:
        if stop.is_set():
            raise RuntimeError(f"scene {job.idx} skipped because another scene failed")
        try:
            return compose_scene(job, log_dir)
        except BaseException:
            stop.set()
            raise

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        futures = [ex.submit(run, job) for job in jobs]
        try:
            return [f.result() for f in futures]
        except BaseException:
            ex.shutdown(cancel_futures=True)
            raise


def extract_frame(video: Path, t: float, dst: Path) -> Path:
    """One PNG frame at t (seconds) — the G1 composited-frame tier scores the middle frame of a scene."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(["-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", str(dst)])
    return dst
