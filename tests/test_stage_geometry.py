"""geometry: camera derived from horizon_y, forward/back projection between image px and metres on the floor."""

import math

import pytest

from storyforge.animate.ground import Ground
from storyforge.core.config import load_stage
from storyforge.stage import geometry

CFG = load_stage()
OUTPUT = (1080, 1920)
# the floor takes the bottom 40 % of the frame, horizon at 45 %: exactly Ground.default()
G = Ground.default()


def test_horizon_cannot_be_unprojected():
    cam = geometry.solve_camera(G, OUTPUT, CFG)
    y_horizon = G.horizon_y * OUTPUT[1]
    assert geometry.unproject(cam, OUTPUT[0] / 2, y_horizon) is None
    assert geometry.unproject(cam, OUTPUT[0] / 2, y_horizon - 1.0) is None


def test_project_and_unproject_cancel_out():
    cam = geometry.solve_camera(G, OUTPUT, CFG)
    for x_px, y_px in [(540.0, 1800.0), (200.0, 1500.0), (900.0, 1300.0)]:
        pt = geometry.unproject(cam, x_px, y_px)
        assert pt is not None
        bx, by = geometry.project(cam, *pt)
        assert bx == pytest.approx(x_px, abs=1e-6)
        assert by == pytest.approx(y_px, abs=1e-6)


def test_higher_in_image_means_further_away():
    cam = geometry.solve_camera(G, OUTPUT, CFG)
    near = geometry.unproject(cam, 540.0, 1850.0)
    far = geometry.unproject(cam, 540.0, 1400.0)
    assert near is not None and far is not None
    assert far[1] > near[1]


def test_frame_centre_lies_on_x_zero():
    cam = geometry.solve_camera(G, OUTPUT, CFG)
    pt = geometry.unproject(cam, OUTPUT[0] / 2, 1850.0)
    assert pt is not None
    assert pt[0] == pytest.approx(0.0, abs=1e-9)


def test_person_standing_further_is_smaller_in_image():
    """Real perspective check: at the same 1.2 m height, standing further away covers fewer pixels."""
    cam = geometry.solve_camera(G, OUTPUT, CFG)
    def height_px(Y):
        footing = geometry.project(cam, 0.0, Y)
        head = geometry.project_point(cam, 0.0, Y, 1.2)
        return footing[1] - head[1]
    assert height_px(3.2) > height_px(6.8) > 0


def test_walkable_area_is_a_polygon_in_metres():
    cam = geometry.solve_camera(G, OUTPUT, CFG)
    poly = geometry.walkable_polygon(cam, G)
    assert len(poly) == 4
    # every vertex is in front of the camera
    assert all(Y > 0 for _, Y in poly)


def test_quad_touching_horizon_is_skipped_without_raising():
    """A floor with vertices exactly on the horizon → unproject returns None; the function must clamp, not crash."""
    g = Ground(0.45, [(0.0, 0.45), (1.0, 0.45), (1.0, 1.0), (0.0, 1.0)], [], False)
    cam = geometry.solve_camera(g, OUTPUT, CFG)
    poly = geometry.walkable_polygon(cam, g)
    assert len(poly) == 4
    assert all(math.isfinite(X) and math.isfinite(Y) for X, Y in poly)


def test_camera_pose_for_blender():
    cam = geometry.solve_camera(G, OUTPUT, CFG)
    loc, rot = geometry.camera_pose(cam)
    assert loc == (0.0, 0.0, CFG.camera_height_m)
    # rot_x = 90° minus the tilt: a level camera is pi/2, tilted down is less
    assert 0.0 < rot[0] < math.pi / 2
    assert rot[1] == 0.0 and rot[2] == 0.0


# ---------------------------------------------------------------- feet touching the floor (D-066)


def test_camera_height_puts_feet_on_image_row_without_changing_pitch():
    from storyforge.stage import geometry as G

    cam = G.StageCamera(focal_px=1440.0, cx=648.0, cy=1152.0, pitch_rad=0.45, height_m=1.55, output=(1296, 2304))
    for target_y in (1300.0, 1800.0, 2100.0):
        h, clamp = G.camera_height_for_foot(cam, 3.2, target_y)
        assert not clamp
        cam2 = G.StageCamera(cam.focal_px, cam.cx, cam.cy, cam.pitch_rad, h, cam.output)
        assert G.project(cam2, 0.0, 3.2)[1] == pytest.approx(target_y, abs=0.01)


def test_feet_lower_in_frame_need_a_higher_camera():
    from storyforge.stage import geometry as G

    cam = G.StageCamera(1440.0, 648.0, 1152.0, 0.45, 1.55, (1296, 2304))
    h1, _ = G.camera_height_for_foot(cam, 3.2, 1500.0)
    h2, _ = G.camera_height_for_foot(cam, 3.2, 2000.0)
    assert h2 > h1


def test_out_of_reach_target_is_clamped_and_reported():
    from storyforge.stage import geometry as G

    cam = G.StageCamera(1440.0, 648.0, 1152.0, 0.45, 1.55, (1296, 2304))
    h, clamp = G.camera_height_for_foot(cam, 3.2, -99999.0)
    assert clamp and h == G.CAMERA_HEIGHT_MIN_M
