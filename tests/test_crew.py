"""Three-stage film crew: right order, work handed back, no dropped tasks, no gate skipping, no self-approval, and a story strangers can retell."""

import copy
import itertools
import json
import os
from pathlib import Path

import pytest
from PIL import Image

from storyforge.comply import frame_filter
from storyforge.comply.models import ProviderError
from storyforge.core.config import ConfigError, load_tale
from storyforge.direct import crew as C
from storyforge.direct import ear
from storyforge.ingest.script_parser import load_script
from storyforge.toon import animatic

P = Path("tests/regression/cases/con-quy-va-bac-nong-dan-clean.json")
SVG = '<circle cx="160" cy="90" r="30" fill="none" stroke="#000"/>'
SAMPLE_ANSWER = {
    "first_look": "I laughed.", "deliverable": [{"scene": 1, "item": "a", "detail": "b"}],
    "options": [{"name": "A", "idea": "x", "gain": "", "risk": ""}, {"name": "B", "idea": "y", "gain": "", "risk": ""}],
    "pick": {"name": "A", "why": "because"}, "surprise": "the hat", "notes": [], "replies": [], "send_back": [], "unsure": "", "lesson": "remember",
}
TASK = {"id": "v1", "owner": "modeler", "title": "t", "brief": "b", "scenes": [1], "covers": [], "after": [], "effort": "small", "phase": "build", "human": False}
QD = {"ids": [], "verdict": "do", "what": "big hand", "why": "", "owner": "modeler", "touches": ["image"], "order": 1}


TALE = load_tale("con-quy-va-bac-nong-dan")
RETELLING = {"retell": [{"what": p.what, "why": p.because, "sure": "clear"} for p in TALE.spine], "about": "sharing the harvest", "lost": [], "questions": []}


def matching(**changes):
    return {"points": [{"id": p.id, "status": changes.get(p.id.replace("-", "_"), "got"), "quote": p.what, "note": "the reason is unclear"} for p in TALE.spine], "fix": "say why"}


def spoken_links(script):
    """Links whose quotes are really spoken, whatever the script holds now."""
    out = []
    for a, b in itertools.pairwise(script.scenes):
        lines = [ln.vi for ln in (*a.effective_lines, *b.effective_lines)]
        out.append({"scene": b.idx, "because": "so", "by": "dialogue" if lines else "image", "quote": lines[-1] if lines else ""})
    return out


def heard_lines(room, **changes):
    """Every line understood as written; `changes` maps a word to what it is taken for."""
    rows = [ln.vi for x in room.script().scenes for ln in x.effective_lines]
    out = []
    for i, w in enumerate(rows):
        taken = " ".join(changes.get(q, q) for q in w.split())
        out.append({"n": i, "text": taken, "also": "", "clear": True, "why": "same sound" if taken != w else ""})
    return {"lines": out}


class FakeCrew:
    """Fake replies: `rieng[turn]` is a list of parts that differ from the sample answer, one taken per call."""

    def __init__(self, room, **specifics):
        self.room, self.specifics, self.calls, self.prompts = room, {k.replace("_", "-"): v for k, v in specifics.items()}, [], {}

    def generate_json(self, prompt, schema, temperature, images=()):
        s, _ = self.room.next()
        self.calls.append(s.id)
        self.prompts[s.id] = prompt
        stash = self.specifics.get(s.id, [])
        extra_parts = stash.pop(0) if stash else {}
        if s.do == "hear":
            return heard_lines(self.room, **extra_parts), "m"
        if s.do == "recheck":
            return {"seen": "the hand is big now", "fixed": True, "broke": []} | extra_parts, "m"
        if s.do == "retell":
            return copy.deepcopy(RETELLING) | extra_parts, "m"
        if s.do == "match":
            return matching() | extra_parts, "m"
        if s.do == "decide":
            d = {"vision": "v", "decisions": [QD], "conflicts": [], "for_producer": []}
            d |= {"reopen": [], "ship": True, "decisions": []} if "ship" in schema["properties"] else {}
            return d | extra_parts, "m"
        d = copy.deepcopy(SAMPLE_ANSWER)
        p = schema["properties"]
        d |= {k: [] for k in ("rewrite", "edits", "flags", "reopen", "cast") if k in p}
        if s.role == "writer":
            failing = any(r["scene"] > len(self.room.script().scenes) for r in extra_parts.get("rewrite", []))  # a broken answer: the crew must refuse it, not the fake
            sc = self.room.script() if failing else C.apply_script(self.room.script(), extra_parts.get("rewrite", []), extra_parts.get("cast", []))
            d |= {"guide": {"kind": "character", "who": "quy", "how": "the devil tells it"}, "links": spoken_links(sc)}
        if s.id == "story":
            d |= {"cover": [{"id": q.id, "scenes": [1], "how": "said aloud", "clear": True} for q in TALE.spine], "changes": []}
        if s.role == "audience":
            d |= copy.deepcopy(RETELLING)
        if "board" in p:
            d["board"] = [{"id": f"c{x.idx}", "scene": x.idx, "sec": 3.0, "size": "full", "enter": "cut", "action": "walk", "lines": list(range(len(x.effective_lines))), "sketch": SVG}
                          for x in self.room.base.scenes]
        if s.do == "plan":
            d |= {"tasks": [TASK | {"id": "v0", "phase": "look"}, TASK | {"covers": list(self.room.work_ids())}], "skipped": []}
        if s.do == "check":
            d["verify"] = [{"id": k, "status": "pass", "seen": "shot 1"} for k in self.room.work_ids() if k.startswith("D")]
        return d | extra_parts, "m"


@pytest.fixture
def room(tmp_path):
    c = C.load_crew().model_copy(update={"self_signed": []})  # most tests walk through the producer's approvals
    return C.Room(c, "film", load_script(P), tmp_path, tmp_path / "out")


FILM_LINES = "scene 1, 1.0–2.0s · quy: Đất đó của ta.\nscene 2, 5.0–7.0s · bac: Dạ, vậy con đứng bên này?\n"


def heard_result(**changes):
    cast = json.loads(P.read_text(encoding="utf-8"))["characters"]
    return {"share": 1.0, "heard": [], "recheck": [], "voices": [{"who": k, "temper": "sharp", "sounds": "deep", "sex": cast[k]["gender"], "age": cast[k]["age"]} for k in ("quy", "bac")], "problems": []} | changes


def run_through(room, team, g0=lambda *_: (True, ""), approving=True, listen=lambda *_: (heard_result(), "ear"), look=lambda ps: []):
    """Run until it has to stop and wait for a person; return the message. The story and look approvals are waved through unless `duyet` is off."""
    tale = load_tale(room.base.slug)
    while True:
        try:
            while C.step(room, tale, team, {}, g0=g0, g1=lambda _: (True, ""), draw=lambda *_: "draft", listen=listen, look=look):
                pass
        except C.Stop as e:
            s = room.next()[0].id
            if approving and s in ("plot", "look"):
                C.approve(room, s, True, "Bi", "fine")
            elif approving and s == "looks":
                C.done(room, "v0", picture(room))
            else:
                return str(e)
        else:
            return "done"


def picture(room, name="evidence"):
    """A repaired job must be shown as a picture."""
    room.dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 8)).save(p := room.dir / f"{name}.png")
    return p


def do_work(room, tid="v1"):
    C.done(room, tid, picture(room))
    d = room.dir / "reference"
    d.mkdir(exist_ok=True)
    (d / "all-film.txt").write_text("new film\n" + FILM_LINES)
    (d / "ear-film.mp3").write_bytes(b"")
    fresh = max(p.stat().st_mtime for p in (room.dir / "turns").glob("*")) + 5
    for p in d.iterdir():
        os.utime(p, (fresh, fresh))


PREP_STEPS = ["writer", "lines", "story", "director", "stranger", "story-2", "art", "designer", "costume", "background", "storyboard", "camera", "voice", "editor", "audience", "story-3", "director-2"]
RETOLD_AGAIN = ["stranger", "story-2"]


def test_three_stages_run_in_order_and_stop_at_two_approvals(room):
    team = FakeCrew(room)
    assert "PRODUCER" in run_through(room, team)
    assert team.calls == PREP_STEPS
    assert [x["step"] for x in room.log()].index("g0") < [x["step"] for x in room.log()].index("designer")
    C.approve(room, "draft", True, "Bi")
    assert "v1" in run_through(room, team)
    do_work(room)
    assert "publish" in run_through(room, team)
    assert team.calls[len(PREP_STEPS):] == ["coordinator", "continuity", "art-2", "continuity-2", "qc", "audience-2", "story-4", "director-3", "release"]
    C.approve(room, "publish", True, "Bi")
    assert run_through(room, team) == "done"
    assert "Bi" in C.report(room)


def test_independent_role_does_not_see_crew_opinions(room):
    team = FakeCrew(room, designer=[{"surprise": "MOON-SHAPED-SCAR"}])
    run_through(room, team)
    assert "MOON-SHAPED-SCAR" in team.prompts["editor"]
    assert "MOON-SHAPED-SCAR" in team.prompts["director-2"]
    assert "MOON-SHAPED-SCAR" not in team.prompts["audience"]


def test_work_is_sent_back_only_once(room):
    send_back_reply = {"send_back": [{"to": "designer", "reason": "missing arm"}]}
    team = FakeCrew(room, camera=[send_back_reply, send_back_reply])
    run_through(room, team)
    i = team.calls.index("camera")
    assert team.calls[i:i + 4] == ["camera", "designer", "camera", "voice"]
    assert "missing arm" in team.prompts["designer"]


def test_director_recalling_writer_reruns_g0_and_draft(room):
    q = QD | {"owner": "writer", "what": "change scene 1", "touches": ["show"]}
    team = FakeCrew(room, director_2=[{"decisions": [q]}], writer=[{}, {"rewrite": [{"scene": 1, "show": "The mountain yawns.", "lines": [], "why": ""}]}])
    run_through(room, team)
    steps = [x["step"] for x in room.log()]
    assert team.calls == [*PREP_STEPS, "writer", *RETOLD_AGAIN]
    assert steps[steps.index("director-2"):] == ["director-2", "writer", "stranger", "story-2", "g0", "sketch", "animatic"]
    assert room.script().scenes[0].show == "The mountain yawns."
    assert room.base.scenes[0].show != "The mountain yawns."


def test_removing_lines_makes_storyboard_fix_the_board(room):
    scene = next(s for s in room.base.scenes if len(s.effective_lines) > 1)
    closed = [ln.model_dump(include={"speaker", "vi", "en", "emotion"}) for ln in scene.effective_lines][:-1]
    q = QD | {"owner": "writer", "touches": ["dialogue"]}
    edit = {"op": "set", "after": "", "why": "", "id": f"c{scene.idx}", "scene": 0, "sec": 0, "size": "", "enter": "", "action": "", "lines": list(range(len(closed))), "sketch": ""}
    team = FakeCrew(room, director_2=[{"decisions": [q]}], writer=[{}, {"rewrite": [{"scene": scene.idx, "show": "", "lines": closed, "why": ""}]}], storyboard=[{}, {"edits": [edit]}])
    run_through(room, team)
    assert team.calls[-5:] == ["writer", "lines", *RETOLD_AGAIN, "storyboard"]
    assert C.check_board(room.board(), room.script()) == []


def test_a_board_repair_turn_does_not_count_as_answering_the_director(room):
    scene = next(s for s in room.base.scenes if len(s.effective_lines) > 1)
    closed = [ln.model_dump(include={"speaker", "vi", "en", "emotion"}) for ln in scene.effective_lines][:-1]
    ds = [QD | {"owner": "writer", "touches": ["dialogue"]}, QD | {"owner": "storyboard", "what": "move the girl away from the water"}]
    edit = {"op": "set", "after": "", "why": "", "id": f"c{scene.idx}", "scene": 0, "sec": 0, "size": "", "enter": "", "action": "", "lines": list(range(len(closed))), "sketch": ""}
    team = FakeCrew(room, director_2=[{"decisions": ds}], writer=[{}, {"rewrite": [{"scene": scene.idx, "show": "", "lines": closed, "why": ""}]}], storyboard=[{}, {"edits": [edit]}])
    run_through(room, team)
    assert team.calls[-6:] == ["writer", "lines", *RETOLD_AGAIN, "storyboard", "storyboard"]
    assert "move the girl away from the water" in room.last("storyboard")["reason"]


def test_g0_block_returns_to_writer_then_stops_for_a_human(room):
    team = FakeCrew(room)
    with pytest.raises(ConfigError, match="needs a human reader"):
        run_through(room, team, g0=lambda *_: (False, "A-7"))
    assert team.calls == ["writer", "lines", "story", "director", *RETOLD_AGAIN, "writer"]


def test_rejection_makes_director_decide_again(room):
    team = FakeCrew(room)
    run_through(room, team)
    with pytest.raises(ConfigError):
        C.approve(room, "publish", True, "Bi")
    with pytest.raises(ConfigError):
        C.approve(room, "draft", False, "Bi")
    C.approve(room, "draft", False, "Bi", "the devil is not scary yet")
    assert "PRODUCER" in run_through(room, team)
    assert team.calls == [*PREP_STEPS, "director-2"]
    assert "the devil is not scary yet" in team.prompts["director-2"]


def test_child_safety_flags_cannot_be_ignored(room):
    flag = {"flags": [{"scene": 6, "kind": "copy", "what": "drinking rainwater", "suggest": ""}]}
    with pytest.raises(ProviderError, match=r"audience\.c1"):
        run_through(room, FakeCrew(room, audience=[flag]))
    run_through(room, FakeCrew(room, director_2=[{"decisions": [QD | {"ids": ["audience.c1"], "verdict": "drop"}]}]))
    assert room.last("director-2")


@pytest.mark.parametrize("wrong", [
    lambda ids: {"tasks": [], "skipped": []},
    lambda ids: {"tasks": [], "skipped": [{"ids": ids, "why": "lazy"}]},
    lambda ids: {"tasks": [TASK | {"covers": ids, "phase": "look", "after": ["v2"]}], "skipped": []},
    lambda ids: {"tasks": [TASK | {"covers": ids}], "skipped": []},  # nothing for the producer to see early
    lambda ids: {"tasks": [TASK | {"covers": ids}, TASK | {"id": "v2", "phase": "look", "after": ["v1"]}], "skipped": []},
    lambda ids: {"tasks": [TASK | {"covers": ids, "after": ["v3"]}, TASK | {"id": "v2", "phase": "look"}, TASK | {"id": "v3", "human": True}], "skipped": []},
])
def test_coordinator_must_not_drop_tasks(room, wrong):
    run_through(room, FakeCrew(room))
    C.approve(room, "draft", True, "Bi")
    with pytest.raises(ProviderError):
        run_through(room, FakeCrew(room, coordinator=[wrong(list(room.work_ids()))]))


def test_build_check_reopens_task_once_then_goes_to_producer(room):
    failing = {"verify": [{"id": "D1", "status": "fail", "seen": "the hand is still small"}], "reopen": [{"task": "v1", "what": "the hand is still small"}]}
    team = FakeCrew(room, qc=[failing, failing])
    run_through(room, team)
    C.approve(room, "draft", True, "Bi")
    run_through(room, team)
    do_work(room)
    assert "v1" in run_through(room, team)
    assert "the hand is still small" in C.task_brief(room, "v1")
    with pytest.raises(ConfigError):
        C.approve(room, "publish", True, "Bi")
    C.done(room, "v1", picture(room))
    material = room.dir / "reference/all-film.txt"
    os.utime(material, (1, 1))
    with pytest.raises(ConfigError, match="film material is older"):
        run_through(room, team)
    for p in material.parent.iterdir():
        os.utime(p, (material.stat().st_ctime + 99,) * 2)
    assert "publish" in run_through(room, team)
    assert team.calls.count("qc") == 2
    C.reopen(room, "v1", "Bi", "want more changes")
    assert "v1" in run_through(room, team)


def test_build_check_must_cover_everything_and_back_up_its_claims(room):
    team = FakeCrew(room, qc=[{"verify": []}])
    run_through(room, team)
    C.approve(room, "draft", True, "Bi")
    run_through(room, team)
    do_work(room)
    with pytest.raises(ProviderError, match="D1"):
        run_through(room, team)
    with pytest.raises(ProviderError, match="without reopening"):
        run_through(room, FakeCrew(room, qc=[{"verify": [{"id": "D1", "status": "fail", "seen": ""}]}]))


@pytest.mark.parametrize("wrong", [
    {"options": SAMPLE_ANSWER["options"][:1]}, {"pick": {"name": "C", "why": ""}}, {"surprise": " "}, {"deliverable": []},
    {"rewrite": [{"scene": 99, "show": "x", "lines": [], "why": ""}]}, {"send_back": [{"to": "release", "reason": "x"}]},
])
def test_broken_answer_is_not_saved(room, wrong):
    with pytest.raises(ProviderError):
        run_through(room, FakeCrew(room, writer=[wrong]))
    assert room.next()[0].id == "writer"


def test_original_script_changes_only_after_approval(room, tmp_path):
    original = tmp_path / "original.json"
    original.write_text(P.read_text())
    run_through(room, FakeCrew(room, writer=[{"rewrite": [{"scene": 1, "show": "The mountain yawns.", "lines": [], "why": ""}]}]))
    with pytest.raises(ConfigError):
        C.adopt(room, original)
    C.approve(room, "draft", True, "Bi")
    old = C.adopt(room, original)
    assert load_script(original).scenes[0].show == "The mountain yawns."
    assert old.read_text() == P.read_text()


def test_notebook_entries_and_sparks_do_not_repeat(room, tmp_path):
    p = tmp_path / "notebook.json"
    with pytest.raises(ConfigError):
        C.learn(room, p)
    team = FakeCrew(room)
    run_through(room, team)
    C.approve(room, "draft", True, "Bi")
    run_through(room, team)
    do_work(room)
    run_through(room, team)
    C.learn(room, p)
    C.learn(room, p)
    assert {len(v) for v in C.notebook(p).values()} == {1}
    head = C.spark(room.c, "camera", "film", {})
    assert C.spark(room.c, "camera", "film", {"camera": [{"film": "old", "spark": head}]}) != head


def test_every_crew_profile_is_different():
    r = C.load_crew().roles.values()
    for role_field in ("person", "craft", "taste", "blind_spot"):
        assert len({getattr(x, role_field) for x in r}) == len(r)


@pytest.mark.parametrize("svg", ["", "<text>words</text>", "<script/>", '<path d="M0 0" onload="x"/>', '<image href="http://x"/>', '<rect fill="url(http://x)"/>', "<g><path</g>"])
def test_unsafe_sketch_is_blocked(svg):
    with pytest.raises(ValueError):
        animatic.cleaned(svg)


def test_shot_with_lines_is_not_shorter_than_its_lines(room, tmp_path):
    b = [{"id": f"c{s.idx}", "scene": s.idx, "sec": .5, "lines": list(range(len(s.effective_lines)))} for s in room.base.scenes]
    old, lines = animatic.build_timeline(room.base, b, tmp_path)
    for (a, _, *_), (_, z, *_) in zip(lines[1:], lines):
        assert a >= z
    assert sum(d for _, d in old) > sum(z - a for a, z, *_ in lines)


def test_new_line_does_not_reuse_old_voice(room, tmp_path):
    (tmp_path / "02-00.json").write_text(json.dumps({"text": "an entirely different line"}))
    (tmp_path / "02-00.wav").write_bytes(b"")
    assert not any(real_item for _, real_item in animatic.line_durations(room.base, tmp_path).values())


def test_sketch_svg_wrapper_is_stripped_but_content_still_filtered():
    from storyforge.toon.animatic import cleaned
    wrapper = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {}">{}</svg>'
    out = cleaned(wrapper.format("320 180", '<circle r="3"/>'))
    assert "circle" in out and "svg" not in out
    for bad in (wrapper.format("320 180", '<circle r="3"/><script/>'), wrapper.format("99 99", '<circle r="3"/>'), wrapper.format("320 180", '<image href="x"/>')):
        with pytest.raises(ValueError):
            cleaned(bad)


def test_line_starts_follow_the_storyboard(room, tmp_path):
    from storyforge.toon import animatic
    b = [{"id": f"c{s.idx}", "scene": s.idx, "sec": 3.0, "action": "walk", "lines": list(range(len(s.effective_lines))), "sketch": SVG} for s in room.base.scenes]
    x = next(c for c in b if c["lines"])
    n = len([c for i in x["lines"] for c in animatic._voice_clips(room.base, tmp_path)[(x["scene"], i)]])
    x["starts"] = [1.5 + 9 * i for i in range(n)]
    assert not C.check_board(b, room.base)
    old, lines = animatic.build_timeline(room.base, b, tmp_path)
    t, d = old[b.index(x)]
    inside = [q for q in lines if t <= q[0] < t + d]
    assert [round(q[0] - t, 3) for q in inside] == x["starts"] and inside[-1][1] <= t + d
    x["starts"] = [1.0] * (n + 1)
    assert any("starts" in q for q in C.check_board(b, room.base))


def test_human_can_only_approve_g1_waiting_for_a_human(room, monkeypatch):
    g1 = next(s for s in room.c.steps if s.id == "g1")
    monkeypatch.setattr(C.Room, "next", lambda self: (g1, "your turn"))
    p = room.out / "work/g1.json"
    p.parent.mkdir(parents=True)
    record_info = lambda v: p.write_text(json.dumps({"verdict": v, "frames": 4, "reasons": ["scene 1: text_in_image"]}))
    record_info("error")  # screening not finished means BLOCKED, nobody can approve it by hand
    with pytest.raises(ConfigError, match="human queue"):
        C.approve(room, "g1", True, "Lan", "looked at it")
    record_info("human_queue")
    with pytest.raises(ConfigError, match="person's name"):
        C.approve(room, "g1", True, "Lan", "")
    C.approve(room, "g1", True, "Lan", "looked at 4 pictures")
    x = room.last("g1")
    assert x["ok"] and x["by"] == "Lan" and x["reasons"] == ["scene 1: text_in_image"] and x["key"] == room.key("g1")


# ------------------------------------------------------------------ a story strangers can retell (D-084)
def test_blind_viewers_get_no_hints(room):
    team = FakeCrew(room)
    run_through(room, team)
    for cast in ("stranger", "audience"):
        assert room.base.device not in team.prompts[cast] and TALE.approved_ending.split(".")[0] not in team.prompts[cast]
        assert TALE.title_vi not in team.prompts[cast] and TALE.spine[0].because not in team.prompts[cast]
        assert not any(s.show and s.show in team.prompts[cast] for s in room.base.scenes if room.base.genre != "slapstick_pantomime")
    assert TALE.spine[0].because in team.prompts["writer"] and TALE.spine[0].because in team.prompts["director-2"]


def test_test_audience_does_not_see_shot_notes(room):
    d = room.dir / "draft"
    d.mkdir(parents=True)
    (d / "all-draft.txt").write_text("SHOTS:\nscene 1, shot c1, 0.0s length 2.0s: the devil is sorry\n\nLINES BY SECOND:\n1.0–2.0s · quy: Đất của ta.\n")
    s = next(x for x in room.c.steps if x.id == "audience")
    (d / "all-draft-1.png").write_bytes(b"")
    with pytest.raises(ConfigError, match="closed"):
        room.material(s)
    (d / "closed-draft-1.png").write_bytes(b"")
    pictures, text = room.material(s)
    assert [p.name for p in pictures] == ["closed-draft-1.png"]
    assert "Đất của ta." in text and "sorry" not in text and "quy" not in text


def test_failed_retelling_goes_to_writer_then_producer_sees_it(room):
    failing = matching(first_harvest="missed")
    team = FakeCrew(room, story_2=[failing] * C.MAX_RETELLINGS)
    message = run_through(room, team, approving=False)
    assert team.calls.count("writer") == C.MAX_RETELLINGS and "PRODUCER" in message
    assert "first-harvest" in room.turns("writer")[1]["reason"]
    assert "did NOT understand" in (room.dir / "story-card.md").read_text()
    with pytest.raises(ConfigError, match="still could not retell"):
        C.approve(room, "plot", True, "Bi")
    C.approve(room, "plot", True, "Bi", "accepted as is")


def test_comparison_needs_evidence(room):
    invented = matching()
    invented["points"][0]["quote"] = "something they never said"
    with pytest.raises(ProviderError, match="meets-devil"):
        run_through(room, FakeCrew(room, story_2=[invented]))
    room.save("stranger", RETELLING | {"retell": [x | {"sure": "guess"} for x in RETELLING["retell"]]})
    s = next(x for x in room.c.steps if x.id == "story-2")
    with pytest.raises(ProviderError, match="clear"):
        C.check_match(room, s, TALE, matching())
    half = matching(**{p.id.replace("-", "_"): "half" for p in TALE.spine})
    assert C.check_match(room, s, TALE, half) is False


def test_unclear_film_cannot_be_shipped(room):
    team = FakeCrew(room, story_4=[matching(first_harvest="missed")])
    run_through(room, team)
    C.approve(room, "draft", True, "Bi")
    run_through(room, team)
    do_work(room)
    with pytest.raises(ProviderError, match=r"story-4\.m1"):
        run_through(room, team)
    with pytest.raises(ProviderError, match="cannot be dropped"):
        run_through(room, FakeCrew(room, director_3=[{"ship": False, "decisions": [QD | {"ids": ["story-4.m1"], "verdict": "drop"}]}]))
    with pytest.raises(ProviderError, match="cannot ship"):
        run_through(room, FakeCrew(room, director_3=[{"decisions": [QD | {"ids": ["story-4.m1"]}]}]))
    team = FakeCrew(room, director_3=[{"ship": False, "decisions": [QD | {"ids": ["story-4.m1"]}], "reopen": [{"task": "v1", "what": "show the roots"}]}])
    assert "v1" in run_through(room, team)
    do_work(room)
    assert "publish" in run_through(room, team)
    assert team.calls[1:] == ["fixes", "qc", "audience-2", "story-4", "director-3", "release"]


def test_links_must_be_audible_and_real(room):
    sc = room.script()
    good = {"guide": {"kind": "character", "who": "quy", "how": ""}, "links": spoken_links(sc)}
    assert C.check_story(room.c, sc, TALE, good) == []
    assert "exactly one row" in C.check_story(room.c, sc, TALE, good | {"links": good["links"][1:]})[0]
    invented = [good["links"][0] | {"by": "dialogue", "quote": "a line nobody says"}, *good["links"][1:]]
    assert "not spoken" in C.check_story(room.c, sc, TALE, good | {"links": invented})[0]
    comedy = sc.model_copy(update={"genre": "verbal_comedy"})
    silent = good | {"links": [x | {"by": "image"} for x in good["links"]]}
    assert any("links between scenes" in x for x in C.check_story(room.c, comedy, TALE, silent))
    assert any("cây nêu" in x for x in C.check_story(room.c, comedy, TALE.model_copy(update={"key_terms": ["cây nêu"]}), good))
    assert any("s of speech" in x for x in C.check_story(room.c.model_copy(update={"max_speech_s": 1}), sc, TALE, good))
    assert any("not in the film" in x for x in C.check_story(room.c, sc, TALE, good | {"guide": {"kind": "character", "who": "ga", "how": ""}}))


def test_writer_adds_a_guide_and_adds_and_drops_scenes(room):
    grandma = {"id": "ba", "name_vi": "Bà", "name_en": "Grandma", "gender": "female", "age": "elder", "personality": ["gentle"], "look": "an old woman", "body": "humanoid_robe"}
    closed = [{"speaker": "ba", "vi": "Để bà kể con nghe.", "en": "Let me tell you.", "emotion": "neutral"}]
    n = len(room.base.scenes)
    fresh = C.apply_script(room.base, [
        {"op": "add", "scene": 0, "beat": "hook", "show": "Grandma sits on the porch.", "lines": closed, "why": ""},
        {"op": "drop", "scene": 2, "beat": "", "show": "", "lines": [], "why": ""},
        {"op": "set", "scene": 3, "beat": "", "show": "A new scene three.", "lines": [], "why": ""}], [grandma])
    assert [s.idx for s in fresh.scenes] == list(range(1, n + 1))
    assert fresh.scenes[0].lines[0].speaker == "ba" and fresh.scenes[2].show == "A new scene three."
    assert fresh.scenes[1].show == room.base.scenes[0].show
    assert [x.id for x in fresh.scenes[0].chars] == ["ba"] and fresh.characters["ba"].body == "humanoid_robe"
    assert C.apply_script(room.base, [{"scene": 1, "show": "The mountain yawns.", "lines": [], "why": ""}]).scenes[0].show == "The mountain yawns."  # logs written before D-084


def test_no_new_scenes_once_the_storyboard_exists(room):
    q = QD | {"owner": "writer", "touches": ["show"]}
    extra_parts = {"rewrite": [{"op": "add", "scene": 1, "beat": "hook", "show": "Extra.", "lines": [], "why": ""}]}
    with pytest.raises(ProviderError, match="before the storyboard"):
        run_through(room, FakeCrew(room, director_2=[{"decisions": [q]}], writer=[{}, extra_parts]))


def test_film_is_not_built_before_the_look_is_approved(room):
    team = FakeCrew(room, art_2=[{"reopen": [{"task": "v0", "what": "the shirt sinks into the background"}]}])
    run_through(room, team)
    C.approve(room, "draft", True, "Bi")
    assert "v0" in run_through(room, team, approving=False)
    with pytest.raises(ConfigError):
        C.done(room, "v1", picture(room))
    C.done(room, "v0", picture(room))
    assert "v0" in run_through(room, team, approving=False)  # the art director sent it back once
    C.done(room, "v0", picture(room))
    assert "look" in run_through(room, team, approving=False)
    C.approve(room, "look", False, "Bi", "the devil blends into the leaves")
    with pytest.raises(ConfigError, match="the devil blends into the leaves"):
        run_through(room, team, approving=False)
    C.reopen(room, "v0", "Bi", "the devil blends into the leaves")
    C.done(room, "v0", picture(room))
    assert "look" in run_through(room, team, approving=False)
    C.approve(room, "look", True, "Bi")
    assert "v1" in run_through(room, team, approving=False)


def test_human_tasks_need_a_real_person(room):
    person_task = TASK | {"id": "v9", "title": "children watch it", "human": True}
    run_through(room, FakeCrew(room))
    C.approve(room, "draft", True, "Bi")
    team = FakeCrew(room, coordinator=[{"tasks": [TASK | {"id": "v0", "phase": "look"}, TASK | {"covers": list(room.work_ids())}, person_task]}])
    run_through(room, team)
    do_work(room)
    assert "publish" in run_through(room, team)
    with pytest.raises(ConfigError, match="children watch it"):
        C.approve(room, "publish", True, "Bi")
    with pytest.raises(ConfigError, match="real person"):
        C.done(room, "v9", P)
    C.done(room, "v9", P, "two five-year-olds watched on 26 December and retold it", "Bi")
    assert room.human_open() == []


def test_producer_remarks_reach_the_right_role(room, tmp_path):
    p = tmp_path / "notebook.json"
    with pytest.raises(ConfigError):
        C.feedback(room, "somebody", "Bi", "x", p)
    C.feedback(room, "writer", "Bi", "someone has to lead the story", p)
    assert C.feedback(room, "writer", "Bi", "someone has to lead the story", p) == 1
    nb = C.notebook(p)
    assert "someone has to lead the story" in C._producer_remarks(nb, "writer") and not C._producer_remarks(nb, "sound")


def test_tale_without_a_spine_does_not_start(room):
    with pytest.raises(ConfigError, match="spine"):
        C.step(room, TALE.model_copy(update={"spine": []}), FakeCrew(room), {})


# ------------------------------------------------------------------ the listener (D-085)
ROWS = ear.timeline(FILM_LINES)


def _up_to_listening(room, listen, **specifics):
    team = FakeCrew(room, **specifics)
    run_through(room, team)
    C.approve(room, "draft", True, "Bi")
    run_through(room, team)
    do_work(room)
    return lambda: run_through(room, team, listen=listen)


def test_listener_is_told_neither_lines_nor_roles():
    prompts = []

    def asker(text, schema, file):
        prompts.append(text)
        if schema is ear.VOICE:
            return {"sex": "male", "age": "adult", "temper": "", "sounds": ""}, "ear"
        copied = {"piece0": "Đất đó của ta! Dạ vậy ơi mưa", "line1": "Dạ, vậy con đứng bên này"}[file.stem]
        return {"heard": [{"at": 1, "text": copied, "ease": "easy"}], "problems": []}, "ear"

    d, _ = ear.listen("m", ROWS, Path("x.mp3"), .6, asker, lambda sound, stretches, goal: goal, 9.0)
    assert not any(x in text for text in prompts for x in ("Đất đó", "đứng bên này", "quy", "bac"))
    assert d["recheck"] == [{"line": 1, "share": 1.0, "heard": "Dạ, vậy con đứng bên này"}] and d["share"] == 1  # missed in the crowd, clear on its own


def test_pieces_never_cut_through_a_line():
    closed = [(1, a, a + 4.0, "quy", "x") for a in (3.0, 20.0, 26.0, 31.0, 90.0, 180.0)]
    ds = ear.pieces(closed, 236.0)
    assert ds[0][0] == 0 and ds[-1][1] == 236 and all(a[1] == b[0] for a, b in itertools.pairwise(ds))
    assert not any(a < t < b for t, _ in ds for _, a, b, *_ in closed)


def test_director_must_answer_what_could_not_be_heard(room):
    bad = heard_result(share=.8, recheck=[{"line": 1, "share": .2, "heard": "ơi mưa"}], problems=[{"at": 5.5, "kind": "music", "level": "must", "what": "drums over the words", "suggest": "lower the drums"}])
    real_item = bad["voices"][1]  # the old farmer: a child's voice is not judged by sex
    real_item |= {"age": "child" if real_item["age"] in ("adult", "elder") else "elder", "sex": "female" if real_item["sex"] == "male" else "male"}
    go = _up_to_listening(room, lambda *_: (bad, "ear"))
    with pytest.raises(ProviderError, match=r"ear\.1.*ear\.2.*ear\.3"):
        go()
    line_note, voice_note, music_note = room.last("ear")["notes"]
    assert (line_note["to"], line_note["scene"], line_note["level"]) == ("voice", 2, "must") and "ơi mưa" in line_note["what"]
    assert "sounds " in voice_note["what"] and voice_note["what"].count("the role is") == 2
    assert (music_note["to"], music_note["scene"]) == ("sound", 2)
    run_through(room, FakeCrew(room, director_3=[{"decisions": [QD | {"ids": ["ear.1", "ear.2", "ear.3"]}]}]))
    assert room.last("director-3") and "drums over the words" in C.report(room)


def test_failed_listening_saves_nothing(room):
    go = _up_to_listening(room, lambda *_: (heard_result(share=.3), "ear"))
    with pytest.raises(ProviderError, match="listening failed"):
        go()
    assert room.last("ear") is None and room.next()[0].id == "ear"


def test_missing_sound_stops_and_changed_film_is_heard_again(room):
    go = _up_to_listening(room, lambda *_: (heard_result(), "ear"))
    f, material = room.dir / "reference/ear-film.mp3", room.dir / "reference/all-film.txt"
    f.unlink()
    with pytest.raises(ConfigError, match="no sound track"):
        go()
    f.write_bytes(b"")
    os.utime(f, (material.stat().st_mtime,) * 2)
    assert "publish" in go()
    C.reopen(room, "v1", "Bi", "make it louder")
    C.done(room, "v1", picture(room))
    assert room._need(next(s for s in room.c.steps if s.id == "ear"))[1] == "the film was just changed, listen again"


def test_crew_signs_up_to_the_finished_film_but_never_publishing(room):
    room.c = room.c.model_copy(update={"self_signed": ["plot", "draft", "look"]})
    team = FakeCrew(room, story_2=[matching(meets_devil="half")], coordinator=[{"tasks": [TASK | {"id": "v0", "phase": "look"}]}])
    team.specifics["coordinator"][0]["tasks"].append(TASK | {"covers": ["D1", *(f"{s}.g1" for s in ("writer", "story", "director", "art", "designer", "costume", "background", "storyboard", "camera", "voice", "editor"))]})
    assert "v0" in run_through(room, team, approving=False)
    assert room.last("plot")["ok"] and "meets-devil" in room.last("plot")["note"] and room.last("draft")["by"] == "The film crew"
    C.done(room, "v0", picture(room))
    assert "v1" in run_through(room, team, approving=False) and room.last("look")["ok"]
    do_work(room)
    assert "publish" in run_through(room, team, approving=False)
    assert not room.last("publish")


def test_crew_may_not_sign_publishing(tmp_path):
    p = tmp_path / "crew.yaml"
    p.write_text(Path("config/crew.yaml").read_text(encoding="utf-8").replace("self_signed: [plot,", "self_signed: [publish,"), encoding="utf-8")
    with pytest.raises(ConfigError, match="publish"):
        C.load_crew(p)


def test_blind_roles_are_played_by_another_model(room):
    class BlindModel:
        calls = 0

        def generate_json(self, prompt, schema, *_):
            BlindModel.calls += 1
            return (copy.deepcopy(RETELLING) if "retell" in schema["properties"] else heard_lines(room)), "gemini"

    team, tale = FakeCrew(room), load_tale(room.base.slug)
    while not room.last("stranger"):
        C.step(room, tale, team, {}, g0=lambda *_: (True, ""), blind_llm=BlindModel())
    assert BlindModel.calls == 2 and not {"stranger", "lines"} & set(team.calls) and room.last("stranger")["model"] == "gemini"


def test_film_checker_sees_every_remark():
    nb = {"producer": [{"film": "x", "to": "sound", "by": "Bi", "note": "the whisper is too quiet"}]}
    assert "whisper" in C._producer_remarks(nb, "") and not C._producer_remarks(nb, "writer")


def test_g0_points_at_the_flagged_sentence(room):
    import re
    from types import SimpleNamespace as N

    TARGET = re.split(r"(?<=[.!?;…])\s+", room.script().scenes[0].effective_lines[-1].vi)[-1]

    class Filter:
        def classify(self, line_note, _):
            bad = line_note == TARGET
            return N(flagged=bad, categories={"violence": .3 if bad else .01, "hate": 0.0})

    class Broken:
        def classify(self, *_):
            raise ProviderError("network lost")

    out = C._flagged_sentences(room.script(), {1}, Filter())
    assert out.startswith("; scene 1,") and f'"{TARGET}"' in out and "violence" in out and "scene 2" not in out
    assert C._flagged_sentences(room.script(), {1}, Broken()) == ""  # the block itself still stands


# ------------------------------------------------------------------ D-088
def test_a_line_heard_as_something_else_goes_back_to_the_writer_before_anyone_else_works(room):
    team = FakeCrew(room, lines=[{"nửa": "nữa"}])
    with pytest.raises(ProviderError):  # this writer keeps the words, see the next test
        run_through(room, team)
    assert team.calls[:4] == ["writer", "lines", "writer", "story"]
    assert '"nữa" instead of "nửa"' in room.turns("writer")[1]["reason"]


def test_stubborn_lines_end_up_with_the_director(room):
    """The writer may keep the words, but then the director has to answer for them."""
    with pytest.raises(ProviderError, match=r"lines\.1"):
        run_through(room, FakeCrew(room, lines=[{"nửa": "nữa"}]))
    run_through(room, FakeCrew(room, director_2=[{"decisions": [QD | {"ids": [k for k in room.note_ids(room.c.stages["prep"].steps) if k.startswith("lines.")], "verdict": "drop"}]}]))
    assert room.last("director-2")


def test_pictures_are_judged_while_the_voices_are_still_missing(room):
    plan = lambda ids: {"tasks": [TASK | {"id": "v0", "phase": "look"}, TASK | {"id": "v2", "phase": "look", "owner": "voice"}, TASK | {"covers": ids}], "skipped": []}
    team = FakeCrew(room)
    run_through(room, team)
    C.approve(room, "draft", True, "Bi")
    team.specifics["coordinator"] = [plan(list(room.work_ids()))]
    run_through(room, team, approving=False)
    C.done(room, "v0", picture(room))
    assert "v2" in run_through(room, team, approving=False)
    assert team.calls[-1] == "art-2" and not room.look_ok()
    C.done(room, "v2", P)
    assert "look" in run_through(room, team, approving=False)
    assert team.calls.count("art-2") == 1  # a voice sample does not make anyone look at the pictures again


def _flag(*names):
    return lambda ps: [frame_filter.Seen(str(p), p.stem in names, "violence", .8 if p.stem in names else .1) for p in ps]


def test_a_flagged_sample_must_be_answered_by_the_art_director(room):
    team = FakeCrew(room)
    run_through(room, team)
    C.approve(room, "draft", True, "Bi")
    run_through(room, team, approving=False)
    C.done(room, "v0", picture(room))
    with pytest.raises(ProviderError, match="flagged by the filter"):
        run_through(room, team, approving=False, look=_flag("evidence"))
    assert "violence 0.80" in team.prompts["art-2"]
    team.specifics["art-2"] = [{"deliverable": [{"scene": 1, "item": "v0", "detail": "it is only a plough"}]}]
    assert "look" in run_through(room, team, approving=False, look=_flag("evidence"))


def test_a_bad_repair_is_sent_back_at_once_and_only_once(room):
    team = FakeCrew(room, fixes=[{"broke": ["the arm goes through the dog's head"]}, {"broke": ["still through the head"]}])
    run_through(room, team)
    C.approve(room, "draft", True, "Bi")
    run_through(room, team)
    do_work(room)
    run_through(room, team)
    C.reopen(room, "v1", "Bi", "bigger hand")
    with pytest.raises(ConfigError, match="must be a picture"):
        C.done(room, "v1", P)
    C.done(room, "v1", picture(room, "second"))
    assert "v1" in run_through(room, team)  # open again without anybody building the film
    assert "the arm goes through" in C.task_brief(room, "v1") and "BEFORE it" in team.prompts["fixes"]
    do_work(room)
    run_through(room, team)
    assert team.calls.count("fixes") == 2 and "still through the head" in team.prompts["qc"]


def test_a_repair_that_newly_trips_the_filter_is_not_accepted(room):
    team = FakeCrew(room)
    run_through(room, team)
    C.approve(room, "draft", True, "Bi")
    run_through(room, team)
    do_work(room)
    C.reopen(room, "v1", "Bi", "bigger hand")
    C.done(room, "v1", picture(room, "aiming"))
    assert "v1" in run_through(room, team, look=_flag("aiming"))
    assert not room.last("fixes")["ok"]


def test_a_film_already_in_production_is_not_pulled_back_by_the_new_check(room):
    team = FakeCrew(room)
    run_through(room, team)
    C.approve(room, "draft", True, "Bi")
    run_through(room, team)
    for p in (room.dir / "turns").glob("*-lines.json"):
        p.unlink()
    assert room.last("lines") is None and room.next()[0].id != "lines"
