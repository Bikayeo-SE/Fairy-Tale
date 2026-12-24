"""Background music with a source: a person fills in the manifest, rotated over the last N videos (D-027).

- `assets/music/manifest.json` lists file, source, licence, mood. No manifest or
  an empty list → return None and the pipeline uses the stub sine as before.
- `pick_track` is deterministic in `story_id`: re-rendering the same story gives the same track.
- Looping/trimming to the exact length already exists in `assemble` (`-stream_loop -1` + `atrim`); here we only choose.
- The file name is written into `render_log.music`; `advise.rules.rule_music_streak` reads that field.
"""

from __future__ import annotations

import json
import zlib
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from storyforge.core.config import ConfigError


class _TrackEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str
    source: str  # URL of the download page — to trace back when a platform asks
    license: str  # licence name, e.g. "Pixabay Content License"
    mood: str
    title: str | None = None
    attribution: str | None = None  # if the licence requires attribution, put the attribution line here


class _Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tracks: list[_TrackEntry]


@dataclass(frozen=True)
class Track:
    file: str
    path: Path
    mood: str
    source: str
    license: str
    attribution: str | None = None


def load_manifest(manifest_path: Path, *, moods: list[str]) -> list[Track]:
    """Read the manifest; no file → []. Missing music file, missing licence, unknown mood → ConfigError."""
    if not manifest_path.exists():
        return []
    try:
        data = _Manifest.model_validate(json.loads(manifest_path.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, ValidationError) as e:
        raise ConfigError(f"{manifest_path}: wrong structure — {e}") from None
    out: list[Track] = []
    for t in data.tracks:
        p = manifest_path.parent / t.file
        if not p.is_file():
            raise ConfigError(f"{manifest_path}: music file {t.file} not found")
        if not t.license.strip():
            raise ConfigError(f"{manifest_path}: {t.file} is missing a license (docs/06-COPYRIGHT.md)")
        if t.mood not in moods:
            raise ConfigError(f"{manifest_path}: {t.file} mood {t.mood!r} is not in music.yaml moods {moods}")
        out.append(Track(t.file, p, t.mood, t.source, t.license, t.attribution))
    return sorted(out, key=lambda x: x.file)


def _stable_choice(story_id: str, items: list[Track]) -> Track:
    return items[zlib.crc32(story_id.encode("utf-8")) % len(items)]


def pick_track(
    story_id: str,
    recent_tracks: list[str | None],
    *,
    tracks: list[Track],
    moods: list[str],
    avoid_recent: int,
) -> Track | None:
    """`recent_tracks` newest first (render_log.music). Priority: mood in the order of `moods`
    and not used in the last `avoid_recent` videos → any unused mood → the least recently used track
    in a matching mood → the least recently used of all."""
    if not tracks:
        return None
    recent = [r for r in recent_tracks[:avoid_recent] if r]
    groups = [[t for t in tracks if t.mood == m] for m in moods] + [list(tracks)]
    for g in groups:
        unused = [t for t in g if t.file not in recent]
        if unused:
            return _stable_choice(story_id, unused)
    # all used recently → the track whose use is farthest back (largest index in recent)
    for g in groups:
        if g:
            return max(g, key=lambda t: (recent.index(t.file) if t.file in recent else len(recent), t.file))
    return None


def recent_tracks_from_work(work_root: Path, limit: int) -> list[str]:
    """Track names of the latest renders, newest first, read from out/work/*/*/*/render_log.json.
    No DB needed — enough for rotation when running render_one by hand."""
    logs = sorted(work_root.glob("*/*/*/render_log.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    out: list[str] = []
    for p in logs[:limit]:
        try:
            m = json.loads(p.read_text(encoding="utf-8")).get("music")
        except (OSError, json.JSONDecodeError):
            continue
        if m:
            out.append(m)
    return out


def render_log_label(music_path: Path, work_dir: Path) -> str:
    """Value written into render_log.music: 'stub' if it is a sine generated in work_dir, otherwise the file name."""
    if music_path.name == "music.wav" and music_path.parent == work_dir:
        return "stub"
    return music_path.name
