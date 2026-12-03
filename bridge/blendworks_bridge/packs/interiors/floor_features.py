import math

KNOT_U, KNOT_V, KNOT_R = "knot_u", "knot_v", "knot_r"
KNOT_SIZE = (0.008, 0.022)
KNOT_STRETCH = 2.5
KNOT_SOURCE = ("common-grade pine and deal boards carry sound and dead knots 15-45 mm across, about one per metre of board; a flat-sawn face cuts "
               "a branch obliquely, so its knot is an oval two to three times longer than wide along the grain (grading rules for common pine "
               "boards; Hoadley, Understanding Wood, 2000)")
NAIL_HEAD = 0.004
NAIL_EDGE = 0.02
NAIL_RISE = 0.0001
NAIL_SOURCE = ("square-edged floorboards are face-nailed with two cut nails at every joist, about 20 mm in from each edge; joists stand at "
               "400 mm centres (TRADA and BS 8103-3 floor joist spacing; period carpentry practice)")


def board_frame(element):
    whole = element.get("whole", element["polygon"])
    centre = (sum(p[0] for p in whole) / len(whole), sum(p[1] for p in whole) / len(whole))
    c, s = math.cos(math.radians(element["axis"])), math.sin(math.radians(element["axis"]))
    along = [(p[0] - centre[0]) * c + (p[1] - centre[1]) * s for p in whole]
    across = [-(p[0] - centre[0]) * s + (p[1] - centre[1]) * c for p in whole]
    return centre, (c, s), (min(along), max(along)), (min(across), max(across))


def knot_of(generator, element, offset, growth, per_metre):
    _, _, along, across = board_frame(element)
    length = along[1] - along[0]
    if per_metre <= 0.0 or generator.random() > min(1.0, length * per_metre):
        return (0.0, 0.0, 0.0)
    t = generator.uniform(along[0] * 0.8, along[1] * 0.8)
    s = generator.uniform(across[0] * 0.5, across[1] * 0.5)
    radius = generator.uniform(*KNOT_SIZE)
    return (t * growth + offset[0], s * growth + offset[1], radius * growth)


def inside_polygon(point, polygon):
    x, y = point
    inside = False
    for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
    return inside


def nail_points(element, spacing):
    centre, (c, s), along, across = board_frame(element)
    first = math.ceil((along[0] + centre[0] * c + centre[1] * s) / spacing)
    found = []
    for k in range(first, first + int((along[1] - along[0]) / spacing) + 2):
        t = k * spacing - (centre[0] * c + centre[1] * s)
        if not along[0] + NAIL_EDGE < t < along[1] - NAIL_EDGE:
            continue
        for side in (across[0] + NAIL_EDGE, across[1] - NAIL_EDGE):
            point = (centre[0] + t * c - side * s, centre[1] + t * s + side * c)
            if inside_polygon(point, element["polygon"]):
                found.append(point)
    return found


def nail_heads(builder, element, height_at, spacing, slot):
    c, s = math.cos(math.radians(element["axis"])), math.sin(math.radians(element["axis"]))
    half = NAIL_HEAD / 2.0
    count = 0
    for x, y in nail_points(element, spacing):
        corners = [(x + (a * c - b * s) * half, y + (a * s + b * c) * half) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        builder.face([(px, py, height_at((px, py)) + NAIL_RISE) for px, py in corners], slot)
        count += 1
    return count
