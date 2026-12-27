"""Count what a recording will cost against the provider's cap BEFORE the first reading (D-088).

"Đẽo cày giữa đường" stopped with 20 of 28 lines unread: Gemini allows 100 readings a day per model, each line may take six, and nobody had
multiplied. Now a run that cannot give every line one take is refused at once, and a tight one gets fewer takes per line instead of
leaving the last lines silent.

The ledger only knows readings made through this project on this machine; anything else spent on the same key is invisible to it.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

from storyforge.core.config import ROOT, ReadingCap

LEDGER = ROOT / "out/voice-readings.json"
_LOCK = threading.Lock()
log = logging.getLogger(__name__)


class QuotaError(RuntimeError):
    pass


def _key(name: str, cap: ReadingCap, now: datetime | None = None) -> str:
    day = (now or datetime.now(ZoneInfo(cap.zone))).astimezone(ZoneInfo(cap.zone))
    return f"{name} {day:%Y-%m-%d}" if cap.per == "day" else f"{name} {day:%Y-%m}"


def _load() -> dict[str, int]:
    return json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else {}


def spent(name: str, cap: ReadingCap) -> int:
    return _load().get(_key(name, cap), 0)


def record(name: str, cap: ReadingCap | None, text: str, exhausted: bool = False) -> None:
    """One reading was served. `exhausted`: the provider itself says the period is used up, whatever the ledger thinks."""
    if cap is None:
        return
    with _LOCK:
        d, k = _load(), _key(name, cap)
        d[k] = max(cap.limit, d.get(k, 0)) if exhausted else d.get(k, 0) + cap.cost(text)
        LEDGER.parent.mkdir(parents=True, exist_ok=True)
        tmp = LEDGER.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        tmp.replace(LEDGER)


def plan(name: str, cap: ReadingCap | None, turns: list[str], takes: int) -> int:
    """Takes per turn that fit in what is left, at most `takes`. Raises when not even one take each would fit."""
    if cap is None or not turns:
        return takes
    left, once = cap.limit - spent(name, cap), sum(cap.cost(t) for t in turns)
    if once > left:
        raise QuotaError(f"{name}: {len(turns)} turns to read need at least {once} {cap.unit}, {max(0, left)} of {cap.limit} left this {cap.per}. "
                         "Nothing was read. Wait for the next period, choose another model or provider, or raise the cap in config/voice.yaml if the plan allows more")
    fit = min(takes, left // once)
    log.info("tts quota %s: %d turns, %d %s for one take each, %d left this %s → up to %d takes", name, len(turns), once, cap.unit, left, cap.per, fit)
    if fit < takes:
        log.warning("tts quota %s: only %d of %d takes per turn fit in what is left this %s", name, fit, takes, cap.per)
    return fit
