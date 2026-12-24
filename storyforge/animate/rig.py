"""Cut-out puppet from ONE rig image (spec 2026-09-22-rig-cutout §2.3, §3.2).

Bone = the segment between two keypoints (config/rig.yaml). Each alpha pixel is assigned to the nearest bone
(point–segment distance divided by `weight`) — a Voronoi partition by segment, no orphan pixels, props
(wicker basket) go to the nearest limb on their own. Masks are grown `joint_overlap_px` into neighbours so joints show no gap when rotating.
Forward kinematics with 3×3 affine matrices (numpy) in rig image px; a positive angle = clockwise
rotation in the image (y points down). A flipped puppet (`facing: left`) = flipped image + keypoint x → W − x;
angles are NEGATED in `fk` (in a mirror image the rotation direction is mirrored too).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from storyforge.core.config import BodyCfg


@dataclass(frozen=True)
class Bone:
    name: str
    parent: str | None
    a: tuple[float, float]  # px rig, keypoint `from` = pivot
    b: tuple[float, float]  # px rig, keypoint `to`
    z: int
    weight: float


@dataclass(frozen=True)
class Part:
    name: str
    image: Image.Image  # RGBA cropped to the mask bbox (alpha = rig alpha ∧ feathered mask)
    origin: tuple[int, int]  # top-left corner of the crop in the rig image (px)
    pivot: tuple[float, float]  # px rig
    parent: str | None
    z: int


@dataclass
class Puppet:
    body: str
    parts: dict[str, Part]
    root: str
    head: str
    size: tuple[int, int]
    height_rig: float  # alpha bbox height (rig px)
    feet_dy_rig: float  # alpha bbox bottom − root pivot y (rig px): places the feet on the ground
    ext_left_rig: float  # root pivot x − left edge of the alpha bbox (rig px, in the flipped direction): drawing centre + canvas edge clamp
    ext_right_rig: float  # right edge of the alpha bbox − root pivot x
    mouth_center: tuple[float, float]  # px rig
    mouth_width_rig: float  # px rig
    flipped: bool
    raw_sha1: str = ""
    tips: dict[str, tuple[float, float]] = field(default_factory=dict)  # the `to` point of each bone, rig px
    # Bones on the path from root down to a `foot_bones` (including foot_bones itself) — `fk_matrices` does NOT let
    # torso_sy (breathing) reach these (A1 2026-09-24): thigh.from == hip == torso.from, so before the fix breathing
    # stretched/shortened the whole thigh, moving the foot off contact_y (measured ±5.7→+4.3 px around the ground while
    # standing still). Head/arms must still bob with the chest as before — only the leg chains are exempt.
    no_scale_bones: frozenset[str] = field(default_factory=frozenset)

    @property
    def root_pivot(self) -> tuple[float, float]:
        return self.parts[self.root].pivot


# ---------------------------------------------------------------- 3×3 affine matrices


def translate(tx: float, ty: float) -> np.ndarray:
    return np.array([[1.0, 0.0, tx], [0.0, 1.0, ty], [0.0, 0.0, 1.0]])


def rotate_about(px: float, py: float, deg: float) -> np.ndarray:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return translate(px, py) @ np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]) @ translate(-px, -py)


def scale_about(px: float, py: float, sx: float, sy: float) -> np.ndarray:
    return translate(px, py) @ np.diag([sx, sy, 1.0]) @ translate(-px, -py)


def apply(m: np.ndarray, x: float, y: float) -> tuple[float, float]:
    v = m @ np.array([x, y, 1.0])
    return float(v[0]), float(v[1])


# ---------------------------------------------------------------- partition


def bones_from(body: BodyCfg, keypoints: dict[str, tuple[float, float]], size: tuple[int, int]) -> dict[str, Bone]:
    w, h = size

    def px(k: str) -> tuple[float, float]:
        x, y = keypoints[k]
        return (x * w, y * h)

    return {n: Bone(n, b.parent, px(b.from_), px(b.to), b.z, b.weight) for n, b in body.bones.items()}


def segment_distance(xs: np.ndarray, ys: np.ndarray, a: tuple[float, float], b: tuple[float, float]) -> np.ndarray:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return np.hypot(xs - ax, ys - ay)
    t = np.clip(((xs - ax) * dx + (ys - ay) * dy) / l2, 0.0, 1.0)
    return np.hypot(xs - (ax + t * dx), ys - (ay + t * dy))


def partition(alpha: np.ndarray, bones: dict[str, Bone]) -> dict[str, np.ndarray]:
    """Each opaque pixel (alpha > 127) belongs to the nearest bone (distance / weight). Masks are disjoint, union = alpha."""
    h, w = alpha.shape
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    names = list(bones)
    dist = np.stack([segment_distance(xs, ys, bones[n].a, bones[n].b) / bones[n].weight for n in names])
    owner = dist.argmin(axis=0)
    solid = alpha > 127
    return {n: solid & (owner == i) for i, n in enumerate(names)}


def dilate(mask: np.ndarray, px: int) -> np.ndarray:
    if px <= 0:
        return mask
    im = Image.fromarray(mask.astype(np.uint8) * 255, "L").filter(ImageFilter.MaxFilter(2 * px + 1))
    return np.asarray(im) > 127


def cut_part(rig_rgba: np.ndarray, mask: np.ndarray, bone: Bone, feather_px: int = 1) -> Part | None:
    """Crop to the mask bbox. RGB outside the mask = mean colour inside the mask (despill: bicubic at the edge does not
    drag in magenta/another part's colour); alpha = min(rig alpha, feathered mask)."""
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    crop = rig_rgba[y0:y1, x0:x1].copy()
    m = mask[y0:y1, x0:x1]
    crop[~m, :3] = crop[m][:, :3].mean(axis=0).astype(np.uint8)
    a = Image.fromarray(m.astype(np.uint8) * 255, "L")
    if feather_px:
        a = a.filter(ImageFilter.GaussianBlur(feather_px))
    crop[..., 3] = np.minimum(crop[..., 3], np.asarray(a))
    return Part(bone.name, Image.fromarray(crop, "RGBA"), (x0, y0), bone.a, bone.parent, bone.z)


def leg_chain_bones(body: BodyCfg) -> frozenset[str]:
    """Bones on the path from `body.root` down to a `body.foot_bones` (including foot_bones) — see
    `Puppet.no_scale_bones`. Walk `parent` back from each foot_bone up to (excluding) the root."""
    chain: set[str] = set()
    for foot in body.foot_bones:
        name: str | None = foot
        while name is not None and name != body.root:
            chain.add(name)
            name = body.bones[name].parent
    return frozenset(chain)


def build_puppet(
    rig_png: Path, meta: dict, body_name: str, body: BodyCfg, overlap_px: int, flip: bool, raw_sha1: str = "",
) -> Puppet:
    """`meta` = rig.json (keypoints/mouth normalised 0–1). `overlap_px` is defined on a 1024 image, scaled by the real width."""
    with Image.open(rig_png) as im:
        rgba = im.convert("RGBA")
    if flip:
        rgba = rgba.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    w, h = rgba.size
    kps = {k: ((1.0 - x) if flip else x, y) for k, (x, y) in meta["keypoints"].items()}
    arr = np.asarray(rgba)
    alpha = arr[..., 3]
    solid = alpha > 127
    if not solid.any():
        raise ValueError(f"rig {rig_png.name} has no opaque pixels after keying")
    bones = bones_from(body, kps, (w, h))
    masks = partition(alpha, bones)
    ov = max(0, round(overlap_px * w / 1024))
    parts: dict[str, Part] = {}
    for n, b in bones.items():
        p = cut_part(arr, dilate(masks[n], ov) & solid, b)
        if p is None:
            raise ValueError(f"rig {rig_png.name}: part {n} has no pixels — wrong keypoints or the rig is missing a limb")
        parts[n] = p
    ys, xs = np.nonzero(solid)
    top, bottom = int(ys.min()), int(ys.max()) + 1
    left, right = int(xs.min()), int(xs.max()) + 1
    rp = parts[body.root].pivot
    mx, my = meta["mouth_center"]
    return Puppet(
        body_name, parts, body.root, body.head_bone, (w, h), float(bottom - top), float(bottom - rp[1]),
        float(rp[0] - left), float(right - rp[0]),
        (((1.0 - mx) if flip else mx) * w, my * h), float(meta["mouth_width"]) * w, flip, raw_sha1,
        tips={n: b.b for n, b in bones.items()},
        no_scale_bones=leg_chain_bones(body),
    )


# ---------------------------------------------------------------- forward kinematics


def fk_matrices(
    parents: dict[str, str | None], pivots: dict[str, tuple[float, float]], angles: dict[str, float],
    flipped: bool, root: str, torso_sy: float = 1.0, no_scale_bones: frozenset[str] = frozenset(),
) -> dict[str, np.ndarray]:
    """Matrix rig px → rig px for each bone: world(b) = world(parent) · rotate(pivot_b, angle_b).
    The root also gets scale_y around the pivot (breathing) — children inherit it (head and arms bob with the chest) EXCEPT bones
    in `no_scale_bones` (A1 2026-09-24): `thigh.from == hip == torso.from`, so without separating them
    scale_about(root, 1, torso_sy) would stretch/shorten the leg chains too, moving the foot off the
    ground with each breath (measured ±5.7→+4.3 px around contact_y while standing still). Bones in `no_scale_bones`
    use the UNSCALED root as "parent" — root rotation (leaning, NOT breathing) still propagates
    to the legs as before, only scale_y is blocked; a child of a no_scale_bone (e.g. shin after
    thigh) inherits the exemption automatically through normal recursion, no explicit listing needed.
    A PURE function on dicts so `motion.py` can run FK without carrying a whole `Puppet` (with PIL images).
    Angles are canonical angles (rig facing right); a flipped puppet negates them here, not in motion."""
    sign = -1.0 if flipped else 1.0
    out: dict[str, np.ndarray] = {}

    def local(name: str) -> np.ndarray:
        px, py = pivots[name]
        return rotate_about(px, py, sign * angles.get(name, 0.0))

    root_rigid = local(root)  # pure rotation, NO scale — "parent" for no_scale_bones that are direct children of root
    root_world = root_rigid @ scale_about(*pivots[root], 1.0, torso_sy) if torso_sy != 1.0 else root_rigid

    def world(name: str) -> np.ndarray:
        if name in out:
            return out[name]
        if name == root:
            out[name] = root_world
            return out[name]
        parent = parents[name]
        parent_w = root_rigid if parent == root and name in no_scale_bones else world(parent)
        out[name] = parent_w @ local(name)
        return out[name]

    for n in parents:
        world(n)
    return out


def fk(puppet: Puppet, angles: dict[str, float], torso_sy: float = 1.0) -> dict[str, np.ndarray]:
    """`fk_matrices` for a built `Puppet`."""
    return fk_matrices(
        {n: p.parent for n, p in puppet.parts.items()}, {n: p.pivot for n, p in puppet.parts.items()},
        angles, puppet.flipped, puppet.root, torso_sy, puppet.no_scale_bones,
    )
