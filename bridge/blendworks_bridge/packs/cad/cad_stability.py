import numpy

GRID = 1e-4


def cross(origin, a, b):
    return (a[0] - origin[0]) * (b[1] - origin[1]) - (a[1] - origin[1]) * (b[0] - origin[0])


def hull(points):
    points = sorted(set(map(tuple, points)))
    if len(points) < 3:
        return points
    lower, upper = [], []
    for point in points:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], point) <= 0.0:
            lower.pop()
        lower.append(point)
    for point in reversed(points):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], point) <= 0.0:
            upper.pop()
        upper.append(point)
    return lower[:-1] + upper[:-1]


def segment_distance(point, a, b):
    a, b, point = numpy.asarray(a), numpy.asarray(b), numpy.asarray(point)
    along = b - a
    length = float(along @ along)
    t = 0.0 if length <= 0.0 else min(1.0, max(0.0, float((point - a) @ along) / length))
    return float(numpy.linalg.norm(point - (a + t * along)))


def margin(polygon, point):
    if len(polygon) < 3:
        return -min((segment_distance(point, polygon[index], polygon[(index + 1) % len(polygon)]) for index in range(len(polygon))), default=numpy.inf)
    inside = all(cross(polygon[index], polygon[(index + 1) % len(polygon)], point) >= 0.0 for index in range(len(polygon)))
    edge = min(segment_distance(point, polygon[index], polygon[(index + 1) % len(polygon)]) for index in range(len(polygon)))
    return edge if inside else -edge


def footprint(meshes, feet, ground, band):
    points = []
    for index in feet:
        vertices = meshes[index][0]
        low = vertices[vertices[:, 2] <= ground + band][:, :2]
        points.append(numpy.round(low / GRID) * GRID)
    return hull(numpy.concatenate(points)) if points else []


def stability(meshes, feet, ground, band, centre):
    polygon = footprint(meshes, feet, ground, band)
    if not polygon:
        return {"stands": False, "margin_mm": None, "footprint": []}
    found = margin(polygon, (float(centre[0]), float(centre[1])))
    return {"stands": bool(found >= 0.0), "margin_mm": round(found * 1000.0, 1), "footprint": [[round(x, 4), round(y, 4)] for x, y in polygon]}
