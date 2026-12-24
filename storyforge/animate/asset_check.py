"""G1 asset tier for gems-cutout — local, deterministic checks, no model (spec section 6).

Each function returns a list of failure reasons (empty = pass) for gate_assets to record in screenings and put into the
regeneration note. Thresholds come from `style.yaml styles.gems-cutout.asset_check`.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from storyforge.animate import rig as rig_mod
from storyforge.animate.keying import alpha_stats
from storyforge.comply.gate_image import count_dominant_colors
from storyforge.core.config import AssetCheckCfg, BodyCfg

MOUTH_KEYS = ("A", "B", "C", "D", "E", "F")


def local_std(img: Image.Image, block_px: int) -> float:
    """Mean of the grey standard deviation within each block_px × block_px cell (edge remainder dropped).
    A gouache background with grain → a few units; a flat or very smooth gradient background → ≈ 0.
    Image smaller than one cell → use the std of the whole image."""
    g = np.asarray(img.convert("L"), dtype=np.float32)
    h, w = g.shape
    bh, bw = h // block_px, w // block_px
    if bh == 0 or bw == 0:
        return float(g.std())
    blocks = g[: bh * block_px, : bw * block_px].reshape(bh, block_px, bw, block_px)
    return float(blocks.std(axis=(1, 3)).mean())


def check_background(path: Path, cfg: AssetCheckCfg) -> list[str]:
    std = local_std(Image.open(path), cfg.bg_block_px)
    if std < cfg.bg_min_local_std:
        return [f"flat background: local_std {std:.2f} < {cfg.bg_min_local_std}"]
    return []


def _sample_alpha(a: np.ndarray, x: float, y: float, r: int) -> bool:
    """Whether there is an opaque pixel in the square of radius r around (x, y) px."""
    h, w = a.shape
    x0, x1 = max(0, int(x) - r), min(w, int(x) + r + 1)
    y0, y1 = max(0, int(y) - r), min(h, int(y) + r + 1)
    return bool(a[y0:y1, x0:x1].any())


def _gap_fraction(a: np.ndarray, p: tuple[float, float], q: tuple[float, float]) -> float:
    """Fraction of TRANSPARENT pixels on a 3 px wide strip between 25–75 % of segment p→q (midpoints of two bones)."""
    n = 40
    dx, dy = q[0] - p[0], q[1] - p[1]
    length = max(1e-6, (dx * dx + dy * dy) ** 0.5)
    nx, ny = -dy / length, dx / length
    h, w = a.shape
    clear = total = 0
    for i in range(n):
        s = 0.25 + 0.5 * i / (n - 1)
        for off in (-1, 0, 1):
            x, y = int(p[0] + s * dx + off * nx), int(p[1] + s * dy + off * ny)
            if 0 <= x < w and 0 <= y < h:
                total += 1
                clear += 0 if a[y, x] else 1
    return clear / total if total else 0.0


def boundary_touch_fraction(mask_a: np.ndarray, mask_b: np.ndarray) -> float:
    """Fraction of the 4-connected rim just outside `mask_a` (dilate 1 px up/down/left/right, minus `mask_a` itself)
    that falls in `mask_b` — the shared boundary after `rig.partition`. Unlike `_gap_fraction` (a fixed background strip between
    the midpoints of two bones, measuring SEPARATION): this measures whether a bone is pressed/pasted flat against another,
    whatever the bone angle or what lies between — the right invariant for the arm/torso pair (D-040 addendum). Empty rim
    (mask_a empty, or filling the whole image) → 0.0."""
    dil = mask_a.copy()
    dil[:-1, :] |= mask_a[1:, :]
    dil[1:, :] |= mask_a[:-1, :]
    dil[:, :-1] |= mask_a[:, 1:]
    dil[:, 1:] |= mask_a[:, :-1]
    ring = dil & ~mask_a
    total = int(ring.sum())
    if total == 0:
        return 0.0
    return float((ring & mask_b).sum() / total)


def check_rig(
    raw_path: Path, rgba_path: Path, keypoints: dict[str, tuple[float, float]], body: BodyCfg, cfg: AssetCheckCfg,
) -> list[str]:
    """raw = Gemini image on magenta (colour count); rgba = keyed (alpha/bbox/keypoints/leg gap/stuck to body). Rig spec §2.4.
    keypoints normalised 0–1 (RigAsset.keypoints); must cover all of `body.keypoints`; each keypoint must lie in the alpha
    ±kp_tol_px; between the two bones in `body.gap_pairs` at least limb_gap_min_frac transparent pixels on the fixed background
    strip (measures SEPARATION — legs below a dress/coat, D-040); and between the two bones in `body.touch_pairs` (after
    `rig.partition`) the shared boundary must be ≤ limb_touch_max_frac (measures whether a limb is PRESSED against the body — the
    background strip measures this invariant wrongly for the arm/torso pair because it depends on the arm angle, D-040 addendum). No more "near/far
    shoulder swapped" check: near/far layer order is enforced geometrically by `gems_assets._enforce_near_far` at anchoring time, so it can no longer be violated (D-040)."""
    reasons: list[str] = []
    rgba = Image.open(rgba_path).convert("RGBA")
    st = alpha_stats(rgba, cfg.pose_edge_margin_px)
    if not cfg.pose_alpha_min <= st.coverage <= cfg.pose_alpha_max:
        reasons.append(f"alpha covers {st.coverage:.0%}, outside [{cfg.pose_alpha_min:.0%}, {cfg.pose_alpha_max:.0%}]")
    if st.touches_edge:
        reasons.append(f"character touches the frame edge (bbox {st.bbox}, margin {cfg.pose_edge_margin_px}px)")
    n = count_dominant_colors(raw_path, cfg.pose_quantize_colors, merge_distance=cfg.pose_merge_distance)
    if n > cfg.pose_max_colors + 1:  # +1: magenta
        reasons.append(f"{n - 1} colours > {cfg.pose_max_colors} — there is a gradient/shading")
    alpha_raw = np.asarray(rgba.getchannel("A"))
    a = alpha_raw > 127
    w, h = rgba.size
    missing = [k for k in body.keypoints if k not in keypoints]
    if missing:  # rig.json older than rig.yaml: report a reason (regenerate) instead of a KeyError below
        reasons.append(f"missing keypoint {missing}")
        return reasons
    px = {k: (x * w, y * h) for k, (x, y) in keypoints.items()}
    for k, (x, y) in px.items():
        if not _sample_alpha(a, x, y, cfg.kp_tol_px):
            reasons.append(f"keypoint {k} outside alpha (±{cfg.kp_tol_px}px) — vision anchored it wrongly")
    for b1, b2 in body.gap_pairs:
        mids = []
        for name in (b1, b2):
            bone = body.bones[name]
            (x0, y0), (x1, y1) = px[bone.from_], px[bone.to]
            mids.append(((x0 + x1) / 2, (y0 + y1) / 2))
        frac = _gap_fraction(a, mids[0], mids[1])
        if frac < cfg.limb_gap_min_frac:
            reasons.append(
                f"limb gap {b1}/{b2}: only {frac:.0%} empty < {cfg.limb_gap_min_frac:.0%} — the limb sticks to the body, moving it will tear a hole"
            )
    if body.touch_pairs:
        bones = rig_mod.bones_from(body, keypoints, (w, h))
        masks = rig_mod.partition(alpha_raw, bones)
        for b1, b2 in body.touch_pairs:
            frac = boundary_touch_fraction(masks[b1], masks[b2])
            if frac > cfg.limb_touch_max_frac:
                reasons.append(
                    f"limb stuck to the body: {b1}/{b2} shared boundary {frac:.0%} > {cfg.limb_touch_max_frac:.0%}"
                    " — the limb is pressed against the body, rotating it will cut into the body"
                )
    return reasons


def split_grid(img: Image.Image, rows: int = 2, cols: int = 3) -> list[Image.Image]:
    w, h = img.size
    cw, ch = w // cols, h // rows
    return [img.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch)) for r in range(rows) for c in range(cols)]


def check_mouth_cells(cells: list[Image.Image], cfg: AssetCheckCfg) -> list[str]:
    if len(cells) != len(MOUTH_KEYS):
        raise ValueError(f"exactly {len(MOUTH_KEYS)} mouth cells are required, got {len(cells)}")
    reasons: list[str] = []
    for key, cell in zip(MOUTH_KEYS, cells):
        cov = alpha_stats(cell.convert("RGBA"), 0).coverage
        if cov < cfg.mouth_min_ink_fraction:
            reasons.append(f"mouth cell {key} has no strokes (alpha {cov:.1%} < {cfg.mouth_min_ink_fraction:.0%})")
        elif cov > cfg.mouth_max_ink_fraction:
            reasons.append(
                f"mouth cell {key} is too full (alpha {cov:.1%} > {cfg.mouth_max_ink_fraction:.0%}) — the whole face may have been drawn"
            )
    return reasons
