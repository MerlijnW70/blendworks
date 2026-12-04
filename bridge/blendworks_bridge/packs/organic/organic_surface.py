import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from .organic_side import Sides

LEAST_NORMAL = 1e-12


def trilinear(grid, field, point):
    local = (numpy.asarray(point, dtype=float) - numpy.asarray(grid.origin)) / grid.step
    upper = numpy.array(grid.size, dtype=float) - 1.000001
    local = numpy.clip(local, 0.0, upper)
    base = numpy.floor(local).astype(int)
    t = local - base
    value = 0.0
    for corner in range(8):
        step = numpy.array([corner & 1, corner >> 1 & 1, corner >> 2 & 1])
        weight = numpy.prod(numpy.where(step == 1, t, 1.0 - t))
        x, y, z = base + step
        value += weight * field[z, y, x]
    return float(value)


class Envelope:
    def __init__(self, vertices, triangles):
        self.vertices = numpy.asarray(vertices, dtype=float)
        self.triangles = numpy.asarray(triangles, dtype=numpy.int32)
        self.tree = BVHTree.FromPolygons([Vector(vertex) for vertex in self.vertices], [tuple(int(i) for i in face) for face in self.triangles])
        self.grid = None
        self.field = None
        low, high = self.bounds()
        self.sides = Sides(self.tree, 2.0 * float(numpy.linalg.norm(high - low)) + 1e-6)

    def use_field(self, grid, field):
        self.grid, self.field = grid, field

    def project(self, point):
        found = self.tree.find_nearest(Vector(point))
        if found[0] is None:
            return numpy.asarray(point, dtype=float)
        return numpy.array(found[0])

    def face_normal(self, point):
        found = self.tree.find_nearest(Vector(point))
        return numpy.array(found[1]) if found[1] is not None else numpy.array([0.0, 0.0, 1.0])

    def normal(self, point, face=None):
        face = self.face_normal(point) if face is None else face
        if self.field is None:
            return face
        reach = self.grid.step
        gradient = numpy.array([trilinear(self.grid, self.field, point + reach * axis) - trilinear(self.grid, self.field, point - reach * axis) for axis in numpy.eye(3)])
        size = numpy.linalg.norm(gradient)
        if size < LEAST_NORMAL or gradient @ face <= 0.0:
            return face
        return gradient / size

    def depth(self):
        return float(max(0.0, -self.field.min())) if self.field is not None else 0.0

    def bounds(self):
        return self.vertices.min(axis=0), self.vertices.max(axis=0)


def catmull_rom(points, spacing):
    points = numpy.asarray(points, dtype=float)
    if len(points) < 2:
        return points
    padded = numpy.vstack([2 * points[0] - points[1], points, 2 * points[-1] - points[-2]])
    out = [points[0]]
    for index in range(1, len(padded) - 2):
        p0, p1, p2, p3 = padded[index - 1:index + 3]
        steps = max(1, int(numpy.ceil(numpy.linalg.norm(p2 - p1) / spacing)))
        for k in range(1, steps + 1):
            t = k / steps
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    return numpy.array(out)


def lengths(points):
    steps = numpy.linalg.norm(numpy.diff(points, axis=0), axis=1)
    return numpy.concatenate([[0.0], numpy.cumsum(steps)])


def profile(values, along):
    values = numpy.asarray(values, dtype=float)
    if len(values) == 1:
        return numpy.full(len(along), values[0])
    total = along[-1] if along[-1] > 0 else 1.0
    return numpy.interp(along / total, numpy.linspace(0.0, 1.0, len(values)), values)
