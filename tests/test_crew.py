"""Three-stage film crew: right order, work handed back, no dropped tasks, no gate skipping, no self-approval."""

import copy
import json
import os
from pathlib import Path

import pytest

from storyforge.comply.models import ProviderError
from storyforge.core.config import ConfigError, load_tale
from storyforge.direct import crew as C
from storyforge.ingest.script_parser import load_script
from storyforge.toon import animatic

P = Path("tests/regression/cases/con-quy-va-bac-nong-dan-clean.json")
SVG = '<circle cx="160" cy="90" r="30" fill="none" stroke="#000"/>'
SAMPLE_ANSWER = {
    "first_look": "I laughed.", "deliverable": [{"scene": 1, "item": "a", "detail": "b"}],
    "options": [{"name": "A", "idea": "x", "gain": "", "risk": ""}, {"name": "B", "idea": "y", "gain": "", "risk": ""}],
    "pick": {"name": "A", "why": "because"}, "surprise": "the hat", "notes": [], "replies": [], "send_back": [], "unsure": "", "lesson": "remember",
}
QD = {"ids": [], "verdict": "do", "what": "big hand", "why": "", "owner": "modeler", "touches": ["image"], "order": 1}


class FakeCrew:
    """Fake replies: `specifics[turn]` is a list of parts that differ from the sample answer, one taken per call."""

    def __init__(self, room, **specifics):
        self.room, self.specifics, self.calls, self.prompts = room, {k.replace("_", "-"): v for k, v in specifics.items()}, [], {}

    def generate_json(self, prompt, schema, temperature, images=()):
        s, _ = self.room.next()
        self.calls.append(s.id)
        self.prompts[s.id] = prompt
        stash = self.specifics.get(s.id, [])
        extra_parts = stash.pop(0) if stash else {}
        if s.do == "decide":
            d = {"vision": "v", "decisions": [QD], "conflicts": [], "for_producer": []}
            d |= {"reopen": [], "ship": True, "decisions": []} if "ship" in schema["properties"] else {}
            return d | extra_parts, "m"
        d = copy.deepcopy(SAMPLE_ANSWER)
        p = schema["properties"]
        d |= {k: [] for k in ("rewrite", "edits", "flags", "reopen") if k in p}
        if "board" in p:
            d["board"] = [{"id": f"c{x.idx}", "scene": x.idx, "sec": 3.0, "size": "full", "enter": "cut", "action": "walk", "lines": list(range(len(x.effective_lines))), "sketch": SVG}
                          for x in self.room.base.scenes]
        if s.do == "plan":
            d |= {"tasks": [{"id": "v1", "owner": "modeler", "title": "t", "brief": "b", "scenes": [1], "covers": list(self.room.work_ids()), "after": [], "effort": "small"}], "skipped": []}
        if s.do == "check":
            d["verify"] = [{"id": k, "status": "pass", "seen": "shot 1"} for k in self.room.work_ids() if k.startswith("D")]
        return d | extra_parts, "m"


@pytest.fixture
def room(tmp_path):
    return C.Room(C.load_crew(), "film", load_script(P), tmp_path, tmp_path / "out")


def run_through(room, team, g0=lambda *_: (True, "")):
    """Run until it has to stop and wait for a person; return the message."""
    tale = load_tale(room.base.slug)
    try:
        while C.step(room, tale, team, {}, g0=g0, g1=lambda _: (True, ""), draw=lambda *_: "draft"):
            pass
    except C.Stop as e:
        return str(e)
    return "done"


def do_work(room, tid="v1"):
    C.done(room, tid, P)
    d = room.dir / "reference"
    d.mkdir(exist_ok=True)
    (d / "all-film.txt").write_text("new film")
    fresh = max(p.stat().st_mtime for p in (room.dir / "turns").glob("*")) + 5
    os.utime(d / "all-film.txt", (fresh, fresh))


PREP_STEPS = ["writer", "director", "designer", "background", "storyboard", "camera", "voice", "editor", "audience", "director-2"]


def test_three_stages_run_in_order_and_stop_at_two_approvals(room):
    team = FakeCrew(room)
    assert "PRODUCER" in run_through(room, team)
    assert team.calls == PREP_STEPS
    assert [x["step"] for x in room.log()].index("g0") < [x["step"] for x in room.log()].index("designer")
    C.approve(room, "draft", True, "Bi")
    assert "v1" in run_through(room, team)
    do_work(room)
    assert "publish" in run_through(room, team)
    assert team.calls[len(PREP_STEPS):] == ["coordinator", "continuity", "continuity-2", "qc", "audience-2", "director-3", "release"]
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
    step_size = [x["step"] for x in room.log()]
    assert team.calls == [*PREP_STEPS, "writer"]
    assert step_size[step_size.index("director-2"):] == ["director-2", "writer", "g0", "sketch", "animatic"]
    assert room.script().scenes[0].show == "The mountain yawns."
    assert room.base.scenes[0].show != "The mountain yawns."


def test_removing_lines_makes_storyboard_fix_the_board(room):
    scene = next(s for s in room.base.scenes if len(s.effective_lines) > 1)
    closed = [ln.model_dump(include={"speaker", "vi", "en", "emotion"}) for ln in scene.effective_lines][:-1]
    q = QD | {"owner": "writer", "touches": ["dialogue"]}
    edits = {"op": "set", "after": "", "why": "", "id": f"c{scene.idx}", "scene": 0, "sec": 0, "size": "", "enter": "", "action": "", "lines": list(range(len(closed))), "sketch": ""}
    team = FakeCrew(room, director_2=[{"decisions": [q]}], writer=[{}, {"rewrite": [{"scene": scene.idx, "show": "", "lines": closed, "why": ""}]}], storyboard=[{}, {"edits": [edits]}])
    run_through(room, team)
    assert team.calls[-2:] == ["writer", "storyboard"]
    assert C.check_board(room.board(), room.script()) == []


def test_g0_block_returns_to_writer_then_stops_for_a_human(room):
    team = FakeCrew(room)
    with pytest.raises(ConfigError, match="needs a human reader"):
        run_through(room, team, g0=lambda *_: (False, "A-7"))
    assert team.calls == ["writer", "director", "writer"]


def test_rejection_makes_director_decide_again(room):
    team = FakeCrew(room)
    run_through(room, team)
    with pytest.raises(ConfigError):
        C.approve(room, "publish", True, "Bi")
    with pytest.raises(ConfigError):
        C.approve(room, "draft", False, "Bi")
    C.approve(room, "draft", False, "Bi", "the ogre is not scary yet")
    assert "PRODUCER" in run_through(room, team)
    assert team.calls == [*PREP_STEPS, "director-2"]
    assert "the ogre is not scary yet" in team.prompts["director-2"]


def test_child_safety_flags_cannot_be_ignored(room):
    wrist = {"flags": [{"scene": 6, "kind": "copy", "what": "drinking rainwater", "suggest": ""}]}
    with pytest.raises(ProviderError, match=r"audience\.c1"):
        run_through(room, FakeCrew(room, audience=[wrist]))
    run_through(room, FakeCrew(room, director_2=[{"decisions": [QD | {"ids": ["audience.c1"], "verdict": "drop"}]}]))
    assert room.last("director-2")


@pytest.mark.parametrize("wrong", [
    lambda ids: {"tasks": [], "skipped": []},
    lambda ids: {"tasks": [], "skipped": [{"ids": ids, "why": "lazy"}]},
    lambda ids: {"tasks": [{"id": "v1", "owner": "modeler", "title": "", "brief": "", "scenes": [], "covers": ids, "after": ["v2"], "effort": "small"}], "skipped": []},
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
    C.done(room, "v1", P)
    work_on = room.dir / "reference/all-film.txt"
    os.utime(work_on, (1, 1))
    with pytest.raises(ConfigError, match="film material is older"):
        run_through(room, team)
    os.utime(work_on, (work_on.stat().st_ctime + 99,) * 2)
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
    angle = tmp_path / "original.json"
    angle.write_text(P.read_text())
    run_through(room, FakeCrew(room, writer=[{"rewrite": [{"scene": 1, "show": "The mountain yawns.", "lines": [], "why": ""}]}]))
    with pytest.raises(ConfigError):
        C.adopt(room, angle)
    C.approve(room, "draft", True, "Bi")
    shot = C.adopt(room, angle)
    assert load_script(angle).scenes[0].show == "The mountain yawns."
    assert shot.read_text() == P.read_text()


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
    shot, lines = animatic.build_timeline(room.base, b, tmp_path)
    for (a, _, *_), (_, z, *_) in zip(lines[1:], lines):
        assert a >= z
    assert sum(d for _, d in shot) > sum(z - a for a, z, *_ in lines)


def test_new_line_does_not_reuse_old_voice(room, tmp_path):
    (tmp_path / "02-00.json").write_text(json.dumps({"text": "an entirely different line"}))
    (tmp_path / "02-00.wav").write_bytes(b"")
    assert not any(real_item for _, real_item in animatic.line_durations(room.base, tmp_path).values())


def test_sketch_svg_wrapper_is_stripped_but_content_still_filtered():
    from storyforge.toon.animatic import cleaned
    wrapper = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {}">{}</svg>'
    out = cleaned(wrapper.format("320 180", '<circle r="3"/>'))
    assert "circle" in out and "svg" not in out
    for bad_svg in (wrapper.format("320 180", '<circle r="3"/><script/>'), wrapper.format("99 99", '<circle r="3"/>'), wrapper.format("320 180", '<image href="x"/>')):
        with pytest.raises(ValueError):
            cleaned(bad_svg)


def test_line_starts_follow_the_storyboard(room, tmp_path):
    from storyforge.toon import animatic
    b = [{"id": f"c{s.idx}", "scene": s.idx, "sec": 3.0, "action": "walk", "lines": list(range(len(s.effective_lines))), "sketch": SVG} for s in room.base.scenes]
    x = next(c for c in b if c["lines"])
    n = len([c for i in x["lines"] for c in animatic._voice_clips(room.base, tmp_path)[(x["scene"], i)]])
    x["starts"] = [1.5 + 9 * i for i in range(n)]
    assert not C.check_board(b, room.base)
    shot, lines = animatic.build_timeline(room.base, b, tmp_path)
    t, d = shot[b.index(x)]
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
