"""Frames + lines + sound effects + music + subtitles → mp4, after the frames pass G1."""

from __future__ import annotations

import json
import logging
import wave
from pathlib import Path

import numpy as np

from storyforge.core.config import ROOT, load_images, load_style
from storyforge.core.media import probe_duration, run_ffmpeg
from storyforge.toon import audio_track
from storyforge.toon.draw import FPS

log = logging.getLogger(__name__)

SR = audio_track.SR
BRIEF = "2D cartoon drawing with curved ink lines and flat color areas, the screen cuts across the ground (the inside of the earth is visible too)"
BRIEF_3D = "3D solid characters flat-shaded in two color tones with black ink outlines; a countryside village background of flat color areas built in 3D; landscape 16:9 frame"


def read_wav(p: Path) -> np.ndarray:
    with wave.open(str(p)) as w:
        x, sr = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16) / 32768, w.getframerate()
    n = int(len(x) * audio_track.SR / sr)
    return np.interp(np.arange(n) * sr / audio_track.SR, np.arange(len(x)), x)


def _write_wav(p: Path, x: np.ndarray) -> None:
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(audio_track.SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


def _subtitle_time(t: float) -> str:
    return f"{int(t // 3600)}:{int(t // 60) % 60:02d}:{t % 60:05.2f}"


def subtitle_text(lines, dur: float) -> str:
    """Subtitles come from the approved text. `lines`: (start, end, text, role, wav)."""
    s = """[Script Info]
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV
Style: L,Be Vietnam Pro,56,&H00FFFFFF,&H00142030,&H00000000,1,1,5,0,2,220,220,46

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = sorted(lines)
    for k, (a, b, caption, _, _) in enumerate(lines):
        beyond = lines[k + 1][0] if k + 1 < len(lines) else dur
        s += f"Dialogue: 0,{_subtitle_time(a)},{_subtitle_time(min(b + .45, max(b, beyond - .02)))},L,,0,0,0,,{caption}\n"
    return s


def check_frames(film, n: int) -> list[tuple[int, int]]:
    """(scene, frame) pairs to check: 5 evenly spread frames per scene; films over 12 scenes get 3 per scene (short scenes, still more frames in total)."""
    time_marks = [*film.scene, film.dur]
    return [(c + 1, min(n - 1, round((time_marks[c] + (time_marks[c + 1] - time_marks[c]) * u) * FPS))) for c in range(len(film.scene)) for u in ((.1, .3, .5, .7, .92) if len(film.scene) <= 12 else (.15, .5, .85))]


def g1(film, script, n: int, work_dir: Path) -> bool:
    from PIL import Image

    from storyforge.comply import gate_image, gate_script
    from storyforge.produce.images import SceneImage

    d = work_dir / "work/g1"
    d.mkdir(parents=True, exist_ok=True)
    ims = []
    for scene, i in check_frames(film, n):
        p = d / f"{scene:02d}-{i:05d}.png"
        Image.open(work_dir / f"work/frames/{i:05d}.jpg").resize((1280, 720), Image.LANCZOS).save(p)
        ims.append(SceneImage(scene, p, script.scenes[scene - 1].show, 1, 0))
    result = gate_image.run(script, ims, {}, gate_image.build_deps(
        gate_script.build_deps(), load_style(), load_images(), None, check_colors=False, style_brief=BRIEF, max_attempts=0, prompt_from_image=True))
    reason_text = [f"scene {r.scene_idx}: {r.rule} {r.detail}" for v in result.history for r in v.reasons]
    (work_dir / "work/g1.json").write_text(json.dumps({"verdict": result.verdict, "frames": len(ims), "reasons": reason_text}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"G1 {result.verdict}: {len(ims)} frames", *reason_text, sep="\n  ")
    return result.passed


def finish_film(film, script, n: int, work_dir: Path, skip_g1: bool = False) -> int:
    w = work_dir / "work"
    L, H, N = audio_track.mix_audio(film.dur, film.sound_fx, film.music, [(a, read_wav(p)) for a, _, _, _, p in film.lines])
    peak = max(1e-6, np.abs(L).max())
    x = L / peak * .8 + H * .5 + N * .5
    _write_wav(w / "sound.wav", np.tanh(x * 1.1) * .86)
    (w / "subtitles.ass").write_text(subtitle_text(film.lines, film.dur), encoding="utf-8")
    ground = True
    if not skip_g1:
        ground = g1(film, script, n, work_dir)
    out = work_dir / ("ogre-preview.mp4" if skip_g1 else "encoded.mp4")
    if not ground:
        return 2
    run_ffmpeg([
        "-y", "-framerate", str(FPS), "-i", str(w / "frames/%05d.jpg"), "-i", str(w / "sound.wav"), "-frames:v", str(n),
        "-filter_complex", f"[0:v]subtitles={w / 'subtitles.ass'}:fontsdir={ROOT / 'assets/fonts'},format=yuv420p[v];[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100[a]",
        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-colorspace", "bt709", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out),
    ])
    print(out, f"{probe_duration(out):.1f} s")
    return 0
