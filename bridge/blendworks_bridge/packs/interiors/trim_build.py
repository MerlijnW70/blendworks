"""Skirting boards and cornices: a profile run along a room's inner wall faces with mitred corners, broken at doorways."""

import math

from . import room_plan

COVE_STEPS = 6


def skirting_profile(height, thickness):
    """(depth into the room, height) of a skirting board with a rounded top edge."""
    round_off = min(0.012, thickness * 0.6)
    arc = [(thickness - round_off + round_off * math.cos(math.pi / 2.0 * k / 4), height - round_off + round_off * math.sin(math.pi / 2.0 * k / 4))
           for k in range(5)]
    return [(0.0, 0.0), (thickness, 0.0)] + arc + [(0.0, height)]


def cornice_profile(size):
    """(depth into the room, height below the ceiling) of a cove cornice, a quarter circle between wall and ceiling."""
    cove = [(size * (1.0 - math.cos(math.pi / 2.0 * k / COVE_STEPS)), -size * (1.0 - math.sin(math.pi / 2.0 * k / COVE_STEPS)))
            for k in range(COVE_STEPS + 1)]
    return [(0.0, 0.0), (0.0, -size)] + cove[1:-1] + [(size, 0.0)]


def perimeter(points):
    lengths = [math.dist(a, b) for a, b in room_plan.wall_segments(points)]
    return lengths, sum(lengths)


def point_at(points, lengths, s):
    for index, length in enumerate(lengths):
        if s <= length + 1e-9:
            a, b = points[index], points[(index + 1) % len(points)]
            share = s / length if length > 0 else 0.0
            return (a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share), index
        s -= length
    return points[0], 0


def gaps_of(points, openings, widen):
    """Stretches of the perimeter, (start, end), where doorways interrupt the skirting."""
    lengths, total = perimeter(points)
    found = []
    start = 0.0
    for index, (a, b) in enumerate(room_plan.wall_segments(points)):
        (ux, uy), length = room_plan.direction(a, b)
        for opening in openings:
            ox, oy = opening["centre"]
            along = (ox - a[0]) * ux + (oy - a[1]) * uy
            across = abs(-(ox - a[0]) * uy + (oy - a[1]) * ux)
            if across <= opening["thickness"] / 2.0 + 0.05 and -1e-6 <= along <= length + 1e-6:
                half = opening["width"] / 2.0 + widen.get(opening["kind"], 0.0)
                found.append((start + along - half, start + along + half))
        start += length
    return sorted(found), total


def runs(points, openings, widen):
    """Polylines along the outline between doorways; one closed loop when nothing interrupts it."""
    gaps, total = gaps_of(points, openings, widen)
    if not gaps:
        return [{"points": list(points), "closed": True}]
    lengths, _ = perimeter(points)
    corners = [sum(lengths[:index]) for index in range(len(points))]
    result = []
    for index, (_, end) in enumerate(gaps):
        following = gaps[(index + 1) % len(gaps)][0] + (total if index == len(gaps) - 1 else 0.0)
        if following - end <= 1e-4:
            continue
        stations = [end] + [c + k * total for k in (0, 1) for c in corners if end < c + k * total < following] + [following]
        path = [point_at(points, lengths, s % total)[0] for s in stations]
        result.append({"points": path, "closed": False})
    return result


def sweep(builder, run, profile, base, material):
    """Rings of the profile at each path point, offset into the room with mitred corners, joined by quads."""
    path = run["points"]
    closed = run["closed"]
    count = len(path)
    rings = []
    for index, point in enumerate(path):
        ring = []
        for depth, height in profile:
            if closed or 0 < index < count - 1:
                previous, following = path[index - 1], path[(index + 1) % count]
                found = room_plan.offset_corner(previous, point, following, depth, depth)[-1]
            else:
                a, b = (path[0], path[1]) if index == 0 else (path[-2], path[-1])
                nx, ny = room_plan.inward(a, b)
                found = (point[0] + nx * depth, point[1] + ny * depth)
            ring.append((found[0], found[1], base + height))
        rings.append(ring)
    sides = len(profile)
    steps = count if closed else count - 1
    for index in range(steps):
        r0, r1 = rings[index], rings[(index + 1) % count]
        for k in range(sides):
            j = (k + 1) % sides
            builder.face([r0[k], r0[j], r1[j], r1[k]], material)
    if not closed:
        builder.face(rings[0][::-1], material)
        builder.face(rings[-1], material)
    return sum(math.dist(path[i], path[(i + 1) % count]) for i in range(steps))
