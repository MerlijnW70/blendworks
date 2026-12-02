import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge.core import Handler

import scene_kit
import scene_profile

PROFILE = scene_profile.load("workshop")
PLAN = {
    "place": "workshop",
    "time": "morning",
    "weather": "broken",
    "quality": PROFILE.quality,
    "elements": [
        {"what": "a workbench"},
        {"what": "the inline-4 engine on the workbench", "with": {"layout": "inline", "cylinders": 4, "displacement": 1.6, "crank_angle": 40.0}, "turn": 20.0},
        {"what": "a wrench on the workbench"},
        {"what": "a hammer on the workbench"},
        {"what": "a stool"},
        {"what": "a crate"},
        {"what": "a bucket"},
    ],
}


def main():
    os.makedirs(PROFILE.out, exist_ok=True)
    cmd = scene_kit.runner(Handler(PROFILE.out, allow_python=False, desktop=False))
    place = cmd("compose_place", plan=PLAN)
    scene_kit.render_shots(cmd, PROFILE, place, {"room": "workshop.png"}, "workshop.blend")


if __name__ == "__main__":
    main()
