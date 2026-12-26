"""Material for the film crew (D-076): contact sheets of every shot, motion strips, pacing and sound tables, taken from rendered frames."""

from __future__ import annotations

import shutil
from pathlib import Path

from PIL import Image, ImageDraw

from storyforge.toon.draw import FPS


def _contact_sheet(frame: list[tuple[str, Path]], column: int, w: int, out: Path) -> None:
    if not frame:  # a film of twelve scenes or fewer has no second sheet
        return
    h = w * 9 // 16
    im = Image.new("RGB", (column * w, -(-len(frame) // column) * (h + 24)), "white")
    for n, (caption, p) in enumerate(frame):
        x, y = n % column * w, n // column * (h + 24)
        with Image.open(p) as a:
            im.paste(a.convert("RGB").resize((w, h)), (x, y + 24))
        ImageDraw.Draw(im).text((x + 6, y + 2), caption, fill="black", font_size=18)
    im.save(out)


def work_on(film, script, out: Path, goal: Path, extra_note: str = "", frame_at=None, film_file: Path | None = None) -> int:
    """Write `all-*`, `editor-*`, `animator-*`, `sound-*` into `goal`. A preview frame newer than the film frame wins.
    `frame_at`: film-wide frame number → image file, for films that do not keep frames in `work/frame`.
    `film_file`: the assembled film, whose sound track goes to the crew's listener."""
    def frame_2d(i: int) -> Path:
        found = [p for d in ("frames", "inspect") if (p := out / "work" / d / f"{i:05d}.jpg").exists()]
        if not found:
            raise SystemExit(f"frame {i} not rendered yet — run the film before collecting material")
        return max(found, key=lambda p: p.stat().st_mtime)

    frame_at = frame_at or frame_2d
    shutil.rmtree(goal, ignore_errors=True)
    goal.mkdir(parents=True)
    smile = round(film.dur * FPS) - 1
    shots = [(k + 1, c, min(smile, round((c.t0 + c.dur * .55) * FPS))) for k, c in enumerate(film.shots)]
    for n in range(0, len(shots), 28):
        _contact_sheet([(f"shot {k} | scene {c.scene} | {c.t0:.1f}s", frame_at(i)) for k, c, i in shots[n:n + 28]], 4, 480, goal / f"all-boards-{n // 28 + 1}.png")
    # Two frames per scene once the camera has settled, large, for the designer and cinematographer to inspect
    large = [(f"scene {s.idx}", frame_at(next(i for _, c, i in shots if c.scene == s.idx))) for s in script.scenes]
    _contact_sheet(large[:12], 3, 640, goal / "camera-large-1.png")
    _contact_sheet(large[12:], 3, 640, goal / "camera-large-2.png")
    shutil.copy(goal / "camera-large-1.png", goal / "designer-large-1.png")
    # Motion strip: 8 frames 3 apart, from the longest shot of eight evenly spread scenes
    length = []
    for s in script.scenes[::max(1, len(script.scenes) // 8)][:8]:
        c = max((c for _, c, _ in shots if c.scene == s.idx), key=lambda c: c.dur)
        d = round((c.t0 + c.dur * .4) * FPS)
        length += [(f"scene {s.idx} | frame {i}", frame_at(i)) for i in range(d, d + 24, 3)]
    _contact_sheet(length, 8, 240, goal / "animator-motion-strip.png")

    if film_file and film_file.exists():
        from storyforge.direct.ear import extract
        extract(film_file, goal / "ear-film.mp3")
    scene = {s.idx: s for s in script.scenes}
    pot = "\n".join(f"scene {c.scene}, {c.t0 + a:.1f}–{c.t0 + b:.1f}s · {whose}: {caption}" for _, c, _ in shots for a, b, caption, whose, *_ in c.lines)
    (goal / "all-film.txt").write_text(
        f"The film is {film.dur:.0f} seconds long, {len(shots)} camera shots, {len(scene)} scenes. Picture sheet: one frame per shot, the caption gives the shot number, scene number and start second. "
        f"These are still pictures, the sound cannot be heard.\n{extra_note}\n\nDIALOGUE BY SECOND:\n{pot}\n", encoding="utf-8")
    table = "\n".join(f"shot {k} · scene {c.scene} ({scene[c.scene].beat}) · {c.dur:.1f}s · enter via {c.enter} · line {sum(b - a for a, b, *_ in c.lines):.1f}s" for k, c, _ in shots)
    for v in ("editor", "director"):
        (goal / f"{v}-timing.txt").write_text("Timing table:\n" + table + "\n", encoding="utf-8")
    sound_fx = "\n".join(f"{t:.1f}s {item_name} (loudness {loudness})" for t, item_name, loudness in sorted(film.sound_fx))
    music = "\n".join(f"{t:.1f}s, {d:.1f}s long: {item_name}" for t, d, item_name in film.music)
    (goal / "sound-fx.txt").write_text(f"Sound effects and music are currently synthesized by formula, not recorded for real.\nMUSIC:\n{music}\n\nSOUND EFFECTS:\n{sound_fx}\n", encoding="utf-8")
    return len(list(goal.iterdir()))
