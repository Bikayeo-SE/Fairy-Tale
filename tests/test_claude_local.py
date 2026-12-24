"""Claude judging through the queue, the `say` voice, and the cartoon acting layer (D-069)."""

import json

import pytest

from storyforge.comply.claude_llm import ClaudeLLM, check_schema
from storyforge.comply.models import ProviderError
from storyforge.core.config import LLMCfg, load_voice
from storyforge.produce import voice
from storyforge.stage import acting

SCHEMA = {
    "type": "object",
    "properties": {"score": {"type": "integer"}, "note": {"type": "string", "nullable": True}},
    "required": ["score", "note"],
}


@pytest.fixture
def llm(tmp_path, monkeypatch):
    monkeypatch.setattr("storyforge.comply.claude_llm.shutil.which", lambda _: None)
    cfg = LLMCfg.model_validate(
        {"model": "claude-x", "backend": "claude", "queue_dir": tmp_path / "queue", "timeout_s": 5}
    )
    return ClaudeLLM(cfg)


def _pending_request(llm):
    return next(llm.queue_dir.glob("*/request.json"))


def test_missing_answer_blocks_and_records_the_question(llm):
    with pytest.raises(ProviderError):
        llm.generate_json("question", SCHEMA, 0.0)
    assert json.loads(_pending_request(llm).read_text(encoding="utf-8"))["prompt"] == "question"


def test_valid_answer_is_returned_with_the_real_model(llm):
    with pytest.raises(ProviderError):
        llm.generate_json("question", SCHEMA, 0.0)
    _pending_request(llm).with_name("answer.json").write_text(json.dumps({"model": "claude-y", "data": {"score": 1, "note": None}}))
    assert llm.generate_json("question", SCHEMA, 0.0) == ({"score": 1, "note": None}, "claude-y")
    with pytest.raises(ProviderError):  # change one character → the old answer must not be reused
        llm.generate_json("question!", SCHEMA, 0.0)


@pytest.mark.parametrize("content_body", ["broken", "[]", '{"data": {"score": 1, "note": null}}', '{"model": "m", "data": {"score": "1", "note": ""}}'])
def test_broken_answer_blocks(llm, content_body):
    with pytest.raises(ProviderError):
        llm.generate_json("question", SCHEMA, 0.0)
    _pending_request(llm).with_name("answer.json").write_text(content_body, encoding="utf-8")
    with pytest.raises(ProviderError):
        llm.generate_json("question", SCHEMA, 0.0)


def test_changed_image_must_be_scored_again(llm, tmp_path):
    picture = tmp_path / "a.png"
    picture.write_bytes(b"1")
    k1 = llm._request_key("question", SCHEMA, (picture,))
    picture.write_bytes(b"2")
    assert llm._request_key("question", SCHEMA, (picture,)) != k1


def test_schema_does_not_accept_bool_as_number():
    with pytest.raises(ValueError):
        check_schema({"score": True, "note": None}, SCHEMA)


def test_every_voice_in_pool_has_a_pitch():
    cfg = load_voice()
    item_name = {p.name.rsplit("-", 1)[-1] for lang in ("vi", "en") for p in cfg.pool(lang)}
    item_name |= {cfg.voice(lang).name.rsplit("-", 1)[-1] for lang in ("vi", "en")}
    assert item_name <= set(cfg.say.pitch)


def test_voice_cache_distinguishes_providers():
    assert "provider" not in voice.clip_meta("a", "b", 1.0, 24000)  # old Chirp clips must not be mistaken for a match


def _perform_with_defaults(**kw):
    default_kwargs = {
        "frame_count": 96, "fps": 24, "char": "co-be", "char_height_m": 1.0, "own_lines": [], "other_lines": [], "mouth_part": [], "walk_to": [],
        "surprise_times": [], "seated": False,
    }
    return acting.perform(**(default_kwargs | kw))


def test_acting_gives_one_sample_per_frame_within_bounds():
    d = _perform_with_defaults(own_lines=[(1.0, 2.5, "scared")])
    assert len(d) == 96
    assert all(0.75 <= x[0] <= 1.25 and x[1] >= 0 for x in d)


def test_anticipation_comes_before_the_spring():
    height = [x[0] for x in _perform_with_defaults(own_lines=[(1.0, 2.5, "scared")])]
    trough, vertex = height.index(min(height)), height.index(max(height))
    assert trough < vertex <= trough + 4  # crouch down, then spring up within ~3 frames


def test_walking_has_no_squash_and_stays_on_floor():
    d = _perform_with_defaults(walk_to=[(0.5, 2.0, 1)], own_lines=[(1.0, 1.8, "angry")])
    assert all(x[0] == 1 and x[1] == 0 for i, x in enumerate(d) if 0.5 <= i / 24 <= 2.0)


def test_sitting_does_not_bounce():
    assert all(x[1] == 0 for x in _perform_with_defaults(seated=True, own_lines=[(1.0, 2.0, "happy")]))
