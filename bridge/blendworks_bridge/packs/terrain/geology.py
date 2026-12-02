"""A layered geology field: strata of stated lithology, thickness, dip and strike, read at any point in space."""

import math
from dataclasses import dataclass

import numpy

from .fluvial_fields import cell_centres, value_noise
from .lithology_data import LITHOLOGIES

UNNAMED = -1


@dataclass(frozen=True)
class Layer:
    thickness: float
    lithology: str = ""
    erodibility: float = 0.0

    def factor(self):
        if self.erodibility > 0.0:
            return self.erodibility
        return LITHOLOGIES[self.lithology]["erodibility"]

    def cliff(self):
        if not self.lithology:
            return None
        return LITHOLOGIES[self.lithology]["cliff"]


def axis_parts(dip):
    if dip == 90.0:
        return 1.0, 0.0
    radians = math.radians(dip)
    return math.sin(radians), math.cos(radians)


def layer_of(entry):
    if isinstance(entry, Layer):
        return entry
    lithology = entry.get("lithology", "")
    if lithology and lithology not in LITHOLOGIES:
        raise ValueError(f"lithology must be one of {', '.join(LITHOLOGIES)}, got {lithology!r}")
    thickness = float(entry["thickness"])
    if not math.isfinite(thickness) or thickness <= 0.0:
        raise ValueError(f"a layer's thickness must be above 0 m, got {thickness}")
    erodibility = float(entry.get("erodibility", 0.0))
    if not lithology and erodibility <= 0.0:
        raise ValueError("a layer needs a lithology or an erodibility factor above 0")
    return Layer(thickness=thickness, lithology=lithology, erodibility=erodibility)


@dataclass(frozen=True)
class Strata:
    layers: tuple
    dip: float = 0.0
    dip_direction: float = 0.0
    top: float = 0.0
    offset: float = 0.0

    @classmethod
    def of(cls, layers, dip=0.0, dip_direction=0.0, top=0.0, offset=0.0):
        built = tuple(layer_of(entry) for entry in layers)
        if not built:
            raise ValueError("strata need at least one layer")
        if not 0.0 <= dip <= 90.0:
            raise ValueError(f"dip must lie in 0-90 degrees, got {dip}")
        return cls(layers=built, dip=float(dip), dip_direction=float(dip_direction), top=float(top), offset=float(offset))

    def thicknesses(self):
        return numpy.array([layer.thickness for layer in self.layers])

    def factors(self):
        return numpy.array([layer.factor() for layer in self.layers])

    def lithology_codes(self):
        names = list(LITHOLOGIES)
        return numpy.array([names.index(layer.lithology) if layer.lithology else UNNAMED for layer in self.layers])

    def depth(self, x, y, z):
        along = x * math.cos(math.radians(self.dip_direction)) + y * math.sin(math.radians(self.dip_direction))
        sine, cosine = axis_parts(self.dip)
        if cosine == 0.0:
            return along * sine - self.offset
        return (self.top - z) * cosine - along * sine - self.offset

    def index(self, x, y, z):
        depth = self.depth(x, y, z)
        thickness = self.thicknesses()
        if numpy.all(thickness == thickness[0]):
            return numpy.floor(depth / thickness[0]).astype(numpy.int64) % thickness.size
        total = float(thickness.sum())
        within = depth - numpy.floor(depth / total) * total
        bounds = numpy.cumsum(thickness)[:-1]
        return numpy.searchsorted(bounds, within, side="right").astype(numpy.int64)

    def grid_index(self, heights, spacing):
        x, y = cell_centres(heights.shape, spacing)
        return self.index(x, y, heights)

    def erodibility(self, heights, spacing, base):
        return base * self.factors()[self.grid_index(heights, spacing)]

    def lithology(self, heights, spacing):
        return self.lithology_codes()[self.grid_index(heights, spacing)]

    def has_cliffs(self):
        return any(layer.lithology for layer in self.layers)

    def tangent(self, heights, spacing, seed):
        index = self.grid_index(heights, spacing)
        variation = value_noise(heights.shape, spacing, 2.0 * spacing[0], seed)
        ranges = [layer.cliff() for layer in self.layers]
        low = numpy.array([math.tan(math.radians(span[0])) if span else math.nan for span in ranges])
        high = numpy.array([math.tan(math.radians(span[1])) if span else math.nan for span in ranges])
        return low[index] + (high[index] - low[index]) * variation

    def bare_rock(self, heights, spacing, critical):
        limit = critical if critical is not None else math.inf
        strong = numpy.array([bool(layer.cliff()) and math.tan(math.radians(layer.cliff()[0])) > limit for layer in self.layers])
        rise_y, rise_x = numpy.gradient(heights, spacing[1], spacing[0])
        steep = rise_x * rise_x + rise_y * rise_y > limit * limit
        return strong[self.grid_index(heights, spacing)] & steep
