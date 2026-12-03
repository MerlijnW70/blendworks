import math

import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

SPACING = 0.002
MOST_STEPS = 48
RAY_STEP = 1e-6
MOST_CROSSINGS = 64
RAYS = (Vector((0.5773, 0.5774, 0.5773)), Vector((-0.6, 0.0, 0.8)), Vector((0.1, -0.995, 0.0)))


def world_triangles(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    matrix = numpy.array(obj.matrix_world)
    local = numpy.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", local)
    points = local.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
    corners = numpy.empty(len(mesh.loop_triangles) * 3, dtype=numpy.int64)
    mesh.loop_triangles.foreach_get("vertices", corners)
    owners = numpy.empty(len(mesh.loop_triangles), dtype=numpy.int64)
    mesh.loop_triangles.foreach_get("polygon_index", owners)
    return points, corners.reshape(-1, 3), owners


def barycentric_grid(steps):
    rows = [(i, j) for i in range(steps + 1) for j in range(steps + 1 - i)]
    grid = numpy.array(rows, dtype=float) / steps
    return numpy.column_stack([1.0 - grid.sum(axis=1), grid[:, 0], grid[:, 1]])


class Samples:
    def __init__(self, points, normals, faces, weights):
        self.points, self.normals, self.faces, self.weights = points, normals, faces, weights

    def where(self, mask):
        return Samples(self.points[mask], self.normals[mask], self.faces[mask], self.weights[mask])


class Surface:
    def __init__(self, obj):
        self.name = obj.name
        points, triangles, owners = world_triangles(obj)
        self.points = points
        self.triangles = triangles
        self.owners = owners
        self.tree = BVHTree.FromPolygons([Vector(point) for point in points], [tuple(int(k) for k in triangle) for triangle in triangles])
        self.low = points.min(axis=0) if len(points) else numpy.zeros(3)
        self.high = points.max(axis=0) if len(points) else numpy.zeros(3)
        self.corners = points[triangles]
        normals = numpy.cross(self.corners[:, 1] - self.corners[:, 0], self.corners[:, 2] - self.corners[:, 0])
        lengths = numpy.linalg.norm(normals, axis=1)
        self.areas = lengths / 2.0
        self.normals = normals / numpy.maximum(lengths, 1e-30)[:, None]
        self.corner_low, self.corner_high = self.corners.min(axis=1), self.corners.max(axis=1)

    def samples_near(self, low, high, margin):
        chosen = numpy.flatnonzero(numpy.all((self.corner_low <= high + margin) & (self.corner_high >= low - margin), axis=1) & (self.areas > 0.0))
        corners = self.corners[chosen]
        longest = numpy.max(numpy.linalg.norm(corners - numpy.roll(corners, 1, axis=1), axis=2), axis=1) if len(chosen) else numpy.zeros(0)
        steps = numpy.clip(numpy.ceil(longest / SPACING), 1, MOST_STEPS).astype(int)
        parts = []
        for step in numpy.unique(steps):
            these = chosen[steps == step]
            grid = barycentric_grid(int(step))
            parts.append(Samples(numpy.einsum("pk,tkd->tpd", grid, self.corners[these]).reshape(-1, 3), numpy.repeat(self.normals[these], len(grid), axis=0),
                                 numpy.repeat(self.owners[these], len(grid)), numpy.repeat(self.areas[these] / len(grid), len(grid))))
        if not parts:
            return Samples(numpy.zeros((0, 3)), numpy.zeros((0, 3)), numpy.zeros(0, dtype=numpy.int64), numpy.zeros(0))
        joined = Samples(*(numpy.concatenate([getattr(part, field) for part in parts]) for field in ("points", "normals", "faces", "weights")))
        return joined.where(numpy.all((joined.points >= low - margin) & (joined.points <= high + margin), axis=1))

    def nearest(self, points):
        count = len(points)
        distance = numpy.full(count, math.inf)
        normals = numpy.zeros((count, 3))
        found = numpy.zeros((count, 3))
        for row, point in enumerate(points):
            location, _, index, gap = self.tree.find_nearest(Vector(point))
            if location is not None:
                distance[row] = gap
                normals[row] = self.normals[index]
                found[row] = location
        return distance, normals, found

    def crossings(self, point, direction):
        count, origin, last = 0, Vector(point), None
        while count < MOST_CROSSINGS:
            location, _, index, _ = self.tree.ray_cast(origin, direction)
            if location is None:
                break
            if index != last:
                count += 1
            last = index
            origin = location + direction * RAY_STEP
        return count

    def encloses(self, points):
        return numpy.array([sum(self.crossings(point, ray) % 2 for ray in RAYS) >= 2 for point in points], dtype=bool)

    def volume_and_centre(self):
        a, b, c = self.corners[:, 0], self.corners[:, 1], self.corners[:, 2]
        volumes = numpy.einsum("nk,nk->n", a, numpy.cross(b, c)) / 6.0
        total = float(volumes.sum())
        if abs(total) < 1e-15:
            return 0.0, (self.low + self.high) / 2.0
        return abs(total), (volumes[:, None] * (a + b + c) / 4.0).sum(axis=0) / total


def boxes_meet(a, b, margin):
    return bool(numpy.all(a.low - margin <= b.high) and numpy.all(b.low - margin <= a.high))
