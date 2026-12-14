import math

import numpy

CHORD_ERROR = 0.0001
TINY = 1e-12
SMOOTH = 1e-7


def point(x, y):
    return numpy.array([float(x), float(y)])


def polar(centre, radius, angle):
    return numpy.asarray(centre, dtype=float) + radius * numpy.array([math.cos(angle), math.sin(angle)])


def angle_of(centre, at):
    offset = numpy.asarray(at, dtype=float) - numpy.asarray(centre, dtype=float)
    return math.atan2(offset[1], offset[0])


def turn(start, end, direction):
    return ((end - start) * direction) % math.tau


def arc(centre, radius, start, end, direction):
    centre = numpy.asarray(centre, dtype=float)
    first = angle_of(centre, start)
    sweep = turn(first, angle_of(centre, end), direction)
    return {"kind": "arc", "centre": centre, "radius": float(radius), "start": first, "sweep": sweep * direction}


def line(start, end):
    return {"kind": "line", "start": numpy.asarray(start, dtype=float), "end": numpy.asarray(end, dtype=float)}


def at(piece, share):
    if piece["kind"] == "line":
        return piece["start"] + (piece["end"] - piece["start"]) * share
    return polar(piece["centre"], piece["radius"], piece["start"] + piece["sweep"] * share)


def heading(piece, share):
    if piece["kind"] == "line":
        direction = piece["end"] - piece["start"]
        return direction / max(numpy.linalg.norm(direction), TINY)
    angle = piece["start"] + piece["sweep"] * share
    sign = 1.0 if piece["sweep"] > 0 else -1.0
    return numpy.array([-math.sin(angle), math.cos(angle)]) * sign


def right_of(direction):
    return numpy.array([direction[1], -direction[0]])


def piece_area(piece):
    if piece["kind"] == "line":
        a, b = piece["start"], piece["end"]
        return 0.5 * float(a[0] * b[1] - b[0] * a[1])
    (cx, cy), r = piece["centre"], piece["radius"]
    a0 = piece["start"]
    a1 = a0 + piece["sweep"]
    return 0.5 * (r * r * piece["sweep"] + r * cx * (math.sin(a1) - math.sin(a0)) - r * cy * (math.cos(a1) - math.cos(a0)))


def loop_area(loop):
    return sum(piece_area(piece) for piece in loop)


def reversed_loop(loop):
    out = []
    for piece in reversed(loop):
        if piece["kind"] == "line":
            out.append(line(piece["end"], piece["start"]))
        else:
            out.append(dict(piece, start=piece["start"] + piece["sweep"], sweep=-piece["sweep"]))
    return out


def counter_clockwise(loop):
    return loop if loop_area(loop) > 0 else reversed_loop(loop)


def segments_for(radius, sweep, error=CHORD_ERROR):
    step = 2.0 * math.acos(max(1.0 - error / radius, -1.0))
    return max(1, int(math.ceil(abs(sweep) / step - 1e-9)))


def carrier(piece, distance):
    if piece["kind"] == "line":
        shift = right_of(heading(piece, 0.0)) * distance
        return {"kind": "line", "start": piece["start"] + shift, "end": piece["end"] + shift}
    radius = piece["radius"] + distance * (1.0 if piece["sweep"] > 0 else -1.0)
    if radius <= SMOOTH:
        return None
    return dict(piece, radius=radius)


def circle_circle(a, b):
    ca, cb, ra, rb = a["centre"], b["centre"], a["radius"], b["radius"]
    gap = cb - ca
    d = float(numpy.linalg.norm(gap))
    if d < TINY:
        return []
    along = (d * d + ra * ra - rb * rb) / (2.0 * d)
    height = math.sqrt(max(ra * ra - along * along, 0.0))
    unit = gap / d
    base = ca + unit * along
    side = numpy.array([-unit[1], unit[0]])
    return [base + side * height, base - side * height]


def line_circle(a, b):
    origin, direction = a["start"], a["end"] - a["start"]
    direction = direction / max(numpy.linalg.norm(direction), TINY)
    offset = origin - b["centre"]
    along = float(numpy.dot(offset, direction))
    rest = along * along - (float(numpy.dot(offset, offset)) - b["radius"] ** 2)
    root = math.sqrt(max(rest, 0.0))
    return [origin + direction * (-along + root), origin + direction * (-along - root)]


def line_line(a, b):
    da, db = a["end"] - a["start"], b["end"] - b["start"]
    cross = da[0] * db[1] - da[1] * db[0]
    if abs(cross) < TINY:
        return [(a["end"] + b["start"]) / 2.0]
    offset = b["start"] - a["start"]
    share = (offset[0] * db[1] - offset[1] * db[0]) / cross
    return [a["start"] + da * share]


def crossings(a, b):
    if a["kind"] == "line" and b["kind"] == "line":
        return line_line(a, b)
    if a["kind"] == "line":
        return line_circle(a, b)
    if b["kind"] == "line":
        return line_circle(b, a)
    return circle_circle(a, b)


def nearest(candidates, reference):
    return min(candidates, key=lambda candidate: float(numpy.linalg.norm(candidate - reference)))


def smooth_joint(before, after):
    return abs(float(numpy.cross(heading(before, 1.0), heading(after, 0.0)))) < SMOOTH and float(numpy.dot(heading(before, 1.0), heading(after, 0.0))) > 0.0


def joint_point(loop, carriers, previous, index, distance):
    corner = loop[index]["start"] if loop[index]["kind"] == "line" else at(loop[index], 0.0)
    normal = right_of(heading(loop[previous], 1.0)) + right_of(heading(loop[index], 0.0))
    reference = corner + normal / max(numpy.linalg.norm(normal), TINY) * distance
    if (previous + 1) % len(loop) == index and smooth_joint(loop[previous], loop[index]):
        return corner + right_of(heading(loop[index], 0.0)) * distance
    return nearest(crossings(carriers[previous], carriers[index]), reference)


def spanned(piece, start, end):
    if piece["kind"] == "line":
        return line(start, end)
    direction = 1.0 if piece["sweep"] > 0 else -1.0
    return arc(piece["centre"], piece["radius"], start, end, direction)


def turned_back(original, made):
    if original["kind"] == "line":
        return float(numpy.dot(made["end"] - made["start"], original["end"] - original["start"])) <= 0.0
    return abs(abs(made["sweep"]) - abs(original["sweep"])) > math.pi


def offset_loop(loop, distance):
    if abs(distance) < TINY:
        return [dict(piece) for piece in loop], [at(piece, 0.0) for piece in loop]
    carriers = [carrier(piece, distance) for piece in loop]
    count = len(loop)
    while True:
        living = [index for index in range(count) if carriers[index] is not None]
        joints = {index: joint_point(loop, carriers, living[(k - 1) % len(living)], index, distance) for k, index in enumerate(living)}
        dead = []
        made = {}
        for k, index in enumerate(living):
            following = living[(k + 1) % len(living)]
            made[index] = spanned(carriers[index], joints[index], joints[following])
            if turned_back(loop[index], made[index]):
                dead.append(index)
        if not dead:
            break
        shortest = min(dead, key=lambda index: abs(made[index]["sweep"]) * made[index]["radius"] if made[index]["kind"] == "arc" else 0.0)
        carriers[shortest] = None
    starts = [joints[next((later for later in living if later >= index), living[0])] for index in range(count)]
    return [made.get(index) for index in range(count)], starts


def sampled(pieces, starts, counts):
    points = []
    for piece, start, count in zip(pieces, starts, counts):
        if piece is None:
            points.extend([start] * count)
            continue
        points.extend(at(piece, step / count) for step in range(count))
    return numpy.array(points)


def counts_for(layers):
    counts = []
    for index in range(len(layers[0][0])):
        most = 1
        for pieces, _ in layers:
            piece = pieces[index]
            if piece is not None and piece["kind"] == "arc":
                most = max(most, segments_for(piece["radius"], piece["sweep"]))
        counts.append(most)
    return counts


def polygon(loop):
    pieces, starts = offset_loop(loop, 0.0)
    return sampled(pieces, starts, counts_for([(pieces, starts)]))
