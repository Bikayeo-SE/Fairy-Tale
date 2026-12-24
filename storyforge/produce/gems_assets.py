"""Gems-cutout assets (spec section 4 + rig spec): a background per scene × format, ONE RGBA rig per character
(standard pose by body, keypoints + mouth anchor by Gemini vision), six mouth sprites per character.

Cache + manifest like images.py/chars.py. Safety block → escalation ladder per asset type
`style.yaml styles.gems-cutout.ladders.{background,rig,mouth}` (I3), ladder exhausted → human queue
(D-020). ProviderError propagates (fail closed). Prompts start with the prefixes BG_PREFIX… (defined
here; stubs.FakeGemsGen looks at the prefix to know the type); the real prompts ONLY describe technique.

Rigs are written atomically (I1): the image goes to `.tmp.png`, renamed only after the vision keypoints are done; old meta/manifest
are deleted BEFORE generating so a failed vision call cannot leave "new image + old anchors" matching the cache. `raw_sha1`
in meta/manifest lets a cache hit check against the real raw file. `ANCHOR_VERSION` in meta/manifest so that
changing how anchors are asked for makes old rigs cache-miss by themselves; `reanchor_rig` re-anchors the EXISTING image (D-039) when G1 only faults the anchors.
When the cache misses because the ANCHORS are stale (anchor_version, keypoint set, sha mismatch), `generate_rig` also re-anchors the old
image first, generating a new image only when no usable image remains or when `force=True` (the gate demands a different picture).

The directory roots (`scenes_root`, `chars_root`) are passed in by the pipeline: real = assets/, stub = work/assets/.

Mouth: `manifest["mouth"]["prompt_sha1"]` = sha1 (8 characters) of `mouth_prompt(look, gems, palette)` at
step 0 (empty ladder/note) — like `ANCHOR_VERSION` for rigs, editing the wording in `mouth_suffix`/`style.yaml`
(D-041) makes the old cache miss by itself instead of having to delete `assets/chars/` by hand.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image

from storyforge.animate import asset_check, keying
from storyforge.comply.llm import LLM
from storyforge.comply.models import ProviderError
from storyforge.core.config import (
    GemsStyleCfg,
    ImagesConfig,
    PaletteDef,
    StyleConfig,
    TaleConfig,
    load_rig,
)
from storyforge.ingest.script_parser import Scene, Script
from storyforge.produce.chars import CharSheet
from storyforge.produce.imagegen import (
    GenRequest,
    ImageGen,
    SafetyBlocked,
    png_bytes_to_file,
)
from storyforge.produce.images import ImagesNeedHuman, queue_for_human

log = logging.getLogger(__name__)

# Prompt prefix per asset type — one source for both production and stub (stubs.py imports from here).
BG_PREFIX = "Scene background"
MOUTH_PREFIX = "Mouth shape grid"
SHEET_PREFIX = "Character sheet"
RIG_PREFIX = "Rig pose"


def _sha1_8(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()[:8]


@dataclass
class Background:
    idx: int
    path: Path
    prompt: str
    attempts: int
    ladder_step: int


def _load_manifest(d: Path) -> dict:
    p = d / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _save_manifest(d: Path, m: dict) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")


def _join(*parts: str) -> str:
    return " ".join(" ".join(p.split()) for p in parts if p and p.strip())


# ---------------------------------------------------------------- backgrounds


def background_prompt(scene: Scene, gems: GemsStyleCfg, palette: PaletteDef, ladder: str = "", note: str = "") -> str:
    head = f"{BG_PREFIX} {scene.idx}: {' '.join((scene.background or '').split())}."
    return _join(head, f"{ladder}." if ladder else "", f"Note: {note}." if note else "", gems.style_text(palette), gems.background_suffix)


def generate_background(
    scene: Scene, story_id: str, gems: GemsStyleCfg, palette: PaletteDef, style: StyleConfig,
    cfg: ImagesConfig, gen: ImageGen, scenes_root: Path, *, force: bool = False, note: str = "",
) -> Background | None:
    """One background for one scene in the format of `style`. None = safety ladder exhausted."""
    d = scenes_root / story_id / style.render.format
    path = d / f"bg_{scene.idx:02d}.png"
    manifest = _load_manifest(d)
    key = f"bg_{scene.idx}"
    if path.exists() and not force and key in manifest:
        m = manifest[key]
        return Background(scene.idx, path, m["prompt"], m["attempts"], m["ladder_step"])

    attempts = manifest.get(key, {}).get("attempts", 0) if force else 0
    # I1: remove the old entry from the manifest before writing the new image — if it dies midway the next run does not cache-hit the half-done one
    if manifest.pop(key, None) is not None:
        _save_manifest(d, manifest)
    prompt = ""
    ladders = gems.ladders.background
    for step, ladder in enumerate(ladders):
        prompt = background_prompt(scene, gems, palette, ladder, note)
        attempts += 1
        try:
            data = gen.generate(GenRequest(cfg.models.asset, prompt, (), style.render.aspect_ratio, cfg.sizes.asset))
        except SafetyBlocked as e:
            log.warning("scene %d background blocked (step %d/%d): %s", scene.idx, step + 1, len(ladders), e)
            continue
        png_bytes_to_file(data, path)
        manifest[key] = {
            "prompt": prompt, "attempts": attempts, "ladder_step": step, "note": note,
            "model": cfg.models.asset, "created_at": datetime.now(UTC).isoformat(),
        }
        _save_manifest(d, manifest)
        return Background(scene.idx, path, prompt, attempts, step)

    manifest[key] = {"prompt": prompt, "attempts": attempts, "ladder_step": None, "blocked": True}
    _save_manifest(d, manifest)
    return None


def frame_description(scene: Scene) -> str:
    """Composited-frame description for the VLM rubric (G1 composited-frame tier): background + characters present (id, pose, position).

    The background only has `background` (no people); the composited frame has characters — comparing a frame with people against an empty-background
    description makes `matches_prompt` report a mismatch and wrongly block the whole story after render money has been paid (I2).
    The description is data to compare against, not an instruction to the model."""
    chars = ", ".join(f"{c.id} ({c.pose}, {c.pos})" for c in scene.chars) or "no characters"
    return f"{(scene.background or '').strip()}; characters in frame: {chars}"


def build_backgrounds(
    script: Script, gems: GemsStyleCfg, palette: PaletteDef, style: StyleConfig,
    cfg: ImagesConfig, gen: ImageGen, scenes_root: Path, human_queue_dir: Path,
) -> list[Background]:
    out: list[Background] = []
    blocked: list[int] = []
    for sc in script.scenes:
        bg = generate_background(sc, script.story_id, gems, palette, style, cfg, gen, scenes_root)
        if bg is None:
            blocked.append(sc.idx)
        else:
            out.append(bg)
    if blocked:
        prompts = {s.idx: s.background or "" for s in script.scenes if s.idx in blocked}
        path = queue_for_human(script, blocked, human_queue_dir, reason="safety_ladder_exhausted", prompts=prompts)
        raise ImagesNeedHuman(path, blocked)
    return out


# ---------------------------------------------------------------- characters (shared by rig + mouth)


def needed_chars(script: Script) -> list[str]:
    """Characters present in scenes, in order of appearance, without duplicates."""
    return list(dict.fromkeys(c.id for s in script.scenes for c in s.chars))


def character_look(script: Script, tale: TaleConfig, char: str) -> str:
    """The script's `look`, else the tale's character_sheets description."""
    prof = script.characters.get(char)
    if prof is not None and prof.look:
        return prof.look
    return tale.sheet_description(char)


# Rig pose by body (rig spec §2.2): no part covers another, so it can be cut by keypoints.
_RIG_POSE = {
    # First real render: `ba`/`co-be` were drawn with arms hanging against the body → check_rig reported "0% leg gap".
    # Ask outright for visible BACKGROUND gaps, not just "clearly separated".
    # Second real render: asking for a gap between the two THIGHS was the wrong place — clothing covers the thighs even when the shins
    # below the hem are clearly apart. Ask at the SHINS, exactly where check_rig measures (D-040).
    "humanoid": "standing straight, full body, three-quarter view facing RIGHT, both arms held COMPLETELY CLEAR of the body, angled down about 40 degrees — a clearly visible gap of background between each arm and the body, not touching the body, not resting on the hips; the two legs apart from each other, with a clearly visible gap of background between the two SHINS (the part below the knee); no arm or leg covers the body",
    "humanoid_robe": "standing straight, full body, three-quarter view facing RIGHT, both arms held COMPLETELY CLEAR of the body, angled down about 40 degrees — a clearly visible gap of background between each arm and the body, not touching the body, not resting on the hips; a skirt/long robe covers the legs completely as one continuous piece down to near the ankles, both feet visible below the hem; no arm covers the body",
    "quadruped": "standing in side view facing RIGHT, the four legs clearly separated from each other, tail clear of the body, no leg covers another",
    "bird": "perched in side view facing RIGHT, the wing near the camera slightly raised away from the body, tail clear of the body",
}


def rig_prompt(look: str, body: str, gems: GemsStyleCfg, palette: PaletteDef, ladder: str = "", note: str = "") -> str:
    head = f"{RIG_PREFIX} ({body}) {' '.join(look.split())}, {_RIG_POSE[body]}."
    return _join(head, f"{ladder}." if ladder else "", f"Note: {note}." if note else "", gems.style_text(palette), gems.rig_suffix)


def _char_dir(chars_root: Path, slug: str, char: str) -> Path:
    d = chars_root / slug / char
    d.mkdir(parents=True, exist_ok=True)
    return d


def _refs(sheets: dict[str, CharSheet], char: str) -> tuple[Path, ...]:
    return sheets[char].refs if char in sheets else ()


# ---------------------------------------------------------------- rig

ANCHOR_VERSION = 3
"""Version of how anchors are asked for (prompt + schema of `rig_anchor`). Written into rig.json/manifest; bumping it makes every
old rig cache-miss by itself in `load_rig_asset` (no manual deletion). v2 = D-039: ask each joint as an object
`{x, y}` instead of a 2-number array — arrays made the model return `[y, x]` for some joints (measured on 4 real rigs:
4–6 points off per character, down to 0 after the schema change). v3 = D-040: ask paired joints by IMAGE HALF instead of
"near/far from camera" — in a front-on drawing both sides are equally far from the camera, so the old question was meaningless."""


@dataclass
class RigAsset:
    char: str
    body: str
    raw_path: Path  # Gemini image on magenta (colour count, regeneration)
    path: Path  # keyed RGBA rig.png
    meta_path: Path  # rig.json
    keypoints: dict[str, tuple[float, float]]  # normalised 0–1
    mouth_center: tuple[float, float]
    mouth_width: float
    raw_sha1: str
    attempts: int
    ladder_step: int

    def meta(self) -> dict:
        """The coordinate part of rig.json + the anchoring version (generate_rig also writes body/facing/raw_sha1).
        Coordinates in rig.json are still normalised [x, y] pairs — `{x, y}` is only how vision is ASKED."""
        return {
            "anchor_version": ANCHOR_VERSION,
            "keypoints": {k: list(v) for k, v in self.keypoints.items()},
            "mouth_center": list(self.mouth_center),
            "mouth_width": self.mouth_width,
        }


def rig_schema(keypoints: list[str]) -> dict:
    # Axis names are in the schema: a 2-number array has no names, so the model picks the order itself (D-039).
    pt = {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}}, "required": ["x", "y"]}
    return {
        "type": "object",
        "properties": {
            "keypoints": {"type": "object", "properties": {k: pt for k in keypoints}, "required": list(keypoints)},
            "mouth_center": pt,
            "mouth_width": {"type": "number"},
        },
        "required": ["keypoints", "mouth_center", "mouth_width"],
    }


# Joint descriptions for the vision prompt (key = keypoint in config/rig.yaml)
# Paired joints are asked by IMAGE HALF, not "near/far from camera": `_l` = the stroke in the RIGHT half of the image = the NEAR layer. The rig faces
# right so the right half is the side near the camera; in a front-on drawing both sides are equally far, and calling either one near
# is fine — as long as it is consistent, and `rig_anchor` enforces this convention geometrically (D-040).
_KP_LABELS = {
    "head_top": "top of the head", "neck": "neck (where the head joins the body)", "shoulder_l": "shoulder in the RIGHT HALF of the image", "shoulder_r": "shoulder in the LEFT HALF of the image",
    "elbow_l": "elbow in the RIGHT HALF of the image", "elbow_r": "elbow in the LEFT HALF of the image", "wrist_l": "wrist in the RIGHT HALF of the image", "wrist_r": "wrist in the LEFT HALF of the image",
    "hip": "hip (middle of the pelvis)", "knee_l": "knee in the RIGHT HALF of the image", "knee_r": "knee in the LEFT HALF of the image", "ankle_l": "ankle in the RIGHT HALF of the image", "ankle_r": "ankle in the LEFT HALF of the image",
    "hem": "middle of the skirt hem (bottom edge of the skirt/long robe)", "foot_near": "foot near the camera", "foot_far": "foot far from the camera",
    "nose": "tip of the nose", "nape": "nape (where the head joins the body)", "shoulder": "shoulder", "tail_root": "base of the tail", "tail_tip": "tip of the tail",
    "front_near_root": "root of the front leg near the camera", "front_near_foot": "foot of the front leg near the camera", "front_far_root": "root of the front leg far from the camera", "front_far_foot": "foot of the front leg far from the camera",
    "back_near_root": "root of the back leg near the camera", "back_near_foot": "foot of the back leg near the camera", "back_far_root": "root of the back leg far from the camera", "back_far_foot": "foot of the back leg far from the camera",
    "beak": "tip of the beak", "body_center": "centre of the body", "wing_root": "base of the wing", "wing_tip": "tip of the wing", "feet": "feet",
}


def rig_anchor_prompt(width: int, height: int, body: str, keypoints: list[str]) -> str:
    """Ask for keypoints + mouth anchor in PIXELS on the W×H image, one call (rig spec §2.2)."""
    items = "; ".join(f"{k} = {_KP_LABELS.get(k, k)}" for k in keypoints)
    # "(<body>)" is the token stubs._body_in reads so StubVision returns the right keypoint set; keep the form.
    return (
        f"The image is a cartoon character ({body}) on a magenta background, size {width}×{height} pixels. "
        f"The coordinate origin is at the TOP-LEFT CORNER: x grows to the RIGHT (0 ≤ x < {width}), y grows DOWNWARDS (0 ≤ y < {height}). "
        f"Return JSON: keypoints = an object with the joints {items}, each joint being "
        f'{{"x": <horizontal pixel>, "y": <vertical pixel>}}; mouth_center = {{"x": …, "y": …}} centre of the mouth in PIXELS; '
        f"mouth_width = width of the mouth in PIXELS. Place each point EXACTLY at the centre of that joint on the drawing, not a rough estimate. Return numbers only."
    )


# Joint chains of one limb, which must be swapped as a WHOLE CHAIN when the side is assigned wrongly (shoulder–elbow–wrist; knee–ankle).
# Bodies with no `_l`/`_r` pair at all (quadruped, bird) are not touched.
_Z_CHAINS = (("shoulder", "elbow", "wrist"), ("knee", "ankle"))


def _enforce_near_far(kp: dict[str, tuple[float, float]], raw_name: str) -> dict[str, tuple[float, float]]:
    """Enforce the draw-layer convention: in each limb chain, `_l` (NEAR layer) must lie in the RIGHT half of the image relative to `_r`.
    Near/far here is DRAW order, not anatomy, so it is derived from the geometry at hand rather than asked of vision
    (D-040). Decided by the first joint in the chain whose two sides differ in x (knees with equal x → look at the ankles);
    if the whole chain has equal x, either assignment is the same, leave it."""
    out = dict(kp)
    for chain in _Z_CHAINS:
        stems = [s for s in chain if f"{s}_l" in out and f"{s}_r" in out]
        decider = next((s for s in stems if out[f"{s}_l"][0] != out[f"{s}_r"][0]), None)
        if decider is None or out[f"{decider}_l"][0] > out[f"{decider}_r"][0]:
            continue
        for s in stems:
            out[f"{s}_l"], out[f"{s}_r"] = out[f"{s}_r"], out[f"{s}_l"]
        log.info("rig anchors %s: swapped chain %s (_l ↔ _r) based on %s — _l must be in the right half of the image", raw_name, "/".join(stems), decider)
    return out


def rig_anchor(vision: LLM, raw_path: Path, body: str, keypoints: list[str]) -> tuple[dict[str, tuple[float, float]], tuple[float, float], float]:
    """One vision call per rig. Takes pixels → normalises by the real image size; if every number is already ≤ 1, takes them
    as is. Each joint is an object `{x, y}` (D-039 — axis names live in the schema, not a 2-number array).
    After normalising, enforce the convention `_l` = stroke in the right half of the image (`_enforce_near_far`, D-040).
    Missing keypoint / broken / out of frame → ProviderError (fail closed, D-034)."""
    with Image.open(raw_path) as im:
        iw, ih = im.size
    data, _ver = vision.generate_json(rig_anchor_prompt(iw, ih, body, keypoints), rig_schema(keypoints), 0.0, (raw_path,))
    try:
        kp_raw = {k: (float(v["x"]), float(v["y"])) for k, v in data["keypoints"].items()}
        cx, cy = float(data["mouth_center"]["x"]), float(data["mouth_center"]["y"])
        mw = float(data["mouth_width"])
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as e:
        raise ProviderError(f"rig anchors: broken response {str(data)[:200]!r} — {raw_path.name}") from e
    missing = [k for k in keypoints if k not in kp_raw]
    if missing:
        raise ProviderError(f"rig anchors: missing keypoints {missing} — {raw_path.name}")
    vals = [v for p in kp_raw.values() for v in p] + [cx, cy, mw]
    if max(vals) > 1 + ANCHOR_TOL:  # pixels → normalised (already normalised but off by ≤ 2 % is clamped below, not divided again)
        kp = {k: (x / iw, y / ih) for k, (x, y) in kp_raw.items()}
        cx, cy, mw = cx / iw, cy / ih, mw / iw
    else:
        kp = kp_raw
    # strokes touching the edge → vision often returns 1–2 % outside: clamp to [0, 1]; further out means wrong anchors → fail closed
    bad = {k: v for k, v in kp.items() if _clamp01(v[0]) is None or _clamp01(v[1]) is None}
    if bad or _clamp01(cx) is None or _clamp01(cy) is None or not (0 < mw <= 1):
        raise ProviderError(f"rig anchors out of frame: {bad or ''} mouth=({cx:.3f}, {cy:.3f}, {mw:.3f}) — {raw_path.name}")
    kp = _enforce_near_far({k: (_clamp01(x), _clamp01(y)) for k, (x, y) in kp.items()}, raw_path.name)
    return {k: kp[k] for k in keypoints}, (_clamp01(cx), _clamp01(cy)), mw


ANCHOR_TOL = 0.02  # normalised coordinates may exceed [0, 1] by at most 2 % and are clamped; beyond that vision anchored wrongly


def _clamp01(v: float) -> float | None:
    """Clamp v to [0, 1] if within (−ANCHOR_TOL, 1 + ANCHOR_TOL); outside → None (the caller reports the error)."""
    if not -ANCHOR_TOL < v < 1 + ANCHOR_TOL:
        return None
    return min(1.0, max(0.0, v))


def _rig_from_meta(char: str, body: str, d: Path, m: dict, mm: dict) -> RigAsset:
    return RigAsset(
        char, body, d / "rig.raw.png", d / "rig.png", d / "rig.json",
        {k: (float(v[0]), float(v[1])) for k, v in m["keypoints"].items()},
        (float(m["mouth_center"][0]), float(m["mouth_center"][1])), float(m["mouth_width"]),
        m["raw_sha1"], mm["attempts"], mm["ladder_step"],
    )


def load_rig_asset(char: str, body: str, chars_root: Path, slug: str) -> RigAsset | None:
    """Read an existing rig (no generation). None if a file is missing, the body differs, or raw was replaced behind its back."""
    d = chars_root / slug / char
    raw, out, meta = d / "rig.raw.png", d / "rig.png", d / "rig.json"
    manifest = _load_manifest(d)
    if not (raw.exists() and out.exists() and meta.exists() and "rig" in manifest):
        return None
    m = json.loads(meta.read_text(encoding="utf-8"))
    if m.get("anchor_version") != ANCHOR_VERSION:
        # the anchor prompt/schema changed → old anchors are not comparable to new ones; redo rather than trust old numbers
        log.warning("rig %s: anchor_version %s ≠ %d → cache rejected", char, m.get("anchor_version"), ANCHOR_VERSION)
        return None
    if m.get("body") != body or m.get("raw_sha1") != _sha1_8(raw):
        log.warning("rig %s: meta (body=%s, sha1=%s) does not match raw/body → cache rejected", char, m.get("body"), m.get("raw_sha1"))
        return None
    want = set(load_rig().bodies[body].keypoints)
    have = set(m.get("keypoints", {}))
    if have != want:
        # rig.yaml changed the keypoint set after rig.json was written → redo (vision re-anchors) instead of a KeyError in check_rig/build_puppet
        log.warning("rig %s: rig.json lacks keypoints %s / has extra %s compared with rig.yaml → cache rejected", char, sorted(want - have), sorted(have - want))
        return None
    return _rig_from_meta(char, body, d, m, manifest["rig"])


def generate_rig(
    char: str, body: str, look: str, sheet_refs: tuple[Path, ...], slug: str, gems: GemsStyleCfg, palette: PaletteDef,
    cfg: ImagesConfig, gen: ImageGen, vision: LLM, chars_root: Path, *, force: bool = False, note: str = "",
) -> RigAsset | None:
    """Generate on magenta → key → vision keypoints + mouth anchor → rig.png/rig.json. None = safety ladder exhausted.
    Atomic (I1): raw/keyed written to `.tmp.png`, vision runs on the tmp; only if valid `os.replace` and then write meta + manifest.
    Old meta/manifest are deleted BEFORE generating so a failed vision call cannot leave "new image + old anchors" matching the cache."""
    keypoints = load_rig().bodies[body].keypoints
    d = _char_dir(chars_root, slug, char)
    raw, out, meta = d / "rig.raw.png", d / "rig.png", d / "rig.json"
    if not force:
        cached = load_rig_asset(char, body, chars_root, slug)
        if cached is not None:
            return cached
        # The cache missed because the ANCHORS are stale (anchor_version, keypoint set, sha mismatch), not because the
        # picture is missing: ask vision again on the existing image first — a new image costs many times one vision
        # call, and the old picture is usually still good. ProviderError propagates (fail closed): a vision error must NOT
        # silently turn into "oh well, buy a new image". force=True is the gate demanding a different picture → skip.
        if raw.exists() and out.exists():
            try:
                again = reanchor_rig(char, body, slug, vision, chars_root)
            except OSError as e:  # the image on disk is broken/unreadable → the only way is a new image
                log.warning("rig %s: cannot read the old image (%s) → generating a new one", char, e)
            else:
                if again is not None:
                    log.info("rig %s: re-anchored the old image instead of generating a new one (sha1=%s)", char, again.raw_sha1)
                    return again
    manifest = _load_manifest(d)
    attempts = manifest.get("rig", {}).get("attempts", 0) if force else 0
    meta.unlink(missing_ok=True)
    if manifest.pop("rig", None) is not None:
        _save_manifest(d, manifest)
    raw_tmp, out_tmp = d / "rig.raw.tmp.png", d / "rig.tmp.png"
    prompt = ""
    ladders = gems.ladders.rig
    for step, ladder in enumerate(ladders):
        prompt = rig_prompt(look, body, gems, palette, ladder, note)
        attempts += 1
        try:
            data = gen.generate(GenRequest(cfg.models.asset, prompt, sheet_refs, "1:1", cfg.sizes.asset))
        except SafetyBlocked as e:
            log.warning("rig %s blocked (step %d/%d): %s", char, step + 1, len(ladders), e)
            continue
        try:
            png_bytes_to_file(data, raw_tmp)
            with Image.open(raw_tmp) as im:
                keying.key_color(im, gems.keying).save(out_tmp, "PNG")
            kps, center, width = rig_anchor(vision, raw_tmp, body, keypoints)
        except BaseException as e:
            # the image was paid for but vision anchoring failed → still delete the tmp (I1: no unanchored image may slip into the cache); log sha1 so
            # a rerun shows clearly which image was lost
            if raw_tmp.exists():
                log.error("rig %s: dropping raw image sha1=%s because of %s: %s", char, _sha1_8(raw_tmp), type(e).__name__, e)
            raw_tmp.unlink(missing_ok=True)
            out_tmp.unlink(missing_ok=True)
            raise
        sha = _sha1_8(raw_tmp)
        os.replace(raw_tmp, raw)
        os.replace(out_tmp, out)
        asset = RigAsset(char, body, raw, out, meta, kps, center, width, sha, attempts, step)
        meta.write_text(json.dumps({"body": body, "facing": "right", "raw_sha1": sha, **asset.meta()}, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest["rig"] = {
            "prompt": prompt, "attempts": attempts, "ladder_step": step, "note": note, "raw_sha1": sha, "body": body,
            "refs": [str(p) for p in sheet_refs], "model": cfg.models.asset, "vision": getattr(vision, "model", "?"),
            "anchor_version": ANCHOR_VERSION, "created_at": datetime.now(UTC).isoformat(),
        }
        _save_manifest(d, manifest)
        return asset

    manifest["rig"] = {"prompt": prompt, "attempts": attempts, "ladder_step": None, "blocked": True}
    _save_manifest(d, manifest)
    return None


def reanchor_rig(char: str, body: str, slug: str, vision: LLM, chars_root: Path) -> RigAsset | None:
    """Re-anchor an EXISTING rig: run `rig_anchor` on the old `rig.raw.png`, rewrite rig.json + manifest.

    Does not call `ImageGen` — when the anchors are wrong but the drawing is good, a new image only costs money. `rig.raw.png` and
    `rig.png` are untouched so `raw_sha1` stays. Missing image (raw or keyed), or an old image drawn
    for a DIFFERENT body (the pose depends on the body → the picture itself is wrong) → None so the caller generates an image. Vision error →
    ProviderError propagates (fail closed); the old rig.json is left alone since it is still the anchor set of that very image, and G1
    scores it again next round."""
    d = chars_root / slug / char
    raw, out, meta = d / "rig.raw.png", d / "rig.png", d / "rig.json"
    if not (raw.exists() and out.exists()):
        log.warning("rig %s: no old image to re-anchor (%s) → generating a new one", char, raw)
        return None
    if meta.exists():
        old_body = json.loads(meta.read_text(encoding="utf-8")).get("body")
        if old_body != body:
            log.warning("rig %s: the old image was drawn for body=%s, now %s is needed → generating a new one", char, old_body, body)
            return None
    kps, center, width = rig_anchor(vision, raw, body, load_rig().bodies[body].keypoints)
    sha = _sha1_8(raw)
    manifest = _load_manifest(d)
    mm = dict(manifest.get("rig", {}))
    attempts = mm.get("attempts", 0) + 1
    step = mm.get("ladder_step") or 0
    asset = RigAsset(char, body, raw, out, meta, kps, center, width, sha, attempts, step)
    meta.write_text(json.dumps({"body": body, "facing": "right", "raw_sha1": sha, **asset.meta()}, ensure_ascii=False, indent=2), encoding="utf-8")
    mm.update({
        "attempts": attempts, "ladder_step": step, "raw_sha1": sha, "body": body, "reanchored": True,
        "vision": getattr(vision, "model", "?"), "anchor_version": ANCHOR_VERSION,
        "reanchored_at": datetime.now(UTC).isoformat(),
    })
    mm.pop("blocked", None)
    manifest["rig"] = mm
    _save_manifest(d, manifest)
    log.info("rig %s: re-anchored on the old image sha1=%s (attempt %d)", char, sha, attempts)
    return asset


def build_rigs(
    script: Script, tale: TaleConfig, sheets: dict[str, CharSheet], gems: GemsStyleCfg, palette: PaletteDef,
    cfg: ImagesConfig, gen: ImageGen, vision: LLM, chars_root: Path, human_queue_dir: Path,
) -> dict[str, RigAsset]:
    """One rig per character present in scenes (body per `script.characters[char].body`)."""
    out: dict[str, RigAsset] = {}
    blocked: list[str] = []
    for char in needed_chars(script):
        body = script.characters[char].body
        r = generate_rig(char, body, character_look(script, tale, char), _refs(sheets, char), script.slug, gems, palette, cfg, gen, vision, chars_root)
        if r is None:
            blocked.append(f"{char}/rig")
        else:
            out[char] = r
    if blocked:
        path = queue_for_human(script, [], human_queue_dir, reason="safety_ladder_exhausted", prompts={}, assets=blocked)
        raise ImagesNeedHuman(path, [], assets=blocked)
    return out


# ---------------------------------------------------------------- mouth


@dataclass
class MouthSet:
    char: str
    raw_path: Path
    cells: dict[str, Path]  # "A".."F" → RGBA
    attempts: int
    ladder_step: int


def mouth_prompt(look: str, gems: GemsStyleCfg, palette: PaletteDef, ladder: str = "", note: str = "") -> str:
    head = f"{MOUTH_PREFIX} of the character: {' '.join(look.split())}."
    return _join(head, f"{ladder}." if ladder else "", f"Note: {note}." if note else "", gems.style_text(palette), gems.mouth_suffix)


def generate_mouths(
    char: str, look: str, sheet_refs: tuple[Path, ...], slug: str, gems: GemsStyleCfg, palette: PaletteDef,
    cfg: ImagesConfig, gen: ImageGen, chars_root: Path, *, force: bool = False, note: str = "",
) -> MouthSet | None:
    """One 2×3 grid on magenta → cut into 6 cells → key each cell → mouth_<A..F>.png."""
    d = _char_dir(chars_root, slug, char)
    raw = d / "mouth_grid.raw.png"
    cells = {k: d / f"mouth_{k}.png" for k in asset_check.MOUTH_KEYS}
    manifest = _load_manifest(d)
    key = "mouth"
    # Hash the step 0 prompt (empty ladder/note): editing the wording of mouth_suffix (as in D-041, no fangs) must
    # make the old cache miss by itself, like ANCHOR_VERSION for rigs — safety escalation (non-empty ladder)
    # must not change this hash, or every block followed by a pass would delete its own cache.
    prompt_sha1 = hashlib.sha1(mouth_prompt(look, gems, palette).encode()).hexdigest()[:8]
    if all(p.exists() for p in cells.values()) and not force and key in manifest:
        mm = manifest[key]
        if mm.get("prompt_sha1") == prompt_sha1:
            return MouthSet(char, raw, cells, mm["attempts"], mm["ladder_step"])
        log.warning(
            "mouth %s: prompt_sha1 %s ≠ %s (mouth_suffix/style changed) → cache rejected, regenerating",
            char, mm.get("prompt_sha1"), prompt_sha1,
        )

    attempts = manifest.get(key, {}).get("attempts", 0) if force else 0
    if manifest.pop(key, None) is not None:  # I1: no cache hit on a half-done one if it dies midway
        _save_manifest(d, manifest)
    prompt = ""
    ladders = gems.ladders.mouth
    for step, ladder in enumerate(ladders):
        prompt = mouth_prompt(look, gems, palette, ladder, note)
        attempts += 1
        try:
            data = gen.generate(GenRequest(cfg.models.asset, prompt, sheet_refs, "1:1", cfg.sizes.asset))
        except SafetyBlocked as e:
            log.warning("mouth grid %s blocked (step %d/%d): %s", char, step + 1, len(ladders), e)
            continue
        png_bytes_to_file(data, raw)
        with Image.open(raw) as grid:
            for k, cell in zip(asset_check.MOUTH_KEYS, asset_check.split_grid(grid)):
                keying.key_color(cell, gems.keying).save(cells[k], "PNG")
        manifest[key] = {
            "prompt": prompt, "attempts": attempts, "ladder_step": step, "note": note, "prompt_sha1": prompt_sha1,
            "refs": [str(p) for p in sheet_refs], "model": cfg.models.asset, "created_at": datetime.now(UTC).isoformat(),
        }
        _save_manifest(d, manifest)
        return MouthSet(char, raw, cells, attempts, step)

    manifest[key] = {"prompt": prompt, "attempts": attempts, "ladder_step": None, "blocked": True}
    _save_manifest(d, manifest)
    return None


def build_mouths(
    script: Script, tale: TaleConfig, sheets: dict[str, CharSheet], gems: GemsStyleCfg, palette: PaletteDef,
    cfg: ImagesConfig, gen: ImageGen, chars_root: Path, human_queue_dir: Path,
) -> dict[str, MouthSet]:
    """Every character present in scenes (including silent ones — phase 3 still needs the closed mouth A)."""
    out: dict[str, MouthSet] = {}
    blocked: list[str] = []
    for char in needed_chars(script):
        m = generate_mouths(char, character_look(script, tale, char), _refs(sheets, char), script.slug, gems, palette, cfg, gen, chars_root)
        if m is None:
            blocked.append(f"{char}/mouth")
        else:
            out[char] = m
    if blocked:
        path = queue_for_human(script, [], human_queue_dir, reason="safety_ladder_exhausted", prompts={}, assets=blocked)
        raise ImagesNeedHuman(path, [], assets=blocked)
    return out
