"""A tiny scene for the smoke runner's tests: a lit meadow plane with a stand of cones, rendered through the same profile
handling as the showcase scenes. SMOKE_VARIANT breaks it on purpose: throw (a command error), black (no light, black
world), sun90 (the sun turned 90 degrees), noforest (the cones left out)."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "bridge"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "docs", "examples"))

from blendworks_bridge import Handler

import scene_kit
import scene_profile

PROFILE = scene_profile.load("small-scene")
VARIANT = os.environ.get("SMOKE_VARIANT", "base")
CONES = [(-9.0, 2.0), (-6.0, -1.0), (-3.0, 3.0), (0.0, 0.5), (3.0, 2.5), (6.0, -0.5), (9.0, 3.0), (-4.5, 6.0), (1.5, 6.5), (7.0, 6.0)]


def main():
    os.makedirs(PROFILE.out, exist_ok=True)
    cmd = scene_kit.runner(Handler(PROFILE.out, allow_python=False, desktop=False))
    cmd("new_scene")
    if VARIANT == "throw":
        cmd("delete", names=["no such object"])
    cmd("add_material", name="meadow", base_color=[0.25, 0.45, 0.12, 1.0])
    cmd("add_material", name="needles", base_color=[0.02, 0.08, 0.03, 1.0])
    cmd("add_primitive", type="plane", name="ground", size=40.0)
    cmd("assign_material", name="ground", material="meadow")
    if VARIANT != "noforest":
        for index, (x, y) in enumerate(CONES):
            cmd("add_primitive", type="cone", name=f"fir_{index}", radius=1.2, top_radius=0.0, depth=5.0, location=[x, y, 2.5])
            cmd("assign_material", name=f"fir_{index}", material="needles")
    if VARIANT == "black":
        cmd("set_world", color=[0.0, 0.0, 0.0], strength=0.0)
    else:
        cmd("set_world", color=[0.4, 0.5, 0.65], strength=0.6)
        cmd("add_light", type="sun", name="sun", rotation=[65.0, 0.0, 90.0 if VARIANT == "sun90" else 0.0], energy=4.0)
    cmd("add_camera", name="eye", location=[0.0, -16.0, 3.0], target=[0.0, 1.0, 2.0], lens=28.0)
    cmd("render_final", **PROFILE.shot("small.png", "eye"))


main()
