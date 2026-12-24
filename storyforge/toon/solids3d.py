"""Ink-outlined 3D characters in SVG films: bones are computed here, volumes are built in Blender (`blender_characters.py`), composited via <image> tags.

Record units are meters (100 film pixels), origin at the character's feet: X to screen right, Y away from the lens, Z up.
The camera is orthographic, so the 3D hand's X, Z land EXACTLY on the old 2D hand point — props and staging are reused unchanged.
"""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CAMERA_VIEW = [0.0, -400.0, 1.0]  # center and zoom of the shot being drawn; `CameraShot.draw` sets it before calling the characters
PENDING_IMAGES: dict[str, dict] = {}  # key → record still waiting to be built
STORE_DIR: Path | None = None  # PNG directory
CHARACTER_SCRIPT = Path(__file__).with_name("blender_characters.py")
_script_hash = ""


def smooth_step(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


class ShotFrame:
    """Body axes: f = forward of the face, s = screen right when facing front, u = up. `turn` 0 faces the audience."""

    def __init__(self, turn: float, hip: tuple[float, float], lean: float, squash: float):
        a, g = math.radians(turn), math.radians(lean)
        self.turn, self.lean, self.squash, self.w = turn, lean, squash, 1 / math.sqrt(max(.5, squash))
        self.F, self.S = (math.sin(a), -math.cos(a)), (math.cos(a), math.sin(a))
        self.hip, self.cos, self.sin = hip, math.cos(g), math.sin(g)

    def P(self, f: float, s: float, u: float) -> tuple[float, float, float]:
        f, s, u = f * self.w, s * self.w, u * self.squash
        d, z = f * self.cos + u * self.sin, u * self.cos - f * self.sin
        return self.hip[0] + self.F[0] * d + self.S[0] * s, self.F[1] * d + self.S[1] * s, self.hip[1] + z


def hand_depth(k: ShotFrame, shoulder, x: float, z: float, length: float, trunk, head, thick: float, prev_depth: float | None = None) -> float:
    """Depth Y of a hand with the given (x, z): closest to where the arm hangs naturally without piercing torso or head, and still within reach.

    `trunk`: (u, horizontal radius, flatness); `head`: (center, radius); `thick`: half the hand's thickness;
    `prev_depth`: depth in the previous frame — between two equal solutions keep the old one, or the hand flickers in front of/behind the torso.
    """
    y0 = shoulder[1] + k.F[1] * .16 * length
    best_found, cost = y0, 1e9
    for n in range(-90, 71):
        y = n * .05 * length / 1.9
        r = math.dist(shoulder, (x, y, z))
        c = (0 if prev_depth is None else .6 * min(1.0, abs(y - prev_depth) / length)) + abs(y - y0) / length + (.12 if y > shoulder[1] + .1 * length else 0) + 6 * max(0.0, r / length / 1.94 - 1.14)  # cartoon arms stretch up to 14%
        # position in body axes at height z
        u = (z - k.hip[1]) / max(.3, k.cos) / k.squash
        center = k.P(0, 0, u)
        dx, dy = x - center[0], y - center[1]
        f, s = dx * k.F[0] + dy * k.F[1], dx * k.S[0] + dy * k.S[1]
        if u < trunk[-1][0] + .2:
            uu = max(trunk[0][0], min(trunk[-1][0], u))
            j = next(i for i in range(1, len(trunk)) if uu <= trunk[i][0])
            (ua, out, windup), (ub, rb, db) = trunk[j - 1], trunk[j]
            q = (uu - ua) / (ub - ua)
            r, d = out + (rb - out) * q, windup + (db - windup) * q
            c += 8 * max(0.0, 1 - math.hypot(f / (r * d + thick), s / (r + thick)))
            if dy > 0:  # a point within the torso silhouette placed behind the back would hide the hand from the audience
                c += 4 * max(0.0, min(1.0, (r - abs(dx)) / (.35 * r)))
        c += 8 * max(0.0, 1 - math.dist((x, y, z), head[0]) / (head[1] + thick))
        if c < cost:
            best_found, cost = y, c
    return best_found


def foot_sole(k: ShotFrame, x: float, across: float) -> tuple[float, float]:
    """A foot with the given screen X (so it does not slide), `across` off the body axis: returns (X, Y)."""
    fx = k.F[0]
    fx = math.copysign(max(.55, abs(fx)), fx)
    a = (x - k.S[0] * across) / fx
    return x, k.F[1] * a + k.S[1] * across


def region(corner: tuple[float, float], box: tuple[float, float, float, float], margin: float = 200.0):
    """The part of the character's bounding box still in view (pixels, relative to the character origin); None if off screen."""
    cx, cy, z = CAMERA_VIEW
    x0, y0 = max(box[0], cx - 960 / z - margin - corner[0]), max(box[1], cy - 540 / z - margin - corner[1])
    x1, y1 = min(box[2], cx + 960 / z + margin - corner[0]), min(box[3], cy + 540 / z + margin - corner[1])
    x0, y0, x1, y1 = (8 * math.floor(x0 / 8), 8 * math.floor(y0 / 8), 8 * math.ceil(x1 / 8), 8 * math.ceil(y1 / 8))
    return (x0, y0, x1 - x0, y1 - y0) if x1 - x0 >= 16 and y1 - y0 >= 16 else None


def _round_floats(v):
    if isinstance(v, float):
        return round(v, 4)
    if isinstance(v, (list, tuple)):
        return [_round_floats(x) for x in v]
    if isinstance(v, dict):
        return {k: _round_floats(x) for k, x in v.items()}
    return v


def picture(record_info: dict, corner: tuple[float, float], box, separate: bool = False) -> tuple[str, str]:
    """Register an image to build; returns (whole-body image tag, separate tag for the hand holding a prop — empty unless `separate`)."""
    global _script_hash
    if STORE_DIR is None:
        raise RuntimeError("solids3d.STORE_DIR (character image directory) is not set")
    v = region(corner, box)
    if v is None:
        return "", ""
    _script_hash = _script_hash or hashlib.sha1(CHARACTER_SCRIPT.read_bytes()).hexdigest()
    record_info = _round_floats(record_info | {"region": v, "z": round(min(2.2, CAMERA_VIEW[2]), 3), "separate": separate})
    key_id = hashlib.sha1((_script_hash + json.dumps(record_info, sort_keys=True)).encode()).hexdigest()[:20]
    PENDING_IMAGES[key_id] = record_info
    make_tag = lambda d: f'<image href="image3d:{STORE_DIR}/{key_id}{d}.png" x="{corner[0] + v[0]:.2f}" y="{corner[1] + v[1]:.2f}" width="{v[2]}" height="{v[3]}" preserveAspectRatio="none"/>'
    return make_tag(""), make_tag("-t") if separate else ""


def _still_missing() -> dict[str, dict]:
    return {k: g for k, g in PENDING_IMAGES.items() if not (STORE_DIR / f"{k}.png").exists() or (g["separate"] and not (STORE_DIR / f"{k}-t.png").exists())}


def deviation(p: Path, k: Path) -> float:
    """Largest difference (0–255) in mean color over a 12×12 grid cell between the image and its small reference copy. A signed mean per cell
    cancels out outline differences, but not a whole area of color painted wrong."""
    import numpy as np
    from PIL import Image

    with Image.open(p) as a, Image.open(k) as b:
        x, y = (np.asarray(m.convert("RGBa").resize(b.size, Image.BOX), dtype=float) for m in (a, b))
    d = x - y
    h, w = max(1, d.shape[0] // 12), max(1, d.shape[1] // 12)
    return max(float(np.abs(o.mean(axis=(0, 1))).max()) for q in np.array_split(d, h) for o in np.array_split(q, w, axis=1))


MAX_DEVIATION = 26.0  # measured: 163 good images differ by at most 15.5; three truly broken frames differ by 44.6 · 147.9 · 177.9


def construct(worker_count: int = 3) -> int:
    """Build every missing image with `worker_count` parallel Blender processes. Images already in the store are reused.

    The GPU occasionally returns a blank image or paints a whole color black (measured: a few frames in 2,000). Each image gets a separately rendered
    small copy for comparison; on mismatch both are dropped and rebuilt, and after three passes it is an error rather than a broken frame in the film.
    """
    missing_items = list(_still_missing().items())
    this_pass = missing_items
    for _ in range(3):
        if not this_pass:
            return len(missing_items)
        _build_pass(this_pass, worker_count)
        with ThreadPoolExecutor(8) as ex:
            hip = list(ex.map(_is_broken, this_pass))
        this_pass = [kg for kg, h in zip(this_pass, hip) if h]
        if this_pass:
            print(f"GPU painted {len(this_pass)} images wrong, rebuilding")
    if this_pass:
        raise RuntimeError(f"{len(this_pass)} character images still unstable after three builds: {[k for k, _ in this_pass[:5]]}")
    return len(missing_items)


def _is_broken(kg: tuple[str, dict]) -> bool:
    """Delete the small copy after comparing; if broken, delete the image too so a later run cannot use it."""
    image_pairs = [(STORE_DIR / f"{kg[0]}{d}.png", STORE_DIR / f"{kg[0]}{d}-k.png") for d in (("", "-t") if kg[1]["separate"] else ("",))]
    hip = any(deviation(p, k) > MAX_DEVIATION for p, k in image_pairs)
    for p, k in image_pairs:
        k.unlink()
        if hip:
            p.unlink()
    return hip


def _build_pass(missing_items: list[tuple[str, dict]], worker_count: int) -> None:
    from storyforge.stage.render import find_blender

    blender = find_blender(None)
    STORE_DIR.mkdir(parents=True, exist_ok=True)

    def run_through(ds):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "job.json"
            p.write_text(json.dumps({"out": str(STORE_DIR), "items": ds}))
            r = subprocess.run([str(blender), "-b", "--python-exit-code", "1", "--python", str(CHARACTER_SCRIPT), "--", str(p)], capture_output=True, text=True, check=False)
            if r.returncode:
                raise RuntimeError(f"Blender error {r.returncode}:\n{(r.stdout + r.stderr)[-3000:]}")

    portion = [x for k in range(worker_count) if (x := missing_items[k::worker_count])]
    with ThreadPoolExecutor(len(portion)) as ex:
        list(ex.map(run_through, portion))
    if remaining := _still_missing():
        raise RuntimeError(f"Blender finished but {len(remaining)} images are still missing")
