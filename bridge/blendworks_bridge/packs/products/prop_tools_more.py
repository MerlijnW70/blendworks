"""Screwdriver and wrench plans: a blade with an ISO tip driven into a turned handle, and a spanner forged in one piece."""

import math

from mathutils import Matrix, Vector

from .prop_build import Joint, Part, Plan
from .prop_joinery import along
from .prop_shapes import board, densified, fillet, lofted, polar_section, rounded_rect, turned, turned_ring
from .prop_standards import PHILLIPS_SHAFTS, SLOTTED_TIPS

HANDLE_SEGMENTS = 72
BLADE_SEGMENTS = 96
FLUTES = 6
FLUTE_DEPTH = 0.09
FERRULE_WALL = 0.0009
CLEARANCE = 0.0002
TANG = 0.6
TIP_RINGS = 12
ARC_STEP = math.radians(7.5)


def flute(data, low, high, count, depth):
    """Presses count rounded flutes into a turned handle between heights low and high, fading out at both ends."""
    for index, co in enumerate(data.verts):
        radius = math.hypot(co.x, co.y)
        if radius < 1e-9 or not low <= co.z <= high:
            continue
        fade = min(1.0, (co.z - low) / 0.006, (high - co.z) / 0.006)
        groove = ((1.0 - math.cos(count * math.atan2(co.y, co.x))) / 2.0) ** 2
        scale = 1.0 - depth * groove * fade
        data.verts[index] = Vector((co.x * scale, co.y * scale, co.z))
    return data


def handle_profile(kind, length, radius, nose):
    if kind == "fluted":
        points = [(0.0, 0.0), (radius * 0.72, 0.0), (radius * 0.97, 0.013), (radius, length * 0.3), (radius * 0.97, length * 0.72),
                  (nose * 1.25, length * 0.92), (nose, length), (0.0, length)]
        radii = [0.0, 0.004, 0.006, 0.05, 0.02, 0.006, 0.0008, 0.0]
    else:
        neck = length * 0.86
        points = [(0.0, 0.0), (radius * 0.8, 0.0), (radius, 0.02), (radius * 1.02, length * 0.45), (radius * 0.9, length * 0.78),
                  (nose + 0.0013, neck - 0.003), (nose, neck), (nose, length), (0.0, length)]
        radii = [0.0, 0.005, 0.01, 0.06, 0.02, 0.002, 0.0006, 0.0006, 0.0]
    return fillet(points, radii, closed=False)


def resampled(loop, count):
    """count points spaced evenly by arc length round a closed 2D loop, from its first point."""
    closed = list(loop) + [loop[0]]
    lengths = [math.dist(a, b) for a, b in zip(closed, closed[1:])]
    total, out, walked, index = sum(lengths), [], 0.0, 0
    for k in range(count):
        target = total * k / count
        while walked + lengths[index] < target:
            walked += lengths[index]
            index += 1
        t = (target - walked) / lengths[index] if lengths[index] > 0.0 else 0.0
        a, b = closed[index], closed[index + 1]
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def blade_end(width, thickness):
    """The flat end of a slotted blade: a rectangle of the tip's width and thickness with corners rounded by most of
    half the thickness, starting on +x like a circle so the two can be blended point by point."""
    corners = rounded_rect(width, thickness, 0.45 * thickness)
    start = next(index for index, point in enumerate(corners) if point[1] > 0.0 and abs(point[0] - width / 2.0) < 1e-9)
    loop = [(width / 2.0, 0.0)] + corners[start:] + corners[:start]
    return resampled(loop, BLADE_SEGMENTS)


def slotted_tip(radius, width, thickness):
    end = blade_end(width, thickness)
    round_end = [(radius * math.cos(math.tau * k / BLADE_SEGMENTS), radius * math.sin(math.tau * k / BLADE_SEGMENTS)) for k in range(BLADE_SEGMENTS)]

    def section(fraction):
        share = fraction * fraction * (3.0 - 2.0 * fraction)
        return lambda z: [Vector((a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share, z)) for a, b in zip(round_end, end)]
    return section, width * 1.6 + 0.008, min(thickness * 0.3, 0.00025)


def phillips_tip(radius):
    def section(fraction):
        envelope = radius * (1.0 - 0.7 * fraction)
        depth = 0.45 * math.sin(math.pi * fraction) ** 2
        return lambda z: polar_section(lambda angle: envelope * (1.0 - depth * ((1.0 + math.cos(4.0 * (angle - math.pi / 4.0))) / 2.0) ** 3), BLADE_SEGMENTS, z)
    return section, radius * 2.4, 0.0002


def blade(start, tip_z, tip):
    """A blade from its tang at start to its tip at tip_z: a round shaft that turns into the tip's section, its end eased."""
    section, length, ease = tip
    end = tip_z - ease
    rings = [section(0.0)(start), section(0.0)(end - length)]
    for step in range(1, TIP_RINGS + 1):
        fraction = step / TIP_RINGS
        rings.append(section(fraction)(end - length * (1.0 - fraction)))
    return lofted(rings, start=0.0, end=ease, step=0.01, steps=8)


def screwdriver(variant):
    kind, size, handle_kind = variant.style("tip"), int(variant.style("size")), variant.style("handle")
    length, radius = variant["handle_length"], variant["handle_diameter"] / 2.0
    if kind == "slotted":
        thickness, width = SLOTTED_TIPS[size]
        shaft = max(0.0015, width * 0.47)
        tip = slotted_tip(shaft, width, thickness)
    else:
        shaft = PHILLIPS_SHAFTS[size] / 2.0
        tip = phillips_tip(shaft)
    nose = max(shaft * 1.9, radius * 0.4)
    tip_z = length + variant["blade_length"]
    handle = turned(handle_profile(handle_kind, length, radius, nose), HANDLE_SEGMENTS, step=0.004)
    if handle_kind == "fluted":
        flute(handle, 0.016, length * 0.76, FLUTES, FLUTE_DEPTH)
    grip = along((0.0, 0.0, 0.0), (0.0, 0.0, length), 0.15, 0.8, 0.1)
    parts = [Part("handle", handle, "grip:handled", grip), Part("blade", blade(length * (1.0 - TANG), tip_z, tip), "chrome")]
    joints = [Joint("driven into the handle", "handle", "blade")]
    if handle_kind == "wood":
        neck = length * 0.86
        ring = fillet([(nose, neck + 0.0005), (nose + FERRULE_WALL, neck + 0.0005), (nose + FERRULE_WALL, length + 0.0015), (nose, length + 0.0015)],
                      [0.0, 0.00035, 0.00035, 0.00035])
        parts.append(Part("ferrule", turned_ring(ring, HANDLE_SEGMENTS, step=0.004), "chrome"))
        joints.append(Joint("pressed on", "handle", "ferrule", cut=False))
    widest = radius * 1.02 if handle_kind == "wood" else radius
    tilt = math.atan2(widest - shaft * 0.3, tip_z - length * 0.45)
    total = tip_z
    notes = {"tip": f"{'SL' if kind == 'slotted' else 'PH'}{size}", "shaft_diameter": round(shaft * 2.0, 5), "tilt_degrees": round(math.degrees(tilt), 2)}
    extent = {"x": (total * math.cos(tilt) * 0.98, total * 1.01)}
    return Plan(parts, joints, extent, notes, frame=Matrix.Rotation(math.radians(90.0) + tilt, 4, "Y"))


def arc(centre, radius, start, end, step=ARC_STEP):
    """Points on a circle counter-clockwise from angle start to end, both included."""
    while end <= start:
        end += math.tau
    count = max(2, int(math.ceil((end - start) / step)))
    return [(centre[0] + radius * math.cos(start + (end - start) * k / count), centre[1] + radius * math.sin(start + (end - start) * k / count)) for k in range(count + 1)]


def open_head(centre, radius, opening, heading, entry, leave):
    """An open jaw on a round head: around the head from entry to the jaw, into the slot, round its throat and out again to leave."""
    half = opening / 2.0
    spread = math.asin(min(0.95, half / radius))
    direction = Vector((math.cos(heading), math.sin(heading)))
    side = Vector((-direction.y, direction.x))
    base = Vector(centre)
    points, kinds = [], []
    first = arc(centre, radius, entry, heading - spread)
    points += first
    kinds += ["arc"] * (len(first) - 1) + ["tip"]
    reach = radius * math.cos(spread)
    points.append(tuple(base + direction * reach * 0.5 - side * half))
    kinds.append("flat")
    for step in range(9):
        angle = -math.pi / 2.0 - math.pi * step / 8.0
        point = base + (direction * math.cos(angle) + side * math.sin(angle)) * half
        points.append(tuple(point))
        kinds.append("throat")
    points.append(tuple(base + direction * reach * 0.5 + side * half))
    kinds.append("flat")
    second = arc(centre, radius, heading + spread, leave)
    points += second
    kinds += ["tip"] + ["arc"] * (len(second) - 1)
    return points, kinds


def twelve_point(centre, across, segments_per_point=1):
    """A twelve-point box opening: two hexagons a thirtieth of a turn apart, for a nut across flats."""
    outer, inner = across / math.sqrt(3.0), across / (2.0 * math.cos(math.radians(15.0)))
    points = []
    for k in range(24):
        radius = outer if k % 2 == 0 else inner
        angle = math.radians(15.0 * k)
        points.append((centre[0] + radius * math.cos(angle), centre[1] + radius * math.sin(angle)))
    return fillet(points, [0.03 * across if k % 2 == 0 else 0.045 * across for k in range(24)])


def wrench(variant):
    size, style = variant["size"], variant.style("style")
    length = (11.0 * size + 0.03) * variant["length_factor"]
    thickness = 0.35 * size + 0.002
    edge = min(0.0005, thickness * 0.1, size * 0.04)
    gap = size + CLEARANCE
    open_r = (2.1 * size + 0.006) / 2.0
    second = size + 0.001 if style == "open_end" else size
    far_r = (2.1 * second + 0.006) / 2.0 if style == "open_end" else (1.55 * size + 0.004) / 2.0 + 0.0015
    near, far = (0.0, 0.0), (length - open_r - far_r, 0.0)
    neck_near, neck_far = (0.75 * size + 0.0025) / 2.0, (0.65 * size + 0.0025) / 2.0
    jaw = math.radians(15.0)
    enter_near = math.asin(neck_near / open_r)
    points, kinds = open_head(near, open_r, gap, math.pi + jaw, enter_near, math.tau - enter_near)
    enter_far = math.pi + math.asin(neck_far / far_r)
    leave_far = math.pi - math.asin(neck_far / far_r)
    if style == "open_end":
        tail, tail_kinds = open_head(far, far_r, second + CLEARANCE, -jaw, enter_far, leave_far)
    else:
        tail = arc(far, far_r, enter_far, leave_far)
        tail_kinds = ["arc"] * len(tail)
    kinds = ["neck"] + kinds[1:-1] + ["neck", "neck"] + tail_kinds[1:-1] + ["neck"]
    outline = points + tail
    radii = {"neck": 0.012, "tip": 0.0012, "arc": 0.0, "flat": 0.0, "throat": 0.0}
    shaped = fillet(outline, [radii[kind] for kind in kinds])
    shaped = densified(shaped + [shaped[0]], 0.006)[:-1]
    holes = [] if style == "open_end" else [list(reversed(twelve_point(far, gap)))]
    body = board(shaped, thickness, edge, holes)
    grip = along((far[0] * 0.15, 0.0, 0.0), (far[0], 0.0, 0.0), 0.2, 0.8, 0.12)
    parts = [Part("wrench", body, "chrome:handled", grip)]
    notes = {"size_mm": round(size * 1000.0, 2), "second_size_mm": round(second * 1000.0, 2), "length": round(length, 4), "head_thickness": round(thickness, 5),
             "jaw_angle_degrees": 15.0, "forged": "one piece", "jaw_centre": list(near), "jaw_heading_degrees": 195.0, "jaw_reach": round(open_r * math.cos(math.asin(min(0.95, gap / 2.0 / open_r))), 6),
             "far_centre": list(far), "mid_thickness": round(thickness / 2.0, 6)}
    return Plan(parts, [], {"x": (length * 0.99, length * 1.01), "z": (thickness * 0.99, thickness * 1.01)}, notes)
