"""Python reference of debris avalanching: only loose debris on fixed bedrock slides, down the steepest descent, to the angle of repose."""

import numpy

from .terrain_grid import INTERIOR


def descent(grid, surface, table, distances):
    best = numpy.zeros(grid.count)
    target = numpy.full(grid.count, -1, dtype=numpy.int64)
    slot_of = numpy.zeros(grid.count, dtype=numpy.int64)
    for slot in range(8):
        inside = table[slot] >= 0
        other = numpy.where(inside, surface[numpy.maximum(table[slot], 0)], numpy.nan)
        with numpy.errstate(invalid="ignore"):
            gradient = (surface - other) / distances[slot]
            better = inside & numpy.isfinite(other) & (gradient > best)
        best = numpy.where(better, gradient, best)
        target = numpy.where(better, table[slot], target)
        slot_of = numpy.where(better, slot, slot_of)
    return target, slot_of


def avalanche(grid, bedrock, debris, kept, tangent, share, tolerance, iterations):
    bedrock = numpy.asarray(bedrock, dtype=numpy.float64).ravel()
    current = numpy.asarray(debris, dtype=numpy.float64).ravel().copy()
    kept = numpy.asarray(kept, dtype=numpy.float64).ravel()
    if not (numpy.isfinite(current).all() and (current >= 0.0).all()):
        raise ValueError("every debris depth must be finite and at least 0")
    free = grid.status(bedrock) == INTERIOR
    table = grid.neighbours()
    distances = numpy.array(grid.distances())
    for done in range(1, iterations + 1):
        surface = bedrock + current
        target, slot = descent(grid, surface, table, distances)
        found = free & (target >= 0)
        excess = (surface - surface[numpy.maximum(target, 0)]) - tangent * distances[slot]
        moved = numpy.where(found & (excess > 0.0), numpy.minimum(current, excess * share), 0.0)
        target = numpy.where(moved > 0.0, target, -1)
        if moved.max(initial=0.0) <= tolerance:
            return current.reshape(grid.shape), done
        total = current - moved
        for neighbour in range(8):
            donor = table[neighbour]
            gives = (donor >= 0) & (target[numpy.maximum(donor, 0)] == numpy.arange(grid.count))
            total = numpy.where(gives, total + moved[numpy.maximum(donor, 0)], total)
        current = total * kept
    return current.reshape(grid.shape), iterations
