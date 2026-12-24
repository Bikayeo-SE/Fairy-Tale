"""Talk gesture poses for glTF meshes: COMPOSE the gesture angles onto the `idle` pose, do not key to identity.

Runs outside Blender (no `bpy`/`mathutils` import) so tests can lock it down. The `bpy` part is in
`build_scene.build_talk_actions`, same pattern as `rig_refine.py`/`atlas.py`.

WHY NOT KEY TO IDENTITY. With the mannequin rig (`figure_builder`) identity is exactly the arms-down rest pose,
so keying non-gesture bones to identity is harmless. With CC0 meshes it is NOT: the rest pose of
`child_girl.glb` (Kenney) is an A-pose with BOTH ARMS STRAIGHT OUT, and it is the `idle` clip that lowers them
(measured 2026-09-28: the first frame of `idle` rotates `arm-left` −45° Z, `arm-right` +45° Z from rest). Keying
identity means that every time a gesture plays, the character snaps back to the A-pose: exactly the "NLA blend
dissolves into T-pose" class of bug, seen on the t=1.56 s frame of the `stage3d-mesh` render: both arms straight
out during `talk_c`, while `talk_c` only rotates the LEFT arm.

HOW: base = the pose of the first `idle` frame; each bone is keyed `idle_quat @ gesture_quat` (the gesture
rotates in the LOCAL frame already rotated by idle). "−38°" then means "38° from where the arm normally hangs".
Bones absent from the gesture get exactly the idle pose: ALL bones are still keyed (D-044), only the base
changes.

Composing onto idle makes the BASE pose right but does not by itself make the swing DIRECTION right: the swing
axis is specific to each rig. The swing direction is decided by the archetype's `gesture_angles` table (D-050),
not by this module.
"""

from __future__ import annotations

import math
import re

Quat = tuple[float, float, float, float]  # (w, x, y, z), same order as `mathutils.Quaternion`
Vec3 = tuple[float, float, float]

IDENTITY_QUAT: Quat = (1.0, 0.0, 0.0, 0.0)
ORIGIN: Vec3 = (0.0, 0.0, 0.0)

_CHANNEL_PATH = re.compile(r'^pose\.bones\["(?P<bone>(?:[^"\\]|\\.)*)"\]\.(?P<channel>rotation_quaternion|location)$')


class TalkPoseError(ValueError):
    pass


def base_clip(clips: list[dict]) -> str:
    """Clip used as the BASE pose for talk gestures: "sitting" if the character sits in the scene, else "idle" (D-068)."""
    return "sitting" if any(c["name"] == "sitting" for c in clips) else "idle"


def quat_multiply(a: Quat, b: Quat) -> Quat:
    """Hamilton product `a @ b`: applies `b` first then `a`, like `mathutils.Quaternion.__matmul__`."""
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    )


def normalize_quat(q: Quat) -> Quat:
    n = math.sqrt(sum(c * c for c in q))
    if n < 1e-9:
        raise TalkPoseError(f"degenerate quaternion {q!r}")
    return tuple(c / n for c in q)  # type: ignore[return-value]


def euler_xyz_deg(angles: Vec3) -> Quat:
    """Euler 'XYZ' (degrees) → quaternion, matching `mathutils.Euler(..., 'XYZ').to_quaternion()`.

    Blender 'XYZ' applies X first, then Y, then Z (matrix Rz·Ry·Rx), so the quaternion = qz @ qy @ qx.
    """
    rx, ry, rz = (math.radians(g) / 2.0 for g in angles)
    qx = (math.cos(rx), math.sin(rx), 0.0, 0.0)
    qy = (math.cos(ry), 0.0, math.sin(ry), 0.0)
    qz = (math.cos(rz), 0.0, 0.0, math.sin(rz))
    return quat_multiply(qz, quat_multiply(qy, qx))


def idle_base(swatch: dict[str, dict[int | str, float]]) -> dict[str, tuple[Quat, Vec3]]:
    """Base pose from the fcurve samples of `idle` at its first frame: `{data_path: {array_index: value}}`.

    Returns `{bone name: (quat, location)}` only for bones that have a channel in `idle`; a missing channel takes
    the rest value (identity quat / zero origin). The `array_index` key is normalised to `int` RIGHT HERE: the
    samples may have been through JSON (keys become strings), see the "JSON has no numeric keys" pitfall of the
    2026-09-28 plan. Paths that are not a pose bone rotation/translation channel are skipped (e.g. `scale`,
    object channels).
    """
    raw_take: dict[str, dict[str, dict[int, float]]] = {}
    for route, channel_values in swatch.items():
        m = _CHANNEL_PATH.match(route)
        if not m:
            continue
        item_name = m.group("bone").replace('\\"', '"').replace("\\\\", "\\")
        raw_take.setdefault(item_name, {}).setdefault(m.group("channel"), {}).update(
            {int(i): float(v) for i, v in channel_values.items()}
        )
    out: dict[str, tuple[Quat, Vec3]] = {}
    for item_name, channel in raw_take.items():
        q = channel.get("rotation_quaternion", {})
        loc = channel.get("location", {})
        quat = normalize_quat(tuple(q.get(i, IDENTITY_QUAT[i]) for i in range(4)))  # type: ignore[arg-type]
        out[item_name] = (quat, tuple(loc.get(i, 0.0) for i in range(3)))  # type: ignore[misc]
    return out


def gesture_pose(
    rig_bone_name: list[str] | tuple[str, ...],
    base_layer: dict[str, tuple[Quat, Vec3]],
    angles: dict[str, Vec3],
) -> dict[str, tuple[Quat, Vec3]]:
    """FULL pose of one gesture: EVERY bone in `rig_bone_name` (D-044), quat = base @ gesture.

    A bone not in `base_layer` (idle does not key it) takes rest; a bone not in `angles` keeps exactly the idle pose.
    `location` is always taken from idle: it does NOT inherit the bob of `walk` (D-044).
    """
    unknown = sorted(set(angles) - set(rig_bone_name))
    if unknown:
        raise TalkPoseError(f"gesture points to bones {unknown} that are not in the armature")
    out = {}
    for item_name in rig_bone_name:
        q0, loc0 = base_layer.get(item_name, (IDENTITY_QUAT, ORIGIN))
        g = angles.get(item_name)
        q = q0 if g is None else normalize_quat(quat_multiply(q0, euler_xyz_deg(g)))
        out[item_name] = (q, loc0)
    return out
