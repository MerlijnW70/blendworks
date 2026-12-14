import math

TOUCH = 1e-7


def signed_area(points):
    total = 0.0
    for index, (x0, y0) in enumerate(points):
        x1, y1 = points[(index + 1) % len(points)]
        total += x0 * y1 - x1 * y0
    return total / 2.0


def counter_clockwise(points):
    return list(points) if signed_area(points) > 0.0 else list(reversed(points))


def inside(point, polygon):
    x, y = point
    result = False
    for index, (x0, y0) in enumerate(polygon):
        x1, y1 = polygon[index - 1]
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            result = not result
    return result


def segment_distance(point, a, b):
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    length = dx * dx + dy * dy
    t = 0.0 if length == 0.0 else max(0.0, min(1.0, ((point[0] - ax) * dx + (point[1] - ay) * dy) / length))
    return math.hypot(point[0] - ax - t * dx, point[1] - ay - t * dy)


def edges_of(polygon):
    return [(polygon[index], polygon[(index + 1) % len(polygon)]) for index in range(len(polygon))]


def cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def crossing(a, b, c, d):
    d1, d2, d3, d4 = cross(c, d, a), cross(c, d, b), cross(a, b, c), cross(a, b, d)
    return ((d1 > TOUCH * TOUCH and d2 < -TOUCH * TOUCH) or (d1 < -TOUCH * TOUCH and d2 > TOUCH * TOUCH)) and \
        ((d3 > TOUCH * TOUCH and d4 < -TOUCH * TOUCH) or (d3 < -TOUCH * TOUCH and d4 > TOUCH * TOUCH))


def polygon_gap(first, second):
    if any(crossing(a, b, c, d) for a, b in edges_of(first) for c, d in edges_of(second)):
        return 0.0
    gaps = [segment_distance(point, a, b) for point in first for a, b in edges_of(second)]
    gaps += [segment_distance(point, a, b) for point in second for a, b in edges_of(first)]
    return min(gaps)


def bounds(points, grow=0.0):
    xs, ys = [point[0] for point in points], [point[1] for point in points]
    return min(xs) - grow, min(ys) - grow, max(xs) + grow, max(ys) + grow


def boxes_meet(first, second):
    return first[0] <= second[2] and second[0] <= first[2] and first[1] <= second[3] and second[1] <= first[3]


def same(a, b):
    return abs(a[0] - b[0]) <= TOUCH and abs(a[1] - b[1]) <= TOUCH


def overlap(first, second):
    for a, b in edges_of(first):
        for c, d in edges_of(second):
            if crossing(a, b, c, d):
                return True
    for polygon, other in ((first, second), (second, first)):
        for point in polygon:
            if any(same(point, corner) for corner in other):
                continue
            if any(segment_distance(point, a, b) <= TOUCH for a, b in edges_of(other)):
                return True
            if inside(point, other):
                return True
    probe = just_inside(first)
    return inside(probe, second) and not any(segment_distance(probe, a, b) <= TOUCH for a, b in edges_of(second))


def just_inside(polygon):
    (ax, ay), (bx, by) = polygon[0], polygon[1]
    length = math.hypot(bx - ax, by - ay)
    turn = math.copysign(TOUCH * 10.0 / length, signed_area(polygon))
    return ((ax + bx) / 2.0 - (by - ay) * turn, (ay + by) / 2.0 + (bx - ax) * turn)


def incentre(a, b, c):
    la, lb, lc = math.dist(b, c), math.dist(c, a), math.dist(a, b)
    total = la + lb + lc
    return [(la * a[k] + lb * b[k] + lc * c[k]) / total for k in range(len(a))], total
