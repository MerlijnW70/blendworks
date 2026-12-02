import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge.core import Handler

import grass_patch
import scene_kit

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(ARGS[0] if ARGS else os.path.join(os.getcwd(), "grass-sweep"))
DISTANCE = float(ARGS[1] if len(ARGS) > 1 else "2.0")
WIDTH = int(os.environ.get("BLENDWORKS_SHOT_WIDTH", "480"))
HEIGHT = int(os.environ.get("BLENDWORKS_SHOT_HEIGHT", "270"))
SAMPLES = int(os.environ.get("BLENDWORKS_SHOT_SAMPLES", "16"))
PITCH = 35.0
LENS = 30.0
SMALLEST_GROUND = 48.0
GROUND_SPAN = 8.0


def sweep_camera(distance):
    pitch = math.radians(PITCH)
    return {"location": [0.0, -distance * math.cos(pitch), distance * math.sin(pitch)], "target": [0.0, 0.0, 0.0], "lens": LENS}


def main():
    os.makedirs(OUT, exist_ok=True)
    cmd = scene_kit.runner(Handler(OUT, allow_python=False, desktop=False))
    started = time.perf_counter()
    ground = max(SMALLEST_GROUND, GROUND_SPAN * DISTANCE)
    cover = grass_patch.build(cmd, cameras={"sweep": sweep_camera(DISTANCE)}, ground=ground, land=10.0 * ground, near=grass_patch.PATCH + 1.0)
    built = time.perf_counter() - started
    name = f"d{DISTANCE:g}"
    final = cmd("render_final", path=f"{name}.png", camera="sweep", width=WIDTH, height=HEIGHT, samples=SAMPLES, device=grass_patch.DEVICE, preview=False)
    rendered = time.perf_counter() - started - built
    with open(os.path.join(OUT, f"{name}.telemetry.json"), encoding="utf-8") as handle:
        telemetry = json.load(handle)
    report = {"distance": DISTANCE, "ground": ground, "build_seconds": round(built, 2), "render_seconds": round(rendered, 2),
              "peak_memory_mb": telemetry["totals"]["peak_memory_mb"], "instances": cover["count"], "near": cover.get("falloff"),
              "populations": {p["name"]: p["count"] for p in cover["populations"] if p["count"]}, "exposure": final.get("exposure")}
    with open(os.path.join(OUT, f"{name}.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=1, default=str)


if __name__ == "__main__":
    main()
