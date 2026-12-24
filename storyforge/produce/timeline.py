"""Data structures connecting voice → align → assemble.

The unit is the sentence. Each sentence is one `SentenceClip` (with a WAV file and its real duration
read with ffprobe). Joining the clips with controlled silences gives a
`Timeline`: the position of every sentence and every scene on the time axis of the final
audio file. All later steps (subtitles, scene cuts, xfade) read from here, no guessing.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from storyforge.core import vocab
from storyforge.core.config import PauseCfg


@dataclass(frozen=True)
class SentenceClip:
    scene_idx: int  # 1-based, same as Scene.idx
    sent_idx: int  # 0-based within the scene
    text: str
    duration_s: float  # read with ffprobe, not an estimate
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


@dataclass(frozen=True)
class SceneSpan:
    scene_idx: int
    start_s: float  # scene boundary = middle of the silence between two scenes
    end_s: float

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s


@dataclass
class Timeline:
    cues: list[Cue]
    scenes: list[SceneSpan]
    total_s: float
    words: list[dict] = field(default_factory=list)  # words from WhisperX, if any

    def to_json(self, path: Path) -> None:
        path.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8"
        )


def pause_after(clip: SentenceClip, nxt: SentenceClip | None, pauses: PauseCfg) -> float:
    """The silence inserted AFTER `clip`. Decided in one single place, used by both timeline and concat."""
    if nxt is None:
        return pauses.tail
    if nxt.scene_idx != clip.scene_idx:
        return pauses.between_scenes
    if nxt.speaker != clip.speaker:
        return pauses.between_lines
    return pauses.between_sentences


def plan_timeline(clips: list[SentenceClip], pauses: PauseCfg) -> Timeline:
    """Compute the position of every sentence when joined in order with silences.

    Join order: lead_in, then each sentence is followed by between_sentences (same scene, same
    speaker), between_lines (same scene, change of speaker) or between_scenes (change of scene);
    the last sentence is followed by tail. The rule for choosing the silence lives in `pause_after`.
    """
    if not clips:
        raise ValueError("there are no clips")

    cues: list[Cue] = []
    t = pauses.lead_in
    # scene start points: the first scene from 0; later scenes from the middle of the scene-change silence
    scene_starts: dict[int, float] = {clips[0].scene_idx: 0.0}

    for i, clip in enumerate(clips):
        cues.append(Cue(clip.scene_idx, clip.sent_idx, clip.text, t, t + clip.duration_s, clip.speaker))
        t += clip.duration_s
        nxt = clips[i + 1] if i + 1 < len(clips) else None
        pad = pause_after(clip, nxt, pauses)
        if nxt is not None and nxt.scene_idx != clip.scene_idx:
            scene_starts[nxt.scene_idx] = t + pad / 2
        t += pad

    total = t
    ordered = sorted(scene_starts.items())
    spans = [
        SceneSpan(idx, start, ordered[k + 1][1] if k + 1 < len(ordered) else total)
        for k, (idx, start) in enumerate(ordered)
    ]
    return Timeline(cues=cues, scenes=spans, total_s=total)
