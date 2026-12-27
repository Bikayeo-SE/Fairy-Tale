"""Run the image moderation filter on a few frames EARLY, long before gate G1 (D-088).

In "Đẽo cày giữa đường" the filter first saw the pictures when all 23 shots were final, and a repaired arm that looked like an aimed gun was
found only after the film had been assembled again. This is an early warning, never a pass: G1 still judges the finished film on its own.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from storyforge.comply.providers import OpenAIModeration
from storyforge.core.config import load_comply


@dataclass(frozen=True)
class Seen:
    file: str
    flagged: bool
    top: str      # the category that scored highest
    score: float

    def __str__(self) -> str:
        return f"{Path(self.file).name}: {'FLAGGED' if self.flagged else 'ok'} {self.top} {self.score:.2f}"


def look(paths: list[Path], moderator=None) -> list[Seen]:
    """Score every picture. A failed call raises: not looked at is not the same as clean. Empty when the filter is switched off in comply.yaml, as in G1."""
    if moderator is None:
        cfg = load_comply().providers["openai_moderation"]
        if not cfg.enabled:
            return []
        moderator = OpenAIModeration(cfg)
    out = []
    for p in paths:
        r = moderator.classify_image(p)
        top = max(r.categories, key=r.categories.get, default="?")
        out.append(Seen(str(p), r.flagged, top, round(r.categories.get(top, 0.0), 3)))
    return out


def cleared(store: Path, stamp: str, paths: list[Path], despite: str = "", looker=look) -> tuple[bool, str]:
    """(may this shot be rendered in full, what to tell the maker). Remembered per version of the shot, so unchanged code is not asked about twice.

    A flag stops the expensive render, not the film: whoever has looked at the frames may go on with `despite`, and G1 will judge them again anyway."""
    old = json.loads(store.read_text(encoding="utf-8")) if store.exists() else {}
    now = old if old.get("stamp") == stamp else {
        "stamp": stamp, "frames": [asdict(x) for x in looker(paths)], "despite": "",
        "before": max((x["score"] for x in old.get("frames", [])), default=None)}
    now["despite"] = despite.strip() or now["despite"]
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps(now, ensure_ascii=False, indent=1), encoding="utf-8")
    seen = [Seen(**x) for x in now["frames"]]
    was = "" if now["before"] is None else f" (worst before this change: {now['before']:.2f})"
    text = f"early filter{was}: " + ("; ".join(map(str, seen)) or "switched off")
    if not any(x.flagged for x in seen):
        return True, text
    if now["despite"]:
        return True, f"{text}\ngoing on despite the flag: {now['despite']}"
    return False, f"{text}\nLook at the flagged frames: a pose that reads as a weapon or a blow must be redrawn. If the picture is innocent, go on with --despite \"<why>\"."
