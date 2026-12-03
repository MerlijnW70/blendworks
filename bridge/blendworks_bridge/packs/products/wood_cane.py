import math

import numpy
from mathutils import Vector

from ...core.meshdata import MeshData
from .prop_shapes import aligned, closed_tube, turned
from .wood_grain import transported_frames

PITCH_STRANDS = {0.0127: 0.002, 0.0159: 0.0025, 0.0191: 0.003}
PITCH_SOURCE = "strand cane 2.0 mm for holes 1/2 in apart, 2.5 mm for 5/8 in, 3.0 mm for 3/4 in (Lee Valley strand cane kits; second-hand)"
SEVEN_STEP_SOURCE = ("seven-step hand caning: front to back, side to side on top, front to back again, side to side woven through the pairs, two diagonals "
                     "woven over one pair and under the other, and a binder over the holes; the diagonals cut the corners of the squares into octagons "
                     "(Fine Woodworking, weaving a cane seat; Minnesota State caning guide; the step list recalled)")
CANE_THICKNESS = 0.0011
HOLE_SHARE = 2.0
STEP = 0.0016
PAIR_GAP = 1.15
BINDER_SHARE = 2.4
DIVE = 0.6


def holes_on(loop, pitch):
    points = numpy.asarray(loop, dtype=float)
    closed = numpy.vstack([points, points[:1]])
    lengths = numpy.linalg.norm(closed[1:] - closed[:-1], axis=1)
    total = float(lengths.sum())
    count = max(8, int(round(total / pitch)))
    out, cumulative = [], numpy.concatenate([[0.0], numpy.cumsum(lengths)])
    for k in range(count):
        target = total * k / count
        index = int(numpy.searchsorted(cumulative, target, side="right") - 1)
        index = min(index, len(points) - 1)
        t = (target - cumulative[index]) / max(lengths[index], 1e-12)
        out.append(closed[index] + (closed[index + 1] - closed[index]) * t)
    return numpy.asarray(out)


def chord(loop, origin, direction):
    points = numpy.asarray(loop, dtype=float)[:, :2]
    hits = []
    for a, b in zip(points, numpy.roll(points, -1, axis=0)):
        edge = b - a
        matrix = numpy.array([[direction[0], -edge[0]], [direction[1], -edge[1]]])
        if abs(numpy.linalg.det(matrix)) < 1e-12:
            continue
        t, s = numpy.linalg.solve(matrix, a - origin)
        if 0.0 <= s <= 1.0:
            hits.append(t)
    return (min(hits), max(hits)) if len(hits) >= 2 else None


def nearest_hole(holes, point):
    return holes[int(numpy.argmin(numpy.linalg.norm(holes[:, :2] - point[None, :2], axis=1)))]


def bump(distance, width):
    return numpy.where(numpy.abs(distance) < width, 0.5 * (1.0 + numpy.cos(math.pi * distance / width)), 0.0)


def lines(loop, angle, spacing, shift):
    direction = numpy.array([math.cos(angle), math.sin(angle)])
    normal = numpy.array([-direction[1], direction[0]])
    centre = numpy.asarray(loop, dtype=float)[:, :2].mean(axis=0)
    reach = float(numpy.max(numpy.abs((numpy.asarray(loop)[:, :2] - centre) @ normal)))
    count = int(reach / spacing)
    out = []
    for k in range(-count, count + 1):
        offset = k * spacing + shift
        found = chord(loop, centre + normal * offset, direction)
        if found is not None and found[1] - found[0] > spacing:
            out.append((centre + normal * offset, direction, found, offset))
    return out


class Layout:
    def __init__(self, loop, holes, pitch, width, top, sag, centre_radius):
        self.loop, self.holes, self.pitch, self.width, self.top = loop, holes, pitch, width, top
        self.sag, self.radius = sag, centre_radius
        self.centre = numpy.asarray(loop, dtype=float)[:, :2].mean(axis=0)
        self.vertical = [-offset for offset in self.offsets(math.pi / 2.0)]
        self.horizontal = self.offsets(0.0)

    def offsets(self, angle):
        return [offset for _, _, _, offset in lines(self.loop, angle, self.pitch, 0.0)]

    def sag_at(self, xy):
        r = numpy.linalg.norm(xy - self.centre[None, :], axis=1) / max(self.radius, 1e-6)
        return self.sag * numpy.clip(1.0 - r * r, 0.0, 1.0)

    def crossing(self, xy, offsets, axis, shift):
        if not offsets:
            return numpy.zeros(len(xy))
        coordinate = (xy - self.centre[None, :])[:, axis]
        nearest = numpy.min(numpy.abs(coordinate[:, None] - (numpy.asarray(offsets)[None, :] + shift)), axis=1)
        return bump(nearest, self.width * 1.4)


def strand_path(layout, start, direction, span, level):
    inset = layout.pitch * 0.7
    a, b = start + direction * (span[0] + inset), start + direction * (span[1] - inset)
    hole_a, hole_b = nearest_hole(layout.holes, a)[:2], nearest_hole(layout.holes, b)[:2]
    length = float(numpy.linalg.norm(b - a))
    count = max(3, int(length / STEP))
    run = [a + (b - a) * t for t in numpy.linspace(0.0, 1.0, count)]
    xy = numpy.array([hole_a] + run + [hole_b])
    z = layout.top + level(xy) - layout.sag_at(xy)
    z[0] = z[-1] = layout.top + CANE_THICKNESS * 0.5
    ends = layout.top - CANE_THICKNESS * DIVE * 8.0
    middle = [numpy.array([x, y, h]) for (x, y), h in zip(xy, z)]
    return [numpy.array([hole_a[0], hole_a[1], ends])] + middle + [numpy.array([hole_b[0], hole_b[1], ends])]


def seven_step(layout):
    t, w = CANE_THICKNESS, layout.width
    gap = w * PAIR_GAP
    first_v = lambda xy: layout.crossing(xy, layout.vertical, 0, 0.0)
    second_v = lambda xy: layout.crossing(xy, layout.vertical, 0, -gap)
    pair_v = lambda xy: layout.crossing(xy, layout.vertical, 0, -gap / 2.0)
    pair_h = lambda xy: layout.crossing(xy, layout.horizontal, 1, gap / 2.0)
    flat = lambda level: (lambda xy: numpy.full(len(xy), level))
    passes = {
        "pass1": (math.pi / 2.0, layout.pitch, 0.0, flat(t * 0.5)),
        "pass2": (0.0, layout.pitch, 0.0, flat(t * 1.5)),
        "pass3": (math.pi / 2.0, layout.pitch, gap, flat(t * 2.5)),
        "pass4": (0.0, layout.pitch, gap, lambda xy: t * 1.5 + t * 1.5 * (second_v(xy) - first_v(xy))),
        "pass5": (math.pi / 4.0, layout.pitch / math.sqrt(2.0), gap / math.sqrt(2.0), lambda xy: t * 1.5 + t * 2.0 * (pair_v(xy) - pair_h(xy))),
        "pass6": (-math.pi / 4.0, layout.pitch / math.sqrt(2.0), 0.0, lambda xy: t * 1.5 + t * 2.0 * (pair_h(xy) - pair_v(xy))),
    }
    out = {}
    for name, (angle, spacing, shift, level) in passes.items():
        out[name] = [strand_path(layout, start, direction, span, level) for start, direction, span, _ in lines(layout.loop, angle, spacing, shift)]
    return out


def binder_path(layout):
    holes = layout.holes
    loop = [numpy.array([p[0], p[1], layout.top + CANE_THICKNESS * 0.5]) for p in holes]
    return loop + [loop[0]]


def ribbon(path, width, thickness, closed=False):
    points = [numpy.asarray(p, dtype=float) for p in path]
    frames = transported_frames(points, (0.0, 0.0, 1.0))
    frames.append(frames[-1])
    rings = []
    for point, (_, side, normal) in zip(points, frames):
        rings.append([Vector(point + side * u + normal * v) for u, v in ((width / 2, thickness / 2), (-width / 2, thickness / 2), (-width / 2, -thickness / 2), (width / 2, -thickness / 2))])
    return closed_tube(rings[:-1] if closed else rings)


def strand_mesh(paths, width, thickness):
    data = MeshData()
    for path in paths:
        data.append(ribbon(path, width, thickness))
    return data


def hole_cutters(holes, top, depth, radius):
    data = MeshData()
    for hole in holes:
        data.append(aligned(turned([(0.0, 0.0), (radius, 0.0), (radius, depth), (0.0, depth)], 10), Vector((hole[0], hole[1], top - depth + 0.001)), Vector((hole[0], hole[1], top + 0.002))))
    return data
