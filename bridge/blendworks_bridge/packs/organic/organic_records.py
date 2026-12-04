from dataclasses import dataclass

import numpy

OP_RECORD = 12
SHAPE_RECORD = 16
LOCK_RECORD = 7
BEHIND_STEPS = 2.0
REPORT_RECORD = 6
NEIGHBOUR_RECORD = 2
ADD, CUT, DISPLACE, SMOOTH = 1.0, 2.0, 3.0, 4.0
ROUND_CONE, ELLIPSOID = 1.0, 2.0
REPORT_FIELDS = ("voxels_added", "voxels_removed", "voxels_locked", "growth", "cut", "voxels_changed")


@dataclass
class Grid:
    origin: tuple
    step: float
    size: tuple

    @property
    def count(self):
        return int(self.size[0] * self.size[1] * self.size[2])

    @property
    def shape(self):
        return (int(self.size[2]), int(self.size[1]), int(self.size[0]))

    def spec(self):
        return numpy.array([*self.origin, self.step, *self.size], dtype=numpy.float64)

    def axes(self):
        return [self.origin[axis] + self.step * numpy.arange(self.size[axis]) for axis in range(3)]

    def points(self, span=None):
        span = span or [(0, size) for size in self.size]
        xs, ys, zs = [self.origin[axis] + self.step * numpy.arange(span[axis][0], span[axis][1]) for axis in range(3)]
        z, y, x = numpy.meshgrid(zs, ys, xs, indexing="ij")
        return numpy.stack([x, y, z], axis=-1)

    def span(self, low, high):
        span = []
        for axis in range(3):
            first = max(0.0, numpy.ceil((low[axis] - self.origin[axis]) / self.step))
            last = min(self.size[axis] - 1.0, numpy.floor((high[axis] - self.origin[axis]) / self.step))
            if not first <= last:
                return None
            span.append((int(first), int(last) + 1))
        return span


@dataclass
class Work:
    ops: numpy.ndarray
    shapes: numpy.ndarray
    locks: numpy.ndarray
    limits: numpy.ndarray
    room: numpy.ndarray = None
    nearest: numpy.ndarray = None
    neighbours: int = 0

    @property
    def width(self):
        return REPORT_RECORD + NEIGHBOUR_RECORD * self.neighbours

    def room_rows(self):
        if self.room is None:
            return numpy.zeros(0), numpy.zeros(0)
        return self.room, self.nearest


def op_row(mode, blend, first=0, count=0, centre=(0.0, 0.0, 0.0), radius=0.0, amount=0.0, rounds=0):
    return [mode, blend, first, count, *centre, radius, amount, rounds, 0.0, 0.0]


def cone_row(a, b, ra, rb):
    return [ROUND_CONE, *a, *b, ra, rb, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]


def ellipsoid_row(centre, first_axis, second_axis, radii):
    return [ELLIPSOID, *centre, 0.0, 0.0, 0.0, radii[0], radii[1], *first_axis, *second_axis, radii[2]]
