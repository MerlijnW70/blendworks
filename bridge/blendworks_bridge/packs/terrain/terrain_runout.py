"""Python reference of block runout: a block falls down the steep face, keeps a share of its fall energy, then slides down the steepest descent until friction has taken its energy."""

import math

import numpy


def step_length(columns, spacing, start, end):
    dx = (end % columns - start % columns) * spacing[0]
    dy = (end // columns - start // columns) * spacing[1]
    return math.sqrt(dx * dx + dy * dy)


def run_blocks(surface, target, steep, starts, friction, gravity, impact_kept, most_steps, spacing):
    flat = numpy.asarray(surface, dtype=numpy.float64).ravel()
    columns = surface.shape[1]
    stops = numpy.empty(len(starts), dtype=numpy.int32)
    travelled = numpy.empty(len(starts))
    for block, start in enumerate(starts.tolist()):
        cell, run = start, 0.0
        for _ in range(most_steps):
            following = int(target[cell])
            if steep[cell] <= 0.0 or following == cell:
                break
            run += step_length(columns, spacing, cell, following)
            cell = following
        energy = 2.0 * gravity * (flat[start] - flat[cell]) * impact_kept
        heading = None
        rows = surface.shape[0]
        for _ in range(most_steps):
            following = int(target[cell])
            if following == cell:
                if heading is None:
                    break
                row, column = cell // columns + heading[0], cell % columns + heading[1]
                if not (0 <= row < rows and 0 <= column < columns):
                    break
                following = row * columns + column
            heading = (following // columns - cell // columns, following % columns - cell % columns)
            reach = step_length(columns, spacing, cell, following)
            energy += 2.0 * gravity * ((flat[cell] - flat[following]) - float(friction[block]) * reach)
            if energy <= 0.0:
                break
            cell, run = following, run + reach
        stops[block], travelled[block] = cell, run
    return stops, travelled
