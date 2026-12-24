"""Mountain and dike backgrounds: scene 1 (c1 c2 c3) and scene 23 (c70 c71). One background, locked camera, c1 overlays c70 exactly.

The two-peaked mountain has NO geometry of its own: it is the sitting ogre (`mountain_pose`) painted as rock by `turn_to_rock`, so when it reveals itself nothing
needs swapping.
The ogre is near (26 units), the dike is far behind it at 47 units, so the farmer on the dike is tiny without having to shrink him.
"""

import math
import random

import bpy
import ogre
import solids
from mathutils import Vector as V
from solids import lin
from village import (
    MeshBatch,
    _cloud,
    build_once,
    distant_treeline,
    flat_color,
    grass_tufts,
    ground_slab,
    ground_spots,
    hills,
    palmyra,
    place_camera,
    scene_lights,
    sky_band,
)

DIKE_Y, DIKE_HEIGHT = 47.0, 1.2
MOUNTAIN_LIGHT, MOUNTAIN_DARK, MOUNTAIN_LINE = "#9A8AA8", "#7D6E8D", "#83739A"


# ───────────────────────── ogre as mountain
def mountain_pose():
    """The mountain's huddled sitting pose: head drawn in, shoulders sloping, arms against the flanks, eyes shut. Use: `ogre.draw(S, **mountain_pose(), x=…)`."""
    return ogre.posture("sitting") | {
        "heading": 0.0, "squash": .82, "bend": 16.0, "head_u": -.35, "head_f": -.2, "across": -4.0, "opening": 0.0, "ear": -1.0, "horn": 6.0, "smile": .2, "width": .5,
        "arm_left": {"palm_g": (.6, 4.7, .9), "heading_g": (.2, .1, -1), "style": "relaxed"}, "arm_right": {"palm_g": (.6, 4.7, .9), "heading_g": (.2, .1, -1), "style": "relaxed"},
        "leg_left": {"target_g": (-1.2, 2.7, 0.0), "angle": 0.0, "knee_g": (.5, .8, .6)}, "leg_right": {"target_g": (-1.2, 2.7, 0.0), "angle": 0.0, "knee_g": (.5, .8, .6)},
    }


def _mountain_node_group():
    """Copy of the light node group: left of the `boundary` line is two-tone rock, right of it is true color."""
    if "light mountain" in bpy.data.node_groups:
        return bpy.data.node_groups["light mountain"]
    g = solids._light_group().copy()
    g.name = "light mountain"
    n, l = g.nodes, g.links
    enter, out = next(x for x in n if x.type == "GROUP_INPUT"), next(x for x in n if x.type == "GROUP_OUTPUT")
    shot = out.inputs[0].links[0].from_socket
    stone, mix_node = _mix_node(n), _mix_node(n)
    stone.name = "stone"
    l.new(enter.outputs["bright"], _o(stone.inputs)[0])
    _light_boundary(n, l, _o(mix_node.inputs)[0])
    l.new(shot, _o(mix_node.inputs)[1])
    l.new(_o(stone.outputs)[0], _o(mix_node.inputs)[2])
    l.new(_o(mix_node.outputs)[0], out.inputs[0])
    return g


def _o(ds):
    return [x for x in ds if x.enabled]


def _mix_node(n):
    m = n.new("ShaderNodeMix")
    m.data_type = "RGBA"
    return m


def _light_boundary(n, l, goal):
    """1 left of the creeping light line (tilted slightly with the low sun), 0 on the right; output into socket `goal`."""
    p, t, a, b = n.new("ShaderNodeNewGeometry"), n.new("ShaderNodeSeparateXYZ"), n.new("ShaderNodeMath"), n.new("ShaderNodeMath")
    a.operation, a.inputs[1].default_value, a.inputs[2].default_value = "MULTIPLY_ADD", .3, 0
    b.operation, b.name = "LESS_THAN", "border"
    l.new(p.outputs["Position"], t.inputs[0])
    l.new(t.outputs["Z"], a.inputs[0])
    l.new(t.outputs["X"], a.inputs[2])
    l.new(a.outputs[0], b.inputs[0])
    l.new(b.outputs[0], goal)


def _mountain_ink():
    m = bpy.data.materials.get("ink mountain")
    if m is None:
        m = solids.ink().copy()
        m.name = "ink mountain"
        n, l = m.node_tree.nodes, m.node_tree.links
        e, t = next(x for x in n if x.type == "EMISSION"), _mix_node(n)
        _light_boundary(n, l, _o(t.inputs)[0])
        _o(t.inputs)[1].default_value, _o(t.inputs)[2].default_value = (*solids.INK_COLOR, 1), (*lin(MOUNTAIN_LINE), 1)
        l.new(_o(t.outputs)[0], e.inputs[0])
    return m


FACE_FEATURES = ("eye", "lid", "pupil", "bright", "brow", "nose", "mouth", "lip", "fang", "tongue", "blush", "porridge", "navel", "belly", "inner ear", "notch", "nail", "cheek", "leg bird", "button", "trim", "pocket", "back trousers", "finger", "ear", "hair", "mustache", "spike", "bowl", "scarf")


def _is_face_feature(item_name):
    """Facial features, nails, buttons: the things that make rock read as a person."""
    return any(x in item_name for x in FACE_FEATURES) or item_name[:5] in ("q tcm", "q pcm") or item_name[2:6] in ("t cm", "p cm")


def turn_to_rock(boundary=None, item_name=("q ", "farmer "), bright=MOUNTAIN_LIGHT, dark=MOUNTAIN_DARK, hidden_parts=()):
    """Paints every block whose name starts with `item_name` as rock. Call AFTER `ogre.draw`/`farmer.draw`, in EVERY frame of the shot (even once fully revealed).

    While a part is still rock, all facial features, nails and buttons are hidden: it looks like a mountain, not a statue of the ogre. `hidden_parts`: also hide
    these meshes.
    `boundary`: x position of the sunlight line; left of the line is still rock, right of it shows true color. None is all rock; `boundary=-99` is all true color."""
    r = 99.0 if boundary is None else boundary
    g, m = _mountain_node_group(), _mountain_ink()
    stone = _o(g.nodes["stone"].inputs)
    stone[1].default_value, stone[2].default_value = (*lin(dark), 1), (*lin(bright), 1)
    g.nodes["border"].inputs[1].default_value = m.node_tree.nodes["border"].inputs[1].default_value = r
    for k, v in (("bright", 0), ("dark", 0), ("overlay", 0), ("ink_overlay", 0)):  # still takes the shot's lighting like any object
        g.nodes[k].outputs[v].default_value = solids._light_group().nodes[k].outputs[v].default_value
    for t in list(solids._present):
        if not t.startswith(tuple(item_name)):
            continue
        if _is_face_feature(t) or t in hidden_parts:
            d = solids._ob[t].data.vertices
            c = sum((d[i].co for i in range(0, len(d), max(1, len(d) // 8))), V()) / len(range(0, len(d), max(1, len(d) // 8)))
            if c.x + .3 * c.z < r + 1.8 * ("nail" in t):  # nail at the toe tip: wait until the light has reached the whole toe, otherwise the nail floats
                solids._present.discard(t)
                continue
        for s in solids._ob[t].material_slots:
            if s.material == solids.ink():
                s.material = m
            elif s.material != m:
                if not s.material.name.startswith("mountain·"):
                    angle = s.material
                    s.material = bpy.data.materials.get("mountain·" + angle.name) or _copy_as_rock(angle)
                for x in s.material.node_tree.nodes:
                    if x.type == "GROUP":
                        x.node_tree = g


def _copy_as_rock(angle):
    m = angle.copy()
    m.name = "mountain·" + angle.name
    return m


# ───────────────────────── common background
def _mountain_background(k, clouds=True):
    r = random.Random(23)
    sky_band("sky low", 900, -40, 96, "#FBE3C1", 2600, 5)
    sky_band("sky close ground", 880, -40, 40, "#FDEBD0", 2600, 3)
    if clouds:
        _cloud(k, "cloud", [(.02, .22, .17, .035), (.55, .44, .15, .025), (.86, .52, .2, .03)], "#FCE9CF")
    # real rock mountains: round shoulders, paler with distance; the right side much lower so the title sign's sky is clear
    hills("mountain far", 620, [(-470, 95, 118), (-350, 80, 82), (-215, 85, 64), (-60, 95, 44), (90, 90, 34), (240, 110, 42), (420, 90, 60)], "#E9CBBE", shoulder=2.8)
    hills("mountain middle", 500, [(-372, 62, 96), (-290, 54, 60), (-128, 46, 42), (330, 70, 34)], "#D6B4B4", shoulder=2.9)
    hills("mountain near", 400, [(-262, 34, 56), (-210, 26, 30), (268, 36, 24), (316, 34, 36)], "#C09FAE", shoulder=2.9)
    distant_treeline("treeline far", 250, -300, 300, 9.5, "#B7AE8C", 8, 6, animatic=.45)
    for i, (x, y, c) in enumerate(((66, 236, 21), (74, 238, 25), (84, 234, 19), (-172, 240, 22))):
        palmyra(f"palmyra nut {i}", V((x, y, 0)), c, "#94887A", "#94997A", "#838A6D", (.04, 0, -.03, .05)[i], i, .7)
    ground_slab("paddy behind dike", -500, 500, 40, 400, "#CDBE90")
    # the dike: flat bright top for the figures, two grassy slopes
    X = [-120 + 5 * i for i in range(49)]
    o = lambda x: .12 * math.sin(x * .21) + .08 * math.sin(x * .53 + 1)
    MeshBatch().add_strip([(x, DIKE_Y - 7.5, -.02) for x in X], [(x, DIKE_Y - 2.4, DIKE_HEIGHT + .1 * o(x)) for x in X]).build("side dike", flat_color("#A7AE74"))
    MeshBatch().add_strip([(x, DIKE_Y - 7.6, .0) for x in X], [(x, DIKE_Y - 5.9 + 2 * o(x), .42) for x in X]).build("leg dike", flat_color("#8C9660"))
    MeshBatch().add_strip([(x, DIKE_Y - 2.4, DIKE_HEIGHT + .1 * o(x)) for x in X], [(x, DIKE_Y + 2.4, DIKE_HEIGHT + .02) for x in X]).build("face dike", flat_color("#E6D2A2"))
    grass_tufts("grass dike", [(V((r.uniform(-62, 62), DIKE_Y + 2.5, DIKE_HEIGHT - .1)), r.uniform(.5, 1.0)) for _ in range(44)], "#98A269", 4)
    grass_tufts("grass side", [(V((r.uniform(-62, 62), DIKE_Y - 4.6 + r.uniform(-1.5, 1), .55)), r.uniform(.5, .95)) for _ in range(40)], "#8C9660", 6)
    # ground in front of the dike and the near meadow
    ground_slab("ground", -200, 200, -40, DIKE_Y - 6, "#CBBE8C", 0)
    ground_spots("path ground", [(8, 27, 46, 4.2), (-30, 17, 26, 2.6)], "#D9CC9C", .03, 48, 5)
    ground_spots("mound grass", [(-6.5, 1.0, 13, 5.4), (15, 6, 9, 2.0)], "#A7AE74", .04, 48, 9)
    ground_spots("shade mountain", [(-9.5, .4, 11.5, 3.0)], "#A98F86", .06, 44, 2)


def _near_grass():
    r, ds, dt = random.Random(6), [], []
    for i in range(74):
        x = -17 + 34 * i / 73 + r.uniform(-.25, .25)
        ds.append((V((x, -3.5 - r.uniform(0, 1.3), -.15)), r.uniform(.75, 1.35) * (1.18 if abs(x + 4) < 6 else .9)))
    for i in range(40):
        dt.append((V((-17 + 34 * i / 39 + r.uniform(-.4, .4), -5.6, -.35)), r.uniform(.9, 1.5)))
    grass_tufts("grass near bright", ds, "#97A263", 5)
    grass_tufts("grass near", dt, "#7F8B52", 4)


def _mountain_shot(S, t, bounce=0.0):
    c = scene_lights(S, 1)
    k = place_camera(S, 4, 26, 20, .96)
    q = k.point_val(.36, .5, y=0).x

    def construct():
        _mountain_background(k)
        _near_grass()

    build_once("mountain", construct)
    for item_name, h in (("grass near bright", 1.0), ("grass near", .7)):  # the ground bounces: grass lifts with the rhythm of the knee bends
        solids._ob[item_name].location.z = bounce * h
    y = DIKE_Y - .6
    a, b = k.point_val(1.03, .5, y=y).x, k.point_val(-.03, .5, y=y).x
    return {"camera": k, "ogre": V((q, 0, 0)), "goat": lambda u: V((a + (b - a) * u, y, DIKE_HEIGHT)), "board": k.point_val(.79, .34, y=0), "scene": 1, "shade": c["shade"], "heading": {"ogre": 0, "farmer": -90}}


def background_c1(S, t):
    """Two-peaked mountain and the dike. Anchors: `ogre` where the ogre sits (draw `mountain_pose()` then `turn_to_rock()`), `goat(u)` a point on the dike top,
    u 0 right edge .. 1 left edge, `board` center of the title sign."""
    return _mountain_shot(S, t)


def background_c2(S, t):
    """Same frame as c1. Anchors as c1; the ogre stands up at `ogre`, the title sign drops to center `board` (more than 8% of the width from the horns)."""
    return _mountain_shot(S, t)


def background_c3(S, t, bounce=0.0):
    """Same frame as c1. `bounce`: how many units the near grass lifts in this frame (the ground bouncing with the knee bends, about .3). Anchors as c2."""
    return _mountain_shot(S, t, bounce)


def background_c70(S, t, bright=0.0):
    """Exactly c1, without the farmer on the dike and without the bird. `bright` 0 all rock .. 1 the sun has crept all the way left.
    Anchors: `ogre`, `boundary` to pass straight into `turn_to_rock(n["boundary"])`."""
    n = _mountain_shot(S, t)
    x = n["ogre"].x
    n["border"] = x + 13.5 - 24.0 * bright
    return n


def background_c71(S, t):
    """Closer on the ogre and the farmer on its shoulder, same sky and mountains. Anchors: `ogre` sitting spot, `bird_enter` upper right corner for the bird
    to fly in, `hat` the hat tip (center of the iris-out circle)."""

    scene_lights(S, 23)
    k = place_camera(S, 6, 34, 15.4, 1.175)
    q = k.point_val(.45, .5, y=0).x

    def construct():
        _mountain_background(k, False)
        _cloud(k, "cloud", [(-.02, .30, .2, .04), (.80, .52, .22, .035)], "#FCE9CF")

    build_once("c71", construct)
    return {"camera": k, "ogre": V((q, 0, 0)), "bird_enter": k.point_val(1.05, .08, y=-1), "hat": k.point_val(.63, .12, y=-1), "scene": 23, "heading": {"ogre": -8, "farmer": 0}}
