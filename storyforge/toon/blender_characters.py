"""Runs INSIDE Blender: reads the record list from `solids3d.py` and renders flat-shaded, ink-outlined characters to transparent PNGs.

`storyforge` cannot be imported here; if data is missing, add it to the record (same principle as `stage/blender/`).
"""

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector

V = Vector
INK_COLOR = (0.012, .006, .004)


def lin(h):
    c = [int(h[k:k + 2], 16) / 255 for k in (1, 3, 5)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c)


_materials = {}


def cel(bright, dark=None):
    """Two-tone flat color: light/shadow with a hard boundary."""
    k = (bright, dark)
    if k in _materials:
        return _materials[k]
    m = _materials[k] = bpy.data.materials.new(bright)
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()
    o, e = n.new("ShaderNodeOutputMaterial"), n.new("ShaderNodeEmission")
    if dark:
        d, s, r = n.new("ShaderNodeBsdfDiffuse"), n.new("ShaderNodeShaderToRGB"), n.new("ShaderNodeValToRGB")
        r.color_ramp.interpolation = "CONSTANT"
        r.color_ramp.elements[0].color = (*lin(dark), 1)
        r.color_ramp.elements[1].position = .22
        r.color_ramp.elements[1].color = (*lin(bright), 1)
        l.new(d.outputs[0], s.inputs[0])
        l.new(s.outputs[0], r.inputs[0])
        l.new(r.outputs[0], e.inputs[0])
    else:
        e.inputs[0].default_value = (*lin(bright), 1)
    l.new(e.outputs[0], o.inputs[0])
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


_ob = {}
_present = set()  # objects present in the frame being rendered


def build_mesh(item_name, peak, faces, swatch, outline=.055):
    """Create once; later frames only move the vertices."""
    _present.add(item_name)
    if item_name not in _ob:
        me = bpy.data.meshes.new(item_name)
        me.from_pydata([tuple(v) for v in peak], [], faces)
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        ob = _ob[item_name] = bpy.data.objects.new(item_name, me)
        bpy.context.collection.objects.link(ob)
        me.materials.append(swatch)
        if outline:
            me.materials.append(ink())
            s = ob.modifiers.new("outline", "SOLIDIFY")
            s.thickness, s.offset, s.use_flip_normals, s.material_offset, s.use_rim = outline * 1.35, 1, True, 1, False
    me = _ob[item_name].data
    me.vertices.foreach_set("co", [c for v in peak for c in v])
    me.update()


def ellipsoid(item_name, center, r, swatch, axis=None, outline=.055, n=28, portion=1.0):
    """Ellipsoid; `axis` = 3×3 matrix (columns: the axes of r[0], r[1], r[2])."""
    axis = axis or Matrix.Identity(3)
    d, m = [], []
    h = n // 2
    for i in range(h + 1):
        a = math.pi * portion * i / h  # portion < 1: take only the top cap (eyelid)
        for j in range(n):
            b = 2 * math.pi * j / n
            d.append(center + axis @ V((r[0] * math.sin(a) * math.cos(b), r[1] * math.sin(a) * math.sin(b), r[2] * math.cos(a))))
    for i in range(h):
        for j in range(n):
            m.append((i * n + j, (i + 1) * n + j, (i + 1) * n + (j + 1) % n, i * n + (j + 1) % n))
    build_mesh(item_name, d, m, swatch, outline)


def cr(P, u):
    """Catmull-Rom over a list (of Vectors or numbers), u in 0..1."""
    n = len(P) - 1
    k = min(n - 1, int(u * n))
    t = u * n - k
    a, b, c, d = P[max(0, k - 1)], P[k], P[k + 1], P[min(n, k + 2)]
    return .5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)


def tube(item_name, P, R, swatch, outline=.055, side_dir=None, flatten=None, n=32, step_size=36, rounded=True):
    """Soft tube through the points, radius varying along it, rounded ends. `side_dir`/`flatten`: cross-section side direction and flattening factor."""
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
            if q > .05 and (x := o.dot(cg) / q - .7 / q) > 0:  # bend tighter than the tube radius: squeeze the inner side so the mesh does not turn inside out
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


class BodyFrame:
    """Body frame rebuilt from the record: P(f, s, u) is a point on the body, u measured from the hips."""

    def __init__(self, g):
        a, b = math.radians(g["turn"]), math.radians(g["lean"])
        self.f, self.s, self.u = V((math.sin(a), -math.cos(a), 0)), V((math.cos(a), math.sin(a), 0)), V((0, 0, 1))
        self.h, self.squash, self.w = V((g["hip"][0], 0, g["hip"][1])), g["squash"], 1 / math.sqrt(max(.5, g["squash"]))
        self.co, self.sin, self.lean = math.cos(b), math.sin(b), g["lean"]

    def P(self, f, s, u):
        f, s, u = f * self.w, s * self.w, u * self.squash
        return self.h + self.f * (f * self.co + u * self.sin) + self.s * s + self.u * (u * self.co - f * self.sin)

    def axis(self, lean=0.0, rotate=0.0, tilt=0.0):
        """Column matrix (f, s, u) after leaning forward, turning about the vertical axis and tilting sideways."""
        m = Matrix((self.f, self.s, self.u)).transposed()
        r = Quaternion((0, 0, 1), math.radians(rotate)) @ Quaternion((0, 1, 0), math.radians(lean)) @ Quaternion((1, 0, 0), math.radians(tilt))
        return m @ r.to_matrix()


def arm(N, item_name, v, goal, h, l1, l2, hand_radius):
    """Elbow and wrist such that the PALM lands on `goal`. Elbow goes back, out and down; the more bent or raised the arm, the more it flares sideways."""
    q = min(1.0, (goal - v).length / (l1 + l2))
    height = max(0.0, min(1.0, ((goal - v).z / (l1 + l2) + .1) / .6))
    fore = max(0.0, (goal - v).dot(N.f) / (l1 + l2))
    pole = -N.f * (.85 * (1 - height)) + N.s * h * (.22 + .65 * (1 - q) + .9 * height) - N.u * (.45 + .9 * fore) * (1 - height)
    e = elbow(v, goal, l1, l2, pole)
    wrist = goal - (goal - e).normalized() * hand_radius * .5
    return elbow(v, wrist, l1, l2, pole), wrist


def leg(N, item_name, hip_joint, bc, g, l1, l2, thigh_radius, shin_radius, swatch, outline, foot_size, ankle_height):
    """One leg; `bc` = ground contact point under the ankle; positive `g` raises the heel (pivot at toe), negative is heel strike."""
    a = math.radians(g)
    M = N.axis(g)
    length = foot_size[0]
    rotate = bc + N.f * length * (.95 if g > 0 else -.35)  # pivot point on the ground
    angle = lambda f, s, u: rotate + (N.f * math.cos(a) - N.u * math.sin(a)) * (f - length * (.95 if g > 0 else -.35)) + N.s * s + (N.u * math.cos(a) + N.f * math.sin(a)) * u
    mc = angle(0, 0, ankle_height)
    k = elbow(hip_joint, mc, l1, l2, N.f)
    return angle, M, mc, k


def front_surface(ds, s, u):
    """Front surface of the ellipsoids [(center f, s, u), (r f, s, u)] at (s, u)."""
    return max(c[0] + r[0] * math.sqrt(max(0.0, 1 - ((s - c[1]) / r[1]) ** 2 - ((u - c[2]) / r[2]) ** 2)) for c, r in ds)


def mouth(item_name, Q, ds, u0, w, smile, gape, tr, height, thick, teeth=False):
    """Mouth applied to the face: closed is one line, open is cavity + tongue (+ pointed teeth). Positive `smile` lifts the corners."""
    w *= (1 + .25 * max(0, tr)) * (1 - .45 * max(0, -tr) * gape)
    n, m, h = 24, 8, height * gape
    upper_part = lambda x: u0 + smile * (x * x - .35)
    P = lambda x, u, d: Q(front_surface(ds, x * w, u) + d, x * w, u)
    tube(item_name + "lip", [P(-1 + 2 * i / 12, upper_part(-1 + 2 * i / 12), .01) for i in range(13)], [thick * .7] + [thick] * 11 + [thick * .7], cel("#33191B"), 0, n=10, step_size=48)
    if gape < .07:
        return
    lower = lambda x: upper_part(x) - h * math.sqrt(max(0, 1 - x ** 4))
    flat_patch = lambda a, b, tr_, lower_edge, d: [P(a + (b - a) * i / n, tr_(a + (b - a) * i / n) + (lower_edge(a + (b - a) * i / n) - tr_(a + (b - a) * i / n)) * j / m, d) for i in range(n + 1) for j in range(m + 1)]
    o = [(i * (m + 1) + j, (i + 1) * (m + 1) + j, (i + 1) * (m + 1) + j + 1, i * (m + 1) + j + 1) for i in range(n) for j in range(m)]
    build_mesh(item_name + "inner", flat_patch(-1, 1, upper_part, lower, .02), o, cel("#5B1F1A"), 0)
    build_mesh(item_name + "tongue", flat_patch(-.72, .72, lambda x: lower(x) + h * .42 * math.sqrt(max(0, 1 - (x / .72) ** 2)), lower, .035), o, cel("#D9705C"), 0)
    tube(item_name + "lip lower", [P(-1 + 2 * i / 16, lower(-1 + 2 * i / 16), .02) for i in range(17)], [thick * .7] + [thick] * 15 + [thick * .7], cel("#33191B"), 0, n=10, step_size=64)
    if teeth:
        d, f_ = [], []
        for i in range(6):
            a, b = -.84 + i * .28, -.84 + (i + 1) * .28
            d += [P(a, upper_part(a), .05), P(b, upper_part(b), .05), P((a + b) / 2, upper_part((a + b) / 2) - min(.16, h * .4), .06)]
            f_.append((3 * i, 3 * i + 1, 3 * i + 2))
        build_mesh(item_name + "tooth", d, f_, cel("#F6E9C6"), 0)


def eyeball(item_name, Q, X, center, r, size, eyelid, closed, gaze, side_dir, white, windup, slit, outline, thick):
    """Bulging eye: eyeball white, pupil sliding over the sphere, lid as a descending spherical cap. `side_dir` ±1: the screen side being looked toward."""
    r = (r[0], r[1] * (1 + (size - 1) * .6), r[2] * size)
    M = X
    c = Q(*center)
    ellipsoid(item_name + "white", c, r, cel(white), M, outline)

    def o(s, u, k):
        q = max(1, math.hypot(s, u) / .93)  # a pupil near the edge flattens along the eye rim
        s, u = s / q, u / q
        return c + M @ V((r[0] * k * math.sqrt(1 - s * s - u * u), r[1] * k * s, r[2] * k * u))

    tube(item_name + "outline", [o(.93 * math.cos(math.pi * j / 12), .93 * math.sin(math.pi * j / 12), 1.02) for j in range(25)], [thick * .8] * 25, cel("#33191B"), 0, n=8, step_size=72, rounded=False)
    s0, u0 = side_dir * max(-1, min(1, gaze[0])) * .42, -max(-1, min(1, gaze[1])) * .42
    rs, droop = (.24, .56) if slit else (.46, .5)
    for t_, s, u, a, b, swatch, k in (("pupil", s0, u0, rs / r[1] * r[1], droop, "#2B1512", 1.02), ("bright", s0 + .12 * (1 if side_dir > 0 else -1) * .8, u0 + .24, .13, .14, "#FFFFFF", 1.05)):
        a *= .31 / max(.31, r[1]) if size > 1.02 else 1  # wide-open eyes make the pupil look smaller
        v = [o(s, u, k)] + [o(s + a * math.cos(2 * math.pi * j / 24), u + b * math.sin(2 * math.pi * j / 24), k) for j in range(24)]
        build_mesh(item_name + t_, v, [(0, 1 + j, 1 + (j + 1) % 24) for j in range(24)], cel(swatch), 0)
    overlay = max(eyelid, closed * .96)
    if overlay > .02:
        g = math.acos(1 - 2 * min(.97, overlay)) / math.pi
        ellipsoid(item_name + "lid", c, tuple(x * 1.09 for x in r), windup, M, 0, 28, g)
        a = math.pi * g
        q = [c + M @ V((r[0] * 1.1 * math.sin(a) * math.cos(b), r[1] * 1.1 * math.sin(a) * math.sin(b), r[2] * 1.1 * math.cos(a))) for b in [-1.75 + 3.5 * j / 14 for j in range(15)]]
        tube(item_name + "bank lash", q, [thick] * 15, cel("#33191B"), 0, n=8, step_size=42)


def hand_shape(item_name, p, heading, up_, kind, r, swatch, claw_color=None, outline=.05):
    """`heading` = forearm direction, `up_` = direction of the back of the hand."""
    h = heading.normalized()
    n = (up_ - h * up_.dot(h)).normalized()
    b = h.cross(n)
    M = Matrix((h, b, n)).transposed()
    ellipsoid(item_name + "inner", p + h * r * .5, (r * 1.05, r * .92, r * .72), swatch, M, outline)
    X = {"splayed": ((-.62, 1.25, 0), (-.2, 1.5, 0), (.24, 1.45, 0), (1.15, .85, 0)), "pointing": ((-.3, .55, 1), (.02, .55, 1), (-.62, 1.75, 0), (.95, .55, .6)), "grab": ((-.55, .5, 1), (-.1, .55, 1), (.35, .5, 1), (.95, .55, .7))}[kind]
    for k, (g, length, fold) in enumerate(X):
        a = p + h * r * (.95 if k < 3 or kind == "pointing" else .4) + b * r * (g * .82)
        t = (h * math.cos(g * .7) + b * math.sin(g * .7)).normalized()
        c = a + t * r * length * .55
        e = c + (t * (1 - fold) - n * fold).normalized() * r * length * .6
        tube(f"{item_name}finger{k}", [a, c, e], [r * .36, r * .36, r * .29], swatch, outline, n=12, step_size=8)
        if claw_color:
            w = (e - c).normalized()
            tube(f"{item_name}claw{k}", [e + w * r * .12, e + w * r * .4, e + w * r * .72], [r * .22, r * .15, .004], claw_color, 0, n=10, step_size=6)


def ogre(g):
    N, p, t = BodyFrame(g), g["p"], g["t"]
    P = N.P
    M, MS = cel("#B23A2C", "#7F2422"), cel("#E6CF9C", "#B8935A")
    BLACK, CLAW_MAT, BELLY = cel("#33191B"), cel("#2B1512"), cel("#CF7A52", "#A9573C")
    w = N.w
    tube("q trunk", [P(.0, 0, -.35), P(.08, 0, .7), P(.0, 0, 2.0), P(-.05, 0, 3.2), P(.2, 0, 4.25)], [x * w for x in (1.2, 1.55, 1.86, 2.0, 1.25)], M, side_dir=N.s, flatten=[.86, .95, .88, .78, .8], n=64, step_size=60)
    tb = N.axis(N.lean)
    ellipsoid("q belly", P(.62, 0, 1.45), (1.3 * w, 1.28 * w, 1.62 * N.squash), BELLY, tb, 0, 72)
    ellipsoid("q navel", P(1.9, 0, 1.2), (.05, .1, .07), BLACK, tb, 0)
    for h in (-1, 1):  # chest lines
        tube(f"q chest{h}", [P(1.5 * math.sqrt(1 - ((.12 + a * 1.1) / 2) ** 2) + .06, h * (.12 + a * 1.1), 3.12 - .28 * math.sin(math.pi * (.15 + .7 * a))) for a in (0, .25, .5, .75, 1)], [.015, .04, .045, .04, .012], cel("#7F2422"), 0, n=8, step_size=20)
    for k, (u, f, r) in enumerate(((4.35, -1.0, .30), (3.5, -1.62, .36), (2.5, -1.72, .34), (1.5, -1.52, .28))):
        a = P(f, 0, u)
        v = (P(f - 1, 0, u + .45) - a).normalized()
        tube(f"q spike{k}", [a - v * .2, a + v * .6, a + v * 1.5], [r, r * .62, .01], MS, n=16, step_size=8)
    knee = []
    for h, x, y, z, gg in g["leg"]:
        hip_joint = P(0, h * .74, -.2)
        angle, X, ch, k = leg(N, "", hip_joint, V((x, y, z)), gg, 1.45, 1.4, 0, 0, M, 0, (1.0,), .45)
        tube(f"q leg{h}", [hip_joint, hip_joint.lerp(k, .55), k, k.lerp(ch, .5), ch], [.74, .78, .62, .58, .52], M)
        knee.append((k - hip_joint).dot(N.f))
        ellipsoid(f"q table{h}", angle(.36, 0, .34), (1.0, .66, .44), M, X)
        for q in (-1, 0, 1):
            a = (1.1 - abs(q) * .12, q * .36)
            tube(f"q nail{h}{q}", [angle(a[0], a[1], .24), angle(a[0] + .24, a[1], .26), angle(a[0] + .5, a[1], .12)], [.2, .15, .02], CLAW_MAT, 0, n=12, step_size=8)
    seated = max(0, min(1, (3.0 - g["hip"][1]) / 1.6 - .5))
    n = 60
    D = []
    for layer_tier in (0, 1, 2):
        for j in range(n):
            a = 2 * math.pi * j / n
            q = P(1.42 * math.cos(a), 1.56 * math.sin(a), .22)
            if layer_tier:  # loincloth hem hangs straight down, bulging forward with the thighs when bending or sitting
                y = (.75, 1)[layer_tier - 1]
                q += N.f * (y * .5 * math.cos(a) + max(0, math.cos(a)) * max((1.05, 1.15)[layer_tier - 1] * max(0, *knee), 1.6 * y * seated) + max(0, -math.cos(a)) * .9 * y * min(0, *knee)) + N.s * .5 * y * math.sin(a)
                q -= N.u * (.35 if layer_tier == 1 else 1.0 - .35 * seated + .3 * abs((j % 6) - 3) / 3)
            D.append(q)
    build_mesh("q loincloth", D, [(m * n + j, m * n + (j + 1) % n, (m + 1) * n + (j + 1) % n, (m + 1) * n + j) for m in (0, 1) for j in range(n)], cel("#4A3324", "#33221A"), .05)
    tube("q back loincloth", [P(1.46 * math.cos(a), 1.6 * math.sin(a), .22) for a in [2 * math.pi * k / 16 for k in range(17)]], [.12] * 17, cel("#8A6A44", "#5E4529"), .045, n=10, step_size=48, rounded=False)
    a = P(-1.1, 0, .2)
    z = lambda v: V((v.x, v.y, max(.24, v.z)))
    sg = math.sin(t * 1.7)
    q = [a, z(a - N.f * .9 - N.u * 1.3), z(a - N.f * 2.1 - N.u * 2.0), z(a - N.f * 3.0 - N.u * 1.1 + N.s * .3 * sg), z(a - N.f * 3.1 + N.u * .4 + N.s * .5 * sg)]
    tube("q tail", q, [.34, .25, .2, .17, .15], M)
    v = (q[-1] - q[-2]).normalized()
    tube("q tip", [q[-1] - v * .1, q[-1] + v * .12, q[-1] + v * .8], [.34, .3, .01], cel("#7C1F20", "#561516"), side_dir=N.s, flatten=[.4, .4, .4], n=14, step_size=10)
    for h, x, y, z_, kind, rotate in g["arm"]:
        v, goal = P(.05, h * 1.92, 3.55), V((x, y, z_))
        e, ct = arm(N, "", v, goal, h, 1.95, 1.8, .5)
        tube(f"q arm{h}", [v, v.lerp(e, .45), e.lerp(v, .15).lerp(ct, .03), e.lerp(ct, .15).lerp(v, .03), e.lerp(ct, .55), ct], [.74, .64, .5, .5, .5, .36], M, step_size=45)
        hg = goal - e
        if rotate:
            hg = Quaternion((0, 1, 0), math.radians(rotate * (1 if N.f.x > 0 else -1))) @ hg
        hand_shape(f"q table{h}", ct, hg, N.f * .6 + N.s * h if kind != "splayed" else N.f + N.u * .3, kind, .5, M, CLAW_MAT)
    # head
    X = N.axis(p["headtilt"] * .9 + N.lean * .45, -20 * g["expression"])
    C = P(1.0, 0, 4.75)
    Q = lambda f, s, u: C + X @ V((f, s, u))
    gape, size = p["gape"], p["size"]
    tube("q neck", [P(.25, 0, 3.9), Q(-.35, 0, -.4)], [1.0, .82], M, n=24, step_size=6)
    solids = [((0, 0, .15), (1.06, 1.12, 1.08)), ((.3, 0, -.48 - .26 * gape), (.92, 1.02, .66 + .1 * gape)), ((.62, 0, -.42 - .08 * gape), (.68, .8, .5 + .1 * gape))]
    for item_name, (c, r), m, v_ in zip(("skull", "jaw", "muzzle"), solids, (M, M, cel("#C9573F", "#A2402F")), (.055, .055, 0)):
        ellipsoid("q " + item_name, Q(*c), r, m, X, v_, 40)
    side_dir = 1 if N.f.x >= 0 else -1
    blink = math.sin(math.pi * ((t + .4) % 2.9) / .17) if (t + .4) % 2.9 < .17 and size < 1.1 else 0
    horn_pose = p["horn"]
    m = p["brow"] / 70
    frown_amount = p["bridge"] / 9 + max(0.0, 1 - 1.6 * max(0, -horn_pose) - 2.5 * max(0, size - 1.05))
    for h in (-1, 1):
        ellipsoid(f"q halo{h}", Q(.72, h * .42, .26), (.34, .42, .44), cel("#7C1F20"), X, 0)
        eyeball(f"q eye{h}", Q, X, (.95, h * .4, .28), (.3, .31, .36), size, p["eyelid"], max(p["closed"], blink), p["gaze"], side_dir, "#F2C648", M, True, .04, .03)
        height = .36 * (size - 1) + m
        tube(f"q brow{h}", [Q(1.14, h * .13, .62 + height - .15 * frown_amount), Q(1.16, h * .42, .76 + height), Q(.94, h * .8, .7 + height + .12 * frown_amount)], [.1, .13, .07], BLACK, 0, n=12, step_size=10)
        if p["bright"] > .05:  # sparkle in the eyes
            r = .17 * p["bright"]
            c = (1.22, h * .4 + .08, .38)
            build_mesh(f"q star{h}", [Q(c[0], c[1] + r * (1 if k % 2 == 0 else .32) * math.cos(k * math.pi / 4), c[2] + r * (1 if k % 2 == 0 else .32) * math.sin(k * math.pi / 4)) for k in range(8)], [tuple(range(8))], cel("#FFFFFF"), 0)
        ellipsoid(f"q nose{h}", Q(1.27, h * .15, -.18), (.05, .08, .05), BLACK, X, 0)
        num = horn_pose + (p["horn2"] if h == -side_dir else 0)
        r = lambda f, s, u, num=num, h=h: Q(f, h * (s + .55 * max(0, -num) * (u - .9)), u - .5 * max(0, -num) * (u - .9) + .12 * max(0, num) * (u - .9))
        R = [r(0, .62, .85), r(.02, 1.0, 1.25), r(.05, 1.34, 1.65), r(.12, 1.36, 2.15), r(.25, 1.12, 2.6)]
        tube(f"q horn{h}", R, [.36, .33, .27, .17, .012], MS, n=20)
        for k in range(4):
            u = .16 + k * .17
            rr = cr([.36, .33, .27, .17, .012], u)
            tube(f"q notch{h}{k}", [cr(R, u), cr(R, u + .035)], [rr * 1.05, rr * 1.03], cel("#A98550"), 0, n=20, step_size=2, rounded=False)
        num = max(-1, min(1, num))
        a = Q(-.05, h * 1.02, .2)
        tube(f"q ear{h}", [a, a + X @ V((-.12, h * .5, .2 + .25 * num)), a + X @ V((-.2, h * .98, .28 + .5 * num))], [.3, .27, .02], M, side_dir=X @ V((0, 0, 1)), flatten=[.45, .4, .4], n=16, step_size=12)
    for k, (s, u) in enumerate(((-.42, .5), (-.14, .72), (.16, .74), (.44, .5))):
        a = Q(.12, s, 1.08)
        tube(f"q hair{k}", [a, a + X @ V((0, s * .2, u * .5)), a + X @ V((-.06, s * .35, u))], [.24, .16, .01], BLACK, 0, n=12, step_size=6)
    u0, shot = -.58, p["smile"] * 1.15 / 100
    mouth("q mouth ", Q, solids, u0, .68, shot, gape, p["tr"], .74, .04, True)
    for h in (-1, 1):
        s, u = h * .5, u0 - .06 + shot * .25 - .58 * gape
        a = Q(front_surface(solids, s, u) - .02, s, u)
        tube(f"q fang{h}", [a, a + X @ V((.05, 0, .16)), a + X @ V((.02, h * .04, .36))], [.13, .1, .012], MS, .035, n=12, step_size=8)


def farmer(g):
    N, p, t = BodyFrame(g), g["p"], g["t"]
    P, w = N.P, N.w
    SKIN, SHIRT, TROUSERS, MUSTACHE = cel("#E3AE7C", "#C08656"), cel("#8A5A3A", "#643C24"), cel("#3F4A5C", "#2C3442"), cel("#F3EFE6", "#CFC8B8")
    v_ = .045
    for h, x, y, z, gg in g["leg"]:
        hip_joint = P(0, h * .24, 0)
        angle, X, ch, k = leg(N, "", hip_joint, V((x, y, z)), gg, .86, .84, 0, 0, SKIN, v_, (.36,), .22)
        tube(f"b forearm{h}", [k.lerp(hip_joint, .1), k.lerp(ch, .5), ch], [.15, .15, .12], SKIN, v_)
        tube(f"b trousers{h}", [hip_joint, hip_joint.lerp(k, .6), k + (k - hip_joint) * .02], [.3, .27, .25], TROUSERS, v_)
        ellipsoid(f"b leg{h}", angle(.13, 0, .14), (.36, .17, .14), SKIN, X, v_)
    tube("b shirt", [P(0, 0, -.22), P(.02, 0, .4), P(0, 0, 1.2), P(0, 0, 1.78)], [x * w for x in (.6, .56, .5, .3)], SHIRT, v_, side_dir=N.s, flatten=[.78, .8, .74, .8], n=40)
    tube("b trim", [P(.51, 0, -.3), P(.49, 0, .4), P(.4, 0, 1.2), P(.3, 0, 1.75)], [.025] * 4, cel("#54321E"), 0, n=8)
    for k, u in enumerate((.1, .6, 1.1)):
        ellipsoid(f"b button{k}", P(.53 - .11 * max(0, u - .3), .06, u), (.05, .06, .06), cel("#E9C88D"), N.axis(), .02)
    for h, x, y, z, kind, rotate in g["arm"]:
        v, goal = P(0, h * .5, 1.55), V((x, y, z))
        e, ct = arm(N, "", v, goal, h, .8, .78, .17)
        tube(f"b arm{h}", [v, v.lerp(e, .5), e.lerp(v, .15).lerp(ct, .03), e.lerp(ct, .12).lerp(v, .03), e.lerp(ct, .3)], [.24, .22, .2, .2, .21], SHIRT, v_)
        tube(f"b neck arm{h}", [e, e.lerp(ct, .6), ct], [.13, .12, .1], SKIN, v_, n=14, step_size=10)
        hand_shape(f"b table{h}", ct, goal - e, N.s * h + N.u * .2, kind, .17, SKIN, None, .035)
    X = N.axis(p["headtilt"] * .9 + N.lean * .45, -20 * g["expression"])
    C = P(.1, 0, 2.42)
    Q = lambda f, s, u: C + X @ V((f, s, u))
    tube("b neck", [P(0, 0, 1.6), Q(-.05, 0, -.4)], [.17, .17], SKIN, v_, n=14, step_size=6)
    gape, size = p["gape"], p["size"]
    solids = [((0, 0, -.05 * gape), (.6, .57, .68 + .05 * gape))]
    ellipsoid("b head", Q(*solids[0][0]), solids[0][1], SKIN, X, v_, 40)
    side_dir = 1 if N.f.x >= 0 else -1
    c_ = (t + 1.3) % 3.7
    blink = math.sin(math.pi * c_ / .17) if c_ < .17 and size < 1.1 else 0
    m = p["brow"] / 90
    for h in (-1, 1):
        ellipsoid(f"b ear{h}", Q(-.06, h * .57, 0), (.13, .07, .17), SKIN, X, v_)
        ellipsoid(f"b hair roof{h}", Q(-.12, h * .5, .16), (.26, .13, .3), MUSTACHE, X, .03)
        eyeball(f"b eye{h}", Q, X, (.46, h * .2, .07), (.14, .165, .23), size, p["eyelid"], blink, p["gaze"], side_dir, "#FBF6EA", SKIN, False, .032, .018)
        height = .23 * (size - 1) + m
        # brows droop at the outer ends: gentle, not frowning
        tube(f"b brow{h}", [Q(.6, h * .08, .45 + height), Q(.6, h * .22, .47 + height), Q(.5, h * .42, .36 + height)], [.04, .06, .035], MUSTACHE, .025, n=10, step_size=10)
        shot = p["smile"] / 260
        nh = (p["mustache"] + 7 * gape + 2 * math.sin(t * 1.9)) / 100
        tube(f"b mustache{h}", [Q(.68, h * .02, -.2), Q(.72, h * .2, -.25 + shot * .4), Q(.62, h * .42, -.32 + shot + nh * .5), Q(.5, h * .64, -.28 + shot * 1.8 + nh)], [.09, .13, .1, .012], MUSTACHE, .035, n=14, step_size=14)
        ellipsoid(f"b cheek{h}", Q(.45, h * .38, -.12), (.1, .13, .1), cel("#EBA27A"), X, 0)
    mouth("b mouth ", Q, solids, -.36, .24, p["smile"] / 300, max(0, gape), p["tr"], .24, .022)
    ellipsoid("b nose", Q(.72, 0, -.04), (.2, .2, .17), cel("#D99566", "#B87446"), X, .04)
    # conical hat: slides down over the eyes with `covered`, tips up with `hat`; `covered` ≤ −8 means the hat has blown away
    if p["covered"] > -8:
        n, D, m_ = 48, [], []
        R = [(0.0, .98), (.1, .93), (.5, .62), (.95, .3), (1.42, .04), (1.44, .0), (1.36, .0), (.5, .4)]
        Y = Quaternion((0, 1, 0), math.radians(20 * p["covered"] - 12 * min(1, p["hat"] / 40))).to_matrix()
        O = lambda r, a, u: Q(*(Y @ V((r * math.cos(a) - .04, r * math.sin(a), u)) + V((.1 * p["covered"], 0, .52 - .38 * p["covered"] + p["hat"] * .013))))
        for r, u in R:
            D += [O(r, 2 * math.pi * j / n, u) for j in range(n)]
        for i in range(len(R) - 1):
            m_ += [(i * n + j, (i + 1) * n + j, (i + 1) * n + (j + 1) % n, i * n + (j + 1) % n) for j in range(n)]
        build_mesh("b hat", D, m_, cel("#E8CB86", "#C9A257"), .05)
        for k, (r, u) in enumerate(((.56, .592), (1.0, .285))):
            tube(f"b slat{k}", [O(r, 2 * math.pi * j / 16, u) for j in range(17)], [.022] * 17, cel("#A8803B"), 0, n=8, step_size=64, rounded=False)
    else:  # bare head: small grey bun
        ellipsoid("b hair", Q(-.12, 0, .22), (.56, .56, .52), MUSTACHE, X, v_)
        ellipsoid("b bun", Q(-.42, 0, .74), (.2, .2, .17), MUSTACHE, X, v_)


def run_main():
    d = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
    out = Path(d["out"])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE_NEXT"
    sc.eevee.taa_render_samples = 16
    sc.render.film_transparent = True
    sc.view_settings.view_transform = "Standard"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.image_settings.compression = 25
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0
    s = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    s.data.energy, s.data.angle, s.data.use_shadow = 3.2, 0, False  # if the outline shell cast shadows the whole character would go dark
    s.rotation_euler = V((.45, .75, -.75)).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(s)
    c = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    c.data.type, c.data.sensor_fit, c.data.clip_end = "ORTHO", "HORIZONTAL", 200
    c.rotation_euler = (math.pi / 2, 0, 0)
    sc.collection.objects.link(c)
    sc.camera = c
    for key_id, g in d["items"]:
        _present.clear()
        {"q": ogre, "b": farmer}[g["who"]](g)
        x, y, w, h = g["region"]
        c.data.ortho_scale = w / 100
        c.location = ((x + w / 2) / 100, -60, -(y + h / 2) / 100)
        head = f"{g['who']} table{g['arm'][0][0]}"  # the prop-holding hand comes first in the list
        for layer_no, keep in (("", lambda t: True), ("-t", lambda t, head=head: t.startswith(head))):
            if layer_no and not g["separate"]:
                continue
            for t, o in _ob.items():
                o.hide_render = t not in _present or not keep(t)
            for lower, wrist in (("", 1), ("-k", 5)):  # small copy for `solids3d` to compare against: the GPU occasionally paints a frame wrong
                sc.render.resolution_x, sc.render.resolution_y = max(4, round(w * g["z"] / wrist)), max(4, round(h * g["z"] / wrist))
                sc.render.filepath = str(out / f"{key_id}{layer_no}{lower}.png")
                bpy.ops.render.render(write_still=True)


run_main()
