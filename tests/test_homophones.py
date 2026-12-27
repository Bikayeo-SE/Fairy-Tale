"""Lines judged by ear before they are recorded (D-088). No network calls."""

import pytest

from storyforge.comply.models import ProviderError
from storyforge.direct import homophones as H


class Reader:
    def __init__(self, *rows):
        self.rows, self.prompt = rows, ""

    def generate_json(self, prompt, schema, temperature, images=()):
        self.prompt = prompt
        return {"lines": [{"n": i, "text": t, "also": a, "clear": c, "why": ""} for i, (t, a, c) in enumerate(self.rows)]}, "m"


def test_the_reader_gets_the_sound_not_the_spelling():
    r = Reader(("Khoan, nghỉ đã bác ơi!", "", True))
    notes, _ = H.check([(2, "ven", "Khoan, nghĩ đã bác ơi!")], "south", r)
    assert "nghĩ" not in r.prompt and "ven" not in r.prompt.split("<<<LINES>>>")[1]
    assert [(n["level"], n["scene"]) for n in notes] == [("must", 2)] and '"nghỉ" instead of "nghĩ"' in notes[0]["what"]


def test_a_second_meaning_counts_and_a_paraphrase_does_not():
    line = [(1, "ven", "Khoan, suy nghĩ thêm đi bác ơi!")]
    assert H.check(line, "south", Reader(("Khoan, suy nghĩ thêm đi bác!", "", True)))[0] == []
    assert H.check([(1, "a", "Để tui nghĩ đã.")], "south", Reader(("Để tui nghĩ đã.", "Để tui nghỉ đã.", True)))[0][0]["level"] == "must"


def test_a_clipped_line_is_a_suggestion_and_a_refrain_is_reported_once():
    notes, _ = H.check([(1, "a", "Gỗ vơi!"), (2, "a", "Gỗ vơi!")], "south", Reader(("Gỗ vơi!", "", False), ("Gỗ vơi!", "", False)))
    assert [n["level"] for n in notes] == ["should"]


@pytest.mark.parametrize("a,b,accent,same", [
    ("nghĩ", "nghỉ", "south", True), ("trâu", "châu", "south", False), ("trâu", "châu", "north", True), ("nghĩ", "nghỉ", "north", False),
    ("gì", "dì", "north", True), ("ra", "da", "north", True), ("đa", "da", "north", False), ("già", "rà", "north", True), ("má", "mà", "south", False)])
def test_each_accent_merges_its_own_sounds(a, b, accent, same):
    assert (H.fold(a, accent) == H.fold(b, accent)) is same


def test_a_missing_row_is_not_a_clean_line():
    with pytest.raises(ProviderError):
        H.check([(1, "a", "Dạ."), (1, "a", "Khoan!")], "south", Reader(("Dạ.", "", True)))
