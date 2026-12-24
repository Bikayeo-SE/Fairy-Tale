"""Shadows and light patches that act. A shadow is made from the VERY object being built, so call it AFTER `ogre.draw`, `farmer.draw`, `side_props.bird_prop`… in the same frame.

    round_shadow(center, r, sides=4)                                c4   soft round shadow covering the bed and the whole person (no horns in it)
    shadow_left_behind("farmer's shadow", ("farmer ",), sides=4)    c15  the person flies up, the shadow stays on the ground, shrinking with height
    water_mirror(S, ("q ",), t, edge_line=…)                        c35  upside-down reflection under water, joined at the heels, cut across by ripples
    shadow_on_skin(bird["shade"] + ear_capsules(P), enter)          c37  shadow of the bird and the rice ear on the ogre's cheek, following the real bird
    wall_shadow("ogre's shadow", ("q ",), (0, y, 0), heading=…)     c39  the ogre's shadow on the cave wall (or any plane)
    light_patch(lamp, o, yard)                                      c55–c57  lamp shining through a doorway: hard-edged light on the ground AND on skin, same pyramid

LIGHT AND DARK REGIONS ON BODIES. `round_region`, `light_patch`, `clear_region` change the lighting of every `cel` material inside a region of space, with a hard
boundary, evaluated per pixel; ink lines and background colors (`village.flat_color`) do not change. One region at a time. The region persists across frames, so a
shot that has used one must call it in every frame (or call `clear_region()`), and call it AFTER `village.scene_lights`.
"""

import math

import numpy as np
import solids
import village
from mathutils import Vector
from solids import V, build_mesh, flat_patch, lin
from timing import clamp, smooth_step

MAX_PLANES = 6  # maximum number of planes bounding a light region
MAX_CAPSULES = 20  # maximum number of capsules in a shadow cast on skin


# ───────────────────────── light/dark region on bodies: attached to the shared `lamp` node group of `solids.cel`
def _zones():
    g = solids._light_group()
    n, l = g.nodes, g.links
    if "region_enabled" in n:
        return n
    out = next(q for q in n if q.type == "GROUP_OUTPUT")
    enter = next(q for q in n if q.type == "GROUP_INPUT")
    shot = out.inputs[0].links[0].from_socket
    position = n.new("ShaderNodeNewGeometry").outputs["Position"]

    def dot_node(item_name):
        """p·direction + offset"""
        d, c = n.new("ShaderNodeVectorMath"), n.new("ShaderNodeMath")
        d.operation, d.name, c.name = "DOT_PRODUCT", item_name, item_name + " offset"
        l.new(position, d.inputs[0]); l.new(d.outputs["Value"], c.inputs[0])
        return c.outputs[0]

    def math_node(operation_name, a, b=None, num=None):
        m = n.new("ShaderNodeMath")
        m.operation = operation_name
        l.new(a, m.inputs[0])
        if b is not None:
            l.new(b, m.inputs[1])
        elif num is not None:
            m.inputs[1].default_value = num
        return m.outputs[0]

    empty = math_node("LESS_THAN", math_node("ADD", math_node("POWER", dot_node("stake0"), num=2), math_node("POWER", dot_node("stake1"), num=2)), num=1)
    for i in range(MAX_PLANES):
        empty = math_node("MULTIPLY", empty, math_node("GREATER_THAN", dot_node(f"eye{i}"), num=0))
    enabled = n.new("ShaderNodeMath")
    enabled.operation, enabled.name = "MULTIPLY", "region_enabled"
    combine_node = n.new("ShaderNodeMath")
    combine_node.operation, combine_node.name = "MAXIMUM", "region_merged"
    l.new(empty, combine_node.inputs[0]); l.new(combine_node.outputs[0], enabled.inputs[0])
    combine_node.inputs[1].default_value = 0
    a, b, c = (n.new("ShaderNodeMix") for _ in range(3))
    for m in (a, b, c):
        m.data_type = "RGBA"
    b.blend_type = "MULTIPLY"
    a.name = "region_color"
    iv = lambda m: [q for q in m.inputs if q.enabled]
    ov = lambda m: next(q for q in m.outputs if q.enabled)
    l.new(enter.outputs["bright"], iv(a)[0])
    iv(b)[0].default_value = 1
    l.new(enter.outputs["color"], iv(b)[1]); l.new(ov(a), iv(b)[2])
    l.new(enabled.outputs[0], iv(c)[0]); l.new(shot, iv(c)[1]); l.new(ov(b), iv(c)[2])
    l.new(ov(c), out.inputs[0])
    return n


def _set_region(subtract, expression, bright, dark, ink=1.0):
    n = _zones()
    for i in range(2):
        h, d = subtract[i] if subtract else ((0, 0, 0), 0)
        n[f"stake{i}"].inputs[1].default_value, n[f"stake{i} offset"].inputs[1].default_value = h, d
    for i in range(MAX_PLANES):
        h, d = expression[i] if i < len(expression) else ((0, 0, 0), 1)
        n[f"eye{i}"].inputs[1].default_value, n[f"eye{i} offset"].inputs[1].default_value = tuple(h), d
    v = [q for q in n["region_color"].inputs if q.enabled]
    v[1].default_value, v[2].default_value = (*lin(dark), 1), (*lin(bright), 1)
    n["region_enabled"].inputs[1].default_value = ink
    if "outline_behind" in n:  # another shot uses a different region, so the capsule shadow stays still
        n["outline_behind"].inputs[1].default_value = -1e9


def clear_region():
    _set_region(None, [], "#FFFFFF", "#FFFFFF", 0.0)


def round_region(center, rx, ry, heading, bright="#C9B3B4", dark="#A08E96"):
    """Every point inside the shadow tube: projected to the ground along `heading` (the direction the sun comes FROM), it lands in the oval (center, rx, ry)."""
    h = V(heading)
    a, b = h.x / h.z, h.y / h.z
    _set_region([((1 / rx, 0, -a / rx), -center[0] / rx), ((0, 1 / ry, -b / ry), -center[1] / ry)], [], bright, dark)


# ───────────────────────── c4: round shadow
def round_shadow(center, r, sides=4, item_name="shade round", flatten=.5, shade_people=True, z=.07, thick=None):
    """Soft round shadow on the ground: three flat steps, the outer one closest to the ground color. `center` (x, y), `r` half width, `flatten` flattening in depth,
    `thick` ground color under the shadow. `shade_people`: a person standing in the shadow darkens too, the shadow edge sweeping across the shirt.
    To make the shadow arrive: move `center` in from outside the frame."""
    c = village.SCENE_LOOKS[sides]
    thick = thick or "#CDB394"
    for i, (k, m) in enumerate(((1.12, .32), (1.055, .62), (.99, 1.0))):
        solids.cast_shadow(f"{item_name} {i}", center[0], center[1], r * k, r * k * flatten, village.flat_color(_mix_colors(thick, c["shade"], m)), z + i * .012, 72)
    if shade_people:
        # the shadow tube is built nearly vertical: with the true afternoon sun the shadow only licks the ankles, and children do not see the person being
        # covered
        h = c["sun"]
        round_region(center, r, r * flatten * 1.6, (h[0] * .3, h[1] * .1, 1))


def _mix_colors(a, b, k):
    x = [p + (q - p) * k for p, q in zip(lin(a), lin(b))]
    return "#" + "".join(f"{round(255 * clamp(v * 12.92 if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055)):02X}" for v in x)


# ───────────────────────── fetching the meshes of an object just built
def _objects_by_prefix(prefixes):
    """Objects present in this frame whose names start with one of the `prefixes` prefixes."""
    prefixes = (prefixes,) if isinstance(prefixes, str) else tuple(prefixes)
    ds = [t for t in solids._present if t.startswith(prefixes)]
    if not ds:
        raise ValueError(f"no object name starts with {prefixes}: cast shadows AFTER building the objects")
    return sorted(ds)


def _mesh_vertices(item_name):
    me = solids._ob[item_name].data
    d = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", d)
    return d.reshape(-1, 3).astype(float)


def _mesh_faces(item_name):
    return [tuple(p.vertices) for p in solids._ob[item_name].data.polygons]


def _put_mesh(item_name, peak, expression, swatch):
    """Like `solids.build_mesh` but takes numpy arrays; `expression` is a function, called only the first time."""
    if item_name not in solids._ob:
        build_mesh(item_name, [Vector(v) for v in peak], expression(), swatch, 0)
        return
    solids._present.add(item_name)
    ob = solids._ob[item_name]
    if len(peak) != len(ob.data.vertices):
        raise ValueError(f"mesh {item_name!r}: {len(peak)} vertices, first build had {len(ob.data.vertices)}")
    if ob.data.materials[0] != swatch:
        ob.data.materials[0] = swatch
    solids._cs.pop(item_name, None)
    ob.data.vertices.foreach_set("co", np.asarray(peak, np.float32).ravel())
    ob.data.update()


# ───────────────────────── c15: the shadow stays on the ground
def shadow_left_behind(item_name, prefixes, sides=4, place=None, z=.09, fade_height=9.0, shrink=.6):
    """Oval shadow of a person in the air: as wide as the figure's true reach, lying still on the ground, shrinking as the person rises.
    `place` (x, y): nails the shadow center in one place (as if the shadow were left behind); without it the shadow follows under the belly.
    Returns (center, half width, half depth)."""
    c = village.SCENE_LOOKS[sides]
    p = np.concatenate([_mesh_vertices(t) for t in _objects_by_prefix(prefixes)])
    low_part = max(0.0, p[:, 2].min())
    x0, x1 = np.percentile(p[:, 0], (4, 96))
    y0, y1 = np.percentile(p[:, 1], (4, 96))
    k = 1 - (1 - shrink) * smooth_step(low_part / fade_height)
    dx, dy, length = c["lean"]
    deviation = min(1.4, low_part * .25) * length
    center = place or ((x0 + x1) / 2 + dx * (deviation + .5), (y0 + y1) / 2 + dy * deviation)
    rx, ry = max(1.7, (x1 - x0) * .62) * k, max(.6, (y1 - y0) * .34) * k
    solids.cast_shadow(item_name, *center, rx, ry, village.flat_color(c["shade"]), z)
    return center, rx, ry


# ───────────────────────── c39, c55: shadow cast on a plane
def wall_shadow(item_name, prefixes, point_val=(0, 0, 0), normal_dir=(0, -1, 0), heading=(-.55, -.8, .2), swatch="#7C6F92", light_source=None, bank=(), clearance=.05, scale=1.0, center=None):
    """Projects the `prefixes` objects onto the plane through `point_val` with normal `normal_dir` (default: an upright wall facing the camera). Sun from `heading`,
    or a point light at `light_source`. `bank`: name fragments to leave out (e.g. back spikes). `scale`, `center`: scale the shadow about a point to make it
    larger than the person. Returns the shadow's bounding box (min, max)."""
    q, n = np.array(V(point_val), float), np.array(V(normal_dir).normalized(), float)
    low, hi = np.full(3, 1e9), np.full(3, -1e9)
    for t in _objects_by_prefix(prefixes):
        if any(b in t for b in bank):
            continue
        p = _mesh_vertices(t)
        d = p - np.array(V(light_source), float) if light_source is not None else np.broadcast_to(-np.array(V(heading), float), p.shape)
        m = d @ n
        m = np.where(np.abs(m) < 1e-4, -1e-4, m)
        p = p + d * (((q - p) @ n) / m)[:, None]
        if scale != 1.0:
            g = np.array(V(center if center is not None else point_val), float)
            p = g + (p - g) * scale
        p += n * clearance
        low, hi = np.minimum(low, p.min(0)), np.maximum(hi, p.max(0))
        _put_mesh(f"{item_name}|{t}", p, lambda t=t: _mesh_faces(t), village.flat_color(swatch))
    return V(low), V(hi)


# ───────────────────────── c37: shadow cast on skin
def _capsule_nodes():
    """Nodes for a shadow composed of capsules: any point that, looking back up the sun ray, hits a capsule and lies hidden behind it, is in shadow."""
    n = _zones()
    l = solids._light_group().links
    if "outline_heading" in n:
        return n

    def vt(operation_name, item_name="", *enter):
        m = n.new("ShaderNodeVectorMath")
        m.operation = operation_name
        if item_name:
            m.name = item_name
        for k, q in enumerate(enter):
            if q is not None:
                l.new(q, m.inputs[k])
        return m

    def num(operation_name, *enter, clamp_=False):
        m = n.new("ShaderNodeMath")
        m.operation, m.use_clamp = operation_name, clamp_
        for k, q in enumerate(enter):
            if q is not None:
                l.new(q, m.inputs[k])
        return m

    position = n.new("ShaderNodeNewGeometry").outputs["Position"]
    along = vt("DOT_PRODUCT", "outline_heading", position).outputs["Value"]
    w = vt("MULTIPLY_ADD", "outline_flat")  # remove the component along the sun ray: vi − h (vi·h)
    l.new(along, w.inputs[0]); l.new(position, w.inputs[2])
    sum_total = None
    for i in range(MAX_CAPSULES):
        a = vt("SUBTRACT", f"outline{i} a", w.outputs[0])
        u = num("MULTIPLY", vt("DOT_PRODUCT", f"outline{i} d", a.outputs[0]).outputs["Value"], clamp_=True)
        u.inputs[1].default_value = 1
        g = vt("MULTIPLY", f"outline{i} e", u.outputs[0])
        r = num("MULTIPLY_ADD", u.outputs[0])
        r.name = f"outline{i} r"
        empty = num("LESS_THAN", vt("DISTANCE", "", a.outputs[0], g.outputs[0]).outputs["Value"], r.outputs[0]).outputs[0]
        sum_total = num("MAXIMUM", sum_total, empty).outputs[0] if sum_total else empty
    beyond = num("LESS_THAN", along)
    beyond.name = "outline_behind"
    l.new(num("MULTIPLY", sum_total, beyond.outputs[0]).outputs[0], n["region_merged"].inputs[1])
    return n


def shadow_on_skin(outline, enter, scale=1.0, bright="#AE98A0", dark="#FFFFFF"):
    """Casts a shadow on skin and on every `cel` object hidden behind along the sun ray. `outline` are capsules (point, point, radius, radius) describing
    the figure at THIS very frame: `side_props.bird_prop(...)["shade"]`, `ear_capsules(...)`. `enter=(point on the bird, point on the cheek)`: the sun goes from the first
    to the second; take one fixed pair for the whole shot (from the resting perch), do not follow the bird frame by frame, or the shadow stands still.
    `scale` < 1 shrinks the shadow about the first point so it fits entirely on the cheek.
    The more horizontal the direction (bird on the camera side of the cheek), the more the shadow looks like a bird in profile. Where the skin is already
    dark the shadow does not darken it further.
    Takes the slot of `round_region` / `light_patch`: use one of them per frame."""
    if len(outline) > MAX_CAPSULES:
        raise ValueError(f"{len(outline)} dots, at most {MAX_CAPSULES}")
    n = _capsule_nodes()
    angle, h = V(enter[0]), (V(enter[0]) - V(enter[1])).normalized()

    def flatten_(p):
        q = angle + (V(p) - angle) * scale
        return q - h * q.dot(h)

    n["outline_heading"].inputs[1].default_value = h
    n["outline_flat"].inputs[1].default_value = -h
    for i in range(MAX_CAPSULES):
        a, b, r, q = outline[i] if i < len(outline) else ((0, 0, 0), (0, 0, 1), -1, -1)
        a, b = flatten_(a), flatten_(b)
        d = b - a
        n[f"outline{i} a"].inputs[1].default_value = a
        n[f"outline{i} d"].inputs[1].default_value = d / max(1e-6, d.length_squared)
        n[f"outline{i} e"].inputs[1].default_value = d
        n[f"outline{i} r"].inputs[1].default_value, n[f"outline{i} r"].inputs[2].default_value = (q - r) * scale, r * scale
    _set_region(None, [((0, 0, 0), -1)], bright, dark)
    n["outline_behind"].inputs[1].default_value = min(V(p).dot(h) for v in outline for p in v[:2]) - .6


def ear_capsules(P, r=.2, num=6):
    """Capsules for a rice ear drooping along the points `P`: the grains separate, alternating on both sides."""
    out = []
    for k in range(num):
        a = solids.cr([V(p) for p in P], k / num)
        b = solids.cr([V(p) for p in P], (k + .8) / num)
        out.append((a, b + (b - a) * .1, r * .55, r))
    return out


# ───────────────────────── c35: upside-down reflection under water
def _underwater_color(thing, water, k):
    """Color of an object under water: mixed toward the water color, a single tone (no light and dark areas under water)."""
    angle = solids._ob[thing].data.materials[0]
    key_id = next((q for q, m in solids._materials.items() if m == angle), None)
    bright = key_id[0] if isinstance(key_id, tuple) and str(key_id[0]).startswith("#") else "#8A4A3C"
    return village.flat_color(_mix_colors(bright, water, k))


def _underwater_ink(swatch):
    k = ("level water", swatch)
    if k not in solids._materials:
        m = solids._materials[k] = solids.ink().copy()
        next(q for q in m.node_tree.nodes if q.type == "EMISSION").inputs[0].default_value = (*lin(swatch), 1)
    return solids._materials[k]


def water_mirror(S, prefixes, t=0.0, heel_z=0.0, water_z=-.3, edge_line=None, water="#A9CFCB", phase_mix=.3, ripple=.2, pull=0.0, item_name="mirror", water_ink="#5D6F78", bank=("bright",)):
    """Upside-down reflection of the `prefixes` objects: flipped through the ground under the heels (`heel_z`), viewed from the camera as placed, then spread on
    the water surface `water_z`, so real heels and reflected heels always touch however the ogre steps. `edge_line`: y of the bank edge; what falls behind the
    edge hides under the bank. `ripple`: amplitude of the horizontal ripple, growing away from the edge. `pull`: pulls the whole reflection toward the camera
    by that many units, when the stance foot is back from the bank edge and the two heels should still touch.
    Call after placing the camera and building the figure. The bank should be low (≤ .35) and the ogre's feet close to the edge (≤ 1.5 units),
    otherwise the ground in between cuts the two heels apart."""
    o = np.array(S._camera_obj.location, float)

    def spread_flat(p):
        """Virtual point under water → point on the water surface that coincides with it as seen from the camera."""
        d = p - o
        length = np.linalg.norm(d, axis=1)
        hit_dist = (water_z - o[2]) / np.minimum(d[:, 2], -1e-3)  # fraction of the way from the camera to the virtual point where the water surface is met
        # squash the whole figure into a thin layer just above the water while keeping front-to-back order; points not yet at the water (at the heel) stay put
        p = o + d * np.where(hit_dist < 1, hit_dist + (1 - hit_dist) * .012 - .6 / length, 1.0)[:, None]
        far = np.maximum(0, (edge_line if edge_line is not None else p[:, 1].max()) - p[:, 1])
        p[:, 0] += ripple * np.minimum(1, far / 2.5) * (np.sin(p[:, 1] * 1.25 + t * 4.2) + .35 * np.sin(p[:, 1] * 2.9 - t * 5.5)) * (1 + far * .05)
        return p

    for v in _objects_by_prefix(prefixes):
        if any(b in v for b in bank):
            continue
        ob, p = solids._ob[v], _mesh_vertices(v)
        flipped = p * (1, 1, -1) + (0, -pull, 2 * heel_z)
        _put_mesh(f"{item_name}|{v}", spread_flat(flipped), lambda v=v: _mesh_faces(v), _underwater_color(v, water, phase_mix))
        if "outline" in ob.modifiers:  # ink lines under water: a shell puffed along the normals, flipped so its faces turn inward
            n = np.empty(p.size, np.float32)
            ob.data.vertex_normals.foreach_get("vector", n)
            _put_mesh(f"{item_name} stroke|{v}", spread_flat(flipped + n.reshape(-1, 3) * (1, 1, -1) * ob.modifiers["outline"].thickness), lambda v=v: _mesh_faces(v), _underwater_ink(water_ink))


def water_ripples(t, x, edge_line, z=-.3, step_size=(), width=7.0, beyond=8.0, item_name="ripple", swatch="#D8ECE8", num=6):
    """Bright water streaks crossing the reflection, drifting slowly toward the camera; each stomp `step_size` = [(second, x)] pushes out one arc-shaped
    ripple from the foot of the bank."""
    for i in range(num):
        u = (i / num + t * .07) % 1
        y = edge_line - .5 - beyond * u ** 1.25
        w = width * (.2 + .32 * math.sin(i * 2.4 + 1) ** 2) * math.sin(math.pi * min(1, u * 1.15 + .08)) ** .5
        cx = x + width * .3 * math.sin(i * 1.9 + t * .5)
        g = (.07 + .13 * u)
        flat_patch(f"{item_name} streak{i}", [(cx + w * a, y + g * b * math.cos(a * math.pi / 2) + .1 * math.sin(a * 5 + t * 3), z + .3 + .001 * i) for a, b in
                               [(k / 14 - 1, 1) for k in range(29)] + [(1 - k / 14, -1) for k in range(1, 28)]], village.flat_color(swatch))
    for i, (t0, bx) in enumerate(step_size):
        u = (t - t0) / .9
        r = 1.2 + 4.2 * (1 - (1 - clamp(u)) ** 2)
        d = .16 * (1 - clamp(u)) if 0 <= u <= 1 else 0.0
        P = [math.pi * k / 40 for k in range(41)]
        flat_patch(f"{item_name} ring{i}", [(bx + (r + s * d) * math.cos(a), edge_line - .05 - (r + s * d) * .42 * math.sin(a), z + .31) for s, ds in ((1, P), (-1, P[::-1])) for a in ds], village.flat_color(swatch))


# ───────────────────────── c55–c57: lamp shining through the door
def _light_pyramid(lamp, o):
    """The planes (inward normal, offset) of the pyramid from the lamp point through the four-cornered opening `o`, plus the opening's own plane
    (outer side only)."""
    lamp, o = V(lamp), [V(p) for p in o]
    middle = sum(o, V((0, 0, 0))) / 4
    out = []
    for a, b in zip(o, o[1:] + o[:1]):
        n = (a - lamp).cross(b - lamp).normalized()
        if n.dot(middle - lamp) < 0:
            n = -n
        out.append((n, -n.dot(lamp)))
    n = (o[1] - o[0]).cross(o[3] - o[0]).normalized()
    if n.dot(middle - lamp) < 0:
        n = -n
    out.append((n, -n.dot(middle)))
    return out


def _clip_polygon(P, n, d):
    """Clips polygon `P`, keeping the side n·p + d ≥ 0."""
    out = []
    for a, b in zip(P, P[1:] + P[:1]):
        x, y = n.dot(a) + d, n.dot(b) + d
        if x >= 0:
            out.append(a)
        if x * y < 0:
            out.append(a.lerp(b, x / (x - y)))
    return out


def light_patch(lamp, o, yard, far=40.0, item_name="sheet bright", shade_people=True, bright="#FFE9C2", dark="#D99A5E", ink=1.0):
    """A lamp at `lamp` shining through the opening `o` (four corners in order, world coordinates) forms a pyramid of light with hard edges.

    yard   [(z, color, cuts)]: each surface gets a patch of light (porch, yard); `cuts` is a list of (point, direction) keeping the `direction` side
           (so the porch patch stops at the porch edge), or ().
    bright, dark   the warm lamp tints the light and dark areas of figures INSIDE the beam; outside the beam it is the scene's cool light. A hand crossing
           the edge changes color exactly at the edge.
    Returns the light-patch polygons (lists of Vectors) in the order of `yard`, for placing figures and checking the edges."""
    expression = _light_pyramid(lamp, o)
    if shade_people:
        _set_region(None, expression, bright, dark, ink)
    out, d0 = [], V(lamp)
    for i, (z, swatch, hit_dist) in enumerate(yard):
        P = [V((d0.x + a * far, d0.y + b * far, z)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for n, d in [*expression, *((V(h), -V(h).dot(V(q))) for q, h in hit_dist)]:
            P = _clip_polygon(P, n, d) if P else P
        out.append(P)
        if not P:
            continue
        N = 14  # fixed vertex count: if short, repeat the last vertex
        middle = sum(P, V((0, 0, 0))) / len(P)
        build_mesh(f"{item_name} {i}", [middle] + [P[min(k, len(P) - 1)] for k in range(N)], [(0, 1 + k, 1 + (k + 1) % N) for k in range(N)], village.flat_color(swatch) if isinstance(swatch, str) else swatch, 0, False)
    return out


def beam_distance(lamp, o, p):
    """Signed distance from point `p` to the nearest edge of the light beam: positive means inside. Used to time the fingertip touching the edge."""
    return min(n.dot(V(p)) + d for n, d in _light_pyramid(lamp, o))


def door_corners(N, a, width, z0, z1, b=5.0):
    """Four corners of one opening on the house front (the `N` frame of `village.house_frame` or `village.Placement`): the front door is
    `door_corners(N, -4.5, 5.5, 1, 12)`."""
    return [N(a - width / 2, b, z0), N(a + width / 2, b, z0), N(a + width / 2, b, z1), N(a - width / 2, b, z1)]
