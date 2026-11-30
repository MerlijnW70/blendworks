"""World-space vertex positions, point attributes and geometry digests of meshes."""

import hashlib

import numpy


def vertex_points(obj, depsgraph=None):
    """World-space vertices of obj: of its evaluated mesh (modifiers, shape keys) when a depsgraph is given."""
    mesh = obj.evaluated_get(depsgraph).data if depsgraph is not None else obj.data
    points = numpy.zeros(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", points)
    points = points.reshape(-1, 3)
    matrix = numpy.array(obj.matrix_world)
    return points @ matrix[:3, :3].T + matrix[:3, 3]


def signature(points, extra=""):
    """A digest of positions (to float32) and a string, to tell whether geometry changed since it was measured."""
    digest = hashlib.blake2b(digest_size=16)
    digest.update(numpy.ascontiguousarray(points, dtype=numpy.float32).tobytes())
    digest.update(extra.encode())
    return digest.hexdigest()


def write_point_attribute(mesh, name, values):
    existing = mesh.attributes.get(name)
    if existing is not None:
        mesh.attributes.remove(existing)
    attribute = mesh.attributes.new(name, "FLOAT", "POINT")
    attribute.data.foreach_set("value", numpy.ascontiguousarray(values, dtype=numpy.float32))
