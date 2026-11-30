"""Neighbour offsets, border tests and cell-to-world mapping shared by the modules that walk regular grids.

Offsets are (row step, column step). The orders are kept apart because a module that takes the first of equal
candidates depends on its order: CLOCKWISE is the terrain core's (east first, then clockwise), EIGHT the four sides
before the diagonals, ROW_MAJOR the eight neighbours in reading order. FORWARD is the first half of CLOCKWISE, which
meets every pair of neighbouring cells once."""

import numpy

FOUR = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
EIGHT = FOUR + DIAGONAL
CLOCKWISE = ((0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1))
ROW_MAJOR = tuple((row, column) for row in (-1, 0, 1) for column in (-1, 0, 1) if row or column)
FORWARD = CLOCKWISE[:4]


def inside(shape, row, column):
    return 0 <= row < shape[0] and 0 <= column < shape[1]


def on_border(shape, row, column):
    return row in (0, shape[0] - 1) or column in (0, shape[1] - 1)


def neighbours(shape, row, column, offsets=EIGHT):
    """The cells next to (row, column) that lie inside the grid, in the order of offsets."""
    for row_step, column_step in offsets:
        other_row, other_column = row + row_step, column + column_step
        if 0 <= other_row < shape[0] and 0 <= other_column < shape[1]:
            yield other_row, other_column


def shifted_pairs(shape, row_step, column_step):
    """Slices (first, second) of a grid such that second[k] is the neighbour at (row_step, column_step) of first[k]."""
    rows, columns = shape
    first = (slice(max(0, -row_step), rows - max(0, row_step)), slice(max(0, -column_step), columns - max(0, column_step)))
    second = (slice(max(0, row_step), rows - max(0, -row_step)), slice(max(0, column_step), columns - max(0, -column_step)))
    return first, second


def node_coordinates(origin, cell, count):
    """World coordinates along one axis of grid nodes that sit on the cell corners: origin + index x cell."""
    return origin + numpy.arange(count) * cell


def centre_coordinates(low, cell, count):
    """World coordinates along one axis of cell centres: low + (index + 0.5) x cell."""
    return low + (numpy.arange(count) + 0.5) * cell


def centre_of(low, cell, index):
    return low + (index + 0.5) * cell
