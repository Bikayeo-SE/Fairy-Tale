"""Genre, screenwriter, director and the `show` visual description going through G0 (D-071, D-072)."""

import json

import pytest

from storyforge.comply import gate_script
from storyforge.comply.screenings import ScreeningLog
from storyforge.core.config import CONFIG_DIR, ROOT, ConfigError, load_tale
from storyforge.direct import genre, studio
from storyforge.ingest.script_parser import Script, load_script

FILE = ROOT / "tests/regression/cases/con-quy-va-bac-nong-dan-clean.json"

DIRECTION_SHEET = ROOT / "examples/storyboards/con-quy-va-bac-nong-dan.json"


@pytest.fixture
def script():
    return load_script(FILE)


@pytest.fixture
def tale(script):
    return load_tale(script.slug)


def _with_changes(script: Script, **kw) -> Script:
    return Script.model_validate({**script.model_dump(), **kw})


@pytest.mark.parametrize(("slug", "expected_genre"), [
    ("con-quy-va-bac-nong-dan", "slapstick_pantomime"),
    ("tam-cam", "lyrical_fairytale"),
    ("co-be-quang-khan-do", "suspense_adventure"),
])
def test_genre_is_chosen_from_tale_traits(slug, expected_genre):
    assert genre.choose(load_tale(slug))[0].key == expected_genre


def test_every_tale_gets_a_genre():
    for p in (CONFIG_DIR / "tales").glob("*.yaml"):
        assert genre.choose(load_tale(p.stem))[0].score > 0, p.stem


def test_sample_script_passes_genre_check(script, tale):
    assert [p for p in genre.check(script, tale) if p.level == "error"] == []


def test_genre_errors_are_caught(script, tale):
    d = script.model_dump()
    d["device"] = ""
    d["scenes"][0]["beat"] = "button"
    d["scenes"][1]["lines"][0]["vi"] = "một hai ba bốn năm " * 4
    wrong = {p.where for p in genre.check(Script.model_validate(d), tale) if p.level == "error"}
    assert {"device", "beats", "scene 2"} <= wrong
    with pytest.raises(ConfigError):
        genre.require(Script.model_validate(d), tale)


def test_genre_unsuited_to_tale_is_reported(script, tale):
    assert any(p.where == "genre" for p in genre.check(_with_changes(script, genre="lyrical_fairytale"), tale))


def test_repeated_device_and_genre_give_a_warning(script, tale):
    warnings_found = {p.where for p in genre.check(script, tale, [script, script]) if p.level == "warn"}
    assert warnings_found == {"genre", "device"}


def test_show_is_included_in_screened_text(script):
    for s in script.scenes:
        assert f"[picture] {s.show}" in s.text("vi")


class CannedLLM:
    def __init__(self, data):
        self.data = data

    def generate_json(self, prompt, schema, temperature):
        self.prompt = prompt
        return self.data, "fake"


def _dialogue_reply(script):
    return {"voices": "", "scenes": [{"idx": s.idx, "why": "", "lines": [ln.model_dump() for ln in s.lines]} for s in script.scenes]}


def _visuals_reply(script):
    return {"vision": "", "scenes": [
        {"idx": s.idx, "show": s.show + " Bác phủi tay.", "camera": "", "pace": "", "added": [], "reactions": []} for s in script.scenes
    ]}


def test_writer_only_edits_lines(script, tale):
    d = _dialogue_reply(script)
    d["scenes"][0]["lines"][0]["vi"] = "Ai gõ vậy?"
    llm = CannedLLM(d)
    fresh, voice_sheet = studio.write(script, tale, llm)
    assert fresh.scenes[0].lines[0].vi == "Ai gõ vậy?" and voice_sheet["model"] == "fake"
    assert [s.show for s in fresh.scenes] == [s.show for s in script.scenes]
    assert studio.DATA_START in llm.prompt and "DATA" in llm.prompt  # law 4


def test_director_only_edits_visuals(script, tale):
    fresh, _ = studio.direct(script, tale, CannedLLM(_visuals_reply(script)))
    assert all(s.show.endswith("Bác phủi tay.") for s in fresh.scenes)
    assert [s.lines for s in fresh.scenes] == [s.lines for s in script.scenes]


@pytest.mark.parametrize("shoulder", ["write", "direct"])
def test_missing_scene_is_rejected(script, tale, shoulder):
    d = _dialogue_reply(script) if shoulder == "write" else _visuals_reply(script)
    d["scenes"].pop()
    with pytest.raises(Exception, match="need all of"):
        getattr(studio, shoulder)(script, tale, CannedLLM(d))


@pytest.mark.skipif(not DIRECTION_SHEET.exists(), reason="the film only exists on the producer's machine (D-081)")
def test_direction_sheet_does_not_drift_from_script():
    voice_sheet = json.loads(DIRECTION_SHEET.read_text(encoding="utf-8"))
    kb = load_script(ROOT / "examples" / DIRECTION_SHEET.name)
    assert [s["show"] for s in voice_sheet["scenes"]] == [s.show for s in kb.scenes]


def test_visuals_with_banned_words_are_blocked_by_g0_and_wait_for_a_human(script, tale, tmp_path):
    """Gentle words but not gentle pictures: must be blocked, and the machine does not rewrite the visuals itself."""
    from test_gate_script import RS, make_llm

    from storyforge.core.config import load_comply

    d = script.model_dump()
    d["scenes"][2]["show"] += " Quỷ cầm dao đâm."
    cfg = load_comply().model_copy(update={"human_queue_dir": tmp_path / "place"})
    deps = gate_script.GateDeps([], make_llm(), ScreeningLog(tmp_path / "log"), cfg, RS)
    result = gate_script.run(Script.model_validate(d), tale, ["vi"], deps)
    assert not result.passed and result.human_queue_path and result.attempts <= 1
    assert any(r.scene_idx == 3 and r.code == "lexicon_hard" for r in result.history[0][0].reasons)


def test_music_does_not_hang_in_the_last_milliseconds():
    import numpy as np

    from storyforge.toon import audio_track

    for kind, dur in (("opening", 8.3), ("nod", 2.1), ("big", 11.3), ("big2", 12.6), ("pull", 5.0), ("hum", 4.6)):
        x = audio_track.music_cue(kind, dur)
        assert -.05 < dur - len(x) / audio_track.SR < .8 and np.isfinite(x).all() and np.abs(x).max() > .01
