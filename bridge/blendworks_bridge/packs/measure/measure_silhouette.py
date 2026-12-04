import fnmatch

import bpy
import numpy

from ...core.errors import bad_args
from .measure_native import filled_triangles



def excluded(item, patterns):
    return any(fnmatch.fnmatchcase(item.name, pattern) for pattern in patterns)


def mesh_objects(name, patterns=()):
    root = bpy.data.objects.get(name)
    if root is None:
        raise bad_args(f"no object named {name!r} in the scene")
    found = [item for item in [root, *root.children_recursive] if item.type in ("MESH", "CURVE", "SURFACE", "META", "FONT") and item.visible_get() and not excluded(item, patterns)]
    if not found:
        raise bad_args(f"{name!r} and its children hold no visible mesh to compare")
    return found


def world_triangles(item, depsgraph):
    evaluated = item.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        count = len(mesh.vertices)
        vertices = numpy.empty(count * 3, dtype=numpy.float64)
        mesh.vertices.foreach_get("co", vertices)
        triangles = numpy.empty(len(mesh.loop_triangles) * 3, dtype=numpy.int64)
        mesh.loop_triangles.foreach_get("vertices", triangles)
    finally:
        evaluated.to_mesh_clear()
    matrix = numpy.array(item.matrix_world)
    vertices = vertices.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
    return vertices[triangles.reshape(-1, 3)]


def object_triangles(name, patterns=()):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    parts = {}
    for item in mesh_objects(name, patterns):
        triangles = world_triangles(item, depsgraph)
        if len(triangles):
            parts[item.name] = triangles
    if not parts:
        raise bad_args(f"{name!r} and its children hold no triangles to compare")
    return parts


def projected(triangles, view):
    right, up = view
    return numpy.stack([triangles @ numpy.asarray(right, dtype=float), triangles @ numpy.asarray(up, dtype=float)], axis=-1)


def rasterized(triangles, shape):
    return filled_triangles(triangles, shape)
