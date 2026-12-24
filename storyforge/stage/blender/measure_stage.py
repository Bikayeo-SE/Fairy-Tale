"""Sample bone positions frame by frame into JSON: the measurements for the three §6.4 acceptance criteria. RUNS
INSIDE BLENDER, renders nothing.

    blender -b --factory-startup -P measure_stage.py -- <scene_plan.json> <assets_dir> <out_dir>

Reuses the build function of `build_scene.py` itself (`build(render=False)`, Task 8) so that it measures exactly
what will be rendered, not a parallel build that could drift. Imports NOTHING from `storyforge` (see the
`build_scene.py` docstring): Blender's interpreter does not have the project's sys.path.

Acceptance thresholds (compared in the pure Python layer, see `storyforge/stage/measure.py`, NOT here):
`foot_slide_px < 2.0` · `stride_ratio >= 0.35` · `wrist_std_ratio >= 0.04` (spec §6.4).
"""

import json
import math
import sys
from pathlib import Path

import bpy

# Same reason as build_scene.py: the Windows console may not be on the UTF-8 codepage, and the warnings
# here contain non-ASCII characters: force the encoding so one print() does not bring down the whole measurement run.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))

# The SAME argument form as build_scene.py (<plan> <assets> <out_dir>): measure_stage.py does not itself read
# assets_dir (build_scene.py re-reads these three arguments from sys.argv when imported below); the form is
# kept so that `import build_scene` can reuse that very module without changing how it is called.
_argv = sys.argv[sys.argv.index("--") + 1:]
PLAN_PATH, OUT_JSON = Path(_argv[0]), Path(_argv[2]) / "measure.json"

# A ray nearly parallel to the floor (fwd ≈ 0) sends the metre→pixel conversion to infinity: same spirit as _EPS in
# geometry.py, redeclared here because that module cannot be imported.
_EPS = 1e-9


def _find_armature(root):
    """Walk the WHOLE subtree of `root` to find the ARMATURE object, not only direct children.

    Task 8 creates `char_<id>` as an Empty (motion root), separate from everything glTF imports: the root
    itself is never an armature. Depending on how the CC0 mesh file is structured, glTF may nest the armature
    more than one level below the root (e.g. an outer wrapper node), so the whole tree has to be walked instead of
    looking only at direct children as the first draft of the brief did: missing one level would SILENTLY skip that character (`arm`
    comes out `None`, the loop `continue`s without saying why), exactly the output-instead-of-error class of bug this
    measuring tool exists to block.
    """
    stack = list(root.children)
    while stack:
        obj = stack.pop()
        if obj.type == "ARMATURE":
            return obj
        stack.extend(obj.children)
    return None


def _camera_from_plan(plan):
    """(height_m, pitch_rad, focal_px) derived backwards from `camera[0]` in the plan.

    `geometry.camera_pose` (storyforge/stage/geometry.py, NOT importable here: this script runs
    inside Blender) places the Blender camera with:
        loc = (0, 0, height_m)
        rot_rad = (pi/2 - pitch_rad, 0, 0)
    so backwards: height_m = loc[2], pitch_rad = pi/2 - rot_rad[0]. `solve_camera` (same file) computes
    focal_px = focal_mm / sensor_mm * WIDTH (the WIDTH: `output[0]`, see the sensor_fit comment at the top of
    build_scene.py).
    """
    ck = plan["camera"][0]
    height_m = ck["loc"][2]
    pitch_rad = math.pi / 2 - ck["rot_rad"][0]
    focal_px = plan["focal_mm"] / plan["sensor_mm"] * plan["output"][0]
    return height_m, pitch_rad, focal_px


def _px_per_m_at_depth(depth_y, height_m, pitch_rad, focal_px):
    """Number of pixels per metre, at a point of depth `depth_y` (metres) and height Z ≈ 0 (the floor).

    From `geometry.project_point` (Z = 0): `fwd = Y·cos(pitch) − (0 − height_m)·sin(pitch)
    = Y·cos(pitch) + height_m·sin(pitch)`; pixels per metre at that depth is `focal_px / fwd` (the derivative
    of `project_point` in X, which is the factor multiplying X in the projection formula). Z ≈ 0 is used for both the
    foot (correct, the foot always touches the floor in stance) and the wrist (approximate: the wrist is a little above the floor, the error
    is small compared with the 2 px threshold in question); do NOT make up a "character of height h fills half the frame" ratio as the first
    draft of the brief did, since that has no geometric basis and breaks one of the three acceptance criteria.
    """
    fwd = depth_y * math.cos(pitch_rad) + height_m * math.sin(pitch_rad)
    if abs(fwd) < _EPS:
        fwd = math.copysign(_EPS, fwd or 1.0)
    return focal_px / fwd


def _slide_px(runs, height_m, pitch_rad, focal_px):
    """Largest horizontal displacement (canvas px) of the foot within each ground contact stint."""
    far = 0.0
    for run in runs:
        if len(run) < 2:
            continue
        slide_m = max(p[0] for p in run) - min(p[0] for p in run)
        depth_y = sum(p[1] for p in run) / len(run)  # the floor is not tilted so Y changes very little
        far = max(far, slide_m * _px_per_m_at_depth(depth_y, height_m, pitch_rad, focal_px))
    return far


def main():
    import build_scene  # must be imported AFTER the sys.path insert above
    import limb
    import stance
    import walk_path

    # build_scene.build(render=False) builds exactly what will be rendered, without the cost of rendering.
    # It returns n_frames computed from the plan: use that value to measure exactly what will be rendered, rather than
    # recomputing it with an identical formula (that would be a parallel build that drifts if the formula changes).
    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    n_frames = build_scene.build(render=False)
    height_m, pitch_rad, focal_px = _camera_from_plan(plan)

    out = {}
    for cp in plan["cast"]:
        root = bpy.data.objects.get(f"char_{cp['char']}")
        if root is None:
            raise SystemExit(
                f"measure_stage: motion root object char_{cp['char']!r} not found — "
                f"did build_scene.build() build this character correctly?"
            )
        arm = _find_armature(root)
        if arm is None:
            raise SystemExit(
                f"measure_stage: char_{cp['char']!r} has no armature anywhere in its subtree — "
                f"cannot measure, not skipping silently"
            )

        bones = cp["bones"]
        for key in ("foot_r", "hand_r"):
            if key not in bones:
                raise SystemExit(
                    f"measure_stage: character {cp['char']!r} is missing bones.{key} in the plan — "
                    f"check config/cast/{cp['archetype']}.yaml"
                )
        bone_foot, bone_wrist = bones["foot_r"], bones["hand_r"]
        # `foot_l` to know which foot is BEARING weight (the lower one): see rule 3 in `stance.contact_stints`.
        # If the archetype has not declared it, skip that rule instead of blowing up: it tightens, it is not mandatory.
        bone_foot_l = bones.get("foot_l")
        # Likewise `hand_l`: measure BOTH wrists then take the one that moves more: see
        # `limb.largest_local_variance` for why tracking only the right hand is a lottery measurement.
        bone_wrist_l = bones.get("hand_l")

        pb = arm.pose.bones
        if bone_foot not in pb:
            raise SystemExit(
                f"measure_stage: armature of {cp['char']!r} has no bone {bone_foot!r} "
                f"(bones.foot_r) — actual bones: {[b.name for b in pb]}"
            )
        if bone_wrist not in pb:
            raise SystemExit(
                f"measure_stage: armature of {cp['char']!r} has no bone {bone_wrist!r} "
                f"(bones.hand_r) — actual bones: {[b.name for b in pb]}"
            )

        feet: list[tuple[float, float, float]] = []
        wrists: list[tuple[float, float, float]] = []
        roots: list[tuple[float, float, float]] = []
        yaws: list[float] = []
        other_feet: list[tuple[float, float, float]] = []
        other_wrists: list[tuple[float, float, float]] = []
        for f in range(1, n_frames + 1):
            bpy.context.scene.frame_set(f)
            bpy.context.view_layer.update()
            v = arm.matrix_world @ pb[bone_foot].head
            feet.append((v.x, v.y, v.z))
            v = arm.matrix_world @ pb[bone_wrist].head
            wrists.append((v.x, v.y, v.z))
            rt = root.matrix_world.translation
            roots.append((rt.x, rt.y, rt.z))
            yaws.append(root.matrix_world.to_euler().z)
            if bone_foot_l and bone_foot_l in pb:
                v = arm.matrix_world @ pb[bone_foot_l].head
                other_feet.append((v.x, v.y, v.z))
            if bone_wrist_l and bone_wrist_l in pb:
                v = arm.matrix_world @ pb[bone_wrist_l].head
                other_wrists.append((v.x, v.y, v.z))

        h = cp["height_m"]

        # Stance foot slide: the largest horizontal displacement of the foot, measured WITHIN EACH contiguous GROUND
        # CONTACT STINT (Z near the lowest point observed ± 2 cm animation tolerance), not over all "ground contact"
        # frames of the scene pooled together: a foot between two steps leaves the floor (kicks up) then
        # TOUCHES DOWN AGAIN at a completely different X while meeting the near-bottom Z condition both times, so pooling would compute
        # exactly the distance the character WALKED (stride × number of steps), not the slide of one stance:
        # that number is always far above the 2 px threshold, even when the stance foot does not slide at all.
        # Measured IN WORLD SPACE (not relative to the root): a correct stance means the foot STAYS
        # STILL on the floor while the body passes over it: making it root-relative would hide the very slide to be measured.
        # Splitting contact stints (and dropping turning frames) is in `stance.contact_stints`: a PURE module with
        # its own tests runnable outside Blender. See its docstring for why the body turn does not count.
        runs = stance.contact_stints(feet, yaws, other_feet or None)

        # Since v13 a character standing on the spot squashes and stretches keeping volume (`acting`): the two legs splaying and closing around the root is
        # DELIBERATE, not ice skating. With acting, `foot_slide_px` only considers frames inside the `walk` windows (where foot pinning is
        # promised), and the rest is reported separately in `foot_spread_px` so it stays visible (D-069).
        walk_spans = [(1 + round(c["start_s"] * plan["fps"]), 1 + round(c["end_s"] * plan["fps"])) for c in cp["clips"] if c["name"] == "walk"]
        if cp.get("acting"):
            foot_spread_px = _slide_px(runs, height_m, pitch_rad, focal_px)
            # One walking leg at a time: joining the legs would glue the last stance of one leg to the first of the next, giving a
            # fake slide equal to the whole rest between the two legs (D-070).
            runs = []
            for a, b in walk_spans:
                inside = range(a - 1, min(b, n_frames))
                runs += stance.contact_stints(
                    [feet[i] for i in inside], [yaws[i] for i in inside], [other_feet[i] for i in inside] if other_feet else None,
                )
        else:
            foot_spread_px = 0.0
        foot_slide_px = _slide_px(runs, height_m, pitch_rad, focal_px)

        # `px_per_m`/`focal_px` above are computed from `plan["output"]`: the CANVAS size Blender actually
        # renders (frame × canvas_scale, see plan.py build_scene_plan), not the RELEASE frame that
        # spec §6.4 refers to (compose.py afterwards crops/zooms down to the release frame). Without dividing back,
        # `foot_slide_px` is judged stricter than reality by exactly canvas_scale times (~1.2×). `release_width`
        # (plan v4) carries the RELEASE width so it can be divided out as `canvas_scale = output[0] / release_width`
        # without importing storyforge (this script cannot, see the docstring at the top of the file).
        canvas_scale = plan["output"][0] / plan["release_width"]
        foot_slide_px /= canvas_scale
        foot_spread_px /= canvas_scale

        # Stride: HORIZONTAL position RELATIVE to the ROOT (minus the root position of the same frame): measuring in world
        # space as before gives exactly the distance the character WALKED (the root drifts too), not
        # the true amplitude of the step relative to the body. Only root-relative measures "how far the leg swings in front of/behind
        # the body", the meaning of "stride" in spec §6.4.
        #
        # Take BOTH horizontal axes and combine them, not just X: the character's walking direction is decided by `facing_deg`,
        # so the axis of leg swing in world space changes per scene: facing the camera the legs swing
        # along Y, crossing the stage along X. The old version read only `p[0]`, so it was right by chance in the
        # scenes where the character walked sideways (which is why it got by until now) and would read ≈ 0 in a scene where the
        # character walks towards the camera, i.e. report a threshold failure for a perfectly normal gait. The legs swing
        # along ONE horizontal line, so the true amplitude = the combination of the two axis amplitudes (D-043 item 5).
        feet_rel = [(p[0] - r[0], p[1] - r[1]) for p, r in zip(feet, roots)]
        if feet_rel:
            x_extent = max(q[0] for q in feet_rel) - min(q[0] for q in feet_rel)
            y_extent = max(q[1] for q in feet_rel) - min(q[1] for q in feet_rel)
            stride_m = math.hypot(x_extent, y_extent)
        else:
            stride_m = 0.0

        # Wrist standard deviation: ALL 3D positions, made root-relative AND with the body rotation undone. The old version
        # looked only at the world Z axis, right when the character faces the camera but missing most of the amplitude
        # when it stands at an angle; the version after that used full 3D but still subtracted in WORLD space, so a
        # body turn sweeps the wrist–root vector and produces variance unrelated to arm movement.
        # See `limb.local_variance` for the A/B measurements proving that point.
        var3 = limb.largest_local_variance((wrists, other_wrists), roots, yaws)

        # Does the root FOLLOW the planned path during `walk` (D-059): none of the other three metrics
        # sees a character marching on the spot then teleporting: see `walk_path.py`.
        deviation_m = walk_path.largest_deviation([(r[0], r[1]) for r in roots], cp["path"], cp["clips"], plan["fps"])

        out[cp["char"]] = {
            "walk_track_ratio": round(deviation_m / h, 4),
            "foot_slide_px": round(foot_slide_px, 4),
            "foot_spread_px": round(foot_spread_px, 4),
            "stride_ratio": round(stride_m / h, 4),
            "wrist_std_ratio": round((var3**0.5) / h, 4),
        }

    if not out:
        print("WARNING measure_stage: the plan has no characters — measure.json will be empty")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("MEASURE_OK")


main()
