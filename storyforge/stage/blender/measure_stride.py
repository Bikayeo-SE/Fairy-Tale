"""Measure `stride_m`: the distance a character travels in ONE cycle of the `walk` clip, in metres, at `height_m`.

    blender -b --factory-startup -P storyforge/stage/blender/measure_stride.py -- <plan> <assets> <out_dir>

Same three-argument form as `build_scene.py`/`measure_stage.py` so that `import build_scene` can reuse that very
module (it re-reads these three arguments from `sys.argv`). Writes `stride.json` into `<out_dir>`.

WHY NOT TYPE A NUMBER BY HAND: CLAUDE.md says it outright: "stride must be derived from the geometry of the clip
itself, typing a number by hand means sliding feet". `stride_m` decides `ClipRef.cycles` (the number of walk
cycles to play in a walking segment), so however wrong it is, the feet slide by exactly that much.

WHY NOT READ THE TRANSLATION OF THE `root` BONE: the `walk` clip of the CC0 mesh (Kenney Mini Characters) is an
IN-PLACE animation: measured 2026-09-28, the root bone sits exactly at (0, 0, 0) at the start, middle and end of
the cycle; it only bobs, it does not travel. There is no translation to read.

HOW IT IS MEASURED: `stance.stride_and_step`: step = the LARGEST separation between the two feet along the walking axis
over the whole cycle, stride = 2 × step. See that function's docstring for why `pinning.root_positions` is NOT used
(it picks the stance foot as "the lower foot", wrong when the clip has a phase with both feet off the floor,
measured 0.017 m) and why `stance.contact_stints` is NOT used (the 2 cm ground contact tolerance does not suit a
clip with high foot lifts, measured 0.069 m).

A CROSS-CHECK is printed alongside: `stride / cycle_duration` must be close to the project's
`plan.WALK_SPEED_MPS`. The two numbers are independent, so agreement is strong evidence; a large gap is a sign
that the wrong clip was measured or that the clip is not a normal gait.

CONVERTING TO `height_m`: the mesh has its own original height (Kenney: 0.7755 m) while the stage works in real
metres according to the declared `height_m` (1.20 m), and `build_scene` scales the character by exactly that
ratio. The stride must be multiplied by the same ratio, otherwise it is the stride of a 0.78 m character.
"""

import json
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))

_argv = sys.argv[sys.argv.index("--") + 1:]
OUT_JSON = Path(_argv[2]) / "stride.json"


def main():
    import build_scene  # must be imported AFTER the sys.path insert above; `build()` does not run by itself on import
    import stance

    plan = build_scene.PLAN
    cp = plan["cast"][0]
    if cp["mesh"].startswith("builtin:"):
        raise SystemExit(
            "measure_stride: builtin: characters already know their stride from `figure.build_actions` "
            "(see storyforge/stage/cast.py) — no measurement needed"
        )

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(build_scene.ASSETS_DIR / cp["mesh"]))
    arm = next((o for o in bpy.context.scene.objects if o.type == "ARMATURE"), None)
    if arm is None:
        raise SystemExit(f"measure_stride: {cp['mesh']} has no armature")

    # Refine the rig with THE SAME function build_scene uses: the raw rig has no foot bones, and this
    # measurement stands or falls on reading the right foot point. Duplicating the bone placement rule here is
    # the surest way to make the measurement drift from the render (see `rig_refine.py`).
    build_scene.refine_rig(arm, cp)

    bones = cp.get("bones") or {}
    item_name = [bones.get("foot_r"), bones.get("foot_l")]
    missing_items = [n for n in item_name if not n or n not in arm.pose.bones]
    if missing_items:
        raise SystemExit(
            f"measure_stride: foot bones {missing_items} are missing after refinement — actual bones: "
            f"{[b.name for b in arm.pose.bones]}"
        )

    walk_name = (cp.get("clip_actions") or {}).get("walk")
    act = bpy.data.actions.get(walk_name)
    if act is None:
        raise SystemExit(
            f"measure_stride: there is no action {walk_name!r} (clips.walk) — actual actions: "
            f"{sorted(a.name for a in bpy.data.actions)}"
        )

    ad = arm.animation_data or arm.animation_data_create()
    # glTF import creates an NLA track for EVERY animation; any remaining track overrides `ad.action` and
    # the measurement reads the wrong clip. Strip them all, as `build_scene.apply_clips` does.
    for tr in list(ad.nla_tracks):
        ad.nla_tracks.remove(tr)
    ad.action = act

    f0, f1 = (round(v) for v in act.frame_range)
    scene = bpy.context.scene
    root_pos = arm.matrix_world.translation.copy()
    footing = {n: [] for n in item_name}
    for fr in range(f0, f1 + 1):
        scene.frame_set(fr)
        bpy.context.view_layer.update()
        a = arm.evaluated_get(bpy.context.evaluated_depsgraph_get())
        for n in item_name:
            # `.tail` not `.head`: same convention as `build_scene.pin_stance_foot`. For `stride_and_step` either end
            # gives the same number (it takes the DIFFERENCE of the two feet, and the head→tail offset is the
            # same on both), but sharing the convention means not having to re-prove that on every read.
            footing[n].append(tuple((a.matrix_world @ a.pose.bones[n].tail) - root_pos))

    raw_stride, raw_step = stance.stride_and_step(footing[item_name[0]], footing[item_name[1]])

    # Original mesh height, measured exactly as build_scene does: only on meshes BELONGING to the armature (a CC0
    # file may carry junk, see `rig_refine.stray_objects`).
    zs = [
        (o.matrix_world @ v.co).z
        for o in bpy.data.objects
        if o.type == "MESH" and o.parent is arm
        for v in o.data.vertices
    ]
    raw_height = max(zs) - min(zs)
    size_ratio = cp["height_m"] / raw_height
    stride = raw_stride * size_ratio

    fps_clip = scene.render.fps
    walk_cycle_s = (f1 - f0) / fps_clip if fps_clip else 0.0
    out = {
        "char": cp["char"],
        "mesh": cp["mesh"],
        "action": walk_name,
        "frames": [f0, f1],
        "fps_clip": fps_clip,
        "cycle_s": round(walk_cycle_s, 4),
        "raw_height_m": round(raw_height, 6),
        "height_m": cp["height_m"],
        "scale": round(size_ratio, 6),
        "raw_step_m": round(raw_step, 6),
        "raw_stride_m": round(raw_stride, 6),
        "stride_m": round(stride, 4),
        # Cross-check: must be close to plan.WALK_SPEED_MPS. The calling script (scripts/measure_stride.py)
        # does the comparison, because this file cannot import storyforge.
        "speed_m_s": round(stride / walk_cycle_s, 4) if walk_cycle_s else None,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    print(f"MEASURE_STRIDE_OK {out['stride_m']}")


if __name__ == "__main__":
    main()
