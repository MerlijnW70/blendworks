import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge.core import Handler

import scene_kit

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = os.path.abspath(ARGS[0] if ARGS else os.path.join(os.getcwd(), "grass-patch"))
SHOTS = [shot for shot in (ARGS[1] if len(ARGS) > 1 else "eye,knee,close").split(",") if shot != "none"]
WIDTH = int(os.environ.get("BLENDWORKS_SHOT_WIDTH", "960"))
HEIGHT = int(os.environ.get("BLENDWORKS_SHOT_HEIGHT", "540"))
SAMPLES = int(os.environ.get("BLENDWORKS_SHOT_SAMPLES", "32"))
SECONDS = float(os.environ.get("BLENDWORKS_SHOT_SECONDS", "60"))
DEVICE = os.environ.get("BLENDWORKS_DEVICE", "auto")

PLACE = {"date": "2026-06-12", "time": "10:00", "latitude": 52.1, "longitude": 5.2, "utc_offset": 2.0}
GROUND = 48.0
LAND = 400.0
PATCH = 2.0
CAMERAS = {
    "eye": {"location": [0.0, -1.6, 1.6], "target": [0.0, 0.1, 0.0], "lens": 30.0},
    "knee": {"location": [0.0, -1.1, 0.5], "target": [0.0, 1.2, 0.3], "lens": 30.0},
    "close": {"location": [0.15, -0.35, 0.2], "target": [0.15, -0.15, 0.08], "lens": 35.0},
}


def build(cmd, cameras=CAMERAS, ground=GROUND, land=LAND, near=PATCH + 1.0, air=False):
    cmd("new_scene")
    cmd("phenology", date=PLACE["date"], latitude=PLACE["latitude"])
    cmd("heightfield", name="ground", size=[ground, ground], resolution=961, height=0.03, seed=3, scale=1.5, octaves=4, hurst=0.6, form="none")
    cmd("transform", name="ground", location=[-ground / 2.0, -ground / 2.0, 0.0])
    cmd("material_procedural", name="meadow_soil", soil={"moisture": 0.35})
    cmd("assign_material", name="ground", material="meadow_soil")
    cmd("heightfield", name="land", size=[land, land], resolution=201, height=0.001, seed=4, scale=60.0, octaves=4, hurst=0.7, form="none")
    cmd("transform", name="land", location=[-land / 2.0, -land / 2.0, -0.02])
    cmd("assign_material", name="land", material="meadow_soil")
    for name, camera in cameras.items():
        cmd("add_camera", name=name, **camera)
    cmd("sky", sun={key: PLACE[key] for key in ("date", "time", "latitude", "longitude", "utc_offset")})
    if air:
        cmd("atmosphere")
    cmd("meadow_fields", targets=["ground"], seed=5, use="hay")
    return cmd("ground_cover", target="ground", preset="meadow", cameras=list(cameras), near=near, view_only=True, seed=5)


def scene_hash():
    import bpy
    import numpy
    digest = hashlib.sha256()
    for obj in sorted(bpy.context.scene.objects, key=lambda item: item.name):
        digest.update(obj.name.encode("utf-8"))
        if obj.type == "MESH":
            points = numpy.empty(len(obj.data.vertices) * 3, dtype=numpy.float32)
            obj.data.vertices.foreach_get("co", points)
            digest.update(numpy.round(points, 5).tobytes())
    return digest.hexdigest()


def main():
    os.makedirs(OUT, exist_ok=True)
    cmd = scene_kit.runner(Handler(OUT, allow_python=False, desktop=False))
    cover = build(cmd)
    renders = {}
    for shot in SHOTS:
        final = cmd("render_final", path=f"{shot}.png", camera=shot, width=WIDTH, height=HEIGHT, samples=SAMPLES, time_limit=SECONDS, device=DEVICE, preview=False)
        renders[shot] = {key: final.get(key) for key in ("exposure", "white_balance", "samples", "seconds")}
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as handle:
        json.dump({"hash": scene_hash(), "cover": cover, "renders": renders}, handle, indent=1, default=str)


if __name__ == "__main__":
    main()
