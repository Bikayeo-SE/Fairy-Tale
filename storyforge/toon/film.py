"""SHOT-based film builder: each camera shot has its own background, characters and clock, joined by transitions.

A single-location film keeps one timeline, which makes changing places hard. Here `Film.turn()` opens a
new shot; all seconds within a shot start at 0. Knows nothing about any particular story.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections.abc import Callable
from pathlib import Path
from types import CellType, FunctionType

from storyforge.toon import solids3d
from storyforge.toon.draw import FPS, FRAME_H, FRAME_W, f, f_, smooth_step
from storyforge.toon.theatre import Performer, voice_loudness

BLACK = "#1E130C"


def _freeze(jaw, shots=None):
    """Freeze a lambda's free variables at their CURRENT values. A scene reuses the names `b`, `q` across shots; without freezing, an earlier
    shot would draw a later shot's characters."""
    if not isinstance(jaw, FunctionType) or not jaw.__closure__:
        return jaw
    shots = {} if shots is None else shots
    if id(jaw) in shots:
        return shots[id(jaw)]
    o = [CellType() for _ in jaw.__closure__]
    fresh = shots[id(jaw)] = FunctionType(jaw.__code__, jaw.__globals__, jaw.__name__, jaw.__defaults__, tuple(o))
    for a, b in zip(jaw.__closure__, o):
        b.cell_contents = _freeze(a.cell_contents, shots)
    return fresh


class CameraShot:
    """One shot. `base_layer(t, grip)` returns the background SVG; `layer_no` is a list of `(i, t) -> SVG` functions drawn back to front (world coordinates)."""

    def __init__(self, film: Film, scene: int, base_layer: Callable, cx: float, cy: float, z: float, enter: str, length: float, center: tuple[float, float]):
        self.film, self.scene, self.base_layer, self.enter, self.transition_length, self.add_panel = film, scene, base_layer, enter, length, center
        self.grip = Performer(x=0.0, cx=float(cx), cy=float(cy), z=float(z), shake=0.0)
        self.grip.springs = {k: (1.5, 1.0) for k in ("cx", "cy", "z")} | {"shake": (5, 1.0)}  # the camera glides, no bounce
        self.layer_no: list[Callable[[int, float], str]] = []
        self.speaker_list: list[Performer] = []
        self.upper_part: list[Callable[[int, float], str]] = []  # layers right at the lens, screen coordinates
        self.dur = 0.0
        self.t0 = 0.0
        self.sound_fx: list[tuple[float, str, float]] = []
        self.lines: list[tuple] = []

    def camera(self, t: float, cx: float, cy: float, z: float, quickness: float | None = None) -> None:
        self.grip.pose(t, cx=float(cx), cy=float(cy), z=float(z))
        if quickness:
            self.grip.springs |= {k: (quickness, 1.0) for k in ("cx", "cy", "z")}

    def shake(self, t: float, vigor: float = 10.0, time_span: float = .25) -> None:
        self.grip.hold_between(t, t + time_span, shake=float(vigor))

    def cue_sound(self, t: float, item_name: str, size: float = 1.0) -> None:
        self.sound_fx.append((t, item_name, size))

    def say(self, shoulder: Performer, item_name: str, line_no: int, t: float) -> float:
        """A character reads sentence `line_no` of the scene; returns the end second. Mouth, character and subtitle all come from one voice file."""
        self.speaker_list.append(shoulder)
        from storyforge.toon.assemble_media import SR, read_wav

        dur, vis, persons, caption, wav = self.film.clip[(self.scene, line_no)]
        if persons != item_name:
            raise ValueError(f"scene {self.scene} sentence {line_no} belongs to {persons!r}, not {item_name!r}: {caption!r}")
        shoulder.speech += [(t + a, t + b, m) for a, b, m in vis]
        shoulder.voice_levels.append((t, voice_loudness(read_wav(wav), SR)))
        self.lines.append((t, t + dur, caption, persons, wav, line_no))
        return t + dur

    def extra_parts(self, *jaw: Callable[[int, float], str]) -> None:
        self.layer_no += [_freeze(h) for h in jaw]

    def draw(self, i: int) -> str:
        t = i / FPS
        c = self.grip.frame(i)
        cx, cy, z = c["cx"] + c["shake"] * math.sin(t * 91), c["cy"] + c["shake"] * math.cos(t * 77), c["z"]
        solids3d.CAMERA_VIEW[:] = [cx, cy, z]
        empty = "".join(h(i, t) for h in self.layer_no)  # draw characters first so the background can read their latest state
        if any(not hasattr(v, "p") for v in self.speaker_list):
            raise ValueError(f"scene {self.scene}: someone speaks but the shot does not draw them")
        s = self.base_layer(t, cx) + empty
        return (f'<g transform="translate({f(FRAME_W / 2 - cx * z)} {f(FRAME_H / 2 - cy * z)}) scale({f_(z)})">{s}</g>' + "".join(h(i, t) for h in self.upper_part))


class Film:
    def __init__(self, clip: dict, timing):
        self.clip, self.n = clip, timing
        self.shots: list[CameraShot] = []
        self.num = 0
        self.scene_music: list[tuple[int, str]] = []

    def turn(self, base_layer: Callable, cx: float = 0, cy: float = -300, z: float = 1.0, enter: str = "cut", length: float = 0.0, center=(FRAME_W / 2, FRAME_H / 2)) -> CameraShot:
        length = length or {"cut": 0.0, "dissolve": .4, "wipe": .34, "wipe_up": .34, "iris": .9}[enter]
        self.shots.append(CameraShot(self, self.num, base_layer, cx, cy, z, enter, length, center))
        return self.shots[-1]

    def arrange(self) -> Film:
        """Lay the shots on the timeline; dissolve/wipe transitions overlap the tail of the previous shot."""
        t, self.scene, previous = 0.0, [], None
        for k, c in enumerate(self.shots):
            if c.dur <= c.transition_length:
                raise ValueError(f"shot {k} (scene {c.scene}) lasts {c.dur:.2f} s, shorter than its transition")
            c.t0 = max(0.0, t - (c.transition_length if k else 0.0))
            c.t0 = round(c.t0 * FPS) / FPS
            if c.scene != previous:
                self.scene.append(c.t0)
                previous = c.scene
            t = c.t0 + c.dur
        self.dur = t
        self.sound_fx = [(c.t0 + a, item_name, size) for c in self.shots for a, item_name, size in c.sound_fx]
        self.lines = sorted((c.t0 + a, c.t0 + b, caption, whose, wav) for c in self.shots for a, b, caption, whose, wav, _ in c.lines)
        for (_, b, caption, *_), (a, *_) in zip(self.lines, self.lines[1:]):
            if a < b - .02:
                raise ValueError(f"two sentences overlap around {caption!r}")
        pot = {(c.scene, x[5]) for c in self.shots for x in c.lines}
        if missing_items := set(self.clip) - pot:
            raise ValueError(f"sentences not staged yet: {sorted(missing_items)}")
        time_marks = [*self.scene, t]
        self.music = [(time_marks[a - 1], time_marks[b - 1] - time_marks[a - 1], k) for (a, k), (b, _) in zip(self.scene_music, [*self.scene_music[1:], (len(time_marks), "")])]
        return self

    def frame(self, i: int) -> str:
        t = i / FPS
        active = [c for c in self.shots if c.t0 <= t + 1e-6 < c.t0 + c.dur]
        if not active:
            active = [self.shots[-1]]
        out = ""
        for k, c in enumerate(active):
            v = c.draw(min(round((t - c.t0) * FPS), round(c.dur * FPS)))
            if k == 0 or not c.transition_length:  # hard cut: drop the previous shot if frame rounding made it spill over
                out = v
                continue
            u = (t - c.t0) / c.transition_length
            e = smooth_step(u)
            if c.enter == "dissolve":
                out += f'<g opacity="{f_(e)}">{v}</g>'
            elif c.enter in ("wipe", "wipe_up"):
                dx, dy = (FRAME_W, 0) if c.enter == "wipe" else (0, FRAME_H)
                smear = 60 * math.sin(math.pi * u)
                blur_filter = f'<filter id="blur" x="-5%" y="-5%" width="110%" height="110%"><feGaussianBlur stdDeviation="{f(smear if dx else 0)} {f(smear if dy else 0)}"/></filter>'
                out = blur_filter + f'<g filter="url(#blur)"><g transform="translate({f(-dx * e)} {f(-dy * e)})">{out}</g><g transform="translate({f(dx * (1 - e))} {f(dy * (1 - e))})">{v}</g></g>'
            elif c.enter == "iris":  # iris out of the previous shot, then iris into the next
                R = 1150 * (smooth_step(1 - u / .45) if u < .5 else smooth_step((u - .55) / .45))
                x, y = c.add_panel if u < .5 else (FRAME_W / 2, FRAME_H / 2)
                out = (out if u < .5 else v) + f'<path fill-rule="evenodd" fill="{BLACK}" d="M0 0H{FRAME_W}V{FRAME_H}H0ZM{f(x - R)} {f(y)}a{f(R)} {f(R)} 0 1 0 {f(2 * R)} 0a{f(R)} {f(R)} 0 1 0 {f(-2 * R)} 0Z"/>'
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {FRAME_W} {FRAME_H}" width="{FRAME_W}" height="{FRAME_H}" style="display:block">{out}</svg>'

    def select_frames(self, picked: set[int]) -> list[tuple[int, str]]:
        """Selected frames. Springs must run sequentially, so earlier frames of the same shot are still computed; other shots are skipped."""
        out = []
        handle = set()
        for i in picked:
            for c in self.shots:
                if c.t0 <= i / FPS + 1e-6 < c.t0 + c.dur:
                    handle |= set(range(round(c.t0 * FPS), i + 1))
        for i in sorted(handle):
            s = self.frame(i)
            if i in picked:
                out.append((i, s))
        return out


def load_voices(script, out: Path, lang: str = "vi", voice_notes=None) -> dict:
    """(scene, sentence) → (seconds, lip-sync shapes, speaker, text, wav). Voices the dialogue, then runs Rhubarb, with caching."""
    from storyforge.animate.lipsync import find_rhubarb, intervals, run_rhubarb
    from storyforge.core.config import load_voice
    from storyforge.produce.casting import cast_story
    from storyforge.produce.voice import synthesize_sentences

    vc = load_voice()
    (out / "work").mkdir(parents=True, exist_ok=True)
    cast = cast_story(script, lang, vc, out / "work/cast.json")
    ds = synthesize_sentences(script.sentence_units(lang), lang, vc, out / "work/voice", cast, voice_notes)
    rb = find_rhubarb(None)
    if rb is None:
        raise SystemExit("Rhubarb missing (RHUBARB_BIN in .env) — without it mouths do not match the lines")
    clip = {}
    for c in ds:
        vp = c.path.with_suffix(".mouth.json")
        key_id = [c.text, c.duration_s]
        shots = json.loads(vp.read_text()) if vp.exists() else {}
        if shots.get("lock") != key_id:
            shots = {"lock": key_id, "items": intervals(run_rhubarb(rb, c.path), c.duration_s)}
            vp.write_text(json.dumps(shots, ensure_ascii=False))
        clip[(c.scene_idx, c.sent_idx)] = (c.duration_s, [tuple(x) for x in shots["items"]], c.speaker, c.text, c.path)
    return clip


def parse_ranges(s: str, n: int) -> set[int]:
    """`10,40-90/5` → set of frames."""
    out: set[int] = set()
    for m in filter(None, s.split(",")):
        a, b, k = re.fullmatch(r"(\d+)(?:-(\d+))?(?:/(\d+))?", m.strip()).groups()
        out |= set(range(int(a), min(int(b or a), n - 1) + 1, int(k or 1)))
    return out


def build_characters(ds: list[tuple[int, str]]) -> int:
    """Build the 3D images these frames actually use (frames computed only to run the springs are skipped)."""
    handle = {m for _, s in ds for m in re.findall(r"/([0-9a-f]{20})(?:-t)?\.png", s)}
    solids3d.PENDING_IMAGES = {k: g for k, g in solids3d.PENDING_IMAGES.items() if k in handle}
    return solids3d.construct()


def run_through(script_file: Path, out: Path, create_film: Callable[[dict, object], Film], static_svg: Callable[[], str] = str, summary_text: str = "") -> int:
    """Shared command line: G0 → voice → draw → G1 → assemble."""
    ap = argparse.ArgumentParser(description=summary_text)
    ap.add_argument("--frames", default="", help="draw only these frames for inspection (numbers; a-b/n is a range), no assembly")
    ap.add_argument("--skip-g1", action="store_true", help="preview only, must NOT be published")
    ap.add_argument("--sound-only", action="store_true", help="keep rendered frames, redo only audio, G1 and assembly")
    ap.add_argument("--reference", action="store_true", help="collect film crew material from rendered frames (direct/crew.py), no drawing")
    a = ap.parse_args()
    from storyforge.comply import gate_script
    from storyforge.core.config import load_tale
    from storyforge.direct.genre import require
    from storyforge.direct.studio import parse_voice
    from storyforge.ingest.script_parser import load_script
    from storyforge.toon import assemble_media, page_frames

    script = load_script(script_file)
    tale = load_tale(script.slug)
    tale_genre = require(script, tale)
    if not (a.frames or a.reference):
        g0 = gate_script.run(script, tale, ["vi"], gate_script.build_deps())
        if not g0.passed:
            print(f"G0 {g0.verdict}: {[r for v in g0.history for s in v for r in s.reasons]}", file=sys.stderr)
            return 3 if g0.verdict == "human_queue" else 2
        print("G0 passed")
    voice_sheet = script_file.parent / "storyboards" / f"{script_file.stem}-voice.json"
    voice_notes = parse_voice(json.loads(voice_sheet.read_text(encoding="utf-8")), script) if voice_sheet.exists() else None
    film = create_film(load_voices(script, out, voice_notes=voice_notes), tale_genre.acting).arrange()
    n = round(film.dur * FPS)
    print(f"{film.dur:.1f} s, {n} frames, {len(film.shots)} shots; scenes start at frames {[round(c * FPS) for c in film.scene]}")
    if a.reference:
        from storyforge.toon import reference_material
        angle = script_file.parents[1] / "out/studio" / script_file.stem
        nc = angle / "notes.txt"
        print(reference_material.work_on(film, script, out, angle / "reference", nc.read_text(encoding="utf-8").strip() if nc.exists() else "", film_file=max(out.glob("*.mp4"), key=lambda p: p.stat().st_mtime, default=None)), "material files")
        return 0
    solids3d.STORE_DIR = out / "work/characters"
    if a.frames:
        ds = film.select_frames(picked := parse_ranges(a.frames, n))
        print(build_characters(ds), "new character images")
        print(page_frames.capture_frames(ds, out / "work/inspect", static_svg(), 7 if len(picked) > 100 else 5), "preview frames")
        return 0
    if not a.sound_only:
        for p in (out / "work/frames").glob("*.jpg"):
            p.unlink()
        ds = [(i, film.frame(i)) for i in range(n)]
        print(build_characters(ds), "new character images")
        page_frames.capture_frames(ds, out / "work/frames", static_svg(), 7)
    return assemble_media.finish_film(film, script, n, out, skip_g1=a.skip_g1)
