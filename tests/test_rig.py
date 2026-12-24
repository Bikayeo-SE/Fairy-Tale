"""animate/rig.py: partition with no orphans, joint padding, flip, FK."""

import math

import numpy as np
import pytest
from PIL import Image

from storyforge.animate import keying, rig
from storyforge.core.config import load_rig, load_style
from storyforge.produce.gems_assets import rig_prompt
from storyforge.produce.imagegen import GenRequest, png_bytes_to_file
from storyforge.produce.stubs import STUB_KEYPOINTS, STUB_MOUTH, FakeGemsGen

BODIES = ["humanoid", "humanoid_robe", "quadruped", "bird"]


@pytest.fixture(scope="module")
def rigs(tmp_path_factory):
    st = load_style()
    g = st.gems("gems-cutout")
    pal = g.palette("warm-ochre")
    gen = FakeGemsGen(pal, g.key_color)
    out = {}
    d = tmp_path_factory.mktemp("rigs")
    for body in BODIES:
        raw = png_bytes_to_file(gen.generate(GenRequest("m", rig_prompt("x", body, g, pal), (), "1:1", "1K")), d / f"{body}.raw.png")
        with Image.open(raw) as im:
            keying.key_color(im, g.keying).save(d / f"{body}.png")
        (mx, my), mw = STUB_MOUTH[body]
        meta = {"keypoints": {k: list(v) for k, v in STUB_KEYPOINTS[body].items()}, "mouth_center": [mx, my], "mouth_width": mw}
        out[body] = (d / f"{body}.png", meta)
    return out


@pytest.mark.parametrize("body", BODIES)
def test_partition_covers_alpha_without_orphans(rigs, body):
    png, meta = rigs[body]
    cfg = load_rig().bodies[body]
    with Image.open(png) as im:
        alpha = np.asarray(im.convert("RGBA"))[..., 3]
    bones = rig.bones_from(cfg, {k: tuple(v) for k, v in meta["keypoints"].items()}, (alpha.shape[1], alpha.shape[0]))
    masks = rig.partition(alpha, bones)
    solid = alpha > 127
    union = np.zeros_like(solid)
    for m in masks.values():
        assert not (union & m).any()  # disjoint
        union |= m
    assert (union == solid).all()  # covers the alpha exactly, no orphans
    assert all(m.any() for m in masks.values())  # every bone has pixels


def test_dilated_parts_overlap_at_joints(rigs):
    png, meta = rigs["humanoid"]
    p = rig.build_puppet(png, meta, "humanoid", load_rig().bodies["humanoid"], 6, False)
    assert set(p.parts) == set(load_rig().bodies["humanoid"].bones)
    # forearm and upper arm share the elbow joint: after padding, the two crops must overlap around the forearm's pivot
    fa, ua = p.parts["forearm_near"], p.parts["upper_arm_near"]
    ex, ey = fa.pivot
    assert ua.origin[0] <= ex <= ua.origin[0] + ua.image.width and fa.origin[0] <= ex <= fa.origin[0] + fa.image.width
    a_fa = np.asarray(fa.image)[..., 3]
    assert a_fa[int(ey) - fa.origin[1], int(ex) - fa.origin[0]] > 0
    assert p.height_rig > 0 and p.feet_dy_rig > 0 and p.mouth_width_rig > 0


def test_flip_mirrors_keypoints_and_mouth(rigs):
    png, meta = rigs["humanoid"]
    cfg = load_rig().bodies["humanoid"]
    a = rig.build_puppet(png, meta, "humanoid", cfg, 6, False)
    b = rig.build_puppet(png, meta, "humanoid", cfg, 6, True)
    w = a.size[0]
    assert b.flipped and b.parts["forearm_near"].pivot[0] == pytest.approx(w - a.parts["forearm_near"].pivot[0])
    assert b.mouth_center[0] == pytest.approx(w - a.mouth_center[0]) and b.mouth_center[1] == a.mouth_center[1]
    # linework extends left/right of the root pivot: flipping swaps them; the sum = alpha bbox width
    assert (b.ext_left_rig, b.ext_right_rig) == pytest.approx((a.ext_right_rig, a.ext_left_rig))
    alpha = np.asarray(Image.open(png).convert("RGBA"))[..., 3] > 127
    xs = np.nonzero(alpha.any(axis=0))[0]
    assert a.ext_left_rig + a.ext_right_rig == pytest.approx(xs.max() + 1 - xs.min())


def test_humanoid_robe_puppet_has_a_skirt_and_no_leg_bones(rigs):
    """Long dress: one `skirt` piece + two feet, no `thigh_*`/`shin_*` (D-040)."""
    png, meta = rigs["humanoid_robe"]
    cfg = load_rig().bodies["humanoid_robe"]
    p = rig.build_puppet(png, meta, "humanoid_robe", cfg, 6, False)
    assert set(p.parts) == set(cfg.bones) and not any(n.startswith(("thigh", "shin")) for n in p.parts)
    assert p.parts["skirt"].parent == "torso" and p.parts["foot_near"].parent == "skirt"
    assert p.height_rig > 0 and p.feet_dy_rig > 0
    # rotating `skirt` moves the feet along (children of skirt)
    T = rig.fk(p, {"skirt": 20})
    fx, fy = p.parts["foot_near"].pivot
    assert rig.apply(T["foot_near"], fx, fy) != pytest.approx((fx, fy))


def test_quadruped_pivot_is_off_centre(rigs):
    """Wolf: root pivot = shoulder (0.66 W) → lopsided linework: ext_left ≫ ext_right on the source rig (facing right, head on the right)."""
    png, meta = rigs["quadruped"]
    p = rig.build_puppet(png, meta, "quadruped", load_rig().bodies["quadruped"], 6, False)
    assert p.ext_left_rig > 1.5 * p.ext_right_rig


def test_fk_rotates_child_about_parent_joint(rigs):
    png, meta = rigs["humanoid"]
    cfg = load_rig().bodies["humanoid"]
    p = rig.build_puppet(png, meta, "humanoid", cfg, 6, False)
    T0 = rig.fk(p, {})
    for M in T0.values():
        assert np.allclose(M, np.eye(3))
    # rotate the arm 90°: the wrist (the forearm's `to` end) swings around the shoulder; the elbow stays at its position rotated 90° around the shoulder
    T = rig.fk(p, {"upper_arm_near": 90})
    sx, sy = p.parts["upper_arm_near"].pivot
    ex, ey = p.parts["forearm_near"].pivot
    got = rig.apply(T["forearm_near"], ex, ey)
    exp = (sx - (ey - sy), sy + (ex - sx))  # rotate +90° clockwise, y down
    assert got == pytest.approx(exp, abs=1e-6)
    # flipped puppet: same angle → rotates the opposite way
    q = rig.build_puppet(png, meta, "humanoid", cfg, 6, True)
    Tq = rig.fk(q, {"upper_arm_near": 90})
    sx, sy = q.parts["upper_arm_near"].pivot
    ex, ey = q.parts["forearm_near"].pivot
    assert rig.apply(Tq["forearm_near"], ex, ey) == pytest.approx((sx + (ey - sy), sy - (ex - sx)), abs=1e-6)


def test_puppet_tips_are_bone_endpoints(rigs):
    """`Puppet.tips` must be each bone's `to` point (rig px) — `PuppetGeom.from_puppet` feeds it straight
    into `motion.plan_char` for FK stance-foot pinning; confusing it with the pivot (`from`) would pin at the joint instead of the limb tip."""
    png, meta = rigs["humanoid"]
    cfg = load_rig().bodies["humanoid"]
    p = rig.build_puppet(png, meta, "humanoid", cfg, 6, False)
    bones = rig.bones_from(cfg, {k: tuple(v) for k, v in meta["keypoints"].items()}, p.size)
    assert set(p.tips) == set(bones)
    for n, b in bones.items():
        assert p.tips[n] == pytest.approx(b.b)


def test_puppetgeom_from_puppet_copies_fk_fields(rigs):
    """`PuppetGeom.from_puppet` is the only bridge between `Puppet` (with PIL images) and the pure FK of
    `motion.plan_char` — getting one field wrong (root/flipped/parents/pivots/tips) pins the foot in the wrong place with
    no clear error (the bone names are still valid, only the geometry is wrong)."""
    from storyforge.animate import motion

    png, meta = rigs["humanoid"]
    cfg = load_rig().bodies["humanoid"]
    p = rig.build_puppet(png, meta, "humanoid", cfg, 6, False)
    geom = motion.PuppetGeom.from_puppet(p)
    assert geom.root == p.root and geom.flipped == p.flipped
    assert (geom.height_rig, geom.feet_dy_rig) == (p.height_rig, p.feet_dy_rig)
    assert (geom.ext_left_rig, geom.ext_right_rig) == (p.ext_left_rig, p.ext_right_rig)
    assert geom.parents == {n: part.parent for n, part in p.parts.items()}
    assert geom.pivots == {n: part.pivot for n, part in p.parts.items()}
    assert geom.tips == p.tips
    # A1/review round 2 item 5: omitting this field (default frozenset() in PuppetGeom) lets torso_sy
    # (breathing) propagate down to the legs again — all 476 other tests stay green because no test compares the RESULT
    # with a reference INDEPENDENT of the geom itself (see test_walking_foot_pinning_holds_with_real_puppet_geom, test_puppet_render.py).
    assert geom.no_scale_bones == p.no_scale_bones and geom.no_scale_bones


def test_torso_sy_bobs_head_and_arms_but_not_legs(rigs):
    """A1: `torso_sy` (breathing) must still bob the head/hands as before (children inherit the normal root scale —
    must NOT be "over-fixed" into switching breathing off altogether), but must NOT propagate down the bone chain holding
    `foot_bones` (`thigh.from == hip == torso.from`, so without separating them, scale_about(root)
    stretches/shortens the thighs too, pushing the feet off the ground in time with the breath — really measured ±5.7→+4.3 px around
    contact_y while standing still, see test_puppet_render.py::test_standing_character_bottom_edge_...).

    Use EXACTLY the config's breathing amplitude (`layers.breath.scale_y`) rather than an invented constant, so that the
    "switch breathing off entirely" mutation test (set `scale_y: 0` in rig.yaml) naturally turns the first half RED without editing the test.

    Mutation tests: (1) let torso_sy propagate to the legs again (remove the no_scale_bones separation in
    `fk_matrices`) → the leg half goes RED; (2) `layers.breath.scale_y: 0` (no breathing at all) → the first half goes RED. Both have
    been checked by hand, see final-fix-report.md."""
    png, meta = rigs["humanoid"]
    cfg = load_rig().bodies["humanoid"]
    p = rig.build_puppet(png, meta, "humanoid", cfg, 6, False)
    torso_sy_peak = 1.0 + cfg.layers.breath.scale_y  # the real breathing amplitude at peak inhale (s=1)

    m1 = rig.fk(p, {}, torso_sy=1.0)
    m2 = rig.fk(p, {}, torso_sy=torso_sy_peak)

    hx, hy = p.tips[cfg.head_bone]
    y1 = rig.apply(m1[cfg.head_bone], hx, hy)[1]
    y2 = rig.apply(m2[cfg.head_bone], hx, hy)[1]
    assert abs(y2 - y1) > 0.5, "the head must still bob with the breath (a child inherits the normal root scale)"

    # The name/docstring says "head AND HANDS" but the body used to assert only the head (review round 2, item 6) — hands are also
    # children inheriting the root scale (not in no_scale_bones) so they must still bob (really measured ≈ 2.00 px
    # at peak breath, using `layers.idle.arm_bones` — the list of arm bones already in config, not invented).
    for arm in cfg.layers.idle.arm_bones:
        ax, ay = p.tips[arm]
        ya1 = rig.apply(m1[arm], ax, ay)[1]
        ya2 = rig.apply(m2[arm], ax, ay)[1]
        assert abs(ya2 - ya1) > 0.5, f"{arm}: the hand must still bob with the breath (a child inherits the normal root scale)"

    for foot in cfg.foot_bones:
        fx, fy = p.tips[foot]
        yf1 = rig.apply(m1[foot], fx, fy)[1]
        yf2 = rig.apply(m2[foot], fx, fy)[1]
        assert abs(yf2 - yf1) < 1e-6, f"{foot}: torso_sy (breathing) must not propagate down to the feet (A1)"


def test_fk_matrices_are_pure_and_need_no_puppet():
    """FK runs on plain dicts (parents/pivots) so motion can use it without bringing in a whole Puppet
    with PIL images. Rotating a child 90° about its pivot leaves the parent still."""
    from storyforge.animate import rig as rig_mod

    parents = {"torso": None, "arm": "torso"}
    pivots = {"torso": (0.0, 0.0), "arm": (10.0, 0.0)}
    m = rig_mod.fk_matrices(parents, pivots, {"arm": 90.0}, flipped=False, root="torso")
    assert rig_mod.apply(m["arm"], 20.0, 0.0) == (pytest.approx(10.0), pytest.approx(10.0))
    assert rig_mod.apply(m["torso"], 5.0, 5.0) == (pytest.approx(5.0), pytest.approx(5.0))
    mf = rig_mod.fk_matrices(parents, pivots, {"arm": 90.0}, flipped=True, root="torso")
    assert rig_mod.apply(mf["arm"], 20.0, 0.0) == (pytest.approx(10.0), pytest.approx(-10.0))


def test_matrix_helpers():
    M = rig.rotate_about(10, 10, 90)
    assert rig.apply(M, 10, 10) == pytest.approx((10, 10))
    assert rig.apply(M, 20, 10) == pytest.approx((10, 20), abs=1e-9)
    S = rig.scale_about(0, 100, 1, 2)
    assert rig.apply(S, 5, 50) == pytest.approx((5, 0))
    assert math.isclose(np.linalg.det(rig.translate(3, 4)), 1)
