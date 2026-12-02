import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from harness import run

import numpy

from blendworks_bridge.packs.terrain import fluvial_fields, geology, soil
from blendworks_bridge.packs.terrain.lithology_data import LITHOLOGIES

SHAPE = (41, 51)
SPACING = (10.0, 10.0)
LAYERS = [{"lithology": "sandstone", "thickness": 30.0}, {"lithology": "shale", "thickness": 20.0}, {"lithology": "limestone", "thickness": 10.0}]


def test_flat_strata_stack_by_elevation_from_the_top_down(bridge):
    strata = geology.Strata.of(LAYERS, top=100.0)
    zeros = numpy.zeros(4)
    heights = numpy.array([99.0, 71.0, 69.0, 41.0])
    names = list(LITHOLOGIES)
    codes = strata.lithology_codes()[strata.index(zeros, zeros, heights)]
    assert [names[code] for code in codes] == ["sandstone", "sandstone", "shale", "limestone"]
    below = strata.index(zeros[:1], zeros[:1], numpy.array([39.0]))
    assert below[0] == 0, "the sequence repeats below its last layer"


def test_dipping_strata_descend_along_their_dip_direction(bridge):
    strata = geology.Strata.of(LAYERS, dip=10.0, dip_direction=0.0, top=100.0)
    x = numpy.array([0.0, 100.0])
    z = numpy.array([100.0 - 1e-6, 100.0 - 100.0 * math.tan(math.radians(10.0)) - 1e-6])
    assert (strata.index(x, numpy.zeros(2), z) == 0).all()
    deeper = strata.depth(numpy.array([100.0]), numpy.zeros(1), numpy.array([100.0 - 1e-6]))
    assert deeper[0] < 0.0, "at the same height the top lies lower down dip, so the point stands above it"


def test_vertical_strata_reproduce_the_lithology_bands_bit_for_bit(bridge):
    factors = [0.25, 1.0, 3.0]
    x, y = fluvial_fields.cell_centres(SHAPE, SPACING)
    along = x * math.cos(math.radians(30.0)) + y * math.sin(math.radians(30.0)) - 7.0
    expected = 2e-5 * numpy.asarray(factors)[numpy.floor(along / 120.0).astype(numpy.int64) % 3]
    found = fluvial_fields.lithology_bands(SHAPE, SPACING, 2e-5, factors, 120.0, 30.0, 7.0)
    assert numpy.array_equal(found, expected)


def test_erodibility_and_cliff_angles_follow_the_exposed_layer(bridge):
    strata = geology.Strata.of(LAYERS, top=100.0)
    heights = numpy.full(SHAPE, 90.0)
    heights[:, 25:] = 60.0
    factors = strata.erodibility(heights, SPACING, 1.0)
    assert factors[0, 0] == LITHOLOGIES["sandstone"]["erodibility"] and factors[0, -1] == LITHOLOGIES["shale"]["erodibility"]
    tangent = strata.tangent(heights, SPACING, 4)
    low, high = (math.tan(math.radians(angle)) for angle in LITHOLOGIES["sandstone"]["cliff"])
    assert (tangent[:, :25] >= low - 1e-12).all() and (tangent[:, :25] <= high + 1e-12).all()
    shale_high = math.tan(math.radians(LITHOLOGIES["shale"]["cliff"][1]))
    assert (tangent[:, 25:] <= shale_high + 1e-12).all()


def test_soil_is_thin_on_convex_crests_deep_in_hollows_and_absent_on_cliffs(bridge):
    x, y = fluvial_fields.cell_centres(SHAPE, SPACING)
    centre = (x.max() / 2.0, y.max() / 2.0)
    radius = numpy.sqrt((x - centre[0]) ** 2 + (y - centre[1]) ** 2)
    hill = 40.0 - 0.004 * radius * radius
    bowl = 0.004 * radius * radius
    crest = soil.soil_depth(hill, SPACING)[20, 25]
    hollow = soil.soil_depth(bowl, SPACING)[20, 25]
    expected = soil.PRODUCTION_DEPTH[0] * math.log(soil.PRODUCTION[0] / (soil.DIFFUSIVITY[0] * 0.016))
    assert abs(crest - max(expected, 0.0)) <= 0.02, (crest, expected)
    assert hollow == soil.HOLLOW_DEPTH[0]
    cliff = numpy.tile(numpy.arange(SHAPE[1]) * 20.0, (SHAPE[0], 1))
    assert (soil.soil_depth(cliff, SPACING)[:, 2:-2] == 0.0).all(), "no soil stands above the critical gradient"


def test_bedrock_crops_out_where_the_soil_is_thin(bridge):
    strata = geology.Strata.of(LAYERS, top=100.0)
    x, y = fluvial_fields.cell_centres(SHAPE, SPACING)
    heights = 60.0 + 0.9 * x
    depth = soil.soil_depth(heights, SPACING, strata.lithology(heights, SPACING))
    assert 0.9 < soil.CRITICAL_SLOPE[0] and (depth[:, 2:-2] > 0.0).all()
    cliff = 60.0 + 2.0 * x
    assert (soil.soil_depth(cliff, SPACING, strata.lithology(cliff, SPACING))[:, 2:-2] == 0.0).all()


run(globals())
