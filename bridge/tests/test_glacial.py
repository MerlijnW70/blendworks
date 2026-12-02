import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from harness import run

import numpy

from blendworks_bridge.packs.terrain import glacial, fluvial_model, terrain_kernels

SIDE, CELL = 121, 100.0
STAGES = [1500.0, 1500.0, 1600.0]
STAGE_YEARS = 8000.0


def v_valley(angle):
    centre = (SIDE - 1) * CELL / 2.0
    y, x = numpy.mgrid[0:SIDE, 0:SIDE] * CELL
    cosine, sine = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    across = (x - centre) * cosine + (y - centre) * sine
    along = -(x - centre) * sine + (y - centre) * cosine
    return 800.0 + 0.12 * (along + centre) + 0.6 * numpy.abs(across), across, along


def glaciated(angle):
    bed, across, along = v_valley(angle)
    edges = fluvial_model.edge_mask(["south", "north", "east", "west"])
    tangent = numpy.full(bed.shape, math.tan(math.radians(60.0)))
    ice = glacial.glaciate(bed, (CELL, CELL), STAGES, STAGE_YEARS, tangent, edges)
    return ice, bed, across, along


def section_exponent(surface, across, along, at):
    band = (numpy.abs(along - at) < CELL) & (numpy.abs(across) < 1800.0)
    x, z = numpy.abs(across[band]), surface[band]
    z = z - z.min()
    keep = (x > 2.0 * CELL) & (z > 1.0)
    slope, _ = numpy.polyfit(numpy.log(x[keep]), numpy.log(z[keep]), 1)
    return float(slope)


def test_glaciers_deepen_and_widen_the_valley_they_fill(bridge):
    ice, bed, across, along = glaciated(0.0)
    before = section_exponent(bed, across, along, 1000.0)
    after = section_exponent(ice.bed - ice.moraine, across, along, 1000.0)
    assert abs(before - 1.0) < 0.1, before
    assert after >= before, (before, after)
    floor = (numpy.abs(along - 1000.0) < CELL) & (numpy.abs(across) < 300.0)
    assert float(ice.eroded[floor].mean()) > 20.0


def test_steep_walls_shed_their_snow_and_carry_no_ice(bridge):
    ice, bed, _, _ = glaciated(0.0)
    rise_y, rise_x = numpy.gradient(ice.bed, CELL)
    steep = numpy.sqrt(rise_x * rise_x + rise_y * rise_y) > math.tan(math.radians(glacial.AVALANCHE_ANGLE[0])) + 0.05
    assert not (ice.ice.thickness[steep] > 0.0).any()


def test_the_trough_does_not_depend_on_the_grid_direction(bridge):
    straight, _, across, along = glaciated(0.0)
    turned, _, turned_across, turned_along = glaciated(30.0)
    first = section_exponent(straight.bed - straight.moraine, across, along, 1000.0)
    second = section_exponent(turned.bed - turned.moraine, turned_across, turned_along, 1000.0)
    assert abs(first - second) <= 0.3, (first, second)
    depth = lambda ice, a, b: float(ice.eroded[(numpy.abs(b - 1000.0) < CELL) & (numpy.abs(a) < 300.0)].mean())
    assert abs(depth(straight, across, along) - depth(turned, turned_across, turned_along)) <= 0.15 * depth(straight, across, along)


def test_the_shallow_ice_flux_carries_the_mass_balance_out_of_a_steady_ice_cap(bridge):
    rows, columns, cell = 5, 41, 2000.0
    bed = numpy.zeros((rows, columns))
    outlet = numpy.zeros((rows, columns))
    outlet[:, 0] = outlet[:, -1] = 1.0
    stiffness = glacial.stiffness(0.0)
    for engine in ("kernels", "python"):
        thickness, flux, _ = terrain_kernels.shallow_ice(bed, numpy.zeros_like(bed), outlet, stiffness, -1e9, 1.0, 0.5, 30000.0, 0.2, 5.0, 10 ** 7, (cell, cell), engine=engine)
        assert numpy.allclose(thickness[0], thickness[2], rtol=1e-9), "edge rows flow like the middle"
        middle = flux[2, 20 - 10]
        assert abs(middle - 0.5 * 10 * cell) <= 0.03 * 0.5 * 10 * cell, (engine, middle)


run(globals())
