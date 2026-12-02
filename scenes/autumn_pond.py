import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge.core import Handler

import scene_kit
import scene_profile

PROFILE = scene_profile.load("autumn-pond")
PLAN = {
    "place": "pond",
    "location": {"latitude": 48.0},
    "season": "autumn",
    "time": "morning",
    "weather": "scattered",
    "quality": PROFILE.quality,
    "camera": {"views": ["wide", "shore"]},
    "elements": [
        {"what": "boulders along the shore"},
        {"what": "reeds along the shore"},
        {"what": "a forest on the far bank"},
        {"what": "copses"},
        {"what": "leaf litter under the trees"},
        {"what": "meadow"},
        {"what": "distant forest"},
        {"what": "morning mist"},
    ],
}


def main():
    os.makedirs(PROFILE.out, exist_ok=True)
    cmd = scene_kit.runner(Handler(PROFILE.out, allow_python=False, desktop=False))
    place = cmd("compose_place", plan=PLAN)
    scene_kit.render_shots(cmd, PROFILE, place, {"wide": "pond.png", "shore": "pond-shore.png"}, "autumn-pond.blend")


if __name__ == "__main__":
    main()
