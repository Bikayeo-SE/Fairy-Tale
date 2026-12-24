"""Shape-building tools in Blender for the 3D workshop (docs/12-WORKSHOP-3D.md): flat two-tone materials, ink outlines, ellipsoids, tubes, elbows.

Runs INSIDE Blender, so it does not import `storyforge`. Units: UNITS (the farmer is 10 tall). X right of the master frame, Y away from the camera, Z up.
"""

import math

import bpy
from mathutils import Matrix, Vector

V = Vector
INK_COLOR = (0.012, .006, .004)
LINE_THICKNESS = [1.0]  # line-thickness factor from the framing; set by the camera, so on-screen lines are nearly uniform
_materials, _ob, _cs = {}, {}, {}
_present = set()  # objects present in the frame being built


def lin(h):
    c = [int(h[k:k + 2], 16) / 255 for k in (1, 3, 5)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c)


def _light_group():
    """Node group shared by all materials: the scene lights tint the light and dark areas, and overlay a solid color (black silhouette, back shot)."""
    if "target" in bpy.data.node_groups:
        return bpy.data.node_groups["target"]
    g = bpy.data.node_groups.new("target", "ShaderNodeTree")
    for item_name in ("color",):
        g.interface.new_socket(item_name, in_out="INPUT", socket_type="NodeSocketColor")
    g.interface.new_socket("bright", in_out="INPUT", socket_type="NodeSocketFloat")
    g.interface.new_socket("out", in_out="OUTPUT", socket_type="NodeSocketColor")
    n, l = g.nodes, g.links
    i, o = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    s, t, p = n.new("ShaderNodeRGB"), n.new("ShaderNodeRGB"), n.new("ShaderNodeRGB")
    s.name, t.name, p.name = "bright", "dark", "overlay"
    k = n.new("ShaderNodeValue")
    k.name = "ink_overlay"
    a, b, c = (n.new("ShaderNodeMix") for _ in range(3))
    for m in (a, b, c):
        m.data_type = "RGBA"
    b.blend_type = "MULTIPLY"
    enter = lambda m: [q for q in m.inputs if q.enabled]
    out = lambda m: next(q for q in m.outputs if q.enabled)
    l.new(i.outputs["bright"], enter(a)[0]); l.new(t.outputs[0], enter(a)[1]); l.new(s.outputs[0], enter(a)[2])
    enter(b)[0].default_value = 1
    l.new(i.outputs["color"], enter(b)[1]); l.new(out(a), enter(b)[2])
    l.new(k.outputs[0], enter(c)[0]); l.new(out(b), enter(c)[1]); l.new(p.outputs[0], enter(c)[2])
    l.new(out(c), o.inputs[0])
    s.outputs[0].default_value = t.outputs[0].default_value = (1, 1, 1, 1)
    k.outputs[0].default_value = 0
    return g


def set_lights(bright="#FFFFFF", dark="#FFFFFF", overlay="#000000", overlay_level=0.0):
    """Shot lighting: multiplies `bright`/`dark` into the light/dark areas of EVERY `cel` material; `overlay_level` 0..1 overlays one solid color."""
    n = _light_group().nodes
    for item_name, m in (("bright", bright), ("dark", dark), ("overlay", overlay)):
        n[item_name].outputs[0].default_value = (*lin(m), 1)
    n["ink_overlay"].outputs[0].default_value = overlay_level


def cel(bright, dark=None, self_lit=False, threshold=.22):
    """Flat two-tone color with a hard boundary. `self_lit`: unaffected by shot lighting (moon, fireflies, lit window)."""
    k = (bright, dark, self_lit, threshold)
    if k in _materials:
        return _materials[k]
    m = _materials[k] = bpy.data.materials.new(bright)
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()
    o, e = n.new("ShaderNodeOutputMaterial"), n.new("ShaderNodeEmission")
    l.new(e.outputs[0], o.inputs[0])
    if self_lit:
        e.inputs[0].default_value = (*lin(bright), 1)
        return m
    g = n.new("ShaderNodeGroup")
    g.node_tree = _light_group()
    g.inputs["color"].default_value, g.inputs["bright"].default_value = (*lin(bright), 1), 1
    if dark:
        d, s, r, q = n.new("ShaderNodeBsdfDiffuse"), n.new("ShaderNodeShaderToRGB"), n.new("ShaderNodeValToRGB"), n.new("ShaderNodeMix")
        q.data_type = "RGBA"
        r.color_ramp.interpolation = "CONSTANT"
        r.color_ramp.elements[0].color = (0, 0, 0, 1)
        r.color_ramp.elements[1].position, r.color_ramp.elements[1].color = threshold, (1, 1, 1, 1)
        v = [x for x in q.inputs if x.enabled]
        l.new(d.outputs[0], s.inputs[0]); l.new(s.outputs[0], r.inputs[0]); l.new(r.outputs[0], v[0]); l.new(r.outputs[0], g.inputs["bright"])
        v[1].default_value, v[2].default_value = (*lin(dark), 1), (*lin(bright), 1)
        l.new(next(x for x in q.outputs if x.enabled), g.inputs["color"])
    l.new(g.outputs[0], e.inputs[0])
    return m


def ink():
    if "ink" not in _materials:
        m = _materials["ink"] = bpy.data.materials.new("ink")
        m.use_nodes = True
        n = m.node_tree.nodes
        n.clear()
        o, e = n.new("ShaderNodeOutputMaterial"), n.new("ShaderNodeEmission")
        e.inputs[0].default_value = (*INK_COLOR, 1)
        m.node_tree.links.new(e.outputs[0], o.inputs[0])
        m.use_backface_culling = True
    return _materials["ink"]


def build_mesh(item_name, peak, expression, swatch, outline=.1, rounded=True):
    """Named mesh: created once, later frames only move vertices. Under the same name `expression` and the vertex count must not change.
    `outline`: ink line, 0 is no outline."""
    _present.add(item_name)
    if item_name not in _ob:
        me = bpy.data.meshes.new(item_name)
        me.from_pydata([tuple(v) for v in peak], [], expression)
        me.polygons.foreach_set("use_smooth", [rounded] * len(me.polygons))
        ob = _ob[item_name] = bpy.data.objects.new(item_name, me)
        bpy.context.collection.objects.link(ob)
        me.materials.append(swatch)
        if outline:
            me.materials.append(ink())
            s = ob.modifiers.new("outline", "SOLIDIFY")
            s.offset, s.use_flip_normals, s.material_offset, s.use_rim = 1, True, 1, False
    ob = _ob[item_name]
    if len(peak) != len(ob.data.vertices):
        raise ValueError(f"mesh {item_name!r}: {len(peak)} vertices, first build had {len(ob.data.vertices)}")
    if ob.data.materials[0] != swatch:
        ob.data.materials[0] = swatch
    if outline and "outline" in ob.modifiers:
        ob.modifiers["outline"].thickness = outline * 1.35 * LINE_THICKNESS[0]
    if (q := hash(tuple(c for v in peak for c in v))) != _cs.get(item_name):  # an object that has not moved need not be reloaded
        _cs[item_name] = q
        ob.data.vertices.foreach_set("co", [c for v in peak for c in v])
        ob.data.update()


def ellipsoid(item_name, center, r, swatch, axis=None, outline=.1, n=28, portion=1.0):
    """Ellipsoid; `axis` = 3×3 matrix (columns: the axes of r[0], r[1], r[2])."""
    axis = axis or Matrix.Identity(3)
    d, m = [], []
    h = n // 2
    for i in range(h + 1):
        a = math.pi * portion * i / h  # portion < 1: only the top cap (eyelids)
        for j in range(n):
            b = 2 * math.pi * j / n
            d.append(center + axis @ V((r[0] * math.sin(a) * math.cos(b), r[1] * math.sin(a) * math.sin(b), r[2] * math.cos(a))))
    for i in range(h):
        for j in range(n):
            m.append((i * n + j, (i + 1) * n + j, (i + 1) * n + (j + 1) % n, i * n + (j + 1) % n))
    build_mesh(item_name, d, m, swatch, outline)


def cr(P, u):
    """Catmull-Rom over a list (Vectors or numbers), u in 0..1."""
    n = len(P) - 1
    k = min(n - 1, int(u * n))
    t = u * n - k
    a, b, c, d = P[max(0, k - 1)], P[k], P[k + 1], P[min(n, k + 2)]
    return .5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)


def tube(item_name, P, R, swatch, outline=.1, side_dir=None, flatten=None, n=32, step_size=36, rounded=True):
    """Soft tube through the points, radius varying along the path, both ends rounded. `side_dir`/`flatten`: crosswise direction and flattening factor
    of the cross-section."""
    C = [cr(P, i / step_size) for i in range(step_size + 1)]
    R = [max(.004, cr(R, i / step_size)) for i in range(step_size + 1)]
    if flatten:
        flatten = [cr(flatten, i / step_size) for i in range(step_size + 1)]
    T = [(C[min(step_size, i + 1)] - C[max(0, i - 1)]).normalized() for i in range(step_size + 1)]
    if rounded:  # hemispheres at both ends
        q = [math.radians(a) for a in (87, 74, 60, 45, 30, 15)]
        C = [C[0] - T[0] * R[0] * math.sin(a) for a in q] + C + [C[-1] + T[-1] * R[-1] * math.sin(a) for a in q[::-1]]
        R = [R[0] * math.cos(a) for a in q] + R + [R[-1] * math.cos(a) for a in q[::-1]]
        flatten = flatten and [flatten[0]] * 6 + flatten + [flatten[-1]] * 6
        T = [T[0]] * 6 + T + [T[-1]] * 6
    u = (side_dir or (V((0, 0, 1)) if abs(T[0].z) < .9 else V((1, 0, 0)))).copy()
    d, m = [], []
    for i, (c, r, t) in enumerate(zip(C, R, T)):
        u = (u - t * u.dot(t)).normalized()
        w = t.cross(u)
        k = flatten[i] if flatten else 1
        a, b = max(0, i - 1), min(len(C) - 1, i + 1)
        cg = (T[b] - T[a]) / max(1e-6, (C[b] - C[a]).length)  # direction and curvature here
        q = cg.length
        for j in range(n):
            o = u * r * math.cos(2 * math.pi * j / n) + w * r * k * math.sin(2 * math.pi * j / n)
            if q > .05 and (x := o.dot(cg) / q - .7 / q) > 0:  # bend sharper than the tube radius: squeeze the inner side so the mesh does not turn inside out
                o -= cg / q * x
            d.append(c + o)
    L = len(C)
    for i in range(L - 1):
        m += [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for j in range(n)]
    m += [tuple(range(n))[::-1], tuple((L - 1) * n + j for j in range(n))]
    build_mesh(item_name, d, m, swatch, outline)


def elbow(a, b, l1, l2, pole):
    v = b - a
    d = v.length
    k = max(1, d / (l1 + l2) * 1.002)
    l1, l2 = l1 * k, l2 * k
    h = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    e = v / d
    p = (pole - e * pole.dot(e)).normalized()
    return a + e * h + p * math.sqrt(max(0, l1 * l1 - h * h))


def add_box(item_name, center, kt, swatch, rotate=0.0, outline=.1):
    """Straight-edged box: center, (width X, depth Y, height Z), rotated about the vertical axis (degrees)."""
    c, s = math.cos(math.radians(rotate)), math.sin(math.radians(rotate))
    d = [V(center) + V((x * kt[0] / 2 * c - y * kt[1] / 2 * s, x * kt[0] / 2 * s + y * kt[1] / 2 * c, z * kt[2] / 2)) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    build_mesh(item_name, d, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], swatch, outline, False)


def flat_patch(item_name, peak, swatch, outline=0):
    """A flat many-sided patch (cast shadow, field, wall)."""
    build_mesh(item_name, [V(p) for p in peak], [tuple(range(len(peak)))], swatch, outline, False)


def cast_shadow(item_name, x, y, rx, ry, swatch, z=.03, n=40):
    """Oval shadow on the ground."""
    flat_patch(item_name, [(x + rx * math.cos(2 * math.pi * k / n), y + ry * math.sin(2 * math.pi * k / n), z) for k in range(n)], swatch)
