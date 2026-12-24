"""Original names of glTF actions (storyforge/stage/blender/action_base_names.py): runs outside Blender."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "storyforge" / "stage" / "blender"))
import action_base_names


def test_second_gltf_character_finds_its_own_idle():
    """Real case of 2026-09-28, tier B scene 3: `ba`, imported first, took `idle`, so `co-be` got `idle.001`."""
    out = action_base_names.by_original_name(["idle.001", "walk.001", "emote-yes.001", "static.001"])
    assert out["idle"] == "idle.001"
    assert out["walk"] == "walk.001"
    assert out["emote-yes"] == "emote-yes.001"


def test_first_character_keeps_its_names():
    assert action_base_names.by_original_name(["idle", "walk"]) == {"idle": "idle", "walk": "walk"}


def test_file_already_holding_plain_and_suffixed_names_keeps_both():
    """`walk` and `walk.001` are two REAL clips in the file: they must not be merged."""
    assert action_base_names.by_original_name(["walk", "walk.001"]) == {"walk": "walk", "walk.001": "walk.001"}


def test_strips_exactly_three_digits_only():
    """`talk.v2` and `clip.12` are not Blender's de-duplication suffix."""
    out = action_base_names.by_original_name(["talk.v2", "clip.12", "a.1234"])
    assert out == {"talk.v2": "talk.v2", "clip.12": "clip.12", "a.1234": "a.1234"}


def test_two_suffixed_names_with_same_base_raise():
    with pytest.raises(action_base_names.ActionNameError, match="same base name"):
        action_base_names.by_original_name(["idle.001", "idle.002"])
