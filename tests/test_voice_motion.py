"""OpenAI voice reading turn by turn (D-073) and the living-motion layer of the 2D film. No network calls."""

import math

import numpy as np
import pytest

from storyforge.core.config import load_voice
from storyforge.ingest.script_parser import SentenceUnit
from storyforge.produce import voice
from storyforge.toon.theatre import FPS, Performer, voice_loudness


def _speech_wave(*chunk_spans, sr=16000):
    """(seconds, voiced) → waveform."""
    return np.concatenate([(0.5 * np.sin(2 * np.pi * 200 * np.arange(int(d * sr)) / sr)) * wrist for d, wrist in chunk_spans])


def test_cuts_at_pause_between_sentences_not_at_comma():
    x = _speech_wave((.4, 1), (.3, 0), (.8, 1), (.1, 0), (1.0, 1))
    rests = voice._find_pauses(x, 16000)
    assert len(rests) == 2
    a, b = voice._split_sentences(["Khoan.", "Nãy giờ, toàn là lá hả?"], rests, 0.0, len(x) / 16000)
    assert a[1] == pytest.approx(.4, abs=.03) and b[0] == pytest.approx(.7, abs=.03)


def test_too_few_pauses_makes_no_arbitrary_cut():
    assert voice._split_sentences(["Ừ.", "Vậy nha."], [], 0.0, 1.0) is None


def test_speaking_pace_rejects_drawling_and_swallowed_words():
    assert voice._pace_ok("Nó nói, chia ta nửa ruộng", 2.0)
    assert not voice._pace_ok("Cấm đổi nha!", 6.4)
    assert not voice._pace_ok("Phần dưới của bác nha cháu", .2)


def test_reads_by_turn_and_caches_by_whole_turn(tmp_path, monkeypatch):
    calls = []

    def fake_call(texts, lang, ov, guidance, cfg, limiter, paths, intensity):
        calls.append((tuple(texts), ov.voice))
        for p in paths:
            p.write_bytes(b"x")

    monkeypatch.setattr(voice, "_openai_line", fake_call)
    monkeypatch.setattr(voice, "probe_duration", lambda p: 1.0)
    cfg = load_voice()
    cfg = type(cfg).model_validate(cfg.model_dump() | {"provider": "openai_tts"})  # the roles of the older films
    u = [[SentenceUnit("Khoan.", "quy", 0, "sad"), SentenceUnit("Toàn lá hả?", "quy", 0, "sad"), SentenceUnit("Cháu chọn mà.", "bac", 1, "neutral")]]
    ds = voice.synthesize_sentences(u, "vi", cfg, tmp_path, {})
    assert [(c.scene_idx, c.sent_idx, c.speaker) for c in ds] == [(1, 0, "quy"), (1, 1, "quy"), (1, 2, "bac")]
    assert sorted(calls) == [(("Cháu chọn mà.",), "onyx"), (("Khoan.", "Toàn lá hả?"), "cedar")]
    voice.synthesize_sentences(u, "vi", cfg, tmp_path, {})
    assert len(calls) == 2
    u[0][1] = SentenceUnit("Toàn rễ hả?", "quy", 0, "sad")
    voice.synthesize_sentences(u, "vi", cfg, tmp_path, {})
    assert calls[2:] == [(("Khoan.", "Toàn rễ hả?"), "cedar")]


def _make_actor(**k):
    return Performer(**{"x": 0.0, "heading": 1, "lean": 0.0, "headtilt": 0.0, "squash": 1.0, "arm": (60.0, 0.0), "arm2": (-16.0, 104.0), **k})


def test_arm_swings_along_an_arc_and_still_pose_breathes():
    v = _make_actor()
    v.pose(.5, arm=(0.0, 60.0))
    ds = [v.frame(i) for i in range(FPS * 3)]
    r = [math.hypot(*p["arm"]) for p in ds[12:24]]
    assert min(r) > 50  # moving in a straight line, the arm would shrink to ~42 midway
    assert math.dist(ds[-1]["arm"], (0, 60)) < 10
    stillness = [p["squash"] for p in ds[FPS * 2:]]
    assert .005 < max(stillness) - min(stillness) < .06


def test_hat_of_other_actor_gets_no_added_tilt():
    v = _make_actor(hat=0.0)
    v.pose(.3, lean=30.0)
    assert all(abs(v.frame(i)["hat"]) < 1e-6 for i in range(30))


def test_loudness_is_per_frame():
    sr = 24000
    d = voice_loudness(_speech_wave((.5, 1), (.5, 0), sr=sr), sr)
    assert abs(len(d) - FPS) <= 1 and d[3] > .9 and d[-2] == 0
