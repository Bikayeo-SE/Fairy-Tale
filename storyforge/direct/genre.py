"""Animation genres: choose by the tale's traits, check that a script does things the genre's way (D-071).

    python -m storyforge.direct.genre choose <tale_slug>
    python -m storyforge.direct.genre check <script.json>

This is a CREATIVE layer and replaces no screening gate: a script that passes here still has to go through G0 from the start.
"""

from __future__ import annotations

import sys
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pydantic import Field

from storyforge.core import vocab
from storyforge.core.config import (
    CONFIG_DIR,
    ROOT,
    ConfigError,
    StrictModel,
    TaleConfig,
    _parse,
    _read_yaml,
    load_tale,
)
from storyforge.ingest.script_parser import Script, load_script


class Acting(StrictModel):
    anticipation_s: float = Field(ge=0)
    hold_s: float = Field(ge=0)
    reaction_s: float = Field(ge=0)
    squash: float = Field(ge=0, le=0.5)


class Genre(StrictModel):
    name: str
    fits: dict[str, int]
    avoid: dict[str, int] = Field(default_factory=dict)
    idea: str
    beats: list[str]
    device_required: bool
    max_narrator_share: float = Field(ge=0, le=1)
    max_words_per_line: int = Field(gt=0)
    min_silent_scenes: int = Field(ge=0)
    shot_s: tuple[float, float]
    acting: Acting
    camera: str
    sound: str
    do: list[str]
    dont: list[str]


class Freshness(StrictModel):
    window: int = Field(gt=0)
    max_same_genre: int = Field(gt=0)
    stale_openings: list[str]


class GenresConfig(StrictModel):
    version: int
    traits: dict[str, str]
    freshness: Freshness
    genres: dict[str, Genre]

    def get(self, key: str) -> Genre:
        if key not in self.genres:
            raise ConfigError(f"genre {key!r} is not in genres.yaml — available: {sorted(self.genres)}")
        return self.genres[key]


@lru_cache
def load_genres(path: Path = CONFIG_DIR / "genres.yaml") -> GenresConfig:
    cfg: GenresConfig = _parse(GenresConfig, _read_yaml(path), path)
    for k, g in cfg.genres.items():
        if unknown := (set(g.fits) | set(g.avoid)) - set(cfg.traits):
            raise ConfigError(f"genres.yaml {k}: unknown traits {sorted(unknown)}")
    return cfg


@dataclass(frozen=True)
class Choice:
    key: str
    score: int
    why: tuple[str, ...]


def choose(tale: TaleConfig, cfg: GenresConfig | None = None) -> list[Choice]:
    """Rank genres by `traits`, best fit first. Ties follow the order in genres.yaml."""
    cfg = cfg or load_genres()
    if not tale.traits:
        raise ConfigError(f"tales/{tale.slug}.yaml declares no `traits` — nothing to choose a genre by")
    if unknown := set(tale.traits) - set(cfg.traits):
        raise ConfigError(f"tales/{tale.slug}.yaml: unknown traits {sorted(unknown)}")
    out = [
        Choice(
            k, sum(g.fits.get(t, 0) - g.avoid.get(t, 0) for t in tale.traits),
            tuple(f"{'+' if t in g.fits else '-'}{t}" for t in tale.traits if t in g.fits or t in g.avoid),
        )
        for k, g in cfg.genres.items()
    ]
    return sorted(out, key=lambda c: -c.score)


@dataclass(frozen=True)
class Problem:
    level: str  # error: breaks the genre's way · warn: worth a second look
    where: str
    what: str


def check(script: Script, tale: TaleConfig, recent: list[Script] = (), cfg: GenresConfig | None = None) -> list[Problem]:
    cfg = cfg or load_genres()
    if not script.genre:
        return [Problem("error", "script", "`genre` not declared")]
    g = cfg.get(script.genre)
    out: list[Problem] = []

    def lines(place: str, message_text: str, severity: str = "error") -> None:
        out.append(Problem(severity, place, message_text))

    if tale.traits:
        lineup = choose(tale, cfg)
        point_val = next(c.score for c in lineup if c.key == script.genre)
        if point_val <= 0 or point_val < lineup[0].score / 2:
            lines("genre", f"{script.genre} scores only {point_val} for this tale; the best fit is {lineup[0].key} ({lineup[0].score})")

    timing = [s.beat for s in script.scenes]
    if None in timing:
        lines("beats", f"scenes {[s.idx for s in script.scenes if s.beat is None]} declare no `beat`")
    else:
        compact = [b for i, b in enumerate(timing) if i == 0 or b != timing[i - 1]]  # one beat may span several consecutive scenes
        swatch = [b for i, b in enumerate(g.beats) if i == 0 or b != g.beats[i - 1]]
        if compact != swatch:
            lines("beats", f"sequence {compact} differs from the genre structure {swatch}")

    if g.device_required and not (script.device or "").strip():
        lines("device", "this genre needs its own visual device (`device`)")

    spoken = [(s.idx, ln) for s in script.scenes for ln in s.effective_lines]
    word_counts = Counter()
    for idx, ln in spoken:
        n = len(ln.vi.split())
        word_counts["narration" if ln.speaker == vocab.NARRATOR else "dialogue"] += n
        if n > g.max_words_per_line:
            lines(f"scene {idx}", f"line has {n} words, max {g.max_words_per_line}: {ln.vi[:40]!r}")
    sum_total = sum(word_counts.values())
    if sum_total and word_counts["narration"] / sum_total > g.max_narrator_share + 1e-9:
        lines("narrator", f"the narrator speaks {word_counts['narration'] / sum_total:.0%}, max {g.max_narrator_share:.0%}")
    silent = sum(not s.effective_lines for s in script.scenes)
    if silent < g.min_silent_scenes:
        lines("silent", f"{silent} silent scenes, need at least {g.min_silent_scenes}")

    # ---- against ruts
    fr = cfg.freshness
    if spoken and any(spoken[0][1].vi.lower().startswith(m) for m in fr.stale_openings):
        lines("opening", f"opens with a stale line: {spoken[0][1].vi[:30]!r}", "warn")
    recent_films = list(recent)[-fr.window:]
    if sum(r.genre == script.genre for r in recent_films) >= fr.max_same_genre:
        lines("genre", f"{script.genre} already used {fr.max_same_genre} times in the last {len(recent_films)} scripts", "warn")
    if script.device and any((r.device or "").strip().lower() == script.device.strip().lower() for r in recent_films):
        lines("device", "visual device repeats a recent script", "warn")
    return out


def require(script: Script, tale: TaleConfig, recent: list[Script] = ()) -> Genre:
    """Raise ConfigError on errors; return the genre so the film builder can take its acting timing."""
    if problems := [p for p in check(script, tale, recent) if p.level == "error"]:
        raise ConfigError("script does not follow its genre:\n" + "\n".join(f"  - {p.where}: {p.what}" for p in problems))
    return load_genres().get(script.genre)


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in ("choose", "check"):
        print(__doc__)
        return 2
    try:
        if argv[0] == "choose":
            for c in choose(load_tale(argv[1])):
                print(f"{c.score:3d}  {c.key:22s} {load_genres().get(c.key).name:26s} {' '.join(c.why)}")
            return 0
        path = Path(argv[1])
        script = load_script(path)
        other_paths = sorted((p for p in (ROOT / "examples").glob("*.json") if p.resolve() != path.resolve()), key=lambda p: p.stat().st_mtime)
        ds = check(script, load_tale(script.slug), [load_script(p) for p in other_paths])
    except ConfigError as e:
        print(e, file=sys.stderr)
        return 2
    for p in ds:
        print(f"{p.level:5s} {p.where}: {p.what}")
    print("passed" if not any(p.level == "error" for p in ds) else "NOT PASSED")
    return int(any(p.level == "error" for p in ds))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
