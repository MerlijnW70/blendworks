import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge.core import Handler

import scene_kit
import scene_profile

PROFILE = scene_profile.load("interior-room", converged=True)
PLAN = {
    "place": "dining_room",
    "sun": {"elevation": 31.0, "azimuth": 200.0},
    "weather": "fair_cumulus",
    "quality": PROFILE.quality,
    "elements": [{"what": "a table with chairs"}],
}


def main():
    os.makedirs(PROFILE.out, exist_ok=True)
    cmd = scene_kit.runner(Handler(PROFILE.out, allow_python=False, desktop=False))
    place = cmd("compose_place", plan=PLAN)
    scene_kit.render_shots(cmd, PROFILE, place, {"room": "interior.png"}, "interior-room.blend")


if __name__ == "__main__":
    main()
