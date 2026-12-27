"""ElevenLabs as a voice provider (D-087). No network calls."""

import httpx
import pytest

from storyforge.core.config import load_voice
from storyforge.produce import voice
from storyforge.produce.voice import OpenAIVoice

V = OpenAIVoice(voice="id_x", style="old man")


def _cfg():
    c = load_voice()
    return type(c).model_validate(c.model_dump() | {"provider": "elevenlabs_tts"})


def test_only_the_approved_line_is_sent_and_gemini_listens_back(monkeypatch):
    app_settings = type("S", (), {"gemini_api_key": "g", "elevenlabs_api_key": "e", "require": lambda self, *a: None})()
    monkeypatch.setattr(voice, "load_settings", lambda: app_settings)
    calls = []

    def g(url, **kw):
        calls.append((url, kw))
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Phải đó."}]}}]}) if "google" in url else httpx.Response(200, content=b"RIFF")

    cfg = _cfg()
    read, transcribe = voice._elevenlabs_api(cfg, V, voice.openai_instructions(cfg, "bac", "happy", V, "smile"), "vi", g)
    assert read("Phải đó!") == b"RIFF" and transcribe(b"RIFF") == "Phải đó."
    url, kw = calls[0]
    assert url.endswith("/id_x") and kw["headers"] == {"xi-api-key": "e"}
    assert kw["json"] == {"text": "Phải đó!", "model_id": "eleven_v4", "language_code": "vi"}
    assert "google" in calls[1][0] and calls[1][1]["headers"] == {"x-goog-api-key": "g"}


@pytest.mark.parametrize("a,b", [("mới cày khoẻ", "mới cày khỏe"), ("Tui mua gỗ", "Tôi mua gỗ"), ("gỗ quý", "gỗ qúy")])
def test_one_word_spelled_two_ways(a, b):
    assert voice._fit_pair(a, b) == 1


def test_a_different_tone_is_a_different_word():
    assert voice._fit_pair("đẽo", "đeo") == 0 and voice._fit_pair("tui", "túi") == 0


def test_a_take_heard_as_a_rude_word_loses():
    banned = _cfg().elevenlabs.reject_heard
    assert voice._heard_rude_word("Đẽo liền!", "đéo liền", banned)
    assert not voice._heard_rude_word("Đẽo liền!", "đeo liền", banned)
