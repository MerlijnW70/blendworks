import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge.core import Handler

import scene_profile
import studio_kit

PROFILE = scene_profile.load("engine-studio")
OUT = PROFILE.out
HANDLER = None
LOG = []
PLAQUE = "Blendworks"
BACKDROP_WALL = 1.6
SHOTS = {
    "inline-cutaway": {"engine": {"layout": "inline", "cylinders": 4, "displacement": 1.6, "cutaway": True, "crank_angle": 75.0}, "yaw": -35.0, "facing": -1.0},
    "v8": {"engine": {"layout": "v", "cylinders": 8, "displacement": 5.0, "crank_angle": 30.0}, "yaw": 35.0, "facing": -1.0},
}


def cmd(name, /, **args):
    started = time.perf_counter()
    reply = HANDLER.handle({"cmd": name, "args": args})
    if not reply["ok"]:
        raise RuntimeError(f"{name}: {reply['error']['message']}")
    LOG.append({"cmd": name, "seconds": round(time.perf_counter() - started, 3)})
    print(f"ok {name} {LOG[-1]['seconds']} s", flush=True)
    return reply["result"]


def cyclorama():
    width, depth, height, radius, steps = 7.0, 4.0, 3.0, 0.9, 18
    back = BACKDROP_WALL
    profile = [[-depth / 2.0, 0.0], [back - radius, 0.0]]
    profile += [[back - radius + radius * math.sin(math.pi * 0.5 * k / steps), radius - radius * math.cos(math.pi * 0.5 * k / steps)] for k in range(1, steps + 1)]
    profile += [[back, height]]
    vertices = [[x, y, z] for x in (-width / 2.0, width / 2.0) for y, z in profile]
    count = len(profile)
    faces = [[k, k + 1, count + k + 1, count + k] for k in range(count - 1)]
    cmd("mesh_from_data", name="cyclorama", vertices=vertices, faces=faces)
    cmd("shade_smooth", name="cyclorama")
    cmd("material_procedural", name="studio_paper", paper={"color": [0.035, 0.036, 0.04], "roughness": 0.95})
    cmd("assign_material", name="cyclorama", material="studio_paper")


def union_bounds(pattern):
    found = cmd("scene_info", names=pattern, detail="objects", limit=1000)["objects"]
    lows = [entry["bounds"]["min"] for entry in found if entry.get("bounds")]
    highs = [entry["bounds"]["max"] for entry in found if entry.get("bounds")]
    return [min(point[k] for point in lows) for k in range(3)], [max(point[k] for point in highs) for k in range(3)]


def shot(name, setup):
    cmd("new_scene")
    cyclorama()
    top = 0.0
    built = cmd("engine", name="engine", location=[0.0, 0.0, top], **setup["engine"])
    cmd("transform", name="engine", rotation=[0.0, 0.0, setup["yaw"]])
    cmd("display_stand", name="stand", target="engine", text=PLAQUE, floor=top)
    engine_low, engine_high = union_bounds("engine_*")
    stand_low, stand_high = union_bounds("stand_*")
    low = [min(engine_low[k], stand_low[k]) for k in range(3)]
    high = [max(engine_high[k], stand_high[k]) for k in range(3)]
    centre = [(engine_low[k] + engine_high[k]) / 2.0 for k in range(3)]
    size = max(high[k] - low[k] for k in range(3))
    crank = cmd("scene_info", names="engine_crankshaft", detail="objects")["objects"][0]["bounds"]
    eye = (crank["min"][2] + crank["max"][2]) / 2.0
    studio_kit.product_light(cmd, centre, size, [centre[0], BACKDROP_WALL, centre[2]])
    studio_kit.hero_camera(cmd, "eye", (low, high), eye, setup["facing"], "engine_block")
    cmd("save_blend", path=f"engine-{name}.blend")
    final = cmd("render_final", **PROFILE.shot(f"engine-{name}.png", "eye"))
    clipped = studio_kit.clipped_share(os.path.join(OUT, f"engine-{name}.png"))
    if clipped > studio_kit.LARGEST_CLIPPED_SHARE:
        raise RuntimeError(f"engine-{name}.png: {clipped:.4f} of the frame is clipped above {studio_kit.CLIP_LEVEL}")
    return {"design": built["design"]["displacement_litres"], "samples": final.get("samples"), "clipped": round(clipped, 5)}


def main():
    global HANDLER
    os.makedirs(OUT, exist_ok=True)
    HANDLER = Handler(OUT, allow_python=False, desktop=False)
    renders = {name: shot(name, setup) for name, setup in SHOTS.items()}
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as handle:
        json.dump({"profile": PROFILE.name, "renders": renders, "commands": LOG}, handle, indent=1)


if __name__ == "__main__":
    main()
