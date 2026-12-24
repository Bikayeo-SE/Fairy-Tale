# Stage 1 — Scripts with `lines`, voice casting, multi-voice dubbing

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Scripts declare dialogue line by line with a speaker; each character is deterministically cast a Chirp 3: HD voice by gender/age/personality; the narrator has one fixed voice; the render pipeline (stub and real) runs with the new **and** the old format.

**Architecture:** The parser normalises a scene to a list of `Line(speaker, vi, en, emotion)` (old scenes with only `vi`/`en` = one narrator line, recomputed on every access so the rewriter editing `vi` stays correct). The unit downstream is still the sentence: `SentenceUnit(text, speaker, line_idx, emotion)` → `SentenceClip` carries `speaker`. `produce/casting.py` picks voices from `cast_pool` in `voice.yaml`, writes `assets/voice/<slug>/cast.json` shared by all episodes. `voice.synthesize_sentences` takes voice + rate per sentence, with a cache sidecar. The timeline adds a `between_lines` silence on speaker change; dialogue subtitles are prefixed `– `.

**Tech Stack:** Python 3.12, pydantic v2, google-cloud-texttospeech (Chirp 3: HD), ffmpeg/ffprobe qua subprocess, pytest, ruff.

Spec: `docs/superpowers/specs/2026-09-21-gems-cutout-animation-design.md` (sections 2, 3, 7).

## Global Constraints

- Documentation, comments, docstrings, error messages: Vietnamese. Variable/function/config key names: English.
- Chirp 3: HD does **not accept SSML**; limit **5000 bytes** per request (`len(text.encode("utf-8"))`); 200 requests/minute.
- Every API call wrapped in `api_retry()` (tenacity) as now.
- No `git add -A` — another session is halfway through editing `storyforge/comply/gate_script.py`, `ip_check.py`, `rewriter.py`, `ruleset.py`, `tests/test_gate_script.py`. **Don't touch those files.** Only `git add` exactly the files you changed.
- Before `pytest` in PowerShell, reload Path to get ffmpeg, and set `PYTHONUTF8=1`:
  ```powershell
  $env:PYTHONUTF8 = "1"; $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")
  ```
    Read the `skipped` count in the result — e2e skips silently when ffmpeg is missing.
- `.py` files with Vietnamese/regex: write with the Write/Edit tools, not via bash heredoc.
- Commit: write the message to a file in the scratchpad then `git commit -F <file>`.
- Old scripts (`examples/co-be-quang-khan-do.json`, `tests/regression/cases/*.json`) must load and render as before after every task.
- `ruff check storyforge/ tests/ scripts/` clean before every commit.

## File map

| File | Role |
|---|---|
| `storyforge/core/vocab.py` (new) | Script vocabulary: gender, age, personality, emotion, pose, pos, depth, motion, camera, `NARRATOR`. Depends on nothing. |
| `storyforge/ingest/script_parser.py` | `CharacterProfile`, `VoiceOverride`, `Line`, `SceneChar`, `SentenceUnit`; `Scene.effective_lines/text/units/char_ids`; `Script.characters` normalised to dict; `Script.sentence_units`, `Script.speakers`. |
| `storyforge/produce/timeline.py` | `SentenceClip.speaker/line_idx`, `Cue.speaker`, `pause_after()`. |
| `storyforge/core/config.py` | `PauseCfg.between_lines`; `VoiceSpec.rate`; `PoolVoice`, `TimbreRate`, `CastingCfg`; `VoiceConfig.narrator/cast_pool/casting`. |
| `config/voice.yaml` | narrator + cast_pool + casting + between_lines. |
| `storyforge/produce/casting.py` (new) | `VoiceChoice`, `cast_story`, `base_rate`, `line_rate`, `clamp_rate`. |
| `storyforge/produce/voice.py` | `synthesize_sentences(units, lang, cfg, out_dir, cast)`, cache sidecar `clip_is_cached`, `concat_voice` uses `pause_after`. |
| `storyforge/produce/stubs.py` | `stub_voice(units, …)`. |
| `storyforge/produce/align.py` | `split_cues` keeps `speaker`, `– ` prefix for dialogue. |
| `storyforge/produce/images.py` | `scene.char_ids`. |
| `storyforge/produce/pipeline.py` | calls casting, passes `units`/`cast`, copies `cast.json` into the work dir. |
| `tests/fixtures/lines-script.json` (new) | 3-scene script with dialogue for tests. |
| `tests/test_script_parser.py`, `tests/test_produce_pure.py`, `tests/test_casting.py` (new), `tests/test_render_e2e.py` | Tests. |
| `docs/01-SPEC.md`, `docs/DECISIONS.md` | Update steps 01/04; D-033 casting. |

---

### Task 1: Vocabulary and script model with `lines`

**Files:**
- Create: `storyforge/core/vocab.py`
- Modify: `storyforge/ingest/script_parser.py`
- Modify: `storyforge/produce/images.py:98`
- Modify: `storyforge/produce/pipeline.py:154`
- Test: `tests/test_script_parser.py`

**Interfaces:**
- Produces: `vocab.NARRATOR = "narrator"` and the vocabulary tuples; `Line(speaker, vi, en, emotion).text(lang)`; `SentenceUnit(text, speaker, line_idx, emotion)` (frozen dataclass); `Scene.effective_lines -> list[Line]`; `Scene.text(lang) -> str` (labelled `[speaker]` if the scene has dialogue); `Scene.units(lang) -> list[SentenceUnit]`; `Scene.sentences(lang) -> list[str]`; `Scene.char_ids -> list[str]`; `Script.characters: dict[str, CharacterProfile]`; `Script.sentence_units(lang) -> list[list[SentenceUnit]]`; `Script.sentences(lang)` (as before); `Script.speakers() -> list[str]` (excluding narrator, in order of appearance).

- [ ] **Step 1: Create `storyforge/core/vocab.py`**

```python
"""Script vocabulary (spec 2026-09-21-gems-cutout section 2).

The parser checks against it here. `config/animate.yaml` (stage 3) declares preset parameters
with exactly these keys — add a new value here first."""
"""

NARRATOR = "narrator"

GENDERS = ("female", "male")
AGES = ("child", "young", "adult", "elder")
PERSONALITIES = ("cheerful", "curious", "calm", "energetic", "sly", "menacing", "gentle", "grumpy")
EMOTIONS = ("neutral", "sly", "scared", "angry", "happy", "sad")
TIMBRES = ("light", "neutral", "deep")

POSES = ("standing", "walking", "sitting", "pointing", "surprised", "leaning", "lying")
POSITIONS = ("left", "center", "right")
DEPTHS = ("near", "mid", "far")
FACINGS = ("left", "right")
MOTIONS = ("idle", "bob", "enter_left", "enter_right", "exit_left", "exit_right", "lean", "shake", "hop")
CAMERAS = ("hold", "push_in", "pull_out", "pan_left", "pan_right")


def check_in(name: str, value: str, allowed: tuple[str, ...]) -> str:
    """Used in pydantic validators: the value must belong to the vocabulary."""
    if value not in allowed:
        raise ValueError(f"{name} must be one of {list(allowed)}, got {value!r}")
    return value
```

- [ ] **Step 2: Write failing tests for the parser**

Add to the end of `tests/test_script_parser.py`:

```python
def _write(tmp_path, data):
    p = tmp_path / "s.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


def _lines_script():
    return {
        "story_id": "thoai-01",
        "style_key": "textbook-2color",
        "spot_color": "#2E5FA3",
        "target_age_tier": "younger",
        "characters": {
            "red": {"name_vi": "Cô bé", "name_en": "Little Red", "gender": "female", "age": "child",
                    "personality": ["cheerful"], "look": "girl in a red headscarf"},
            "wolf": {"gender": "male", "age": "adult", "personality": ["sly", "menacing"]},
            "tree": {},
        },
        "scenes": [
            {"idx": 1, "vi": "Ngày xưa có một cô bé. Em rất ngoan.", "en": "Once. Twice.",
             "image_prompt": "p", "chars": ["red"]},
            {"idx": 2, "image_prompt": "p",
             "chars": [{"id": "red", "pos": "left"}, {"id": "wolf", "pose": "leaning", "pos": "right", "motion": "enter_right"}],
             "camera": "push_in",
             "lines": [
                 {"speaker": "narrator", "vi": "Sói cất tiếng hỏi:", "en": "The wolf asked:"},
                 {"speaker": "wolf", "vi": "Cháu đi đâu đấy? Nói đi!", "en": "Where are you going? Tell me!", "emotion": "sly"},
                 {"speaker": "red", "vi": "Cháu đi thăm bà.", "en": "To see grandma."},
             ]},
        ],
    }


def test_old_scene_is_one_narrator_line_and_plain_text(tmp_path):
    sc = load_script(_write(tmp_path, _lines_script()))
    s1 = sc.scenes[0]
    assert [line.speaker for line in s1.effective_lines] == ["narrator"]
    assert s1.text("vi") == "Ngày xưa có một cô bé. Em rất ngoan."  # no labels when there is only the narrator
    assert s1.sentences("vi") == ["Ngày xưa có một cô bé.", "Em rất ngoan."]
    assert s1.char_ids == ["red"]


def test_old_scene_lines_follow_vi_mutation(tmp_path):
    # the rewriter assigns s.vi directly; effective_lines must reflect it at once, not keep the old version
    sc = load_script(_write(tmp_path, _lines_script()))
    s1 = sc.scenes[0]
    s1.vi = "Đã viết lại."
    assert s1.text("vi") == "Đã viết lại."


def test_dialogue_scene_units_and_tagged_text(tmp_path):
    sc = load_script(_write(tmp_path, _lines_script()))
    s2 = sc.scenes[1]
    assert s2.text("vi") == "[narrator] Sói cất tiếng hỏi:\n[wolf] Cháu đi đâu đấy? Nói đi!\n[red] Cháu đi thăm bà."
    units = s2.units("vi")
    assert [(u.text, u.speaker, u.line_idx, u.emotion) for u in units] == [
        ("Sói cất tiếng hỏi:", "narrator", 0, "neutral"),
        ("Cháu đi đâu đấy?", "wolf", 1, "sly"),
        ("Nói đi!", "wolf", 1, "sly"),
        ("Cháu đi thăm bà.", "red", 2, "neutral"),
    ]
    assert s2.char_ids == ["red", "wolf"]
    assert s2.chars[1].pose == "leaning" and s2.chars[0].pose == "standing"
    assert sc.sentences("vi")[1] == [u.text for u in units]
    assert sc.speakers() == ["wolf", "red"]


def test_characters_list_normalises_to_profiles(tmp_path):
    d = _lines_script()
    d["characters"] = ["red"]
    d["scenes"] = d["scenes"][:1]
    sc = load_script(_write(tmp_path, d))
    assert list(sc.characters) == ["red"] and sc.characters["red"].gender is None
    assert sc.speakers() == []


def test_speaker_without_profile_rejected(tmp_path):
    d = _lines_script()
    d["scenes"][1]["lines"][1]["speaker"] = "tree"  # in characters but without gender/age
    with pytest.raises(ConfigError, match="tree"):
        load_script(_write(tmp_path, d))


def test_unknown_speaker_and_char_rejected(tmp_path):
    d = _lines_script()
    d["scenes"][1]["lines"][1]["speaker"] = "ghost"
    with pytest.raises(ConfigError, match="ghost"):
        load_script(_write(tmp_path, d))
    d = _lines_script()
    d["scenes"][1]["chars"].append({"id": "ghost"})
    with pytest.raises(ConfigError, match="ghost"):
        load_script(_write(tmp_path, d))


def test_vocab_enforced(tmp_path):
    d = _lines_script()
    d["scenes"][1]["chars"][1]["pose"] = "flying"
    with pytest.raises(ConfigError, match="pose"):
        load_script(_write(tmp_path, d))
    d = _lines_script()
    d["scenes"][1]["lines"][1]["emotion"] = "ecstatic"
    with pytest.raises(ConfigError, match="emotion"):
        load_script(_write(tmp_path, d))
    d = _lines_script()
    d["characters"]["wolf"]["age"] = "ancient"
    with pytest.raises(ConfigError, match="age"):
        load_script(_write(tmp_path, d))


def test_scene_with_both_lines_and_vi_rejected(tmp_path):
    d = _lines_script()
    d["scenes"][1]["vi"] = "x."
    with pytest.raises(ConfigError, match="lines"):
        load_script(_write(tmp_path, d))


def test_scene_without_lines_needs_vi(tmp_path):
    # the rewriter builds Scene(vi=..., en="") then translates → en may be empty, vi may not
    d = _lines_script()
    d["scenes"][0].pop("vi")
    with pytest.raises(ConfigError, match="vi"):
        load_script(_write(tmp_path, d))
    d = _lines_script()
    d["scenes"][0]["en"] = ""
    assert load_script(_write(tmp_path, d)).scenes[0].text("en") == ""
```

Add `import json` at the top of the test file.

- [ ] **Step 3: Run the tests, confirm failure**

Run: `pytest tests/test_script_parser.py -v`
Expected: new tests FAIL (`effective_lines`/`units` don't exist, `characters` dict rejected).

- [ ] **Step 4: Rewrite `storyforge/ingest/script_parser.py`**

Replace everything from `class Scene` up to before `def load_script` with:

```python
class VoiceOverride(BaseModel):
    """Script override of casting for one language: {"name": "vi-VN-Chirp3-HD-Puck", "rate": 0.95}."""

    model_config = ConfigDict(extra="forbid")

    name: str
    rate: float = Field(gt=0, default=1.0)


class CharacterProfile(BaseModel):
    """Character profile. A character that wants dialogue must have gender + age (for casting)."""

    model_config = ConfigDict(extra="forbid")

    name_vi: str | None = None
    name_en: str | None = None
    gender: str | None = None
    age: str | None = None
    personality: list[str] = []
    look: str | None = None
    voice: dict[str, VoiceOverride] | None = None  # lang → override

    @field_validator("gender")
    @classmethod
    def _gender(cls, v):
        return None if v is None else vocab.check_in("gender", v, vocab.GENDERS)

    @field_validator("age")
    @classmethod
    def _age(cls, v):
        return None if v is None else vocab.check_in("age", v, vocab.AGES)

    @field_validator("personality")
    @classmethod
    def _personality(cls, v):
        return [vocab.check_in("personality", p, vocab.PERSONALITIES) for p in v]

    @property
    def can_speak(self) -> bool:
        return self.gender is not None and self.age is not None


class Line(BaseModel):
    """One line — by the narrator or a character."""

    model_config = ConfigDict(extra="forbid")

    speaker: str = vocab.NARRATOR
    vi: str
    en: str
    emotion: str = "neutral"

    @field_validator("emotion")
    @classmethod
    def _emotion(cls, v):
        return vocab.check_in("emotion", v, vocab.EMOTIONS)

    def text(self, lang: Lang) -> str:
        return getattr(self, lang)


class SceneChar(BaseModel):
    """A character in a scene: pose, position, motion (gems-cutout). A bare string = id only."""

    model_config = ConfigDict(extra="forbid")

    id: str
    pose: str = "standing"
    pos: str = "center"
    depth: str = "mid"
    motion: str | None = None
    facing: str | None = None

    @field_validator("pose")
    @classmethod
    def _pose(cls, v):
        return vocab.check_in("pose", v, vocab.POSES)

    @field_validator("pos")
    @classmethod
    def _pos(cls, v):
        return vocab.check_in("pos", v, vocab.POSITIONS)

    @field_validator("depth")
    @classmethod
    def _depth(cls, v):
        return vocab.check_in("depth", v, vocab.DEPTHS)

    @field_validator("motion")
    @classmethod
    def _motion(cls, v):
        return None if v is None else vocab.check_in("motion", v, vocab.MOTIONS)

    @field_validator("facing")
    @classmethod
    def _facing(cls, v):
        return None if v is None else vocab.check_in("facing", v, vocab.FACINGS)


@dataclass(frozen=True)
class SentenceUnit:
    """A split sentence with its speaker — the unit for TTS, timeline, subtitles, lip-sync."""

    text: str
    speaker: str
    line_idx: int  # 0-based within the scene
    emotion: str


class Scene(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idx: int = Field(ge=1)
    # Old format: plain narration. Dialogue format: `lines`, then vi/en are left empty.
    vi: str = ""
    en: str = ""
    image_prompt: str = ""  # textbook-2color
    background: str | None = None  # gems-cutout
    chars: list[str | SceneChar] = []
    camera: str | None = None
    lines: list[Line] = []

    @field_validator("chars")
    @classmethod
    def _chars(cls, v):
        return [SceneChar(id=c) if isinstance(c, str) else c for c in v]

    @field_validator("camera")
    @classmethod
    def _camera(cls, v):
        return None if v is None else vocab.check_in("camera", v, vocab.CAMERAS)

    @model_validator(mode="after")
    def _lines_xor_text(self):
        if self.lines and (self.vi or self.en):
            raise ValueError("a scene with `lines` must not have scene-level `vi`/`en`")
        if not self.lines and not self.vi:
            # en may be empty: the rewriter builds a new scene with vi then translates
            raise ValueError("a scene must have `lines` or `vi`")
        return self

    @property
    def effective_lines(self) -> list[Line]:
        """Recomputed on every call: the rewriter assigns `scene.vi` directly, and that version must be what is seen."""
        if self.lines:
            if self.vi or self.en:
                # the old rewriter just wrote vi/en onto a scene with lines — must not silently pick one side
                raise ConfigError(
                    f"scene {self.idx} has both `lines` and `vi`/`en` — rewriter doesn't support lines yet (stage 4)"
                )
            return self.lines
        return [Line(vi=self.vi, en=self.en)]

    @property
    def char_ids(self) -> list[str]:
        return [c.id for c in self.chars]

    @property
    def has_dialogue(self) -> bool:
        return any(line.speaker != vocab.NARRATOR for line in self.effective_lines)

    def text(self, lang: Lang) -> str:
        """Text for G0/rewriter. With dialogue → each line has a `[speaker]` label so the rubric knows who speaks."""
        lines = self.effective_lines
        if not self.has_dialogue:
            return " ".join(line.text(lang) for line in lines)
        return "\n".join(f"[{line.speaker}] {line.text(lang)}" for line in lines)

    def units(self, lang: Lang) -> list[SentenceUnit]:
        out: list[SentenceUnit] = []
        for i, line in enumerate(self.effective_lines):
            for s in split_sentences(line.text(lang)):
                out.append(SentenceUnit(s, line.speaker, i, line.emotion))
        return out

    def sentences(self, lang: Lang) -> list[str]:
        return [u.text for u in self.units(lang)]
```

Edit `class Script`:

```python
class Script(BaseModel):
    model_config = ConfigDict(extra="forbid")

    story_id: str
    # Derived from story_id by default: "tam-cam-01" -> "tam-cam". State it if different.
    tale_slug: str | None = None
    style_key: str
    spot_color: str
    palette_key: str | None = None  # gems-cutout (stage 2)
    target_age_tier: Literal["younger", "older"]
    # list[str] (old) or dict id → profile; normalised to dict
    characters: list[str] | dict[str, CharacterProfile]
    scenes: list[Scene] = Field(min_length=1)
    publish: PublishMeta | None = None

    @field_validator("spot_color")
    @classmethod
    def _hex(cls, v: str) -> str:
        if not HEX_RE.match(v):
            raise ValueError(f"spot_color must be #RRGGBB, got {v!r}")
        return v.upper()

    @field_validator("characters")
    @classmethod
    def _profiles(cls, v):
        if isinstance(v, list):
            return {c: CharacterProfile() for c in v}
        return v

    @field_validator("scenes")
    @classmethod
    def _idx_contiguous(cls, scenes: list[Scene]) -> list[Scene]:
        got = [s.idx for s in scenes]
        want = list(range(1, len(scenes) + 1))
        if got != want:
            raise ValueError(f"scenes.idx must be 1..{len(scenes)} consecutive, got {got}")
        return scenes

    @model_validator(mode="after")
    def _refs_exist(self):
        for s in self.scenes:
            for cid in s.char_ids:
                if cid not in self.characters:
                    raise ValueError(f"scene {s.idx}: chars has {cid!r} not declared in characters")
            for line in s.lines:
                if line.speaker == vocab.NARRATOR:
                    continue
                prof = self.characters.get(line.speaker)
                if prof is None:
                    raise ValueError(f"scene {s.idx}: speaker {line.speaker!r} not declared in characters")
                if not prof.can_speak:
                    raise ValueError(
                        f"scene {s.idx}: speaker {line.speaker!r} lacks gender/age in characters — needed for voice casting"
                    )
        return self

    @property
    def slug(self) -> str:
        if self.tale_slug:
            return self.tale_slug
        return re.sub(r"-\d+$", "", self.story_id)

    @property
    def chapter(self) -> str:
        """Episode number = numeric suffix of story_id, kept as a string ("01") — folder out/renders/<slug>/<chapter>/.
            No numeric suffix (a regression case like "tam-cam-raw") → "01"."""
        m = re.search(r"-(\d+)$", self.story_id)
        return m.group(1) if m else "01"

    def sentence_units(self, lang: Lang) -> list[list[SentenceUnit]]:
        """Sentences with speaker per scene, in the same order as `scenes`."""
        out = [s.units(lang) for s in self.scenes]
        empty = [s.idx for s, ss in zip(self.scenes, out) if not ss]
        if empty:
            raise ConfigError(f"scenes {empty} have no sentence for lang={lang!r}")
        return out

    def sentences(self, lang: Lang) -> list[list[str]]:
        """Text only — for G0 and places that don't need the speaker."""
        return [[u.text for u in units] for units in self.sentence_units(lang)]

    def speakers(self) -> list[str]:
        """Characters with dialogue, in order of first appearance. Excludes the narrator."""
        seen: list[str] = []
        for s in self.scenes:
            for line in s.lines:
                if line.speaker != vocab.NARRATOR and line.speaker not in seen:
                    seen.append(line.speaker)
        return seen
```

Edit the imports at the top of the file:

```python
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from storyforge.core import vocab
from storyforge.core.config import HEX_RE, ConfigError
```

Note: `ConfigError` is a `RuntimeError`, not a `ValueError` → pydantic does **not** wrap it; use `ValueError` in validators, only `effective_lines` (outside validators) raises `ConfigError`.

- [ ] **Step 5: Fix the two places using `chars`/`characters`**

`storyforge/produce/images.py` line 98: `for ch in scene.chars:` → `for ch in scene.char_ids:`.

`storyforge/produce/pipeline.py` line 154: `chars.build_sheets(tale, script.characters, …)` → `chars.build_sheets(tale, list(script.characters), …)`.

- [ ] **Step 6: Run all parser + images + regression tests**

Run: `pytest tests/test_script_parser.py tests/test_images_g1.py tests/test_regression_cases.py tests/test_produce_pure.py -v`
Expected: all PASS (old scripts still load; `set(script.characters)` in test_images_g1 is the set of dict keys).

- [ ] **Step 7: ruff + commit**

```bash
ruff check storyforge/ tests/
git add storyforge/core/vocab.py storyforge/ingest/script_parser.py storyforge/produce/images.py storyforge/produce/pipeline.py tests/test_script_parser.py
git commit -F <msg>   # "Scripts with lines/speaker; character profiles; gems-cutout vocabulary — backward compatible"
```

---

### Task 2: Speaker-aware timeline; `between_lines` silence

**Files:**
- Modify: `storyforge/produce/timeline.py`
- Modify: `storyforge/core/config.py:221-226` (`PauseCfg`)
- Modify: `storyforge/produce/voice.py:183-227` (`concat_voice`)
- Modify: `config/voice.yaml` (section `pauses`)
- Test: `tests/test_produce_pure.py`

**Interfaces:**
- Consumes: `vocab.NARRATOR`.
- Produces: `SentenceClip(scene_idx, sent_idx, text, duration_s, path, speaker="narrator", line_idx=0)`; `Cue(scene_idx, sent_idx, text, start_s, end_s, speaker="narrator")`; `pause_after(clip, nxt, pauses) -> float`; `PauseCfg.between_lines`.

- [ ] **Step 1: Failing test**

Add to `tests/test_produce_pure.py` after `test_plan_timeline_positions_and_total`:

```python
def test_plan_timeline_pauses_between_speakers():
    P2 = PauseCfg(between_sentences=0.3, between_lines=0.6, between_scenes=1.0, lead_in=0.5, tail=1.0)
    clips = [
        SentenceClip(1, 0, "Sói hỏi:", 1.0, Path("a.wav")),
        SentenceClip(1, 1, "Đi đâu?", 1.0, Path("b.wav"), speaker="wolf", line_idx=1),
        SentenceClip(1, 2, "Nói đi!", 1.0, Path("c.wav"), speaker="wolf", line_idx=1),
        SentenceClip(1, 3, "Thăm bà.", 1.0, Path("d.wav"), speaker="red", line_idx=2),
    ]
    tl = plan_timeline(clips, P2)
    starts = [c.start_s for c in tl.cues]
    assert starts == pytest.approx([0.5, 2.1, 3.4, 5.0])  # speaker change → 0.6; same speaker → 0.3
    assert [c.speaker for c in tl.cues] == ["narrator", "wolf", "wolf", "red"]
    assert tl.total_s == pytest.approx(7.0)


def test_pause_after_rules():
    from storyforge.produce.timeline import pause_after

    P2 = PauseCfg(between_sentences=0.3, between_lines=0.6, between_scenes=1.0, lead_in=0.5, tail=1.0)
    a = SentenceClip(1, 0, "x.", 1.0, Path("a"))
    b = SentenceClip(1, 1, "y.", 1.0, Path("b"), speaker="wolf")
    c = SentenceClip(2, 0, "z.", 1.0, Path("c"), speaker="wolf")
    assert pause_after(a, b, P2) == 0.6
    assert pause_after(b, c, P2) == 1.0
    assert pause_after(c, None, P2) == 1.0
    assert pause_after(a, a, P2) == 0.3


def test_pause_cfg_between_lines_defaults():
    assert PauseCfg(between_sentences=0.3, between_scenes=1.0, lead_in=0.5, tail=1.0).between_lines == 0.45
    assert load_voice().pauses.between_lines > 0
```

- [ ] **Step 2: Run, confirm failure**

Run: `pytest tests/test_produce_pure.py -k "timeline or pause" -v`
Expected: FAIL (`speaker` is not a parameter; no `between_lines`).

- [ ] **Step 3: Edit `PauseCfg`** in `storyforge/core/config.py`:

```python
class PauseCfg(StrictModel):
    between_sentences: float = Field(ge=0)
    between_lines: float = Field(ge=0, default=0.45)  # speaker change within one scene
    between_scenes: float = Field(ge=0)
    lead_in: float = Field(ge=0)
    tail: float = Field(ge=0)
```

In `config/voice.yaml`, section `pauses`, add the line `between_lines: 0.45   # speaker change` after `between_sentences`.

- [ ] **Step 4: Edit `storyforge/produce/timeline.py`**

```python
from storyforge.core import vocab
from storyforge.core.config import PauseCfg


@dataclass(frozen=True)
class SentenceClip:
    scene_idx: int  # 1-based, follows Scene.idx
    sent_idx: int  # 0-based within the scene
    text: str
    duration_s: float  # read with ffprobe, not estimated
    path: Path
    speaker: str = vocab.NARRATOR
    line_idx: int = 0  # 0-based within the scene


@dataclass(frozen=True)
class Cue:
    scene_idx: int
    sent_idx: int
    text: str
    start_s: float
    end_s: float
    speaker: str = vocab.NARRATOR


def pause_after(clip: SentenceClip, nxt: SentenceClip | None, pauses: PauseCfg) -> float:
    """Silence inserted AFTER `clip`. One single place decides, shared by timeline and concat."""
    if nxt is None:
        return pauses.tail
    if nxt.scene_idx != clip.scene_idx:
        return pauses.between_scenes
    if nxt.speaker != clip.speaker:
        return pauses.between_lines
    return pauses.between_sentences
```

`plan_timeline` replaces the loop:

```python
    for i, clip in enumerate(clips):
        cues.append(Cue(clip.scene_idx, clip.sent_idx, clip.text, t, t + clip.duration_s, clip.speaker))
        t += clip.duration_s
        nxt = clips[i + 1] if i + 1 < len(clips) else None
        pad = pause_after(clip, nxt, pauses)
        if nxt is not None and nxt.scene_idx != clip.scene_idx:
            scene_starts[nxt.scene_idx] = t + pad / 2
        t += pad
```

- [ ] **Step 5: `concat_voice` uses `pause_after`** — in `storyforge/produce/voice.py` replace the block:

```python
        nxt = clips[i + 1] if i + 1 < len(clips) else None
        if nxt is None:
            pad = pauses.tail
        elif nxt.scene_idx == clip.scene_idx:
            pad = pauses.between_sentences
        else:
            pad = pauses.between_scenes
```
with
```python
        nxt = clips[i + 1] if i + 1 < len(clips) else None
        pad = pause_after(clip, nxt, pauses)
```
and import `pause_after` from `storyforge.produce.timeline`.

- [ ] **Step 6: Run the tests**

Run: `pytest tests/test_produce_pure.py tests/test_publish.py -v`
Expected: PASS (old test `test_plan_timeline_positions_and_total` unchanged since every clip is narrator).

- [ ] **Step 7: ruff + commit**

```bash
ruff check storyforge/ tests/
git add storyforge/produce/timeline.py storyforge/core/config.py storyforge/produce/voice.py config/voice.yaml tests/test_produce_pure.py
git commit -F <msg>   # "Timeline carries speaker; between_lines silence on speaker change; shared pause_after"
```

---

### Task 3: `voice.yaml` — narrator, cast_pool, casting

**Files:**
- Modify: `storyforge/core/config.py:211-249`
- Modify: `config/voice.yaml`
- Modify: `storyforge/produce/voice.py:144-158` (where `voice_cfg.speaking_rate` is read, temporary)
- Test: `tests/test_produce_pure.py`

**Interfaces:**
- Produces: `VoiceSpec(language_code, name, rate=1.0)`; `PoolVoice(name, gender, timbre)`; `TimbreRate(timbre=None, rate=0.0)`; `CastingCfg(age, personality, emotion, rate_clamp, reuse_rate_offset)`; `VoiceConfig.narrator: dict[str, VoiceSpec]`, `.cast_pool: dict[str, list[PoolVoice]]`, `.casting: CastingCfg`, `.voice(lang) -> VoiceSpec` (= narrator), `.pool(lang) -> list[PoolVoice]`.
- Remove: `VoiceConfig.voices`, `VoiceConfig.speaking_rate`.

- [ ] **Step 1: Failing test** — add to `tests/test_produce_pure.py`:

```python
def test_voice_config_narrator_pool_casting():
    v = load_voice()
    assert v.voice("vi").name.endswith("Aoede") and v.voice("vi").rate == 1.0
    names = {p.name for p in v.pool("vi")}
    assert v.voice("vi").name not in names  # the narrator is not in the pool
    assert {p.gender for p in v.pool("vi")} == {"female", "male"}
    assert set(v.casting.age) == {"child", "young", "adult", "elder"}
    assert set(v.casting.emotion) >= {"neutral", "sly", "scared", "angry", "happy", "sad"}
    assert v.casting.rate_clamp == (0.8, 1.2)
    with pytest.raises(ConfigError, match="lang"):
        v.voice("fr")
```

- [ ] **Step 2: Run, confirm failure**

Run: `pytest tests/test_produce_pure.py -k voice_config -v`
Expected: FAIL (`pool`/`casting` don't exist).

- [ ] **Step 3: Edit `storyforge/core/config.py`** — replace the block from `class VoiceSpec` to the end of `class VoiceConfig`:

```python
class VoiceSpec(StrictModel):
    language_code: str
    name: str
    rate: float = Field(gt=0, default=1.0)


class PoolVoice(StrictModel):
    """One voice in the character casting pool."""

    name: str
    gender: str
    timbre: str

    @field_validator("gender")
    @classmethod
    def _gender(cls, v):
        return vocab.check_in("gender", v, vocab.GENDERS)

    @field_validator("timbre")
    @classmethod
    def _timbre(cls, v):
        return vocab.check_in("timbre", v, vocab.TIMBRES)


class TimbreRate(StrictModel):
    timbre: str | None = None  # preferred timbre
    rate: float = 0.0  # added to speaking_rate

    @field_validator("timbre")
    @classmethod
    def _timbre(cls, v):
        return None if v is None else vocab.check_in("timbre", v, vocab.TIMBRES)


class CastingCfg(StrictModel):
    age: dict[str, TimbreRate]
    personality: dict[str, TimbreRate]
    emotion: dict[str, float]
    rate_clamp: tuple[float, float]
    reuse_rate_offset: float = Field(ge=0, default=0.05)

    @model_validator(mode="after")
    def _covers_vocab(self):
        for name, keys, allowed in (
            ("age", self.age, vocab.AGES),
            ("personality", self.personality, vocab.PERSONALITIES),
            ("emotion", self.emotion, vocab.EMOTIONS),
        ):
            missing = set(allowed) - set(keys)
            extra = set(keys) - set(allowed)
            if missing or extra:
                raise ValueError(f"casting.{name}: missing {sorted(missing)}, extra {sorted(extra)}")
        lo, hi = self.rate_clamp
        if not 0 < lo < hi:
            raise ValueError(f"casting.rate_clamp must satisfy 0 < lo < hi, got {self.rate_clamp}")
        return self


class VoiceLimits(StrictModel):
    max_request_bytes: int = Field(gt=0)
    requests_per_minute: int = Field(gt=0)


class PauseCfg(StrictModel):
    between_sentences: float = Field(ge=0)
    between_lines: float = Field(ge=0, default=0.45)  # speaker change within one scene
    between_scenes: float = Field(ge=0)
    lead_in: float = Field(ge=0)
    tail: float = Field(ge=0)


class VoiceStubCfg(StrictModel):
    chars_per_second: float = Field(gt=0)
    min_sentence_s: float = Field(gt=0)


class VoiceConfig(StrictModel):
    version: int
    provider: str
    narrator: dict[str, VoiceSpec]  # lang → narrator voice, fixed start to end
    cast_pool: dict[str, list[PoolVoice]] = {}  # lang → character voices
    casting: CastingCfg
    sample_rate_hz: int = Field(gt=0)
    limits: VoiceLimits
    pauses: PauseCfg
    stub: VoiceStubCfg

    def voice(self, lang: str) -> VoiceSpec:
        """The narrator voice."""
        if lang not in self.narrator:
            raise ConfigError(
                f"voice.yaml has no narrator voice for lang={lang!r}; available: {list(self.narrator)}"
            )
        return self.narrator[lang]

    def pool(self, lang: str) -> list[PoolVoice]:
        pool = self.cast_pool.get(lang, [])
        nar = self.voice(lang).name
        return [p for p in pool if p.name != nar]
```

Fix the imports at the top of `config.py` (line 21 currently only has `field_validator`):

```python
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from storyforge.core import vocab
```

- [ ] **Step 4: Rewrite `config/voice.yaml`**

```yaml
# Dubbing — see docs/01-SPEC.md step 04, DECISIONS.md D-013 and D-033
version: 2

provider: google_chirp3_hd

# Chirp 3: HD does not accept SSML. Send plain text per sentence; silences are inserted by
# ffmpeg when concatenating WAVs (D-013). No pitch — age/personality come only from voice choice + rate.

# Narrator: one fixed voice from start to end, NOT in the character pool.
narrator:
  vi: {language_code: vi-VN, name: vi-VN-Chirp3-HD-Aoede, rate: 1.0}
  en: {language_code: en-US, name: en-US-Chirp3-HD-Aoede, rate: 1.0}

# Character voice pool. timbre: light | neutral | deep — assigned after listening, edit freely.
cast_pool:
  vi:
    - {name: vi-VN-Chirp3-HD-Leda,   gender: female, timbre: light}
    - {name: vi-VN-Chirp3-HD-Zephyr, gender: female, timbre: light}
    - {name: vi-VN-Chirp3-HD-Kore,   gender: female, timbre: neutral}
    - {name: vi-VN-Chirp3-HD-Puck,   gender: male,   timbre: light}
    - {name: vi-VN-Chirp3-HD-Fenrir, gender: male,   timbre: neutral}
    - {name: vi-VN-Chirp3-HD-Orus,   gender: male,   timbre: deep}
    - {name: vi-VN-Chirp3-HD-Charon, gender: male,   timbre: deep}
  en:
    - {name: en-US-Chirp3-HD-Leda,   gender: female, timbre: light}
    - {name: en-US-Chirp3-HD-Zephyr, gender: female, timbre: light}
    - {name: en-US-Chirp3-HD-Kore,   gender: female, timbre: neutral}
    - {name: en-US-Chirp3-HD-Puck,   gender: male,   timbre: light}
    - {name: en-US-Chirp3-HD-Fenrir, gender: male,   timbre: neutral}
    - {name: en-US-Chirp3-HD-Orus,   gender: male,   timbre: deep}
    - {name: en-US-Chirp3-HD-Charon, gender: male,   timbre: deep}

# Casting: (gender, age, personality) → voice + rate. Algorithm in produce/casting.py.
casting:
  age:
    child: {timbre: light,   rate: 0.08}
    young: {timbre: neutral, rate: 0.0}
    adult: {timbre: neutral, rate: 0.0}
    elder: {timbre: deep,    rate: -0.10}
  personality:
    energetic: {rate: 0.05}
    calm:      {rate: -0.05}
    menacing:  {timbre: deep, rate: -0.05}
    sly:       {rate: -0.03}
    cheerful:  {rate: 0.03}
    grumpy:    {timbre: deep, rate: -0.03}
    gentle:    {rate: -0.02}
    curious:   {rate: 0.02}
  emotion:                      # per line, only changes rate
    neutral: 0.0
    sly: -0.03
    scared: 0.06
    angry: 0.04
    happy: 0.03
    sad: -0.05
  rate_clamp: [0.8, 1.2]
  reuse_rate_offset: 0.05       # pool exhausted → reuse a voice, shifting rate to stay distinct

sample_rate_hz: 24000

limits:
  max_request_bytes: 5000     # BYTES, not characters — Vietnamese is multi-byte
  requests_per_minute: 200

# Silences inserted when concatenating sentences (seconds)
pauses:
  between_sentences: 0.35
  between_lines: 0.45         # speaker change within one scene
  between_scenes: 0.8
  lead_in: 0.5                # silence at video start
  tail: 1.0                   # silence at video end

# Stub: estimated duration when there is no API key
stub:
  chars_per_second: 14
  min_sentence_s: 1.0
```

- [ ] **Step 5: Temporary patch to `voice.py`** so imports still run: in `synthesize_sentences` replace `speaking_rate=voice_cfg.speaking_rate` with `speaking_rate=spec.rate`. (Task 5 rewrites this function entirely.)

- [ ] **Step 6: Run the tests**

Run: `pytest tests/test_produce_pure.py tests/test_render_e2e.py -v`
Expected: PASS; e2e stub still runs (doesn't read the pool).

- [ ] **Step 7: ruff + commit**

```bash
git add storyforge/core/config.py config/voice.yaml storyforge/produce/voice.py tests/test_produce_pure.py
git commit -F <msg>   # "voice.yaml v2: fixed narrator, cast_pool, casting table"
```

---

### Task 4: `produce/casting.py` — deterministic voice selection

**Files:**
- Create: `storyforge/produce/casting.py`
- Test: `tests/test_casting.py`

**Interfaces:**
- Consumes: `Script.speakers()`, `Script.characters[id]` (`CharacterProfile`), `VoiceConfig.pool(lang)`, `.voice(lang)`, `.casting`.
- Produces:
  - `VoiceChoice(language_code: str, name: str, rate: float)` frozen dataclass.
  - `clamp_rate(rate, cfg: CastingCfg) -> float`
  - `base_rate(profile, cfg) -> float`
  - `line_rate(base, emotion, cfg) -> float`
    - `cast_story(script, lang, voice_cfg, cast_path: Path) -> dict[str, VoiceChoice]` (reads/writes `cast_path`, outer key is lang).
  - `narrator_choice(voice_cfg, lang) -> VoiceChoice`

- [ ] **Step 1: Failing test** — create `tests/test_casting.py`:

```python
"""Voice casting: deterministic, hard gender, no duplicates while the pool lasts, cast.json stable across two episodes."""

import json

import pytest

from storyforge.core.config import ConfigError, load_voice
from storyforge.ingest.script_parser import Script
from storyforge.produce import casting


def _script(story_id="thoai-01", chars=None, speakers=("wolf", "red")):
    chars = chars or {
        "red": {"gender": "female", "age": "child", "personality": ["cheerful"]},
        "wolf": {"gender": "male", "age": "adult", "personality": ["sly", "menacing"]},
        "granny": {"gender": "female", "age": "elder", "personality": ["gentle"]},
        "hunter": {"gender": "male", "age": "adult", "personality": ["calm"]},
        "bird": {"gender": "female", "age": "young", "personality": ["energetic"]},
        "fox": {"gender": "female", "age": "adult", "personality": ["sly"]},
    }
    lines = [{"speaker": s, "vi": f"{s} nói.", "en": f"{s} says."} for s in speakers]
    return Script.model_validate({
        "story_id": story_id, "style_key": "textbook-2color", "spot_color": "#2E5FA3",
        "target_age_tier": "younger", "characters": chars,
        "scenes": [{"idx": 1, "image_prompt": "p", "lines": lines}],
    })


def test_cast_is_deterministic_and_gender_hard(tmp_path):
    v = load_voice()
    a = casting.cast_story(_script(), "vi", v, tmp_path / "cast.json")
    b = casting.cast_story(_script(), "vi", v, tmp_path / "cast2.json")
    assert a == b
    pool = {p.name: p for p in v.pool("vi")}
    assert pool[a["wolf"].name].gender == "male" and pool[a["red"].name].gender == "female"
    assert a["wolf"].name != a["red"].name
    assert a["red"].language_code == "vi-VN"


def test_timbre_preference_and_rate():
    v = load_voice()
    red = _script().characters["red"]  # child + cheerful → light, rate 1 + 0.08 + 0.03
    assert casting.base_rate(red, v.casting) == pytest.approx(1.11)
    wolf = _script().characters["wolf"]  # adult sly menacing → 1 - 0.03 - 0.05
    assert casting.base_rate(wolf, v.casting) == pytest.approx(0.92)
    assert casting.line_rate(1.15, "scared", v.casting) == 1.2  # upper clamp
    assert casting.line_rate(0.85, "sad", v.casting) == 0.8  # lower clamp
    assert casting.line_rate(1.0, "neutral", v.casting) == 1.0


def test_pool_exhaustion_reuses_with_rate_offset(tmp_path):
    v = load_voice()
    fem = [p.name for p in v.pool("vi") if p.gender == "female"]
    # 4 female characters, vi female pool has 3 voices → the 4th reuses, rate shifted
    sc = _script(speakers=("red", "granny", "bird", "fox"))
    cast = casting.cast_story(sc, "vi", v, tmp_path / "cast.json")
    names = [cast[s].name for s in ("red", "granny", "bird", "fox")]
    assert len(set(names[:3])) == 3 and set(names[:3]) <= set(fem)
    assert names[3] in names[:3]
    twin = [s for s in ("red", "granny", "bird") if cast[s].name == names[3]][0]
    assert cast["fox"].rate != cast[twin].rate


def test_cast_json_is_stable_across_chapters_and_adds_new(tmp_path):
    v = load_voice()
    p = tmp_path / "cast.json"
    first = casting.cast_story(_script("t-01", speakers=("wolf",)), "vi", v, p)
    second = casting.cast_story(_script("t-02", speakers=("red", "wolf")), "vi", v, p)
    assert second["wolf"] == first["wolf"]
    data = json.loads(p.read_text(encoding="utf-8"))
    assert set(data["vi"]) == {"wolf", "red"}
    # another language writes into the same file, without removing vi
    casting.cast_story(_script("t-02", speakers=("red", "wolf")), "en", v, p)
    data = json.loads(p.read_text(encoding="utf-8"))
    assert set(data) == {"vi", "en"} and data["en"]["wolf"]["language_code"] == "en-US"


def test_explicit_voice_override(tmp_path):
    v = load_voice()
    sc = _script(chars={"wolf": {"gender": "male", "age": "adult",
                                 "voice": {"vi": {"name": "vi-VN-Chirp3-HD-Puck", "rate": 0.95}}}},
                 speakers=("wolf",))
    cast = casting.cast_story(sc, "vi", v, tmp_path / "cast.json")
    assert cast["wolf"] == casting.VoiceChoice("vi-VN", "vi-VN-Chirp3-HD-Puck", 0.95)


def test_no_pool_for_gender_is_config_error(tmp_path):
    v = load_voice().model_copy(update={"cast_pool": {"vi": [p for p in load_voice().cast_pool["vi"] if p.gender == "male"]}})
    with pytest.raises(ConfigError, match="female"):
        casting.cast_story(_script(speakers=("red",)), "vi", v, tmp_path / "cast.json")


def test_narrator_choice():
    v = load_voice()
    n = casting.narrator_choice(v, "vi")
    assert n.name == v.voice("vi").name and n.rate == 1.0
```

- [ ] **Step 2: Run, confirm failure**

Run: `pytest tests/test_casting.py -v`
Expected: FAIL `ModuleNotFoundError: storyforge.produce.casting`.

- [ ] **Step 3: Create `storyforge/produce/casting.py`**

```python
"""Character voice casting — deterministic, from the pool in voice.yaml (DECISIONS.md D-033).

The narrator has a fixed voice outside the pool. Each character with dialogue is assigned a voice by
(hard gender, timbre preferred by age/personality) and a base speaking_rate; each dialogue line adds
emotion and clamps into rate_clamp.

The result is written to assets/voice/<slug>/cast.json, shared by all episodes of the story: a character
that already has a voice keeps it, new characters are appended — voices don't change between episodes 01 and 02.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from storyforge.core.config import CastingCfg, ConfigError, PoolVoice, VoiceConfig
from storyforge.ingest.script_parser import CharacterProfile, Script


@dataclass(frozen=True)
class VoiceChoice:
    language_code: str
    name: str
    rate: float


def clamp_rate(rate: float, cfg: CastingCfg) -> float:
    lo, hi = cfg.rate_clamp
    return round(min(hi, max(lo, rate)), 3)


def base_rate(profile: CharacterProfile, cfg: CastingCfg) -> float:
    """1.0 + age.rate + Σ personality.rate, clamped into rate_clamp."""
    r = 1.0 + cfg.age[profile.age].rate + sum(cfg.personality[p].rate for p in profile.personality)
    return clamp_rate(r, cfg)


def line_rate(base: float, emotion: str, cfg: CastingCfg) -> float:
    return clamp_rate(base + cfg.emotion[emotion], cfg)


def narrator_choice(voice_cfg: VoiceConfig, lang: str) -> VoiceChoice:
    spec = voice_cfg.voice(lang)
    return VoiceChoice(spec.language_code, spec.name, spec.rate)


def _score(pv: PoolVoice, profile: CharacterProfile, cfg: CastingCfg) -> int:
    s = 0
    if cfg.age[profile.age].timbre == pv.timbre:
        s += 2
    s += sum(1 for p in profile.personality if cfg.personality[p].timbre == pv.timbre)
    return s


def _pick(profile: CharacterProfile, lang: str, voice_cfg: VoiceConfig, used: dict[str, int]) -> VoiceChoice:
    """`used`: voice name → number of characters that already use it in the story (all episodes)."""
    cfg = voice_cfg.casting
    pool = [p for p in voice_cfg.pool(lang) if p.gender == profile.gender]
    if not pool:
        raise ConfigError(f"voice.yaml: cast_pool[{lang!r}] has no voice of gender={profile.gender!r}")
    # stable sort: equal scores keep yaml order
    ranked = sorted(pool, key=lambda p: -_score(p, profile, cfg))
    rate = base_rate(profile, cfg)
    free = [p for p in ranked if p.name not in used]
    if free:
        pick = free[0]
    else:
        pick = ranked[0]
        n = used[pick.name]  # n-th reuse → rate shift with alternating sign: +, -, +2, -2, …
        sign = 1 if n % 2 == 1 else -1
        rate = clamp_rate(rate + sign * cfg.reuse_rate_offset * ((n + 1) // 2), cfg)
    lc = voice_cfg.voice(lang).language_code
    return VoiceChoice(lc, pick.name, rate)


def _load(path: Path) -> dict[str, dict[str, dict]]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def cast_story(script: Script, lang: str, voice_cfg: VoiceConfig, cast_path: Path) -> dict[str, VoiceChoice]:
    """Assign voices to every character with dialogue; reads/writes cast_path (outer key = lang)."""
    data = _load(cast_path)
    section = data.setdefault(lang, {})
    cast: dict[str, VoiceChoice] = {k: VoiceChoice(**v) for k, v in section.items()}
    used: dict[str, int] = {}
    for c in cast.values():
        used[c.name] = used.get(c.name, 0) + 1

    for speaker in script.speakers():
        if speaker in cast:
            continue
        prof = script.characters[speaker]
        if prof.voice and lang in prof.voice:
            ov = prof.voice[lang]
            choice = VoiceChoice(voice_cfg.voice(lang).language_code, ov.name, ov.rate)
        else:
            choice = _pick(prof, lang, voice_cfg, used)
        cast[speaker] = choice
        used[choice.name] = used.get(choice.name, 0) + 1

    section.clear()
    section.update({k: asdict(v) for k, v in cast.items()})
    cast_path.parent.mkdir(parents=True, exist_ok=True)
    cast_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return cast
```

- [ ] **Step 4: Run the tests**

Run: `pytest tests/test_casting.py -v`
Expected: PASS 7 tests. If `test_pool_exhaustion` fails because the vi female pool has ≠ 3 voices, fix the test to the real number of female voices in `voice.yaml` (the test reads `fem` from config, only needs more female characters than len(fem)).

- [ ] **Step 5: ruff + commit**

```bash
git add storyforge/produce/casting.py tests/test_casting.py
git commit -F <msg>   # "produce/casting: deterministic voice choice by gender/age/personality, cast.json shared by all episodes"
```

---

### Task 5: TTS synthesis and stubs by `SentenceUnit` + cast; cache sidecar

**Files:**
- Modify: `storyforge/produce/voice.py:144-181`
- Modify: `storyforge/produce/stubs.py:102-113`
- Test: `tests/test_produce_pure.py`

**Interfaces:**
- Consumes: `SentenceUnit`, `VoiceChoice`, `casting.narrator_choice`, `casting.line_rate`.
- Produces:
  - `voice.synthesize_sentences(units: list[list[SentenceUnit]], lang, voice_cfg, out_dir, cast: dict[str, VoiceChoice]) -> list[SentenceClip]`
  - `voice.clip_meta(text, choice_name, rate, sample_rate_hz) -> dict`
  - `voice.clip_is_cached(wav: Path, meta: dict) -> bool`
  - `stubs.stub_voice(units: list[list[SentenceUnit]], voice_cfg, out_dir) -> list[SentenceClip]`
    - WAV filenames unchanged: `<scene:02d>-<sent:02d>.wav`, sidecar `<…>.json`.

- [ ] **Step 1: Failing test** — add to `tests/test_produce_pure.py`:

```python
def _units():
    from storyforge.ingest.script_parser import SentenceUnit

    return [
        [SentenceUnit("Ngày xưa.", "narrator", 0, "neutral")],
        [SentenceUnit("Sói hỏi:", "narrator", 0, "neutral"),
         SentenceUnit("Đi đâu?", "wolf", 1, "sly"),
         SentenceUnit("Thăm bà.", "red", 2, "happy")],
    ]


@pytest.mark.skipif(shutil.which("ffprobe") is None, reason="needs ffprobe")
def test_stub_voice_keeps_speaker_and_paths(tmp_path):
    clips = stubs.stub_voice(_units(), load_voice(), tmp_path)
    assert [(c.scene_idx, c.sent_idx, c.speaker, c.line_idx) for c in clips] == [
        (1, 0, "narrator", 0), (2, 0, "narrator", 0), (2, 1, "wolf", 1), (2, 2, "red", 2)]
    assert [c.path.name for c in clips] == ["01-00.wav", "02-00.wav", "02-01.wav", "02-02.wav"]
    assert all(c.duration_s >= load_voice().stub.min_sentence_s for c in clips)


def test_clip_cache_sidecar(tmp_path):
    wav = tmp_path / "01-00.wav"
    meta = voice.clip_meta("Xin chào.", "vi-VN-Chirp3-HD-Aoede", 1.0, 24000)
    assert not voice.clip_is_cached(wav, meta)  # no wav yet
    wav.write_bytes(b"RIFF")
    assert not voice.clip_is_cached(wav, meta)  # wav exists, no sidecar
    wav.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
    assert voice.clip_is_cached(wav, meta)
    other = voice.clip_meta("Xin chào.", "vi-VN-Chirp3-HD-Puck", 1.0, 24000)
    assert not voice.clip_is_cached(wav, other)  # voice changed → call again
    assert not voice.clip_is_cached(wav, voice.clip_meta("Xin chào.", "vi-VN-Chirp3-HD-Aoede", 0.9, 24000))


def test_synthesize_uses_cast_and_line_rate(tmp_path, monkeypatch):
    """No API calls: fake client, check voice/rate per request and that the cache skips the second run."""
    from storyforge.produce.casting import VoiceChoice

    calls: list[tuple[str, str, float]] = []

    class _Resp:
        audio_content = b"RIFF"

    class _Client:
        def synthesize_speech(self, input, voice, audio_config):  # noqa: A002
            calls.append((input.text, voice.name, audio_config.speaking_rate))
            return _Resp()

    class _TTS:  # enough of the attributes voice.py uses
        class VoiceSelectionParams:
            def __init__(self, language_code, name):
                self.language_code, self.name = language_code, name

        class AudioConfig:
            def __init__(self, audio_encoding, sample_rate_hertz, speaking_rate):
                self.speaking_rate = speaking_rate

        class AudioEncoding:
            LINEAR16 = 1

        class SynthesisInput:
            def __init__(self, text):
                self.text = text

    monkeypatch.setattr(voice, "_client", lambda: (_TTS, _Client()))
    monkeypatch.setattr(voice, "probe_duration", lambda p: 1.0)
    monkeypatch.setattr(voice, "build_rate_limiter", lambda key, per_minute: voice.LocalRateLimiter(100000))
    v = load_voice()
    cast = {"wolf": VoiceChoice("vi-VN", "vi-VN-Chirp3-HD-Charon", 0.92), "red": VoiceChoice("vi-VN", "vi-VN-Chirp3-HD-Leda", 1.11)}
    clips = voice.synthesize_sentences(_units(), "vi", v, tmp_path, cast)
    assert [(n, r) for _, n, r in calls] == [
        ("vi-VN-Chirp3-HD-Aoede", 1.0), ("vi-VN-Chirp3-HD-Aoede", 1.0),
        ("vi-VN-Chirp3-HD-Charon", pytest.approx(0.89)),  # 0.92 + sly -0.03
        ("vi-VN-Chirp3-HD-Leda", pytest.approx(1.14)),  # 1.11 + happy +0.03
    ]
    assert [c.speaker for c in clips] == ["narrator", "narrator", "wolf", "red"]
    assert (tmp_path / "02-01.json").exists()
    calls.clear()
    voice.synthesize_sentences(_units(), "vi", v, tmp_path, cast)
    assert calls == []  # second run entirely from cache
```

- [ ] **Step 2: Run, confirm failure**

Run: `pytest tests/test_produce_pure.py -k "stub_voice or clip_cache or synthesize_uses" -v`
Expected: FAIL (`clip_meta` missing; `stub_voice` takes list[str] so `len(text)` fails on `SentenceUnit`).

- [ ] **Step 3: Rewrite `synthesize_sentences` in `voice.py`**

```python
def clip_meta(text: str, voice_name: str, rate: float, sample_rate_hz: int) -> dict:
    return {"text": text, "voice": voice_name, "rate": round(rate, 3), "sample_rate_hz": sample_rate_hz}


def clip_is_cached(wav: Path, meta: dict) -> bool:
    """WAV still there and sidecar .json matches text + voice + rate → no API call."""
    side = wav.with_suffix(".json")
    if not (wav.exists() and side.exists()):
        return False
    try:
        return json.loads(side.read_text(encoding="utf-8")) == meta
    except (OSError, ValueError):
        return False


def synthesize_sentences(
    units: list[list[SentenceUnit]],
    lang: str,
    voice_cfg: VoiceConfig,
    out_dir: Path,
    cast: dict[str, VoiceChoice],
) -> list[SentenceClip]:
    """One request per sentence, voice by speaker. Returns clips with real durations, NOT yet concatenated.

        The narrator is always voice_cfg.narrator[lang]; characters come from `cast` (produce/casting.py);
        each sentence rate = the voice's base rate + the line's emotion. A sentence with a matching WAV + sidecar
        skips the API — to re-render one broken sentence just delete that WAV.
    """
    tts, client = _client()
    limiter = build_rate_limiter(f"tts:{voice_cfg.provider}", voice_cfg.limits.requests_per_minute)
    narrator = narrator_choice(voice_cfg, lang)

    @api_retry()
    def _one(text: str, choice: VoiceChoice, rate: float) -> bytes:
        limiter.wait()
        resp = client.synthesize_speech(
            input=tts.SynthesisInput(text=text),
            voice=tts.VoiceSelectionParams(language_code=choice.language_code, name=choice.name),
            audio_config=tts.AudioConfig(
                audio_encoding=tts.AudioEncoding.LINEAR16,
                sample_rate_hertz=voice_cfg.sample_rate_hz,
                speaking_rate=rate,
            ),
        )
        return resp.audio_content

    out_dir.mkdir(parents=True, exist_ok=True)
    clips: list[SentenceClip] = []
    try:
        for scene_i, sents in enumerate(units, start=1):
            for j, u in enumerate(sents):
                check_request_bytes(u.text, voice_cfg.limits.max_request_bytes)
                if u.speaker == vocab.NARRATOR:
                    choice = narrator
                elif u.speaker in cast:
                    choice = cast[u.speaker]
                else:
                    raise VoiceError(f"scene {scene_i}: speaker {u.speaker!r} has not been cast")
                rate = line_rate(choice.rate, u.emotion, voice_cfg.casting)
                path = out_dir / f"{scene_i:02d}-{j:02d}.wav"
                meta = clip_meta(u.text, choice.name, rate, voice_cfg.sample_rate_hz)
                if clip_is_cached(path, meta):
                    log.info("tts cache %s", path.name)
                else:
                    path.write_bytes(_one(u.text, choice, rate))
                    path.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
                dur = probe_duration(path)
                log.info("tts %s [%s %.2f] %.2fs %s", path.name, choice.name.rsplit("-", 1)[-1], rate, dur, u.text[:50])
                clips.append(SentenceClip(scene_i, j, u.text, dur, path, u.speaker, u.line_idx))
    finally:
        limiter.close()
    return clips
```

Add imports at the top of `voice.py`:

```python
import json

from storyforge.core import vocab
from storyforge.ingest.script_parser import SentenceUnit
from storyforge.produce.casting import VoiceChoice, line_rate, narrator_choice
from storyforge.produce.timeline import SentenceClip, Timeline, pause_after, plan_timeline
```

- [ ] **Step 4: Edit `stubs.stub_voice`**

```python
def stub_voice(
    units: list[list[SentenceUnit]], voice: VoiceConfig, out_dir: Path
) -> list[SentenceClip]:
    """One silent WAV per sentence. Durations still read with ffprobe like the real path."""
    clips: list[SentenceClip] = []
    for scene_i, sents in enumerate(units, start=1):
        for j, u in enumerate(sents):
            est = max(voice.stub.min_sentence_s, len(u.text) / voice.stub.chars_per_second)
            path = out_dir / f"{scene_i:02d}-{j:02d}.wav"
            _silent_wav(path, est, voice.sample_rate_hz)
            clips.append(SentenceClip(scene_i, j, u.text, probe_duration(path), path, u.speaker, u.line_idx))
    return clips
```

Import `from storyforge.ingest.script_parser import SentenceUnit` in `stubs.py`.

- [ ] **Step 5: Run the tests**

Run: `pytest tests/test_produce_pure.py tests/test_casting.py -v`
Expected: PASS (add `import json`, `import shutil` at the top of `tests/test_produce_pure.py`; the stub_voice test skips without ffprobe — run in PowerShell with Path loaded so it really runs).

- [ ] **Step 6: ruff + commit**

```bash
git add storyforge/produce/voice.py storyforge/produce/stubs.py tests/test_produce_pure.py
git commit -F <msg>   # "TTS by SentenceUnit: voice by speaker, rate by emotion, cache sidecar"
```

---

### Task 6: Dialogue subtitles prefixed `– `, keep `speaker` when splitting cues

**Files:**
- Modify: `storyforge/produce/align.py:79-116`
- Test: `tests/test_produce_pure.py`

**Interfaces:**
- Consumes: `Cue.speaker`.
- Produces: `align.split_cues` returns dialogue cues whose `text` starts with `– ` (first chunk only), `speaker` kept on every chunk.

- [ ] **Step 1: Failing test**

```python
def test_split_cues_prefixes_dialogue_once():
    sub = load_style().subtitles.model_copy(update={"max_chars_per_line": 20, "max_lines": 1})
    tl = Timeline(
        cues=[Cue(1, 0, "Sói hỏi.", 0.0, 1.0),
              Cue(1, 1, "aaaa bbbb cccc dddd eeee ffff gggg hhhh iiii jjjj kkkk llll mmmm nnnn oooo pppp", 1.0, 5.0, speaker="wolf")],
        scenes=[SceneSpan(1, 0.0, 5.0)], total_s=5.0,
    )
    cues = align.split_cues(tl, sub)
    assert cues[0].text == "Sói hỏi." and cues[0].speaker == "narrator"
    dlg = [c for c in cues if c.speaker == "wolf"]
    assert len(dlg) >= 2
    assert dlg[0].text.startswith("– aaaa")
    assert not any(c.text.startswith("–") for c in dlg[1:])
```

- [ ] **Step 2: Run, confirm failure**

Run: `pytest tests/test_produce_pure.py -k prefixes_dialogue -v`
Expected: FAIL (no prefix / speaker lost when splitting).

- [ ] **Step 3: Edit `split_cues`**

```python
DIALOGUE_PREFIX = "– "


def split_cues(timeline: Timeline, sub: SubtitleCfg) -> list[Cue]:
    """A sentence that is too long (> max_lines lines) splits into several cues. Dialogue gets a `– ` prefix on the first chunk.

        With word timestamps (from WhisperX), cut at the word's real time; without them,
        divide by character ratio within the sentence duration. The prefix is added AFTER
        chunking — WhisperX aligned on the original text, without prefix.
    """
    words_by_cue: dict[tuple[int, int], list[dict]] = {}
    for w in timeline.words:
        words_by_cue.setdefault((w["scene_idx"], w["sent_idx"]), []).append(w)

    out: list[Cue] = []
    for cue in timeline.cues:
        prefix = DIALOGUE_PREFIX if cue.speaker != vocab.NARRATOR else ""
        chunks = _word_chunks(cue.text, sub.max_chars_per_line, sub.max_lines)
        if len(chunks) == 1:
            out.append(replace(cue, text=prefix + cue.text) if prefix else cue)
            continue

        aligned = words_by_cue.get((cue.scene_idx, cue.sent_idx))
        total_chars = sum(len(" ".join(c)) for c in chunks)
        t = cue.start_s
        wi = 0
        for ci, chunk in enumerate(chunks):
            text = " ".join(chunk)
            last = ci == len(chunks) - 1
            if last:
                end = cue.end_s
            elif aligned and wi + len(chunk) - 1 < len(aligned):
                # end = midpoint between the last word of this chunk and the first word of the next
                w_end = aligned[wi + len(chunk) - 1].get("end")
                w_next = aligned[wi + len(chunk)].get("start") if wi + len(chunk) < len(aligned) else None
                if w_end is not None and w_next is not None:
                    end = (w_end + w_next) / 2
                else:
                    end = t + (cue.end_s - cue.start_s) * len(text) / total_chars
            else:
                end = t + (cue.end_s - cue.start_s) * len(text) / total_chars
            out.append(Cue(cue.scene_idx, cue.sent_idx, (prefix if ci == 0 else "") + text, t, end, cue.speaker))
            t = end
            wi += len(chunk)
    return out
```

Imports: `from dataclasses import replace` and `from storyforge.core import vocab`.

- [ ] **Step 4: Run the tests**

Run: `pytest tests/test_produce_pure.py -v`
Expected: PASS.

- [ ] **Step 5: ruff + commit**

```bash
git add storyforge/produce/align.py tests/test_produce_pure.py
git commit -F <msg>   # "Subtitles: dialogue lines prefixed – , split_cues keeps speaker"
```

---

### Task 7: Wire the pipeline, dialogue script fixture, e2e, docs

**Files:**
- Modify: `storyforge/produce/pipeline.py:195-205`
- Create: `tests/fixtures/lines-script.json`
- Modify: `tests/test_render_e2e.py`
- Modify: `docs/01-SPEC.md` (step 01, step 04), `docs/DECISIONS.md` (D-033)
- Modify: `config/tales/co-be-quang-khan-do.yaml` (not needed — the fixture uses this tale with existing characters `co-be`, `ba`, `soi`, `tho-san`)

**Interfaces:**
- Consumes: `casting.cast_story`, `script.sentence_units`, `voice.synthesize_sentences(units, …, cast)`, `stubs.stub_voice(units, …)`.
- Produces: `assets/voice/<slug>/cast.json`; a copy at `work/<story>/<lang>/cast.json`.

- [ ] **Step 1: Fixture** `tests/fixtures/lines-script.json`

```json
{
  "story_id": "co-be-quang-khan-do-98",
  "style_key": "textbook-2color",
  "spot_color": "#A6462E",
  "target_age_tier": "younger",
  "characters": {
    "co-be": {"name_vi": "Cô bé", "name_en": "Little Red", "gender": "female", "age": "child", "personality": ["cheerful", "curious"]},
    "soi": {"name_vi": "Sói", "name_en": "Wolf", "gender": "male", "age": "adult", "personality": ["sly", "menacing"]},
    "ba": {"name_vi": "Bà", "name_en": "Grandma", "gender": "female", "age": "elder", "personality": ["gentle"]}
  },
  "scenes": [
    {"idx": 1, "vi": "Ngày xưa có một cô bé quàng khăn đỏ. Em rất ngoan.", "en": "Once upon a time there was a girl in a red hood. She was very kind.",
     "image_prompt": "p", "chars": ["co-be"]},
    {"idx": 2, "image_prompt": "p", "chars": ["co-be", "soi"],
     "lines": [
       {"speaker": "narrator", "vi": "Giữa rừng, sói cất tiếng hỏi:", "en": "In the woods, the wolf asked:"},
       {"speaker": "soi", "vi": "Cháu đi đâu đấy?", "en": "Where are you going, little one?", "emotion": "sly"},
       {"speaker": "co-be", "vi": "Cháu đi thăm bà. Bà đang ốm.", "en": "To visit grandma. She is ill.", "emotion": "happy"}
     ]},
    {"idx": 3, "image_prompt": "p", "chars": ["ba"],
     "lines": [
       {"speaker": "ba", "vi": "Cây rừng nghiêng ngả tựa hồ đang thì thầm.", "en": "The trees sway as if whispering."}
     ]}
  ]
}
```

- [ ] **Step 2: Failing e2e test** — add to `tests/test_render_e2e.py`:

```python
def test_stub_render_with_dialogue_casts_and_prefixes(tmp_path):
    import render_one

    src = ROOT / "tests" / "fixtures" / "lines-script.json"
    out = tmp_path / "lines.mp4"
    work = tmp_path / "work"
    rc = render_one.main([str(src), "--stub-images", "--stub-voice", "--skip-gates",
                          "--out", str(out), "--work-dir", str(work)])
    assert rc == 0 and out.exists()

    wl = work / "vi"
    tl = json.loads((wl / "timeline.json").read_text(encoding="utf-8"))
    assert [c["speaker"] for c in tl["cues"]] == ["narrator", "narrator", "narrator", "soi", "co-be", "co-be", "ba"]
    cast = json.loads((wl / "cast.json").read_text(encoding="utf-8"))["vi"]
    assert set(cast) == {"soi", "co-be", "ba"} and cast["soi"]["name"] != cast["co-be"]["name"]
    ass = (wl / "vertical" / "subs-vi.ass").read_text(encoding="utf-8-sig")
    assert ",,– Cháu đi đâu đấy?" in ass and ",,Giữa rừng, sói cất tiếng hỏi:" in ass
```

The fixture would use the real `assets/voice/co-be-quang-khan-do/cast.json` in the repo → so the test doesn't write into the repo, the pipeline takes `cast_dir` from `RenderOptions` (default `ROOT/"assets"/"voice"`) and the test passes it through `--work-dir`? Simpler: the pipeline writes cast.json to `assets/voice/<slug>/cast.json` **unless** `opts.stub_voice` — when stubbed, write into `work/<lang>/cast.json` (nothing to keep stable across episodes with silent WAVs). When real: write assets then copy to work.

- [ ] **Step 3: Run, confirm failure**

Run: `pytest tests/test_render_e2e.py -k dialogue -v`
Expected: FAIL (`stub_voice` receives `sentences` list[str] or `cast.json` missing).

- [ ] **Step 4: Edit `pipeline.py`** per-language section:

```python
    for lang in langs:
        wl = work / lang
        wl.mkdir(parents=True, exist_ok=True)
        units = script.sentence_units(lang)
        # Casting: real → assets/voice/<slug>/cast.json (keeps voices across episodes); stub → work only
        cast_path = (wl if opts.stub_voice else ROOT / "assets" / "voice" / script.slug) / "cast.json"
        cast = casting.cast_story(script, lang, voice_cfg, cast_path)
        if cast_path != wl / "cast.json":
            shutil.copyfile(cast_path, wl / "cast.json")
        for sp, ch in cast.items():
            log.info("[%s] cast %s → %s rate %.2f", lang, sp, ch.name, ch.rate)
        if opts.stub_voice:
            clips = stubs.stub_voice(units, voice_cfg, wl / "voice")
        else:
            clips = voice.synthesize_sentences(units, lang, voice_cfg, wl / "voice", cast)
```

Import `shutil` and `from storyforge.produce import casting` (same import line as the existing produce modules).

- [ ] **Step 5: Run e2e + all tests**

Run (PowerShell, Path loaded):
```powershell
pytest tests/ -q
```
Expected: all PASS, `skipped` = 0 when ffmpeg is on PATH. Check `git status` shows no new `assets/voice/` (stub does not write to assets).

- [ ] **Step 6: Documentation**

`docs/01-SPEC.md` step 01: after the JSON block add:

```
From 2026-09-21 (gems-cutout spec) a scene may use `lines` instead of `vi`/`en`: each line is
`{speaker, vi, en, emotion}`; `speaker` is `narrator` or an id in `characters` (in which case
`characters` is a dict id → `{gender, age, personality, look, name_vi, name_en}`). An old scene with only
`vi`/`en` is equivalent to one narrator line. G0 receives `[speaker]`-labelled text for scenes with dialogue.
```

`docs/01-SPEC.md` step 04: add:

```
**Multiple voices (D-033).** The narrator has one fixed voice (`voice.yaml: narrator`). Characters with dialogue
are assigned voices by `produce/casting.py` from `cast_pool` by gender (hard), timbre preferred by
age/personality, rate = 1 + age + Σpersonality (+ per-line emotion), clamped by `rate_clamp`. The result
`assets/voice/<slug>/cast.json` is shared by all episodes. One request per sentence with the speaker's voice;
WAVs have a `.json` sidecar (text, voice, rate) — a match means no re-call. A speaker change inserts
`pauses.between_lines`.
```

Append to `docs/DECISIONS.md`:

```
## D-033 · Deterministic voice casting from the Chirp 3: HD pool; fixed narrator
**2026-09-21**
Character dialogue uses its own voices, chosen by a deterministic algorithm in `produce/casting.py`
from `voice.yaml: cast_pool` (hard gender; timbre preferred by age/personality; rates add up, clamped to
[0.8, 1.2]); the narrator is a separate voice outside the pool, unchanged for the whole story. Chirp 3 chosen
for both because of the same free quota, same pipeline, determinism; the trade-off is that age/personality show only
through voice choice + rate (Chirp 3 has no pitch/SSML — D-013). Gemini-TTS (style prompts) left for
later, plugged in as another provider of the same casting layer. `cast.json` is shared by all episodes of
`<slug>` so character voices don't change between episodes 01 and 02. Script: scenes have `lines` with `speaker`;
an old scene is equivalent to one narrator line. Spec:
`docs/superpowers/specs/2026-09-21-gems-cutout-animation-design.md`.
```

- [ ] **Step 7: ruff + commit**

```bash
ruff check storyforge/ tests/ scripts/
git add storyforge/produce/pipeline.py tests/fixtures/lines-script.json tests/test_render_e2e.py docs/01-SPEC.md docs/DECISIONS.md
git commit -F <msg>   # "Pipeline: casting + multi-voice; dialogue script fixture; e2e; D-033"
```

---

## After stage 1

- Stage 2 (separate plan): gems-cutout assets — backgrounds/poses/mouths, keying, G1 asset tier, palette.
- Stage 3: `animate/` compose + lipsync, assemble takes scene videos (D-034).
- Stage 4: G0 speaker labels in the rubric prompt + rewriter splitting `lines` back — **waits for the session editing `comply/` to commit**. Until then a dialogue script going through G0 will see `[speaker]` labels (as intended) but if rewritten will stop with `ConfigError` "has both lines and vi/en" → human queue (fail closed).
- Stage 5: real render of the first story in gems-cutout.
