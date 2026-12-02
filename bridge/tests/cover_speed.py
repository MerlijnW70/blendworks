"""Speed of the ground cover kernels against their Python references, on fixed workloads: the time of the native kernel
over the time of the reference in the same process, so a slower or busier host slows both alike."""

import json
import time
from pathlib import Path

import numpy

from blendworks_bridge.packs.cover import cover_kernels as kernels

CALIBRATION = Path(__file__).resolve().parents[2] / "bench" / "cover" / "speed-calibration.json"
SLOWDOWN_FACTOR = 4.0
REPEATS = 5
THREADS = 4


def workload():
    rng = numpy.random.default_rng(17)
    points = rng.normal(0.0, 60.0, (300_000, 3))
    origins = rng.normal(0.0, 10.0, (2, 3))
    corners = rng.normal(0.0, 60.0, (200_000, 3, 3))
    lows = rng.normal(0.0, 20.0, (6, 3))
    highs = lows + rng.uniform(1.0, 5.0, (6, 3))
    size = 160
    row, column = numpy.mgrid[0:size, 0:size].astype(float)
    heights = 3.0 * numpy.sin(row / 11.0) + 0.2 * column + rng.normal(0.0, 0.2, (size, size))
    water = numpy.zeros((size, size), dtype=bool)
    water[70:80, 20:90] = True
    walk = kernels.Walk(3.0, 1.0, 0.5, 6.0, 3.5, 0.05)
    side = 300
    rows, columns = numpy.mgrid[0:side, 0:side].astype(float)
    surface = numpy.column_stack([columns.ravel() * 0.1, rows.ravel() * 0.1, numpy.sin(rows.ravel() / 9.0) * 0.5])
    corner = (rows[:-1, :-1] * side + columns[:-1, :-1]).astype(int).ravel()
    faces = numpy.concatenate([numpy.stack([corner, corner + 1, corner + side + 1], axis=1), numpy.stack([corner, corner + side + 1, corner + side], axis=1)])
    near = numpy.column_stack([rng.uniform(0.0, 30.0, (20_000, 2)), rng.uniform(-1.0, 1.5, 20_000)])
    trees = {engine: kernels.TriangleTree(surface, faces, engine) for engine in ("kernels", "python")}
    trees["python"].blender_tree()
    under = numpy.column_stack([rng.uniform(0.0, 30.0, (100_000, 2)), rng.uniform(-1.0, 1.5, 100_000)])
    above = under + [0.0, 0.0, 2.0]
    down = numpy.tile([0.0, 0.0, -1.0], (len(under), 1)) + rng.normal(0.0, 0.1, (len(under), 3))
    reach = numpy.full(len(under), 4.0)
    return {
        "view distances": lambda engine: kernels.view_distances(points, origins, THREADS, engine),
        "triangle gaps": lambda engine: kernels.triangle_gaps(corners, origins, THREADS, engine),
        "box gaps": lambda engine: kernels.box_gaps(points, lows, highs, THREADS, engine),
        "walk times": lambda engine: kernels.walk_times(heights, water, None, (3, 3), walk, engine),
        "triangle distances": lambda engine: kernels.triangle_distances(surface, faces, near, THREADS, engine),
        "nearest distances": lambda engine: kernels.nearest_distances(points[:20_000, :2], points[:100_000, :2], THREADS, engine),
        "ray hits": lambda engine: trees[engine].rays(above, down, reach, THREADS),
        "crossings": lambda engine: trees[engine].crossings(under, (0.0, 0.0, 1.0), 1e-5, 64, THREADS),
    }


def fastest(function):
    found = float("inf")
    for _ in range(REPEATS):
        started = time.perf_counter()
        function()
        found = min(found, time.perf_counter() - started)
    return found


def measured_ratios():
    """Per kernel, the native time over the reference time, each the fastest of REPEATS runs."""
    ratios = {}
    for name, function in workload().items():
        function("kernels")
        ratios[name] = fastest(lambda: function("kernels")) / fastest(lambda: function("python"))
    return ratios


def recorded_ratios():
    return json.loads(CALIBRATION.read_text(encoding="utf-8"))["ratios"]


def slowed(ratios, recorded, factor=SLOWDOWN_FACTOR):
    return {name: round(ratio / recorded[name], 2) for name, ratio in ratios.items() if ratio > factor * recorded[name]}
