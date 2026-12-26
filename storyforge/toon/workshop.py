"""3D workshop: build a whole shot in Blender (characters, props, background, camera in one space), check for broken frames, assemble a preview.

    python -m storyforge.toon.workshop c15 --inspect 9            # 9 evenly spread frames, small, on one sheet out/workshop/c15/inspect.png
    python -m storyforge.toon.workshop c15 --at 0.4,0.9     # exactly these seconds
    python -m storyforge.toon.workshop c15 --clip             # whole shot, 960×540, with audio if any → out/workshop/c15/c15-preview.mp4
    python -m storyforge.toon.workshop c15 --clip --full    # 1920×1080
    python -m storyforge.toon.workshop --section c7,c15          # join fully rendered shots + G1 → out/workshop/clip-preview.mp4
    python -m storyforge.toon.workshop --film                 # whole film + subtitles + mixed audio + G1 → out/workshop/film/
    python -m storyforge.toon.workshop --file x.py --inspect 6    # try a sample, not a shot from the board

Code in `bl/` and `scripts/shots/` runs inside Blender and cannot import `storyforge`.
"""

from __future__ import annotations

import argparse
import ast
import fcntl
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from PIL import Image

from storyforge.core.config import ROOT, ConfigError
from storyforge.core.media import run_ffmpeg

FPS = 24
BL = Path(__file__).with_name("bl")
SHOTS_DIR = ROOT / "scripts/shots"
OUTPUT_DIR = ROOT / "out/workshop"
FILM_CONFIG = ROOT / "examples/storyboards/workshop.json"  # {"script": "examples/<film>.json", "dir": "<film>", "dissolves": [["c1", "c2", 12, "head"]]}; local only (D-081)
MAX_DEVIATION = 34.0
FRAMES_PER_TURN = 40  # max frames per hold of the machine
GPU_RESET_DIR = Path("/Library/Logs/DiagnosticReports")  # macOS writes one *.gpuRestart report here per GPU reset


def current_film() -> tuple[Path, dict]:
    """(script, dissolves) of the film being built. A dissolve does not change length: "head" fades the next shot in over the previous shot's frozen last frame,
    "tail" dissolves the previous shot into the next shot's first frame, so the next shot starts fully lit. Undeclared joins are hard cuts.
    "wipe" slides the next shot in from left to right; "iris" is a circle closing the first shot and opening the second, with "" for the start or end of the film;
    an optional fifth item [x, y] puts the centre of the circle there, as fractions of the picture."""
    if not FILM_CONFIG.exists():
        raise ConfigError(f'no film selected: create {FILM_CONFIG.relative_to(ROOT)} with {{"script": "examples/<film>.json"}}, see examples/README.md')
    d = json.loads(FILM_CONFIG.read_text(encoding="utf-8"))
    return ROOT / d["script"], {(a, b): (k, kind, *center) for a, b, k, kind, *center in d.get("dissolves", [])}


def film_dirs() -> tuple[Path, Path]:
    """(shot code, output) of the film being built. Shot ids repeat across films, so `dir` in workshop.json gives each film its own
    `scripts/shots/<dir>/` and `out/workshop/<dir>/`; without it the film uses the two roots. The GPU queue in `OUTPUT_DIR` stays shared."""
    d = (json.loads(FILM_CONFIG.read_text(encoding="utf-8")) if FILM_CONFIG.exists() else {}).get("dir", "")
    if d and not re.fullmatch(r"[a-z0-9][a-z0-9-]*", d):
        raise ConfigError(f"{FILM_CONFIG.name}: `dir` must be a plain folder name, got {d!r}")
    return SHOTS_DIR / d, OUTPUT_DIR / d


def shot_table(script_file: Path | None = None) -> tuple[list[dict], object, Path]:
    """(shots with seconds and lines relative to shot start, script, voice directory) from the film crew's locked animatic.

    `timing` > 1: the picture plays faster than performed (D-079). `length` and `lines` here are screen seconds; shot code is still written in performance seconds, see `performance_job`."""
    from storyforge.direct import crew
    from storyforge.ingest.script_parser import load_script
    from storyforge.toon.animatic import build_timeline

    script_file = script_file or current_film()[0]
    room = crew.Room(crew.load_crew(), script_file.stem, load_script(script_file))
    s, b = room.script(), room.board()
    if (time_marks := ROOT / "examples/storyboards" / f"{script_file.stem}-marks.json").exists():  # line timings from the final recording override the animatic's `starts`
        fresh = json.loads(time_marks.read_text(encoding="utf-8"))
        b = [x | {"starts": fresh.get(x["id"], x.get("starts"))} for x in b]
    voice_dir = room.out / "work/voice"
    f = ROOT / "examples/storyboards" / f"{script_file.stem}-timing.json"
    timing = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    shots, lines = build_timeline(s, b, voice_dir, timing)
    out = []
    for x, (t, d) in zip(b, shots):
        ellipsoid, k = [], timing.get(x["id"], timing.get("", 1.0))
        for a, z, caption, shoulder, wav in lines:
            if t - 1e-6 <= a < t + d - 1e-6:
                m = wav.with_suffix(".mouth.json") if wav else None
                # rounded: a sum of floats differs by 1e-15 when an EARLIER shot changes length, and that alone expired finished frames
                ellipsoid.append({"a": round((a - t) / k, 4), "b": round((z - t) / k, 4), "caption": caption, "shoulder": shoulder, "wav": str(wav) if wav else "", "vis": json.loads(m.read_text())["items"] if m and m.exists() else []})
        out.append({"id": x["id"], "scene": x["scene"], "length": round(max(d, x["sec"]) / k, 4), "timing": k, "job": x["action"], "lines": ellipsoid})
    return out, s, voice_dir


def module_files(file: Path) -> list[Path]:
    """The files in `bl/` and `scripts/shots/` this shot loads, including transitively. Editing scene 9's background does not expire scene 2's frames."""
    seen_value, waiting = {}, [file, BL / "run_shot.py"]
    # exact names only: macOS ignores case, so `import _scene5 as C5` matched c5.py and editing shot 5 deleted shot 15's frames mid-render
    present = {d: {q.name for q in d.glob("*.py")} for d in {BL, file.parent, SHOTS_DIR}}
    while waiting:
        p = waiting.pop()
        if p in seen_value:
            continue
        seen_value[p] = p.read_bytes()
        for closed in re.findall(r"^[ \t]*(?:from|import)[ \t]+([^#\n]+)", seen_value[p].decode(), re.MULTILINE):
            for item_name in re.findall(r"\w+", closed):
                waiting += [BL / f"{item_name}.py"] * (f"{item_name}.py" in present[BL]) + [d / f"{item_name}.py" for d in (file.parent, SHOTS_DIR) if f"{item_name}.py" in present[d]][:1]
    return sorted(seen_value)


def _code_only(p: Path) -> bytes:
    """The parsed code without comments and docstrings, so editing prose does not expire rendered frames."""
    tree = ast.parse(p.read_bytes())
    for n in ast.walk(tree):
        if isinstance(n, ast.Module | ast.FunctionDef | ast.ClassDef) and ast.get_docstring(n, False) is not None:
            n.body[0].value.value = ""
    return ast.dump(tree).encode()


def _code_stamp(file: Path, job: dict) -> str:
    h = hashlib.sha1(json.dumps(job, sort_keys=True).encode())
    for p in module_files(file):
        h.update(_code_only(p))
    return h.hexdigest()


def _is_our_turn(draw: Path) -> bool:
    """The smallest ticket that still has an owner gets the turn; tickets of dead processes are discarded."""
    for p in sorted(draw.parent.glob("*-*")):
        if p == draw:
            return True
        try:
            os.kill(int(p.name.split("-")[1]), 0)
        except ProcessLookupError:
            p.unlink(missing_ok=True)
        except (PermissionError, ValueError):
            pass
        else:
            return False
    return True


@contextmanager
def _gpu_turn(frame: int = 1, machine_dir: Path | None = None):
    """The whole crew shares one GPU: one render turn at a time. First come, first served; a preview of a few frames counts as arriving 5 minutes earlier."""
    machine_dir = machine_dir or OUTPUT_DIR
    (machine_dir / ".queue").mkdir(parents=True, exist_ok=True)
    draw = machine_dir / ".queue" / f"{int((time.time() - (300 if frame <= 12 else 0)) * 1000):014d}-{os.getpid()}-{threading.get_ident()}"
    draw.touch()
    try:
        with (machine_dir / ".may0").open("w") as f:
            while True:
                if _is_our_turn(draw):
                    try:
                        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except OSError:
                        pass
                time.sleep(.3)
            yield
    finally:
        draw.unlink(missing_ok=True)


def blender_count(wanted: int, minutes: float = 15.0) -> int:
    """How many Blender processes may run now. Starting new ones on a GPU that keeps resetting takes the whole desktop down (2026-12-25: 19 resets
    in 9 minutes, then a forced power-off), so one recent reset means one process at a time and two mean stop."""
    resets = sum(time.time() - p.stat().st_mtime < minutes * 60 for p in GPU_RESET_DIR.glob("*.gpuRestart")) if GPU_RESET_DIR.is_dir() else 0
    if resets >= 2:
        raise RuntimeError(f"the GPU was reset {resets} times in the last {minutes:.0f} minutes: rendering stopped to protect the machine; do not retry, report it")
    return 1 if resets else wanted


def wait_until_done(r: subprocess.Popen, tally, startup_timeout: float = 75.0, standstill: float = 30.0) -> bool:
    """Wait for a render process. Blender often hangs hard on the GPU (CPU drops to 0, no frames): if no new frame appears for too long, kill it and return False."""
    found, moment, waiting = tally(), time.monotonic(), startup_timeout
    try:
        while r.poll() is None:
            time.sleep(.2)
            if (fresh := tally()) != found:
                found, moment, waiting = fresh, time.monotonic(), standstill
            elif time.monotonic() - moment > waiting:
                return False
        return True
    finally:
        if r.poll() is None:
            r.kill()
            r.wait()


def performance_job(x: dict) -> dict:
    """Board shot → Blender job, converting screen seconds back to performance seconds. Frame `i` is rendered at performance second `i / FPS * timing`."""
    k = x["timing"]
    lines = [c | {"a": c["a"] * k, "b": c["b"] * k, "vis": [[a * k, b * k, m] for a, b, m in c["vis"]]} for c in x["lines"]]
    return {"shot": x["id"], "length": x["length"] * k, "timing": k, "lines": lines}


def full_quality_job(x: dict) -> dict:
    """The full-quality job exactly as `construct` hashes it, to tell whether frames on disk still match the code."""
    shots_dir, out_dir = film_dirs()
    file = shots_dir / f"{x['id']}.py"
    return performance_job(x) | {"file": str(file.resolve()), "out": str(out_dir / x["id"] / "frames-1080"), "width": 1920, "height": 1080, "trial": False}


def construct(file: Path, job: dict, frame: list[int], out: Path, width: int = 1920, height: int = 1080, worker_count: int = 2) -> int:
    """Render missing frames; a change in code or lines expires all old frames. Frames the GPU paints wrong are re-rendered; more than six passes is an error."""
    from storyforge.stage.render import find_blender
    from storyforge.toon.solids3d import deviation

    out.mkdir(parents=True, exist_ok=True)
    job = job | {"file": str(file.resolve()), "out": str(out), "width": width, "height": height, "trial": height < 1080}
    starts = _code_stamp(file, job)
    if not (out / "head").exists() or (out / "head").read_text() != starts:
        for p in out.glob("[0-9]*.png"):
            p.unlink()
        (out / "checked").unlink(missing_ok=True)
        (out / "head").write_text(starts)
    missing_items = [i for i in frame if not (out / f"{i:05d}.png").exists()]
    fresh, blender = len(missing_items), find_blender(None)

    def run_through(ds):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "job.json"
            p.write_text(json.dumps(job | {"frames": ds}))
            log_file = Path(d) / "numbers.txt"
            with log_file.open("w") as f:
                r = subprocess.Popen([str(blender), "-b", "--python-exit-code", "1", "--python", str(BL / "run_shot.py"), "--", str(p)], stdout=f, stderr=subprocess.STDOUT)
                if not wait_until_done(r, lambda: sum((out / f"{i:05d}{d}.png").exists() for i in ds for d in ("", "-k"))):
                    return  # GPU hang: missing frames are re-rendered on the next pass
            if r.returncode or any(not (out / f"{i:05d}.png").exists() for i in ds):
                raise RuntimeError(f"Blender error {r.returncode}:\n{log_file.read_text(errors='replace')[-3500:]}")

    def is_broken(i):
        p, k = out / f"{i:05d}.png", out / f"{i:05d}-k.png"
        if job["trial"]:
            return not p.exists()
        if not k.exists():
            p.unlink(missing_ok=True)
            return True
        x = deviation(p, k) > MAX_DEVIATION
        k.unlink()
        if x:
            p.unlink()
        return x

    for _ in range(6):
        if not missing_items:
            return fresh
        for d in range(0, len(missing_items), FRAMES_PER_TURN):  # a whole shot is split into batches, yielding between them to whoever only needs a few frames
            batch = missing_items[d : d + FRAMES_PER_TURN]
            with _gpu_turn(len(missing_items)):
                n = min(blender_count(worker_count), math.ceil(len(batch) / 3))  # more than two processes fill the 4 GB of VRAM and hang the GPU
                with ThreadPoolExecutor(n) as ex:
                    list(ex.map(run_through, [batch[k::n] for k in range(n)]))
        with ThreadPoolExecutor(8) as ex:
            missing_items = [i for i, h in zip(missing_items, ex.map(is_broken, missing_items)) if h]
    if missing_items:
        raise RuntimeError(f"frames {missing_items[:5]} still broken or hung after six renders")
    return fresh


def odd_frames(out: Path, n: int, o: int = 24, threshold: float = 14.0, longest: int = 3) -> list[int]:
    """Runs of 1 to `longest` frames where a cell differs sharply from the frames BOTH before and after the run while those two match: the GPU painted
    both the image and its reference wrong. A run longer than one frame must spoil a large part of the frame. Alpha counts as a channel, because a frame can lose only its transparency.

    Frames are interleaved across processes, so when one process breaks, the neighboring frames are usually still fine."""
    def make_small(i):
        with Image.open(out / f"{i:05d}.png") as im:
            return np.asarray(im.convert("RGBA").resize((o * 2, o * 9 // 8), Image.BOX), dtype=float)

    with ThreadPoolExecutor(8) as ex:
        x = np.stack(list(ex.map(make_small, range(n))))
    odd = set()
    for k in range(1, min(longest, n - 2) + 1):
        a, c = x[: -k - 1], x[k + 1 :]
        still = np.abs(a - c).max(-1)
        deviation = np.min([np.minimum(np.abs(b - a).max(-1), np.abs(b - c).max(-1)) for b in (x[m : m + len(a)] for m in range(1, k + 1))], axis=0) - still
        spoiled = (deviation > threshold).mean((1, 2)) > (0 if k == 1 else .12)  # a limb swinging out and back also fills a run; a broken run spoils the whole frame
        for i in np.flatnonzero(spoiled):
            odd.update(range(int(i) + 1, int(i) + 1 + k))
    return sorted(odd)


def build_clip(file: Path, job: dict, n: int, out: Path, width: int, height: int) -> int:
    """Render a whole shot; re-render odd frames once to compare: identical means real fast motion, different means keep the new one."""
    fresh = construct(file, job, list(range(n)), out, width, height)
    if n < 3:
        return fresh
    for this_pass in range(7):
        leaf = [i for i in odd_frames(out, n) if (out / f"{i:05d}.png").name not in _inspected(out)]
        if not leaf:
            return fresh
        if this_pass == 6:
            break
        shots = {i: _thumbnail(out / f"{i:05d}.png") for i in leaf}
        for i in leaf:
            (out / f"{i:05d}.png").unlink()
        construct(file, job, leaf, out, width, height)
        real_item = [f"{i:05d}.png" for i in leaf if np.abs(_thumbnail(out / f"{i:05d}.png") - shots[i]).max() < 3]
        (out / "checked").write_text(json.dumps(sorted(_inspected(out) | set(real_item))))
        print("odd frames", leaf, "of which real motion:", len(real_item))
    raise RuntimeError(f"frames {leaf} still change after six re-renders")


def _thumbnail(p: Path):
    with Image.open(p) as im:
        return np.asarray(im.convert("RGBA").resize((96, 54), Image.BOX), dtype=float)


def _inspected(out: Path) -> set[str]:
    p = out / "checked"
    return set(json.loads(p.read_text())) if p.exists() else set()


def inspection_sheet(ds: list[tuple[str, Path]], goal: Path, column: int = 3, width: int = 620) -> Path:
    from storyforge.toon.reference_material import _contact_sheet

    _contact_sheet(ds, column, width, goal)
    return goal


def assemble_media(out: Path, n: int, job: dict, goal: Path) -> Path:
    """Frames → mp4, with existing voices laid at their times."""
    enter, audio_filters = [], []
    for k, c in enumerate(c for c in job["lines"] if c["wav"]):
        enter += ["-i", c["wav"]]
        audio_filters.append(f"[{k + 1}:a]aresample=44100,adelay={round(c['a'] * 1000)}:all=1[a{k}]")
    length = n / FPS
    blend = "".join(f"[a{k}]" for k in range(len(audio_filters))) + f"amix=inputs={len(audio_filters)}:normalize=0,apad,atrim=0:{length:.3f}[a]" if audio_filters else f"anullsrc=r=44100:cl=mono,atrim=0:{length:.3f}[a]"
    run_ffmpeg(["-y", "-framerate", str(FPS), "-i", str(out / "%05d.png"), *enter, "-filter_complex", ";".join([*audio_filters, blend]), "-map", "0:v", "-map", "[a]", "-frames:v", str(n),
                "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", str(goal)])
    return goal


def assemble_segment(shots: list[dict], goal: Path) -> Path:
    """Join rendered 1920×1080 shots in order, with subtitles from the approved lines. No music, no sound effects."""
    from storyforge.toon.assemble_media import subtitle_text

    t, lines = 0.0, []
    for x in shots:
        lines += [(t + c["a"], t + c["b"], c["caption"], c["shoulder"], None) for c in x["lines"]]
        t += round(x["length"] * FPS) / FPS
    ass = goal.with_suffix(".ass")
    ass.write_text(subtitle_text(lines, t), encoding="utf-8")
    n = len(shots)
    run_ffmpeg(["-y", *(a for x in shots for a in ("-i", str(film_dirs()[1] / x["id"] / f"{x['id']}.mp4"))), "-filter_complex",
                "".join(f"[{k}:v][{k}:a]" for k in range(n)) + f"concat=n={n}:v=1:a=1[v0][a0];[v0]subtitles={ass}:fontsdir={ROOT / 'assets/fonts'}[v];[a0]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100[a]",
                "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(goal)])
    return goal


def dissolve(fore: list[Path], beyond: list[Path], k: int, kind: str, out: Path) -> tuple[list[Path], list[Path]]:
    out.mkdir(parents=True, exist_ok=True)
    standstill, run_through = (fore[-1], beyond[:k]) if kind == "head" else (beyond[0], fore[-k:])
    fresh = []
    for i, p in enumerate(run_through):
        u = (i + 1) / (k + 1)
        with Image.open(p) as a, Image.open(standstill) as b:
            fresh.append(out / f"{i:03d}.png")  # keep the source frame's color mode: changing it mid-sequence makes ffmpeg reset the filters and truncate the film
            Image.blend(b.convert(a.mode), a, u if kind == "head" else 1 - u).save(fresh[-1], compress_level=1)
    return (fore, fresh + beyond[k:]) if kind == "head" else (fore[:-k] + fresh, beyond)


IRIS_COLOR = (43, 29, 26)  # ink brown behind the iris


def wipe(before: Path, after: list[Path], k: int, out: Path) -> list[Path]:
    """Soft wipe from left to right: the first `k` frames of the next shot slide in over the frozen last frame."""
    out.mkdir(parents=True, exist_ok=True)
    fresh = []
    with Image.open(before) as im:
        frozen = im.convert("RGB")
    for i, p in enumerate(after[:k]):
        u, soft = (i + 1) / (k + 1), .06
        u = u * u * (3 - 2 * u) * (1 + soft)
        x = np.linspace(0, 1, frozen.width)
        m = Image.fromarray(np.tile((np.clip((u - x) / soft, 0, 1) * 255).astype(np.uint8), (frozen.height, 1)))
        with Image.open(p) as im:
            fresh.append(out / f"{i:03d}.png")
            Image.composite(im.convert("RGB"), frozen, m).convert(im.mode).save(fresh[-1], compress_level=1)
    return fresh + after[k:]


def iris(ds: list[Path], k: int, opening: bool, out: Path, center: tuple[float, float] = (.5, .5)) -> list[Path]:
    """Iris: opens on the first `k` frames (`opening`) or closes on the last `k`, fully dark on the outer frame.
    `center`: centre of the circle as fractions of the picture."""
    out.mkdir(parents=True, exist_ok=True)
    fresh = []
    for i, p in enumerate(ds[:k] if opening else ds[-k:]):
        u = (i if opening else k - 1 - i) / k
        with Image.open(p) as im:
            w, h = im.size
            y, x = np.ogrid[:h, :w]
            cx, cy = center[0] * w, center[1] * h
            r = math.hypot(max(cx, w - cx), max(cy, h - cy)) * u ** 1.5
            m = Image.fromarray((np.clip(r - np.hypot(x - cx, y - cy), 0, 1) * 255).astype(np.uint8))
            fresh.append(out / f"{'open' if opening else 'close'}{i:03d}.png")
            Image.composite(im.convert("RGB"), Image.new("RGB", (w, h), IRIS_COLOR), m).convert(im.mode).save(fresh[-1], compress_level=1)
    return fresh + ds[k:] if opening else ds[:-k] + fresh


def assemble_film(shots: list[dict], sound_fx: Path, goal: Path) -> Path:
    """Whole film: straight from 1080 frames (no double compression), subtitles from approved lines, audio already mixed so no more loudness adjustment."""
    from storyforge.toon.assemble_media import subtitle_text

    t, lines, frames_by_shot = 0, [], {}
    for x in shots:
        n, out = round(x["length"] * FPS), film_dirs()[1] / x["id"] / "frames-1080"
        missing_items = [i for i in range(n) if not (out / f"{i:05d}.png").exists()]
        if missing_items or (out / "head").read_text() != _code_stamp(film_dirs()[0] / f"{x['id']}.py", full_quality_job(x)):
            raise RuntimeError(f"{x['id']}: {len(missing_items)} frames missing or frames older than the code, rebuild with --clip --full")
        lines += [(t / FPS + c["a"], t / FPS + c["b"], c["caption"], c["shoulder"], None) for c in x["lines"]]
        frames_by_shot[x["id"]] = [out / f"{i:05d}.png" for i in range(n)]
        t += n
    for (a, b), (k, kind, *center) in current_film()[1].items():
        place = goal.parent / "dissolve" / f"{a or 'start'}-{b or 'end'}"
        if kind == "iris":  # an empty side is the start or the end of the film
            if a in frames_by_shot:
                frames_by_shot[a] = iris(frames_by_shot[a], k, False, place, *center)
            if b in frames_by_shot:
                frames_by_shot[b] = iris(frames_by_shot[b], k, True, place, *center)
        elif a in frames_by_shot and b in frames_by_shot and kind == "wipe":
            frames_by_shot[b] = wipe(frames_by_shot[a][-1], frames_by_shot[b], k, place)
        elif a in frames_by_shot and b in frames_by_shot:
            frames_by_shot[a], frames_by_shot[b] = dissolve(frames_by_shot[a], frames_by_shot[b], k, kind, place)
    frame = [p for ds in frames_by_shot.values() for p in ds]
    goal.parent.mkdir(parents=True, exist_ok=True)
    ass, ds = goal.with_suffix(".ass"), goal.with_suffix(".ffconcat")
    ass.write_text(subtitle_text(lines, t / FPS).replace("Be Vietnam Pro,56,", "Be Vietnam Pro,68,"), encoding="utf-8")  # early readers
    ds.write_text("ffconcat version 1.0\n" + "".join(f"file '{p}'\nduration {1 / FPS:.9f}\n" for p in [*frame, frame[-1]]))  # ffmpeg swallows the last frame, so repeat it
    run_ffmpeg(["-y", "-f", "concat", "-safe", "0", "-i", str(ds), "-i", str(sound_fx), "-filter_complex",
                f"[0:v]setpts=N/{FPS}/TB,fps={FPS},subtitles={ass}:fontsdir={ROOT / 'assets/fonts'},format=yuv420p[v]", "-map", "[v]", "-map", "1:a", "-frames:v", str(t),
                "-r", str(FPS), "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(goal)])
    found = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames", "-of", "csv=p=0", str(goal)], capture_output=True, text=True, check=True).stdout.strip().rstrip(","))
    if found != t:
        raise RuntimeError(f"film came out with {found} frames, expected {t}")
    return goal


def reference_material(shots: list[dict], script, sound_fx: list[tuple], music: list[tuple], goal: Path, extra_note: str = "") -> int:
    """Material from the freshly built 3D film for the crew's finishing stage. Collect after the last `done`: the crew rejects material older than the work."""
    from types import SimpleNamespace as N

    from storyforge.toon import reference_material as tl

    frame, group_entries, enter = [], [], {b: kind if kind in ("wipe", "iris") else "dissolve" for (_, b), (_, kind, *_) in current_film()[1].items() if b}
    for x in shots:
        t = len(frame) / FPS
        group_entries.append(N(scene=x["scene"], t0=t, dur=x["length"], enter=enter.get(x["id"], "cut"), lines=[(c["a"], c["b"], c["caption"], c["shoulder"]) for c in x["lines"]]))
        frame += [film_dirs()[1] / x["id"] / "frames-1080" / f"{i:05d}.png" for i in range(round(x["length"] * FPS))]
    starts = {x["id"]: c.t0 for x, c in zip(shots, group_entries)}
    film = N(shots=group_entries, dur=len(frame) / FPS, sound_fx=[(starts[c] + g, item_name, size) for c, g, item_name, size in sound_fx], music=[(starts[a] + x, starts[b] + y - starts[a] - x, item_name) for (a, x), (b, y), item_name in music])
    table = " ".join(f"shot {k}={x['id']}" for k, x in enumerate(shots, 1) if f"c{k}" != x["id"])
    # `reference_material.work_on` counts frames at the 2D film's rate
    return tl.work_on(film, script, film_dirs()[1], goal, f"{extra_note}\nShot ids in the crew's records: {table}", lambda i: frame[min(len(frame) - 1, round(i / tl.FPS * FPS))], film_dirs()[1] / f"film/{current_film()[0].stem}.mp4")


def g1_segment(shots: list[dict], script, goal: Path) -> bool:
    """Screen the test reel through gate G1: four frames per shot, each judged against that shot's scene."""
    from storyforge.comply import gate_image, gate_script
    from storyforge.core.config import load_images, load_style
    from storyforge.produce.images import SceneImage
    from storyforge.toon.assemble_media import BRIEF_3D

    goal.mkdir(parents=True, exist_ok=True)
    ims = []
    for x in shots:
        n = round(x["length"] * FPS)
        for u in (.12, .4, .66, .93):
            i = min(n - 1, round(n * u))
            p = goal / f"{x['scene']:02d}-{x['id']}-{i:05d}.png"
            with Image.open(film_dirs()[1] / x["id"] / "frames-1080" / f"{i:05d}.png") as im:
                im.convert("RGB").resize((1280, 720), Image.LANCZOS).save(p)
            ims.append(SceneImage(x["scene"], p, x["job"], 1, 0))
    result = gate_image.run(script, ims, {}, gate_image.build_deps(
        gate_script.build_deps(), load_style(), load_images(), None, check_colors=False, style_brief=BRIEF_3D, max_attempts=0, prompt_from_image=True))
    reason_text = [f"scene {r.scene_idx}: {r.rule} {r.detail}" for v in result.history for r in v.reasons]
    (goal / "g1.json").write_text(json.dumps({"verdict": result.verdict, "frames": len(ims), "reasons": reason_text}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"G1 {result.verdict}: {len(ims)} frames", *reason_text, sep="\n  ")
    return result.passed


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("shot", nargs="?")
    ap.add_argument("--file", type=Path)
    ap.add_argument("--length", type=float, default=2.0, help="seconds, when using --file")
    ap.add_argument("--inspect", type=int, default=0)
    ap.add_argument("--at", default="")
    ap.add_argument("--clip", action="store_true")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--section", default="", help="comma-separated shot ids: run G1, then join them into a preview reel")
    ap.add_argument("--film", action="store_true", help="assemble the whole film from rendered full-quality frames and out/workshop/sound/mix.wav, then run G1")
    a = ap.parse_args()
    shots_dir, out_dir = film_dirs()
    if a.film:
        ds, script, voice_dir = shot_table()
        print(assemble_film(ds, out_dir / "sound/mix.wav", out_dir / f"film/{current_film()[0].stem}.mp4"))
        gate_ok = g1_segment(ds, script, out_dir / "film/g1")
        shutil.copy(out_dir / "film/g1/g1.json", voice_dir.parent / "g1.json")  # the film crew reads the result here
        return 0 if gate_ok else 2
    if a.section:
        ds, script, _ = shot_table()
        shots = [next(q for q in ds if q["id"] == m) for m in a.section.split(",")]
        print(assemble_segment(shots, out_dir / "clip-preview.mp4"))
        return 0 if g1_segment(shots, script, out_dir / "g1") else 2
    if a.file:
        job, file, item_name, x = {"shot": a.file.stem, "length": a.length, "lines": []}, a.file, a.file.stem, {"length": a.length, "lines": []}
    else:
        x = next((q for q in shot_table()[0] if q["id"] == a.shot), None)
        if x is None or not (file := shots_dir / f"{a.shot}.py").exists():
            ap.error(f"shot {a.shot!r} is not on the board or {shots_dir / a.shot}.py does not exist")
        job, item_name = performance_job(x), a.shot
    base_dir = a.out or out_dir / item_name
    n = round(x["length"] * FPS)
    width, height = (1920, 1080) if a.full else (960, 540)
    if a.clip:
        out = base_dir / f"frames-{height}"
        print(build_clip(file, job, n, out, width, height), "new frames")
        print(assemble_media(out, n, x, base_dir / f"{item_name}{'' if a.full else '-preview'}.mp4"))
        return 0
    ks = [min(n - 1, round(float(g) * FPS)) for g in a.at.split(",")] if a.at else [round((n - 1) * k / max(1, (a.inspect or 6) - 1)) for k in range(a.inspect or 6)]
    out = base_dir / f"frames-{height}"
    construct(file, job, sorted(set(ks)), out, width, height)
    print(inspection_sheet([(f"{k / FPS:.2f}s", out / f"{k:05d}.png") for k in ks], base_dir / "inspect.png", 1 if len(ks) == 1 else 2 if len(ks) in (2, 4) else 3, 1200 if len(ks) == 1 else 620))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
