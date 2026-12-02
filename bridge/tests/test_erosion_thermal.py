import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import close, run

import numpy
from terrain_helpers import kernels_ready

from blendworks_bridge.packs.terrain import erosion_thermal, terrain_kernels

SPACING = (1.5, 0.75)
TALUS = 33.0
RATE = 0.7
RECORDED = {
    10: ((10, False), 744.2459751620473, 148557.11809891398, 1.0556058239732455, 85.62183493312925),
    5000: ((1607, True), 744.2459751620474, 148162.64995184453, 0.7358603852017009, 36.608004376660546),
}


def thermal_case():
    rng = numpy.random.default_rng(11)
    heights = rng.normal(0.0, 2.0, (21, 17)).cumsum(axis=0) + 3.0 * rng.random((21, 17))
    weight = rng.random((21, 17))
    weight[0, :] = weight[-1, :] = weight[:, 0] = weight[:, -1] = 0.0
    return heights, weight


def eroded(iterations, engine):
    heights, weight = thermal_case()
    original = terrain_kernels.settle

    def pinned(*arguments, **keywords):
        return original(*arguments, **keywords, engine=engine)

    terrain_kernels.settle = pinned
    try:
        done = erosion_thermal.thermal_erode(heights, weight, SPACING, TALUS, RATE, iterations)
    finally:
        terrain_kernels.settle = original
    return heights, weight, done


def test_thermal_erosion_keeps_its_recorded_results_to_the_bit_on_both_engines(bridge):
    engines = ("kernels", "python") if kernels_ready() else ("python",)
    for engine in engines:
        for iterations, (done, total, moment, middle, steepest) in RECORDED.items():
            heights, weight, found = eroded(iterations, engine)
            ramp = numpy.arange(heights.size).reshape(heights.shape)
            measured = (found, float(heights.sum()), float((heights * ramp).sum()), float(heights[10, 8]), erosion_thermal.max_slope_degrees(heights, weight, SPACING))
            assert measured == (done, total, moment, middle, steepest), (engine, iterations, measured)


def test_weight_zero_cells_neither_give_nor_take(bridge):
    heights, weight = thermal_case()
    weight[5:9, 4:8] = 0.0
    before = heights.copy()
    erosion_thermal.thermal_erode(heights, weight, SPACING, TALUS, RATE, 200)
    held = weight == 0.0
    assert numpy.array_equal(heights[held], before[held])
    close(float(heights.sum()), float(before.sum()), 1e-9 * abs(float(before.sum())))
    assert numpy.abs(heights - before).max() > 0.1


run(globals())
