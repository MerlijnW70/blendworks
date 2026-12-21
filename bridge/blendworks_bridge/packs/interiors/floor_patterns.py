"""Laying patterns of floors as plan polygons: staggered planks, herringbone and chevron parquet, and tiles, each
element shrunk by its joint and clipped to the room."""

import math
import random

from . import room_plan

PATTERNS = ("planks", "herringbone", "chevron", "tiles")
CHEVRON_ANGLE = 45.0
MIN_PIECE = 1e-5


def rotate(point, angle, centre):
    c, s = math.cos(angle), math.sin(angle)
    x, y = point[0] - centre[0], point[1] - centre[1]
    return (centre[0] + x * c - y * s, centre[1] + x * s + y * c)


def clip(subject, window):
    """Sutherland-Hodgman: the part of the subject polygon inside the convex, counter-clockwise window."""
    output = list(subject)
    for index, a in enumerate(window):
        b = window[(index + 1) % len(window)]
        if not output:
            return []
        source, output = output, []

        def side(p, a=a, b=b):
            return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])

        for j, current in enumerate(source):
            previous = source[j - 1]
            inside_now, inside_before = side(current) >= 0.0, side(previous) >= 0.0
            if inside_now != inside_before:
                t = side(previous) / (side(previous) - side(current))
                output.append((previous[0] + (current[0] - previous[0]) * t, previous[1] + (current[1] - previous[1]) * t))
            if inside_now:
                output.append(current)
    return room_plan.clean(output)


def shrink(polygon, gap):
    if gap <= 0.0:
        return list(polygon)
    loop, _ = room_plan.offset_loop(polygon, [gap / 2.0] * len(polygon))
    return loop


def extent(points, angle, centre):
    turned = [rotate(point, -angle, centre) for point in points]
    xs, ys = [p[0] for p in turned], [p[1] for p in turned]
    return min(xs), min(ys), max(xs), max(ys)


def rectangle(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def plank_rows(bounds, width, lengths, stagger, seed):
    """Rows of planks with random lengths; each end joint keeps at least `stagger` from the joints of the row before and
    the row before that, so no joints line up (no H-joints, no ladder). A plank that would break the rule is cut shorter
    or chosen longer, as a fitter does."""
    generator = random.Random(seed)
    x0, y0, x1, y1 = bounds
    rows, previous = [], []
    row = 0
    y = y0
    while y < y1:
        x = x0 - generator.uniform(0.0, lengths[0])
        pieces, joints = [], []
        while x < x1:
            length = fitting(generator, x, lengths, stagger, previous, x0, x1)
            pieces.append((x, x + length))
            x += length
            if x0 < x < x1:
                joints.append(x)
        rows.append({"row": row, "y": (y, y + width), "pieces": pieces, "joints": joints})
        previous = joints + (rows[-2]["joints"] if len(rows) > 1 else [])
        y += width
        row += 1
    return rows


def fitting(generator, x, lengths, stagger, previous, x0, x1):
    """A plank length whose end joint keeps clear of the earlier rows' joints: random within the length range when
    possible, else the nearest clear length a cut plank allows."""
    def clear(length):
        joint = x + length
        return not (x0 < joint < x1) or all(abs(joint - other) >= stagger for other in previous)

    for _ in range(24):
        length = generator.uniform(*lengths)
        if clear(length):
            return length
    candidates = [lengths[0] + (lengths[1] - lengths[0]) * k / 64.0 for k in range(65)]
    candidates += [stagger + (lengths[0] - stagger) * k / 64.0 for k in range(65)]
    for length in candidates:
        if clear(length):
            return length
    return lengths[1]


def planks(bounds, p):
    elements = []
    for row in plank_rows(bounds, p["width"], (p["length_min"], p["length_max"]), p["stagger"], p["seed"]):
        for index, (a, b) in enumerate(row["pieces"]):
            elements.append({"polygon": rectangle(a, row["y"][0], b, row["y"][1]), "axis": 0.0, "row": row["row"], "index": index})
    return elements


def herringbone(bounds, p):
    """Blocks of length L and width w in the 90-degree herringbone: horizontal and vertical blocks stepping by w along
    the diagonal, the steps repeated every (L, -L); turned 45 degrees so the zigzag runs along the pattern axis."""
    w, L = p["width"], p["length"]
    x0, y0, x1, y1 = bounds
    elements = []
    reach = int(math.ceil(max(x1 - x0, y1 - y0) * 2.0 / w)) + 4
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    for j in range(-reach // 2 - 2, reach // 2 + 3):
        for k in range(-reach, reach + 1):
            ox, oy = cx + j * L + k * w, cy - j * L + k * w
            horizontal = rectangle(ox, oy, ox + L, oy + w)
            vertical = rectangle(ox + L, oy + w - L, ox + L + w, oy + w)
            for polygon, axis in ((horizontal, 0.0), (vertical, 90.0)):
                turned = [rotate(point, math.radians(45.0), (cx, cy)) for point in polygon]
                elements.append({"polygon": turned, "axis": axis + 45.0, "row": j, "index": k})
    return elements


def chevron(bounds, p):
    """Parallelogram blocks with ends cut at 45 degrees, meeting point to point in columns: the zigzag of chevron."""
    w, L = p["width"], p["length"]
    angle = math.radians(CHEVRON_ANGLE)
    run, rise, height = L * math.cos(angle), L * math.sin(angle), w / math.cos(angle)
    x0, y0, x1, y1 = bounds
    elements = []
    columns = int(math.ceil((x1 - x0) / (2.0 * run))) + 2
    rows = int(math.ceil((y1 - y0 + 2 * rise) / height)) + 2
    for column in range(-1, columns):
        left = x0 + column * 2.0 * run
        for row in range(-2, rows):
            base = y0 - rise + row * height
            rising = [(left, base), (left + run, base + rise), (left + run, base + rise + height), (left, base + height)]
            falling = [(left + run, base + rise), (left + 2 * run, base), (left + 2 * run, base + height), (left + run, base + rise + height)]
            elements.append({"polygon": rising, "axis": CHEVRON_ANGLE, "row": row, "index": 2 * column})
            elements.append({"polygon": falling, "axis": -CHEVRON_ANGLE, "row": row, "index": 2 * column + 1})
    return elements


def tiles(bounds, p):
    size = p["size"]
    x0, y0, x1, y1 = bounds
    elements = []
    row = 0
    y = y0
    while y < y1:
        shift = (row % 2) * size * p["offset"]
        x = x0 - shift
        index = 0
        while x < x1:
            elements.append({"polygon": rectangle(x, y, x + size, y + size), "axis": 0.0, "row": row, "index": index})
            x += size
            index += 1
        y += size
        row += 1
    return elements


BUILDERS = {"planks": planks, "herringbone": herringbone, "chevron": chevron, "tiles": tiles}


def lay(outline, pattern, p):
    """Every element of the pattern laid over the outline at p["angle"] degrees from the plan x axis, shrunk by the
    joint and clipped to the outline; each with its centre, its grain axis and its place in the pattern."""
    angle = math.radians(p["angle"])
    centre = tuple(sum(point[index] for point in outline) / len(outline) for index in range(2))
    x0, y0, x1, y1 = extent(outline, angle, centre)
    bounds = (x0 - p["start"][0], y0 - p["start"][1], x1, y1)
    laid = []
    for element in BUILDERS[pattern](bounds, p):
        polygon = [rotate(point, angle, centre) for point in shrink(element["polygon"], p["joint"])]
        if room_plan.signed_area(polygon) < 0.0:
            polygon = polygon[::-1]
        piece = clip(outline, polygon)
        if len(piece) < 3 or room_plan.signed_area(piece) < MIN_PIECE:
            continue
        laid.append(dict(element, polygon=piece, whole=[rotate(point, angle, centre) for point in element["polygon"]],
                         axis=element["axis"] + p["angle"]))
    return laid
