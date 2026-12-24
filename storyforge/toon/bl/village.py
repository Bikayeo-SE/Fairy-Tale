"""The film's village: the map as numbers, the sun compass, color sheets, reusable background blocks, and the background of each shot
(docs/12-WORKSHOP-3D.md).

VILLAGE coordinates: x from the house (east) to the mountain (west), y from the master-frame camera side outward, origin at the middle of the porch edge.
Each shot has its OWN coordinates (camera looking +y, people standing around the origin); class `Placement` moves and rotates the map into the shot, so
left/right and near/far agree across shots.
Fixed objects are built only once (`build_once`); background colors are absolute (`flat_color`), shot lighting (`solids.lamp`) tints only people and handheld props.
"""

import itertools
import math
import random

import bpy
import solids
from mathutils import Vector as V
from solids import build_mesh, cr, ellipsoid, flat_patch, lin, tube
from timing import smooth_step

# ───────────────────────── map (village coordinates, in UNITS)
PORCH_HEIGHT, PORCH_DEPTH = 1.0, 5.0
EAVE_HEIGHT, RIDGE_HEIGHT = 12.0, 17.0
HOUSE_WIDTH = 26.0
DOOR = {"a": -4.5, "width": 5.5, "height": 11.0}  # a: along the house front, standing OUTSIDE looking in, positive a is to the right
WINDOW = {"a": 5.0, "width": 5.0, "height": 4.5, "gourd": 6.0}
MIDDLE_POST = -1.4  # porch post between the door and the window
YARD = (0.0, 20.0)  # the old proposal of 8: the sitting ogre (about 10 deep) spilled out into the field
FIELD = {"center": (28.0, 0.0), "rx": 80.0, "ry": 47.0, "handback": 3.0, "bank": 7.0}
PALMYRAS = ((47.0, -49.0), (51.5, -50.5), (56.0, -53.0))  # the middle tree leans slightly
RIVERSIDE_MARKET = (128.0, 172.0)
STREAM = (182.0, 200.0)
BAMBOO_BRIDGE = (191.0, -4.0)
FOREST = (214.0, 330.0)
MANGO_TREE = (292.0, 6.0)
MANGO_BRANCH_HEIGHT = 16.5
MOUNTAIN = (352.0, 440.0)
CAVE = (372.0, 8.0)

# ───────────────────────── colors
LAMP_YELLOW = "#F6B04A"  # only where someone is thinking of another
BACKLIT_INDIGO, SILVER = "#1F2B4D", "#D9E3EA"  # only c65
OGRE_RED = "#B8482F"

MORNING, NOON, AFTERNOON, MOON_DIR, RAIN = (-.5, -.75, .55), (-.1, -.55, .9), (.42, -.85, .5), (.42, -.8, .55), (-.2, -.7, .75)
# each scene group: sky, sun direction, light tinting people, ground shadow color, and (shadow direction, shadow length per object height)
SCENE_LOOKS = {
    1: {"sky": "#F7D3A6", "sun": AFTERNOON, "dark": "#EBC9BE", "shade": "#A98F86", "lean": (-1, .15, .9)},
    2: {"sky": "#F5D79A", "sun": AFTERNOON, "dark": "#FFE9DA", "shade": "#A98F86", "lean": (-1, .12, .55)},
    4: {"sky": "#F7D2A0", "sun": AFTERNOON, "dark": "#FFE6D6", "shade": "#A5877E", "lean": (-1, .1, .5)},
    5: {"sky": "#CFE8DF", "sun": NOON, "dark": "#CFE3DC", "shade": "#B9AF93", "lean": (0, 0, 0)},
    6: {"sky": "#A9B8AE", "sun": RAIN, "bright": "#E4EBE4", "dark": "#B9C7BF", "shade": "", "lean": (0, 0, 0)},
    7: {"sky": "#3E5286", "sun": MOON_DIR, "bright": "#C9D2F0", "dark": "#8E9BC8", "overlay": "#26365A", "ink": .22, "shade": "#24315A", "lean": (-1, .1, .4)},
    8: {"sky": "#EAF1DC", "sun": MORNING, "dark": "#DDE0CF", "shade": "#9A8F78", "lean": (1, .1, .5)},
    9: {"sky": "#E6F1F1", "sun": MORNING, "dark": "#D3DEE2", "shade": "#B5AE9E", "lean": (1, .1, .45)},
    10: {"sky": "#E2EECB", "sun": MORNING, "dark": "#E6F0D8", "shade": "#7F9468", "lean": (1, .1, .25)},
    11: {"sky": "#D9EEF0", "sun": NOON, "dark": "#D5E4DC", "shade": "#8FA07A", "lean": (0, 0, 0)},
    12: {"sky": "#A99CBC", "sun": MORNING, "dark": "#BDB1CF", "shade": "#7C6F92", "lean": (1, .1, .5)},
    13: {"sky": "#FBF6E3", "sun": MORNING, "dark": "#E8DCB9", "shade": "#BFA048", "lean": (1, .1, .7)},
    14: {"sky": "#F3F3E2", "sun": MORNING, "dark": "#DBDFCB", "shade": "#8AA39A", "lean": (1, .1, .7)},
    15: {"sky": "#26365A", "sun": RAIN, "bright": "#A9B6DC", "dark": "#7886B4", "overlay": "#26365A", "ink": .3, "shade": "", "lean": (0, 0, 0)},
    16: {"sky": "#2F4272", "sun": (.45, -.75, .5), "bright": "#FFF0D6", "dark": "#D8C39A", "shade": "#B08E58", "lean": (0, 0, 0)},
    18: {"sky": "#5C70A3", "sun": MOON_DIR, "bright": "#C4CDEE", "dark": "#A3B0DC", "overlay": "#26365A", "ink": .2, "shade": "#25325A", "lean": (-1, .1, .35)},
    20: {"sky": "#7488B4", "sun": MOON_DIR, "bright": "#CCD6F2", "dark": "#8B9ACB", "overlay": "#26365A", "ink": .2, "shade": "#2B3963", "lean": (-1, .1, .4)},
    21: {"sky": "#EEF4DE", "sun": MORNING, "dark": "#E1E3CF", "shade": "#8F7B66", "lean": (1, .1, .6)},
    22: {"sky": "#E9F3F0", "sun": MORNING, "dark": "#D6E0DF", "shade": "#B5AE9E", "lean": (1, .1, .45)},
    23: {"sky": "#F7D3A6", "sun": AFTERNOON, "dark": "#EBC9BE", "shade": "#A98F86", "lean": (-1, .15, .9)},
}
SCENE_LOOKS |= {3: SCENE_LOOKS[2], 17: SCENE_LOOKS[15], 19: SCENE_LOOKS[18]}
SCENE_LOOKS["c54"] = SCENE_LOOKS[16]
SCENE_LOOKS["c65"] = SCENE_LOOKS[20] | {"bright": "#FFFFFF", "dark": "#FFFFFF", "overlay": BACKLIT_INDIGO, "ink": 1.0, "shade": "#8FA1C2", "lean": (0, -1, .5)}


# each place: far layer (two shades, no outline), middle layer, ground, accent
PLACES = {
    "mountain, dike": {"scene": (1, 23), "far": ("#DDBFB4", "#C6A6A9"), "middle": "#8D7F9C", "ground": "#BDB183", "label": "#A7AE74"},
    "field mustard evening": {"scene": (2, 3, 4), "far": ("#DDBFB4", "#C6A6A9"), "middle": "#7E9160", "ground": "#C8B092", "label": "#F0DDB2"},
    "stream shallow": {"scene": (5,), "far": ("#CFE8DF", "#B3D9CC"), "middle": "#8CC7BC", "ground": "#EFE5C6", "label": "#5FA79B"},
    "field rain": {"scene": (6,), "far": ("#98A99E", "#879A8E"), "middle": "#74897B", "ground": "#7D7A68", "label": "#A9A283"},
    "field night": {"scene": (7,), "far": ("#4A5E92", "#40537F"), "middle": "#34466F", "ground": "#2E3E66", "label": LAMP_YELLOW},
    "field pulled radish": {"scene": (8,), "far": ("#D5DFC2", "#BACBA3"), "middle": "#8DA86E", "ground": "#BFA282", "label": "#F2EFE2"},
    "landing market": {"scene": (9, 22), "far": ("#D2E3E2", "#B9D1D0"), "middle": "#C9BC9A", "ground": "#DDD6C2", "label": "#8FB7B0"},
    "forest cajuput day": {"scene": (10,), "far": ("#D3E5B8", "#BFD6A0"), "middle": "#F4F0DF", "ground": "#B4CB8C", "label": "#F1F1C4"},
    "field planted, bank dry": {"scene": (11,), "far": ("#C4DFD6", "#A9CDBE"), "middle": "#9FC58A", "ground": "#A9CFCB", "label": "#C9BC93"},
    "cave": {"scene": (12,), "far": ("#B8ACC9", "#A294B7"), "middle": "#8E7FA5", "ground": "#857799", "label": "#F3EFE6"},
    "field ripe": {"scene": (13,), "far": ("#EFE4B4", "#E3D08A"), "middle": "#E3C24F", "ground": "#D3B96A", "label": "#A9A25A"},
    "bridge bamboo": {"scene": (14,), "far": ("#D9E3CD", "#BFD1B9"), "middle": "#C9AB6E", "ground": "#93C4BC", "label": "#EFE5C6"},
    "forest night": {"scene": (15, 17), "far": ("#33456F", "#2C3C64"), "middle": "#4C5F8E", "ground": "#1F2D50", "label": LAMP_YELLOW},
    "kitchen": {"scene": (16, "c54"), "far": ("#D8BE8B", "#E8CD94"), "middle": "#A98A5C", "ground": "#4C5F55", "label": LAMP_YELLOW},
    "porch, yard night": {"scene": (18, 19), "far": ("#7285B2", "#51648F"), "middle": "#8E93A6", "ground": "#50638F", "label": LAMP_YELLOW},
    "yard moon": {"scene": (20, "c65"), "far": ("#8597BF", "#6B7EA9"), "middle": "#5E719F", "ground": SILVER, "label": "#FFFFFB"},
    "field spring early": {"scene": (21,), "far": ("#D8E4C8", "#C2D3B0"), "middle": "#95AF76", "ground": "#A98566", "label": "#8C6A4E"},
}


def scene_lights(S, scene):
    """Sky, sun and lights of one scene (scene number, or "c54", "c65"). Returns that scene's palette."""
    c = SCENE_LOOKS[scene]
    S.sky_color(c["sky"])
    S.sun(c["sun"])
    solids.set_lights(c.get("bright", "#FFFFFF"), c.get("dark", "#FFFFFF"), c.get("overlay", "#000000"), c.get("ink", 0.0))
    return c


def tint_for_scene(swatch, scene, dark=False):
    """Color `swatch` as seen under the lights of `scene`: for painting people who are OUTDOORS in a shot with indoor lighting
    (the ogre behind the window, c54)."""
    c = SCENE_LOOKS[scene]
    a, b, p, k = lin(swatch), lin(c.get("dark" if dark else "bright", "#FFFFFF")), lin(c.get("overlay", "#000000")), c.get("ink", 0.0)
    x = [(q * r) * (1 - k) + s * k for q, r, s in zip(a, b, p)]
    return "#" + "".join(f"{round(255 * (v * 12.92 if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055)):02X}" for v in x)


# ───────────────────────── tools
_static_objects, _color_cache = {}, {}


def build_once(key_id, fn, *a, **k):
    """Fixed object: built the first time, later frames only report it is still present (the mesh is not recomputed)."""
    if key_id in _static_objects:
        solids._present.update(_static_objects[key_id])
        return
    fore = set(solids._present)
    fn(*a, **k)
    _static_objects[key_id] = solids._present - fore


def flat_color(bright, dark=None, threshold=.22):
    """Absolute background color, unaffected by shot lighting; with `dark` it splits into two areas by sun direction."""
    if not dark:
        return solids.cel(bright, self_lit=True)
    if (bright, dark) in _color_cache:
        return _color_cache[bright, dark]
    m = _color_cache[bright, dark] = bpy.data.materials.new(bright + dark)
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()
    d, s, r, e, o = (n.new("ShaderNode" + x) for x in ("BsdfDiffuse", "ShaderToRGB", "ValToRGB", "Emission", "OutputMaterial"))
    r.color_ramp.interpolation = "CONSTANT"
    r.color_ramp.elements[0].color = (*lin(dark), 1)
    r.color_ramp.elements[1].position, r.color_ramp.elements[1].color = threshold, (*lin(bright), 1)
    l.new(d.outputs[0], s.inputs[0]); l.new(s.outputs[0], r.inputs[0]); l.new(r.outputs[0], e.inputs[0]); l.new(e.outputs[0], o.inputs[0])
    return m


class ShotFrame:
    """Projection of the camera as placed: asks where a point lands in the frame, and the reverse. Percentages from the left and from the TOP."""

    def __init__(self, S, o, gaze, angle):
        S.camera(o, gaze, angle)
        self.o, self.t, self.aspect = V(o), math.tan(math.radians(angle) / 2), S.width / S.height
        self.f = (V(gaze) - self.o).normalized()
        self.r = self.f.cross(V((0, 0, 1))).normalized()
        self.u = self.r.cross(self.f)

    def project_to_frame(self, p):
        d = V(p) - self.o
        s = d.dot(self.f) * self.t * 2
        return .5 + d.dot(self.r) / s / self.aspect, .5 - d.dot(self.u) / s

    def point_val(self, fx, fy, y=None, z=None):
        """The point on the plane y=… (upright) or z=… (flat) that appears at (fx, fy) in the frame."""
        d = self.f + self.r * ((fx - .5) * 2 * self.t * self.aspect) + self.u * ((.5 - fy) * 2 * self.t)
        return self.o + d * ((y - self.o.y) / d.y if y is not None else (z - self.o.z) / d.z)


def place_camera(S, height, far, frame_height, ground, x=0.0):
    """Camera height `height`, `far` units from the figure plane (y=0); frame `frame_height` units tall, the figures' feet at `ground` (0..1 from the top)."""
    zc = (ground - .5) * frame_height
    for _ in range(12):
        L = math.hypot(far, zc - height)
        k = ShotFrame(S, (x, -far, height), (x, 0, zc), 2 * math.degrees(math.atan(frame_height / 2 / L)))
        zc += (ground - k.project_to_frame((x, 0, 0))[1]) * frame_height
    return k


class Placement:
    """Brings a coordinate system (village, or house) into the shot: moves `angle` to 0, rotates `rotate` degrees counterclockwise, then places it at `goal`.
    `z(x, y)`: ground undulation."""

    def __init__(self, angle=(0, 0), rotate=0.0, goal=(0, 0), z=None):
        self.angle, self.rotate, self.goal, self.z = angle, rotate, goal, z
        self.c, self.s = math.cos(math.radians(rotate)), math.sin(math.radians(rotate))

    def __call__(self, x, y, z=0.0):
        x, y = x - self.angle[0], y - self.angle[1]
        x, y = x * self.c - y * self.s + self.goal[0], x * self.s + y * self.c + self.goal[1]
        return V((x, y, z + (self.z(x, y) if self.z else 0)))


def house_frame(lang):
    """The house frame: a along the front (standing outside looking in, positive is right), b INTO the house, porch edge at b=0.
    The front faces +x of the village."""
    o = lang(0, 0)
    return Placement((0, 0), lang.rotate + 90, (o.x, o.y))


class MeshBatch:
    """Merges many same-color blocks into one mesh (Blender spends more time per object than per vertex). Normals are turned outward automatically."""

    def __init__(self, T=None):
        self.d, self.m, self.T = [], [], T or (lambda x, y, z=0.0: V((x, y, z)))

    def add_loops(self, loop):
        """Closed block through rings of points with the same vertex count (coordinates of T)."""
        n, g = len(loop[0]), len(self.d)
        d = [self.T(*p) for v in loop for p in v]
        m = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(len(loop) - 1) for j in range(n)]
        m += [tuple(range(n))[::-1], tuple((len(loop) - 1) * n + j for j in range(n))]
        t = sum(d, V((0, 0, 0))) / len(d)
        volume = sum((d[q[0]] - t).dot((d[q[i]] - t).cross(d[q[i + 1]] - t)) for q in m for i in range(1, len(q) - 1))
        if volume < 0:
            m = [q[::-1] for q in m]
        self.d += d
        self.m += [tuple(g + k for k in q) for q in m]
        return self

    def add_box(self, a, b, c):
        """Box from the ranges a (x), b (y), c (z)."""
        return self.add_loops([[(x, b[0], c[0]), (x, b[1], c[0]), (x, b[1], c[1]), (x, b[0], c[1])] for x in a])

    def add_post(self, P, R, n=10, step_size=1, flatness=1.0):
        """Round trunk through the points P, radius R; `step_size` > 1 smooths it."""
        P = [V(p) for p in P]
        if step_size > 1:
            N = (len(P) - 1) * step_size
            P, R = [cr(P, i / N) for i in range(N + 1)], [cr(R, i / N) for i in range(N + 1)]
        loop = []
        for i, (p, r) in enumerate(zip(P, R)):
            t = (P[min(len(P) - 1, i + 1)] - P[max(0, i - 1)]).normalized()
            u = (V((1, 0, 0)) - t * t.x).normalized() if abs(t.x) < .9 else (V((0, 0, 1)) - t * t.z).normalized()
            w = t.cross(u)
            loop.append([tuple(p + u * r * math.cos(2 * math.pi * j / n) + w * r * flatness * math.sin(2 * math.pi * j / n)) for j in range(n)])
        return self.add_loops(loop)

    def add_panel(self, P):
        """A flat many-sided patch."""
        g = len(self.d)
        self.d += [self.T(*p) for p in P]
        self.m.append(tuple(range(g, g + len(P))))
        return self

    def add_strip(self, A, B):
        """Strip joining two paths with the same point count."""
        g, n = len(self.d), len(A)
        self.d += [self.T(*p) for p in A] + [self.T(*p) for p in B]
        self.m += [(g + i, g + i + 1, g + n + i + 1, g + n + i) for i in range(n - 1)]
        return self

    def build(self, item_name, swatch, outline=0.0, smooth=False):
        if self.m:
            build_mesh(item_name, self.d, self.m, swatch, outline, smooth)


def ellipse_points(x, z, rx, rz, y, n=28):
    return [(x + rx * math.cos(2 * math.pi * k / n), y, z + rz * math.sin(2 * math.pi * k / n)) for k in range(n)]


def cast_shadow(item_name, x, y, width, height, scene, z=.06):
    """Cast shadow of a person `width` wide, `height` tall standing at (x, y), matching the scene's sun direction. Works for moving objects."""
    c = SCENE_LOOKS[scene]
    if not c["shade"]:
        return
    dx, dy, k = c["lean"]
    h = V((dx, dy)) if dx or dy else V((1, 0))
    h.normalize()
    n, P = 40, []
    for i in range(n):  # capsule: a half circle at the feet, the other half stretched along the shadow direction
        a = 2 * math.pi * i / n
        p = max(0, math.cos(a))
        u, v = width * .5 * math.cos(a) + height * k * smooth_step(p * 2.2), width * .42 * math.sin(a) * (1 - .22 * p * (k > 0))
        P.append((x + h.x * u - h.y * v, y + h.y * u + h.x * v, z))
    flat_patch(item_name, P, flat_color(c["shade"]))


# ───────────────────────── sky, hills, mountains, distant trees (upright flat patches, camera looking +y)
def sky_band(item_name, y, z0, z1, swatch, width=1400, bendy=0.0, step_size=60):
    """A band of sky with a gently curving lower edge. For a band farther away, call with a larger y."""
    X = [width * (k / step_size - .5) for k in range(step_size + 1)]
    MeshBatch().add_strip([(x, y, z0 + bendy * (math.sin(x * .011) + .5 * math.sin(x * .027 + 1))) for x in X], [(x, y, z1) for x in X]).build(item_name, flat_color(swatch))


def sky_clouds(item_name, y, ds, swatch):
    """Flat-bottomed cloud with three round humps: ds = [(x, z, width, height)]."""
    g, N = MeshBatch(), 60
    for i, (x, z, r, c) in enumerate(ds):
        hump = ((-.27, .23, .5), (.03, .27, 1.0), (.3, .2, .42))
        A = [(-1 + 2 * k / N) / 2 for k in range(N + 1)]
        height = [max([.1 * (1 - (2 * a) ** 4)] + [h * math.sqrt(max(0, 1 - ((a - m) / q) ** 2)) for m, q, h in hump]) for a in A]
        g.add_strip([(x + a * r, y + i * .1, z) for a in A], [(x + a * r, y + i * .1, z + c * h) for a, h in zip(A, height)])
    g.build(item_name, flat_color(swatch))


def hills(item_name, y, ds, swatch, leg=-6.0, width=1400, n=260, shoulder=2.4):
    """Range of round-shouldered hills or rock mountains: ds = [(x, half width, height)]; a large `shoulder` gives steep flanks and a flat top."""
    X = [width * (k / n - .5) for k in range(n + 1)]
    Z = [max([leg] + [c * max(0, 1 - abs((x - m) / r) ** shoulder) ** (1 / shoulder) if abs(x - m) < r else leg for m, r, c in ds]) for x in X]
    MeshBatch().add_strip([(x, y, leg) for x in X], [(x, y, z) for x, z in zip(X, Z)]).build(item_name, flat_color(swatch))


def _foliage_outline(x0, x1, height, hump, animatic, grain, step_size=.12):
    """Upper outline of a row of foliage domes of varied size: a list of (x, height)."""
    r, C, x = random.Random(grain), [], x0 - hump
    while x < x1 + hump:
        q = hump * r.uniform(.55, 1.25)
        C.append((x, q, height * (1 - animatic * r.random() ** 1.6)))
        x += q * r.uniform(.75, 1.15)
    out, dx = [], hump * step_size
    for i in range(int((x1 - x0) / dx) + 1):
        x = x0 + i * dx
        out.append((x, max([h - q + .92 * math.sqrt(q * q - (x - c) ** 2) for c, q, h in C if abs(x - c) < q] or [height * (1 - animatic) - hump])))
    return out


def distant_treeline(item_name, y, x0, x1, height, swatch, grain=1, hump=6.0, leg=-3.0, animatic=.35):
    """Distant treeline: one solid patch whose top edge is overlapping foliage domes of varied size."""
    P = _foliage_outline(x0, x1, height, hump, animatic, grain)
    MeshBatch().add_strip([(x, y, min(leg, z)) for x, z in P], [(x, y, z) for x, z in P]).build(item_name, flat_color(swatch))


def bamboo_clump(item_name, x, y, height, swatch, trunk_color, grain=1, n=9, z0=0.0, lean=1.0):
    """Bamboo clump: curved stems with bowed tips, leaves hanging in bunches. Flat patches facing the camera."""
    r = random.Random(grain)
    leaves, trunk = MeshBatch(), MeshBatch()
    for i in range(n):
        u = (i - (n - 1) / 2) / max(1, (n - 1) / 2)
        h = height * r.uniform(.78, 1) * (1 - .22 * abs(u))
        stem_bow = lean * u * height * r.uniform(.34, .5) + r.uniform(-.3, .3)
        P = [V((x + u * height * .07, y + i * .02, z0)), V((x + u * height * .1 + stem_bow * .12, y + i * .02, z0 + h * .5)), V((x + u * height * .1 + stem_bow * .5, y + i * .02, z0 + h * .92)),
             V((x + u * height * .1 + stem_bow, y + i * .02, z0 + h * .84))]
        C = [cr(P, k / 14) for k in range(15)]
        trunk.add_strip([(p.x - .013 * height, p.y, p.z) for p in C], [(p.x + .013 * height, p.y, p.z) for p in C])
        for k in range(16):
            p = cr(P, .42 + .58 * k / 15)
            L, a = height * r.uniform(.13, .21), r.uniform(-.95, .95) + .45 * (1 if stem_bow > 0 else -1)
            t, w = V((math.sin(a), 0, -math.cos(a) * .85)) * L, V((math.cos(a), 0, math.sin(a))) * L
            q = p + V((0, -.1 - .01 * k, 0))
            leaves.add_panel([tuple(q + t * s + w * d) for s, d in ((0, 0), (.3, .13), (.62, .11), (1, 0), (.62, -.11), (.3, -.13))])
    trunk.build(item_name + "·coal", flat_color(trunk_color))
    leaves.build(item_name + "·leaf", flat_color(swatch))


def palmyra(item_name, P, height, trunk_color, leaf_color, dark_color, tilt=0.0, grain=1, r=.55):
    """Palmyra palm: straight trunk pinched in the middle, round crown of spreading fan leaves."""
    g, x, y = MeshBatch(), P.x, P.y
    dx = tilt * height
    g.add_post([(x, y, P.z), (x + dx * .3, y, P.z + height * .35), (x + dx * .65, y, P.z + height * .7), (x + dx, y, P.z + height)], [r * 1.35, r * .95, r * .85, r * .8], step_size=4)
    g.build(item_name + "·coal", flat_color(trunk_color))
    rd, bright, dark = random.Random(grain), MeshBatch(), MeshBatch()
    peak = V((x + dx, y, P.z + height + .2))
    for k in range(17):
        a = -.75 + (math.pi + 1.5) * k / 16 + rd.uniform(-.07, .07)
        L = height * .13 * rd.uniform(.85, 1.1)
        c, R = peak + V((math.cos(a) * L, -.02 * k, math.sin(a) * L * .92)), height * .075
        fan, n = [], 9
        for j in range(n * 2 + 1):  # serrated edge
            b = a - 1.25 + 2.5 * j / (n * 2)
            q = R * (1.0 if j % 2 == 0 else .72)
            fan.append(tuple(c + V((math.cos(b) * q, 0, math.sin(b) * q))))
        (dark if k % 3 == 1 or math.sin(a) < -.2 else bright).add_panel([tuple(peak + V((0, .3, 0))), *fan])
    dark.build(item_name + "·dark", flat_color(dark_color))
    bright.build(item_name + "·leaf", flat_color(leaf_color))


# ───────────────────────── fields, banks, grass
def field_rim(k=1.0, n=72):
    """Outer rim of the field (village coordinates) from the crescent tip on the camera side around west to the other tip. k < 1: furrow line drawn inward."""
    (cx, cy), rx, ry, power = FIELD["center"], FIELD["rx"], FIELD["ry"], FIELD["handback"]
    P = []
    for i in range(n + 1):
        a = -math.pi / 2 + math.pi * i / n
        c, s = math.cos(a), math.sin(a)
        P.append((cx + rx * k * abs(c) ** (2 / power), cy + ry * k * math.copysign(abs(s) ** (2 / power), s)))
    start, last = [(-30 + (1 - k) * 40, -60 * k), (-6, -55 * k), (14, -49 * k)], [(14, 49 * k), (-6, 55 * k), (-30 + (1 - k) * 40, 60 * k)]
    return start + P + last


def inner_edge(n=78):
    """Field edge on the yard side: hugging the yard in the middle, curving behind both ends of the house."""
    return [(YARD[1] - (YARD[1] + 30) * abs(2 * i / n - 1) ** 2.4, -60 + 120 * i / n) for i in range(n + 1)]


def crescent_field(item_name, T, swatch, furrows=(), furrow_color="", furrow_width=1.6, bank="", bank_dark="", bank_height=1.1, z=0.0):
    """Crescent plot: the field surface, furrows following the rim (list of k), and the raised earth bank around the outer rim."""
    A, B = field_rim(), inner_edge()
    g, M = MeshBatch(T), 12
    for i in range(M):  # split into many strips so the ground can undulate
        tr = lambda p, q, u: (p[0] + (q[0] - p[0]) * u, p[1] + (q[1] - p[1]) * u, z)
        g.add_strip([tr(p, q, i / M) for p, q in zip(A, B)], [tr(p, q, (i + 1) / M) for p, q in zip(A, B)])
    g.build(item_name, flat_color(swatch))
    if furrows:
        g = MeshBatch(T)
        for k in furrows:
            g.add_strip([(*p, z + .03) for p in field_rim(k)[3:-3]], [(*p, z + .03) for p in field_rim(k - furrow_width / 60)[3:-3]])
        g.build(item_name + "·furrow", flat_color(furrow_color))
    if bank:
        w = FIELD["bank"] / 60
        g, h = MeshBatch(T), MeshBatch(T)
        g.add_strip([(*p, z + .02) for p in A], [(*p, bank_height) for p in field_rim(1 + w * .16)])  # inner slope
        h.add_strip([(*p, bank_height) for p in field_rim(1 + w * .16)], [(*p, bank_height * 1.05) for p in field_rim(1 + w)])  # bank top
        g.build(item_name + "·side", flat_color(bank_dark))
        h.build(item_name + "·bank", flat_color(bank))


def grass_tufts(item_name, ds, swatch, grain=1, outline=0.0, leaves=5):
    """Grass tufts: ds = [(base Vector, height)], each tuft a few curved blades."""
    r, g = random.Random(grain), MeshBatch()
    for p, h in ds:
        for i in range(leaves):
            u = (i - (leaves - 1) / 2) / ((leaves - 1) / 2)
            c, w, y = h * r.uniform(.7, 1) * (1 - .3 * abs(u)), h * .1, p.y - i * .01
            m, d = p + V((u * h * .32, 0, c * .55)), p + V((u * h * .75, 0, c))
            g.add_panel([(p.x + u * h * .12 - w, y, p.z), (m.x - w * .7, y, m.z), (d.x, y, d.z), (m.x + w * .7, y, m.z), (p.x + u * h * .12 + w, y, p.z)])
    g.build(item_name, flat_color(swatch), outline)


def ground_slab(item_name, x0, x1, y0, y1, swatch, z=0.0, f=None, n=24):
    """Rectangular ground slab, can undulate by f(x, y)."""
    g, h = MeshBatch(), f or (lambda x, y: 0.0)
    for j in range(n):
        a, b = y0 + (y1 - y0) * (j / n) ** 1.6, y0 + (y1 - y0) * ((j + 1) / n) ** 1.6
        X = [x0 + (x1 - x0) * i / n for i in range(n + 1)]
        g.add_strip([(x, a, z + h(x, a)) for x in X], [(x, b, z + h(x, b)) for x in X])
    g.build(item_name, flat_color(swatch))


def ground_spots(item_name, ds, swatch, z=.05, n=30, grain=1):
    """Soft round patches lying on the ground (sun spots, puddles): ds = [(x, y, rx, ry)]."""
    r, g = random.Random(grain), MeshBatch()
    for i, (x, y, a, b) in enumerate(ds):
        p, q = r.uniform(0, 6), r.uniform(.05, .13)
        B = [2 * math.pi * k / n for k in range(n)]
        g.add_panel([(x + a * math.cos(u) * (1 + q * math.sin(3 * u + p)), y + b * math.sin(u) * (1 + q * math.sin(2 * u + p)), z + i * .002) for u in B])
    g.build(item_name, flat_color(swatch))


# ───────────────────────── cajuput forest, mango tree
def cajuput_trunks(item_name, ds, bright, dark, bark_patch, outline=0.0, grain=1, height=46.0):
    """Row of cajuput trunks: ivory bark peeling in patches. ds = [(x, y, radius, lean)]."""
    r, g, v = random.Random(grain), MeshBatch(), MeshBatch()
    for x, y, R, ng in ds:
        c, f = r.uniform(-.35, .35), r.uniform(15, 21)
        P = [V((x, y, -.4)), V((x + c, y, height * .22)), V((x + ng * .5 - c, y, height * .5)), V((x + ng, y, height))]
        g.add_post(P, [R * 1.3, R, R * .92, R * .8], n=12, step_size=4)
        s = r.choice((-1, 1))  # one forked branch
        q = cr(P, f / height)
        g.add_post([q, q + V((s * R * 3.2, .2, 4.5)), q + V((s * R * 4.6, .3, 12)), q + V((s * R * 7, .4, 24))], [R * .55, R * .45, R * .38, R * .3], n=9, step_size=3)
        for z in (2.2, 5.1, 8.4, 11.2, 14.6, 17.8, 21.5):  # patches of peeling bark
            z += r.uniform(-.9, .9)
            p, a = cr(P, z / height), r.uniform(-.75, .35)
            w, h = r.uniform(.35, .8), r.uniform(.12, .26) * (1.5 if R > 1 else 1)
            Q = lambda b, dz, p=p, z=z, R=R: (p.x + math.sin(b) * R * 1.09, p.y - math.cos(b) * R * 1.09, z + dz)
            v.add_panel([Q(a, 0), Q(a + w * .3, h), Q(a + w * .75, h * .8), Q(a + w, 0), Q(a + w * .7, -h * .7), Q(a + w * .25, -h)])
    g.build(item_name, flat_color(bright, dark) if dark else flat_color(bright), outline, True)
    if bark_patch:
        v.build(item_name + "·skin", flat_color(bark_patch))


def canopy(item_name, y, x0, x1, thick, swatch, grain=1, hump=4.0, peak=70.0):
    """Canopy above the frame: the lower edge is hanging leaf clusters of varied size."""
    P = _foliage_outline(x0, x1, 0, hump, 0, grain, .1)
    r = random.Random(grain + 50)
    a, b = r.uniform(0, 6), r.uniform(0, 6)
    wave = lambda x: hump * .55 * (math.sin(x * .13 + a) + .6 * math.sin(x * .31 + b))
    MeshBatch().add_strip([(x, y, thick - z * .8 + wave(x)) for x, z in P], [(x, y, peak) for x, z in P]).build(item_name, flat_color(swatch))


def mango_tree(item_name, x, y, swatch=("#8A7A63", "#6C5E4C"), leaves=("#6E9A55", "#547D45"), fruit_color="#E8A33C", outline=.07, fruits=3, bright=1):
    """Old mango tree: trunk at (x, y), a horizontal branch reaching toward `bright` (+1 right), MANGO_BRANCH_HEIGHT above the ground.
    Returns the fruit hanging points."""
    s, h = bright, MANGO_BRANCH_HEIGHT
    g = MeshBatch()
    g.add_post([V((x, y, -.4)), V((x - .4 * s, y, 7)), V((x + .3 * s, y, 13)), V((x - .8 * s, y, 24)), V((x - 2 * s, y, 40))], [2.6, 1.9, 1.8, 1.5, 1.1], n=14, step_size=4)
    C = [V((x, y, 14.2)), V((x + 5 * s, y - .4, h + .8)), V((x + 12 * s, y - .8, h + .9)), V((x + 21 * s, y - 1, h + 2.4))]
    g.add_post(C, [1.25, .95, .75, .4], n=12, step_size=5)
    g.build(item_name, flat_color(*swatch), outline, True)
    r, a, b, hanging = random.Random(5), MeshBatch(), MeshBatch(), []
    for k in range(26):
        p = cr(C, r.uniform(.25, 1)) + V((0, r.uniform(-1, 1), r.uniform(.3, 2.8)))
        t, L = r.uniform(-2.6, -.5), r.uniform(1.6, 2.6)
        d, w = V((math.cos(t), 0, math.sin(t))) * L, V((-math.sin(t), 0, math.cos(t))) * L
        (a if k % 3 else b).add_panel([tuple(p + d * u + w * v) for u, v in ((0, 0), (.3, .14), (.7, .11), (1, 0), (.7, -.11), (.3, -.14))])
    a.build(item_name + "·leaf", flat_color(leaves[0]))
    b.build(item_name + "·leaf2", flat_color(leaves[1]))
    for k in range(fruits):
        p = cr(C, .5 + .4 * k / max(1, fruits - 1)) - V((0, .3, .6))
        hanging.append(p - V((0, 0, 1.9)))
        tube(f"{item_name}·stalk{k}", [p, p - V((0, 0, .7)), p - V((0, 0, 1.2))], [.07, .07, .07], flat_color(swatch[1]), 0, step_size=6, n=8)
        ellipsoid(f"{item_name}·fruit{k}", hanging[-1], (.72, .6, .95), flat_color(fruit_color, "#C97F2B"), outline=outline)
    return hanging


def banana_clump(item_name, o, height, swatch, near, grain=1, n=6, outline=0.0):
    """Banana clump at `o` (Vector): big leaves with midribs and a few tears."""
    r, g, s = random.Random(grain), MeshBatch(), MeshBatch()
    for i in range(n):
        u = (i - (n - 1) / 2) / ((n - 1) / 2)
        h, y, z0 = height * r.uniform(.82, 1.05) * (1 - .25 * abs(u)), o.y - .12 * i, o.z
        P = [V((o.x + u * .5, y, z0)), V((o.x + u * height * .16, y, z0 + h * .55)), V((o.x + u * height * .42, y, z0 + h)), V((o.x + u * height * .78, y, z0 + h * .8))]
        M, A, B = 14, [], []
        for k in range(M + 1):
            v = .3 + .7 * k / M
            p, t = cr(P, v), (cr(P, min(1, v + .02)) - cr(P, v - .02)).normalized()
            w = height * .12 * math.sin(math.pi * min(1, .08 + k / M * .92)) ** .7 * (.72 if k % 4 == 3 else 1)
            m = V((-t.z, 0, t.x)) * w
            A.append(tuple(p + m))
            B.append(tuple(p - m))
        g.add_strip(A, B)
        C = [cr(P, k / 16) for k in range(17)]
        s.add_strip([(c.x - .012 * height, c.y - .05, c.z) for c in C], [(c.x + .012 * height, c.y - .05, c.z) for c in C])
    g.build(item_name, flat_color(swatch), outline)
    s.build(item_name + "·bar", flat_color(near))


# ───────────────────────── house
HOUSE_COLORS = {
    "day": {"wall": "#E7D3A6", "wall_dark": "#CDB588", "wood": "#8C7458", "wood_dark": "#6F5A44", "roof": "#C9BC9A", "roof_dark": "#A3977C", "porch": "#CDBFA5", "porch_dark": "#A99C86", "empty": "#6B6552", "shutter": "#CDB47E", "shutter_dark": "#A48C5C"},
    "night": {"wall": "#8E93A6", "wall_dark": "#666E8E", "wood": "#454A66", "wood_dark": "#353B57", "roof": "#6F7A9C", "roof_dark": "#4C577D", "porch": "#7583AB", "porch_dark": "#4A5780", "empty": "#2A3352", "shutter": "#7D7F8E", "shutter_dark": "#5A607C"},
}


def thatch_slope(g, a0, a1, b0, z0, b1, z1, thick, layer_no, grain, step_size=.62):
    """A thatched roof slope: `layer_no` overlapping layers from the eave (b0, z0) up to the ridge (b1, z1), each layer's edge serrated."""
    r = random.Random(grain)
    n = round((a1 - a0) / step_size)
    db, dz = b1 - b0, z1 - z0
    L = math.hypot(db, dz)
    nb, nz = (-dz / L, db / L) if db > 0 else (dz / L, -db / L)  # normal pointing up
    for i in range(layer_no):
        u0, u1 = i / layer_no, min(1, (i + 1.25) / layer_no)
        loop = []
        for k in range(n + 1):
            a = a0 + (a1 - a0) * k / n
            u = u0 + (.03 if k % 2 else 0) + (r.uniform(0, .012) if i else 0)
            p = lambda v, e, a=a: (a, b0 + db * v + nb * e, z0 + dz * v + nz * e)
            loop.append([p(u, .05), p(u1, .0), p(u1, thick * .45), p(u, thick)])
        g.add_loops(loop)


def house(item_name, T, time_of_day="day", lamp_lit=False, outline=.06, door_open=False, jar=True):
    """The house seen from outside, complete: porch, walls, door, propped window, porch posts, two-winged thatched roof.
    `lamp_lit`: window lamp-lit yellow."""
    m, r = HOUSE_COLORS[time_of_day], HOUSE_WIDTH / 2
    P = lambda k: flat_color(m[k], m[k + "_dark"])
    ca, cr_, cc = DOOR["a"], DOOR["width"] / 2, PORCH_HEIGHT + DOOR["height"]
    wa, wr, w0, w1 = WINDOW["a"], WINDOW["width"] / 2, WINDOW["gourd"], WINDOW["gourd"] + WINDOW["height"]
    b0, b1 = PORCH_DEPTH, PORCH_DEPTH + .5
    MeshBatch(T).add_box((-r - 1, r + 1), (0, 20), (0, PORCH_HEIGHT)).build(item_name + "·porch", P("porch"), outline)
    g = MeshBatch(T)
    for a, z in (((-r, ca - cr_), (1, 14.2)), ((ca - cr_, ca + cr_), (cc, 14.2)), ((ca + cr_, wa - wr), (1, 14.2)), ((wa - wr, wa + wr), (1, w0)), ((wa - wr, wa + wr), (w1, 14.2)), ((wa + wr, r), (1, 14.2))):
        g.add_box(a, (b0, b1), z)
    for a in (-r, r):  # gable walls, with triangular gable ends
        g.add_loops([[(a + e, b0, 1), (a + e, 18, 1), (a + e, 18, 13.8), (a + e, 11, 16.6), (a + e, b0, 13.8)] for e in (-.25, .25)])
    g.build(item_name + "·wall", P("wall"))
    g = MeshBatch(T)  # bamboo battens on the walls
    for z in (4.6, 12.9):
        for a in ((-r, ca - cr_ - .3), (ca + cr_ + .3, r)) if z < 12 else ((-r, r),):
            g.add_box(a, (b0 - .12, b0), (z, z + .22))
    g.build(item_name + "·trim", flat_color(m["wood"]))
    bright = LAMP_YELLOW if lamp_lit else m["empty"]
    MeshBatch(T).add_panel([(wa - wr, b1 + .3, w0), (wa + wr, b1 + .3, w0), (wa + wr, b1 + .3, w1), (wa - wr, b1 + .3, w1)]).build(item_name + "·o", flat_color(bright))
    if door_open:
        MeshBatch(T).add_panel([(ca - cr_, b1 + .3, 1), (ca + cr_, b1 + .3, 1), (ca + cr_, b1 + .3, cc), (ca - cr_, b1 + .3, cc)]).build(item_name + "·inner-door", flat_color(bright))
    else:
        MeshBatch(T).add_box((ca - cr_ + .1, ca + cr_ - .1), (b0 + .15, b0 + .35), (1.05, cc - .05)).build(item_name + "·scene-door", P("shutter"), outline * .8)
        g = MeshBatch(T)
        for k in range(1, 6):
            a = ca - cr_ + DOOR["width"] * k / 6
            g.add_box((a - .05, a + .05), (b0 + .08, b0 + .14), (1.2, cc - .2))
        for z in (3.2, 9.2):
            g.add_box((ca - cr_ + .1, ca + cr_ - .1), (b0 + .02, b0 + .12), (z, z + .3))
        g.build(item_name + "·slat-door", flat_color(m["shutter_dark"]))
    g = MeshBatch(T)
    for a in (ca - cr_ - .2, ca + cr_ + .2):
        g.add_box((a - .25, a + .25), (b0 - .25, b1), (1, cc + .3))
    g.add_box((ca - cr_ - .5, ca + cr_ + .5), (b0 - .3, b1), (cc, cc + .5))
    for a in (wa - wr - .15, wa + wr + .15):
        g.add_box((a - .2, a + .2), (b0 - .25, b1), (w0 - .1, w1 + .2))
    g.add_box((wa - wr - .6, wa + wr + .6), (b0 - .6, b1), (w0 - .4, w0))
    g.add_box((wa - wr - .4, wa + wr + .4), (b0 - .3, b1), (w1, w1 + .35))
    g.build(item_name + "·frame", P("wood"), outline)
    shutter(item_name + "·shutter", T, m, outline)
    g = MeshBatch(T)
    for a in (-r + .3, MIDDLE_POST, r - .3):
        g.add_post([(a, .75, 1), (a, .75, 12.9)], [.42, .36], n=12)
    g.add_box((-r - .4, r + .4), (.4, 1.05), (12.45, 12.95))
    g.build(item_name + "·pillar", P("wood"), outline, True)
    g = MeshBatch(T)
    thatch_slope(g, -r - 1.6, r + 1.6, 23, EAVE_HEIGHT, 11, RIDGE_HEIGHT, .8, 3, 3)
    thatch_slope(g, -r - 1.6, r + 1.6, -1, EAVE_HEIGHT, 11, RIDGE_HEIGHT, .8, 4, 2)
    g.build(item_name + "·roof", flat_color(m["roof"]), outline)
    g, rd = MeshBatch(T), random.Random(6)  # edge of each thatch layer and the straws: so the roof reads as thatch and not sheet metal
    db, dz = 12 / 13, 5 / 13
    q = lambda a, u, e: (a, -1 + 12 * u - dz * e, EAVE_HEIGHT + 5 * u + db * e)
    for i in range(1, 4):  # fine fringe at the edge of each layer
        for k in range(120):
            a, L = -r - 1.5 + (2 * r + 3) * k / 120, rd.uniform(.02, .06)
            g.add_panel([q(a, i / 4 + .006, .9), q(a + .25, i / 4 + .006, .9), q(a + .15, i / 4 - L, .9)])
    for _ in range(40):
        a, u, L = rd.uniform(-r - 1.2, r + 1.2), rd.uniform(.02, .9), rd.uniform(.05, .11)
        g.add_panel([q(a, u, .92), q(a + .13, u, .92), q(a + .1, u + L, .92), q(a + .03, u + L, .92)])
    g.build(item_name + "·leaf-roof", flat_color(m["roof_dark"]))
    MeshBatch(T).add_post([(-r - 1.8, 11, RIDGE_HEIGHT + .35), (0, 11, RIDGE_HEIGHT + .2), (r + 1.8, 11, RIDGE_HEIGHT + .35)], [.5, .45, .5], n=10, step_size=4).build(item_name + "·ridge", P("roof"), outline, True)
    if jar:
        water_jar(item_name + "·jar", T, -16.2, -.6, time_of_day, outline, k=.95)
        broom(item_name + "·broom", T, -9.0, 4.6, time_of_day, outline)


def shutter(item_name, T, m, outline):
    """Propped shutter panel: hinged at the top, pushed out, one prop stick."""
    wa, wr, w0, w1 = WINDOW["a"], WINDOW["width"] / 2, WINDOW["gourd"], WINDOW["gourd"] + WINDOW["height"]
    MeshBatch(T).add_loops([[(a, 4.75, w1 + .1), (a, 4.75, w1 + .32), (a, .9, w1 + 1.0), (a, .9, w1 + .78)] for a in (wa - wr - .1, wa + wr + .1)]).build(item_name, flat_color(m["shutter"], m["shutter_dark"]), outline)
    MeshBatch(T).add_post([(wa - wr + .25, 4.6, w0), (wa - wr + .25, 1.3, w1 + .75)], [.11, .11], n=8).build(item_name + "·stick", flat_color(m["wood"]), outline * .7, True)


def water_jar(item_name, T, a, b, time_of_day, outline, z0=0.0, k=1.0):
    """Jar catching rainwater under the eave drip."""
    s, t = ("#B9AFA0", "#93897C") if time_of_day == "day" else ("#6E7CA6", "#4B587F")
    n, loop = 32, []
    hip = [V((1.0, 0)), V((1.45, .35)), V((1.95, 1.1)), V((2.12, 1.9)), V((1.95, 2.7)), V((1.5, 3.3)), V((1.3, 3.6)), V((1.45, 3.95))]
    for r, z in [tuple(cr(hip, i / 28)) for i in range(29)] + [(1.2, 3.97), (1.12, 3.5)]:
        loop.append([(a + k * r * math.cos(2 * math.pi * j / n), b + k * r * math.sin(2 * math.pi * j / n), z0 + k * z) for j in range(n)])
    MeshBatch(T).add_loops(loop).build(item_name, flat_color(s, t), outline, True)
    water = "#9FC6C2" if time_of_day == "day" else "#A9BCE0"
    MeshBatch(T).add_panel([(a + k * 1.17 * math.cos(2 * math.pi * j / n), b + k * 1.17 * math.sin(2 * math.pi * j / n), z0 + k * 3.8) for j in range(n)]).build(item_name + "·water", flat_color(water))


def broom(item_name, T, a, b, time_of_day, outline, z0=1.0):
    """Broom leaning on the wall: in this house someone sweeps the yard every morning."""
    handle, straw = ("#A08A62", "#CDB47E") if time_of_day == "day" else ("#4B516C", "#80869B")
    MeshBatch(T).add_post([(a, b - .7, z0 + 1.9), (a + .5, b, z0 + 7.4)], [.13, .11], n=8).build(item_name + "·handle", flat_color(handle), outline * .6, True)
    loop = []
    for z, r, e in ((0, 1.05, .32), (.9, .85, .3), (1.8, .45, .22), (2.2, .2, .18)):
        loop.append([(a - .1 + r * math.cos(2 * math.pi * j / 12), b - .9 + e * math.sin(2 * math.pi * j / 12) + z * .08, z0 + z) for j in range(12)])
    MeshBatch(T).add_loops(loop).build(item_name + "·straw", flat_color(straw), outline * .8, True)


def kitchen(item_name, T, outline=.05, lamp=(0.4, 2.2, 12.7), sky_color="#3F5488", with_stove=True):
    """Inside the kitchen looking at the front wall (T is the house frame): ivory straw wall, propped window, bamboo table, closed stove,
    lamplight from `lamp` (shot coordinates)."""
    r, b = HOUSE_WIDTH / 2, PORCH_DEPTH + .5
    wa, wr, w0, w1 = WINDOW["a"], WINDOW["width"] / 2, WINDOW["gourd"], WINDOW["gourd"] + WINDOW["height"]
    ca, cr_, cc = DOOR["a"], DOOR["width"] / 2, PORCH_HEIGHT + DOOR["height"]
    g = MeshBatch(T)
    for a, z in (((-r, ca - cr_), (1, 16)), ((ca - cr_, ca + cr_), (cc, 16)), ((ca + cr_, wa - wr), (1, 16)), ((wa - wr, wa + wr), (1, w0)), ((wa - wr, wa + wr), (w1, 16)), ((wa + wr, r + 4), (1, 16))):
        g.add_box(a, (b - .5, b), z)
    g.build(item_name + "·wall", flat_color("#D8BE8B"))
    # lamp halo cast on the wall: two rings, leaving out the window
    y, n = T(0, b).y - .02, 64
    low, hi = sorted((T(wa - wr - .3, b).x, T(wa + wr + .3, b).x))
    for halo_suffix, R, e, swatch in (("·yoke1", 6.9, 0, "#E8CD94"), ("·yoke2", 4.3, .015, "#F3D79A")):
        g = MeshBatch()
        X = sorted({lamp[0] - R * math.cos(math.pi * k / n) for k in range(n + 1)} | {x for x in (low, hi) if abs(x - lamp[0]) < R})
        f = lambda x, R=R: math.sqrt(max(0, R * R - (x - lamp[0]) ** 2))
        for x0, x1 in itertools.pairwise(X):
            empty = low - 1e-6 <= x0 and x1 <= hi + 1e-6
            for z0, z1 in (((w1 + .3, 99), (-99, w0 - .3)) if empty else ((-99, 99),)):
                a0, a1, c0, c1 = max(z0, lamp[2] - f(x0)), max(z0, lamp[2] - f(x1)), min(z1, lamp[2] + f(x0)), min(z1, lamp[2] + f(x1))
                if c0 > a0 or c1 > a1:
                    g.add_panel([(x0, y - e, a0), (x1, y - e, a1), (x1, y - e, max(a1, c1)), (x0, y - e, max(a0, c0))])
        g.build(item_name + halo_suffix, flat_color(swatch))
    g, rd = MeshBatch(T), random.Random(4)  # straws in the wall
    for _ in range(46):
        a, z, L, t = rd.uniform(-r, r), rd.uniform(3, 14), rd.uniform(.35, .8), rd.uniform(-.5, .5)
        if abs(a - wa) < wr + 1.2 and w0 - 1 < z < w1 + 1:
            continue
        g.add_panel([(a, b + .04, z), (a + L * math.cos(t), b + .04, z + L * math.sin(t)), (a + L * math.cos(t), b + .04, z + L * math.sin(t) + .06), (a, b + .04, z + .06)])
    g.build(item_name + "·straw", flat_color("#C9AC76"))
    g = MeshBatch(T)  # window frame
    for a in (wa - wr - .22, wa + wr + .22):
        g.add_box((a - .24, a + .24), (b - .6, b + .3), (w0 - .1, w1 + .25))
    g.add_box((wa - wr - .8, wa + wr + .8), (b - .6, b + .75), (w0 - .42, w0))
    g.add_box((wa - wr - .5, wa + wr + .5), (b - .6, b + .3), (w1, w1 + .42))
    g.build(item_name + "·frame", flat_color("#A98A5C", "#7E6747"), outline)
    MeshBatch(T).add_post([(wa - wr + .3, b - .5, w0), (wa - wr + .3, b - 4, w1 + .9)], [.12, .12], n=8).build(item_name + "·stick", flat_color("#8C7350"), outline, True)
    MeshBatch(T).add_loops([[(a, 4.75, w1 + .1), (a, 4.75, w1 + .32), (a, .9, w1 + .85), (a, .9, w1 + .62)] for a in (wa - wr - .1, wa + wr + .1)]).build(item_name + "·shutter", flat_color("#6A6C78"), outline)
    # bamboo table under the window
    t0, t1, zt = b + .5, b + 3.0, 5.1
    g = MeshBatch(T).add_box((wa - 4.4, wa + 3.6), (t0, t1), (zt - .35, zt))
    for a in (wa - 4.0, wa + 3.2):
        for c in (t0 + .3, t1 - .3):
            g.add_post([(a, c, 1), (a, c, zt - .3)], [.24, .24], n=8)
    g.build(item_name + "·table", flat_color("#C8AE74", "#9C8757"), outline)
    # closed clay stove, pot on the stove
    n, leaves, lb = 28, 11.0, b + 4.6
    loop = lambda ds: [[(leaves + q * math.cos(2 * math.pi * j / n), lb + q * math.sin(2 * math.pi * j / n), z) for j in range(n)] for z, q in ds]
    if with_stove:
        MeshBatch(T).add_loops(loop(((1, 1.5), (2.2, 1.6), (3.3, 1.45), (3.7, 1.2)))).build(item_name + "·stove", flat_color("#A7937A", "#6C7566"), outline, True)
    if with_stove:
        MeshBatch(T).add_loops(loop(((3.7, .9), (4.1, 1.2), (4.9, 1.25), (5.3, 1.1), (5.5, 1.2), (5.6, 1.15), (5.85, .6), (5.95, .25), (6.2, .2)))).build(item_name + "·pot", flat_color("#66756B", "#4C5F55"), outline, True)
    MeshBatch(T).add_box((-r, r + 6), (b + .2, b + .9), (14.4, 15.2)).build(item_name + "·far", flat_color("#5E6B5B"), outline)
    o = T(wa, 0)  # sky outside the window
    MeshBatch().add_panel([(o.x - 90, o.y + 120, -30), (o.x + 90, o.y + 120, -30), (o.x + 90, o.y + 120, 80), (o.x - 90, o.y + 120, 80)]).build(item_name + "·sky", flat_color(sky_color))


def lantern(item_name, x, y, z, outline=.05, r=.95, hanging=6.0):
    """Woven-strip lantern: lamp-yellow body, two bamboo rims, hanging string."""
    MeshBatch().add_post([(x, y, z + r), (x, y, z + hanging)], [.05, .05], n=6).build(item_name + "·rope", flat_color("#4C5F55"))
    ellipsoid(item_name, V((x, y, z)), (r, r, r * .92), flat_color(LAMP_YELLOW), outline=outline)
    g = MeshBatch()
    for k in (-2, -1, 0, 1, 2):
        P = [(x + r * 1.01 * math.sin(a) * math.sin(k * .52), y - r * 1.01 * math.sin(a) * math.cos(k * .52), z + r * .93 * math.cos(a)) for a in [.25 + (math.pi - .5) * i / 14 for i in range(15)]]
        g.add_strip([(p[0] - .03, p[1], p[2]) for p in P], [(p[0] + .03, p[1], p[2]) for p in P])
    g.build(item_name + "·slat", flat_color("#D98F2E"))
    MeshBatch().add_panel(ellipse_points(x, z, r * .52, r * .55, y - r * 1.05)).build(item_name + "·heart", flat_color("#FFE3A3"))
    g = MeshBatch()
    for d in (r * .88, -r * .98):
        g.add_box((x - r * .42, x + r * .42), (y - r * .42, y + r * .42), (z + d, z + d + .16))
    g.build(item_name + "·rim", flat_color("#7E6747"), outline * .8)


def bowl(item_name, p, r, swatch=("#EDE6D6", "#CFC4AE"), outline=.05):
    """The bowl: foot, hollow inside."""
    n, loop = 24, []
    for z, q in ((0, .45), (.12, .45), (.14, .55), (.45, .85), (.85, 1.0), (.85, .92), (.5, .76)):
        loop.append([(p[0] + r * q * math.cos(2 * math.pi * j / n), p[1] + r * q * math.sin(2 * math.pi * j / n), p[2] + r * z) for j in range(n)])
    MeshBatch().add_loops(loop).build(item_name, flat_color(*swatch), outline, True)


# ───────────────────────── individual props
def hoe(item_name, x, y, outline=.06):
    """Hoe with its blade planted in the furrow, handle leaning."""
    MeshBatch().add_post([(x + .35, y, .7), (x - 1.0, y + .2, 4.2), (x - 2.1, y + .4, 7.4)], [.2, .17, .15], n=10, step_size=3).build(item_name + "·handle", flat_color("#B79B6C", "#907750"), outline, True)
    MeshBatch().add_loops([[(x - .05, y - .75, 1.15), (x + .55, y - .75, 1.0), (x + .55, y + .75, 1.0), (x - .05, y + .75, 1.15)], [(x + .95, y - .85, -.3), (x + 1.1, y - .85, -.3), (x + 1.1, y + .85, -.3), (x + .95, y + .85, -.3)]]).build(
        item_name + "·blade", flat_color("#8D9298", "#6B7078"), outline)


def falling_leaves(item_name, t, x0, width, swatch, timing=.9, per_shake=11, peak=25.0, falling=2.3, y=(-6, 9), grain=3):
    """Leaves falling like rain in time with heavy footsteps: every `timing` seconds shakes down `per_shake` leaves around x0(second). A pure function of t."""
    g, wave = MeshBatch(), math.ceil(falling * 1.15 / timing) + 1
    last = math.floor(t / timing)
    for j in range(wave):
        n = last - j
        r = random.Random(grain * 7919 + n)
        for _ in range(per_shake):
            s = n * timing + r.uniform(0, timing * .45)
            u = (t - s) / (falling * r.uniform(.85, 1.15))
            x, yy, ph, L = x0(s) + r.uniform(-.5, .5) * width, r.uniform(*y), r.uniform(0, 6.3), r.uniform(.55, .95)
            if not 0 <= u <= 1:
                L, u = 0.0, 0.0  # the vertex count must stay the same: leaves not yet fallen shrink to a single point
            a = ph + 5.5 * u
            c = V((x + 1.5 * math.sin(a), yy, peak * (1 - u) + .1))
            q, k = .9 * math.cos(a) + ph, .35 + .65 * abs(math.cos(a * 1.4))
            d, w = V((math.cos(q), 0, math.sin(q))) * L, V((-math.sin(q), 0, math.cos(q))) * L * k
            g.add_panel([tuple(c + d * e + w * f) for e, f in ((-1, 0), (-.35, .34), (.35, .3), (1, 0), (.35, -.3), (-.35, -.34))])
    g.build(item_name, flat_color(swatch))


# ───────────────────────── background per shot: places camera, lights, background; returns anchors (SHOT coords, z = 0 is the ground)
def _outer_ground(T, thick="#C9B48F"):
    """Ground spread outside the field plot, a little lower so it does not touch the field surface."""
    ground_slab("ground ground", -500, 500, -60, 420, thick, -.35, T.z)


def _cloud(k, item_name, ds, swatch, y=700):
    """Clouds placed relative to the frame: ds = [(center x, bottom y, width, height)] as fractions of the frame."""
    r = []
    for fx, fy, w, h in ds:
        a, b, c = k.point_val(fx, fy, y=y), k.point_val(fx + w, fy, y=y), k.point_val(fx, fy - h, y=y)
        r.append((a.x, a.z, b.x - a.x, c.z - a.z))
    sky_clouds(item_name, y, r, swatch)


def background_c7(S, t):
    """Evening field, wide shot. Camera height 3, horizon level with the ogre's knees; the crescent rim curves down at the right edge."""
    scene_lights(S, 2)
    k = place_camera(S, 3, 42, 26, .88)
    T = Placement((82, 0), z=lambda x, y: .036 * max(0, y - 5))
    ogre, farmer, bright = k.point_val(.69, .5, y=0).x, k.point_val(.245, .5, y=0).x, k.point_val(.475, .5, y=0).x

    def construct():
        sky_band("sky low", 900, -40, 78, "#FAE6BC", 2600, 5)
        _cloud(k, "cloud", [(.08, .30, .2, .035), (.5, .13, .26, .045), (.93, .36, .2, .03)], "#FBEBC9")
        hills("hill far", 480, [(-420, 150, 26), (-250, 90, 18), (60, 210, 21), (330, 120, 30), (450, 160, 22)], "#DDBFB4")
        hills("hill near", 330, [(-330, 130, 17), (-40, 120, 11), (190, 90, 15), (330, 110, 21)], "#C6A6A9")
        distant_treeline("treeline far", 170, -200, 200, 11.5, "#A9A884", 4, 5, animatic=.35)
        _outer_ground(T, "#BDB183")
        crescent_field("field", T, "#C8B092", [.93, .84, .75, .66, .57, .48, .39, .3, .21], "#B1967A", 2.1, "#A7AE74", "#808A58", 1.15)
        bamboo_clump("bamboo", -50, 60, 21, "#7E9160", "#667449", 2, 9, 1.6)
        bamboo_clump("bamboo small", -36.5, 64, 13, "#8D9D6B", "#707D50", 5, 7, 1.8)
        ground_spots("patch bright outline", [(bright, .4, 6.4, 6.6)], "#DCC49C", .06, 40)
        ground_spots("patch bright", [(bright, .4, 5.4, 5.4)], "#F0DDB2", .08, 40)
        hoe("hoe", farmer - 4.6, 1.4)
        r = random.Random(8)
        grass_tufts("grass bank", [(T(*field_rim(1.02 + r.uniform(0, .08))[r.randrange(24, 70)], 1.2), r.uniform(1.0, 2.0)) for _ in range(46)], "#8C9862", 3)
        grass_tufts("grass near", [(V((x, -13 - r.uniform(0, 2), -.1)), r.uniform(1.3, 2.2)) for x in (-15.6, -14.4, -13.2, 13.4, 14.8, 15.8)], "#76834F", 4)

    build_once("c7", construct)
    return {"camera": k, "ogre": V((ogre, 0, 0)), "farmer": V((farmer, 0, 0)), "field_bright": V((bright, .4, .08)), "field_bright_r": (5.4, 5.4),
            "hat_flying": k.point_val(.2, .24, y=0), "scene": 2, "heading": {"ogre": -65, "farmer": 65}}


def background_c15(S, t):
    """Template frame of c15 (c64 copies it): following the hips, camera height 5, 22 units tall, ground at 91%. Empty sky above the farmer's head."""
    scene_lights(S, 4)
    k = place_camera(S, 5, 50, 22, .91)
    T = Placement((52, 2), z=lambda x, y: .02 * max(0, y - 8))
    ogre, grip = k.point_val(.74, .5, y=0).x, k.point_val(.42, .5, y=0)

    def construct():
        sky_band("sky low", 900, -40, 64, "#FBE1BD", 2600, 4)
        hills("hill far", 480, [(-300, 190, 20), (-60, 120, 12), (170, 160, 26), (380, 120, 18)], "#E2BFB2")
        hills("hill near", 330, [(-190, 130, 10), (120, 120, 15), (260, 80, 11)], "#CBA6A6")
        distant_treeline("treeline far", 190, -170, 170, 10.5, "#B3AB86", 9, 5, animatic=.4)
        _outer_ground(T, "#C2B488")
        crescent_field("field", T, "#CDB394", [.95, .86, .77, .68, .59], "#B89C7F", 1.7, "#ADB07A", "#878E5E", 1.1)
        ground_spots("ground bright", [(grip.x - 3, .2, 10.5, 4.6)], "#E3CCA2", .05, 44)
        r = random.Random(3)
        grass_tufts("grass bank", [(T(*field_rim(1.02 + r.uniform(0, .08))[r.randrange(24, 70)], 1.2), r.uniform(.9, 1.7)) for _ in range(40)], "#959D69", 3)

    build_once("c15", construct)
    return {"camera": k, "ogre": V((ogre, 0, 0)), "grab": V((grip.x, 0, 6.4)), "farmer": V((grip.x - 1.5, 0, 0)), "hat_gold": k.point_val(.325, .165, y=0),
            "shade_bac": V((grip.x - 3, .2, .07)), "scene": 4, "heading": {"ogre": -90, "farmer": 90}}


def background_c32(S, t, v=9.0, leaf_timing=.95):
    """Cajuput forest, two people walking right at `v` units/second, camera tracking alongside. Long enough for 4 seconds (v up to 14)."""
    scene_lights(S, 10)
    x = v * t
    k = place_camera(S, 6, 46, 26, .87, x)
    ogre, farmer = k.point_val(.68, .5, y=0).x, k.point_val(.27, .5, y=0).x

    def construct():
        r, A, B = random.Random(12), -130, 200
        sky_band("forest faint", 260, -30, 40, "#D3E5B8", 900)
        distant_treeline("canopy faint", 250, -400, 480, 58, "#D3E5B8", 6, 16, -30)
        distant_treeline("canopy far", 150, -260, 340, 27, "#BFD6A0", 7, 9, -20, .5)
        ground_slab("ground forest", -400, 480, -45, 250, "#B4CB8C")
        cajuput_trunks("cajuput far", [(q + r.uniform(-4, 4), 92 + r.uniform(-8, 8), .85, r.uniform(-2, 2)) for q in range(-230, 300, 13)], "#DDE6C4", "", "", 0, 2, 74)
        distant_treeline("bush far", 74, -200, 270, 9, "#A9C588", 9, 4.5, animatic=.5)
        cajuput_trunks("cajuput middle", [(q + r.uniform(-3.5, 3.5), 44 + r.uniform(-5, 5), 1.0, r.uniform(-2, 2)) for q in range(-170, 240, 17)], "#E9EBD3", "#CBD5B2", "#C3CBA6", 0, 3, 60)
        distant_treeline("bush middle", 31, -160, 220, 6.2, "#9BBB79", 10, 3.2, animatic=.6)
        cajuput_trunks("cajuput near", [(q + r.uniform(-2, 2), 14 + r.uniform(-2, 3), 1.35, r.uniform(-1.6, 1.6)) for q in range(A, B, 21)], "#F4F0DF", "#D3D6BD", "#B9B797", .05, 4)
        grass_tufts("fern frond", [(V((r.uniform(A, B), r.uniform(9, 13), 0)), r.uniform(1.6, 3.1)) for _ in range(74)], "#7FA763", 6, leaves=7)
        ground_slab("path worn", A - 60, B + 60, -4.6, 5.2, "#CFD6A2", .02, None, 8)
        ground_spots("spot sun", [(q + r.uniform(-3, 3), r.uniform(-3.2, 3.6), r.uniform(2.4, 4.2), r.uniform(1.1, 1.9)) for q in range(A, B, 10)], "#F1F1C4", .05)
        ground_spots("spot sun far", [(q + r.uniform(-5, 5), r.uniform(9, 40), r.uniform(3, 6), r.uniform(1.6, 3)) for q in range(A, B, 13)], "#CFDF9F", .05)
        ground_spots("leaf rotten", [(r.uniform(A, B), r.uniform(-12, 6), r.uniform(.25, .5), r.uniform(.12, .25)) for _ in range(150)], "#A3AE6C", .1, 7)
        canopy("canopy middle", 40, -200, 270, 37, "#A9C784", 5, 5)
        canopy("canopy near", 13, A - 20, B + 20, 26.2, "#8DB26C", 6, 3.2)
        grass_tufts("grass near", [(V((r.uniform(A, B), -14 + r.uniform(-1, 1), -.4)), r.uniform(.9, 1.7)) for _ in range(90)], "#6F9656", 7)

    build_once("c32", construct)
    falling_leaves("leaf fallen", t, lambda s: v * s + 2, 52, "#C9C46A", leaf_timing, 11)
    falling_leaves("leaf fallen green", t + .3, lambda s: v * s + 2, 58, "#93B565", leaf_timing, 7, grain=11, y=(2, 14))
    return {"camera": k, "x": x, "v": v, "ogre": V((ogre, 0, 0)), "farmer": V((farmer, 0, 0)), "scene": 10, "heading": {"ogre": 90, "farmer": 90}}


def background_c53(S, t, house_angle=48.0):
    """Night yard just after the rain. Camera in the yard, the house glowing warm in one window, the indigo ogre entering from the right edge;
    his nose touches the eave at anchor `edge_roof`."""
    scene_lights(S, 18)
    k = place_camera(S, 6.5, 58, 26, .86)
    A = Placement((0, 0), house_angle)
    snout = k.point_val(.535, .5, y=-1)
    p = A(7.5, -1.35)
    goal = (snout.x - p.x, -1 - p.y)
    N = Placement((0, 0), house_angle, goal)
    T = Placement((0, 0), house_angle - 90, goal)

    def construct():
        sky_band("sky low", 900, -40, 92, "#7285B2", 2600, 6)
        _cloud(k, "cloud dissolve", [(.84, .17, .3, .05), (.62, .07, .2, .03), (.2, .06, .26, .035)], "#6E81AF")
        r, g = random.Random(21), MeshBatch()
        for fx, fy, q in ((.71, .11, 1.7), (.93, .08, 1.4), (.79, .25, 1.3), (.55, .16, 1.2), (.97, .27, 1.5)):
            p = k.point_val(fx, fy, y=690)
            g.add_panel(ellipse_points(p.x, p.z, q, q, 690, 8))
        g.build("star", flat_color("#D5DEF2"))
        hills("mountain", 560, [(300, 62, 58), (392, 84, 74), (205, 66, 36)], "#5E719F", shoulder=2.8)
        distant_treeline("forest far", 320, -300, 420, 25, "#51648F", 5, 14, animatic=.45)
        _outer_ground(T, "#3D4F7C")
        crescent_field("field", T, "#6C80AC", [.9, .74, .58], "#5F739F", 1.4, "#4A5C87", "#3F5079", 1.2)
        MeshBatch(T).add_strip([(-14, y, .04) for y in range(-45, 46, 5)], [(YARD[1] - 1.5 * abs(y / 30) ** 4 + .6, y, .04) for y in range(-45, 46, 5)]).build("yard", flat_color("#50638F"))
        house("house", N, "night", lamp_lit=True)
        banana_clump("banana", N(-19.5, 9), 13, "#4F6A83", "#66809A", 3)
        # lamplight falling through the window onto the porch and a patch of yard
        a, w = WINDOW["a"], WINDOW["width"] / 2
        MeshBatch(N).add_panel([(a - w, 4.6, 1.03), (a + w, 4.6, 1.03), (a + w + .7, .05, 1.03), (a - w - .7, .05, 1.03)]).build("streak porch", flat_color("#C9A36A"))
        MeshBatch(N).add_panel([(a - w - 1.0, -.6, .07), (a + w + 1.0, -.6, .07), (a + w + 2.2, -5.6, .07), (a - w - 2.2, -5.6, .07)]).build("streak yard", flat_color("#9C8C7C"))
        q = k.point_val(.4, .955, z=0)
        ground_spots("puddle", [(q.x, q.y, 4.6, 1.7), (q.x + 13, q.y + 2, 2.6, 1.0), (k.point_val(.88, .9, z=0).x, k.point_val(.88, .9, z=0).y, 4.2, 1.6)], "#8FA3CC", .08)
        ground_spots("puddle bright", [(q.x + 1.2, q.y + .2, 1.8, .45)], "#C9A36A", .12)
        grass_tufts("stub stubble", [(T(r.uniform(24, 100), r.uniform(-30, 40), .05), r.uniform(.7, 1.1)) for _ in range(120)], "#8496BE", 3, leaves=3)

    build_once("c53", construct)
    edge_line = N(7.5, -1.35, EAVE_HEIGHT + .1)
    return {"camera": k, "ogre": V((edge_line.x + 4.6, edge_line.y, 0)), "ogre_enter": V((k.point_val(1.12, .5, y=edge_line.y).x, edge_line.y, 0)), "edge_roof": edge_line, "spot_door": N(WINDOW["a"], PORCH_DEPTH, WINDOW["gourd"] + WINDOW["height"] / 2),
            "door": N(DOOR["a"], PORCH_DEPTH, 1), "house": N, "scene": 18, "heading": {"ogre": -90}}


def background_c54(S, t):
    """Inside the kitchen, looking out the propped window. A lantern hangs between the farmer and the window; outside is indigo sky and a low forest edge."""
    scene_lights(S, "c54")
    k = place_camera(S, 9.0, 27, 8.6, 1.51)
    cx = k.point_val(.705, .5, y=3).x
    N = Placement((0, 0), 180, (cx + WINDOW["a"], 3 + PORCH_DEPTH + .5))
    lamp = (k.point_val(.475, .5, y=1.2).x, 1.2, 12.35)

    def construct():
        kitchen("kitchen", N, lamp=lamp, sky_color="#5C70A3", with_stove=False)  # the stove is right behind the farmer, below the frame edge
        lantern("lamp", *lamp, r=.72)
        distant_treeline("edge forest", 100, -60, 90, 11.6, "#465A8A", 5, 3.4, -20, .35)
        ground_slab("field outside", -90, 110, 12, 99, "#8093BD", 0, None, 6)
        distant_treeline("bank outside", 60, -60, 70, 6.4, "#3B4E7C", 8, 2.6, -8, .4)
        p = N(WINDOW["a"] - 1.9, PORCH_DEPTH + 1.7, 5.1)
        bowl("bowl upper table", p, .85)
        # bowl shelf on the wall, near the left edge: the big never-used bowl sits outermost
        x0, y0, z0 = k.point_val(-.03, .5, y=2.6).x, 2.98, 11.45
        MeshBatch().add_box((x0, x0 + 2.75), (y0 - 1.5, y0), (z0 - .22, z0)).build("shelf", flat_color("#A98A5C", "#7E6747"), .05)
        bowl("bowl big", (x0 + 1.55, y0 - .8, z0), .9, ("#C9D6CF", "#9DB0A6"))

    build_once("c54", construct)
    a, w0, w1 = WINDOW["width"] / 2, WINDOW["gourd"], WINDOW["gourd"] + WINDOW["height"]
    yo = 3.0
    return {"camera": k, "farmer": V((k.point_val(.265, .5, y=0).x, 0, PORCH_HEIGHT)), "spot_door": (cx - a, cx + a, w0, w1, yo), "expression": k.point_val(.705 - .055, .66, y=yo + 3.4), "horn": k.point_val(.705 + .02, .45, y=yo + 3.4),
            "ogre_y": yo + 3.4, "target": V(lamp), "table": N(WINDOW["a"], PORCH_DEPTH + 1.7, 5.1), "scene": 16, "scene_outside": 18, "heading": {"farmer": 60, "ogre": 20}}


def background_c65(S, t):
    """In the porch, behind the two, looking out at the silver field. A low moon at 51% across, 34% down; the far bank just above the hat tip."""
    c = scene_lights(S, "c65")
    angle = 46.0
    m = math.tan(math.radians(angle) / 2)
    # pitch the camera down so the far bank (z = 1.1 at y = 109) sits at 50% of the frame height
    k = ShotFrame(S, (0, -21, 10.5), (0, 0, 10.5 - 21 * (9.4 / 130)), angle)
    T = Placement((0, 0), 90)
    N = house_frame(T)
    moon = k.point_val(.51, .34, y=600)
    R = 621 * m * (S.width / S.height) / 9

    def construct():
        sky_band("sky low", 900, -400, 118, "#8597BF", 3000, 5)
        _cloud(k, "cloud", [(.17, .12, .24, .04), (.74, .07, .2, .03)], "#8294BD")
        MeshBatch().add_panel(ellipse_points(moon.x, moon.z, R * 1.5, R * 1.5, 640, 64)).build("halo", flat_color("#93A4C9"))
        MeshBatch().add_panel(ellipse_points(moon.x, moon.z, R, R, 600, 64)).build("moon", flat_color("#FFFFFB"))
        hills("mountain", 560, [(-385, 70, 33), (-300, 48, 18), (330, 60, 22), (420, 85, 40)], "#7588B2", -200, shoulder=2.8)
        distant_treeline("forest", 330, -420, 420, 8.0, "#6B7EA9", 5, 7, -120, .45)
        ground_slab("ground outside", -500, 500, 30, 300, "#6F83AE", -.35)
        crescent_field("field", T, SILVER, [.9, .78, .66, .54], "#C6D3E0", 1.1, "#8FA2C6", "#7A8DB6", 1.1)
        MeshBatch(T).add_strip([(-30, y, .04) for y in range(-45, 46, 5)], [(YARD[1] - 1.5 * abs(y / 30) ** 4 + .6, y, .04) for y in range(-45, 46, 5)]).build("yard", flat_color("#A6B6D2"))
        r = random.Random(4)
        ds = []
        while len(ds) < 130:
            p = V((r.uniform(-60, 60), r.uniform(26, 100), .05))
            if (p.x / 47) ** 2 < .8:
                ds.append((p, r.uniform(.45, .8)))
        grass_tufts("stub stubble", ds, "#B4C3D8", 3, leaves=3)
        for i, (x, y) in enumerate(PALMYRAS):
            palmyra(f"palmyra nut {i}", T(x, y), (23, 19, 25.5)[i], "#4C5F8E", "#4C5F8E", "#3F527F", (0, .07, -.02)[i], i + 2)
        MeshBatch(N).add_box((-26, 26), (0, 6), (0, PORCH_HEIGHT)).build("porch", flat_color("#5E719F", "#4A5C88"), .06)
        x = k.point_val(.035, .5, y=.75).x
        MeshBatch().add_post([(x, .75, 1), (x, .75, 24)], [.5, .44], n=12).build("pillar porch", flat_color("#33436D", "#2A3860"), .06, True)

    build_once("c65", construct)
    yq, yb = 4.4, -1.4
    q, b = k.point_val(.37, .5, y=yq), k.point_val(.78, .5, y=yb)
    return {"camera": k, "ogre": V((q.x, yq, 0)), "farmer": V((b.x, yb, PORCH_HEIGHT)), "porch": (0.0, PORCH_HEIGHT), "moon": moon, "moon_above_ogre": k.point_val(.51, .34, y=yq), "moon_r": R * (yq + 21) / 621,
            "field_pointing": k.point_val(.6, .62, y=yq), "shade": c["shade"], "scene": "c65", "heading": {"ogre": 180, "farmer": 180}}


# ───────────────────────── the whole village from above (for the map sheet)
def village_from_above(S):
    """The village built to the exact numbers, camera looking steeply down from the south. Returns the camera for placing labels."""
    S.sky_color("#E9DFC2")
    S.sun((.5, -.6, .7))
    k = ShotFrame(S, (205, -330, 420), (205, 12, 0), 30)
    solids.LINE_THICKNESS[0] = 4

    def construct():
        T = Placement()
        ground_slab("ground", -400, 900, -400, 700, "#D9CFA3", -1)
        rd = random.Random(2)
        MeshBatch(T).add_strip([(-14, y, .3) for y in range(-45, 46, 5)], [(YARD[1], y, .3) for y in range(-45, 46, 5)]).build("yard", flat_color("#E9DDBB"))
        crescent_field("field", T, "#C8B092", [.93, .8, .67, .54, .41], "#B1967A", 2.4, "#A7AE74", "#808A58", 1.4, .2)
        house("house", house_frame(T), "day", outline=.05)
        for i, (x, y) in enumerate(PALMYRAS):
            palmyra(f"palmyra nut {i}", V((x, y, 0)), 32, "#8A7A5C", "#7E9A58", "#667F48", .08 if i == 1 else 0, i, 1.1)
        A = [(STREAM[0] + 7 * math.sin(y * .03), y, -.6) for y in range(-400, 500, 10)]
        MeshBatch().add_strip([(x - 5, y, z) for x, y, z in A], [(x + 23, y, z) for x, y, z in A]).build("shore sand", flat_color("#EFE5C6"))
        MeshBatch().add_strip([(x, y, z + .3) for x, y, z in A], [(x + STREAM[1] - STREAM[0], y, z + .3) for x, y, z in A]).build("stream", flat_color("#8CC7BC"))
        g, (cx, cy) = MeshBatch(), BAMBOO_BRIDGE
        g.add_post([(cx - 17, cy, 3), (cx, cy, 1.6), (cx + 17, cy, 3)], [2.0, 2.0, 2.0], step_size=5)
        for x in (-15, -8, 0, 8, 15):
            g.add_post([(cx + x, cy - 2.4, -1), (cx + x, cy - 2.4, 8)], [.5, .5])
        g.add_post([(cx - 17, cy - 2.4, 8.5), (cx, cy - 2.4, 7), (cx + 17, cy - 2.4, 8.5)], [.5, .5, .5], step_size=5)
        g.build("bridge bamboo", flat_color("#C9AB6E", "#A1854F"), .06, True)
        g = MeshBatch()  # market stalls
        for x, y in ((134, 14), (150, 20), (166, 13), (139, -14), (157, -18)):
            g.add_loops([[(x + a, y - 6, 5.5), (x + a, y, 10), (x + a, y + 6, 5.5)] for a in (-7, 7)])
        g.build("stall market", flat_color("#C9BC9A", "#A3977C"), .06)
        trunk, canopies, dark_ones = MeshBatch(), [], []
        while len(canopies) < 120:
            x, y = rd.uniform(*FOREST), rd.uniform(-120, 170)
            if abs(y - 2) > 13 and math.hypot(x - MANGO_TREE[0], y - MANGO_TREE[1]) > 24:
                (canopies if rd.random() < .72 else dark_ones).append((x, y, rd.uniform(6, 10)))
        for item_name, ds, swatch in (("canopy", canopies, ("#A9C784", "#8DB26C")), ("canopy deep", dark_ones, ("#93B66F", "#789C58"))):
            g = MeshBatch()
            for x, y, r in ds:
                trunk.add_post([(x, y, 0), (x, y, 18)], [1.1, .9], n=8)
                g.add_loops([[(x + r * math.sin(a) * math.cos(2 * math.pi * j / 14), y + r * math.sin(a) * math.sin(2 * math.pi * j / 14), 22 + r * .8 * math.cos(a)) for j in range(14)] for a in [.05 + 3.04 * q / 8 for q in range(9)]])
            g.build(item_name, flat_color(*swatch), .05, True)
        trunk.build("trunk", flat_color("#F4F0DF", "#D3D6BD"))
        mango_tree("mango", *MANGO_TREE, outline=.05, fruits=0)
        ellipsoid("canopy mango", V((MANGO_TREE[0] + 2, MANGO_TREE[1] + 3, 30)), (17, 15, 9), flat_color("#6E9A55", "#547D45"), outline=.06)
        for i, (x, y, r, h) in enumerate(((396, 24, 34, 74), (424, -34, 24, 48), (430, 66, 30, 60), (364, 84, 17, 32))):
            MeshBatch().add_loops([[(x + r * q * math.cos(2 * math.pi * j / 26), y + r * q * math.sin(2 * math.pi * j / 26), h * z) for j in range(26)] for q, z in ((1.05, 0), (1, .3), (.93, .6), (.76, .85), (.45, .97), (.05, 1))]).build(f"mountain {i}", flat_color("#B9A3BE", "#957F9F"), .06, True)
        hx, hy = CAVE
        ellipsoid("cave", V((hx - 1, hy - 8, 6)), (7, 4, 9), flat_color("#5E4F6C"), outline=0)
        for i, (x, y) in enumerate(((-34, 40), (-40, -30), (-22, 62), (118, 66), (112, -70))):
            bamboo_clump(f"bamboo {i}", x, y, 26, "#7E9160", "#667449", i, 8)

    build_once("village", construct)
    return k
