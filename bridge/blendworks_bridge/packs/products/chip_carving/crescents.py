import math

from .plane2d import counter_clockwise

ARC_STEPS = 16
SOLVE_STEPS = 60
LEAST_SAGITTA = 1e-6


def circle(start, end, bulge):
    chord = math.dist(start, end)
    middle = ((start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0)
    left = (-(end[1] - start[1]) / chord, (end[0] - start[0]) / chord)
    sagitta = math.copysign(max(abs(bulge), LEAST_SAGITTA), bulge) * chord
    radius = (chord * chord / 4.0 + sagitta * sagitta) / (2.0 * abs(sagitta))
    side = math.copysign(1.0, sagitta)
    centre = (middle[0] - left[0] * side * (radius - abs(sagitta)), middle[1] - left[1] * side * (radius - abs(sagitta)))
    first = math.atan2(start[1] - centre[1], start[0] - centre[0])
    sweep = (math.atan2(end[1] - centre[1], end[0] - centre[0]) - first) % math.tau
    return centre, radius, first, sweep - math.tau if side > 0.0 else sweep


def on_circle(centre, radius, angle):
    return (centre[0] + radius * math.cos(angle), centre[1] + radius * math.sin(angle))


def gap_to(point, centre, radius):
    return abs(math.dist(point, centre) - radius)


def foot(point, centre, radius):
    reach = math.dist(point, centre)
    return (centre[0] + (point[0] - centre[0]) * radius / reach, centre[1] + (point[1] - centre[1]) * radius / reach)


def meeting(point, inward, other, reach):
    low, high = 0.0, reach
    for _ in range(SOLVE_STEPS):
        middle = (low + high) / 2.0
        probe = (point[0] + inward[0] * middle, point[1] + inward[1] * middle)
        low, high = (middle, high) if middle < gap_to(probe, *other) else (low, middle)
    return (point[0] + inward[0] * low, point[1] + inward[1] * low), low


def crescent(start, end, outer, inner):
    centre, radius, angle, sweep = circle(start, end, outer)
    other = circle(start, end, inner)[:2]
    chord = math.dist(start, end)
    first = [tuple(start)] + [on_circle(centre, radius, angle + sweep * k / ARC_STEPS) for k in range(1, ARC_STEPS)] + [tuple(end)]
    probe = first[ARC_STEPS // 2]
    outward = ((probe[0] - centre[0]) / radius, (probe[1] - centre[1]) / radius)
    step = (probe[0] + outward[0] * chord * 1e-4, probe[1] + outward[1] * chord * 1e-4)
    sign = 1.0 if gap_to(step, *other) < gap_to(probe, *other) else -1.0
    second, bottom = [tuple(start)], []
    for point in first[1:-1]:
        inward = (sign * (point[0] - centre[0]) / radius, sign * (point[1] - centre[1]) / radius)
        middle, distance = meeting(point, inward, other, chord)
        second.append(foot(middle, *other))
        bottom.append((middle, distance))
    second.append(tuple(end))
    chip = {"arcs": (first, second), "bottom": bottom}
    outline = first + list(reversed(second))[1:-1]
    if counter_clockwise(outline) != outline:
        chip["arcs"] = (second, first)
    return outlined(chip)


def outlined(chip):
    first, second = chip["arcs"]
    chip["outline"] = first + list(reversed(second))[1:-1]
    return chip


def turned(chip, centre, angle):
    c, s = math.cos(angle), math.sin(angle)

    def spin(point):
        x, y = point[0] - centre[0], point[1] - centre[1]
        return (centre[0] + c * x - s * y, centre[1] + s * x + c * y)

    first, second = ([spin(point) for point in line] for line in chip["arcs"])
    return outlined({"arcs": (first, second), "bottom": [(spin(point), distance) for point, distance in chip["bottom"]]})
