"""Many transformed copies of one mesh merged into one mesh with whole-array reads and writes: positions, corners, UVs, materials, smoothing and sharp edges."""

import numpy

from ...core.edge_order import canonical_edges
from ...core.errors import bad_args

UV_NAME = "UVMap"


def read(collection, field, count, kind, width=1):
    values = numpy.empty(count * width, dtype=kind)
    collection.foreach_get(field, values)
    return values.reshape(count, width) if width > 1 else values


class Source:
    def __init__(self, mesh):
        self.points = read(mesh.vertices, "co", len(mesh.vertices), numpy.float32, 3)
        self.corners = read(mesh.loops, "vertex_index", len(mesh.loops), numpy.int32)
        self.starts = read(mesh.polygons, "loop_start", len(mesh.polygons), numpy.int32)
        self.sizes = read(mesh.polygons, "loop_total", len(mesh.polygons), numpy.int32)
        self.materials = read(mesh.polygons, "material_index", len(mesh.polygons), numpy.int32)
        self.smooth = read(mesh.polygons, "use_smooth", len(mesh.polygons), numpy.bool_)
        layer = mesh.uv_layers.active
        self.uvs = read(layer.uv, "vector", len(mesh.loops), numpy.float32, 2) if layer is not None else None
        edges = read(mesh.edges, "vertices", len(mesh.edges), numpy.int32, 2)
        loose = read(mesh.edges, "is_loose", len(mesh.edges), numpy.bool_)
        sharp = read(mesh.edges, "use_edge_sharp", len(mesh.edges), numpy.bool_)
        self.loose = edges[loose]
        self.sharp = numpy.sort(edges[sharp], axis=1)
        self.reversed_corners = self.reversal()

    def reversal(self):
        owner = numpy.repeat(numpy.arange(len(self.starts)), self.sizes)
        start = self.starts[owner]
        return (start + self.sizes[owner] - 1 - (numpy.arange(len(self.corners)) - start)).astype(numpy.int64)


def transformed(points, matrix):
    rows = numpy.array(matrix, dtype=numpy.float32)
    return points @ rows[:3, :3].T + rows[:3, 3]


def merged_arrays(source, matrices):
    count = len(source.points)
    pieces, corners, uvs = [], [], []
    for index, matrix in enumerate(matrices):
        pieces.append(transformed(source.points, matrix))
        order = source.reversed_corners if matrix.to_3x3().determinant() < 0 else slice(None)
        corners.append(source.corners[order] + index * count)
        if source.uvs is not None:
            uvs.append(source.uvs[order])
    return numpy.concatenate(pieces), numpy.concatenate(corners), numpy.concatenate(uvs) if uvs else None


def fill(mesh, source, matrices):
    copies = len(matrices)
    points, corners, uvs = merged_arrays(source, matrices)
    faces = len(source.starts)
    starts = numpy.concatenate([source.starts + copy * len(source.corners) for copy in range(copies)]) if faces else numpy.zeros(0, numpy.int32)
    loose = numpy.concatenate([source.loose + copy * len(source.points) for copy in range(copies)]) if len(source.loose) else numpy.zeros((0, 2), numpy.int32)
    mesh.clear_geometry()
    mesh.vertices.add(len(points))
    mesh.edges.add(len(loose))
    mesh.loops.add(len(corners))
    mesh.polygons.add(faces * copies)
    mesh.vertices.foreach_set("co", points.ravel())
    mesh.edges.foreach_set("vertices", loose.ravel())
    mesh.polygons.foreach_set("loop_start", starts)
    mesh.polygons.foreach_set("vertices", corners)
    mesh.shade_flat()
    if len(loose) or faces:
        mesh.update(calc_edges=bool(faces), calc_edges_loose=bool(len(loose)))
    mesh.validate(verbose=False)
    if len(mesh.polygons) != faces * copies and (uvs is not None or source.materials.any() or source.smooth.any()):
        raise bad_args("the faces were invalid (for example duplicate faces), so their UVs, materials and flags cannot be kept; fix the mesh data")
    canonical_edges(mesh)
    if faces:
        write_faces(mesh, source, copies, uvs)
    write_sharp(mesh, source, copies)
    mesh.update()
    return mesh


def write_faces(mesh, source, copies, uvs):
    if uvs is not None:
        mesh.uv_layers.new(name=UV_NAME).uv.foreach_set("vector", uvs.ravel())
    mesh.polygons.foreach_set("material_index", numpy.tile(source.materials, copies))
    mesh.polygons.foreach_set("use_smooth", numpy.tile(source.smooth, copies))


def write_sharp(mesh, source, copies):
    if not len(source.sharp):
        return
    count = len(mesh.edges)
    pairs = numpy.sort(read(mesh.edges, "vertices", count, numpy.int64, 2), axis=1)
    offsets = numpy.arange(copies, dtype=numpy.int64)[:, None, None] * len(source.points)
    wanted = (source.sharp[None, :, :] + offsets).reshape(-1, 2)
    keys = pairs[:, 0] * (len(mesh.vertices) + 1) + pairs[:, 1]
    marks = numpy.isin(keys, wanted[:, 0] * (len(mesh.vertices) + 1) + wanted[:, 1])
    mesh.edges.foreach_set("use_edge_sharp", marks)
