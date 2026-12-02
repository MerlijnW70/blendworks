import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge.core import Handler

import scene_kit
import scene_profile

PROFILE = scene_profile.load("woodland-stream")
PLAN = {
    "place": "woodland",
    "time": "dusk",
    "weather": "light_rain",
    "quality": PROFILE.quality,
    "camera": {"views": ["wide", "shore"]},
    "elements": [
        {"what": "a stream through the wood"},
        {"what": "a forest"},
        {"what": "boulders along the stream"},
        {"what": "forest floor"},
        {"what": "distant forest"},
    ],
}


def main():
    os.makedirs(PROFILE.out, exist_ok=True)
    cmd = scene_kit.runner(Handler(PROFILE.out, allow_python=False, desktop=False))
    place = cmd("compose_place", plan=PLAN)
    scene_kit.render_shots(cmd, PROFILE, place, {"wide": "stream.png", "shore": "stream-bank.png"}, "woodland-stream.blend")


if __name__ == "__main__":
    main()
