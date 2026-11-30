"""Floor plan maths for rooms: wall centre lines, shared edges, per-edge offsets to the clear and outer outlines."""

import math

from ...core.errors import bad_args

TOLERANCE = 1e-6
PARALLEL = 1e-9


def signed_area(points):
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))


def counter_clockwise(points):
    points = [(float(x), float(y)) for x, y in points]
    return points if signed_area(points) > 0.0 else points[::-1]


def clean(points):
    kept = []
    for point in points:
        if not kept or math.dist(point, kept[-1]) > TOLERANCE:
            kept.append(point)
    if len(kept) > 1 and math.dist(kept[0], kept[-1]) <= TOLERANCE:
        kept.pop()
    return kept


def on_segment(point, a, b):
    length = math.dist(a, b)
    if length <= TOLERANCE:
        return None
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    along = (point[0] - a[0]) * ux + (point[1] - a[1]) * uy
    across = -(point[0] - a[0]) * uy + (point[1] - a[1]) * ux
    if abs(across) > TOLERANCE or along <= TOLERANCE or along >= length - TOLERANCE:
        return None
    return along


def split_at(points, others):
    """The polygon with every vertex of the other polygons that lies on one of its edges inserted, so shared stretches
    of wall become whole edges of both rooms."""
    result = []
    for index, a in enumerate(points):
        b = points[(index + 1) % len(points)]
        inserted = sorted({(along, other) for other in others for along in [on_segment(other, a, b)] if along is not None})
        result.append(a)
        result.extend(other for _, other in inserted)
    return clean(result)


def key(point):
    return (round(point[0], 5), round(point[1], 5))


def edge_kinds(plans):
    """For each room and edge, the name of the room on its other side, or None for an outside wall."""
    owners = {}
    for name, points in plans.items():
        for index, a in enumerate(points):
            b = points[(index + 1) % len(points)]
            owners[(key(a), key(b))] = name
    return {name: [owners.get((key(points[(index + 1) % len(points)]), key(a))) for index, a in enumerate(points)]
            for name, points in plans.items()}


def prepared(rooms):
    plans = {}
    for room in rooms:
        points = clean(counter_clockwise(room["plan"]))
        if len(points) < 3 or abs(signed_area(points)) <= TOLERANCE:
            raise bad_args(f"room {room['name']}: the plan needs three corners that enclose an area")
        plans[room["name"]] = points
    corners = [point for points in plans.values() for point in points]
    for name, points in plans.items():
        plans[name] = split_at(points, [point for point in corners if point not in points])
    return plans


def direction(a, b):
    length = math.dist(a, b)
    return ((b[0] - a[0]) / length, (b[1] - a[1]) / length), length


def inward(a, b):
    (ux, uy), _ = direction(a, b)
    return (-uy, ux)


def offset_corner(previous, current, following, before, after):
    """Corner of two edges offset inward by `before` and `after` metres; two points when the edges are parallel and the
    offsets differ, one point otherwise."""
    n1, n2 = inward(previous, current), inward(current, following)
    p1 = (current[0] + n1[0] * before, current[1] + n1[1] * before)
    p2 = (current[0] + n2[0] * after, current[1] + n2[1] * after)
    (d1x, d1y), _ = direction(previous, current)
    (d2x, d2y), _ = direction(current, following)
    cross = d1x * d2y - d1y * d2x
    if abs(cross) <= PARALLEL:
        return [p1] if abs(before - after) <= TOLERANCE else [p1, p2]
    t = ((p2[0] - p1[0]) * d2y - (p2[1] - p1[1]) * d2x) / cross
    return [(p1[0] + d1x * t, p1[1] + d1y * t)]


def offset_loop(points, distances):
    """The outline offset inward by a distance per edge (negative goes outward), with mitred corners; also the index of
    the plan corner each new point belongs to."""
    loop, corners = [], []
    count = len(points)
    for index in range(count):
        found = offset_corner(points[index - 1], points[index], points[(index + 1) % count], distances[index - 1], distances[index])
        loop.extend(found)
        corners.extend([index] * len(found))
    return loop, corners


def paired_loops(points, inner, outer):
    """Clear and outer outlines with the same number of points, corner by corner, so the wall ring between them is a
    strip of quads."""
    clear, clear_corners = offset_loop(points, inner)
    out, out_corners = offset_loop(points, outer)
    paired_clear, paired_out = [], []
    for index in range(len(points)):
        a = [p for p, c in zip(clear, clear_corners) if c == index]
        b = [p for p, c in zip(out, out_corners) if c == index]
        size = max(len(a), len(b))
        paired_clear.extend(a + [a[-1]] * (size - len(a)))
        paired_out.extend(b + [b[-1]] * (size - len(b)))
    return paired_clear, paired_out


def room_layout(rooms, exterior, partition):
    """Every room's plan (wall centre lines), the kind of each edge, the clear outline (inner wall faces) and the outer
    outline (outer faces of outside walls, centre lines of shared walls)."""
    plans = prepared(rooms)
    kinds = edge_kinds(plans)
    layout = {}
    for name, points in plans.items():
        thickness = [partition if other else exterior for other in kinds[name]]
        inner = [value / 2.0 for value in thickness]
        outer = [0.0 if other else -exterior / 2.0 for other in kinds[name]]
        clear, outside = paired_loops(points, inner, outer)
        if signed_area(clear) <= TOLERANCE:
            raise bad_args(f"room {name}: the walls are thicker than the room is wide")
        layout[name] = {"plan": points, "neighbours": kinds[name], "thickness": thickness, "clear": clear, "outer": outside,
                        "clear_outline": clean(clear)}
    return layout


def inside(point, polygon):
    x, y = point
    hit = False
    for index, a in enumerate(polygon):
        b = polygon[(index + 1) % len(polygon)]
        if (a[1] > y) != (b[1] > y) and x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            hit = not hit
    return hit


def distance_to_outline(point, polygon):
    best = math.inf
    for index, a in enumerate(polygon):
        b = polygon[(index + 1) % len(polygon)]
        (ux, uy), length = direction(a, b) if math.dist(a, b) > TOLERANCE else ((0.0, 0.0), 0.0)
        along = min(max((point[0] - a[0]) * ux + (point[1] - a[1]) * uy, 0.0), length)
        best = min(best, math.dist(point, (a[0] + ux * along, a[1] + uy * along)))
    return best


def wall_segments(points):
    return [(points[index], points[(index + 1) % len(points)]) for index in range(len(points))]
