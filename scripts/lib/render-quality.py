"""Equal-quality check of render settings on a saved scene: renders a high-sample reference, the current settings with
two seeds and each variant, and reports per render its time and its image difference from the reference.

Run: blender -b <scene.blend> --factory-startup --python scripts/lib/render-quality.py -- <plan.json> <out dir>
The plan holds camera, width, height, device, reference, current and variants (each a set of render_final arguments);
the result lands in <out dir>/quality.json. A variant keeps equal quality when its difference stays within the largest
difference of the current settings' seeds."""

import json
import os
import sys
import time

import bpy
import numpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "bridge"))

from blendworks_bridge.core import Handler

LUMINANCE = numpy.array([0.2126, 0.7152, 0.0722])
SEEDS = (0, 1)
TILES = 8


def pixels(path):
    image = bpy.data.images.load(path)
    image.colorspace_settings.name = "Non-Color"
    width, height = image.size
    data = numpy.empty(width * height * 4, dtype=numpy.float32)
    image.pixels.foreach_get(data)
    bpy.data.images.remove(image)
    return data.reshape(height, width, 4)[:, :, :3].astype(numpy.float64)


def difference(image, reference):
    delta = image - reference
    luminance = delta @ LUMINANCE
    rows = numpy.array_split(delta, TILES, axis=0)
    tiles = [float(numpy.sqrt((tile**2).mean())) for row in rows for tile in numpy.array_split(row, TILES, axis=1)]
    return {"rmse": round(float(numpy.sqrt((delta**2).mean())), 5), "worst_tile_rmse": round(max(tiles), 5),
            "mean_luminance": round(float(luminance.mean()), 5), "p99": round(float(numpy.percentile(numpy.abs(luminance), 99)), 5)}


class Renderer:
    def __init__(self, out, plan):
        self.handler = Handler(out, allow_python=False, desktop=False, autosave_seconds=None)
        self.out = out
        self.base = {"camera": plan["camera"], "width": plan["width"], "height": plan["height"], "device": plan.get("device", "auto"),
                     "preview": False, "checks": "off"}

    def render(self, name, settings):
        known = self.handler.registry.get("render_final").schema["properties"]
        args = {key: value for key, value in dict(self.base, **settings, path=f"{name}.png").items() if key in known}
        started = time.perf_counter()
        reply = self.handler.handle({"cmd": "render_final", "args": args})
        if not reply["ok"]:
            raise RuntimeError(f"{name}: {reply['error']['message']}")
        result = reply["result"]
        return {"name": name, "settings": settings, "seconds": round(time.perf_counter() - started, 2),
                "sampling_seconds": result["time_budget"].get("seconds"), "samples": result["samples"]["rendered"],
                "device": result["device_label"], "image": pixels(os.path.join(self.out, f"{name}.png"))}


def main():
    plan_path, out = sys.argv[sys.argv.index("--") + 1:][:2]
    with open(plan_path, encoding="utf-8") as handle:
        plan = json.load(handle)
    os.makedirs(out, exist_ok=True)
    renderer = Renderer(os.path.abspath(out), plan)
    reference = renderer.render("reference", plan["reference"])
    runs = [renderer.render(f"current-{seed}", dict(plan["current"], seed=seed)) for seed in SEEDS]
    runs += [renderer.render(name, dict(plan["current"], **settings)) for name, settings in plan.get("variants", {}).items()]
    for run in runs:
        run.update(difference(run.pop("image"), reference["image"]))
    noise = max(run["rmse"] for run in runs[:len(SEEDS)])
    tile_noise = max(run["worst_tile_rmse"] for run in runs[:len(SEEDS)])
    for run in runs:
        run["equal_quality"] = run["rmse"] <= noise and run["worst_tile_rmse"] <= tile_noise
    reference.pop("image")
    with open(os.path.join(out, "quality.json"), "w", encoding="utf-8") as handle:
        json.dump({"blend": bpy.data.filepath, "noise_rmse": noise, "noise_tile_rmse": tile_noise, "reference": reference, "runs": runs}, handle, indent=1)
    for run in runs:
        print(f"quality {run['name']}: {run['seconds']} s, rmse {run['rmse']} (noise {noise}), equal {run['equal_quality']}", flush=True)


main()
