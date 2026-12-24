"""stage.yaml: loads, unknown keys forbidden, columns and depth measured in metres."""

import pytest

from storyforge.core.config import ConfigError, load_stage


def test_load_stage_reads_defaults():
    cfg = load_stage()
    assert cfg.engine in ("CYCLES", "BLENDER_EEVEE_NEXT")
    assert cfg.focal_mm > 0 and cfg.sensor_mm > 0
    assert cfg.camera_height_m > 0
    assert set(cfg.columns) == {"left", "center", "right"}
    assert set(cfg.depth_m) == {"near", "mid", "far"}
    # the left column must be left of the right column; near is closer to the camera than far
    assert cfg.columns["left"] < cfg.columns["center"] < cfg.columns["right"]
    assert cfg.depth_m["near"] < cfg.depth_m["mid"] < cfg.depth_m["far"]


def test_unknown_key_is_rejected(tmp_path):
    p = tmp_path / "stage.yaml"
    p.write_text("version: 1\nengine: CYCLES\nkhoa_la: 1\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_stage(p)


def test_invalid_engine_is_rejected(tmp_path):
    p = tmp_path / "stage.yaml"
    p.write_text("version: 1\nengine: WORKBENCH\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_stage(p)
