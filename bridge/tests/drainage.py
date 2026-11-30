import numpy

from blendworks_bridge.core.grid_steps import ROW_MAJOR as NEIGHBOURS
from blendworks_bridge.packs.liquids.liquid_grid import priority_filled

FILL_RISE = 1e-6


def filled(heights):
    return priority_filled(heights, FILL_RISE)


def accumulation(heights):
    level = filled(heights)
    rows, columns = level.shape
    area = numpy.ones(level.shape)
    receiver = {}
    for flat in numpy.argsort(-level, axis=None):
        row, column = divmod(int(flat), columns)
        best, target = 0.0, None
        for step_row, step_column in NEIGHBOURS:
            other_row, other_column = row + step_row, column + step_column
            if 0 <= other_row < rows and 0 <= other_column < columns:
                drop = (level[row, column] - level[other_row, other_column]) / (1.4142 if step_row and step_column else 1.0)
                if drop > best:
                    best, target = drop, (other_row, other_column)
        if target is not None:
            area[target] += area[row, column]
            receiver[(row, column)] = target
    return area, receiver


def drainage(heights, threshold):
    area, receiver = accumulation(heights)
    channel = area >= threshold
    inflow = numpy.zeros(heights.shape, dtype=int)
    for source, target in receiver.items():
        if channel[source] and channel[target]:
            inflow[target] += 1
    return {
        "channel_share": float(channel.mean()),
        "confluences": int((inflow >= 2).sum()),
        "sink_volume": float((filled(heights) - heights).sum()),
    }
