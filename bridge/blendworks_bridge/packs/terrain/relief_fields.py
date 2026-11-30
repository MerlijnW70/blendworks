"""Slope, aspect, wetness and soil depth of the ground, measured on a height grid over the asked points."""

import math

import numpy

from . import terrain_kernels

MEASURE_CELLS = 256
SMALLEST_MEASURE_CELL = 4.0
MARGIN_CELLS = 8
LANDFORM_SCALE = {"length": 50.0, "source": "slopes and curvature are read over about 50 m, the side of a small field, so every ring measures the same landforms"}
INNER_RING_HALF = 512.0
OUTERMOST_RING = 12
FILL_PASSES = 64
SMALLEST_TANGENT = 0.01
TOPOGRAPHIC_WETNESS = {
    "flow_exponent": 1.1,
    "reference_cell": 10.0,
    "index_span": (4.0, 14.0),
    "ellenberg_span": (3.0, 9.0),
    "sources": ("Beven and Kirkby 1979, ln(a / tan b)", "Freeman 1991, multiple flow direction p = 1.1",
                "Kopecky and Cizkova 2010, MFD wetness index tracks Ellenberg moisture values best",
                "Sorensen and Seibert 2007, the index grows with ln of the cell size; referred to a 10 m grid"),
}
SOIL_PRODUCTION = {
    "rate": 0.077e-3,
    "depth_scale": 0.32,
    "diffusivity": 0.005,
    "density_ratio": 0.5,
    "critical_tangent": 1.25,
    "deepest": 2.0,
    "sources": ("Heimsath et al. 1997, P = 77 m/Myr exp(-h / 0.32 m), K = 50 cm2/yr",
                "Roering et al. 1999, critical hillslope gradient 1.25"),
}


def ellenberg_moisture(index):
    low, high = TOPOGRAPHIC_WETNESS["index_span"]
    dry, wet = TOPOGRAPHIC_WETNESS["ellenberg_span"]
    share = numpy.clip((numpy.asarray(index, dtype=float) - low) / (high - low), 0.0, 1.0)
    return dry + share * (wet - dry)


def steady_soil(laplacian, tangent):
    settings = SOIL_PRODUCTION
    lowering = settings["density_ratio"] * settings["diffusivity"] * numpy.maximum(-numpy.asarray(laplacian, dtype=float), 0.0)
    ratio = settings["rate"] / numpy.maximum(lowering, 1e-12)
    depth = settings["depth_scale"] * numpy.log(numpy.maximum(ratio, 1.0))
    held = numpy.clip(1.0 - (numpy.asarray(tangent, dtype=float) / settings["critical_tangent"]) ** 2, 0.0, 1.0)
    return numpy.clip(depth, 0.0, settings["deepest"]) * held


def ring_half_size(ring):
    return INNER_RING_HALF * 2.0 ** ring


def ring_of(offsets):
    reach = numpy.max(numpy.abs(numpy.asarray(offsets, dtype=float)), axis=1)
    ring = numpy.ceil(numpy.log2(numpy.maximum(reach, INNER_RING_HALF) / INNER_RING_HALF))
    return numpy.clip(ring, 0, OUTERMOST_RING).astype(int)


def blur_matrix(length, sigma_cells):
    reach = int(numpy.ceil(3.0 * sigma_cells))
    kernel = numpy.exp(-0.5 * (numpy.arange(-reach, reach + 1) / sigma_cells) ** 2)
    kernel /= kernel.sum()
    rows, columns = numpy.meshgrid(numpy.arange(length), numpy.arange(length), indexing="ij")
    offset = columns - rows
    matrix = numpy.where(numpy.abs(offset) <= reach, kernel[numpy.clip(offset + reach, 0, 2 * reach)], 0.0)
    before = numpy.concatenate([[0.0], numpy.cumsum(kernel)])
    index = numpy.arange(length)
    matrix[:, 0] += before[numpy.clip(reach - index, 0, 2 * reach + 1)]
    matrix[:, -1] += 1.0 - before[numpy.clip(length - index + reach, 0, 2 * reach + 1)]
    return matrix


def blurred(values, sigma_cells):
    if sigma_cells < 0.3:
        return values
    down = blur_matrix(values.shape[0], sigma_cells)
    across = blur_matrix(values.shape[1], sigma_cells)
    return down @ values @ across.T


def filled_gaps(values):
    known = numpy.isfinite(values)
    if known.all():
        return values
    if not known.any():
        return numpy.zeros_like(values)
    values = numpy.where(known, values, 0.0)
    for _ in range(FILL_PASSES):
        if known.all():
            break
        padded = numpy.pad(values * known, 1)
        weights = numpy.pad(known.astype(float), 1)
        rows, columns = values.shape
        total = sum(padded[1 + dr:1 + dr + rows, 1 + dc:1 + dc + columns] for dr in (-1, 0, 1) for dc in (-1, 0, 1))
        count = sum(weights[1 + dr:1 + dr + rows, 1 + dc:1 + dc + columns] for dr in (-1, 0, 1) for dc in (-1, 0, 1))
        grow = (~known) & (count > 0)
        values = numpy.where(grow, total / numpy.maximum(count, 1.0), values)
        known = known | grow
    return numpy.where(known, values, values[known].mean())


class Relief:
    def __init__(self, low, high, heights_of, cells=MEASURE_CELLS, smallest=SMALLEST_MEASURE_CELL, margin_cells=MARGIN_CELLS):
        span = float(max(numpy.max(numpy.asarray(high) - numpy.asarray(low)), smallest))
        self.cell = max(span / cells, smallest)
        margin = margin_cells * self.cell
        self.low = numpy.asarray(low, dtype=float)[:2] - margin
        size = numpy.asarray(high, dtype=float)[:2] + margin - self.low
        self.columns = int(math.ceil(size[0] / self.cell)) + 1
        self.rows = int(math.ceil(size[1] / self.cell)) + 1
        xs = self.low[0] + (numpy.arange(self.columns) + 0.5) * self.cell
        ys = self.low[1] + (numpy.arange(self.rows) + 0.5) * self.cell
        grid_x, grid_y = numpy.meshgrid(xs, ys)
        centres = numpy.column_stack([grid_x.ravel(), grid_y.ravel(), numpy.zeros(grid_x.size)])
        self.heights = filled_gaps(numpy.asarray(heights_of(centres), dtype=float).reshape(self.rows, self.columns))
        landform = blurred(self.heights, 0.5 * LANDFORM_SCALE["length"] / self.cell)
        rise_y, rise_x = numpy.gradient(landform, self.cell)
        self.tangent = numpy.hypot(rise_x, rise_y)
        self.aspect = numpy.degrees(numpy.arctan2(-rise_x, -rise_y)) % 360.0
        self.index = self.wetness_index()
        padded = numpy.pad(landform, 1, mode="edge")
        self.laplacian = (padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:] - 4.0 * landform) / self.cell ** 2

    def wetness_index(self):
        spacing = (self.cell, self.cell)
        filled, _ = terrain_kernels.priority_flood(self.heights)
        receivers, shares, _ = terrain_kernels.mfd(filled, TOPOGRAPHIC_WETNESS["flow_exponent"], spacing)
        ordering = terrain_kernels.order(receivers, self.heights.shape, terrain_kernels.WIDTH_MFD)
        area = terrain_kernels.accumulate(ordering, numpy.full(self.heights.size, self.cell * self.cell), shares).reshape(self.heights.shape)
        specific = area / self.cell
        return numpy.log(specific / numpy.maximum(self.tangent, SMALLEST_TANGENT)) - math.log(self.cell / TOPOGRAPHIC_WETNESS["reference_cell"])

    def sample(self, values, xy):
        xy = numpy.asarray(xy, dtype=float)
        u = numpy.clip((xy[:, 0] - self.low[0]) / self.cell - 0.5, 0.0, self.columns - 1.0)
        v = numpy.clip((xy[:, 1] - self.low[1]) / self.cell - 0.5, 0.0, self.rows - 1.0)
        c0 = numpy.minimum(numpy.floor(u).astype(int), max(self.columns - 2, 0))
        r0 = numpy.minimum(numpy.floor(v).astype(int), max(self.rows - 2, 0))
        c1 = numpy.minimum(c0 + 1, self.columns - 1)
        r1 = numpy.minimum(r0 + 1, self.rows - 1)
        fu, fv = u - c0, v - r0
        top = values[r0, c0] * (1.0 - fu) + values[r0, c1] * fu
        bottom = values[r1, c0] * (1.0 - fu) + values[r1, c1] * fu
        return top * (1.0 - fv) + bottom * fv

    def slope(self, xy):
        return numpy.degrees(numpy.arctan(self.sample(self.tangent, xy)))

    def aspect_at(self, xy):
        east = self.sample(numpy.sin(numpy.radians(self.aspect)), xy)
        north = self.sample(numpy.cos(numpy.radians(self.aspect)), xy)
        return numpy.degrees(numpy.arctan2(east, north)) % 360.0

    def wetness(self, xy):
        return ellenberg_moisture(self.sample(self.index, xy))

    def soil_depth(self, xy):
        return steady_soil(self.sample(self.laplacian, xy), self.sample(self.tangent, xy))

    def grid_fields(self):
        return {"slope": numpy.degrees(numpy.arctan(self.tangent)), "aspect": self.aspect, "wetness": ellenberg_moisture(self.index),
                "soil_depth": steady_soil(self.laplacian, self.tangent)}
