"""The director directs the voices, and the multi-shot builder (D-074). No network calls."""

import wave
from types import SimpleNamespace

import pytest

from storyforge.comply.models import ProviderError
from storyforge.core.config import ROOT, load_tale, load_voice
from storyforge.direct import studio
from storyforge.ingest.script_parser import SentenceUnit, load_script
from storyforge.produce import voice
from storyforge.toon.film import Film
from storyforge.toon.theatre import FPS, Performer

FILE = ROOT / "tests/regression/cases/con-quy-va-bac-nong-dan-clean.json"


@pytest.fixture
def script():
    return load_script(FILE)


@pytest.fixture
def voice_sheet(script):
    shoulder = {"quy": ("cedar", 1, "none"), "bac": ("ballad", -1, "elder")}
    return {
        "vision": "v",
        "cast": [{"speaker": k, "role": "r", "voice": v, "pitch": p, "tempo": 1.05, "effect": e, "style": "s", "lively": True} for k, (v, p, e) in shoulder.items()],
        "lines": [{"scene": s.idx, "line": i, "read": f"read line {s.idx}.{i} cheekily", "strength": .5, "sec": 1.0} for s in script.scenes for i, _ in enumerate(s.effective_lines)],
    }


def test_voice_director_prompt_teaches_choice_by_role_and_age(script):
    tale = load_tale(script.slug)
    p = studio.voice_prompt(script, tale, studio.load_genres().get(script.genre), "bac verse: 60 years old")
    for handle in ("Villains", "Older people", "no screaming", "bac verse: 60 years old", "[scene 2 line 0 · quy"):
        assert handle in p
    assert studio.DATA_START in p and "data" in p.lower()


def test_sample_sheet_covers_every_line_and_two_roles_differ_in_voice(script, voice_sheet):
    d = studio.parse_voice(voice_sheet, script)
    assert d.cast["quy"].voice != d.cast["bac"].voice and d.cast["bac"].effect == "elder"
    assert d.cast["quy"].effect == "none" and all(v.lively and v.pitch >= -1 for v in d.cast.values())  # sly and playful rather than warm and deep (D-079)
    assert set(d.secs) == set(d.reads)


def test_old_sheet_without_lively_still_parses(script, voice_sheet):
    shot = {**voice_sheet, "cast": [{k: v for k, v in c.items() if k != "lively"} for c in voice_sheet["cast"]], "lines": [{k: v for k, v in x.items() if k != "sec"} for x in voice_sheet["lines"]]}
    d = studio.parse_voice(shot, script)
    assert not any(v.lively for v in d.cast.values()) and d.secs == {}


def test_missing_line_or_role_is_an_error(script, voice_sheet):
    with pytest.raises(ProviderError):
        studio.parse_voice({**voice_sheet, "lines": voice_sheet["lines"][1:]}, script)
    with pytest.raises(ProviderError):
        studio.parse_voice({**voice_sheet, "cast": voice_sheet["cast"][:1]}, script)


def test_reads_as_directed_and_strength_change_triggers_reread(tmp_path, monkeypatch, script, voice_sheet):
    calls = []

    def fake_call(texts, lang, ov, guidance, cfg, limiter, paths, intensity, sec=None):
        calls.append((ov.voice, intensity, guidance))
        for p in paths:
            p.write_bytes(b"x")

    monkeypatch.setattr(voice, "_openai_line", fake_call)
    monkeypatch.setattr(voice, "probe_duration", lambda p: 1.0)
    d = studio.parse_voice(voice_sheet, script)
    u = [[], [SentenceUnit("Câu thử giọng.", "bac", 1, "neutral")]]
    voice.synthesize_sentences(u, "vi", load_voice(), tmp_path, {}, d)
    voice.synthesize_sentences(u, "vi", load_voice(), tmp_path, {}, d)
    assert len(calls) == 1 and calls[0][0] == d.cast["bac"].voice and d.reads[(2, 1)][0][:20] in calls[0][2]
    d.reads[(2, 1)] = (d.reads[(2, 1)][0], .1)
    voice.synthesize_sentences(u, "vi", load_voice(), tmp_path, {}, d)
    assert [x[1] for x in calls][-1] == .1


def test_sound_processing_fades_with_strength():
    v = SimpleNamespace(pitch=-3, tempo=.9, effect="monster")
    assert "asplit" in voice.voice_filter(v, .9) and "asplit" not in voice.voice_filter(v, 0)
    assert "vibrato" in voice.voice_filter(SimpleNamespace(pitch=0, tempo=1, effect="elder"), .6)


def _make_film(clip=None):
    p = Film(clip or {}, None)
    p.num = 1
    return p


def test_layer_keeps_actors_of_its_own_shot():
    p = _make_film()
    base_layer = lambda t, cx: ""
    for item_name in ("one", "two"):
        q = item_name
        c = p.turn(base_layer)
        c.extra_parts(lambda i, t: f"<{q}/>")  # noqa: B023 — this is exactly what is being checked
        c.dur = 1.0
    p.arrange()
    assert "<one/>" in p.frame(2) and "<two/>" not in p.frame(2)
    assert "<two/>" in p.frame(FPS + 2)


def test_hard_cut_does_not_divide_by_zero_on_fractional_frames():
    p = _make_film()
    for d in (1.33, .97, 1.01):
        p.turn(lambda t, cx: "").dur = d
    p.arrange()
    for i in range(round(p.dur * FPS)):
        p.frame(i)


def test_missing_dialogue_line_is_an_error():
    p = _make_film({(1, 0): (1.0, [], "quy", "Ủa?", None)})
    p.turn(lambda t, cx: "").dur = 1.0
    with pytest.raises(ValueError, match="not staged yet"):
        p.arrange()


def test_dialogue_without_drawing_the_speaker_is_an_error(tmp_path):
    w = tmp_path / "a.wav"
    with wave.open(str(w), "wb") as h:
        h.setparams((1, 2, 24000, 0, "NONE", ""))
        h.writeframes(b"\x00\x10" * 12000)
    p = _make_film({(1, 0): (.5, [(0.0, .5, "A")], "quy", "Ủa?", w)})
    c = p.turn(lambda t, cx: "")
    c.say(Performer(x=0.0, heading=1, ngh=0.0, gaze=(0.0, 0.0), extra_mouth_open=0.0), "quy", 0, .1)
    c.dur = 1.0
    p.arrange()
    with pytest.raises(ValueError, match="does not draw them"):
        p.frame(0)


def test_pitch_swing_separates_flat_and_lively_voices():
    import numpy as np

    t = np.arange(32000) / 16000
    flat_tone = np.sin(2 * np.pi * 150 * t)
    lively_tone = np.sin(2 * np.pi * np.cumsum(150 * 2 ** (.5 * np.sin(2 * np.pi * t))) / 16000)
    assert voice._pitch_swing(flat_tone, 16000) < .05 and .7 < voice._pitch_swing(lively_tone, 16000) < 1.1
    assert voice._pitch_swing(np.zeros(16000) + 1e-9, 16000) == 0.0


def _answer(sheet, **names):
    return {k: v for k, v in sheet.items() if k not in ("model", "provider")} | {"cast": [{**c, "voice": names.get(c["speaker"], c["voice"])} for c in sheet["cast"]]}


def test_director_picks_from_the_active_provider_and_the_sheet_says_which(script, voice_sheet):
    seen = {}

    class Director:
        def generate_json(self, prompt, schema, temperature):
            seen.update(prompt=prompt, voices=schema["properties"]["cast"]["items"]["properties"]["voice"]["enum"])
            return _answer(voice_sheet, quy="vi-vn-tutor-4", bac="vi-vn-tutor-2"), "claude-test"

    sheet = studio.voice(script, load_tale(script.slug), Director())
    assert sheet["provider"] == "gemini_tts" and studio.parse_voice(sheet, script).provider == "gemini_tts"
    assert seen["voices"] == sorted(studio.VOICE_CATALOG["gemini_tts"]) and "cedar" not in seen["prompt"]


def test_director_refuses_a_provider_without_a_catalogue(script, voice_sheet, monkeypatch):
    c = load_voice()
    monkeypatch.setattr(studio, "load_voice", lambda: type(c).model_validate(c.model_dump() | {"provider": "elevenlabs_tts"}))
    with pytest.raises(ProviderError, match="by hand"):
        studio.voice(script, load_tale(script.slug), None)


def test_sheet_from_before_the_switch_keeps_its_openai_voices(script, voice_sheet):
    old = {k: v for k, v in voice_sheet.items() if k != "provider"}
    assert studio.parse_voice(old, script).provider == "openai_tts"
    mixed = {**old, "cast": [{**c, "voice": "voice_abc"} for c in old["cast"]]}
    assert studio.parse_voice(mixed, script).provider is None
