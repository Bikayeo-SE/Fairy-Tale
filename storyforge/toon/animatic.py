"""Film animatic: storyboard sketches + existing voices → contact sheets and a preview video, BEFORE the real render (D-077).

Calls no API: a sentence without a voice stays silent, with subtitles and an estimated length. The sketches are model-written SVG, so they are filtered against a tag allowlist.
"""

from __future__ import annotations

import html
import json
import shutil
import textwrap
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image

from storyforge.core.config import ROOT
from storyforge.core.media import probe_duration, run_ffmpeg
from storyforge.ingest.script_parser import Script

ALLOWED_TAGS = {"g", "path", "line", "polyline", "polygon", "rect", "circle", "ellipse", "text", "tspan"}
ALLOWED_ATTRS = {"d", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "width", "height", "points", "transform", "fill", "stroke", "stroke-width",
         "stroke-linecap", "stroke-linejoin", "stroke-dasharray", "opacity", "fill-opacity", "stroke-opacity", "fill-rule", "font-size", "text-anchor", "font-weight"}
WORDS_PER_SECOND = 3.2  # estimated speaking rate while there is no voice yet
TAIL_S = .35  # a shot with dialogue must be at least this much longer than the dialogue


def cleaned(svg: str) -> str:
    """Let only geometry and text through; an unknown tag or attribute is an error, not silently dropped."""
    if not svg.strip():
        raise ValueError("no sketch yet")
    if len(svg) > 6000 or "<!" in svg or "<?" in svg:
        raise ValueError("sketch too long or contains unexpected declarations")
    try:
        root_el = ET.fromstring(f"<g>{svg}</g>")
    except ET.ParseError as e:
        raise ValueError(f"sketch is not valid SVG: {e}") from e
    wrapper = root_el[0] if len(root_el) == 1 else None
    if wrapper is not None and wrapper.tag in ("svg", "{http://www.w3.org/2000/svg}svg") and wrapper.get("viewBox") == "0 0 320 180" and set(wrapper.attrib) <= {"viewBox", "width", "height"}:
        for e in wrapper.iter():  # strip an <svg> wrapper that matches the frame size; its content is still filtered as usual
            e.tag = e.tag.replace("{http://www.w3.org/2000/svg}", "")
        root_el[:] = list(wrapper)
    for e in root_el.iter():
        if e.tag not in ALLOWED_TAGS:
            raise ValueError(f"sketch has a tag that is not allowed: {e.tag}")
        if leaf := [k for k, v in e.attrib.items() if k not in ALLOWED_ATTRS or "url(" in v.lower()]:
            raise ValueError(f"sketch has attributes that are not allowed: {leaf}")
    if not any(e.tag not in ("g", "text", "tspan") for e in root_el.iter()):
        raise ValueError("sketch draws no shape")
    return ET.tostring(root_el, encoding="unicode")


def _voice_clips(script: Script, folder: Path) -> dict[tuple[int, int], list[tuple[str, str, Path | None, float]]]:
    """(scene, line) → the line's sentences: (text, speaker, wav if any, seconds). Matched by text and speaker, so a changed line no longer matches."""
    found = {}
    for p in sorted(folder.glob("[0-9]*.json")) if folder.exists() else []:
        if p.name.count(".") == 1 and p.with_suffix(".wav").exists():
            found.setdefault(json.loads(p.read_text(encoding="utf-8")).get("text"), []).append(p.with_suffix(".wav"))
    out: dict = {}
    for s, group_entries in zip(script.scenes, script.sentence_units("vi")):
        for u in group_entries:
            ds = found.get(u.text, [])
            wav = next((w for w in ds if w.name.startswith(f"{s.idx:02d}-")), ds[0] if ds else None)
            out.setdefault((s.idx, u.line_idx), []).append((u.text, u.speaker, wav, probe_duration(wav) if wav else max(.7, len(u.text.split()) / WORDS_PER_SECOND)))
    return out


def line_durations(script: Script, folder: Path) -> dict[tuple[int, int], tuple[float, bool]]:
    return {k: (sum(x[3] for x in v), all(x[2] for x in v)) for k, v in _voice_clips(script, folder).items()}


def build_timeline(script: Script, board: list[dict], folder: Path, timing: dict[str, float] | None = None) -> tuple[list[tuple[float, float]], list[tuple]]:
    """((start, length) of each shot, lines (start, end, text, role, wav)). A shot shorter than its lines is stretched to fit; `starts` sets each sentence's time.

    `timing`: shot → playback speed-up factor. The returned seconds are performance seconds, so a voice (which is not sped up) spans longer by that factor."""
    g, t, shot, lines = _voice_clips(script, folder), 0.0, [], []
    for x in board:
        k = (timing or {}).get(x["id"], (timing or {}).get("", 1.0))
        sentences = [(*c[:3], c[3] * k) for i in x["lines"] for c in g[(x["scene"], i)]]
        handle = sum(c[3] for c in sentences)
        length = max(float(x["sec"]), handle + TAIL_S if sentences else 0.0)
        a = t + (length - handle) * .4 if sentences else t
        time_marks = x.get("starts") or []
        for i, (caption, role, wav, d) in enumerate(sentences):
            if len(time_marks) == len(sentences):  # the editor's timing; wait if the previous sentence has not ended, never talk over it
                a = max(t + time_marks[i], lines[-1][1] if i else 0.0)
            lines.append((a, a + d, caption, role, wav))
            a += d
        if sentences:
            length = max(length, a - t + .1)
        shot.append((t, length))
        t += length
    return shot, lines


def work_on(script: Script, board: list[dict], folder: Path, goal: Path, video: bool = True) -> str:
    from storyforge.toon import audio_track, page_frames, reference_material
    from storyforge.toon.assemble_media import _write_wav, read_wav, subtitle_text

    shutil.rmtree(goal, ignore_errors=True)
    (goal / "frames").mkdir(parents=True)
    shot, lines = build_timeline(script, board, folder)
    length = shot[-1][0] + shot[-1][1]
    ds = []
    for i, (x, (t, d)) in enumerate(zip(board, shot)):
        caption = "".join(f'<text x="240" y="{82 + 36 * n}" font-size="28" fill="#555">{html.escape(c)}</text>' for n, c in enumerate(textwrap.wrap(x["action"], 98)[:2]))
        # Caption on top, 1440×810 sketch in the middle, bottom band left for subtitles
        ds.append((i, ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1920 1080" width="1920" height="1080" style="display:block;font-family:BVP">'
                   '<rect width="1920" height="1080" fill="#EFEBE2"/><svg x="240" y="140" width="1440" height="810" viewBox="0 0 320 180"><rect width="320" height="180" fill="#FFF"/>'
                   f'<g stroke-linecap="round" stroke-linejoin="round">{cleaned(x["sketch"])}</g></svg><rect x="240" y="140" width="1440" height="810" fill="none" stroke="#333" stroke-width="4"/>'
                   f'<text x="240" y="44" font-size="32" fill="#333">Scene {x["scene"]} · {html.escape(x["id"])} · {d:.1f} seconds</text>{caption}</svg>')))
    page_frames.capture_frames(ds, goal / "frames", worker_count=4)
    for n in range(0, len(ds), 28):
        reference_material._contact_sheet([(f"{board[i]['id']} | scene {board[i]['scene']} | {shot[i][0]:.1f}s", goal / f"frames/{i:05d}.jpg") for i in range(n, min(n + 28, len(ds)))], 4, 480, goal / f"all-drafts-{n // 28 + 1}.png")
    # `closed-*`: the same sketches without the shot notes, for whoever must judge the film knowing nothing about it
    (goal / "closed").mkdir()
    for i in range(len(ds)):
        with Image.open(goal / f"frames/{i:05d}.jpg") as im:
            w, h = im.size
            im.crop(tuple(round(v) for v in (w * .125, h * 140 / 1080, w * .875, h * 950 / 1080))).save(goal / f"closed/{i:05d}.jpg")
    for n in range(0, len(ds), 28):
        reference_material._contact_sheet([(f"{shot[i][0]:.1f}s", goal / f"closed/{i:05d}.jpg") for i in range(n, min(n + 28, len(ds)))], 4, 480, goal / f"closed-drafts-{n // 28 + 1}.png")
    pot = "\n".join(f"scene {x['scene']}, shot {x['id']}, {t:.1f}s, {d:.1f}s long: {x['action']}" for x, (t, d) in zip(board, shot))
    lt = "\n".join(f"{a:.1f}–{b:.1f}s · {role}: {caption}" for a, b, caption, role, _ in lines)
    (goal / "all-drafts.txt").write_text(f"Draft, {length:.0f} seconds long, {len(board)} shots, sketched, one still picture per shot.\n\nSHOTS:\n{pot}\n\nLINES BY SECOND:\n{lt}\n", encoding="utf-8")
    silent_count = sum(w is None for *_, w in lines)
    if video:
        L, _, _ = audio_track.mix_audio(length, [], [], [(a, read_wav(w)) for a, _, _, _, w in lines if w])
        _write_wav(goal / "sound.wav", L / max(1e-6, np.abs(L).max()) * .8)
        (goal / "subtitles.ass").write_text(subtitle_text(lines, length), encoding="utf-8")
        concat_list = "".join(f"file '{goal.resolve()}/frames/{i:05d}.jpg'\nduration {d:.3f}\n" for i, (_, d) in enumerate(shot))
        (goal / "frames.txt").write_text(concat_list + f"file '{goal.resolve()}/frames/{len(shot) - 1:05d}.jpg'\n", encoding="utf-8")
        run_ffmpeg(["-y", "-f", "concat", "-safe", "0", "-i", str(goal / "frames.txt"), "-i", str(goal / "sound.wav"), "-t", f"{length:.3f}",
                    "-filter_complex", f"[0:v]fps=24,subtitles={goal / 'subtitles.ass'}:fontsdir={ROOT / 'assets/fonts'},scale=1280:720,format=yuv420p[v]",
                    "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-crf", "22", "-preset", "veryfast", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(goal / "draft.mp4")])
    return f"{len(board)} shots, {length:.0f} seconds" + (f", {silent_count} sentences have no voice yet and are left silent" if silent_count else "")
