"""Valleys and ridges for distant land: stream-power incision and hillslope creep run on a coarse grid of the land field."""

import numpy

from . import terrain_kernels
from ...core.portable_math import smoothstep

LANDSCAPE_EVOLUTION = {
    "erodibility": 1.0e-5,
    "area_exponent": 0.5,
    "slope_exponent": 1.0,
    "diffusivity": 0.01,
    "step_years": 10_000.0,
    "steps": 20,
    "sources": {
        "erodibility": "Stock and Montgomery 1999: K of 1e-6 to 1e-4 per year for m = 0.5 on crystalline and sedimentary rock",
        "area_exponent": "Whipple and Tucker 1999: m / n near 0.5",
        "diffusivity": "Fernandes and Dietrich 1997: soil creep diffusivity 0.001 to 0.01 m2 per year",
        "steps": "200 000 years, about two glacial cycles, cut valleys into the hills without wearing them flat",
    },
}
EROSION_CELLS = 256
EROSION_REACH = 12_000.0
EDGE_FADE = 0.15


class ErodedRelief:
    def __init__(self, field, centre, distance, border_distance, cells=EROSION_CELLS):
        self.half = min(distance, EROSION_REACH)
        self.cell = 2.0 * self.half / cells
        self.low = numpy.asarray(centre, dtype=float) - self.half
        self.cells = cells
        steps = self.low[0] + (numpy.arange(cells) + 0.5) * self.cell, self.low[1] + (numpy.arange(cells) + 0.5) * self.cell
        grid_x, grid_y = numpy.meshgrid(*steps)
        xy = numpy.column_stack([grid_x.ravel(), grid_y.ravel()])
        start, _ = field.evaluate(xy, numpy.full(len(xy), self.cell), border_distance(xy))
        start = start.reshape(cells, cells)
        evolved = evolve(start, self.cell)
        self.offset = evolved - start
        self.change = float(numpy.abs(self.offset).mean())

    def at(self, xy):
        xy = numpy.asarray(xy, dtype=float)
        u = (xy[:, 0] - self.low[0]) / self.cell - 0.5
        v = (xy[:, 1] - self.low[1]) / self.cell - 0.5
        inside = numpy.minimum.reduce([u, v, self.cells - 1.0 - u, self.cells - 1.0 - v]) / self.cells
        fade = smoothstep(0.0, EDGE_FADE, inside)
        c = numpy.clip(u, 0.0, self.cells - 1.0)
        r = numpy.clip(v, 0.0, self.cells - 1.0)
        c0 = numpy.minimum(numpy.floor(c).astype(int), self.cells - 2)
        r0 = numpy.minimum(numpy.floor(r).astype(int), self.cells - 2)
        fc, fr = c - c0, r - r0
        grid = self.offset
        top = grid[r0, c0] * (1.0 - fc) + grid[r0, c0 + 1] * fc
        bottom = grid[r0 + 1, c0] * (1.0 - fc) + grid[r0 + 1, c0 + 1] * fc
        return (top * (1.0 - fr) + bottom * fr) * fade


def evolve(heights, cell):
    law = LANDSCAPE_EVOLUTION
    spacing = (cell, cell)
    dt = law["step_years"]
    for _ in range(law["steps"]):
        filled, _ = terrain_kernels.priority_flood(heights)
        receivers, _ = terrain_kernels.d8(filled, spacing=spacing)
        ordering = terrain_kernels.order(receivers, heights.shape)
        area = terrain_kernels.accumulate(ordering, numpy.full(heights.size, cell * cell)).reshape(heights.shape)
        incised = terrain_kernels.incise(heights, receivers, ordering, area, law["erodibility"], law["area_exponent"], law["slope_exponent"], dt, spacing)
        heights = numpy.minimum(incised, heights)
        heights = terrain_kernels.diffuse(heights, law["diffusivity"], dt, spacing)
    return heights
