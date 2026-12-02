import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge.core import Handler

import scene_kit
import scene_profile

PROFILE = scene_profile.load("liquid-lake")
PLAN = {
    "place": "lake",
    "time": "afternoon",
    "weather": "fair_cumulus",
    "seed": 3,
    "quality": PROFILE.quality,
    "camera": {"views": ["wide", "shore", "edge", "meadow"]},
    "elements": [
        {"what": "a river flowing into the lake"},
        {"what": "boulders along the shore"},
        {"what": "reeds along the shore"},
        {"what": "a forest on the far bank"},
        {"what": "copses"},
        {"what": "a hedgerow"},
        {"what": "meadow"},
        {"what": "distant forest"},
        {"what": "valley mist"},
    ],
}
FILES = {"wide": "lake.png", "shore": "rocks.png", "meadow": "meadow.png", "edge": "edge.png"}


def main():
    os.makedirs(PROFILE.out, exist_ok=True)
    cmd = scene_kit.runner(Handler(PROFILE.out, allow_python=False, desktop=False))
    place = cmd("compose_place", plan=PLAN)
    scene_kit.render_shots(cmd, PROFILE, place, FILES, "liquid-lake.blend")


if __name__ == "__main__":
    main()
