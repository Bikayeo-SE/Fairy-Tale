"""Readings are counted against the provider's cap before a recording starts (D-088). No network calls."""

from datetime import UTC, datetime

import httpx
import pytest

from storyforge.core.config import ReadingCap, load_voice
from storyforge.ingest.script_parser import SentenceUnit
from storyforge.produce import quota, voice

DAY = ReadingCap(limit=100, zone="America/Los_Angeles")


@pytest.fixture(autouse=True)
def ledger(tmp_path, monkeypatch):
    monkeypatch.setattr(quota, "LEDGER", tmp_path / "ledger.json")


def _gemini():
    c = load_voice()
    return type(c).model_validate(c.model_dump() | {"provider": "gemini_tts"})


def test_takes_shrink_so_that_every_line_gets_a_voice():
    assert quota.plan("g", None, ["a"] * 500, 6) == 6
    assert quota.plan("g", DAY, ["a"] * 10, 6) == 6
    assert quota.plan("g", DAY, ["a"] * 28, 6) == 3  # the film that ran dry: 28 lines, six takes, 100 readings
    for _ in range(80):
        quota.record("g", DAY, "a")
    assert quota.plan("other model", DAY, ["a"] * 28, 6) == 3
    with pytest.raises(quota.QuotaError, match="at least 28 readings, 20 of 100 left"):
        quota.plan("g", DAY, ["a"] * 28, 6)


def test_characters_per_month():
    cap = ReadingCap(limit=1000, unit="characters", per="month")
    quota.record("e", cap, "x" * 400)
    assert quota.plan("e", cap, ["y" * 100, "z" * 100], 5) == 3


def test_the_provider_saying_stop_beats_the_ledger():
    quota.record("g", DAY, "a", exhausted=True)
    with pytest.raises(quota.QuotaError, match="0 of 100"):
        quota.plan("g", DAY, ["a"], 6)


def test_the_day_starts_where_the_provider_is():
    assert quota._key("g", DAY, datetime(2026, 12, 26, 7, 59, tzinfo=UTC)) == "g 2026-12-25"
    assert quota._key("g", DAY, datetime(2026, 12, 26, 8, 0, tzinfo=UTC)) == "g 2026-12-26"


def test_a_recording_that_cannot_finish_does_not_start(tmp_path, monkeypatch):
    calls = []

    def fake(texts, lang, ov, guidance, cfg, limiter, paths, *a, **k):
        calls.append(cfg.directed.takes)
        for p in paths:
            p.write_bytes(b"x")

    monkeypatch.setattr(voice, "_openai_line", fake)
    monkeypatch.setattr(voice, "probe_duration", lambda p: 1.0)
    cfg = _gemini()
    name = f"gemini_tts/{cfg.gemini.model}"
    units = [[SentenceUnit(f"Câu {i}.", "narrator", i, "neutral") for i in range(30)]]
    for _ in range(30):
        quota.record(name, cfg.gemini.cap, "a")
    voice.synthesize_sentences(units, "vi", cfg, tmp_path / "a", {})
    assert calls == [2] * 30
    voice.synthesize_sentences(units, "vi", cfg, tmp_path / "a", {})
    assert len(calls) == 30  # recorded lines cost nothing
    for _ in range(50):
        quota.record(name, cfg.gemini.cap, "a")
    with pytest.raises(voice.VoiceError, match="Nothing was read"):
        voice.synthesize_sentences(units, "vi", cfg, tmp_path / "b", {})
    assert len(calls) == 30


def test_a_refused_reading_marks_the_day_as_spent(tmp_path, monkeypatch):
    """Readings made elsewhere on the same key are invisible to the ledger until the provider says stop."""
    monkeypatch.setattr(voice, "load_settings", lambda: type("S", (), {"gemini_api_key": "k", "require": lambda self, *a: None})())
    monkeypatch.setattr(httpx, "post", lambda url, **kw: httpx.Response(429, text="limit: 100 requests per day", request=httpx.Request("POST", url)))
    cfg = _gemini()
    with pytest.raises(voice.VoiceError):
        voice.synthesize_sentences([[SentenceUnit("Khoan!", "narrator", 0, "neutral")]], "vi", cfg, tmp_path, {})
    assert quota.spent(f"gemini_tts/{cfg.gemini.model}", cfg.gemini.cap) == 100
