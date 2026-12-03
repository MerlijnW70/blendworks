import math

from mathutils import Vector

from ...core.meshdata import MeshData
from .prop_shapes import aligned, turned

SCREWS = {
    "#6": {"major": 0.0035, "head": 0.0071},
    "#8": {"major": 0.0042, "head": 0.0084},
    "#10": {"major": 0.0048, "head": 0.0098},
    "#12": {"major": 0.0055, "head": 0.0111},
}
SCREW_SOURCE = "wood screw gauges: #6 0.138 in, #8 0.164 in, #10 0.190 in, #12 0.216 in major diameter; flat and round heads about twice that (ASME B18.6.1 tables, recalled; check before relying on them)"
BOLTS = {
    "M5": {"major": 0.005, "head": 0.0135, "nut": 0.008, "nut_height": 0.0047, "washer": 0.01, "washer_height": 0.001},
    "M6": {"major": 0.006, "head": 0.016, "nut": 0.01, "nut_height": 0.0052, "washer": 0.012, "washer_height": 0.0016},
    "M8": {"major": 0.008, "head": 0.02, "nut": 0.013, "nut_height": 0.0068, "washer": 0.016, "washer_height": 0.0016},
}
BOLT_SOURCE = "dome-head bolts after DIN 603, hex nuts ISO 4032 (width across flats), washers ISO 7089 (recalled from the tables; check before relying on them)"
PILOT_SHARE = 0.7
CLEARANCE = 0.0004
COUNTERSINK = 82.0
SLOT_WIDTH_SHARE = 0.18
SLOT_DEPTH_SHARE = 0.35
METALS = {"steel": {"metal": {"metal": "iron", "finish": "satin"}}, "blued": {"metal": {"metal": "iron", "finish": "satin", "wear": 0.2}},
          "brass": {"brass": {}}}


def head_profile(kind, diameter, major):
    radius = diameter / 2.0
    if kind == "countersunk":
        depth = (radius - major / 2.0) / math.tan(math.radians(COUNTERSINK / 2.0))
        return [(0.0, 0.0), (major / 2.0, 0.0), (radius, depth), (radius, depth + 0.0004), (0.0, depth + 0.0004)], depth + 0.0004
    if kind == "hex":
        height = major * 0.65
        return [(0.0, 0.0), (radius, 0.0), (radius, height), (0.0, height)], height
    height = radius * 0.62
    points = [(0.0, 0.0), (radius, 0.0)]
    for step in range(1, 9):
        angle = math.pi / 2.0 * step / 8
        points.append((radius * math.cos(angle), height * math.sin(angle)))
    return points, height


def solid_between(start, end, profile, segments=24):
    return aligned(turned(profile, segments), Vector(start), Vector(end))


def shank(start, axis, length, radius):
    end = Vector(start) + Vector(axis) * length
    return solid_between(start, end, [(0.0, 0.0), (radius, 0.0), (radius, length - radius * 0.6), (radius * 0.4, length), (0.0, length)])


def head(seat, axis, kind, diameter, major):
    profile, height = head_profile(kind, diameter, major)
    if kind == "countersunk":
        start = Vector(seat) + Vector(axis) * (height - 0.0004)
        return solid_between(start, start - Vector(axis) * height, profile), height
    return solid_between(Vector(seat), Vector(seat) - Vector(axis) * height, profile), height


def hex_prism(centre, axis, across, height):
    axis = Vector(axis).normalized()
    side = axis.orthogonal().normalized()
    other = axis.cross(side)
    radius = across / math.sqrt(3.0)
    data = MeshData()
    rings = []
    for level in (0.0, height):
        rings.append([data.vertex(Vector(centre) + axis * level + (side * math.cos(math.tau * k / 6) + other * math.sin(math.tau * k / 6)) * radius) for k in range(6)])
    data.face(list(reversed(rings[0])))
    data.face(rings[1])
    for k in range(6):
        n = (k + 1) % 6
        data.face([rings[0][k], rings[0][n], rings[1][n], rings[1][k]])
    return data


def washer(centre, axis, outer, height):
    end = Vector(centre) + Vector(axis) * height
    return solid_between(centre, end, [(0.0, 0.0), (outer, 0.0), (outer, height), (0.0, height)], 32)
