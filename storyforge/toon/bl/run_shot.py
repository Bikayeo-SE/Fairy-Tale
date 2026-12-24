"""Runs INSIDE Blender: renders the frames of one shot. `blender -b --python run_shot.py -- job.json` (called by `storyforge/toon/workshop.py`)."""

import importlib.util
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import bpy
import solids
from mathutils import Quaternion
from mathutils import Vector as V

MOUTH_OPENINGS = {"A": (.04, .1), "B": (.22, .25), "C": (.5, .3), "D": (.95, .15), "E": (.6, -.35), "F": (.32, -.85), "G": (.15, .1), "H": (.5, .05), "X": (0.0, 0.0)}


class ShotStage:
    """What each shot receives: camera, sun, lights, lines. See docs/12-WORKSHOP-3D.md."""

    def __init__(self, job):
        self.shot, self.length, self.lines = job["shot"], job["length"], job["lines"]
        self.width, self.height = job["width"], job["height"]
        sc = self.sc = bpy.context.scene
        sc.render.engine = "BLENDER_EEVEE_NEXT"
        sc.eevee.taa_render_samples = 8 if job.get("trial") else 16
        sc.view_settings.view_transform = "Standard"
        sc.render.image_settings.file_format, sc.render.image_settings.compression = "PNG", 25
        sc.world = bpy.data.worlds.new("w")
        sc.world.use_nodes = True
        self._base = sc.world.node_tree.nodes["Background"]
        self._sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        self._sun.data.energy, self._sun.data.angle, self._sun.data.use_shadow = 3.2, 0, False
        sc.collection.objects.link(self._sun)
        self._camera_obj = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
        self._camera_obj.data.clip_end, self._camera_obj.data.clip_start, self._camera_obj.data.sensor_fit = 3000, .3, "VERTICAL"
        sc.collection.objects.link(self._camera_obj)
        sc.camera = self._camera_obj
        self.sun()
        self.sky_color("#F2E6CC")
        solids.set_lights()

    def camera(self, o, gaze, angle=26.0, tilt=0.0):
        """Places the camera at `o` looking at `gaze`; `angle` is the VERTICAL field of view. Call BEFORE building objects, since line thickness
        is computed from the framing."""
        o, gaze = V(o), V(gaze)
        q = (gaze - o).to_track_quat("-Z", "Y")
        self._camera_obj.location = o
        self._camera_obj.rotation_euler = (q @ Quaternion((0, 0, 1), math.radians(tilt))).to_euler()
        self._camera_obj.data.angle_y = math.radians(angle)
        self.visible_height = 2 * (gaze - o).length * math.tan(math.radians(angle) / 2)  # number of units visible vertically at the look-at point
        solids.LINE_THICKNESS[0] = max(.25, min(4.0, self.visible_height / 22))

    def sun(self, start=(-.45, -.75, .75)):
        """The direction the sun comes FROM. Left (−x), right (+x), in front of the object (−y), above (+z)."""
        self._sun.rotation_euler = (-V(start)).to_track_quat("-Z", "Y").to_euler()

    def sky_color(self, swatch, wolf=False):
        """Sky color. `wolf=False`: the sky is only for looking at, it casts no light on objects, so `cel` can reach the dark tone on the side
        away from the sun."""
        self._base.inputs[0].default_value = (*solids.lin(swatch), 1)
        self._base.inputs[1].default_value = 1
        tree_nodes = self.sc.world.node_tree
        for pot in list(self._base.inputs[1].links):
            tree_nodes.links.remove(pot)
        if not wolf:
            ray = tree_nodes.nodes.get("ray") or tree_nodes.nodes.new("ShaderNodeLightPath")
            ray.name = "ray"
            tree_nodes.links.new(ray.outputs["Is Camera Ray"], self._base.inputs[1])

    def mouth(self, shoulder, t):
        """(open 0..1, spread/pucker −1..1) of `shoulder` at second t of the shot, from the lip-sync of the recorded voice; smoothed over three frames."""
        out = [0.0, 0.0]
        for k, w in ((-1 / 24, .3), (0, .4), (1 / 24, .3)):
            for c in self.lines:
                if c["shoulder"] == shoulder and c["a"] <= t + k < c["b"]:
                    m = next((x[2] for x in c["vis"] if x[0] <= t + k - c["a"] < x[1]), "X" if c["vis"] else "BDC"[int((t + k) * 9) % 3])
                    out = [a + w * b for a, b in zip(out, MOUTH_OPENINGS.get(m, (0, 0)))]
        return tuple(out)


def run_main():
    job = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    S = ShotStage(job)
    sp = importlib.util.spec_from_file_location("shot", job["file"])
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    for i in job["frames"]:
        solids._present.clear()
        m.perform(S, i / 24 * job.get("timing", 1.0))
        for t, o in solids._ob.items():
            o.hide_render = t not in solids._present
        # small copy for cross-checking: the GPU occasionally botches a frame; not needed for previews
        for suffix, scale in (("", 1),) if job.get("trial") else (("", 1), ("-k", 5)):
            S.sc.render.resolution_x, S.sc.render.resolution_y = round(S.width / scale), round(S.height / scale)
            S.sc.render.filepath = f"{job['out']}/{i:05d}{suffix}.png"
            bpy.ops.render.render(write_still=True)


run_main()
