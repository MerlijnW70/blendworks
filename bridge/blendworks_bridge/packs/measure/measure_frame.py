import numpy

PAD = 8
CHUNK_ROWS = 256
GREY = numpy.array([0.2126, 0.7152, 0.0722])


def turned_up(axis):
    if axis is None:
        return numpy.eye(3)
    start, end = numpy.asarray(axis[0], dtype=float), numpy.asarray(axis[1], dtype=float)
    up = end - start
    if numpy.hypot(*up) < 1.0:
        raise ValueError("the axis points must lie apart: [bottom, top] in pixels along the object's upright direction")
    angle = numpy.arctan2(up[0], -up[1])
    cos, sin = numpy.cos(angle), numpy.sin(angle)
    return numpy.array([[cos, sin, 0.0], [-sin, cos, 0.0], [0.0, 0.0, 1.0]])


def applied(matrix, points):
    points = numpy.asarray(points, dtype=float).reshape(-1, 2)
    lifted = numpy.hstack([points, numpy.ones((len(points), 1))]) @ matrix.T
    return lifted[:, :2] / lifted[:, 2:3]


def upright_frame(matrix, mask):
    rows, columns = numpy.nonzero(mask)
    corners = numpy.array([[columns.min(), rows.min()], [columns.max() + 1, rows.min()], [columns.max() + 1, rows.max() + 1], [columns.min(), rows.max() + 1]], dtype=float)
    mapped = applied(matrix, corners)
    low = numpy.floor(mapped.min(axis=0)) - PAD
    high = numpy.ceil(mapped.max(axis=0)) + PAD
    shift = numpy.array([[1.0, 0.0, -low[0]], [0.0, 1.0, -low[1]], [0.0, 0.0, 1.0]])
    size = (high - low).astype(int)
    return shift @ matrix, (int(size[1]), int(size[0]))


def sampled(matrix, shape, mask, photo):
    inverse = numpy.linalg.inv(matrix)
    rows, columns = shape
    out_mask = numpy.zeros(shape, dtype=bool)
    out_grey = numpy.ones(shape)
    grey = photo @ GREY
    height, width = mask.shape
    xs = numpy.arange(columns) + 0.5
    for low in range(0, rows, CHUNK_ROWS):
        ys = numpy.arange(low, min(rows, low + CHUNK_ROWS)) + 0.5
        grid = numpy.stack(numpy.meshgrid(xs, ys), axis=-1).reshape(-1, 2)
        source = applied(inverse, grid)
        x = numpy.floor(source[:, 0]).astype(int)
        y = numpy.floor(source[:, 1]).astype(int)
        inside = (x >= 0) & (x < width) & (y >= 0) & (y < height)
        picked_mask = numpy.zeros(len(grid), dtype=bool)
        picked_grey = numpy.ones(len(grid))
        picked_mask[inside] = mask[y[inside], x[inside]]
        picked_grey[inside] = grey[y[inside], x[inside]]
        out_mask[low:low + len(ys)] = picked_mask.reshape(len(ys), columns)
        out_grey[low:low + len(ys)] = picked_grey.reshape(len(ys), columns)
    return out_mask, out_grey


def upright(mask, photo, matrix):
    placed, shape = upright_frame(matrix, mask)
    up_mask, up_grey = sampled(placed, shape, mask, photo)
    return {"mask": up_mask, "grey": up_grey, "matrix": placed}


def row_extents(mask):
    rows = numpy.flatnonzero(mask.any(axis=1))
    left = numpy.argmax(mask[rows], axis=1)
    right = mask.shape[1] - numpy.argmax(mask[rows, ::-1], axis=1)
    return rows, left.astype(float), right.astype(float)
