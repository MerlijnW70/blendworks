import math

import bpy
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ..cad.cad_scene import PART_PROPERTY, ROOT_PROPERTY, connections_of
from .organic_mesh_io import envelope_mesh, mesh_arrays
from .organic_neighbours import Neighbour

TOUCH = 0.001
SAMPLES_PER_MARGIN = 2.0


def build_root_of(obj):
    parent = obj.parent
    while parent is not None:
        if parent.get(ROOT_PROPERTY) is not None:
            return parent
        parent = parent.parent
    return None


def siblings(obj):
    root = build_root_of(obj)
    found = {}
    if root is not None:
        for other in root.children_recursive:
            if other is not obj and other.type == "MESH" and other.get(PART_PROPERTY) is not None:
                found[other.name] = other
    for entry in connections_of(obj):
        other = found.get(entry["other"])
        if other is None:
            other = bpy.data.objects.get(entry["other"])
            if other is not None and other.type == "MESH":
                found[other.name] = other
    return [found[name] for name in sorted(found)]


def world_tree(other):
    vertices, triangles = mesh_arrays(envelope_mesh(other) or other.data)
    matrix = numpy.array(other.matrix_world)
    world = vertices @ matrix[:3, :3].T + matrix[:3, 3]
    return BVHTree.FromPolygons([Vector(point) for point in world], [tuple(int(i) for i in face) for face in triangles]), world.min(axis=0), world.max(axis=0)


def surface_samples(vertices, triangles, spacing):
    points, normals = [], []
    for face in triangles:
        a, b, c = vertices[face]
        normal = numpy.cross(b - a, c - a)
        size = numpy.linalg.norm(normal)
        if size == 0.0:
            continue
        longest = max(numpy.linalg.norm(b - a), numpy.linalg.norm(c - b), numpy.linalg.norm(a - c))
        steps = max(1, int(math.ceil(longest / spacing)))
        i, j = numpy.meshgrid(numpy.arange(steps + 1), numpy.arange(steps + 1), indexing="ij")
        keep = i + j <= steps
        u, v = i[keep] / steps, j[keep] / steps
        points.append(a + numpy.outer(u, b - a) + numpy.outer(v, c - a))
        normals.append(numpy.tile(normal / size, (len(u), 1)))
    if not points:
        return numpy.zeros((0, 3)), numpy.zeros((0, 3))
    return numpy.concatenate(points), numpy.concatenate(normals)


def thinned(points, spacing):
    if len(points) == 0:
        return points
    keys = numpy.round(points[:, :3] / spacing).astype(numpy.int64)
    _, first = numpy.unique(keys, axis=0, return_index=True)
    return points[numpy.sort(first)]


def contact_points(obj, vertices, triangles, margin):
    spacing = margin / SAMPLES_PER_MARGIN
    matrix = numpy.array(obj.matrix_world)
    inverse = numpy.linalg.inv(matrix)
    world_vertices = vertices @ matrix[:3, :3].T + matrix[:3, 3]
    found, touched = [], []
    for other in siblings(obj):
        tree, low, high = world_tree(other)
        near = numpy.all((world_vertices[triangles].max(axis=1) >= low - TOUCH) & (world_vertices[triangles].min(axis=1) <= high + TOUCH), axis=1)
        if not near.any():
            continue
        samples, normals = surface_samples(world_vertices, triangles[near], spacing)
        hits = [numpy.concatenate([point, normal]) for point, normal in zip(samples, normals) if tree.find_nearest(Vector(point), TOUCH)[0] is not None]
        if hits:
            touched.append({"part": other.name, "points": len(hits)})
            found.extend(hits)
    rows = thinned(numpy.array(found).reshape(-1, 6), spacing)
    if len(rows) == 0:
        return rows, touched
    points = rows[:, :3] @ inverse[:3, :3].T + inverse[:3, 3]
    normals = rows[:, 3:] @ inverse[:3, :3].T
    normals = normals / numpy.linalg.norm(normals, axis=1, keepdims=True)
    return numpy.hstack([points, normals]), touched


def neighbours_of(obj, vertices, reach):
    matrix = numpy.array(obj.matrix_world)
    inverse = numpy.linalg.inv(matrix)
    world = vertices @ matrix[:3, :3].T + matrix[:3, 3]
    low, high = world.min(axis=0) - reach, world.max(axis=0) + reach
    found = []
    for other in siblings(obj):
        others, triangles = mesh_arrays(other.data)
        if len(triangles) == 0:
            continue
        placed = others @ numpy.array(other.matrix_world)[:3, :3].T + numpy.array(other.matrix_world)[:3, 3]
        if numpy.any(placed.max(axis=0) < low) or numpy.any(placed.min(axis=0) > high):
            continue
        found.append(Neighbour(other.name, placed @ inverse[:3, :3].T + inverse[:3, 3], triangles))
    return found
