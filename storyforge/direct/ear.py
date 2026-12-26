"""The crew's ear (D-085): Gemini listens to the film's real sound track.

The listener is told nothing: not the approved words, not who the characters are. Measured on a finished film and on a copy damaged on
purpose: told that a voice belongs to a demon, the model praised it as "deep and gruff" after its pitch had been raised by 1.7; given
the whole film at once, it skipped 40 seconds and placed noises half a minute off. Hence:
- the film is heard in short pieces, cut where nobody speaks;
- a line that did not come through is cut out and heard once more on its own before anyone is blamed;
- each voice is heard alone, and the listener guesses sex, age and temper; the MACHINE compares that with the script.

It is one model's ear: it finds suspects, it does not certify the sound. A person still has to listen before anything is published.
"""

from __future__ import annotations

import difflib
import re
import tempfile
from concurrent.futures import ThreadPoolExecutor
from itertools import pairwise
from pathlib import Path

from storyforge.comply.models import ProviderError
from storyforge.direct.studio import STR, _obj
from storyforge.ingest.script_parser import Script

PIECE_S = 30.0   # longest piece heard at once
VOICE_S = 20.0   # how much of one voice is enough to judge it
NUM = {"type": "number"}
WHERE = {"music": "sound", "effect": "sound", "voice": "voice", "other": "sound"}
AGES = ("child", "young", "adult", "elder")
_LINE_ROW = re.compile(r"^scene (\d+), ([\d.]+)–([\d.]+)s · ([\w-]+): (.+)$", re.MULTILINE)
Line = tuple[int, float, float, str, str]  # scene, start, end, speaker, words


def _enum(*v: str) -> dict:
    return {"type": "string", "enum": sorted(v)}


def _ds(**p) -> dict:
    return {"type": "array", "items": _obj(**p)}


PIECE = _obj(heard=_ds(at=NUM, text=STR, ease=_enum("easy", "hard", "lost")),
             problems=_ds(at=NUM, kind=_enum(*WHERE), level=_enum("must", "should"), what=STR, suggest=STR))
VOICE = _obj(sex=_enum("female", "male", "unclear"), age=_enum(*AGES), temper=STR, sounds=STR)

PIECE_PROMPT = """Attached is a stretch of sound from a Vietnamese animated film for children aged 5–8: there may be speech, music and sound effects. You have no picture and no script.
- `heard`: everything that is said, in order, one row per sentence, `at` is the second counted from the start of the stretch. Write down in Vietnamese EXACTLY the words the ear hears, even when they make no sense; do not smooth them out, do not help by guessing. `ease`: easy = clear at once; hard = takes an effort; lost = somebody speaks but no words come through (leave `text` empty). If nobody speaks, leave it empty.
- `problems`: music or effects covering the words, harsh or broken sound, noise that makes no sense, a voice turning into someone else halfway, sound that would startle a child. must = a child cannot make out the words or is startled; should = worth adjusting. If the stretch sounds fine, leave it empty: do not invent things to fill the list, no general advice.
Write in Vietnamese. Return JSON matching the schema."""
VOICE_PROMPT = """Attached are lines spoken by ONE AND THE SAME person, cut from a film and joined, perhaps with a little music underneath. Listen only to the voice itself, do not infer anything from what the lines say.
`sex`, `age` (child under 13, young 13–30, adult 30–60, elder over 60): who the speaker sounds like. `temper`: the temperament heard in the voice, a few words. `sounds`: describe the voice (high or low, hoarse or clear, regional accent), and say so plainly if it sounds distorted, fake or processed.
Write in Vietnamese. Return JSON matching the schema."""


def timeline(text: str) -> list[Line]:
    """The film material's table of lines."""
    return [(int(c), float(a), float(b), role, words) for c, a, b, role, words in _LINE_ROW.findall(text)]


def pieces(rows: list[Line], length: float) -> list[tuple[float, float]]:
    """Cut points in the middle of pauses, never inside a line, each piece at most `PIECE_S` unless a pause is missing."""
    pauses = [(a[2] + b[1]) / 2 for a, b in pairwise(rows) if b[1] > a[2]]
    pauses += [rows[-1][2] + 1 + PIECE_S * i for i in range(int(length // PIECE_S) + 1)] + [PIECE_S * i for i in range(1, int(rows[0][1] // PIECE_S) + 1)]
    pauses = sorted(t for t in pauses if t < length)
    out, a = [], 0.0
    while length - a > PIECE_S and (later := [t for t in pauses if t > a + 1]):
        b = max((t for t in later if t - a <= PIECE_S), default=later[0])
        out.append((a, b))
        a = b
    return [*out, (a, length)]


def _words(s: str) -> list[str]:
    return re.sub(r"\W+", " ", s.lower()).split()


def compare(rows: list[Line], heard: list[dict]) -> list[float]:
    """For each approved line, the share of its words that came through, in order."""
    approved = [(i, w) for i, d in enumerate(rows) for w in _words(d[4])]
    came_through = [w for h in heard for w in _words(h["text"])]
    matched = [0] * len(rows)
    for m in difflib.SequenceMatcher(None, [w for _, w in approved], came_through, autojunk=False).get_matching_blocks():
        for i, _ in approved[m.a:m.a + m.size]:
            matched[i] += 1
    return [n / max(1, len(_words(d[4]))) for n, d in zip(matched, rows)]


def cut(sound: Path, stretches: list[tuple[float, float]], goal: Path) -> Path:
    from storyforge.core.media import run_ffmpeg

    trims = ";".join(f"[0:a]atrim={max(0.0, a):.2f}:{b:.2f},asetpts=PTS-STARTPTS[a{i}]" for i, (a, b) in enumerate(stretches))
    run_ffmpeg(["-y", "-i", str(sound), "-filter_complex", f"{trims};{''.join(f'[a{i}]' for i in range(len(stretches)))}concat=n={len(stretches)}:v=0:a=1[r]", "-map", "[r]", "-b:a", "64k", str(goal)])
    return goal


def ask(model: str):
    """The paid calls."""
    from storyforge.comply.llm import GeminiLLM
    from storyforge.core.config import LLMCfg

    llm = GeminiLLM(LLMCfg(model=model, timeout_s=120))
    return lambda prompt, schema, sound: llm.generate_json(prompt, schema, 0.0, (sound,))


def listen(model: str, rows: list[Line], sound: Path, min_heard: float, asker=None, cutter=cut, length: float | None = None) -> tuple[dict, str]:
    """Hear the whole film. Any failed call raises: a film half heard is a film not heard."""
    from storyforge.core.media import probe_duration

    asker, models = asker or ask(model), []
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(4) as pool:
        def hear(prompt, schema, stretches, label):
            d, m = asker(prompt, schema, cutter(sound, stretches, Path(tmp) / f"{label}.mp3"))
            models.append(m)
            return d

        parts = pieces(rows, length or probe_duration(sound))
        results = list(pool.map(lambda x: hear(PIECE_PROMPT, PIECE, [x[1]], f"piece{x[0]}"), enumerate(parts)))
        shares = [0.0] * len(rows)
        for (a, b), d in zip(parts, results):
            inside = [i for i, x in enumerate(rows) if a <= x[1] < b]
            for i, r in zip(inside, compare([rows[i] for i in inside], d["heard"])):
                shares[i] = r
        suspects = [i for i, r in enumerate(shares) if r < min_heard]
        again = list(pool.map(lambda i: hear(PIECE_PROMPT, PIECE, [(rows[i][1] - .4, rows[i][2] + .4)], f"line{i}")["heard"], suspects))
        lines = [{"line": i, "share": round(max(shares[i], compare([rows[i]], h)[0]), 3), "heard": " ".join(x["text"] for x in h).strip()} for i, h in zip(suspects, again)]

        def one_voice(role):
            stretches, total = [], 0.0
            for x in sorted((x for x in rows if x[3] == role), key=lambda x: x[1] - x[2]):  # longest lines first
                if total < VOICE_S:
                    stretches.append((x[1], x[2]))
                    total += x[2] - x[1]
            return {"who": role, **hear(VOICE_PROMPT, VOICE, sorted(stretches), f"voice-{role}")}

        voices = list(pool.map(one_voice, dict.fromkeys(x[3] for x in rows)))
    rechecked = {i: x["share"] for i, x in zip(suspects, lines)}
    n = [len(_words(x[4])) for x in rows]
    return {
        "share": round(sum(rechecked.get(i, r) * k for i, (r, k) in enumerate(zip(shares, n))) / max(1, sum(n)), 3),
        "heard": [{**h, "at": round(a + min(h["at"], b - a), 1)} for (a, b), d in zip(parts, results) for h in d["heard"]],
        "recheck": lines, "voices": voices,
        "problems": [{**p, "at": round(a + min(p["at"], b - a), 1)} for (a, b), d in zip(parts, results) for p in d["problems"]],
    }, models[0]


def judge(script: Script, rows: list[Line], d: dict, min_heard: float) -> list[dict]:
    """Notes for the director; `must` ones have to be answered. Broken listening raises."""
    if d["share"] < .5:  # half the film misheard is a failed listening, not a finding about the film
        raise ProviderError(f"only {d['share']:.0%} of the words match: the listening failed, or this is not this film's sound")
    scene_at = lambda t: next((x[0] for x in reversed(rows) if x[1] <= t), rows[0][0])
    note = lambda scene, to, level, what, why: {"scene": scene, "to": to, "level": level, "what": what, "why": why, "touches": "sound"}
    out = []
    for r in d["recheck"]:
        if r["share"] < min_heard:
            c, a, _, role, words = rows[r["line"]]
            # one or two words cut from their context are hard for any ear
            out.append(note(c, "voice", "must" if len(_words(words)) > 2 else "should", f"second {a:.0f}, {role}: \"{words}\" was heard as \"{r['heard'] or '(nothing)'}\"", "this line was heard again on its own and still did not come through"))
    for v in d["voices"]:
        c = script.characters.get(v["who"])
        if not c:
            continue
        mismatch = [f"sounds {v['age']}, the role is {c.age}"] if c.age in AGES and abs(AGES.index(v["age"]) - AGES.index(c.age)) > 1 else []
        if c.age != "child" and {v["sex"], c.gender} == {"male", "female"}:  # a child's voice does not tell
            mismatch.append(f"sounds {v['sex']}, the role is {c.gender}")
        if mismatch:
            out.append(note(0, "voice", "must", f"the voice of {v['who']} does not fit the role: {'; '.join(mismatch)}", v["sounds"]))
    return out + [note(scene_at(p["at"]), WHERE[p["kind"]], p["level"], f"second {p['at']:.0f}: {p['what']}", p["suggest"]) for p in d["problems"]]


def extract(film: Path, goal: Path) -> Path:
    """The film's sound track as a small file the listener can take."""
    from storyforge.core.media import run_ffmpeg

    run_ffmpeg(["-y", "-i", str(film), "-vn", "-ac", "1", "-ar", "24000", "-b:a", "64k", str(goal)])
    return goal
