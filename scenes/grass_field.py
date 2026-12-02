import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge.core import Handler

import grass_patch
import scene_kit

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(ARGS[0] if ARGS else os.path.join(os.getcwd(), "grass-field"))
SHOTS = (ARGS[1] if len(ARGS) > 1 else "standing").split(",")
FIELD = 120.0
LAND = 12000.0
NEAR = 4.0
TILT = 14.0
CAMERAS = {"standing": {"location": [0.0, -50.0, 1.85], "target": [0.0, -50.0 + 1.85 / math.tan(math.radians(TILT)), 0.0], "lens": 35.0}}


def main():
    os.makedirs(OUT, exist_ok=True)
    cmd = scene_kit.runner(Handler(OUT, allow_python=False, desktop=False))
    cover = grass_patch.build(cmd, cameras=CAMERAS, ground=FIELD, land=LAND, near=NEAR, air=True)
    renders = {}
    for shot in SHOTS:
        final = cmd("render_final", path=f"{shot}.png", camera=shot, width=grass_patch.WIDTH, height=grass_patch.HEIGHT, samples=grass_patch.SAMPLES,
                    time_limit=grass_patch.SECONDS, device=grass_patch.DEVICE, preview=False)
        renders[shot] = {key: final.get(key) for key in ("exposure", "white_balance", "samples", "seconds")}
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as handle:
        json.dump({"cover": cover, "renders": renders}, handle, indent=1, default=str)


if __name__ == "__main__":
    main()
