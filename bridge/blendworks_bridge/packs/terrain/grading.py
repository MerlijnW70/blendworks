import numpy


def smoothstep(edge0, edge1, x):
    t = numpy.clip((numpy.asarray(x, dtype=numpy.float64) - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _segment_distance(px, py, ax, ay, bx, by):
    dx = bx - ax
    dy = by - ay
    length_sq = dx * dx + dy * dy
    if length_sq == 0.0:
        return numpy.hypot(px - ax, py - ay)
    t = numpy.clip(((px - ax) * dx + (py - ay) * dy) / length_sq, 0.0, 1.0)
    return numpy.hypot(px - (ax + t * dx), py - (ay + t * dy))


def point_to_polygon_distance(xs, ys, polygon):
    px = numpy.asarray(xs, dtype=numpy.float64)
    py = numpy.asarray(ys, dtype=numpy.float64)
    poly = numpy.asarray(polygon, dtype=numpy.float64)
    min_dist = numpy.full(px.shape, numpy.inf, dtype=numpy.float64)
    inside = numpy.zeros(px.shape, dtype=bool)
    count = len(poly)
    for i in range(count):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % count]
        min_dist = numpy.minimum(min_dist, _segment_distance(px, py, ax, ay, bx, by))
        if ay != by:
            inside ^= ((ay > py) != (by > py)) & (px < ax + (py - ay) * (bx - ax) / (by - ay))
    return numpy.where(inside, 0.0, min_dist)


def point_to_polyline_distance(xs, ys, points):
    px = numpy.asarray(xs, dtype=numpy.float64)
    py = numpy.asarray(ys, dtype=numpy.float64)
    pts = numpy.asarray(points, dtype=numpy.float64)
    min_dist = numpy.full(px.shape, numpy.inf, dtype=numpy.float64)
    for i in range(len(pts) - 1):
        ax, ay = pts[i]
        bx, by = pts[i + 1]
        min_dist = numpy.minimum(min_dist, _segment_distance(px, py, ax, ay, bx, by))
    return min_dist


def grade_heights(xs, ys, zs, pads, paths, mask=None):
    px = numpy.asarray(xs, dtype=numpy.float64)
    py = numpy.asarray(ys, dtype=numpy.float64)
    base = numpy.asarray(zs, dtype=numpy.float64)
    current = base.copy()
    pad_weights = numpy.zeros_like(current)
    path_weights = numpy.zeros_like(current)
    for pad in pads:
        dist = point_to_polygon_distance(px, py, pad["polygon"])
        blend = float(pad.get("blend", 2.0))
        if "height" in pad and pad["height"] is not None:
            target = float(pad["height"])
        else:
            inside = dist == 0.0
            target = float(current[inside].mean()) if inside.any() else float(current.ravel()[int(numpy.argmin(dist))])
        weight = 1.0 - smoothstep(0.0, blend, dist)
        current = current * (1.0 - weight) + target * weight
        pad_weights = numpy.maximum(pad_weights, weight)
    for path in paths:
        dist = point_to_polyline_distance(px, py, path["points"])
        half = 0.5 * float(path.get("width", 2.0))
        blend = float(path.get("blend", 1.5))
        depth = float(path.get("depth", -0.08))
        crown = float(path.get("crown", 0.02))
        ratio = numpy.minimum(dist / half, 1.0)
        profile = depth + crown * (1.0 - ratio * ratio)
        weight = (1.0 - smoothstep(half, half + blend, dist)) * (1.0 - pad_weights)
        current = current + profile * weight
        path_weights = numpy.maximum(path_weights, weight)
    if mask is not None:
        factor = numpy.clip(numpy.asarray(mask, dtype=numpy.float64), 0.0, 1.0)
        current = base + (current - base) * factor
    return current, pad_weights, path_weights
