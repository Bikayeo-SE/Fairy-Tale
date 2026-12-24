"""Separate-object rig → armature plan (storyforge/stage/blender/object_rig.py) — runs outside Blender."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "storyforge" / "stage" / "blender"))
import object_rig

# The REAL object tree of animal-fox.glb (Kenney Cube Pets 2.0), measured 2026-09-29.
FOX = [
    ("animal-fox", None),
    ("root", "animal-fox"),
    ("body", "root"),
    ("tail", "body"),
    ("leg-back-left", "root"),
    ("leg-back-right", "root"),
    ("leg-front-left", "root"),
    ("leg-front-right", "root"),
]
LEGS = {"leg-front-right": "foot-front-right", "leg-front-left": "foot-front-left"}


def test_tree_under_root_becomes_bones_parent_before_child():
    bones, _ = object_rig.planned(FOX, "root", LEGS)
    item_name = [n for n, _ in bones]
    assert item_name[0] == "root" and dict(bones)["root"] is None
    assert dict(bones)["tail"] == "body"
    assert item_name.index("body") < item_name.index("tail")
    assert "animal-fox" not in item_name  # the outermost wrapper Empty does not become a bone


def test_generates_foot_bones_for_declared_legs():
    _, foot_sole = object_rig.planned(FOX, "root", LEGS)
    assert foot_sole == [("leg-front-left", "foot-front-left"), ("leg-front-right", "foot-front-right")]


def test_misnamed_declared_leg_raises():
    with pytest.raises(object_rig.ObjectRigError, match="not in the tree"):
        object_rig.planned(FOX, "root", {"leg-front-rigth": "foot-front-right"})


def test_missing_root_raises():
    with pytest.raises(object_rig.ObjectRigError, match="no root object"):
        object_rig.planned(FOX, "armature", {})


def test_foot_name_clashing_with_object_raises():
    with pytest.raises(object_rig.ObjectRigError, match="clash with"):
        object_rig.planned(FOX, "root", {"leg-front-right": "body"})
