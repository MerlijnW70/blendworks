import numpy

AROUND = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
LEAST_TOLERANCE = 0.75


def traced_boundary(mask):
    rows, columns = numpy.nonzero(mask)
    if not len(rows):
        raise ValueError("no part was found inside the crop")
    first = int(numpy.argmin(rows * mask.shape[1] + columns))
    start = (int(columns[first]), int(rows[first]))
    height, width = mask.shape

    def solid(x, y):
        return 0 <= x < width and 0 <= y < height and bool(mask[y, x])

    boundary = [start]
    current, came = start, 0
    for _ in range(4 * int(mask.sum()) + 8):
        for turn in range(8):
            direction = (came + 6 + turn) % 8
            dx, dy = AROUND[direction]
            candidate = (current[0] + dx, current[1] + dy)
            if solid(*candidate):
                came = direction
                current = candidate
                break
        else:
            break
        if current == start:
            break
        boundary.append(current)
    return numpy.array(boundary, dtype=float) + 0.5


def simplified(points, tolerance):
    keep = numpy.zeros(len(points), dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        low, high = stack.pop()
        if high - low < 2:
            continue
        a, b = points[low], points[high]
        segment = b - a
        span = numpy.linalg.norm(segment)
        inner = points[low + 1:high]
        if span < 1e-9:
            distances = numpy.linalg.norm(inner - a, axis=1)
        else:
            distances = numpy.abs(segment[0] * (inner[:, 1] - a[1]) - segment[1] * (inner[:, 0] - a[0])) / span
        j = int(numpy.argmax(distances))
        if distances[j] > tolerance:
            keep[low + 1 + j] = True
            stack += [(low, low + 1 + j), (low + 1 + j, high)]
    return points[keep]


def closed_outline(points, most):
    far = int(numpy.argmax(numpy.linalg.norm(points - points[0], axis=1)))
    tolerance = LEAST_TOLERANCE
    while True:
        first = simplified(points[: far + 1], tolerance)
        second = simplified(numpy.vstack([points[far:], points[:1]]), tolerance)
        outline = numpy.vstack([first[:-1], second[:-1]])
        if len(outline) <= most:
            return outline, tolerance
        tolerance *= 1.5


def sawn_output(mask, axis, most):
    boundary = traced_boundary(mask)
    outline, tolerance = closed_outline(boundary, most)
    if axis is None:
        along = numpy.array([1.0, 0.0])
    else:
        along = numpy.asarray(axis[1], dtype=float) - numpy.asarray(axis[0], dtype=float)
        along /= numpy.linalg.norm(along)
    across = numpy.array([along[1], -along[0]])
    local = numpy.stack([outline @ along, outline @ across], axis=1)
    middle = (local.min(axis=0) + local.max(axis=0)) / 2.0
    return local - middle, outline, len(boundary), tolerance
