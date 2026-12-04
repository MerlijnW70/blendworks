import numpy


def row_crossings(polygon, rows):
    start = polygon
    end = numpy.roll(polygon, -1, axis=0)
    low = numpy.minimum(start[:, 1], end[:, 1])
    high = numpy.maximum(start[:, 1], end[:, 1])
    first = numpy.clip(numpy.ceil(low - 0.5), 0, rows).astype(numpy.int64)
    last = numpy.clip(numpy.ceil(high - 0.5), 0, rows).astype(numpy.int64)
    counts = last - first
    edge = numpy.repeat(numpy.arange(len(polygon)), counts)
    row = numpy.repeat(first, counts) + numpy.arange(counts.sum()) - numpy.repeat(numpy.cumsum(counts) - counts, counts)
    centre = row + 0.5
    share = (centre - start[edge, 1]) / (end[edge, 1] - start[edge, 1])
    return row, start[edge, 0] + share * (end[edge, 0] - start[edge, 0])


def filled(polygon, shape):
    rows, columns = shape
    row, x = row_crossings(numpy.asarray(polygon, dtype=numpy.float64), rows)
    order = numpy.lexsort((x, row))
    row, x = row[order], x[order]
    first = numpy.clip(numpy.ceil(x[0::2] - 0.5), 0, columns).astype(numpy.int64)
    last = numpy.clip(numpy.ceil(x[1::2] - 0.5), 0, columns).astype(numpy.int64)
    steps = numpy.zeros((rows, columns + 1), dtype=numpy.int32)
    numpy.add.at(steps, (row[0::2], first), 1)
    numpy.add.at(steps, (row[1::2], last), -1)
    return numpy.cumsum(steps, axis=1)[:, :columns] > 0
