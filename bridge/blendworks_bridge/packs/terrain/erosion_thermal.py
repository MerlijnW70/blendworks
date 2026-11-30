"""Thermal erosion of a heightfield: the terrain core's weighted thermal slides with a stop once slopes settle at the talus angle."""

import math

import numpy

from . import terrain_kernels
from ...core.grid_steps import EIGHT, shifted_pairs

TOLERANCE_DEGREES = 0.05
CLOSED_EDGES = 0


def max_slope_degrees(heights, weight, spacing):
    steepest = 0.0
    for (row, column) in EIGHT:
        donor, receiver = shifted_pairs(heights.shape, row, column)
        both = (weight[donor] > 0.0) & (weight[receiver] > 0.0)
        if both.any():
            distance = math.hypot(column * spacing[0], row * spacing[1])
            steepest = max(steepest, float(numpy.abs(heights[donor] - heights[receiver])[both].max() / distance))
    return math.degrees(math.atan(steepest))


def thermal_erode(heights, weight, spacing, talus_degrees, rate, iterations):
    """Slides material in place until no excess passes the talus slope by more than TOLERANCE_DEGREES, at most iterations
    sweeps; returns (sweeps run, settled). Every side is closed: a cell of weight 0, such as the fixed tile border, neither
    gives nor takes, so the sum of heights stays. The slides run in the core's sweep order with a correctly rounded diagonal,
    because erode alternates droplets and slides and a difference of one rounding step would send droplets elsewhere."""
    tangent = math.tan(math.radians(talus_degrees))
    margin = (math.tan(math.radians(talus_degrees + TOLERANCE_DEGREES)) - tangent) * min(spacing)
    diagonal = math.hypot(spacing[0], spacing[1])
    found, done, settled = terrain_kernels.settle(heights, tangent, weight, margin, rate, iterations, spacing, CLOSED_EDGES, diagonal)
    heights[...] = found
    return done, settled
