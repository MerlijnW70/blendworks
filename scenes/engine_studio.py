import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge.core import Handler

import scene_kit
import scene_profile
import studio_kit

PROFILE = scene_profile.load("engine-studio")
STAND = {"what": "a display stand under the engine", "with": {"text": "Blendworks"}}
PLANS = {
    "inline-cutaway": {"place": "machine", "quality": PROFILE.quality, "elements": [
        {"what": "the inline-4 engine", "with": {"layout": "inline", "cylinders": 4, "displacement": 1.6, "cutaway": True, "crank_angle": 75.0}, "turn": -35.0}, STAND]},
    "v8": {"place": "machine", "quality": PROFILE.quality, "elements": [
        {"what": "the V8 engine", "with": {"layout": "v", "cylinders": 8, "displacement": 5.0, "crank_angle": 30.0}, "turn": 35.0}, STAND]},
}


def main():
    os.makedirs(PROFILE.out, exist_ok=True)
    cmd = scene_kit.runner(Handler(PROFILE.out, allow_python=False, desktop=False))
    for name, plan in PLANS.items():
        place = cmd("compose_place", plan=plan)
        scene_kit.render_shots(cmd, PROFILE, place, {"hero": f"engine-{name}.png"}, f"engine-{name}.blend")
        studio_kit.refuse_clipping(os.path.join(PROFILE.out, f"engine-{name}.png"))


if __name__ == "__main__":
    main()
