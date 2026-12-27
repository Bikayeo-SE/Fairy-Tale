"""Gemini as a voice provider (D-083). No network calls."""

import base64
import json

import httpx
import pytest

from storyforge.core.config import load_voice
from storyforge.ingest.script_parser import SentenceUnit
from storyforge.produce import voice
from storyforge.produce.voice import OpenAIVoice, VoiceDirection


def _cfg():
    c = load_voice()
    return type(c).model_validate(c.model_dump() | {"provider": "gemini_tts"})


V = OpenAIVoice(voice="voice_x", style="old woman")


def _connect(monkeypatch, reply):
    monkeypatch.setattr(voice, "load_settings", lambda: type("S", (), {"gemini_api_key": "k", "require": lambda self, *a: None})())
    calls = []

    def g(url, **kw):
        calls.append((url, kw))
        return httpx.Response(200, json=reply)

    return calls, voice._gemini_api(_cfg(), V, "sly", "vi", g)


def test_reading_sends_the_line_verbatim_and_the_style_apart(monkeypatch):
    calls, (read, _) = _connect(monkeypatch, {"steps": [{"content": [{"type": "audio", "data": base64.b64encode(b"RIFF").decode()}]}]})
    assert read("Được cái bóng.") == b"RIFF"
    b = calls[0][1]["json"]
    line = b["input"][0]["content"][0]
    assert line["text"] == "Được cái bóng." and line["annotations"][0]["style"] == "sly"
    assert b["generation_config"]["speech_config"] == [{"voice": "voice_x"}]


def test_each_role_may_use_its_own_model(monkeypatch):
    monkeypatch.setattr(voice, "load_settings", lambda: type("S", (), {"gemini_api_key": "k", "require": lambda self, *a: None})())
    calls = []

    def g(url, **kw):
        calls.append(kw["json"]["model"])
        return httpx.Response(200, json={"steps": [{"content": [{"type": "audio", "data": "UklGRg=="}]}]})

    for v in (V, V.model_copy(update={"model": "gemini-lite"})):
        voice._gemini_api(_cfg(), v, "", "vi", g)[0]("Ủa?")
    assert calls == [_cfg().gemini.model, "gemini-lite"]


def test_no_audio_is_an_error(monkeypatch):
    _, (read, _) = _connect(monkeypatch, {"steps": []})
    with pytest.raises(voice.VoiceError):
        read("Ủa?")


def test_the_transcriber_is_not_told_the_line(monkeypatch):
    calls, (_, transcribe) = _connect(monkeypatch, {"candidates": [{"content": {"parts": [{"text": "Được cái bóng."}]}}]})
    assert transcribe(b"RIFF") == "Được cái bóng."
    assert "bóng" not in json.dumps(calls[0][1]["json"], ensure_ascii=False)


@pytest.mark.parametrize("code,body,again", [(429, "limit: 10 requests per day", False), (429, "per minute", True), (503, "", True), (400, "", False)])
def test_a_spent_daily_quota_is_not_retried(code, body, again):
    r = httpx.Response(code, text=body, request=httpx.Request("POST", "http://x"))
    assert voice._should_retry(httpx.HTTPStatusError("e", request=r.request, response=r)) is again


def test_the_film_voice_sheet_picks_the_provider(tmp_path, monkeypatch):
    calls = []

    def fake(texts, lang, ov, guidance, cfg, limiter, paths, intensity):
        calls.append((cfg.provider, ov.voice, guidance))
        for p in paths:
            p.write_bytes(b"x")

    monkeypatch.setattr(voice, "_openai_line", fake)
    monkeypatch.setattr(voice, "probe_duration", lambda p: 1.0)
    u = [[SentenceUnit("Được cái bóng.", "but", 0, "happy")]]
    d = VoiceDirection({"but": V}, {(1, 0): ("witty", 0.0)}, provider="gemini_tts")
    voice.synthesize_sentences(u, "vi", load_voice(), tmp_path, {}, d)
    assert calls == [("gemini_tts", "voice_x", "witty")]  # the voice's own description is not repeated in the style
    assert json.loads((tmp_path / "01-00.json").read_text())["provider"] == "gemini_tts"


def test_the_reading_cap_is_counted_per_model(monkeypatch):
    waits = []
    monkeypatch.setattr(voice, "_READING", {})
    monkeypatch.setattr(voice.LocalRateLimiter, "wait", lambda self: waits.append(self.interval))
    voice._wait_reading("a", 9)
    voice._wait_reading("a", 9)
    voice._wait_reading("b", 9)
    voice._wait_reading("c", None)  # no cap configured: nothing to wait for
    assert len(waits) == 3 and set(voice._READING) == {"a", "b"}
    assert _cfg().gemini.readings_per_minute <= 10


def test_gemini_is_the_default_and_english_gets_an_english_voice():
    c = load_voice()
    assert c.provider == "gemini_tts"  # OpenAI's reading model shuts down on 2027-01-06 (D-089)
    assert voice.openai_voice(c, "anyone", "vi").voice.startswith("vi-vn-")
    assert voice.openai_voice(c, "anyone", "en").voice.startswith("en-us-")
