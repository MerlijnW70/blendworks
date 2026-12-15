import itertools
import math

import numpy
from mathutils import Matrix, Vector

from ..wood_holes import holes_of
from ..wood_joinery_records import entries_of, parsed

JOINT_CLEARANCE = 0.002
TOUCH = 1e-6
BORE_SIDES = 16


class Volume:
    def __init__(self, origin, axes, ranges, radius):
        self.origin = numpy.asarray(origin, dtype=float).reshape(3)
        self.axes = numpy.asarray(axes, dtype=float).reshape(-1, 3)
        self.ranges = numpy.asarray(ranges, dtype=float).reshape(-1, 2)
        self.radius = float(radius)
        if len(self.axes) == 1 and not numpy.any(self.axes[0] * (self.ranges[0, 1] - self.ranges[0, 0])):
            self.origin, self.axes, self.ranges = self.origin + self.axes[0] * self.ranges[0, 0], self.axes[:0], self.ranges[:0]

    def solid(self):
        if len(self.axes) == 3:
            corners = [self.origin + sum(axis * span[pick] for axis, span, pick in zip(self.axes, self.ranges, picks)) for picks in itertools.product((0, 1), repeat=3)]
            edges = [(a, b) for a, b in itertools.combinations(range(8), 2) if bin(a ^ b).count("1") == 1]
            return numpy.array(corners), edges
        start, end = self.origin + self.axes[0] * self.ranges[0, 0], self.origin + self.axes[0] * self.ranges[0, 1]
        along = (end - start) / numpy.linalg.norm(end - start)
        side = numpy.cross(along, [1.0, 0.0, 0.0] if abs(along[0]) < 0.9 else [0.0, 1.0, 0.0])
        side /= numpy.linalg.norm(side)
        other = numpy.cross(along, side)
        reach = self.radius / math.cos(math.pi / BORE_SIDES)
        turns = numpy.linspace(0.0, math.tau, BORE_SIDES, endpoint=False)
        ring = reach * (numpy.cos(turns)[:, None] * side + numpy.sin(turns)[:, None] * other)
        corners = numpy.concatenate([start + ring, end + ring])
        edges = [(k, (k + 1) % BORE_SIDES) for k in range(BORE_SIDES)] + [(BORE_SIDES + k, BORE_SIDES + (k + 1) % BORE_SIDES) for k in range(BORE_SIDES)]
        return corners, edges + [(k, BORE_SIDES + k) for k in range(BORE_SIDES)]


class Region:
    def __init__(self, origin, axes, outline, low, high):
        self.origin = numpy.asarray(origin, dtype=float)
        self.axes = numpy.asarray(axes, dtype=float)
        self.outline = hull(outline)
        self.low, self.high = float(low), float(high)

    def local(self, points):
        return (numpy.asarray(points, dtype=float).reshape(-1, 3) - self.origin) @ self.axes.T

    def footprint(self, volume):
        corners, edges = volume.solid()
        local = self.local(corners)
        heights = local[:, 2]
        kept = [local[(heights >= self.low) & (heights <= self.high), :2]]
        for a, b in edges:
            for level in (self.low, self.high):
                if (heights[a] - level) * (heights[b] - level) < 0.0:
                    share = (level - heights[a]) / (heights[b] - heights[a])
                    kept.append((local[a, :2] + (local[b, :2] - local[a, :2]) * share)[None, :])
        points = numpy.concatenate(kept)
        return hull(points) if len(points) else None

    def gap(self, volume):
        if len(volume.axes) == 0:
            local = self.local(volume.origin)[0]
            flat = outside(self.outline, local[:2])
            height = max(local[2] - self.high, self.low - local[2], 0.0)
            return math.hypot(flat, height) - volume.radius
        shape = self.footprint(volume)
        return math.inf if shape is None else polygon_gap(self.outline, shape)


def hull(points):
    ordered = sorted({(float(x), float(y)) for x, y in numpy.asarray(points, dtype=float)[:, :2]})
    if len(ordered) < 3:
        return numpy.array(ordered)

    def half(sequence):
        chain = []
        for point in sequence:
            while len(chain) >= 2 and turn(chain[-2], chain[-1], point) <= 0.0:
                chain.pop()
            chain.append(point)
        return chain[:-1]

    return numpy.array(half(ordered) + half(list(reversed(ordered))))


def turn(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def sides(polygon):
    return polygon, numpy.roll(polygon, -1, axis=0)


def contains(polygon, point):
    if len(polygon) < 3:
        return False
    starts, ends = sides(polygon)
    return bool(numpy.all((ends[:, 0] - starts[:, 0]) * (point[1] - starts[:, 1]) - (ends[:, 1] - starts[:, 1]) * (point[0] - starts[:, 0]) >= 0.0))


def segment_gap(point, polygon):
    starts, ends = sides(polygon)
    spans = ends - starts
    lengths = numpy.einsum("ij,ij->i", spans, spans)
    shares = numpy.clip(numpy.einsum("ij,ij->i", point - starts, spans) / numpy.where(lengths > 0.0, lengths, 1.0), 0.0, 1.0)
    return float(numpy.linalg.norm(starts + spans * shares[:, None] - point, axis=1).min())


def outside(polygon, point):
    return 0.0 if contains(polygon, point) else segment_gap(point, polygon)


def crossing(a, b, c, d):
    return turn(a, b, c) * turn(a, b, d) < 0.0 and turn(c, d, a) * turn(c, d, b) < 0.0


def polygon_gap(first, second):
    if any(contains(first, point) for point in second) or any(contains(second, point) for point in first):
        return 0.0
    if any(crossing(a, b, c, d) for a, b in zip(*sides(first)) for c, d in zip(*sides(second))):
        return 0.0
    return min(min(segment_gap(point, second) for point in first), min(segment_gap(point, first) for point in second))


def recorded(inverse, joint):
    shape = joint.get("volume")
    if shape is None:
        return Volume(inverse @ Vector(joint["mouth"]), [], [], joint["radius"])
    turn_only = inverse.to_3x3()
    return Volume(inverse @ Vector(shape["origin"]), [turn_only @ Vector(axis) for axis in shape["axes"]], shape["ranges"], shape["radius"])


def cut_volumes(obj):
    inverse = Matrix(obj.matrix_world).inverted()
    for entry in entries_of(obj):
        joint = parsed(entry)
        yield f"the {joint['kind']} joint between {joint['host']} and {joint['member']}", recorded(inverse, joint)
    for hole in holes_of(obj):
        if hole["shape"] == "bore":
            start, end = numpy.asarray(hole["start"], dtype=float), numpy.asarray(hole["end"], dtype=float)
            yield f"the hole bored for {hole['by']}", Volume(start, [end - start], [(0.0, 1.0)], hole["radius"])
        else:
            yield f"the cut made for {hole['by']}", Volume(hole["origin"], hole["axes"], hole["ranges"], 0.0)


def too_near(obj, regions):
    for what, volume in cut_volumes(obj):
        for index, region in enumerate(regions):
            width = region.gap(volume)
            if width < JOINT_CLEARANCE - TOUCH:
                return index, what, max(width, 0.0)
    return None
