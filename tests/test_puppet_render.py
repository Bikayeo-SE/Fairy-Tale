"""puppet_render: sequence box, correct frame size, mouth follows the head, cache by key."""

import json
import math
from typing import ClassVar

import numpy as np
import pytest
from PIL import Image

from storyforge.animate import keying, layout, motion, puppet_render, rig
from storyforge.core.config import RigConfig, ShadowCfg, load_rig, load_style
from storyforge.produce.gems_assets import rig_prompt
from storyforge.produce.imagegen import GenRequest, png_bytes_to_file
from storyforge.produce.stubs import STUB_KEYPOINTS, STUB_MOUTH, FakeGemsGen

CANVAS = (648, 1152)


@pytest.fixture(scope="module")
def puppet(tmp_path_factory):
    st = load_style()
    g = st.gems("gems-cutout")
    pal = g.palette("warm-ochre")
    d = tmp_path_factory.mktemp("p")
    raw = png_bytes_to_file(FakeGemsGen(pal, g.key_color).generate(GenRequest("m", rig_prompt("x", "humanoid", g, pal), (), "1:1", "1K")), d / "rig.raw.png")
    with Image.open(raw) as im:
        keying.key_color(im, g.keying).save(d / "rig.png")
    (mx, my), mw = STUB_MOUTH["humanoid"]
    meta = {"keypoints": {k: list(v) for k, v in STUB_KEYPOINTS["humanoid"].items()}, "mouth_center": [mx, my], "mouth_width": mw}
    return rig.build_puppet(d / "rig.png", meta, "humanoid", load_rig().bodies["humanoid"], 6, False, raw_sha1="abc")


@pytest.fixture(scope="module")
def flipped_puppet(tmp_path_factory):
    """Same rig image as the `puppet` fixture above but with `flip=True` (facing left) — B5: shadows on a FLIPPED
    puppet had no test before this fix."""
    st = load_style()
    g = st.gems("gems-cutout")
    pal = g.palette("warm-ochre")
    d = tmp_path_factory.mktemp("pf")
    raw = png_bytes_to_file(FakeGemsGen(pal, g.key_color).generate(GenRequest("m", rig_prompt("x", "humanoid", g, pal), (), "1:1", "1K")), d / "rig.raw.png")
    with Image.open(raw) as im:
        keying.key_color(im, g.keying).save(d / "rig.png")
    (mx, my), mw = STUB_MOUTH["humanoid"]
    meta = {"keypoints": {k: list(v) for k, v in STUB_KEYPOINTS["humanoid"].items()}, "mouth_center": [mx, my], "mouth_width": mw}
    return rig.build_puppet(d / "rig.png", meta, "humanoid", load_rig().bodies["humanoid"], 6, True, raw_sha1="def")


def mouths():
    out = {}
    for k in "ABCDEF":
        m = Image.new("RGBA", (40, 20), (0, 0, 0, 0))
        m.paste((255, 0, 0, 255), (4, 4, 36, 16))
        out[k] = m
    return out


def frame(t=0.0, angles=None, x=324.0, y=700.0, scale=0.4, viseme=None, contact_y=0.0):
    return motion.Frame(t, angles or {}, x, y, scale, 1.0, viseme, contact_y)


def pr_apply(m, x, y):
    v = m @ np.array([x, y, 1.0])
    return float(v[0]), float(v[1])


def shadow_diff_mask(with_shadow: np.ndarray, without_shadow: np.ndarray) -> np.ndarray:
    """Shadow region mask = the DIFFERENCE between two renders (with/without `shadow`), not an exact colour match.
    An exact match fails because `alpha_composite` un-premultiplies with integers: flat colour (10,200,30) at alpha
    0.30 comes out as (10,201,30) on 81 % of the shadow region — exact RGB matching catches only 62/4960 px
    (1.25 %) of the real shadow region."""
    return (with_shadow[..., 3] > 0) & (without_shadow[..., 3] == 0)


def shadow_tol(alpha: float) -> int:
    """Colour tolerance (0-255 units) for `alpha_composite` un-premultiplying with integers — no single constant
    is right for EVERY alpha (item 5, review round 2). The un-premultiply error is roughly ~255 / (2 × cap), where
    `cap = round(255 × alpha)` is the quantisation level of the clamped alpha; take the ceiling so it is not
    underestimated. Guarded by `test_shadow_color_tolerance_scales_with_alpha` over the valid alphas
    0.10/0.15/0.20/0.30/0.50."""
    cap = round(255 * alpha)
    return math.ceil(255 / (2 * cap))


def red_px(im):
    """Coordinates of VISIBLE red pixels. Pillow's bicubic RGBA multiplies/divides alpha internally, so at alpha 1–2
    the colour is quantisation noise (an earth-coloured sprite can yield (255,0,0,1)) — only look at alpha > 8."""
    a = np.asarray(im)
    return np.argwhere((a[..., 0] > 200) & (a[..., 1] < 50) & (a[..., 3] > 8))


def test_shadow_matrix_pins_the_ground_contact_point():
    """The shadow is squashed and sheared AROUND the ground contact point: a point right on the ground does not move,
    a point at height h shifts sideways by shear × h and lands squash × h below the ground."""
    cfg = load_rig().shadow
    m = puppet_render.shadow_matrix(cfg, contact_y=500.0)
    assert pr_apply(m, 100.0, 500.0) == (pytest.approx(100.0), pytest.approx(500.0))
    x, y = pr_apply(m, 100.0, 300.0)  # 200 px above the ground
    assert x == pytest.approx(100.0 + cfg.shear * 200.0)
    assert y == pytest.approx(500.0 + cfg.squash * 200.0)


def test_shadow_rgb_takes_the_darkest_colour():
    from storyforge.core.config import PaletteDef

    p = PaletteDef(key="k", name="t", colors=["#C8973E", "#8C5A2B", "#E8D6A8", "#4F3A1E", "#A34A2A"])
    assert puppet_render.shadow_rgb(p, -1) == (0x4F, 0x3A, 0x1E)
    assert puppet_render.shadow_rgb(p, 0) == (0xC8, 0x97, 0x3E)


def test_shadow_rgb_out_of_range_raises_with_palette_name_and_count():
    """Item 6, review round 2: 3/6 gems-cutout palettes have only 5 colours (teal-dusk, plum-night, rust-clay).
    `ShadowCfg.color_index` no longer has an upper bound at config load time (it depends on the palette, and the
    config does not know the colour count), so `color_index: 5` passes validation and must blow up HERE — with a
    message naming the palette, the real colour count and the requested index, not an opaque `IndexError` in
    pipeline.py after money has already been spent on images + TTS."""
    from storyforge.core.config import PaletteDef

    p = PaletteDef(key="rust-clay", name="t", colors=["#C8973E", "#8C5A2B", "#E8D6A8", "#4F3A1E", "#A34A2A"])
    with pytest.raises(ValueError, match="rust-clay") as exc:
        puppet_render.shadow_rgb(p, 7)
    assert "5" in str(exc.value) and "7" in str(exc.value)  # real colour count (5) and requested index (7)


def test_render_frame_draws_shadow_before_figure_with_right_colour_and_alpha(puppet):
    """Checks the real image: with `shadow`, a shadow appears under the feet (contact_y is set to the bottom edge of
    the shadow-LESS bbox — i.e. nearest the feet in this frame), filled with the right `rgb` (tolerance derived
    from `shadow.alpha`, not an exact match — see `shadow_diff_mask` and the tolerance formula in the comments
    below); without `shadow`, no pixel there has any alpha. Alpha in the solid area = int(line-art alpha ×
    shadow.alpha), clamped at int(255 × alpha) (render_frame, EXACTLY the fill formula at the peak line-art
    alpha = 255 — review round 2 item 2: `round()` was once off by one step and let ringing through), so there is
    no dark rim from BICUBIC overshoot (ringing) at the silhouette edge — measured: without the clamp, max alpha =
    85 while the cap is only 76 (207/4960 px, 4.2 %, over the cap)."""
    rgb = (10, 200, 30)  # a colour that does not occur naturally in the stub rig (earth/skin/clothes)
    contact_y = puppet_render.frame_bbox(puppet, frame(contact_y=0.0))[3]  # bottom edge of the shadow-less bbox ≈ feet
    f = frame(contact_y=contact_y)
    real = load_rig().shadow

    box = puppet_render.sequence_box(puppet, [f], CANVAS, shadow=real)
    with_shadow = np.asarray(puppet_render.render_frame(puppet, f, {}, box, real, rgb))
    without_shadow = np.asarray(puppet_render.render_frame(puppet, f, {}, box))
    shadow_px = shadow_diff_mask(with_shadow, without_shadow)

    # measured with the current rig.yaml (alpha=0.30): 4959 px. Valid alphas 0.10-0.35 all measure within
    # [4900, 5000] (the shadow edge shifts slightly with alpha rounding, not with area) — narrow enough to catch
    # broken geometry (changing squash/shear changes the area a lot, see test_shadow_diff_mask_area_is_geometry_not_alpha)
    # without depending on the specific `shadow.alpha` value configured.
    assert 4900 <= shadow_px.sum() <= 5000

    # colour: tolerance (not an exact match — see shadow_diff_mask; the error comes from `alpha_composite`
    # un-premultiplying with integers). No constant is right for every alpha (item 5, review round 2: ±1 passes
    # comfortably at alpha=0.30 (0.839) — the config the test loads — but ±2 fails outright at alpha=0.10 (0.020)
    # and 0.15 (0.001)); derive the tolerance FROM shadow.alpha with `shadow_tol`, see the parametrised test
    # `test_shadow_color_tolerance_scales_with_alpha` guarding the formula over 0.10/0.15/0.20/0.30/0.50.
    tol = shadow_tol(real.alpha)
    colors = with_shadow[..., :3][shadow_px].astype(int)
    frac_close = (np.abs(colors - np.array(rgb)) <= tol).all(axis=1).mean()
    assert frac_close > 0.75

    # alpha cap: clamped to exactly int(255 × alpha) — the SAME fill formula `int(a × alpha)` at the peak a=255
    # (item 2, review round 2: `round()` was once off by one step and let ringing through) — not exceeded, and the
    # cap is reached (the solid area in the middle of the shadow). Pin the ACTUAL NUMBER for the alpha=0.30
    # currently in rig.yaml (76) instead of recomputing the production expression in the test (the old test wrote
    # `round(255 × alpha)` exactly like production, so it did not catch production switching round↔int — the
    # whole file stayed green even though the reviewer changed the formula).
    assert real.alpha == pytest.approx(0.30)
    max_alpha = int(with_shadow[..., 3][shadow_px].max())
    assert max_alpha == 76

    # item 1, review round 2: do NOT use shadow_diff_mask here — `shadow_px` is DEFINED as where with>0
    # and without==0, so "without==0 on shadow_px" is a tautology that can never fail (even if shadow drawing
    # were removed entirely). Compute an INDEPENDENT geometric region: the character's alpha bbox (measured
    # directly from without_shadow) with `shadow_matrix` applied (converted to box px exactly as render_frame
    # does) → the strip JUST BELOW contact_y, ≥2 px from the character bbox. That strip is entirely outside the
    # character, so without_shadow MUST be empty there no matter what is drawn; with_shadow must have pixels there
    # if render_frame still draws the shadow — the mutation test (drop shadow drawing, i.e.
    # `render_frame(..., shadow=None, ...)` even when called with `real`) turns the next assert RED (hand-checked).
    char_alpha = without_shadow[..., 3]
    ys, xs = np.nonzero(char_alpha)
    cx0, cy0, cx1, cy1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    s_box = rig.translate(-box[0], -box[1]) @ puppet_render.shadow_matrix(real, contact_y) @ rig.translate(box[0], box[1])
    corners = np.array([[cx0, cy0, 1], [cx1, cy0, 1], [cx0, cy1, 1], [cx1, cy1, 1]], dtype=float).T
    shadow_pts = (s_box @ corners)[:2].T
    row0 = min(box[3], max(int(cy1) + 2, int(np.ceil(shadow_pts[:, 1].min())), 0))
    row1 = min(box[3], int(np.floor(shadow_pts[:, 1].max())))
    col0, col1 = max(0, int(np.floor(shadow_pts[:, 0].min()))), min(box[2], int(np.ceil(shadow_pts[:, 0].max())))
    assert row1 > row0 and col1 > col0  # valid strip after clamping to the box, not empty
    region_without = without_shadow[row0:row1, col0:col1, 3]
    region_with = with_shadow[row0:row1, col0:col1, 3]
    assert (region_without == 0).all()  # outside the character bbox — empty whatever is drawn, by pure geometry
    assert (region_with > 0).any()  # the shadow must appear in this geometric strip if render_frame still draws it

    # squash=1 (no flattening): the projection is a mirror around contact_y — there is still cross-row
    # interpolation because contact_y is half a pixel off (861.52 in this fixture), so it does NOT reach
    # round(255×alpha); the alpha formula in render_frame is int(a × alpha) (not round), so most solid pixels must
    # be exactly int(255 × alpha). Measured (after clamping to the cap): 0.8736 — the old 0.9 threshold was
    # measured on a misaligned mask (0.985, wrong).
    precise = ShadowCfg(squash=1.0, shear=0.0, alpha=0.5, color_index=-1)
    box2 = puppet_render.sequence_box(puppet, [f], CANVAS, shadow=precise)
    img2 = np.asarray(puppet_render.render_frame(puppet, f, {}, box2, precise, rgb))
    without2 = np.asarray(puppet_render.render_frame(puppet, f, {}, box2))
    mask2 = shadow_diff_mask(img2, without2)
    target = int(255 * precise.alpha)
    vals2 = img2[..., 3][mask2].astype(int)
    assert (vals2 == target).sum() / len(vals2) > 0.85


def test_shadow_renders_for_flipped_puppet_too(flipped_puppet):
    """B5: every other shadow test in this file uses `puppet` (facing right, `flipped=False`) — shadows on a
    FLIPPED puppet (`facing: left`, `rig.fk` negates the angles — see the `rig.fk_matrices` docstring) had no case
    before this fix. `shadow_matrix` works in CANVAS px AFTER FK, so in theory it does not depend on flip; guard
    it with the same shadow area range [4900, 5000] that
    `test_render_frame_draws_shadow_before_figure_with_right_colour_and_alpha` measured for the UNflipped puppet
    (measured on the flipped one: 4955 px, same narrow band) — if the flip wiring accidentally distorts the shadow
    geometry (e.g. confuses pre-flip rig coordinates) the area will drift out of this range."""
    contact_y = puppet_render.frame_bbox(flipped_puppet, frame(contact_y=0.0))[3]
    f = frame(contact_y=contact_y)
    real = load_rig().shadow
    rgb = (10, 200, 30)

    box = puppet_render.sequence_box(flipped_puppet, [f], CANVAS, shadow=real)
    with_shadow = np.asarray(puppet_render.render_frame(flipped_puppet, f, {}, box, real, rgb))
    without_shadow = np.asarray(puppet_render.render_frame(flipped_puppet, f, {}, box))
    shadow_px = shadow_diff_mask(with_shadow, without_shadow)
    assert 4900 <= shadow_px.sum() <= 5000


@pytest.mark.parametrize("alpha", [0.10, 0.15, 0.20, 0.30, 0.50])
def test_shadow_color_tolerance_scales_with_alpha(puppet, alpha):
    """Item 5, review round 2: no CONSTANT tolerance is right for every `shadow.alpha` — ±1 passes comfortably at
    alpha=0.30 (0.839 > 0.75, the config the old test loaded), yet the justification for ±2 was taken from there;
    conversely ±2 fails outright at alpha=0.10 (measured: 0.020) and 0.15 (measured: 0.001). `shadow_tol(alpha)`
    derives the tolerance from alpha itself (~255 / (2 × round(255×alpha)), the un-premultiply error of
    `alpha_composite`) — this test proves the formula holds across the whole valid alpha range, not just 0.30."""
    cfg = ShadowCfg(squash=load_rig().shadow.squash, shear=load_rig().shadow.shear, alpha=alpha, color_index=-1)
    contact_y = puppet_render.frame_bbox(puppet, frame(contact_y=0.0))[3]
    f = frame(contact_y=contact_y)
    rgb = (10, 200, 30)

    box = puppet_render.sequence_box(puppet, [f], CANVAS, shadow=cfg)
    with_shadow = np.asarray(puppet_render.render_frame(puppet, f, {}, box, cfg, rgb))
    without_shadow = np.asarray(puppet_render.render_frame(puppet, f, {}, box))
    shadow_px = shadow_diff_mask(with_shadow, without_shadow)

    tol = shadow_tol(alpha)
    colors = with_shadow[..., :3][shadow_px].astype(int)
    frac_close = (np.abs(colors - np.array(rgb)) <= tol).all(axis=1).mean()
    assert frac_close > 0.75, f"alpha={alpha} tol={tol} frac={frac_close:.4f}"


@pytest.mark.parametrize("alpha", [0.10, 0.25, 0.50])
def test_shadow_alpha_cap_matches_int_formula_not_round(puppet, alpha):
    """Gap found in review round 3: the test above pins `max_alpha == 76` at alpha=0.30 (rig.yaml config),
    but `int(255×0.30) = 76` and `round(255×0.30) = 76` COINCIDE (Python rounds half to even:
    `round(76.5) = 76`), so that assert did NOT catch the reviewer switching production from `int()`
    to `round()` in the clamp cap (`cap = int(255 * shadow.alpha)`) — measured by hand: all 20/20 tests in the
    file stayed green after the switch. The three alphas here were CHOSEN because `int(255×alpha)` and
    `round(255×alpha)` really differ, unlike at 0.30: 0.10 → 25 vs 26, 0.25 → 63 vs 64, 0.50 → 127 vs 128.

    The cap only matters if the BICUBIC overshoot at the silhouette edge actually reaches it (otherwise the
    clamp is never triggered and the assert below is meaningless) — measured by hand by removing the clamp step in
    `render_frame` (build flat-alpha then paste with affine, no `putalpha(min(...))`): the UNclamped nominal
    alpha still overshoots to 28 (alpha=0.10), 71 (alpha=0.25), 143 (alpha=0.50) — all above BOTH the int and
    round caps above, so if production switched to `round()` the measured `max_alpha` would jump to the round
    value (26/64/128) instead of staying at int — this test tells them apart.

    The cap is computed FROM the `alpha` parameter with independent arithmetic right in the test
    (`int(255 * alpha)`), NOT by importing the expression from `puppet_render.py` — copying the production
    expression and comparing it with itself would change round↔int on both sides at once and never fail
    (exactly the bug that happened when the old test pinned 76 instead of computing it, and 76 happened to
    match both formulas)."""
    cfg = ShadowCfg(squash=load_rig().shadow.squash, shear=load_rig().shadow.shear, alpha=alpha, color_index=-1)
    contact_y = puppet_render.frame_bbox(puppet, frame(contact_y=0.0))[3]
    f = frame(contact_y=contact_y)
    rgb = (10, 200, 30)

    box = puppet_render.sequence_box(puppet, [f], CANVAS, shadow=cfg)
    with_shadow = np.asarray(puppet_render.render_frame(puppet, f, {}, box, cfg, rgb))
    without_shadow = np.asarray(puppet_render.render_frame(puppet, f, {}, box))
    shadow_px = shadow_diff_mask(with_shadow, without_shadow)

    int_cap = int(255 * alpha)
    round_cap = round(255 * alpha)
    assert int_cap != round_cap  # guard: the chosen alpha must tell the two formulas apart, unlike 0.30

    max_alpha = int(with_shadow[..., 3][shadow_px].max())
    assert max_alpha == int_cap


def _reference_render(puppet, f, mouths_d, box, shadow=None, rgb=(0, 0, 0)):
    """An independent REFERENCE path reproducing VERBATIM the algorithm from BEFORE item 8 (review round 2): draw
    the shadow shape (if any) from a separately drawn `sil` (redrawing ALL parts a second time, exactly like the
    old version — this very redraw is what item 8 removed from production), then draw each part + the mouth into
    `img` with ONE single `sorted(order)` loop. Uses no internal helper of the new `render_frame` (does not build
    `body`, does not reuse the bbox) — fully independent, to guard that production does not change output when
    optimising."""
    bx, by, bw, bh = box
    g = rig.translate(-bx, -by) @ puppet_render.world_matrix(puppet, f)
    t = rig.fk(puppet, f.angles, f.torso_sy)
    img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    if shadow is not None:
        sil = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        for name, p in puppet.parts.items():
            puppet_render._paste_affine(sil, p.image, g @ t[name] @ rig.translate(*p.origin))
        bbox = sil.getchannel("A").getbbox()
        if bbox is not None:
            sx0, sy0 = bbox[0], bbox[1]
            sil = sil.crop(bbox)
            s = rig.translate(-bx, -by) @ puppet_render.shadow_matrix(shadow, f.contact_y) @ rig.translate(bx, by) @ rig.translate(sx0, sy0)
            flat = Image.new("RGBA", sil.size, (*rgb, 0))
            flat.putalpha(sil.getchannel("A").point(lambda a: int(a * shadow.alpha)))
            puppet_render._paste_affine(img, flat, s)
            cap = int(255 * shadow.alpha)
            img.putalpha(img.getchannel("A").point(lambda a: min(a, cap)))
    mouth_tag = "__mouth__"
    order: list[tuple[int, int, str]] = [(p.z, 0, n) for n, p in puppet.parts.items()]
    if f.viseme and f.viseme in mouths_d:
        order.append((puppet.parts[puppet.head].z, 1, mouth_tag))
    for _, _, name in sorted(order):
        if name == mouth_tag:
            m = mouths_d[f.viseme]
            s = puppet.mouth_width_rig / m.width
            cx, cy = puppet.mouth_center
            puppet_render._paste_affine(
                img, m, g @ t[puppet.head] @ rig.translate(cx - m.width * s / 2, cy - m.height * s / 2) @ np.diag([s, s, 1.0])
            )
        else:
            p = puppet.parts[name]
            puppet_render._paste_affine(img, p.image, g @ t[name] @ rig.translate(*p.origin))
    return img


def test_render_frame_shadow_optimization_matches_bytes_exactly(puppet):
    """Item 8, review round 2: `render_frame` now builds the parts EXACTLY ONCE (the `body` layer, in the original
    z order including the mouth) and reuses that `body` to get the shadow shape/bbox — dropping the second redraw
    of ALL parts done only to measure the shadow in the old version (measured on the stub rig, 80 frames: turning
    shadows on used to cost ×2.47-2.53 versus off; ×1.61-1.86 after merging — reported in the task report). No
    intermediate drawing step is added to or removed from the original composite chain (`body` IS that chain when
    shadows are off; with shadows it only adds EXACTLY ONE `alpha_composite(body)` in place of N per-part redraws),
    so the output is BYTE-FOR-BYTE identical to `_reference_render` (the OLD, independent algorithm) in BOTH the
    shadow off and on cases — including when an arm crosses the body (overlapping alpha between two parts of
    different z, where another option considered — splitting `body` into two layers and recombining — showed ±1
    colour level differences from an extra intermediate rounding step; see the `render_frame` docstring).
    Mutation test: replace `sorted(order)` with an unsorted loop over `puppet.parts.items()` (breaks z order)
    → RED (hand-checked)."""
    contact_y = puppet_render.frame_bbox(puppet, frame(contact_y=0.0))[3]
    real = load_rig().shadow
    cases = [
        frame(contact_y=contact_y),
        frame(contact_y=contact_y, viseme="C"),
        frame(contact_y=contact_y, viseme="C", angles={"head": 35}),
        frame(contact_y=contact_y, viseme="A", angles={"upper_arm_near": 60, "forearm_near": -40}),
    ]
    m = mouths()
    for f in cases:
        for shadow in (None, real):
            box = puppet_render.sequence_box(puppet, [f], CANVAS, shadow=shadow)
            got = puppet_render.render_frame(puppet, f, m, box, shadow=shadow, rgb=(10, 200, 30))
            want = _reference_render(puppet, f, m, box, shadow=shadow, rgb=(10, 200, 30))
            assert got.tobytes() == want.tobytes(), (f, shadow)


def test_shadow_diff_mask_area_is_geometry_not_alpha(puppet):
    """`shadow_diff_mask` measures the shadow SHAPE by `squash` (flattening), not `alpha` (item 9, review round 2:
    the old version never varied `alpha`, so the test name was not proven — that half is added below). Changing
    `squash` changes the area a lot (measured: 0.18→4959 px, 0.05→~1366, 0.50→~13835); by contrast sweeping
    `alpha` over the whole valid range 0.10→0.50 (squash/shear kept at the rig.yaml config) only moves it between
    4922-4965 px, i.e. within the same narrow range [4900, 5000] that
    `test_render_frame_draws_shadow_before_figure_with_right_colour_and_alpha` guards for alpha=0.30 — numeric proof that
    the mask does not measure alpha. Pinning that narrow range is only valid at the current squash=0.18. The AREA
    IS INSENSITIVE to `shear` (item 3, review round 2: measured with squash/alpha fixed, shear 0.55→4959 px,
    0.0→4932, −0.55→4956 px — all within [4900, 5000]; flipping the shear sign in config/rig.yaml still is not
    caught by measuring area) — the shear sign is guarded by the POSITION of the shadow centroid below, while the
    shear sign of the matrix ITSELF is already guarded separately by `test_shadow_matrix_pins_the_ground_contact_point` (this
    is not a correctness gap, only the old docstring/comment overstated the real scope)."""
    real = load_rig().shadow
    contact_y = puppet_render.frame_bbox(puppet, frame(contact_y=0.0))[3]
    f = frame(contact_y=contact_y)
    rgb = (10, 200, 30)

    def area(cfg: ShadowCfg) -> int:
        box = puppet_render.sequence_box(puppet, [f], CANVAS, shadow=cfg)
        with_s = np.asarray(puppet_render.render_frame(puppet, f, {}, box, cfg, rgb))
        without_s = np.asarray(puppet_render.render_frame(puppet, f, {}, box))
        return int(shadow_diff_mask(with_s, without_s).sum())

    small = area(ShadowCfg(squash=0.05, shear=real.shear, alpha=real.alpha, color_index=real.color_index))
    big = area(ShadowCfg(squash=0.50, shear=real.shear, alpha=real.alpha, color_index=real.color_index))
    current = area(real)
    assert small < 2500 < current < big  # squash: area changes a lot (narrow range [4900,5000] guarded by the other test)

    # "not alpha": sweep alpha over the whole valid range with squash/shear unchanged — the area must stay almost
    # still, in clear contrast with how much it changes with squash above (1366 → 4959 → 13835)
    areas_by_alpha = [area(ShadowCfg(squash=real.squash, shear=real.shear, alpha=a, color_index=real.color_index))
                       for a in (0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.50)]
    assert max(areas_by_alpha) - min(areas_by_alpha) < 100
    assert all(4900 <= a <= 5000 for a in areas_by_alpha)

    # shear sign at the IMAGE level: the area cannot catch it (see docstring), so guard it with the x centroid of
    # the shadow mask — a FIXED box for all three renders (not sequence_box, since the box size also depends on
    # shear) so the centroids share a coordinate frame; positive shear must push the shadow centroid RIGHT of
    # shear=0 and negative shear must push it LEFT (matches `test_shadow_matrix_pins_the_ground_contact_point`: x' = x + shear × h).
    box_fixed = (0, 0, CANVAS[0], CANVAS[1])

    def centroid_x(shear: float) -> float:
        cfg = ShadowCfg(squash=real.squash, shear=shear, alpha=real.alpha, color_index=real.color_index)
        with_s = np.asarray(puppet_render.render_frame(puppet, f, {}, box_fixed, cfg, rgb))
        without_s = np.asarray(puppet_render.render_frame(puppet, f, {}, box_fixed))
        _, xs = np.nonzero(shadow_diff_mask(with_s, without_s))
        return float(xs.mean())

    left, mid, right = centroid_x(-real.shear), centroid_x(0.0), centroid_x(real.shear)
    assert left < mid < right


def test_shadow_position_is_relative_to_character_not_box_origin(puppet):
    """`render_frame` converts `shadow_matrix` (defined in CANVAS px) to BOX px with
    `translate(-bx,-by) @ shadow_matrix @ translate(bx,by)`: move to the box origin, apply the matrix, move back.
    Swapping the two sides (`translate(bx,by) @ M @ translate(-bx,-by)`) does not show at bx=by=0 (the box usually
    hugs the character), so drawing just ONE box does not catch it. Draw the SAME frame at TWO different box
    origins (small enough that the shadow still fits inside), map both renders into a shared coordinate frame (add
    the box origin back) — the shadows must coincide because their position depends only on the character, not on
    the box origin."""
    real = load_rig().shadow
    contact_y = puppet_render.frame_bbox(puppet, frame(contact_y=0.0))[3]
    f = frame(contact_y=contact_y)
    rgb = (10, 200, 30)
    bw, bh = 620, 950  # enough to fully contain the bbox-with-shadow (measured ≈ 582 × 930) with a box origin near 0
    box_a, box_b = (4, 4, bw, bh), (9, 9, bw, bh)

    def mask_in_shared_frame(box: tuple[int, int, int, int]) -> np.ndarray:
        bx, by, w, h = box
        with_s = np.asarray(puppet_render.render_frame(puppet, f, {}, box, real, rgb))
        without_s = np.asarray(puppet_render.render_frame(puppet, f, {}, box))
        mask = shadow_diff_mask(with_s, without_s)
        shared = np.zeros((1300, 900), dtype=bool)  # shared coordinate frame, larger than the real canvas so nothing is cut
        shared[by:by + h, bx:bx + w] = mask
        return shared

    mask_a, mask_b = mask_in_shared_frame(box_a), mask_in_shared_frame(box_b)
    assert mask_a.sum() > 1000  # there is a real shadow, not empty
    assert np.array_equal(mask_a, mask_b)


def test_sequence_box_is_even_inside_canvas_and_covers_motion(puppet):
    frs = [frame(x=100.0), frame(x=500.0)]
    bx, by, bw, bh = puppet_render.sequence_box(puppet, frs, CANVAS)
    assert bx % 2 == 0 and by % 2 == 0 and bw % 2 == 0 and bh % 2 == 0
    assert 0 <= bx and bx + bw <= CANVAS[0] and 0 <= by and by + bh <= CANVAS[1]
    assert bw > 400  # covers the whole walk 100 → 500


def test_sequence_box_with_shadow_contains_old_box_and_all_shadow_corners(puppet):
    """B4: Spec §3 requires the box with shadow (`sequence_box(..., shadow=...)`) ⊇ the box without, AND to contain
    all four corners of every frame's shadow mask — `test_sequence_box_is_even_inside_canvas_and_covers_motion`
    (which passes no `shadow=`) does not guard this. Compare the two bboxes directly (without calling
    `sequence_box`/`frame_bbox` again to check itself).

    SCOPE (corrected, review round 2, item 6 — the previous version wrongly said "INDEPENDENT"): the code below
    that builds the four shadow mask corners REUSES exactly the bricks that `frame_bbox` also uses
    (`world_matrix`, `rig.fk`, `puppet_render._corners`, `shadow_matrix`) — it is not a different geometric
    computation. This test therefore ONLY catches WIRING errors in `sequence_box` (e.g. forgetting to pass
    `shadow=` down to `frame_bbox`, forgetting margin/even rounding for the shadow extension), NOT errors inside
    those four bricks themselves (e.g. `shadow_matrix` computing shear/flattening wrongly) — that kind of error
    belongs to each brick's own test (`test_shadow_matrix_pins_the_ground_contact_point` and similar for
    `world_matrix`/`rig.fk`/`_corners`).

    Mutation test: call `sequence_box(..., shadow=None)` (drop the shadow argument while still expecting a box
    with shadow) → the "contains all four corners" assert goes RED (hand-checked, see final-fix-report.md)."""
    real = load_rig().shadow
    contact_y = puppet_render.frame_bbox(puppet, frame(contact_y=0.0))[3]  # bottom edge of the shadow-less bbox ≈ feet
    # x near the canvas centre (unlike the 100/500 used by other tests in this file) so both the line art and the
    # shadow (with shear) lie ENTIRELY within CANVAS — otherwise "contains all four corners" would fail for a
    # completely different reason (line art/shadow naturally CUT by the box at the canvas edge, CORRECT
    # `sequence_box` behaviour — a separate test already guards that cut).
    frs = [frame(x=300.0, contact_y=contact_y), frame(x=350.0, contact_y=contact_y)]

    box_plain = puppet_render.sequence_box(puppet, frs, CANVAS)
    box_shadow = puppet_render.sequence_box(puppet, frs, CANVAS, shadow=real)

    # new bbox ⊇ old bbox
    px0, py0, pw, ph = box_plain
    sx0, sy0, sw, sh = box_shadow
    assert sx0 <= px0 and sy0 <= py0
    assert sx0 + sw >= px0 + pw and sy0 + sh >= py0 + ph
    assert (sx0, sy0, sw, sh) != (px0, py0, pw, ph)  # the shadow really enlarges the box, not a coincidental match

    # contains all four corners of EVERY frame's shadow mask — recompute "union of all parts after FK" INDEPENDENTLY
    # with the same matrix-building blocks (world_matrix/rig.fk/_corners) that `frame_bbox` uses, but do NOT call
    # `frame_bbox(..., shadow=...)` (the function under guard) — only reuse the bricks below it, the same way
    # `_reference_render` above does for `render_frame`. Note: shadow_matrix is applied to EACH CROP corner of
    # each part (not to the four corners of the merged CHARACTER bbox) — a character is not a rectangle, so the two
    # are NOT equivalent; this is exactly the algorithm `frame_bbox` uses.
    for f in frs:
        g = puppet_render.world_matrix(puppet, f)
        t = rig.fk(puppet, f.angles, f.torso_sy)
        pts = np.concatenate([
            puppet_render._corners(g @ t[n] @ rig.translate(*p.origin), p.image.width, p.image.height)
            for n, p in puppet.parts.items()
        ])
        s = puppet_render.shadow_matrix(real, f.contact_y)
        h = np.concatenate([pts, np.ones((len(pts), 1))], axis=1)
        shadow_pts = (s @ h.T)[:2].T
        assert (shadow_pts[:, 0] >= sx0 - 1e-6).all() and (shadow_pts[:, 0] <= sx0 + sw + 1e-6).all()
        assert (shadow_pts[:, 1] >= sy0 - 1e-6).all() and (shadow_pts[:, 1] <= sy0 + sh + 1e-6).all()


def test_render_frame_draws_body_and_mouth_moves_with_head(puppet):
    box = puppet_render.sequence_box(puppet, [frame()], CANVAS)
    img = puppet_render.render_frame(puppet, frame(), {}, box)
    assert img.size == (box[2], box[3]) and np.asarray(img)[..., 3].max() == 255
    a = puppet_render.render_frame(puppet, frame(viseme="C"), mouths(), box)
    b = puppet_render.render_frame(puppet, frame(viseme="C", angles={"head": 40}), mouths(), box)
    red_a, red_b = red_px(a), red_px(b)
    assert len(red_a) > 50 and len(red_b) > 50
    assert np.linalg.norm(red_a.mean(axis=0) - red_b.mean(axis=0)) > 5  # the mouth moved with the head
    # closed mouth (None) → no red
    c = puppet_render.render_frame(puppet, frame(viseme=None), mouths(), box)
    assert len(red_px(c)) == 0


def test_subpixel_motion_changes_pixels_smoothly(puppet):
    box = puppet_render.sequence_box(puppet, [frame(x=300.0), frame(x=301.0)], CANVAS)
    a = np.asarray(puppet_render.render_frame(puppet, frame(x=300.0), {}, box)).astype(int)
    b = np.asarray(puppet_render.render_frame(puppet, frame(x=300.4), {}, box)).astype(int)
    diff = np.abs(a - b)[..., 3]
    assert 0 < diff.max() < 255  # changed, but on soft edges (no whole-pixel jumps)


def test_render_char_writes_sequence_and_caches(puppet, tmp_path):
    frs = [frame(t=i / 12, x=300.0 + i) for i in range(6)]
    key = puppet_render.sequence_key(puppet, frs, CANVAS)
    info = puppet_render.render_char(puppet, frs, mouths(), CANVAS, tmp_path / "seq", 12, 1.2, key)
    assert info.frames == 6 and info.fps == 12 and info.pattern.endswith("%04d.png") and info.parallax == 1.2
    assert (tmp_path / "seq" / "0001.png").exists() and (tmp_path / "seq" / "0006.png").exists()
    meta = json.loads((tmp_path / "seq" / "meta.json").read_text(encoding="utf-8"))
    assert meta["key"] == key and (meta["x"], meta["y"], meta["w"], meta["h"]) == (info.x, info.y, info.w, info.h)
    m1 = (tmp_path / "seq" / "0003.png").stat().st_mtime_ns
    info2 = puppet_render.render_char(puppet, frs, mouths(), CANVAS, tmp_path / "seq", 12, 1.2, key)
    assert info2 == info and (tmp_path / "seq" / "0003.png").stat().st_mtime_ns == m1  # cache-hit
    (tmp_path / "seq" / "0006.png").unlink()  # missing file → redraw
    puppet_render.render_char(puppet, frs, mouths(), CANVAS, tmp_path / "seq", 12, 1.2, key)
    assert (tmp_path / "seq" / "0006.png").exists()
    assert puppet_render.sequence_key(puppet, frs[:5], CANVAS) != key
    assert puppet_render.sequence_key(puppet, frs, CANVAS, extra="mouths-v2") != key  # different extra → different key
    # new sequence is shorter (different key) → old frames 0005/0006 must be deleted so image2 does not pick them up
    key4 = puppet_render.sequence_key(puppet, frs[:4], CANVAS)
    info4 = puppet_render.render_char(puppet, frs[:4], mouths(), CANVAS, tmp_path / "seq", 12, 1.2, key4)
    assert info4.frames == 4 and (tmp_path / "seq" / "0004.png").exists()
    assert not (tmp_path / "seq" / "0005.png").exists() and not (tmp_path / "seq" / "0006.png").exists()
    # meta missing fields → cache miss, redraw rather than KeyError
    (tmp_path / "seq" / "meta.json").write_text(json.dumps({"key": key4}), encoding="utf-8")
    assert puppet_render.render_char(puppet, frs[:4], mouths(), CANVAS, tmp_path / "seq", 12, 1.2, key4) == info4


def test_sequence_key_changes_when_only_contact_y_differs(puppet):
    """A later task (shadows) draws according to `contact_y`; if the ground changes but the cache key does not, the
    old PNG sequence (old shadow) would still be reused. Two frame sequences differing only in `contact_y` — every
    other field the same — must produce two different keys."""
    frs_a = [frame(t=i / 12, x=300.0 + i, contact_y=900.0) for i in range(4)]
    frs_b = [frame(t=i / 12, x=300.0 + i, contact_y=920.0) for i in range(4)]
    assert puppet_render.sequence_key(puppet, frs_a, CANVAS) != puppet_render.sequence_key(puppet, frs_b, CANVAS)


def test_sequence_extra_tracks_meta_rig_config_and_mouth_files(tmp_path):
    """The sequence cache key must change when vision runs again (meta), rig.yaml changes, rig.png changes, a mouth
    cell changes PIXELS (same name, same size) or the shadow colour changes — and must NOT change when only the
    mtime changes (copying assets again does not force a redraw)."""
    import os

    from storyforge.produce.gems_assets import MouthSet, RigAsset

    def mset(d, color=(255, 0, 0, 255)):
        d.mkdir(parents=True, exist_ok=True)
        cells = {}
        for k in "ABCDEF":
            Image.new("RGBA", (8, 4), color).save(d / f"mouth_{k}.png")
            cells[k] = d / f"mouth_{k}.png"
        return MouthSet("x", d / "raw.png", cells, 1, 0)

    Image.new("RGBA", (16, 32), (10, 20, 30, 255)).save(tmp_path / "rig.png")
    kps = {k: tuple(v) for k, v in STUB_KEYPOINTS["humanoid"].items()}
    out = RigAsset("x", "humanoid", tmp_path / "raw.png", tmp_path / "rig.png", tmp_path / "rig.json", kps, (0.5, 0.2), 0.05, "abc", 1, 0)
    rcfg = load_rig()
    shadow_rgb = (0, 0, 0)
    m1 = mset(tmp_path / "m1")
    e1 = puppet_render.sequence_extra(out, m1, rcfg, shadow_rgb)
    assert e1 and e1 == puppet_render.sequence_extra(out, m1, rcfg, shadow_rgb)  # stable
    # meta changes (vision re-anchors the mouth) → different
    ra2 = RigAsset("x", "humanoid", out.raw_path, out.path, out.meta_path, kps, (0.5, 0.21), 0.05, "abc", 1, 0)
    assert puppet_render.sequence_extra(ra2, m1, rcfg, shadow_rgb) != e1
    # rig.yaml changes (fps) → different
    rcfg2 = rcfg.model_copy(update={"fps": rcfg.fps + 1})
    assert puppet_render.sequence_extra(out, m1, rcfg2, shadow_rgb) != e1
    # only mtime changes (same bytes) → NOT different
    os.utime(m1.cells["A"], ns=(0, 0))
    os.utime(tmp_path / "rig.png", ns=(0, 0))
    assert puppet_render.sequence_extra(out, m1, rcfg, shadow_rgb) == e1
    # a mouth cell rewritten with different pixels, same image file size → different
    Image.new("RGBA", (8, 4), (0, 255, 0, 255)).save(m1.cells["A"])
    e2 = puppet_render.sequence_extra(out, m1, rcfg, shadow_rgb)
    assert e2 != e1
    # rig.png rewritten with different pixels (e.g. re-keyed) → different
    Image.new("RGBA", (16, 32), (11, 20, 30, 255)).save(tmp_path / "rig.png")
    assert puppet_render.sequence_extra(out, m1, rcfg, shadow_rgb) != e2
    # shadow colour changes (different palette/color_index) → different, everything else unchanged
    assert puppet_render.sequence_extra(out, m1, rcfg, (10, 20, 30)) != puppet_render.sequence_extra(out, m1, rcfg, shadow_rgb)


def test_humanoid_robe_goes_through_build_plan_render(tmp_path):
    """D-040: a new body goes all the way through build_puppet → plan_char → render_char with NO code change — the
    skirt sways, no thigh bones."""
    from storyforge.animate.motion import CharSpec

    st = load_style()
    g = st.gems("gems-cutout")
    pal = g.palette("warm-ochre")
    raw = png_bytes_to_file(
        FakeGemsGen(pal, g.key_color).generate(GenRequest("m", rig_prompt("x", "humanoid_robe", g, pal), (), "1:1", "1K")),
        tmp_path / "rig.raw.png",
    )
    with Image.open(raw) as im:
        keying.key_color(im, g.keying).save(tmp_path / "rig.png")
    (mx, my), mw = STUB_MOUTH["humanoid_robe"]
    meta = {"keypoints": {k: list(v) for k, v in STUB_KEYPOINTS["humanoid_robe"].items()}, "mouth_center": [mx, my], "mouth_width": mw}
    rcfg = load_rig()
    body = rcfg.bodies["humanoid_robe"]
    p = rig.build_puppet(tmp_path / "rig.png", meta, "humanoid_robe", body, rcfg.joint_overlap_px, False, raw_sha1="abc")
    spec = CharSpec("ba", "humanoid_robe", "standing", "walk_in_left", [], "center", 324.0,
                    {"left": 160.0, "center": 324.0, "right": 500.0}, False, [], [], [], 3.0)
    frames = motion.plan_char(spec, body, rcfg, motion.PuppetGeom.from_puppet(p),
                              lambda x: (900.0, 700.0), float(CANVAS[0]))
    assert frames and max(abs(f.angles.get("skirt", 0.0)) for f in frames) > 3
    assert not any(k.startswith(("thigh", "shin")) for f in frames for k in f.angles)
    key = puppet_render.sequence_key(p, frames, CANVAS)
    info = puppet_render.render_char(p, frames, mouths(), CANVAS, tmp_path / "seq", rcfg.fps, 1.0, key)
    assert info.frames == len(frames) and (tmp_path / "seq" / "0001.png").exists()
    last = tmp_path / "seq" / f"{info.frames:04d}.png"  # frame 1 is still off canvas (walking in)
    with Image.open(last) as im:
        assert np.asarray(im.convert("RGBA"))[..., 3].max() == 255  # the character is visible


def test_walking_foot_pinning_holds_with_real_puppet_geom(puppet):
    """Item 5, review round 2: `test_puppetgeom_from_puppet_copies_fk_fields` (tests/test_rig.py) lists every field
    `PuppetGeom.from_puppet` copies from `Puppet` but MISSES `no_scale_bones` — change that field to
    `frozenset()` inside `from_puppet` and all 476 other tests (including
    `test_stance_foot_stays_grounded_through_walk_cycle` in test_motion.py) stay green, because that test uses a hand-rolled
    GEOM (setting `no_scale_bones` directly, not via `from_puppet`) AND compares `plan_char` against a "baseline"
    it recomputes with that SAME `geom.no_scale_bones` — which cancels out whether `no_scale_bones` is right or
    wrong (if from_puppet is wrong, both sides are wrong the same way and the difference is still 0).

    This test differs by comparing against `f.contact_y` — a reference INDEPENDENT of `geom` (decided only by
    `ground_at(x)`, not passing through `no_scale_bones`) — so it really catches the wiring error. Measure the
    SPREAD (max − min), not an absolute value: `feet_dy_rig` (measured from the alpha bbox) and the FK reference
    at the base pose can differ by a fixed calibration constant (not a bug) — the foot pinning invariant only
    requires that constant NOT change across frames, i.e. spread ≈ 0, walking or standing still.

    Measured (scenario below, stub rig `warm-ochre`): correct `no_scale_bones` → spread = 0.0 px (absolute, pure
    algebra) while walking; changed to `frozenset()` → spread ≈ 8.3 px.

    Mutation test: `dataclasses.replace(geom, no_scale_bones=frozenset())` right after `from_puppet`
    (simulating the item 5 bug) → the assert below must go RED."""
    import dataclasses

    from storyforge.animate import rig as rig_mod

    rcfg = load_rig()
    body = rcfg.bodies["humanoid"]
    geom = motion.PuppetGeom.from_puppet(puppet)
    assert geom.no_scale_bones, "a real rig must have a leg chain exempt from scaling, otherwise the test below is meaningless"

    def ground(x: float) -> tuple[float, float]:
        return 900.0, 700.0

    spec_ = motion.CharSpec(
        "a", "humanoid", "walking", "enter_left", [], "left", 200.0,
        {"left": 200.0, "center": 324.0, "right": 500.0}, False, [], [], [], 6.0,
    )

    def spread(g: motion.PuppetGeom) -> float:
        frames = motion.plan_char(spec_, body, rcfg, g, ground, float(CANVAS[0]))
        feet = body.foot_bones
        pivot = g.pivots[g.root][1]

        def low(angles, torso_sy):
            m = rig_mod.fk_matrices(g.parents, g.pivots, angles, g.flipped, g.root, torso_sy, g.no_scale_bones)
            return max(rig_mod.apply(m[b], *g.tips[b])[1] for b in feet)

        diffs = [f.y + (low(f.angles, f.torso_sy) - pivot) * f.scale - f.contact_y for f in frames]
        return max(diffs) - min(diffs)

    assert spread(geom) < 1e-6
    assert spread(dataclasses.replace(geom, no_scale_bones=frozenset())) > 1.0


def test_standing_character_bottom_edge_stays_pinned_to_ground_across_breath_cycle(puppet):
    """A1: measure with the REAL IMAGE (render_frame, pure PIL — no ffmpeg needed), not just abstract FK. A
    `standing` character standing COMPLETELY STILL through a full breathing cycle (period_s=3.0s, config/rig.yaml)
    must keep the bottom of its line art (the real alpha bbox bottom, not the box bottom) on `contact_y` with an
    error under 1 px.

    Before A1: the measured line-art bottom swung −5.7 → +4.3 px around contact_y (10 px peak to peak, at the
    breathing period) because `thigh.from == hip == torso.from`, so `scale_about(root, 1, torso_sy)` (breathing)
    stretched/shortened the thighs too — and because `shadow_matrix` maps `y > contact_y → y' < contact_y`, the
    shadow edge was once drawn HIGHER than the toes for half of that cycle (see final-fix-report.md).

    Mutation test: remove the `no_scale_bones` split in `rig.fk_matrices` (let torso_sy propagate down to the legs
    again, i.e. revert A1) → the assert below goes RED (hand-checked, see final-fix-report.md)."""
    rcfg = load_rig()
    body = rcfg.bodies["humanoid"]
    ground_h = 700.0

    def ground(x: float) -> tuple[float, float]:
        return 900.0, ground_h

    spec_ = motion.CharSpec(
        "a", "humanoid", "standing", None, [], "center", 324.0,
        {"left": 160.0, "center": 324.0, "right": 500.0}, False, [], [], [], body.layers.breath.period_s,
    )
    geom = motion.PuppetGeom.from_puppet(puppet)
    frames = motion.plan_char(spec_, body, rcfg, geom, ground, float(CANVAS[0]))
    # (review round 2, item 6: removed `assert len(frames) >= rcfg.fps * body.layers.breath.period_s * 0.9` —
    # a tautology, because `spec_.vlen` above IS `body.layers.breath.period_s`, so `len(frames) ==
    # ceil(vlen * rcfg.fps)` always holds whether `plan_char` is right or wrong; the invariant that really needs
    # checking is `worst` below, compared against the REAL IMAGE.)

    diffs = []
    for f in frames:
        box = puppet_render.sequence_box(puppet, [f], CANVAS)
        img = np.asarray(puppet_render.render_frame(puppet, f, {}, box))
        ys, _ = np.nonzero(img[..., 3])
        bottom_canvas = box[1] + int(ys.max()) + 1  # real line-art bottom, canvas px
        diffs.append(bottom_canvas - f.contact_y)
    worst = max(abs(d) for d in diffs)
    assert worst < 1.0, f"line-art bottom drifts up to {worst:.3f} px from contact_y over the breathing cycle"


def test_render_scene_wires_shadow_and_respects_enabled_flag(tmp_path):
    """B2: `render_scene` wires `motion.scene_specs`/PuppetCache/plan_char/render_char — before this fix no
    integration test called it DIRECTLY (`grep -rn "render_scene" tests/` only matched test_render_e2e.py, which
    skips entirely on machines without ffmpeg and asserts nothing about shadow/idle/foot pinning anyway). A
    reviewer once changed `shadow=rcfg.shadow` to `shadow=None` and all 464 other tests stayed green — this test
    plugs exactly that hole by calling `render_scene` directly with a minimal rig/mouth/ground/cache (no ffmpeg
    needed since `render_frame` is pure PIL).

    A3: `ShadowCfg.enabled=False` must make `render_scene` pass `shadow=None` down to `render_char` — the final
    frame has no shadow-coloured pixel at all even though the base `rig.yaml` enables shadows.

    Mutation test: change `shadow=rcfg.shadow if rcfg.shadow.enabled else None` (production) to
    plain `shadow=None` → the `with_shadow` side goes RED (no shadow pixels despite enabled=True)."""
    from storyforge.animate.ground import Ground
    from storyforge.animate.motion import CharSpec
    from storyforge.core.config import load_animate, load_style
    from storyforge.ingest.script_parser import SceneChar
    from storyforge.produce.gems_assets import MouthSet, RigAsset

    st = load_style().for_format("vertical")
    g = st.gems("gems-cutout")
    pal = g.palette("warm-ochre")
    acfg = load_animate()
    rcfg = load_rig()

    raw = png_bytes_to_file(
        FakeGemsGen(pal, g.key_color).generate(GenRequest("m", rig_prompt("x", "humanoid", g, pal), (), "1:1", "1K")),
        tmp_path / "rig.raw.png",
    )
    with Image.open(raw) as im:
        keying.key_color(im, g.keying).save(tmp_path / "rig.png")
    (mx, my), mw = STUB_MOUTH["humanoid"]
    kps = {k: tuple(v) for k, v in STUB_KEYPOINTS["humanoid"].items()}
    rig_asset = RigAsset("a", "humanoid", raw, tmp_path / "rig.png", tmp_path / "rig.json", kps, (mx, my), mw, "abc", 1, 0)

    mdir = tmp_path / "mouths"
    mdir.mkdir()
    cells = {}
    for k in "ABCDEF":
        Image.new("RGBA", (8, 4), (0, 0, 0, 0)).save(mdir / f"mouth_{k}.png")
        cells[k] = mdir / f"mouth_{k}.png"
    mset = MouthSet("a", mdir / "raw.png", cells, 1, 0)

    ground = Ground.default()
    ch = SceneChar(id="a", pose="standing", pos="center", depth="near")

    class FakeScene:
        chars: ClassVar[list[SceneChar]] = [ch]
        camera: ClassVar[str | None] = None

    output = tuple(st.render.output)
    x_rest = layout.column_x("center", "vertical", output, acfg)
    columns = {p: layout.column_x(p, "vertical", output, acfg) for p in ("left", "center", "right")}
    spec = CharSpec("a", "humanoid", "standing", None, [], "center", x_rest, columns, False, [], [], [], 1.0)

    def render(rcfg_: RigConfig) -> np.ndarray:
        rigs, mouths_ = {"a": rig_asset}, {"a": mset}
        cache = puppet_render.PuppetCache(rigs, rcfg_)
        out_dir = tmp_path / f"seq-{rcfg_.shadow.enabled}"
        out = puppet_render.render_scene(
            0, FakeScene(), None, None, None, [], [], None, rigs, mouths_, ground, st, acfg, rcfg_,
            cache, out_dir, [spec], (10, 200, 30),
        )
        info = out["a"]
        with Image.open(out_dir / "a" / f"{info.frames:04d}.png") as im:
            return np.asarray(im.convert("RGBA"))

    def has_shadow_color(arr: np.ndarray) -> bool:
        diff = np.abs(arr[..., :3].astype(int) - np.array([10, 200, 30])).sum(axis=-1)
        return bool(((diff < 10) & (arr[..., 3] > 0)).any())

    assert has_shadow_color(render(rcfg))
    off_rcfg = rcfg.model_copy(update={"shadow": rcfg.shadow.model_copy(update={"enabled": False})})
    assert not has_shadow_color(render(off_rcfg))


def test_load_mouths_crops_cells_to_ink(puppet, tmp_path):
    """The mouth sprite scales by INK (alpha bbox), not by the whole 2×3 grid cell: a cell with a wide transparent
    margin and a pre-cropped cell must give the same red pixel count on the frame (mouth_width_rig applies to the
    ink width)."""
    from storyforge.produce.gems_assets import MouthSet

    def mset(d, pad):
        d.mkdir(parents=True, exist_ok=True)
        cells = {}
        for k in "ABCDEF":
            m = Image.new("RGBA", (40 + 2 * pad, 20 + 2 * pad), (0, 0, 0, 0))
            m.paste((255, 0, 0, 255), (pad + 4, pad + 4, pad + 36, pad + 16))
            m.save(d / f"mouth_{k}.png")
            cells[k] = d / f"mouth_{k}.png"
        return MouthSet("x", d / "raw.png", cells, 1, 0)

    padded = puppet_render.load_mouths(mset(tmp_path / "pad", 30), flip=False)
    tight = puppet_render.load_mouths(mset(tmp_path / "tight", 0), flip=False)
    assert padded["A"].size == (32, 12) == tight["A"].size  # = ink bbox, not the cell size
    assert puppet_render.load_mouths(mset(tmp_path / "flip", 5), flip=True)["A"].size == (32, 12)
    box = puppet_render.sequence_box(puppet, [frame()], CANVAS)
    a = red_px(puppet_render.render_frame(puppet, frame(viseme="C"), padded, box))
    b = red_px(puppet_render.render_frame(puppet, frame(viseme="C"), tight, box))
    assert len(a) == len(b) > 50 and np.allclose(a.mean(axis=0), b.mean(axis=0), atol=0.5)
