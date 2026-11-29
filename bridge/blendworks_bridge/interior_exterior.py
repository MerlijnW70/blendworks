"""What a room's windows look out on, laid out from the house: the side the windows face, a hedge along the garden's
edge, trees in the garden, a neighbouring house across the street with windows and a pitched roof."""

import math

from . import room_plan

HEDGE_SPACING = 1.1
TREE_OFFSETS = ((-0.35, 0.55), (0.3, 0.75), (0.7, 0.5), (-0.8, 0.85))
NEIGHBOUR_DEPTH = 8.0
NEIGHBOUR_STOREYS = 2
STOREY = 2.8
ROOF_PITCH = 40.0


def outlook(record):
    """The direction the windows face (the mean of their outward normals) and the house's footprint corners."""
    windows = [o for o in record["openings"].values() if o["kind"] == "window" and o["exterior"]]
    corners = [tuple(point) for room in record["rooms"].values() for point in room["plan"]]
    if not windows:
        return None, corners
    x = -sum(o["inward"][0] for o in windows)
    y = -sum(o["inward"][1] for o in windows)
    length = math.hypot(x, y) or 1.0
    return (x / length, y / length), corners


def frame(direction, corners):
    """Origin on the facade the windows look out of, and the axis along it, for laying out the garden."""
    nx, ny = direction
    along = (-ny, nx)
    depths = [px * nx + py * ny for px, py in corners]
    spans = [px * along[0] + py * along[1] for px, py in corners]
    front = max(depths)
    middle = (min(spans) + max(spans)) / 2.0
    origin = (nx * front + along[0] * middle, ny * front + along[1] * middle)
    return origin, along, max(spans) - min(spans)


def point(origin, direction, along, out, side):
    return (origin[0] + direction[0] * out + along[0] * side, origin[1] + direction[1] * out + along[1] * side)


def hedge(origin, direction, along, width, distance):
    count = max(3, int((width + 6.0) / HEDGE_SPACING))
    start = -(count - 1) * HEDGE_SPACING / 2.0
    return [point(origin, direction, along, distance + 0.2 * math.sin(index * 1.7), start + index * HEDGE_SPACING) for index in range(count)]


def trees(origin, direction, along, width, distance, count):
    return [point(origin, direction, along, distance * out, width * side) for side, out in TREE_OFFSETS[:count]]


def neighbour_plan(origin, direction, along, width, street):
    """The house across the street as a plan rectangle, its long side facing ours."""
    half = max(width, 8.0) / 2.0 + 1.0
    near, far = street, street + NEIGHBOUR_DEPTH
    corners = [point(origin, direction, along, out, side) for out, side in ((near, -half), (near, half), (far, half), (far, -half))]
    return room_plan.counter_clockwise(corners), half


def neighbour_windows(origin, direction, along, half, street):
    spacing = 2.6
    count = max(2, int(2.0 * half / spacing))
    start = -(count - 1) * spacing / 2.0
    return [point(origin, direction, along, street, start + index * spacing) for index in range(count)]


def roof(plan, height, direction):
    """A gable roof over a rectangular plan, its ridge along the facade: eight points and the faces between them."""
    nx, ny = direction
    depths = [px * nx + py * ny for px, py in plan]
    near, far = min(depths), max(depths)
    rise = (far - near) / 2.0 * math.tan(math.radians(ROOF_PITCH))
    eave = [(px, py, height) for px, py in plan]
    ridge = []
    for px, py in plan:
        depth = px * nx + py * ny
        shift = (near + far) / 2.0 - depth
        ridge.append((px + nx * shift, py + ny * shift, height + rise))
    return eave, ridge


def ground_around(corners, origin, half, wall):
    """Ground rectangles around the house's footprint, so the lawn never grows through its floor."""
    xs, ys = [x for x, _ in corners], [y for _, y in corners]
    x0, y0, x1, y1 = min(xs) - wall, min(ys) - wall, max(xs) + wall, max(ys) + wall
    gx0, gy0, gx1, gy1 = origin[0] - half, origin[1] - half, origin[0] + half, origin[1] + half
    gx0, gy0, gx1, gy1 = min(gx0, x0 - 1.0), min(gy0, y0 - 1.0), max(gx1, x1 + 1.0), max(gy1, y1 + 1.0)
    return [(gx0, gy0, gx1, y0), (gx0, y1, gx1, gy1), (gx0, y0, x0, y1), (x1, y0, gx1, y1)]
