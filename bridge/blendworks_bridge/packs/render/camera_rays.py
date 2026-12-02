"""Rays through the whole visible scene in one batch: a triangle soup of every evaluated object and instance, cast natively."""

import ctypes
import os
import weakref

import numpy
from mathutils.bvhtree import BVHTree

from ...core import kernel_loader

GEOMETRY = ("MESH", "CURVE", "FONT", "SURFACE", "META")
BOX_TRIANGLES = ((0, 1, 2), (0, 2, 3), (4, 7, 6), (4, 6, 5), (0, 4, 5), (0, 5, 1), (1, 5, 6), (1, 6, 2), (2, 6, 7), (2, 7, 3), (3, 7, 4), (3, 4, 0))
ENGINES = ("auto", "kernels", "python")
SIGNATURES = {
    "bw_scene_open": [kernel_loader.BUFFER, kernel_loader.BUFFER, kernel_loader.OUT],
    "bw_scene_rays": [kernel_loader.I64, kernel_loader.I64, kernel_loader.BUFFER, kernel_loader.BUFFER, kernel_loader.BUFFER, kernel_loader.BUFFER],
    "bw_scene_close": [kernel_loader.I64],
}


def threads():
    return max(1, min(4, os.cpu_count() or 1))


def bound(core):
    for name, argtypes in SIGNATURES.items():
        if name not in core.functions:
            function = getattr(core.handle, name)
            function.argtypes = argtypes
            function.restype = ctypes.c_int32
            core.functions[name] = function
    return core


def local_triangles(obj):
    if obj.type == "MESH":
        mesh, temporary = obj.data, False
    else:
        mesh, temporary = obj.to_mesh(), True
    try:
        if mesh is None or not len(mesh.polygons):
            return numpy.zeros((0, 3)), numpy.zeros((0, 3), dtype=numpy.int32)
        mesh.calc_loop_triangles()
        coords = numpy.zeros(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", coords)
        triangles = numpy.zeros(len(mesh.loop_triangles) * 3, dtype=numpy.int32)
        mesh.loop_triangles.foreach_get("vertices", triangles)
        return coords.reshape(-1, 3), triangles.reshape(-1, 3)
    finally:
        if temporary:
            obj.to_mesh_clear()


def instance_owner(instance):
    obj = instance.object
    return obj.original.name if obj.original is not None else obj.name


def scene_triangles(depsgraph):
    cache, coords, triangles, owners, names = {}, [], [], [], []
    offset = 0
    for instance in depsgraph.object_instances:
        obj = instance.object
        if obj.type not in GEOMETRY:
            continue
        key = obj.data.as_pointer() if obj.type == "MESH" and obj.data is not None else None
        found = cache.get(key) if key is not None else None
        if found is None:
            found = local_triangles(obj)
            if key is not None:
                cache[key] = found
        local, faces = found
        if not len(faces):
            continue
        matrix = numpy.array(instance.matrix_world)
        coords.append(local @ matrix[:3, :3].T + matrix[:3, 3])
        triangles.append(faces + offset)
        owners.append(numpy.full(len(faces), len(names), dtype=numpy.int32))
        names.append(instance_owner(instance))
        offset += len(local)
    return coords, triangles, owners, names


def box_triangles(corners):
    corners = numpy.asarray(corners, dtype=float).reshape(-1, 8, 3)
    faces = (numpy.arange(len(corners))[:, None, None] * 8 + numpy.array(BOX_TRIANGLES)[None]).reshape(-1, 3)
    return corners.reshape(-1, 3), faces.astype(numpy.int32)


class SceneRays:

    def __init__(self, depsgraph, extra=(), engine="auto"):
        if engine not in ENGINES:
            raise ValueError(f"engine must be one of {', '.join(ENGINES)}, got {engine!r}")
        coords, triangles, owners, self.labels = scene_triangles(depsgraph)
        offset = sum(len(part) for part in coords)
        for label, corners in extra:
            if not len(corners):
                continue
            points, faces = box_triangles(corners)
            coords.append(points)
            triangles.append(faces + offset)
            owners.append(numpy.full(len(faces), len(self.labels), dtype=numpy.int32))
            self.labels.append(label)
            offset += len(points)
        self.empty = not triangles
        if self.empty:
            return
        self.coords = numpy.ascontiguousarray(numpy.concatenate(coords), dtype=numpy.float64)
        self.triangles = numpy.ascontiguousarray(numpy.concatenate(triangles), dtype=numpy.int32)
        self.owners = numpy.concatenate(owners)
        self.core = None if engine == "python" else kernel_loader.kernels()
        if self.core is None and (engine == "kernels" or kernel_loader.required()):
            self.core = kernel_loader.require()
        if self.core is not None:
            bound(self.core)
        if self.core is None:
            self.tree = BVHTree.FromPolygons(self.coords.tolist(), self.triangles.tolist())
            return
        found = kernel_loader.I64(0)
        self.core.call("bw_scene_open", kernel_loader.describe(self.coords), kernel_loader.describe(self.triangles), found)
        self.id = int(found.value)
        weakref.finalize(self, self.core.call, "bw_scene_close", self.id)

    def cast(self, origins, directions, lengths):
        directions = numpy.asarray(directions, dtype=numpy.float64).reshape(-1, 3)
        origins = numpy.asarray(origins, dtype=numpy.float64).reshape(-1, 3)
        shape = (max(len(directions), len(origins)), 3)
        directions = numpy.ascontiguousarray(numpy.broadcast_to(directions, shape))
        origins = numpy.ascontiguousarray(numpy.broadcast_to(origins, shape))
        lengths = numpy.ascontiguousarray(numpy.broadcast_to(numpy.asarray(lengths, dtype=numpy.float64), (len(directions),)))
        distances = numpy.full(len(directions), numpy.inf)
        owners = numpy.full(len(directions), -1, dtype=numpy.int64)
        if self.empty or not len(directions):
            return distances, owners
        if self.core is None:
            for index, (origin, direction, length) in enumerate(zip(origins.tolist(), directions.tolist(), lengths.tolist())):
                _, _, triangle, distance = self.tree.ray_cast(origin, direction, length)
                if triangle is not None:
                    distances[index], owners[index] = distance, self.owners[triangle]
            return distances, owners
        out = numpy.zeros(2 * len(directions))
        self.core.call("bw_scene_rays", threads(), self.id, kernel_loader.describe(origins), kernel_loader.describe(directions),
                       kernel_loader.describe(lengths), kernel_loader.describe(out))
        out = out.reshape(-1, 2)
        hit = out[:, 1] >= 0.0
        distances[hit] = out[hit, 0]
        owners[hit] = self.owners[out[hit, 1].astype(numpy.int64)]
        return distances, owners
