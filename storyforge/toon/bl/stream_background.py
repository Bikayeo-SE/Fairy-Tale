"""The film's stream, twice: low (scene 5: c17–c20) and full with the sagging bamboo bridge (scene 14: c43–c45). Runs in Blender.

The stream flows along the y axis, the bamboo bridge crosses along x: on the left the way home, on the right the forest, exactly as on the village map.
All heights are measured from the STREAM BED (z = 0): old water mark at 3, bridge deck 7 at both ends, 4.2 in the middle, bank top 6.4. Scene 5 takes
its origin in the middle of the fish pool, the bridge `BRIDGE_DISTANCE` units away; scene 14 takes its origin at the middle of the bridge. The water is not an
opaque sheet of paint: ground below water level switches by itself to two shades of blue by depth (the material node reads z), so changing `level` really
raises the water, the waterline follows the bank by itself, and the fish and the ogre's legs in the water stay clearly visible.
"""

import math
import random

import bpy
from solids import V, build_mesh, lin
from timing import clamp, smooth_step, time_marks
from village import (
    SCENE_LOOKS,
    MeshBatch,
    Placement,
    ShotFrame,
    _cloud,
    _foliage_outline,
    build_once,
    flat_color,
    grass_tufts,
    hills,
    house,
    place_camera,
    scene_lights,
    sky_band,
)

WATER_MARK = 3.0  # old water mark, also the water level of scene 14
LOW_WATER = -.16  # water level of the fish pool
BRIDGE_DISTANCE = 62.0
BRIDGE_HALF, BRIDGE_END_HEIGHT, BRIDGE_MID_HEIGHT = 17.0, 7.0, 4.2  # half the bridge length, deck height at the ends, and in the middle when the farmer is standing there
HANDRAIL_HEIGHT = 3.5  # handrail height above the deck
LANDING = (14.6, 6.0, 4.3)  # flat spot on the right bank, where the ogre squats in c20

BANK_COLOR, GRASS, BANK_SOIL, WATER_MARK_COLOR = "#F0E2C4", "#A9C088", "#DCC79B", "#BBA479"
WATER = {"handle": ("#A5DDD2", "#5FB3A8"), "deep": ("#9AD2C8", "#74B9AF")}


# ───────────────────────── land and water
def _streambed_center(y):
    """Stream centerline gently winding, past the bridge it bends right into the forest."""
    return 1.1 * math.sin(y * .05 + .4) - .43 + (.012 * max(0.0, y - 85) ** 1.7 if y > 85 else 0)


def ground_z(x, y):
    """Ground height at (x, y), scene 5 coordinates."""
    u = x - _streambed_center(y)
    a = abs(u) + .55 * math.sin(y * .23 + (2 if u > 0 else 0)) + .18 * math.sin(y * .47 + u * .1)
    z = 3.0 * smooth_step((a - 7.6) / 5.2) + 3.4 * smooth_step((a - 11.2) / 5.4) + .375
    r = math.hypot(x, y)
    if r < 12:  # the ground dips gradually around the pool, so a hand's rise in water widens the pool by a fathom
        g = math.atan2(y, x)
        q = r * (1 + .018 * math.sin(2 * g + 1) + .012 * math.sin(3 * g))
        z -= .05 * max(0.0, 11.0 - max(q, 3.5)) + 1.75 * max(0.0, 1 - (q / 3.65) ** 3.2)
    k = smooth_step(1.9 - math.hypot((x - LANDING[0] - .6) / 4.2, (y - LANDING[1]) / 5.0) * 1.35)  # landing: the ground sat on and trampled flat
    return z + (LANDING[2] - z) * k if u > 0 else z


_scene_materials = {}


def _stream_material(place_id):
    """Ground color changing with height: sand, old water mark, bank, grass; below water level two shades of blue. Returns (material, water-level node)."""
    if place_id in _scene_materials:
        return _scene_materials[place_id]
    m = bpy.data.materials.new("ground stream " + place_id)
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()
    out, e, g, t = (n.new("ShaderNode" + x) for x in ("OutputMaterial", "Emission", "NewGeometry", "SeparateXYZ"))
    l.new(g.outputs["Position"], t.inputs[0])

    def math_node(operation_name, a, b):
        q = n.new("ShaderNodeMath")
        q.operation = operation_name
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                q.inputs[i].default_value = v
            else:
                l.new(v, q.inputs[i])
        return q.outputs[0]

    def picked(k, a, b):
        q = n.new("ShaderNodeMix")
        q.data_type = "RGBA"
        enter = [x for x in q.inputs if x.enabled]
        l.new(k, enter[0])
        for s, v in zip(enter[1:], (a, b)):
            if isinstance(v, str):
                s.default_value = (*lin(v), 1)
            else:
                l.new(v, s)
        return next(x for x in q.outputs if x.enabled)

    # grass edge and water mark wobble slightly with position, not ruler-straight
    run = math_node("ADD", math_node("MULTIPLY", math_node("SINE", math_node("ADD", math_node("MULTIPLY", t.outputs[1], .5), t.outputs[0]), 0), .09), math_node("MULTIPLY", math_node("SINE", math_node("MULTIPLY", t.outputs[1], 1.13), 0), .06))
    z, zr = t.outputs[2], math_node("ADD", t.outputs[2], run)
    level = n.new("ShaderNodeValue")
    x = picked(math_node("GREATER_THAN", zr, WATER_MARK - .22), BANK_COLOR, WATER_MARK_COLOR)
    x = picked(math_node("GREATER_THAN", zr, WATER_MARK + .12), x, BANK_SOIL)
    x = picked(math_node("GREATER_THAN", math_node("ADD", zr, run), 5.0), x, GRASS)
    shallow, beyond = WATER["handle" if place_id == "c5" else "deep"]
    x = picked(math_node("LESS_THAN", z, level.outputs[0]), x, shallow)
    x = picked(math_node("LESS_THAN", z, math_node("SUBTRACT", level.outputs[0], .5 if place_id == "c5" else 1.5)), x, beyond)
    l.new(x, e.inputs[0])
    l.new(e.outputs[0], out.inputs[0])
    _scene_materials[place_id] = (m, level)
    return _scene_materials[place_id]


def _clear_material(swatch, opacity):
    """Transparent color: `opacity` 0..1 is the opacity."""
    k = (swatch, opacity)
    if k in _scene_materials:
        return _scene_materials[k]
    m = _scene_materials[k] = bpy.data.materials.new(f"glass {swatch} {opacity}")
    m.use_nodes = True
    m.surface_render_method = "BLENDED"
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()
    o, x, t, e = (n.new("ShaderNode" + q) for q in ("OutputMaterial", "MixShader", "BsdfTransparent", "Emission"))
    e.inputs[0].default_value = (*lin(swatch), 1)
    x.inputs[0].default_value = opacity
    l.new(t.outputs[0], x.inputs[1]); l.new(e.outputs[0], x.inputs[2]); l.new(x.outputs[0], o.inputs[0])
    return m


def _spaced(a, b, n, handback=1.0):
    return [a + (b - a) * (i / n) ** handback for i in range(n + 1)]


def _stream_ground(place_id, dy, y0, y1):
    """Ground mesh; `dy`: the shot's origin is at y = dy in scene 5 coordinates. Dense on the stream bed and around the pool."""
    X = _spaced(-300, -28, 9) + _spaced(-26, -5, 60) + _spaced(-4.8, 4.8, 64) + _spaced(5, 26, 60) + _spaced(28, 300, 9)
    Y = _spaced(y0, -5, max(1, round((-5 - y0) / .5))) + _spaced(-4.8, 4.8, 64) + _spaced(5.1, 24, 44) if y0 < 0 else [y0]
    Y += _spaced(Y[-1] + .8, y1, 120, 1.7)
    d = [V((x, y - dy, ground_z(x, y))) for y in Y for x in X]
    w = len(X)
    build_mesh("ground stream", d, [(j * w + i, j * w + i + 1, (j + 1) * w + i + 1, (j + 1) * w + i) for j in range(len(Y) - 1) for i in range(w - 1)], _stream_material(place_id)[0], 0, False)


def water_surface(item_name, z, opacity, swatch="#CFF0E8", half=60.0, y0=-60.0, y1=300.0):
    """Water surface: one very faint clear sheet lying flat at level `z`."""
    build_mesh(item_name, [V((-half, y0, z)), V((half, y0, z)), V((half, y1, z)), V((-half, y1, z))], [(0, 1, 2, 3)], _clear_material(swatch, opacity), 0, False)


def ripples(item_name, x, y, z, t, r0=1.0, r1=4.0, math_node=3, period=1.6, thick=.16, swatch="#E9FAF5", kitchen=1.0, start=0.0, until=1e9):
    """Ripples spreading around (x, y): `math_node` rings, each going from `r0` to `r1` in `period` seconds while thinning. New rings are born only within
    `start`..`until`."""
    g, n = MeshBatch(), 56
    for i in range(math_node):
        q = (t - start) / period + i / math_node
        u = q % 1
        born_at = t - u * period
        w = thick * (1 - u) ** .8 * smooth_step(u / .12) if start <= born_at <= until else 0.0
        r = r0 + (r1 - r0) * (1 - (1 - u) ** 1.6)
        A, B = [], []
        for k in range(n + 1):
            a = 2 * math.pi * k / n
            h = w * (.55 + .45 * math.sin(2 * a + i * 2.1 + 1))
            A.append((x + (r - h) * math.cos(a), y + (r - h) * math.sin(a) * kitchen, z + .03 + i * .004))
            B.append((x + (r + h) * math.cos(a), y + (r + h) * math.sin(a) * kitchen, z + .03 + i * .004))
        g.add_strip(A, B)
    g.build(item_name, flat_color(swatch))


def sparkles(item_name, ds, z, t, swatch="#E9FAF5", grain=1):
    """Sparkling sun dashes on the water: ds = [(x, y, length)], each dash breathing at its own rhythm."""
    r, g = random.Random(grain), MeshBatch()
    for i, (x, y, L) in enumerate(ds):
        p = r.uniform(0, 6)
        k = L * (.55 + .45 * math.sin(1.7 * t + p))
        w, dx = .035 * L ** .5 * r.uniform(.8, 1.5), .25 * math.sin(.9 * t + p)
        g.add_panel([(x + dx - k, y, z + .02), (x + dx - k * .4, y - w, z + .02), (x + dx + k * .5, y - w * .8, z + .02), (x + dx + k, y, z + .02), (x + dx + k * .4, y + w, z + .02), (x + dx - k * .5, y + w * .8, z + .02)])
    g.build(item_name, flat_color(swatch))


def _pebbles(item_name, ds, dy, swatch, outline, grain=1):
    """Flat round pebbles lying on the ground: ds = [(x, y, r)] in scene 5 coordinates."""
    r, g, n = random.Random(grain), MeshBatch(), 14
    for x, y, R in ds:
        a, b, c, z = R, R * r.uniform(.62, .85), R * r.uniform(.4, .55), ground_z(x, y)
        q = r.uniform(-.6, .6)
        loop = []
        for h in (0, .5, .85, 1):
            k = math.sqrt(1 - (h * .985) ** 2)
            loop.append([(x + k * (a * math.cos(2 * math.pi * j / n) * math.cos(q) - b * math.sin(2 * math.pi * j / n) * math.sin(q)),
                          y - dy + k * (a * math.cos(2 * math.pi * j / n) * math.sin(q) + b * math.sin(2 * math.pi * j / n) * math.cos(q)), z - .05 + c * h) for j in range(n)])
        g.add_loops(loop)
    g.build(item_name, flat_color(*swatch), outline, True)


def _scatter_pebbles(dy, outline):
    r, A, B, C = random.Random(31), [], [], []
    while len(A) + len(B) < 120:
        y = r.uniform(-16, 70)
        x = _streambed_center(y) + r.uniform(-9, 9)
        if math.hypot(x, y) > 4.6 and not (3 < x < 11 and -4 < y < 20 and r.random() < .75):
            (A if r.random() < .6 else B).append((x, y, r.choice((.18, .22, .3, .36, .5, .72))))
    for k in range(17):  # ring of pebbles around the pool: where last year's eddy piled them up
        a = 2 * math.pi * k / 17 + r.uniform(-.12, .12)
        C.append(((4.05 + r.uniform(-.1, .55)) * math.cos(a), (4.05 + r.uniform(-.1, .55)) * math.sin(a), r.uniform(.2, .48)))
    _pebbles("pebble", A + C[::2], dy, ("#D9CDB6", "#B9AC95"), outline, 3)
    _pebbles("pebble grey", B + C[1::2], dy, ("#BFC4BA", "#9CA39B"), outline, 4)


# ───────────────────────── bamboo bridge
def deck_height(x, load_x=0.0, weight=1.0):
    """Bridge deck height at x (origin mid-bridge) with a person standing at `load_x`. With no one on it the middle rises 0.45 units."""
    a, t = clamp(x, -BRIDGE_HALF, BRIDGE_HALF), clamp(load_x, -BRIDGE_HALF + .5, BRIDGE_HALF - .5)
    z = BRIDGE_MID_HEIGHT + .45 + (BRIDGE_END_HEIGHT - BRIDGE_MID_HEIGHT - .45) * (a / BRIDGE_HALF) ** 2
    b = min((a + BRIDGE_HALF) / (t + BRIDGE_HALF), (BRIDGE_HALF - a) / (BRIDGE_HALF - t))
    return z - weight * .45 * (1 - (t / BRIDGE_HALF) ** 2) * math.sin(math.pi / 2 * b) ** 1.3


def bamboo_bridge(item_name, load_x=0.0, weight=1.0, dy=0.0, outline=.06, swatch=("#D2B677", "#A98C52"), slats=("#BFA061", "#94783F")):
    """Bamboo bridge: five lengthwise poles as the deck, cross battens, crossed stakes driven into the stream bed, a handrail on ONE side (the far side
    from the camera) so it does not cover the farmer."""
    H = lambda x: deck_height(x, load_x, weight)
    N = 26
    X = [-BRIDGE_HALF - .5 + (2 * BRIDGE_HALF + 1.0) * i / N for i in range(N + 1)]
    f = lambda x: V((x, dy, H(x)))
    g = MeshBatch()
    for i, y in enumerate((-.95, -.47, 0, .47, .95)):
        g.add_post([f(x) + V((0, y, -.2)) for x in X], [.25 + .02 * (i % 2)] * len(X), n=8)
    g.build(item_name + "·floor", flat_color(*swatch), outline * .6, True)
    g = MeshBatch()
    for i in range(24):  # cross battens lashing the deck
        x = -BRIDGE_HALF + .7 + (2 * BRIDGE_HALF - 1.4) * i / 23
        g.add_box((x - .1, x + .1), (dy - 1.32, dy + 1.32), (H(x) + .0, H(x) + .12))
    g.build(item_name + "·trim", flat_color(*slats), outline * .7)
    g, h = MeshBatch(), MeshBatch()
    STAKES = (-16.9, -8.3, 0, 8.3, 16.9)
    for x in STAKES:
        z0 = ground_z(x, dy or BRIDGE_DISTANCE) - 1
        top = H(x) + HANDRAIL_HEIGHT
        g.add_post([(x, dy + 1.45, z0), (x, dy + 1.35, top + .45)], [.27, .22], n=10)  # tall stakes holding the handrail
        g.add_post([(x, dy - 1.5, z0), (x, dy - 1.25, H(x) - .1)], [.25, .23], n=10)
        g.add_post([(x, dy - 1.6, H(x) - .62), (x, dy + 1.7, H(x) - .62)], [.17, .17], n=8)
        for y, z in ((1.36, top - .02), (1.38, H(x) - .5), (-1.28, H(x) - .5)):  # lashing knots
            for e in (-.13, .05):
                h.add_post([(x, dy + y, z + e), (x, dy + y, z + e + .1)], [.31, .31], n=10)
    for x in STAKES:  # bamboo nodes
        for z in (1.2, 2.6):
            h.add_post([(x, dy - 1.42, H(x) - .5 - z), (x, dy - 1.42, H(x) - .42 - z)], [.28, .28], n=10)
    g.build(item_name + "·stake", flat_color(*swatch), outline, True)
    h.build(item_name + "·tie", flat_color(*slats), 0, True)
    MeshBatch().add_post([V((x, dy + 1.3, H(x) + HANDRAIL_HEIGHT + .05 * math.sin(x * 1.9))) for x in X], [.2] * len(X), n=9).build(item_name + "·rail", flat_color(*swatch), outline, True)


# ───────────────────────── the ogre's jar
JAR_PROFILE = ((0, 1.25), (.25, 1.6), (1.3, 2.35), (2.6, 2.7), (3.9, 2.45), (4.9, 1.85), (5.3, 1.65), (5.75, 1.9), (5.95, 1.9), (5.95, 1.62), (5.3, 1.4), (4.6, 1.6), (2.6, 2.3), (.7, 1.6), (.5, .1))


def ogre_jar(item_name, center, axis=(0, 0, 1), thick=0.0, outline=.08, k=1.0, swatch=("#B98A5E", "#8F6644"), water="#8CCFC4"):
    """The ogre's only jar (6 units tall, 5.4 wide; mouth 3.2 wide). `center`: center of the BOTTOM, `axis`: direction from bottom to mouth, `thick` 0..1
    water level.

    The water surface stays level even when the jar tilts. Returns {"mouth": center of the mouth, "fresh": lowest point of the rim, where water spills,
    "axis", "belly"}."""
    z = V(axis).normalized()
    u = V((0, 1, 0)).cross(z)
    u = u.normalized() if u.length > .05 else V((1, 0, 0))
    w, n, o = z.cross(u), 36, V(center)
    P = lambda h, r, a: o + (z * h + (u * math.cos(a) + w * math.sin(a)) * r) * k
    loop = [[P(h, r, 2 * math.pi * j / n) for j in range(n)] for h, r in JAR_PROFILE]
    ring_faces = lambda d: [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(d - 1) for j in range(n)]
    build_mesh(item_name, [p for v in loop[:10] for p in v], [*ring_faces(10), tuple(range(n))[::-1]], flat_color(*swatch), outline)  # closed bottom, open mouth
    build_mesh(item_name + "·inner", [p for v in loop[9:] for p in v], ring_faces(len(loop) - 9), flat_color("#5E4030"), 0)
    length = MeshBatch()
    for h0, h1 in ((3.55, 3.75), (3.95, 4.08)):  # two ridges around the jar's shoulder
        R = lambda h: 2.7 - (h - 2.6) ** 2 * .165 + .06
        length.add_loops([[tuple(P(h, R(h), 2 * math.pi * j / n)) for j in range(n)] for h in (h0, h1)])
    length.build(item_name + "·ridge", flat_color(swatch[1]))
    if thick > 0:
        c = o + z * (.7 + 4.75 * clamp(thick)) * k
        r = 1.36 + .9 * math.sin(math.pi * clamp(.12 + .8 * (1 - thick)))
        tilt = max(.3, z.z)
        r *= z.z > .42  # tilted too far, the water surface inside the jar is no longer visible from outside
        D = []
        for j in range(n):
            a = 2 * math.pi * j / n
            q = u * math.cos(a) * r + w * math.sin(a) * r
            D.append(c + q + z * (-(q.z) / tilt))
        build_mesh(item_name + "·water", D, [tuple(range(n))], flat_color(water), 0, False)
    rim_arc = [P(5.95, 1.8, 2 * math.pi * j / n) for j in range(n)]
    return {"mouth": o + z * 5.95 * k, "fresh": min(rim_arc, key=lambda p: p.z), "axis": z, "belly": o + z * 2.6 * k}


# ───────────────────────── shared distant scenery
def tapered_treeline(item_name, y, x0, x1, height, swatch, grain=1, hump=6.0, leg=-3.0, animatic=.35):
    """Like `distant_treeline` but both ends of the treeline taper down to the ground instead of being cut vertically."""
    P = [(x, leg + (z - leg) * min(1, (max(0, x - x0) / (2.2 * height)) ** .5, (max(0, x1 - x) / (2.2 * height)) ** .5)) for x, z in _foliage_outline(x0, x1, height, hump, animatic, grain)]
    MeshBatch().add_strip([(x, y, leg) for x, z in P], [(x, y, max(leg, z)) for x, z in P]).build(item_name, flat_color(swatch))


def _far_view(place_id, dy, k):
    """Sky, hills, on the left stubble and the village bamboo hedge, on the right the cajuput forest."""
    sky_color = ("#DDF0E6", "#B9DDCF", "#A5CFBE") if place_id == "c5" else ("#FAF7E6", "#D9E3CD", "#BFD1B9")
    sky_band("sky low", 900, -40, 74, sky_color[0], 2600, 5)
    hills("hill far", 520 - dy, [(-430, 160, 34), (-230, 130, 24), (40, 180, 20), (300, 150, 38), (470, 160, 30)], sky_color[1])
    tapered_treeline("hedge far", 300 - dy, -420, 60, 19, sky_color[2], 4, 9, animatic=.45)
    tapered_treeline("forest far", 280 - dy, 10, 460, 44, sky_color[2], 8, 15, animatic=.4)


def _bank_grass(dy, y0, y1, math_node, swatch, grain=5, outline=0.0, keep_clear=()):
    """Grass growing on the edge of the bank."""
    r, ds = random.Random(grain), []
    while len(ds) < math_node:
        y = y0 + (y1 - y0) * r.random() ** 1.4
        x = _streambed_center(y) + r.choice((-1, 1)) * r.uniform(15.6, 22)
        if ground_z(x, y) > 5.4 and all(math.hypot(x - a, y - b) > c for a, b, c in keep_clear):
            ds.append((V((x, y - dy, ground_z(x, y) - .1)), r.uniform(1.0, 2.2)))
    ds.sort(key=lambda q: -q[0].y)
    grass_tufts("grass bank", ds, swatch, grain, outline, 6)


def _build_scene5(for_c17=False):
    _stream_ground("c5", 0, -40, 330)
    _scatter_pebbles(0, .035)
    _bank_grass(0, -14, 95, 120, "#8FAE72", keep_clear=((LANDING[0], LANDING[1], 6),))
    if not for_c17:
        _near_bank_grass()


def _near_bank_grass():
    r = random.Random(17)
    grass_tufts("grass dry inner stream", [(V((x, y, ground_z(x, y) - .05)), r.uniform(.6, 1.1)) for x, y in ((-7.6, 5), (-8.4, 9), (8.9, -2.4), (-8.0, -3.5), (9.4, 14), (-7.7, 17))], "#B9B07C", 6, 0, 5)


def _water_scene5(level, t, opacity=.07):
    _stream_material("c5")[1].outputs[0].default_value = level
    water_surface("face water", level, opacity)


def pool_radius(level):
    """How far the pool spreads (radius) when the water level is `level`."""
    r = 2.0
    while r < 13 and ground_z(-r, 0) < level:
        r += .05
    return r


# ───────────────────────── background per shot
def background_c17(S, t, level=LOW_WATER):
    """Looking straight down at the round pool in the middle of the dry stream bed. Anchors: `fish` (swim center, in the water), `fish_r` (swim circle radius),
    `region_r` (pool radius), `level` (water level), `deep` (bottom); top of frame is +y."""
    scene_lights(S, 5)
    k = ShotFrame(S, (0, -1.2, 46), (0, 0, 0), 2 * math.degrees(math.atan(6.0 / 46)))
    build_once("c17", _build_scene5, True)
    _water_scene5(level, t)
    sparkles("glint sparkle", [(-1.9, 1.9, .55), (-1.3, 2.25, .3), (1.8, -2.1, .4)], level, t)
    return {"camera": k, "fish": V((0, 0, level - .45)), "fish_r": 1.7, "region_r": pool_radius(level), "level": level, "deep": ground_z(0, 0), "scene": 5, "heading": {}}


def background_c18(S, t, level=LOW_WATER):
    """Low camera close to the stream bed: fish pool front left, the ogre bringing the jar in from the far right. Anchors: `ogre` (where it stops short),
    `ogre_enter`, `fish`, `fish_r`, `level` (water level), `ground(x, y)`."""
    scene_lights(S, 5)
    k = ShotFrame(S, (-.5, -29, 6.2), (3.6, 6, 7.75), 37.5)

    def construct():
        _build_scene5()
        _far_view("c5", 0, k)
        _cloud(k, "cloud", [(.12, .2, .2, .035), (.78, .12, .22, .04)], "#E6F5EE")
        bamboo_bridge("bridge", 0, 0, BRIDGE_DISTANCE, outline=.05)

    build_once("c18", construct)
    _water_scene5(level, t)
    sparkles("glint sparkle", [(-1.6, 1.8, .7), (1.7, -1.2, .5)], level, t)
    return {"camera": k, "ogre": V((9.4, 10.5, ground_z(9.4, 10.5))), "ogre_enter": V((20, 13, 1.2)), "fish": V((-.6, -.5, level - .32)), "fish_r": 1.5, "level": level, "ground": ground_z, "scene": 5, "heading": {"ogre": -62}}


def background_c19(S, t, level=None):
    """Following the hips, camera level with the jar mouth. The water rises from the pool to near the ogre's feet (2.2–4.4 seconds, or pass `level`).

    Anchors: `ogre` (where it kneels, right of the pool), `fish`, `falling` (where the water hits the pool surface, 3 units from the fish), `jar` (center of the jar
    bottom while pouring), `region_r`, `level` (water level)."""
    if level is None:
        level = time_marks(t, [(2.1, LOW_WATER), (4.5, .22)])
    scene_lights(S, 5)
    k = ShotFrame(S, (1.6, -35, 7.4), (2.7, 0, 8.2), 35.5)

    def construct():
        _build_scene5()
        _far_view("c5", 0, k)
        _cloud(k, "cloud", [(.1, .14, .2, .035), (.4, .24, .18, .03)], "#E6F5EE")
        bamboo_bridge("bridge", 0, 0, BRIDGE_DISTANCE, outline=.05)

    build_once("c19", construct)
    _water_scene5(level, t)
    sparkles("glint sparkle", [(-2.2, 1.6, .6), (-1.0, -2.2, .5)], level, t)
    return {"camera": k, "ogre": V((8.4, 1.4, ground_z(8.4, 1.4))), "fish": V((-1.7, -.6, level - .3)), "fish_r": .8, "falling": V((1.5, -.2, level)), "jar": V((5.6, -.6, 5.6)), "region_r": pool_radius(level),
            "level": level, "ground": ground_z, "scene": 5, "heading": {"ogre": -72}}


def background_c20(S, t, level=WATER_MARK):
    """Looking down at a slant from high up: the whole reach of stream full to exactly the old mark. Anchors: `ogre` (squatting at the landing on the right
    bank), `fish`, `fish_r` (wide swim circle), `jar` (empty jar lying tilted), `jar_axis`."""
    scene_lights(S, 5)
    k = ShotFrame(S, (1.4, -36, 44), (4.2, 6.6, 3.6), 30.5)
    build_once("c20", _build_scene5)
    _water_scene5(level, t)
    sparkles("glint sparkle", [(-7.5, 7, 1.3), (-6, 7.9, .7), (3.4, -6.5, 1.2), (-8, -5.5, .8), (5.5, 9.5, .9), (1.5, 12, 1.2)], level, t)
    return {"camera": k, "ogre": V(LANDING), "fish": V((-1.6, 1.6, level - .3)), "fish_r": 3.6, "jar": V((17.3, -1.2, ground_z(17.3, -1.2) + 2.5)), "jar_axis": (-.62, -.75, .22), "level": level, "ground": ground_z, "scene": 5, "heading": {"ogre": -50}}


def _build_scene14(k, place_id):
    dy = BRIDGE_DISTANCE
    _stream_ground("c14", dy, 24, 330)
    _far_view("c14", dy, k)
    _bank_grass(dy, 52, 180, 130, "#94AE78", 9, keep_clear=((-18, BRIDGE_DISTANCE, 5), (18, BRIDGE_DISTANCE, 5)))
    r = random.Random(6)
    ds = []
    for _ in range(170):  # stubble on the left: a freshly harvested field
        x, y = r.uniform(-120, -24), r.uniform(74, 190)
        ds.append((V((x, y - dy, ground_z(x, y) - .1)), r.uniform(.8, 1.4)))
    ds.sort(key=lambda q: -q[0].y)
    MeshBatch().add_strip([(x, 74 - dy, 6.85) for x in (-200, -21)], [(x, 200 - dy, 6.85) for x in (-200, -21)]).build("field harvested", flat_color("#E4D092"))
    grass_tufts("stub stubble", ds, "#C6AC63", 3, leaves=3)
    # tiny roof among banana clumps and the bamboo hedge: emerging gradually from the left edge
    A = Placement((0, 0), 26, (-57.5, 105))
    house("house far", lambda a, b, z=0.0: V((*(A(a * .5, b * .5).xy), 6.7 + z * .5)), "day", outline=.05, jar=False)
    tapered_treeline("hedge house", 135, -190, -30, 25, "#A9C19A", 12, 6, animatic=.55, leg=5)
    tapered_treeline("forest near", 96, 27, 210, 34, "#A8C396", 14, 8, animatic=.45, leg=4)
    tapered_treeline("bush forest", 70, 24, 190, 15, "#93B27D", 15, 5, animatic=.5, leg=4)


def _water_scene14(t, ogre_x, ogre_y, v=0.0, opacity=.42):
    _stream_material("c14")[1].outputs[0].default_value = WATER_MARK
    water_surface("face water", WATER_MARK, opacity, "#A6DACF", y0=-38, y1=260)
    r = random.Random(23)
    sparkles("glint sparkle", [(r.uniform(-11, 11), y + r.uniform(-1, 1), .5 + .012 * y + r.uniform(0, .7)) for y in (-14, -11, -8, -6, 9, 13, 17, 22, 28, 35, 43, 52)], WATER_MARK, t)
    if ogre_x is not None:
        ripples("ripple ogre", ogre_x + .25 * v, ogre_y, WATER_MARK, t, 3.9, 7.2 if v else 6.2, 3, 1.5 if v else 2.4, .17, kitchen=.8)


def background_c43(S, t, v=3.6, farmer_x=11.6):
    """Two walking LEFT at `v` units/second; the farmer on the bridge, the ogre wading alongside behind, camera tracking with them, the roof emerging
    on the left.

    Anchors: `farmer` (already at deck height), `ogre` (standing on the stream bed z = 0), `eye_bridge(x)` deck height right now, `x` (distance covered, negative), `v`."""
    scene_lights(S, 14)
    x = -v * t
    k = place_camera(S, 10.5, 50, 20.6, 1.0, 5.2 + x)
    build_once("c43", _build_scene14, k, "c43")
    xb, xq = farmer_x + x, farmer_x - 8.0 + x
    bamboo_bridge("bridge", xb)
    _water_scene14(t, xq, 7.3, -v)
    H = lambda q: deck_height(q, xb)
    return {"camera": k, "x": x, "v": v, "farmer": V((xb, 0, H(xb))), "ogre": V((xq, 7.3, 0)), "eye_bridge": H, "arm_hold": lambda q: V((q, 1.3, H(q) + HANDRAIL_HEIGHT)), "level": WATER_MARK, "scene": 14, "heading": {"farmer": -90, "ogre": -90}}


def background_c44(S, t, ogre_x=4.15):
    """The ogre's face filling the frame, head on, symmetrical; the handrail crosses under its chin. Anchors: `ogre` (standing on the stream bed, behind
    the bridge), `expression` (face spot), `eye_bridge`."""
    scene_lights(S, 14)
    k = ShotFrame(S, (ogre_x, -26, 12.6), (ogre_x, 6.2, 13.0), 20.5)
    build_once("c44", _build_scene14, k, "c44")
    bamboo_bridge("bridge", -4.2)
    _water_scene14(t, ogre_x, 6.2)
    return {"camera": k, "ogre": V((ogre_x, 6.2, 0)), "expression": V((ogre_x, 3.6, 13)), "eye_bridge": lambda q: deck_height(q, -4.2), "level": WATER_MARK, "scene": 14, "heading": {"ogre": 0}}


def background_c45(S, t, farmer_x=-4.2, ogre_x=4.6):
    """Two faces level with each other, a bridge post standing between them (x = 0), lower right corner empty for the cover image.

    Anchors: `farmer` (on the deck), `ogre` (stream bed, behind the bridge), `post` (top of the middle post), `eye_bridge(x)`, `arm_hold(x)` (handrail)."""
    scene_lights(S, 14)
    k = ShotFrame(S, (.6, -44, 11.6), (.6, 0, 10.7), 20.6)
    build_once("c45", _build_scene14, k, "c45")
    bamboo_bridge("bridge", farmer_x)
    _water_scene14(t, ogre_x, 8.6)
    H = lambda q: deck_height(q, farmer_x)
    return {"camera": k, "farmer": V((farmer_x, 0, H(farmer_x))), "ogre": V((ogre_x, 8.6, 0)), "post": V((0, 1.35, H(0) + HANDRAIL_HEIGHT + .45)), "eye_bridge": H, "arm_hold": lambda q: V((q, 1.3, H(q) + HANDRAIL_HEIGHT)), "level": WATER_MARK, "scene": 14,
            "heading": {"farmer": 55, "ogre": -30}}


__all__ = ["SCENE_LOOKS", "background_c17", "background_c18", "background_c19", "background_c20", "background_c43", "background_c44", "background_c45", "bamboo_bridge", "deck_height", "ogre_jar", "ripples", "sparkles", "water_surface"]
