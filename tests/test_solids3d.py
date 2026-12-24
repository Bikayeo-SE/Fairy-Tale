"""3D character bones (`toon/solids3d.py`): arms do not pierce the torso, feet do not slide, stored shapes can be reused."""

import math

import pytest

from storyforge.toon import solids3d
from storyforge.toon.page_frames import _embed_images
from storyforge.toon.solids3d import ShotFrame, foot_sole, hand_depth, region

BODY_PROFILE = ((-.35, 1.45, 1.0), (.7, 1.6, 1.12), (2.0, 1.86, .95), (3.2, 2.0, .78), (4.25, 1.25, .8))


@pytest.mark.parametrize("turn", [-52, 52, 20])
@pytest.mark.parametrize("out", [0.0, .5, .9])  # offset towards the side the face is turned to
def test_hand_in_front_of_belly_does_not_pierce_body(turn, out):
    x = math.copysign(out, turn)
    k = ShotFrame(turn, (0.0, 3.35), 0.0, 1.0)
    shoulder = k.P(.05, 1.92 if turn > 0 else -1.92, 3.55)
    y = hand_depth(k, shoulder, x, 4.8, 1.9, BODY_PROFILE, (k.P(1, 0, 4.75), 1.2), .42)
    f, s = x * k.F[0] + y * k.F[1], x * k.S[0] + y * k.S[1]
    assert math.hypot(f / (1.75 * 1.05 + .42), s / (1.75 + .42)) > .93
    assert y < 0  # towards the lens, not hidden behind the back


def test_foot_keeps_its_point_on_screen():
    k = ShotFrame(52, (0.0, 3.35), 0.0, 1.0)
    assert foot_sole(k, .92, .98)[0] == .92


def test_crop_region_follows_the_lens(monkeypatch):
    monkeypatch.setattr(solids3d, "CAMERA_VIEW", [0.0, -400.0, 1.0])
    assert region((0, 0), (-470, -1290, 470, 70)) is not None
    assert region((5000, 0), (-470, -1290, 470, 70)) is None


def test_identical_records_share_one_image(monkeypatch, tmp_path):
    monkeypatch.setattr(solids3d, "STORE_DIR", tmp_path)
    monkeypatch.setattr(solids3d, "PENDING_IMAGES", {})
    monkeypatch.setattr(solids3d, "CAMERA_VIEW", [0.0, -400.0, 1.0])
    box = (-200, -600, 200, 40)
    a, _ = solids3d.picture({"who": "b", "t": 1.00001}, (0, 0), box)
    b, _ = solids3d.picture({"who": "b", "t": 1.0}, (0, 0), box)
    assert a == b
    assert len(solids3d.PENDING_IMAGES) == 1
    _, arm = solids3d.picture({"who": "b", "t": 1.0}, (0, 0), box, separate=True)
    assert "-t.png" in arm


def test_missing_image_raises_instead_of_leaving_a_blank(tmp_path):
    with pytest.raises(FileNotFoundError):
        _embed_images(f'<image href="image3d:{tmp_path}/missing.png"/>')


def _fake_gpu(monkeypatch, tmp_path, broken):
    """Fake Blender: the correct image is a red square; `broken(key, attempt)` returns the wrong colour for the large copy."""
    from PIL import Image

    monkeypatch.setattr(solids3d, "STORE_DIR", tmp_path)
    monkeypatch.setattr(solids3d, "PENDING_IMAGES", {"a": {"separate": False}, "b": {"separate": True}})
    passes = []

    def fake_call(ds, _):
        passes.append([k for k, _ in ds])
        for k, g in ds:
            for d in ("", "-t") if g["separate"] else ("",):
                Image.new("RGBA", (40, 40), broken(k + d, len(passes)) or (178, 58, 44, 255)).save(tmp_path / f"{k}{d}.png")
                Image.new("RGBA", (8, 8), (178, 58, 44, 255)).save(tmp_path / f"{k}{d}-k.png")

    monkeypatch.setattr(solids3d, "_build_pass", fake_call)
    return passes


@pytest.mark.parametrize("swatch", [(0, 0, 0, 0), (0, 0, 0, 255), (178, 58, 44, 160)])
@pytest.mark.parametrize("item_name", ["a", "b-t"])
def test_image_miscoloured_by_gpu_is_rebuilt(monkeypatch, tmp_path, swatch, item_name):
    passes = _fake_gpu(monkeypatch, tmp_path, lambda k, n: swatch if k == item_name and n == 1 else None)
    assert solids3d.construct() == 2
    assert passes == [["a", "b"], [item_name[0]]]
    assert not list(tmp_path.glob("*-k.png"))


def test_persistent_failure_raises(monkeypatch, tmp_path):
    _fake_gpu(monkeypatch, tmp_path, lambda k, n: (0, 0, 0, 255) if k == "a" else None)
    with pytest.raises(RuntimeError, match="still unstable"):
        solids3d.construct()
    assert not (tmp_path / "a.png").exists()


def test_hand_does_not_flicker_between_front_and_back():
    k = ShotFrame(-52, (0.0, 3.13), 6.0, 1.0)
    shoulder, y = k.P(.05, -1.92, 3.55), None
    for i in range(60):
        fresh = hand_depth(k, shoulder, -1.23 - .06 * math.sin(i / 5), 4.6, 1.9, BODY_PROFILE, (k.P(1, 0, 4.75), 1.2), .42, y)
        assert y is None or abs(fresh - y) < .4
        y = fresh
    assert y < 0
