import math

import numpy
from mathutils import Vector

SIDES = ("outer", "inner", "nearest")
PROBES = 8
PROBE_REACH = 1.5
PROBE_SPAN = 2.0
LEAST_PLATE_PROBES = 3
TIE_SHARE = 0.002
SHEET_LOW = 0.5
SHEET_HIGH = 2.0
THIN_SHARE = 0.5
NUDGE = 1e-7
MOST_HITS = 256


def tangents(normal):
    helper = numpy.array([1.0, 0.0, 0.0]) if abs(normal[0]) < 0.9 else numpy.array([0.0, 1.0, 0.0])
    first = numpy.cross(normal, helper)
    first = first / numpy.linalg.norm(first)
    return first, numpy.cross(normal, first)


class Face:
    def __init__(self, location, normal, label, sheet=None):
        self.location = numpy.asarray(location, dtype=float)
        self.normal = numpy.asarray(normal, dtype=float)
        self.label = label
        self.sheet = sheet


class Sides:
    def __init__(self, tree, reach):
        self.tree = tree
        self.reach = float(reach)

    def nearest(self, point):
        found = self.tree.find_nearest(Vector(point))
        if found[0] is None:
            return None
        return Face(found[0], found[1], "nearest")

    def hits(self, origin, direction, length):
        found, travelled = [], 0.0
        origin, direction = numpy.asarray(origin, dtype=float), numpy.asarray(direction, dtype=float)
        while travelled < length and len(found) < MOST_HITS:
            location, normal, _, distance = self.tree.ray_cast(Vector(origin + direction * travelled), Vector(direction), length - travelled)
            if location is None:
                break
            travelled += distance + NUDGE
            found.append((travelled - NUDGE, numpy.array(location), numpy.array(normal)))
        return found

    def opposite(self, face):
        for _, location, normal in self.hits(face.location - face.normal * NUDGE, -face.normal, self.reach):
            if normal @ face.normal < 0.0:
                return Face(location, normal, "opposite")
        return None

    def interval(self, probe, normal, thickness):
        found = self.hits(probe - PROBE_SPAN * thickness * normal, normal, 2.0 * PROBE_SPAN * thickness)
        best = None
        for (enter, a, entry), (leave, b, exit_) in zip(found, found[1:]):
            if entry @ normal >= 0.0 or exit_ @ normal <= 0.0:
                continue
            middle = (a + b) / 2.0
            gap = float(numpy.linalg.norm(middle - probe))
            if best is None or gap < best[0]:
                best = (gap, middle, leave - enter)
        return best

    def joined(self, start, end):
        gap = end - start
        length = float(numpy.linalg.norm(gap))
        if length == 0.0:
            return True
        return self.tree.ray_cast(Vector(start), Vector(gap / length), length)[0] is None

    def bend(self, middle, normal, thickness):
        first, second = tangents(normal)
        offsets = []
        for k in range(PROBES):
            angle = 2.0 * math.pi * k / PROBES
            probe = middle + PROBE_REACH * thickness * (math.cos(angle) * first + math.sin(angle) * second)
            found = self.interval(probe, normal, thickness)
            if found is not None and SHEET_LOW * thickness <= found[2] <= SHEET_HIGH * thickness and self.joined(middle, found[1]):
                offsets.append(float((found[1] - middle) @ normal))
        if len(offsets) < LEAST_PLATE_PROBES:
            return None
        offset = float(numpy.median(offsets))
        reach = PROBE_REACH * thickness
        if abs(offset) > 0.0 and thickness > THIN_SHARE * reach * reach / (2.0 * abs(offset)):
            return None
        return offset

    def along(self, point, side, direction):
        direction = numpy.asarray(direction, dtype=float) / numpy.linalg.norm(direction)
        point = numpy.asarray(point, dtype=float)
        best = None
        for travelled, location, normal in self.hits(point - direction * self.reach, direction, 2.0 * self.reach):
            facing = normal @ direction
            if (side == "outer" and facing >= 0.0) or (side == "inner" and facing <= 0.0):
                continue
            gap = abs(travelled - self.reach)
            if best is None or gap < best[0]:
                best = (gap, Face(location, normal, side))
        return best[1] if best is not None else None

    def anchor(self, point, side, direction=None):
        if direction is not None:
            found = self.along(point, side, direction)
            if found is not None:
                return found
            near = self.nearest(point)
            return Face(near.location, near.normal, "missed") if near is not None else None
        near = self.nearest(point)
        if near is None or side == "nearest":
            return near
        far = self.opposite(near)
        if far is None:
            return Face(near.location, near.normal, "single")
        thickness = float(numpy.linalg.norm(far.location - near.location))
        offset = self.bend((near.location + far.location) / 2.0, near.normal, thickness)
        if offset is None:
            return Face(near.location, near.normal, "single")
        if abs(offset) <= TIE_SHARE * thickness:
            return Face(near.location, near.normal, "flat")
        outer, inner = (near, far) if offset < 0.0 else (far, near)
        chosen = outer if side == "outer" else inner
        return Face(chosen.location, chosen.normal, side, thickness)

    def follow(self, point, side, reference, direction=None, sheet=None):
        if direction is not None:
            found = self.along(point, side, direction)
            return found if found is not None else self.nearest(point)
        near = self.nearest(point)
        if near is None or side == "nearest" or sheet is None:
            return near
        far = self.opposite(near)
        if far is None or float(numpy.linalg.norm(far.location - near.location)) > SHEET_HIGH * sheet or near.normal @ reference >= far.normal @ reference:
            return near
        return far
