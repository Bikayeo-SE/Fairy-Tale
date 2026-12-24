"""Read the script JSON (schema in docs/01-SPEC.md step 01) and split sentences.

The sentence is the unit of the whole production chain: one TTS call, one WAV file,
one subtitle cue per sentence. Split once here, every later step shares the result.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_serializer,
    field_validator,
    model_validator,
)

from storyforge.core import vocab
from storyforge.core.config import HEX_RE, ConfigError

Lang = Literal["vi", "en"]

# Sentence boundary: . ! ? … followed by whitespace. No split at commas or
# semicolons; a "..." (three dots typed by hand) is a mid-sentence breath, not a split.
_SENTENCE_END = re.compile(r"(?<=[!?…])\s+|(?<!\.\.)(?<=\.)\s+")


def split_sentences(text: str) -> list[str]:
    """Split a passage into sentences, stripping extra whitespace and dropping empty ones."""
    text = " ".join(text.split())
    if not text:
        return []
    return [s.strip() for s in _SENTENCE_END.split(text) if s.strip()]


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
    body: str = "humanoid"  # rig: humanoid | humanoid_robe (ankle-length dress) | quadruped | bird (rig spec §2.1)
    # The three fields below are used only by the 3D path (stage) — `body` above is still the source of truth for the
    # 2D cut-out rig, left untouched so the old path keeps running exactly as before (task-10).
    archetype: str | None = None  # CC0 archetype (vocab.ARCHETYPES); required when running --stage3d
    # material slot (per ArchetypeConfig.materials) → INDEX into the tale's palette.colors — not
    # a hex code or colour name, because PaletteDef is just a list of hex codes with no key names (see
    # storyforge.stage.cast.resolve_cast).
    palette: dict[str, int] = {}
    accessories: list[str] = []  # accessory names (storyforge.stage.cast.ACCESSORY_SLOTS)

    @field_validator("body")
    @classmethod
    def _body(cls, v):
        return vocab.check_in("body", v, vocab.BODIES)

    @field_validator("archetype")
    @classmethod
    def _archetype(cls, v: str | None) -> str | None:
        if v is not None and v not in vocab.ARCHETYPES:
            raise ValueError(f"archetype {v!r} is not in vocab.ARCHETYPES")
        return v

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
    """One line of speech — by the narrator or a character."""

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


_LINE_AT = re.compile(r"^line:(\d+)$")


class Action(BaseModel):
    """An action at a cue in the scene: `at` = seconds | "line:N" (start of dialogue line N, 0-based) | "end"; `do` = pose or motion."""

    model_config = ConfigDict(extra="forbid")

    at: float | str
    do: str

    @field_validator("at")
    @classmethod
    def _at(cls, v):
        if isinstance(v, str):
            if v == "end" or _LINE_AT.match(v):
                return v
            raise ValueError(f"at must be seconds ≥ 0, 'line:N' or 'end', got {v!r}")
        if v < 0:
            raise ValueError(f"at must be ≥ 0, got {v}")
        return float(v)

    @field_validator("do")
    @classmethod
    def _do(cls, v):
        return vocab.check_in("do", v, vocab.POSES + vocab.MOTIONS)


def _check_cue(v):
    if isinstance(v, str):
        if v == "end" or _LINE_AT.match(v):
            return v
        raise ValueError(f"at must be seconds ≥ 0, 'line:N' or 'end', got {v!r}")
    if v < 0:
        raise ValueError(f"at must be ≥ 0, got {v}")
    return float(v)


class Move(BaseModel):
    """One walking leg (stage3d, D-070): from cue `at` + `delay` seconds, walk to `to` metres along the horizontal axis of the setting."""

    model_config = ConfigDict(extra="forbid")

    at: float | str = 0.0
    delay: float = 0.0
    to: float
    speed: float | None = Field(default=None, gt=0)  # m/s; None = the stage default speed
    face: str | None = None  # facing when stopped; None = look at the audience

    _at = field_validator("at")(_check_cue)

    @field_validator("face")
    @classmethod
    def _face(cls, v):
        return None if v is None else vocab.check_in("face", v, vocab.FACINGS)


class Follow(BaseModel):
    """From cue `at` + `delay`, the camera follows the midpoint of the characters `who` (or stands at `x` metres), shifted by `offset` metres."""

    model_config = ConfigDict(extra="forbid")

    at: float | str = 0.0
    delay: float = 0.0
    who: list[str] = []
    x: float | None = None
    offset: float = 0.0
    ease: float = Field(default=0.7, ge=0)  # seconds to move from the previous target to this one

    _at = field_validator("at")(_check_cue)

    @model_validator(mode="after")
    def _exactly_one_target(self):
        if bool(self.who) == (self.x is not None):
            raise ValueError("follow needs exactly one of `who` or `x`")
        return self


class SceneChar(BaseModel):
    """A character in a scene: pose, position, motion (gems-cutout). A bare string = id only."""

    model_config = ConfigDict(extra="forbid")

    id: str
    pose: str = "standing"
    pos: str = "center"
    depth: str = "mid"
    motion: str | None = None
    facing: str | None = None
    x: float | None = None  # overrides the `pos` column: character centre / canvas width, 0–1
    actions: list[Action] = []
    # stage3d path only, scenes with `world_m` (D-070): start position (metres, 0 = middle of the first frame) and walking legs
    start: float | None = None
    moves: list[Move] = []

    @field_validator("x")
    @classmethod
    def _x(cls, v):
        if v is not None and not 0 <= v <= 1:
            raise ValueError(f"x must be in [0, 1], got {v}")
        return v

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

    @property
    def is_bare(self) -> bool:
        """Every field other than id is default → in JSON just the id string is needed (old form)."""
        return self == SceneChar(id=self.id)


@dataclass(frozen=True)
class SentenceUnit:
    """One split sentence with its speaker — the unit of TTS, timeline, subtitles, lip-sync."""

    text: str
    speaker: str
    line_idx: int  # 0-based within the scene
    emotion: str


class Scene(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idx: int = Field(ge=1)
    # Old format: pure narration. Format with dialogue: `lines`, in which case vi/en are left empty.
    vi: str = ""
    en: str = ""
    image_prompt: str = ""  # textbook-2color
    background: str | None = None  # gems-cutout
    # JSON accepts a bare id string (old form) or a SceneChar dict; inside the model it is always SceneChar.
    chars: list[SceneChar] = []
    camera: str | None = None
    lines: list[Line] = []
    # What the picture acts out (D-071). A mute scene has only this field; G0 scores it like narration — on a film with few words, passing only dialogue makes the gate blind
    show: str = ""
    beat: str | None = None  # beat in the genre structure (config/genres.yaml)
    # Long setting (stage3d, D-070): metres the camera can slide from one end of the background to the other; None = single-frame scene as before
    world_m: float | None = Field(default=None, ge=0)
    follow: list[Follow] = []

    @field_validator("chars", mode="before")
    @classmethod
    def _chars(cls, v):
        if not isinstance(v, list):
            return v
        return [{"id": c} if isinstance(c, str) else c for c in v]

    @field_serializer("chars")
    def _dump_chars(self, chars: list[SceneChar]) -> list[str | dict]:
        """model_dump() returns exactly the shape that was read in: a bare string when every field is default.
        This keeps script.gated.json and the human queue of old scripts as `["co-be"]`."""
        return [c.id if c.is_bare else c.model_dump() for c in chars]

    @field_validator("camera")
    @classmethod
    def _camera(cls, v):
        return None if v is None else vocab.check_in("camera", v, vocab.CAMERAS)

    @model_validator(mode="after")
    def _lines_xor_text(self):
        if self.lines and (self.vi or self.en):
            raise ValueError("a scene with `lines` must not set `vi`/`en` at scene level")
        if not self.lines and not self.vi and not self.show.strip():
            # en may be empty: the rewriter builds a new scene from vi and translates later
            raise ValueError("a scene must have `lines`, `vi` or `show`")
        if self.world_m is None:
            if self.follow or any(c.start is not None or c.moves for c in self.chars):
                raise ValueError("`follow`/`start`/`moves` are only used when the scene declares `world_m`")
            return self
        ids = {c.id for c in self.chars}
        for c in self.chars:
            if c.start is None:
                raise ValueError(f"scene with `world_m`: character {c.id!r} must declare `start` (metres)")
            if c.depth != "mid" or c.motion is not None or c.x is not None:
                # the background scrolls at the right speed for depth `mid`; standing at another depth is foot slide on the background
                raise ValueError(f"scene with `world_m`: {c.id!r} must be at depth mid and use `moves`, not `motion`/`x`")
        for f in self.follow:
            if unknown := [w for w in f.who if w not in ids]:
                raise ValueError(f"follow points to {unknown} not in the scene")
        n = len(self.effective_lines)
        for m in [*self.follow, *(m for c in self.chars for m in c.moves)]:
            if isinstance(m.at, str) and m.at != "end" and int(m.at[5:]) >= n:
                raise ValueError(f"at {m.at!r} — the scene has only {n} lines")
        return self

    @property
    def effective_lines(self) -> list[Line]:
        """Recomputed on every call: the rewriter assigns `scene.vi` directly, and that version must be the one seen."""
        if self.lines:
            if self.vi or self.en:
                # an old rewriter just wrote vi/en onto a scene with lines — must not silently pick a side
                raise ConfigError(
                    f"scene {self.idx} has both `lines` and `vi`/`en` — safety net: the rewriter must write into `lines` (D-063)"
                )
            return self.lines
        if not self.vi and not self.en and self.show.strip():
            return []  # mute scene
        return [Line(vi=self.vi, en=self.en)]

    @property
    def char_ids(self) -> list[str]:
        return [c.id for c in self.chars]

    @property
    def visual_prompt(self) -> str:
        """Picture description for G1/VLM: `image_prompt` (textbook) or `background` (gems-cutout)."""
        return self.image_prompt.strip() or (self.background or "").strip() or self.show.strip()

    @property
    def has_dialogue(self) -> bool:
        return any(line.speaker != vocab.NARRATOR for line in self.effective_lines)

    def text(self, lang: Lang) -> str:
        """Text for G0/rewriter. With dialogue → one `[speaker]` label per line so the rubric knows who speaks."""
        lines = self.effective_lines
        if self.show.strip():  # the picture description is always in Vietnamese: the same picture for every version
            return "\n".join([f"[picture] {self.show.strip()}", *(f"[{line.speaker}] {line.text(lang)}" for line in lines)])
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


class PublishMeta(BaseModel):
    """Override the template in config/publish.yaml — every field optional."""

    model_config = ConfigDict(extra="forbid")

    title_vi: str | None = None
    title_en: str | None = None
    description_vi: str | None = None
    description_en: str | None = None
    hashtags: list[str] | None = None


class Script(BaseModel):
    model_config = ConfigDict(extra="forbid")

    story_id: str
    # Derived from story_id by default: "tam-cam-01" -> "tam-cam". State it if different.
    tale_slug: str | None = None
    style_key: str
    spot_color: str
    palette_key: str | None = None  # gems-cutout (phase 2)
    target_age_tier: Literal["younger", "older"]
    # list[str] (old) or dict id → profile; normalised to dict
    characters: list[str] | dict[str, CharacterProfile]
    scenes: list[Scene] = Field(min_length=1)
    publish: PublishMeta | None = None
    genre: str | None = None  # config/genres.yaml
    device: str | None = None  # the visual device specific to this film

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
            raise ValueError(f"scenes.idx must be consecutive 1..{len(scenes)}, got {got}")
        return scenes

    @model_validator(mode="after")
    def _refs_exist(self):
        for s in self.scenes:
            for cid in s.char_ids:
                if cid not in self.characters:
                    raise ValueError(f"scene {s.idx}: chars has {cid!r}, not declared in characters")
            for c in s.chars:
                body = self.characters[c.id].body
                try:
                    vocab.check_pose_for_body(c.pose, body)
                    if c.motion is not None:
                        vocab.check_motion_for_body(c.motion, body)
                    for a in c.actions:
                        if a.do in vocab.POSES:
                            vocab.check_pose_for_body(a.do, body)
                        else:
                            vocab.check_motion_for_body(a.do, body)
                        # 'line:N' must point to a real line: catch it here (free) instead of in motion.scene_specs
                        # — after money has been spent on images + TTS.
                        if isinstance(a.at, str) and a.at != "end":
                            n_lines = len(s.effective_lines)
                            if int(a.at.split(":", 1)[1]) >= n_lines:
                                raise ValueError(f"actions.at {a.at!r} — the scene has only {n_lines} lines")
                except ValueError as e:
                    raise ValueError(f"scene {s.idx}, character {c.id!r}: {e}") from None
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

    def check_visuals(self) -> None:
        """Image fields required by style (spec step 01): `gems-cutout` → every scene has `background`;
        other styles → every scene has a non-empty `image_prompt`.

        Not placed in a model_validator because comply/rewriter builds new scenes with
        `Scene(vi=..., en="", image_prompt=ip_new or "", chars=[])` — no `background`, and
        `image_prompt` may be empty if the model returns empty — then `Script.model_validate`s again; gate_script
        only catches ProviderError, so a hard validator would become an uncaught ValidationError AFTER
        LLM money has been spent. Checked at the file-loading boundary (`load_script`) and in the pipeline after G0, before image generation.
        """
        if self.style_key == "gems-cutout":
            missing = [s.idx for s in self.scenes if not (s.background or "").strip()]
            if missing:
                raise ConfigError(
                    f"scenes {', '.join(map(str, missing))} lack `background` — with style gems-cutout every scene must have a background"
                )
            return
        missing = [s.idx for s in self.scenes if not (s.image_prompt.strip() or s.show.strip())]
        if missing:
            raise ConfigError(
                f"scenes {', '.join(map(str, missing))} lack `image_prompt` — with style {self.style_key!r} every scene must have an image_prompt"
            )

    @property
    def slug(self) -> str:
        if self.tale_slug:
            return self.tale_slug
        return re.sub(r"-\d+$", "", self.story_id)

    @property
    def chapter(self) -> str:
        """Episode number = the numeric suffix of story_id, kept as a string ("01") — the folder out/renders/<slug>/<chapter>/.
        No numeric suffix (regression cases such as "tam-cam-raw") → "01"."""
        m = re.search(r"-(\d+)$", self.story_id)
        return m.group(1) if m else "01"

    def sentence_units(self, lang: Lang) -> list[list[SentenceUnit]]:
        """Sentences with speakers per scene, in the same order as `scenes`."""
        out = [s.units(lang) for s in self.scenes]
        empty = [s.idx for s, ss in zip(self.scenes, out) if not ss and not s.show.strip()]
        if empty:
            raise ConfigError(f"scenes {empty} have no sentences at lang={lang!r}")
        return out

    def sentences(self, lang: Lang) -> list[list[str]]:
        """Text only — for G0 and places that do not need the speaker."""
        return [[u.text for u in units] for units in self.sentence_units(lang)]

    def speakers(self) -> list[str]:
        """Characters with dialogue, in order of first appearance. Excludes the narrator."""
        seen: list[str] = []
        for s in self.scenes:
            # walk s.lines, not effective_lines: old scenes (vi/en) have only the narrator and never contribute a speaker
            for line in s.lines:
                if line.speaker != vocab.NARRATOR and line.speaker not in seen:
                    seen.append(line.speaker)
        return seen


def load_script(path: Path) -> Script:
    if not path.exists():
        raise ConfigError(f"Script {path} not found")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ConfigError(f"{path} is not valid JSON: {e}") from e
    try:
        script = Script.model_validate(data)
    except ValidationError as e:
        lines = [f"{path} has the wrong structure:"]
        for err in e.errors():
            loc = ".".join(str(p) for p in err["loc"]) or "<root>"
            lines.append(f"  - {loc}: {err['msg']}")
        raise ConfigError("\n".join(lines)) from None
    try:
        script.check_visuals()
    except ConfigError as e:
        raise ConfigError(f"{path}: {e}") from None
    return script
