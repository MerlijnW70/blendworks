import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge.core import Handler

import scene_kit
import scene_profile

PROFILE = scene_profile.load("windsor-chair")
SWEEP_RADIUS = 0.7
SWEEP_STEPS = 12
PAPER = [0.78, 0.77, 0.74]
MACRO_OFFSET = (0.06, -0.12, 0.16)
AGES = (("new", 0.5), ("antique", 180.0))


def sweep_mesh(width, depth, height):
    profile = [(-depth, 0.0)]
    for step in range(SWEEP_STEPS + 1):
        angle = math.pi / 2.0 * step / SWEEP_STEPS
        profile.append((SWEEP_RADIUS * math.sin(angle), SWEEP_RADIUS * (1.0 - math.cos(angle))))
    profile.append((SWEEP_RADIUS, height))
    vertices = [[x, y + 0.9, z] for y, z in profile for x in (-width / 2.0, width / 2.0)]
    faces = [[2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2] for k in range(len(profile) - 1)]
    return vertices, faces


def studio(cmd):
    vertices, faces = sweep_mesh(6.0, 3.0, 3.0)
    cmd("mesh_from_data", name="sweep", vertices=vertices, faces=faces)
    cmd("shade_smooth", name="sweep")
    cmd("material_procedural", name="studio_paper", paper={"color": PAPER, "roughness": 0.9})
    cmd("assign_material", name="sweep", material="studio_paper")
    cmd("set_world", color=[0.04, 0.04, 0.04], strength=1.0)
    cmd("add_light", type="area", name="key", location=[-1.8, -1.9, 2.2], energy=190.0, size=2.2, color=[1.0, 0.97, 0.93])
    cmd("look_at", name="key", point=[0.0, 0.0, 0.5])
    cmd("add_light", type="area", name="fill", location=[2.3, -1.6, 1.2], energy=55.0, size=2.6)
    cmd("look_at", name="fill", point=[0.0, 0.0, 0.5])
    cmd("add_light", type="area", name="top", location=[0.2, 0.4, 3.0], energy=70.0, size=2.4)
    cmd("look_at", name="top", point=[0.0, 0.0, 0.4])
    cmd("add_light", type="area", name="back", location=[0.0, 2.2, 1.6], energy=110.0, size=3.0)
    cmd("look_at", name="back", point=[0.0, 1.0, 0.8])
    cmd("add_camera", name="studio", location=[1.15, -2.75, 1.0], target=[0.0, 0.0, 0.5], lens=60.0)
    cmd("camera_setup", name="studio", fstop=11.0, focus_object="windsor_seat", exposure=-0.2, view_transform="AgX", look="base_contrast")
    wedge = scene_kit.points("windsor_leg_0_wedge").mean(axis=0)
    eye = wedge + MACRO_OFFSET
    cmd("add_camera", name="macro", location=[float(v) for v in eye], target=[float(v) for v in wedge], lens=85.0)
    cmd("camera_setup", name="macro", fstop=16.0, focus_distance=float(sum((eye - wedge) ** 2) ** 0.5), exposure=-0.9, view_transform="AgX", look="base_contrast")


def main():
    os.makedirs(PROFILE.out, exist_ok=True)
    cmd = scene_kit.runner(Handler(PROFILE.out, allow_python=False, desktop=False))
    summary = {"profile": PROFILE.name, "ages": {}}
    for age, years in AGES:
        cmd("new_scene")
        chair = cmd("wood_recipe", recipe="windsor_sack_back", name="windsor", params={"years": years})
        studio(cmd)
        cmd("save_blend", path=f"windsor-{age}.blend")
        renders = {"studio": cmd("render_final", **PROFILE.shot(f"studio-{age}.png", "studio")),
                   "detail": cmd("render_final", **PROFILE.shot(f"detail-{age}.png", "macro"))}
        summary["ages"][age] = {"years": years, "chair": {key: chair[key] for key in ("calls", "joints", "worst_gap", "worst_penetration")}, "renders": renders}
    with open(os.path.join(PROFILE.out, "summary.json"), "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=1, default=str)


if __name__ == "__main__":
    main()
