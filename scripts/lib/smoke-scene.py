"""Runs one showcase scene under Blender and measures it: how long the build and the renders took, and the statistics of
each image it wrote (mean luminance, a luminance histogram, an 8 by 8 grid of mean colours, non-finite pixels).

Run: blender -b --factory-startup --python scripts/lib/smoke-scene.py -- <scene script> <out dir> <profile>
The scene runs in this process, so a crash or a command error exits non-zero; the result lands in <out dir>/smoke.json."""

import json
import os
import runpy
import sys
import time

import bpy
import numpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "bridge"))

from blendworks_bridge.core import Handler
from blendworks_bridge.packs.render import telemetry

BINS = 16
GRID = 8
LUMINANCE = numpy.array([0.2126, 0.7152, 0.0722])
SKIPPED = ("preview.png", ".passes.", ".depth.", ".mist.", ".normal.")
RENDERING = {"seconds": 0.0}
DISPATCHED = set()


def timed(handle):
    def wrapped(self, request):
        DISPATCHED.add(str(request.get("cmd")))
        started = time.perf_counter()
        try:
            return handle(self, request)
        finally:
            if request.get("cmd") == "render_final":
                RENDERING["seconds"] += time.perf_counter() - started

    return wrapped


def pixels(path, raw):
    image = bpy.data.images.load(path)
    if raw:
        image.colorspace_settings.name = "Non-Color"
    width, height = image.size
    data = numpy.empty(width * height * 4, dtype=numpy.float32)
    image.pixels.foreach_get(data)
    bpy.data.images.remove(image)
    return data.reshape(height, width, 4)[::-1]


def statistics(path):
    rgb = pixels(path, True)[:, :, :3].astype(numpy.float64)
    finite = numpy.isfinite(rgb)
    exr = os.path.splitext(path)[0] + ".exr"
    linear = int((~numpy.isfinite(pixels(exr, False))).sum()) if os.path.exists(exr) else 0
    rgb = numpy.where(finite, rgb, 0.0)
    luminance = rgb @ LUMINANCE
    histogram = numpy.histogram(numpy.clip(luminance, 0.0, 1.0), bins=BINS, range=(0.0, 1.0))[0] / luminance.size
    rows = numpy.array_split(rgb, GRID, axis=0)
    grid = [[round(float(value), 4) for value in cell.reshape(-1, 3).mean(axis=0)] for row in rows for cell in numpy.array_split(row, GRID, axis=1)]
    return {
        "size": [rgb.shape[1], rgb.shape[0]],
        "mean_luminance": round(float(luminance.mean()), 4),
        "std_luminance": round(float(luminance.std()), 4),
        "histogram": [round(float(value), 4) for value in histogram],
        "grid": grid,
        "non_finite": int((~finite).sum()) + linear,
    }


def main():
    script, out, profile = sys.argv[sys.argv.index("--") + 1:][:3]
    script, out = os.path.abspath(script), os.path.abspath(out)
    Handler.handle = timed(Handler.handle)
    sys.argv = [script, "--", out, "--profile", profile]
    started = time.perf_counter()
    runpy.run_path(script, run_name="__main__")
    total = time.perf_counter() - started
    images = {name: statistics(os.path.join(out, name)) for name in sorted(os.listdir(out)) if name.endswith(".png") and not any(mark in name for mark in SKIPPED)}
    stages = telemetry.SESSION.summary()
    with open(os.path.join(out, "telemetry.json"), "w", encoding="utf-8") as handle:
        json.dump(stages, handle, indent=1)
    result = {"build_seconds": round(total - RENDERING["seconds"], 2), "render_seconds": round(RENDERING["seconds"], 2), "images": images, "commands": sorted(DISPATCHED),
              "telemetry": stages}
    with open(os.path.join(out, "smoke.json"), "w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=1)


main()
