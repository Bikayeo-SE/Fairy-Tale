"""measure: check the measurements against the §6.4 acceptance thresholds — pure Python, no Blender needed."""

from storyforge.stage import measure


def _ok():
    return {"co-be": {"foot_slide_px": 1.1, "stride_ratio": 0.42, "wrist_std_ratio": 0.06, "walk_track_ratio": 0.2}}


def test_all_passing_gives_no_violations():
    assert measure.check_thresholds(_ok()) == []


def test_foot_slide_over_threshold_is_caught():
    d = _ok()
    d["co-be"]["foot_slide_px"] = 2.1
    viol = measure.check_thresholds(d)
    assert len(viol) == 1 and "foot_slide_px" in viol[0] and "co-be" in viol[0]


def test_too_short_stride_is_caught():
    d = _ok()
    d["co-be"]["stride_ratio"] = 0.20
    assert any("stride_ratio" in v for v in measure.check_thresholds(d))


def test_motionless_arm_is_caught():
    d = _ok()
    d["co-be"]["wrist_std_ratio"] = 0.01
    assert any("wrist_std_ratio" in v for v in measure.check_thresholds(d))


def test_missing_metric_is_caught_not_silently_passed():
    """A missing key means a broken measuring tool, not a 'pass'. The lesson of silent skips."""
    viol = measure.check_thresholds({"co-be": {"foot_slide_px": 1.0}})
    assert any("is missing" in v for v in viol)


def test_no_characters_at_all_is_also_a_violation():
    assert measure.check_thresholds({}) == ["no character could be measured — broken measuring tool or empty scene"]


def test_value_exactly_at_threshold_passes():
    """stride_ratio/wrist_std_ratio use >=, foot_slide_px uses <  — check the exact boundary, no one-sided drift."""
    d = _ok()
    d["co-be"]["stride_ratio"] = 0.35
    d["co-be"]["wrist_std_ratio"] = 0.04
    assert measure.check_thresholds(d) == []


def test_foot_slide_equal_to_threshold_is_a_violation():
    d = _ok()
    d["co-be"]["foot_slide_px"] = 2.0
    assert any("foot_slide_px" in v for v in measure.check_thresholds(d))


def test_many_characters_collect_all_violations_sorted_by_name():
    d = {
        "co-be": {"foot_slide_px": 1.0, "stride_ratio": 0.1, "wrist_std_ratio": 0.06, "walk_track_ratio": 0.2},
        "ba": {"foot_slide_px": 1.0, "stride_ratio": 0.42, "wrist_std_ratio": 0.06, "walk_track_ratio": 0.2},
    }
    viol = measure.check_thresholds(d)
    assert len(viol) == 1
    assert viol[0].startswith("co-be:")


def test_nan_is_caught_not_silently_passed():
    """NaN compares False against every threshold — it must be detected as a violation and cannot be let through."""
    import json
    d = _ok()
    # json.loads("NaN") automatically returns float('nan')
    d["co-be"]["foot_slide_px"] = float('nan')
    viol = measure.check_thresholds(d)
    assert any("foot_slide_px" in v and "not a finite number" in v for v in viol)


def test_inf_is_caught_not_silently_passed():
    """Inf also compares False against finite thresholds — it must be detected as a violation."""
    d = _ok()
    d["co-be"]["stride_ratio"] = float('inf')
    viol = measure.check_thresholds(d)
    assert any("stride_ratio" in v and "not a finite number" in v for v in viol)


def test_negative_infinity_is_caught():
    """Negative infinity is non-finite too."""
    d = _ok()
    d["co-be"]["wrist_std_ratio"] = float('-inf')
    viol = measure.check_thresholds(d)
    assert any("wrist_std_ratio" in v and "not a finite number" in v for v in viol)


def test_non_numeric_value_is_caught():
    """A value that cannot be converted to float is a broken-measuring-tool violation."""
    d = _ok()
    d["co-be"]["foot_slide_px"] = "not a number"
    viol = measure.check_thresholds(d)
    assert any("foot_slide_px" in v and "is not a number" in v for v in viol)


def test_wrist_threshold_separates_cases_with_and_without_gestures():
    """The `wrist_std_ratio` threshold must split the measured calibration table CORRECTLY, not be shifted at will.

    Measured 2026-09-27 on all three scenes of `examples/stage3d-placeholder.json` after fixing the measurement (local
    frame + both wrists) — see `measure.WRIST_CALIB`. The old threshold 0.04 was set when the measurement still subtracted
    the wrist–root vector in the WORLD frame, so it inflated everything: a character STANDING MOTIONLESS with no gesture
    at all still read 0.0717 thanks to the torso rotation. That number was never calibrated on anything real.

    This test locks BOTH sides: the no-gesture cases must FAIL, the gesture cases must PASS. Lowering the threshold to suit
    one side turns the other red.
    """
    no_gesture_cases = ("scene1_co-be_motionless", "scene2_co-be_gestures_removed")
    for item_name, values_list in measure.WRIST_CALIB.items():
        d = _ok()
        d["co-be"]["wrist_std_ratio"] = values_list
        viol = [v for v in measure.check_thresholds(d) if "wrist_std_ratio" in v]
        if item_name in no_gesture_cases:
            assert viol, f"{item_name} = {values_list} has NO gesture yet still passes the threshold"
        else:
            assert not viol, f"{item_name} = {values_list} HAS a gesture yet fails the threshold"


def test_wrist_threshold_lies_between_the_two_boundary_cases():
    """The threshold must have a safety margin on BOTH sides, not hug either case."""
    threshold = next(t for k, _, t, _ in measure.THRESHOLDS if k == "wrist_std_ratio")
    highest_without_gesture = measure.WRIST_CALIB["scene2_co-be_gestures_removed"]
    lowest_with_gesture = min(
        v for k, v in measure.WRIST_CALIB.items()
        if k not in ("scene1_co-be_motionless", "scene2_co-be_gestures_removed")
    )
    assert threshold > highest_without_gesture * 1.5
    assert threshold < lowest_with_gesture / 1.5


def test_walk_path_threshold_separates_real_walk_from_marching_in_place():
    """D-059: `walk_track_ratio` must split the calibration table CORRECTLY — real walking PASSES, marching in place FAILS.

    The faulty case is the REAL state rendered in D-057 (Kenney pendulum leg pinned: root stuck around x ≈ −0.25
    for 50 frames then jumping 0.27 m) — all three old metrics passed in that case.
    """
    for item_name, values_list in measure.WALK_TRACK_CALIB.items():
        d = _ok()
        d["co-be"]["walk_track_ratio"] = values_list
        viol = [v for v in measure.check_thresholds(d) if "walk_track_ratio" in v]
        if "marching_on_the_spot" in item_name:
            assert viol, f"{item_name} = {values_list} marches in place yet still passes"
        else:
            assert not viol, f"{item_name} = {values_list} really walks yet fails"


def test_walk_path_threshold_lies_between_the_two_boundary_cases():
    threshold = next(t for k, _, t, _ in measure.THRESHOLDS if k == "walk_track_ratio")
    best_found = max(v for k, v in measure.WALK_TRACK_CALIB.items() if "marching_on_the_spot" not in k)
    faulty = min(v for k, v in measure.WALK_TRACK_CALIB.items() if "marching_on_the_spot" in k)
    assert best_found * 2 < threshold < faulty / 2
