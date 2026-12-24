"""Character voice casting — deterministic, from the pool in voice.yaml (DECISIONS.md D-033).

The narrator has a fixed voice that is not in the pool. Each character with dialogue
is assigned a voice by (gender mandatory, timbre preferred by age/personality) and a
base speaking_rate; each line of dialogue adds emotion and is then clamped to rate_clamp.

The result is written to assets/voice/<slug>/cast.json, shared by all episodes of the tale: a character
that already has a voice keeps it, new characters are added — voices do not change between episodes 01 and 02.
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
    """1.0 + age.rate + Σ personality.rate, clamped to rate_clamp."""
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
    """`used`: voice name → number of characters in the tale already using it (all episodes)."""
    cfg = voice_cfg.casting
    pool = [p for p in voice_cfg.pool(lang) if p.gender == profile.gender]
    if not pool:
        raise ConfigError(f"voice.yaml: cast_pool[{lang!r}] has no voice with gender={profile.gender!r}")
    # stable sort: on a tie keep the order in the yaml
    ranked = sorted(pool, key=lambda p: -_score(p, profile, cfg))
    rate = base_rate(profile, cfg)
    free = [p for p in ranked if p.name not in used]
    if free:
        pick = free[0]
    else:
        pick = ranked[0]
        n = used[pick.name]  # nth reuse → offset the rate with alternating sign: +, -, +2, -2, …
        sign = 1 if n % 2 == 1 else -1
        rate = clamp_rate(rate + sign * cfg.reuse_rate_offset * ((n + 1) // 2), cfg)
    lc = voice_cfg.voice(lang).language_code
    return VoiceChoice(lc, pick.name, rate)


def _load(path: Path) -> dict[str, dict[str, dict]]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def cast_story(script: Script, lang: str, voice_cfg: VoiceConfig, cast_path: Path) -> dict[str, VoiceChoice]:
    """Assign voices to every character with dialogue; read/write cast_path (outer key = lang)."""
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
