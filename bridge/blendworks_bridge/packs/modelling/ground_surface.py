"""The surfaces things rest on, as a BVH of world triangles, sampled straight down one point or a batch at a time."""

import math

import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ...core.errors import bad_args

DOWN = Vector((0.0, 0.0, -1.0))


def world_triangles(objects, depsgraph):
    corners, faces = [], []
    for obj in objects:
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            mesh.calc_loop_triangles()
            matrix = obj.matrix_world
            offset = len(corners)
            corners.extend((matrix @ vertex.co)[:] for vertex in mesh.vertices)
            faces.extend(tuple(offset + index for index in triangle.vertices) for triangle in mesh.loop_triangles)
        finally:
            evaluated.to_mesh_clear()
    if not faces:
        raise bad_args("the surface has no faces")
    return numpy.array(corners, dtype=float), faces


class Ground:
    def __init__(self, objects, depsgraph):
        self.points, self.faces = world_triangles(objects, depsgraph)
        self.tree = BVHTree.FromPolygons([Vector(point) for point in self.points], self.faces)
        self.low = self.points.min(axis=0)
        self.high = self.points.max(axis=0)

    def height_at(self, x, y):
        hit = self.tree.ray_cast(Vector((x, y, self.high[2] + 1.0)), DOWN)[0]
        return math.nan if hit is None else hit.z

    def heights(self, points):
        top = self.high[2] + 1.0
        found = []
        for x, y in numpy.asarray(points, dtype=float)[:, :2].tolist():
            hit = self.tree.ray_cast(Vector((x, y, top)), DOWN)[0]
            found.append(math.nan if hit is None else hit.z)
        return numpy.array(found, dtype=float)

    def cast(self, points):
        found = numpy.zeros(len(points), dtype=bool)
        placed = numpy.zeros((len(points), 3))
        normals = numpy.zeros((len(points), 3))
        top = self.high[2] + 1.0
        for index, (x, y) in enumerate(numpy.asarray(points, dtype=float)[:, :2].tolist()):
            hit = self.tree.ray_cast(Vector((x, y, top)), DOWN)
            if hit[0] is not None:
                found[index] = True
                placed[index] = hit[0][:]
                normals[index] = hit[1][:]
        return found, placed, normals

    def nearest(self, point):
        return self.tree.find_nearest(Vector(point))
