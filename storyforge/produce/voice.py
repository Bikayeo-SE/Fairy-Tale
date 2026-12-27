"""Voice-over with Google Chirp 3: HD — SYNTHESISE ONE SENTENCE AT A TIME.

One request and one WAV file per sentence, duration read with ffprobe. Only once the
full list of (text, duration, path) exists is it joined. Why, in docs/01-SPEC.md step 04:
exact scene cut points, a single broken sentence can be re-rendered, and the timestamp problem
is decoupled from the provider.

Chirp 3: HD does not accept SSML (DECISIONS.md D-013) — send plain text, silences
are inserted with ffmpeg when joining.

Pitfall: the limit is 5000 BYTES per request, not characters. Vietnamese is multi-byte.
"""

from __future__ import annotations

import base64
import contextlib
import difflib
import itertools
import json
import logging
import re
import subprocess
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from storyforge.core import vocab
from storyforge.core.config import (
    ConfigError,
    OpenAIVoice,
    PauseCfg,
    VoiceConfig,
    load_settings,
)
from storyforge.core.media import probe_duration, run_ffmpeg
from storyforge.core.retry import api_retry
from storyforge.ingest.script_parser import SentenceUnit
from storyforge.produce import quota
from storyforge.produce.casting import VoiceChoice, line_rate, narrator_choice
from storyforge.produce.timeline import (
    SentenceClip,
    Timeline,
    pause_after,
    plan_timeline,
)

log = logging.getLogger(__name__)


class VoiceError(RuntimeError):
    pass


def check_request_bytes(text: str, limit: int) -> int:
    """Count UTF-8 bytes. Exceeding the limit is a bug in sentence splitting, not in the API."""
    n = len(text.encode("utf-8"))
    if n > limit:
        raise VoiceError(
            f"sentence is {n} bytes, over the Chirp 3 limit of {limit} bytes — "
            f"split it into smaller sentences: {text[:80]!r}…"
        )
    return n


class LocalRateLimiter:
    """Keep a minimum gap between two requests. Enough for one process."""

    def __init__(self, per_minute: int):
        self.interval = 60.0 / per_minute
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            if now < self._next:
                time.sleep(self._next - now)
            self._next = max(now, self._next) + self.interval

    def close(self) -> None:
        pass


class SharedRateLimiter:
    """Minimum gap between two requests COUNTED ACROSS all workers, through the `rate_limits` table
    (migrations/003). Each `wait()` is a short transaction: lock the row FOR UPDATE, take slot =
    max(DB clock, next_at), write next_at = slot + interval, commit, then sleep locally until the slot.
    The clock is the DB's so machines need no time sync. DB error midway → fall back to the per-process
    limiter (rate limiting is not a safety gate, it does not fail closed)."""

    def __init__(self, key: str, per_minute: int, db):
        self.key = key
        self.interval = 60.0 / per_minute
        self._db = db
        self._fallback: LocalRateLimiter | None = None

    def _slot(self) -> float:
        """Return (slot - now) by the DB clock — the number of seconds to sleep."""
        db = self._db
        db.execute("INSERT INTO rate_limits (key) VALUES (%s) ON CONFLICT (key) DO NOTHING", (self.key,))
        row = db.fetchone(
            "SELECT next_at, EXTRACT(EPOCH FROM clock_timestamp()) FROM rate_limits WHERE key = %s FOR UPDATE",
            (self.key,),
        )
        next_at, now = float(row[0]), float(row[1])
        slot = max(now, next_at)
        db.execute("UPDATE rate_limits SET next_at = %s, updated_at = now() WHERE key = %s", (slot + self.interval, self.key))
        db.commit()
        return slot - now

    def wait(self) -> None:
        if self._fallback is not None:
            self._fallback.wait()
            return
        try:
            delay = self._slot()
        except Exception as e:  # noqa: BLE001 — DB lost midway: degrade, do not stop TTS
            log.warning("shared rate limiter failed (%s) → switching to per-process", e)
            with contextlib.suppress(Exception):
                self._db.rollback()
            self._fallback = LocalRateLimiter(round(60.0 / self.interval))
            self._fallback.wait()
            return
        if delay > 0:
            time.sleep(delay)

    def close(self) -> None:
        with contextlib.suppress(Exception):
            self._db.close()


def build_rate_limiter(key: str, per_minute: int) -> LocalRateLimiter | SharedRateLimiter:
    """DATABASE_URL set and connectable → shared; otherwise per-process (stub render, dev machine)."""
    from storyforge.core import db as dbmod

    try:
        db = dbmod.DB(dbmod.database_url())
    except ConfigError as e:
        log.info("rate limiter per-process (%s)", e)
        return LocalRateLimiter(per_minute)
    except Exception as e:  # noqa: BLE001
        log.warning("cannot connect to Postgres (%s) → per-process rate limiter", e)
        return LocalRateLimiter(per_minute)
    return SharedRateLimiter(key, per_minute, db)


def _client():
    # Late import: the stub path needs no Google library.
    try:
        from google.cloud import texttospeech
    except ImportError as e:
        raise ConfigError(
            "google-cloud-texttospeech is missing — pip install -r requirements.txt"
        ) from e
    log.info("TTS authenticated via %s", load_settings().require_google_credentials())
    return texttospeech, texttospeech.TextToSpeechClient()


def clip_meta(text: str, voice_name: str, rate: float, sample_rate_hz: int) -> dict:
    return {"text": text, "voice": voice_name, "rate": round(rate, 3), "sample_rate_hz": sample_rate_hz}


def clip_is_cached(wav: Path, meta: dict) -> bool:
    """The WAV exists and the .json sidecar matches text + voice + rate exactly → no new API call."""
    side = wav.with_suffix(".json")
    if not (wav.exists() and side.exists()):
        return False
    try:
        return json.loads(side.read_text(encoding="utf-8")) == meta
    except (OSError, ValueError):
        return False


def _say_wav(text: str, choice: VoiceChoice, rate: float, cfg: VoiceConfig, out: Path) -> bytes:
    """One sentence with macOS `say` + ffmpeg rubberband: pitch by role, tempo by `rate` (D-069)."""
    if cfg.say is None:
        raise ConfigError("voice.yaml: provider macos_say needs a `say` block")
    lang, role = choice.language_code.split("-")[0], choice.name.rsplit("-", 1)[-1]
    if lang not in cfg.say.voice or role not in cfg.say.pitch:
        raise ConfigError(f"voice.yaml say: missing voice for lang={lang!r} or pitch for role {role!r}")
    raw_take, finished = out.with_suffix(".say.wav"), out.with_suffix(".tmp.wav")
    try:
        # text goes through stdin, not argv: a sentence starting with "-" would be taken by `say` as a flag
        subprocess.run(
            ["say", "-v", cfg.say.voice[lang], "-o", str(raw_take), f"--data-format=LEI16@{cfg.sample_rate_hz}", "-f", "-"],
            input=text.encode("utf-8"), check=True, capture_output=True, timeout=60,
        )
        trim_filter = "silenceremove=start_periods=1:start_threshold=-50dB,areverse"
        pitch_filter = f"rubberband=pitch={2 ** (cfg.say.pitch[role] / 12):.5f}:tempo={rate:.3f},{trim_filter},{trim_filter}"
        run_ffmpeg([
            "-i", str(raw_take), "-af", pitch_filter,
            "-ar", str(cfg.sample_rate_hz), "-ac", "1", "-c:a", "pcm_s16le", str(finished),
        ])
        return finished.read_bytes()
    except (OSError, subprocess.SubprocessError) as e:
        raise VoiceError(f"say failed on sentence {text[:60]!r}: {e}") from e
    finally:
        raw_take.unlink(missing_ok=True)
        finished.unlink(missing_ok=True)


LIVELY_TAKES = 4  # number of passing takes from which to pick the most lively one


def _pitch_swing(x, sr: int) -> float:
    """Amplitude of the voice's rise and fall: the span between the 10th and 90th pitch percentiles, in octaves."""
    import numpy as np

    f, n, height = [], sr * 64 // 1000, float(np.abs(x).max())
    for i in range(0, len(x) - n, n // 2):
        w = x[i:i + n]
        if np.abs(w).max() < .15 * height:
            continue
        w = w - w.mean()
        a = np.fft.irfft(np.abs(np.fft.rfft(w, 2 * n)) ** 2)[: n]
        k = int(a[sr // 400: sr // 70].argmax()) + sr // 400
        if a[k] > .45 * a[0]:
            f.append(sr / k)
    return float(np.log2(np.percentile(f, 90) / np.percentile(f, 10))) if len(f) > 4 else 0.0


MAX_SPEEDUP = 1.18  # sped up beyond this it sounds like a fast-forwarded tape


_TONE_MARKS = re.compile("[\u0300\u0301\u0303\u0309\u0323]")


def _syllable(word: str) -> str:
    """One spelling per syllable: "khoẻ" and "khỏe" are the same word, and transcribers write Southern "tui" as "tôi"."""
    d = unicodedata.normalize("NFD", word)
    word = _TONE_MARKS.sub("", d) + "".join(_TONE_MARKS.findall(d))
    return unicodedata.normalize("NFD", "tôi") if word == "tui" else word


def _fit_pair(a: str, b: str) -> float:
    """Overlap ratio between the approved sentence and what the machine heard, by words, ignoring punctuation and case."""
    separate = lambda s: [_syllable(w) for w in re.sub(r"\W+", " ", unicodedata.normalize("NFC", s.lower())).split()]
    return difflib.SequenceMatcher(None, separate(a), separate(b)).ratio()


def _heard_rude_word(approved: str, heard: str, banned: list[str]) -> bool:
    """Whether a rude word was heard that the approved line does not contain ("đẽo" slurred into a swear word)."""
    words = lambda s: set(re.findall(r"\w+", unicodedata.normalize("NFC", s.lower())))
    return bool((words(heard) - words(approved)) & set(banned))


def openai_voice(cfg: VoiceConfig, speaker: str, lang: str = "vi") -> OpenAIVoice:
    return cfg.directed.characters.get(speaker) or cfg.directed.defaults.get(lang, cfg.directed.default)


def openai_instructions(cfg: VoiceConfig, speaker: str, emotion: str, v: OpenAIVoice | None = None, reading: str = "") -> str:
    """The role's voice quality + how to read this line (written by the director; otherwise from `emotion`)."""
    v = v or openai_voice(cfg, speaker)
    if cfg.provider == "elevenlabs_tts":  # takes the line and nothing else: a note put in the text would be read aloud (D-087)
        return ""
    if cfg.provider == "gemini_tts":  # age, gender and accent belong to the voice itself; repeating them here makes it drift (D-083)
        return " ".join((reading or cfg.directed.emotion.get(emotion, "")).split())
    return " ".join(f"{v.style} {reading or cfg.directed.emotion.get(emotion, '')} Pronounce like a native Vietnamese speaker, every word clear, tone marks correct; pause one beat between two sentences.".split())


@dataclass(frozen=True)
class VoiceDirection:
    """The director's voice directions (`direct.studio voice`): voice by role, delivery by (scene, line)."""

    cast: dict[str, OpenAIVoice]
    reads: dict[tuple[int, int], tuple[str, float]]  # (scene, line) → (delivery, strength of audio processing 0..1)
    secs: dict[tuple[int, int], float] = field(default_factory=dict)  # (scene, line) → number of seconds the picture leaves for this line
    provider: str | None = None  # the voice ids belong to this provider; None = the one in voice.yaml


def voice_filter(v: OpenAIVoice, intensity: float) -> str:
    """ffmpeg filter applied after synthesis. `monster` layers a deeper copy underneath; `elder` trembles slightly, less bright."""
    base_filter = f"rubberband=pitch={2 ** (v.pitch / 12):.5f}:tempo={v.tempo:.3f}"
    if v.effect == "monster" and intensity > 0:
        return (
            f"{base_filter},asplit=2[a][b];[b]rubberband=pitch={2 ** (-7 / 12):.5f},lowpass=f=1500,volume={0.75 * intensity:.3f}[c];"
            f"[a][c]amix=inputs=2:normalize=0,bass=g={5 * intensity:.2f}:f=130,asoftclip=type=tanh:threshold={1 - 0.35 * intensity:.3f},"
            f"aecho=0.9:0.8:38:{0.02 + 0.14 * intensity:.3f}"
        )
    if v.effect == "elder" and intensity > 0:
        return f"{base_filter},vibrato=f=5.2:d={0.10 * intensity:.3f},tremolo=f=6.5:d={0.16 * intensity:.3f},treble=g={-4 * intensity:.2f}:f=5000"
    return base_filter


def _find_pauses(x, sr: int) -> list[tuple[float, float]]:
    """Silences ≥ 70 ms that fall between words, in seconds."""
    import numpy as np

    n = sr // 100
    rms = np.sqrt(np.mean(np.square(x[: len(x) // n * n].reshape(-1, n)), axis=1))
    silent_mask = rms < max(float(rms.max()) * 0.06, 1e-4)
    loud = np.flatnonzero(~silent_mask)
    out, start = [], None
    for k in range(int(loud[0]), int(loud[-1]) + 1) if len(loud) else []:
        if silent_mask[k] and start is None:
            start = k
        elif not silent_mask[k] and start is not None:
            if k - start >= 7:
                out.append((start / 100, k / 100))
            start = None
    return out


def _split_sentences(texts: list[str], rests: list[tuple[float, float]], start_s: float, end_s: float) -> list[tuple[float, float]] | None:
    """Choose the pauses that separate the sentences: close to the position proportional to word count, preferring long pauses. Not enough pauses → None."""
    n = len(texts) - 1
    if len(rests) < n:
        return None
    word_counts = [len(t.split()) for t in texts]
    time_marks = [start_s + (end_s - start_s) * sum(word_counts[: k + 1]) / sum(word_counts) for k in range(n)]
    picked = min(
        itertools.combinations(rests, n),
        key=lambda c: sum(abs((a + b) / 2 - m) - 1.5 * (b - a) for (a, b), m in zip(c, time_marks)),
        default=(),
    )
    breakpoints = [start_s, *(v for a, b in picked for v in (a, b)), end_s]
    return list(zip(breakpoints[::2], breakpoints[1::2]))


def _pace_ok(text: str, span_seconds: float) -> bool:
    """Whether the speaking rate sounds human: AI voices sometimes drawl or swallow whole sentences."""
    n = len(text.split())
    return 0.09 * n + 0.05 <= span_seconds <= 0.5 * n + 0.7


def _should_retry(e: BaseException) -> bool:
    """Retry on network errors, 429 and 5xx — but not once the quota of the day is gone."""
    import httpx

    if isinstance(e, httpx.HTTPStatusError):
        code = e.response.status_code
        return code >= 500 or (code == 429 and "per day" not in e.response.text)
    return isinstance(e, httpx.TransportError)


_READING: dict[str, LocalRateLimiter] = {}
_READING_LOCK = threading.Lock()


def _quota_name(cfg: VoiceConfig, voice: OpenAIVoice) -> str:
    cap = cfg.directed.cap
    return cfg.provider if cap and cap.shared else f"{cfg.provider}/{voice.model or cfg.directed.model}"


def _wait_reading(model: str, per_minute: int | None) -> None:
    """Space out readings per model. The shared limiter also counts transcriptions, so it cannot hold a cap on readings alone."""
    if per_minute:
        with _READING_LOCK:
            cap = _READING.setdefault(model, LocalRateLimiter(per_minute))
        cap.wait()


def _openai_api(cfg: VoiceConfig, voice: OpenAIVoice, guidance: str, lang: str, post):
    """(read a turn → WAV bytes, transcribe WAV bytes → text) through the OpenAI API."""
    app_settings = load_settings()
    app_settings.require("openai_api_key")
    oa, auth_headers, base_url = cfg.directed, {"Authorization": f"Bearer {app_settings.openai_api_key}"}, "https://api.openai.com/v1"

    def read(text: str) -> bytes:
        return post(f"{base_url}/audio/speech", headers=auth_headers, json={
            "model": voice.model or oa.model, "voice": voice.voice, "input": text, "instructions": guidance, "response_format": "wav",
        }).content

    def transcribe(wav: bytes) -> str:
        return post(f"{base_url}/audio/transcriptions", headers=auth_headers, files={"file": ("line.wav", wav)}, data={"model": oa.check_model, "language": lang}).json().get("text", "")

    return read, transcribe


def _gemini_api(cfg: VoiceConfig, voice: OpenAIVoice, guidance: str, lang: str, post):
    """The same pair through the Gemini API: `voice` is a library voice or a designed `voice_…` id (D-083)."""
    app_settings = load_settings()
    app_settings.require("gemini_api_key")
    ge, auth_headers, base_url = cfg.directed, {"x-goog-api-key": app_settings.gemini_api_key}, "https://generativelanguage.googleapis.com/v1beta"

    def read(text: str) -> bytes:
        content = {"type": "text", "text": text}
        if guidance:
            content["annotations"] = [{"type": "speech_metadata", "style": guidance}]
        r = post(f"{base_url}/interactions", headers=auth_headers, json={
            "model": voice.model or ge.model, "input": [{"type": "user_input", "content": [content]}],
            "response_format": {"type": "audio"}, "generation_config": {"speech_config": [{"voice": voice.voice}]},
        }).json()
        audio = [c["data"] for b in r.get("steps", []) for c in b.get("content", []) if c.get("type") == "audio" and c.get("data")]
        if not audio:
            raise VoiceError(f"Gemini TTS returned no audio for {text[:60]!r}")
        return base64.b64decode(audio[-1])

    return read, _gemini_listener(ge.check_model, lang, post)


def _gemini_listener(model: str, lang: str, post):
    """Transcribe WAV bytes → text. The listener is never told the approved line."""
    app_settings = load_settings()
    app_settings.require("gemini_api_key")
    auth_headers, base_url = {"x-goog-api-key": app_settings.gemini_api_key}, "https://generativelanguage.googleapis.com/v1beta"

    def transcribe(wav: bytes) -> str:
        r = post(f"{base_url}/models/{model}:generateContent", headers=auth_headers, json={"contents": [{"parts": [
            {"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav).decode()}},
            {"text": f"Transcribe this audio (language: {lang}) word for word, exactly as heard, even if it makes no sense. Return only the transcript."},
        ]}]}).json()
        return "".join(p.get("text", "") for c in r.get("candidates", []) for p in c.get("content", {}).get("parts", []))

    return transcribe


_ELEVEN = threading.BoundedSemaphore(2)  # the smallest plans run two readings at a time


def _elevenlabs_api(cfg: VoiceConfig, voice: OpenAIVoice, guidance: str, lang: str, post):
    """Read through ElevenLabs, listen back through Gemini: the reader does not judge itself (D-087)."""
    app_settings = load_settings()
    app_settings.require("elevenlabs_api_key")
    el = cfg.directed

    def read(text: str) -> bytes:
        with _ELEVEN:
            return post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice.voice}", headers={"xi-api-key": app_settings.elevenlabs_api_key},
                        params={"output_format": "wav_24000"}, json={"text": text, "model_id": voice.model or el.model, "language_code": lang}).content

    return read, _gemini_listener(el.check_model, lang, post) if el.check_model else None


def _openai_line(texts: list[str], lang: str, voice: OpenAIVoice, guidance: str, cfg: VoiceConfig, limiter, paths: list[Path], intensity: float = 1.0, sec: float | None = None) -> None:
    """Read a whole dialogue turn in one breath, then cut it at the pauses into sentences.

    Reading sentences one by one, the model gets two-syllable ones ("Ừ.") wrong and loses the intonation (measured 2026-12-23: 10/33 sentences).
    `sec` is the number of seconds the picture left: a longer take loses points, and may be sped up at most `MAX_SPEEDUP` times to fit.
    Read at most `takes` times, stopping at the first take that is heard back word-accurate, cuttable and well paced; out of takes, use the best one.
    """
    import httpx
    import numpy as np

    oa = cfg.directed
    whole_turn = " ".join(texts)

    @api_retry(predicate=_should_retry)
    def _post(url: str, **kw):
        limiter.wait()
        if url.endswith(("/interactions", "/audio/speech")):  # inside the retry: a repeated reading counts too
            _wait_reading(voice.model or oa.model, oa.readings_per_minute)
        r = httpx.post(url, timeout=90, **kw)
        reads = url.endswith(("/interactions", "/audio/speech")) or "/text-to-speech/" in url
        if reads and (r.is_success or (r.status_code == 429 and "per day" in r.text)):
            quota.record(_quota_name(cfg, voice), oa.cap, whole_turn, exhausted=not r.is_success)
        r.raise_for_status()
        return r

    read, transcribe = {"gemini_tts": _gemini_api, "elevenlabs_tts": _elevenlabs_api}.get(cfg.provider, _openai_api)(cfg, voice, guidance, lang, _post)

    raw_take = paths[0].with_suffix(".oa.wav")
    best_found, point_val, passed = None, -1.0, 0
    try:
        for _ in range(oa.takes):
            wav = read(whole_turn)
            raw_take.write_bytes(wav)
            pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(raw_take), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], capture_output=True, check=True).stdout
            x = np.frombuffer(pcm, dtype="<f4")
            loud = np.flatnonzero(np.abs(x) > max(float(np.abs(x).max()) * 0.03, 1e-4))
            if not len(loud):
                continue
            chunk_spans = _split_sentences(texts, _find_pauses(x, 16000), max(0.0, loud[0] / 16000 - 0.02), min(len(x), loud[-1] + 1600) / 16000)
            if chunk_spans is None:
                continue
            k = 1.0
            if oa.check_model:
                processed = raw_take.with_suffix(".loc.wav")  # listen to the PROCESSED version: the deep layer and distortion can swallow consonants and tone marks
                run_ffmpeg(["-i", str(raw_take), "-af", voice_filter(voice, intensity), "-ar", str(cfg.sample_rate_hz), "-ac", "1", str(processed)])
                heard = transcribe(processed.read_bytes())
                k = _fit_pair(whole_turn, heard) - 0.5 * _heard_rude_word(whole_turn, heard, oa.reject_heard)
            timing = all(_pace_ok(t, b - a) for t, (a, b) in zip(texts, chunk_spans))
            length = sum(b - a for a, b in chunk_spans) / voice.tempo
            d = k - 0.5 * (not timing) - (max(0.0, length / sec / MAX_SPEEDUP - 1) if sec else 0.0)
            if voice.lively and d >= oa.min_match:  # once the words are right, takes differ by how much they rise and fall
                passed += 1
                d += _pitch_swing(x, 16000)
            if d > point_val:
                best_found, point_val = (wav, chunk_spans, min(MAX_SPEEDUP, max(1.0, length / sec)) if sec else 1.0), d
            if point_val >= oa.min_match and (not voice.lively or passed >= LIVELY_TAKES):
                break
        if best_found is None:
            raise VoiceError(f"{cfg.provider}: no take could be cut into {len(texts)} sentences: {whole_turn[:60]!r}")
        if point_val < oa.min_match:
            log.warning("tts: %r only reached %.2f after %d takes", whole_turn[:50], point_val, oa.takes)
        raw_take.write_bytes(best_found[0])
        voice = voice.model_copy(update={"tempo": voice.tempo * best_found[2]})
        for p, (a, b) in zip(paths, best_found[1]):
            finished = p.with_suffix(".tmp.wav")
            run_ffmpeg([
                "-i", str(raw_take), "-af",
                f"atrim={max(0, a - 0.02):.3f}:{b + 0.03:.3f},asetpts=PTS-STARTPTS,{voice_filter(voice, intensity)},afade=t=in:d=0.01",
                "-ar", str(cfg.sample_rate_hz), "-ac", "1", "-c:a", "pcm_s16le", str(finished),
            ])
            finished.replace(p)
    except httpx.HTTPError as e:
        raise VoiceError(f"{cfg.provider} failed on turn {whole_turn[:60]!r}: {e}") from e
    finally:
        raw_take.unlink(missing_ok=True)
        raw_take.with_suffix(".loc.wav").unlink(missing_ok=True)


def _cfg_within_quota(cfg: VoiceConfig, todo: list[tuple[OpenAIVoice, str]]) -> dict[str, VoiceConfig]:
    """The config per quota, with as many takes as that quota can still pay for. Refuses the whole run when some lines would stay silent."""
    turns: dict[str, list[str]] = {}
    for v, text in todo:
        turns.setdefault(_quota_name(cfg, v), []).append(text)
    try:
        takes = {k: quota.plan(k, cfg.directed.cap, ts, cfg.directed.takes) for k, ts in turns.items()}
    except quota.QuotaError as e:
        raise VoiceError(str(e)) from e
    block = {"gemini_tts": "gemini", "elevenlabs_tts": "elevenlabs"}.get(cfg.provider, "openai")
    return {k: cfg if n == cfg.directed.takes else cfg.model_copy(update={block: cfg.directed.model_copy(update={"takes": n})}) for k, n in takes.items()}


def _synthesize_openai(units, lang: str, cfg: VoiceConfig, out_dir: Path, limiter, direction: VoiceDirection | None = None) -> list[SentenceClip]:
    """Read by dialogue turn, six turns at a time; cached per turn (changing one sentence re-reads the whole turn)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    batches = []
    for i, sents in enumerate(units, start=1):
        for _, group_members in itertools.groupby(enumerate(sents), key=lambda v: (v[1].line_idx, v[1].speaker)):
            batches.append((i, list(group_members)))

    def prepare(v) -> tuple:
        i, group_members = v
        texts, u0 = [u.text for _, u in group_members], group_members[0][1]
        paths = [out_dir / f"{i:02d}-{j:02d}.wav" for j, _ in group_members]
        check_request_bytes(" ".join(texts), cfg.limits.max_request_bytes)
        ov = (direction and direction.cast.get(u0.speaker)) or openai_voice(cfg, u0.speaker, lang)
        reading, intensity = direction.reads.get((i, u0.line_idx), ("", 1.0)) if direction else ("", 1.0)
        guidance = openai_instructions(cfg, u0.speaker, u0.emotion, ov, reading)
        sec = direction.secs.get((i, u0.line_idx)) if direction else None
        extra_parts = {} if (ov.tempo, ov.effect) == (1.0, "none") else {"tempo": ov.tempo, "effect": voice_filter(ov, intensity)}
        metas = [
            {"provider": cfg.provider, "model": ov.model or cfg.directed.model, "voice": ov.voice, "pitch": ov.pitch, "style": guidance,
             "rate_hz": cfg.sample_rate_hz, "text": t, "line": texts} | extra_parts | ({"lively": True} if ov.lively else {}) | ({"sec": sec} if sec else {})
            for t in texts
        ]
        stale = not all(clip_is_cached(p, m) for p, m in zip(paths, metas))
        return i, group_members, texts, paths, metas, stale, ov, guidance, intensity, sec

    turns = [prepare(v) for v in batches]
    limited = _cfg_within_quota(cfg, [(t[6], " ".join(t[2])) for t in turns if t[5]])

    def work_on(t) -> list[SentenceClip]:
        i, group_members, texts, paths, metas, stale, ov, guidance, intensity, sec = t
        if stale:
            for p in paths:
                p.with_suffix(".json").unlink(missing_ok=True)
            _openai_line(texts, lang, ov, guidance, limited[_quota_name(cfg, ov)], limiter, paths, intensity, **({"sec": sec} if sec else {}))
            for p, m in zip(paths, metas):
                p.with_suffix(".json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        return [SentenceClip(i, j, u.text, probe_duration(p), p, u.speaker, u.line_idx) for (j, u), p in zip(group_members, paths)]

    with ThreadPoolExecutor(6) as ex:
        return [c for ds in ex.map(work_on, turns) for c in ds]


def synthesize_sentences(
    units: list[list[SentenceUnit]],
    lang: str,
    voice_cfg: VoiceConfig,
    out_dir: Path,
    cast: dict[str, VoiceChoice],
    direction: VoiceDirection | None = None,
) -> list[SentenceClip]:
    """One request per sentence, voice by speaker. Returns clips with real durations, NOT yet joined.

    The narrator is always voice_cfg.narrator[lang]; characters come from `cast` (produce/casting.py);
    each sentence's rate = the voice's base rate + the line's emotion. A sentence that already has a WAV + matching sidecar
    skips the API — re-rendering one broken sentence only needs that WAV deleted.
    """
    if direction and direction.provider:
        voice_cfg = VoiceConfig.model_validate(voice_cfg.model_dump() | {"provider": direction.provider})
    is_local = voice_cfg.provider == "macos_say"
    if voice_cfg.provider in ("openai_tts", "gemini_tts", "elevenlabs_tts"):
        limiter = LocalRateLimiter(voice_cfg.limits.requests_per_minute)
        try:
            return _synthesize_openai(units, lang, voice_cfg, out_dir, limiter, direction)
        finally:
            limiter.close()
    tts, client = (None, None) if is_local else _client()
    limiter = LocalRateLimiter(60_000) if is_local else build_rate_limiter(f"tts:{voice_cfg.provider}", voice_cfg.limits.requests_per_minute)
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
                if is_local:  # changing the base voice/pitch means re-reading, and it is not confused with a Chirp WAV
                    role = choice.name.rsplit("-", 1)[-1]
                    meta |= {"provider": "macos_say", "say": voice_cfg.say.voice.get(lang), "pitch": voice_cfg.say.pitch.get(role)}
                if clip_is_cached(path, meta):
                    log.info("tts cache %s", path.name)
                else:
                    side = path.with_suffix(".json")
                    # Delete the old sidecar BEFORE writing the WAV: a crash midway leaves a partial WAV + old sidecar
                    # as a false "matching" pair that clip_is_cached would accept next time. No sidecar = no cache.
                    side.unlink(missing_ok=True)
                    path.write_bytes(_say_wav(u.text, choice, rate, voice_cfg, path) if is_local else _one(u.text, choice, rate))
                    side.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
                dur = probe_duration(path)
                log.info("tts %s [%s %.2f] %.2fs %s", path.name, choice.name.rsplit("-", 1)[-1], rate, dur, u.text[:50])
                clips.append(SentenceClip(scene_i, j, u.text, dur, path, u.speaker, u.line_idx))
    finally:
        limiter.close()
    return clips


def concat_voice(
    clips: list[SentenceClip], pauses: PauseCfg, rate: int, out_wav: Path
) -> Timeline:
    """Join the sentence WAVs in order, inserting silences, with one ffmpeg command.

    The Timeline is COMPUTED from each clip's ffprobe duration and then checked against
    the joined file's duration — the two numbers must match within 50 ms.
    """
    tl = plan_timeline(clips, pauses)

    args: list[str] = []
    parts: list[str] = []
    fmt = f"aformat=sample_fmts=s16:sample_rates={rate}:channel_layouts=mono"

    # lead-in is a separate silence source
    args += ["-f", "lavfi", "-t", f"{pauses.lead_in:.3f}", "-i", f"anullsrc=r={rate}:cl=mono"]
    parts.append(f"[0:a]{fmt}[s0]")
    labels = ["[s0]"]

    for i, clip in enumerate(clips):
        args += ["-i", str(clip.path)]
        nxt = clips[i + 1] if i + 1 < len(clips) else None
        pad = pause_after(clip, nxt, pauses)
        k = i + 1
        parts.append(f"[{k}:a]{fmt},apad=pad_dur={pad:.3f}[s{k}]")
        labels.append(f"[s{k}]")

    parts.append("".join(labels) + f"concat=n={len(labels)}:v=0:a=1[out]")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [*args, "-filter_complex", ";".join(parts), "-map", "[out]", "-c:a", "pcm_s16le", str(out_wav)],
        log_path=out_wav.with_suffix(".ffmpeg.log"),
    )

    got = probe_duration(out_wav)
    if abs(got - tl.total_s) > 0.05:
        raise VoiceError(
            f"joined file duration {got:.3f}s differs from the timeline {tl.total_s:.3f}s"
        )
    return tl
