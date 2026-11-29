"""Joinery parts shared by the furniture families: legs, rails with tenons, dowels and wear zones."""

import math

import numpy
from mathutils import Vector

from .paths import drop_coinciding, fillet_path
from .prop_shapes import aligned, bar, circle, fillet, rounded_rect, skinned, turned

ROUND_SEGMENTS = 24


def smoothstep(edge0, edge1, values):
    t = numpy.clip((values - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def near_floor(reach=0.03):
    """Wear weight of feet: 1 on the floor, fading out reach above it."""
    return lambda points: smoothstep(reach, 0.0, points[:, 2])


def near_plane(axis, value, reach, above=None):
    """Wear weight near a plane axis = value, optionally only above a height."""
    def weight(points):
        result = smoothstep(reach, 0.0, numpy.abs(points[:, axis] - value))
        if above is not None:
            result = result * smoothstep(above - 0.01, above, points[:, 2])
        return result
    return weight


def along(start, end, low, high, fade):
    """Wear weight of a grip: 1 between fractions low and high of the way from start to end."""
    a, b = numpy.asarray(start, dtype=float), numpy.asarray(end, dtype=float)
    span = b - a
    length = float(numpy.linalg.norm(span))

    def weight(points):
        t = (points - a) @ span / (length * length)
        return smoothstep(low - fade, low, t) * smoothstep(high + fade, high, t)
    return weight


def square_section(width, depth, edge):
    """A square or rectangular section whose long edges are rounded by two and a half edge radii, so its ends can be eased by edge."""
    return rounded_rect(width, depth, 2.5 * edge)


def square_leg(bottom, top, width, taper, edge):
    """A square leg from bottom to top, tapering to taper times its width at the foot, with both ends eased."""
    profile = square_section(width, width, edge)
    return bar([bottom, top], profile, (0.0, 1.0, 0.0), start=edge, end=edge, scale_start=taper, scale_end=1.0)


def tapered_leg(bottom, top, width, taper, edge, outward, block):
    """A square table leg, full size through the block where the rails join, then tapered on its two inner faces only
    down to taper times its width at the foot, both ends eased."""
    corner = Vector(outward).normalized() * (width / 2.0) * math.sqrt(2.0)
    corner.z = 0.0
    rings = []
    for z, size in ((bottom[2] + edge, width * (taper + (1.0 - taper) * edge / max(block - bottom[2], 1e-6))), (block, width), (top[2] - edge, width)):
        centre = Vector((bottom[0], bottom[1], 0.0)) + corner - Vector((corner.x, corner.y, 0.0)).normalized() * (size / 2.0) * math.sqrt(2.0)
        rings.append([Vector((centre.x + x, centre.y + y, z)) for x, y in square_section(size, size, edge)])
    return skinned(rings, edge, edge, Vector((0.0, 0.0, -1.0)), Vector((0.0, 0.0, 1.0)))


def turned_profile(height, radius, shape):
    """A turned leg profile from the floor up to the square pommel: a foot, a long taper, a bead, and a collar
    that runs into the pommel."""
    foot = radius * (0.78 + 0.08 * shape)
    neck = radius * (0.62 + 0.1 * shape)
    bead = radius * 1.02
    collar = radius * 0.8
    return [
        (0.0, 0.0), (foot, 0.0), (foot, 0.02), (neck, height * 0.6), (bead * 0.9, height * 0.7), (bead, height * 0.74), (neck * 1.05, height * 0.8),
        (collar, height * 0.9), (collar * 1.12, height - 0.008), (collar, height - 0.002), (collar, height + 0.01), (0.0, height + 0.01),
    ]


def turned_leg(bottom, top, radius, edge, shape, pommel):
    """A turned leg under a square pommel where the rails are tenoned: the turning and the pommel block it is fused into."""
    turned_height = top[2] - bottom[2] - pommel
    radii = [0.0, edge, edge * 2, 0.02, 0.006, 0.004, 0.006, 0.01, 0.002, 0.002, 0.0, 0.0]
    profile = fillet(turned_profile(turned_height, radius, shape), radii, closed=False)
    turning = aligned(turned(profile, ROUND_SEGMENTS), bottom, top)
    start = Vector(bottom) + Vector((0.0, 0.0, turned_height))
    block = bar([start, Vector(top)], square_section(2.0 * radius, 2.0 * radius, edge), (0.0, 1.0, 0.0), start=edge, end=edge)
    return turning, block


def rail(start, end, thickness, height, edge, up=(0.0, 0.0, 1.0), rounded_ends=0.0):
    """A rectangular rail whose section is thickness across and height along up."""
    profile = square_section(thickness, height, edge)
    return bar([start, end], profile, up, start=rounded_ends, end=rounded_ends)


def rod(start, end, radius, round_start=0.0, round_end=0.0, segments=ROUND_SEGMENTS):
    return bar([start, end], circle(radius, segments), _up_for(start, end), start=round_start, end=round_end)


def dowel(centre, axis, diameter, length):
    """A dowel centred on centre along axis, its ends eased like a bought dowel."""
    direction = Vector(axis).normalized()
    half = direction * (length / 2.0)
    return rod(Vector(centre) - half, Vector(centre) + half, diameter / 2.0, diameter * 0.15, diameter * 0.15, 16)


def _up_for(start, end):
    direction = (Vector(end) - Vector(start)).normalized()
    return (1.0, 0.0, 0.0) if abs(direction.z) > 0.9 else (0.0, 0.0, 1.0)


def into(point, direction, depth):
    """A point depth further along direction: where a tenon ends inside the part it joins."""
    return Vector(point) + Vector(direction).normalized() * depth


def tenon_depth(leg_width, rail_thickness):
    """Tenons reach three quarters into the leg; meeting tenons are notched around each other."""
    return max(0.6 * leg_width, min(0.75 * leg_width, leg_width - 0.004))


def leg_line(bottom, top, z):
    a, b = Vector(bottom), Vector(top)
    t = (z - a.z) / (b.z - a.z)
    return a.lerp(b, t)


def polyline_at(points, z):
    for a, b in zip(points, points[1:]):
        if min(a[2], b[2]) - 1e-9 <= z <= max(a[2], b[2]) + 1e-9 and abs(b[2] - a[2]) > 1e-12:
            return leg_line(a, b, z)
    raise ValueError(f"height {z} is off the polyline")


def raked_post(foot, seat, top, width, edge, taper_top):
    """A rear leg and back post in one piece: straight to the seat, then raked back to the top along a sawn curve, eased at both ends."""
    profile = square_section(width, width, edge)
    points = drop_coinciding(fillet_path([Vector(foot), Vector(seat), Vector(top)], 0.25, 8, False), False)
    return bar(points, profile, (1.0, 0.0, 0.0), start=edge, end=edge * 1.5, scale_start=1.0, scale_end=taper_top, level_start=True)
