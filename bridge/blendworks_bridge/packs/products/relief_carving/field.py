import math

import numpy

from ....core.errors import bad_args

CHORD_ERROR = 0.00005
LEAST_SEGMENTS = 24


class Field:
    def __init__(self, spec):
        self.shape = spec["shape"]
        if self.shape == "rect":
            if "corners" not in spec:
                raise bad_args("a rect field needs corners: two opposite corners [x, y] in metres")
            (x0, y0), (x1, y1) = spec["corners"]
            self.low = numpy.array([min(x0, x1), min(y0, y1)])
            self.high = numpy.array([max(x0, x1), max(y0, y1)])
            if numpy.any(self.high - self.low <= 0.0):
                raise bad_args("the field's corners span no area")
            self.centre = (self.low + self.high) / 2.0
        else:
            if "centre" not in spec or "radius" not in spec:
                raise bad_args("a circle field needs centre [x, y] and radius in metres")
            self.centre = numpy.asarray(spec["centre"], dtype=float)
            self.radius = float(spec["radius"])
            self.segments = max(LEAST_SEGMENTS, int(math.ceil(math.pi / math.acos(max(-1.0, 1.0 - CHORD_ERROR / self.radius)))))

    def shrunk(self, inset):
        if self.shape == "rect":
            return Field({"shape": "rect", "corners": [list(self.low + inset), list(self.high - inset)]})
        return Field({"shape": "circle", "centre": list(self.centre), "radius": self.radius - inset})

    def size(self):
        return self.high - self.low if self.shape == "rect" else numpy.array([2.0 * self.radius] * 2)

    def outline(self, grow=0.0):
        if self.shape == "rect":
            low, high = self.low - grow, self.high + grow
            return numpy.array([[low[0], low[1]], [high[0], low[1]], [high[0], high[1]], [low[0], high[1]]])
        angles = numpy.linspace(0.0, math.tau, self.segments, endpoint=False)
        return self.centre + (self.radius + grow) * numpy.column_stack([numpy.cos(angles), numpy.sin(angles)])

    def boundary_samples(self, spacing, inset=0.0):
        ring = self.outline(-inset)
        points = []
        for a, b in zip(ring, numpy.roll(ring, -1, axis=0)):
            steps = max(1, int(math.ceil(numpy.linalg.norm(b - a) / spacing)))
            points.extend(a + (b - a) * t for t in numpy.arange(steps) / steps)
        return numpy.array(points)

    def inner_samples(self, count):
        low, high = (self.low, self.high) if self.shape == "rect" else (self.centre - self.radius, self.centre + self.radius)
        xs, ys = numpy.meshgrid(numpy.linspace(low[0], high[0], count + 2)[1:-1], numpy.linspace(low[1], high[1], count + 2)[1:-1])
        points = numpy.column_stack([xs.ravel(), ys.ravel()])
        return points[self.outside(points) < -1e-9]

    def outside(self, points, inset=0.0):
        points = numpy.atleast_2d(points)
        if self.shape == "circle":
            return numpy.linalg.norm(points - self.centre, axis=1) - (self.radius - inset)
        low, high = self.low + inset, self.high - inset
        beyond = numpy.maximum(numpy.maximum(low - points, points - high), 0.0)
        inside = -numpy.minimum(points - low, high - points).min(axis=1)
        return numpy.where(beyond.max(axis=1) > 0.0, numpy.linalg.norm(beyond, axis=1), inside)

    def area(self):
        return float(numpy.prod(self.high - self.low)) if self.shape == "rect" else math.pi * self.radius ** 2

    def bounds(self, grow=0.0):
        if self.shape == "rect":
            return self.low - grow, self.high + grow
        return self.centre - self.radius - grow, self.centre + self.radius + grow

    def inner_size(self, inset):
        return self.size() - 2.0 * inset
