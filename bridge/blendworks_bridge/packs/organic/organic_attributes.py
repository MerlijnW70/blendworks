import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from .organic_mesh_io import mesh_arrays

CARRIED = {"FLOAT": 1, "FLOAT_VECTOR": 3, "FLOAT_COLOR": 4, "FLOAT2": 2}
AFFINE_RESIDUAL = 1e-6


def carried(envelope):
    return [attribute for attribute in envelope.attributes
            if attribute.domain == "POINT" and attribute.data_type in CARRIED and not attribute.name.startswith(".") and attribute.name != "position"]


def values_of(attribute):
    width = CARRIED[attribute.data_type]
    field = "color" if attribute.data_type == "FLOAT_COLOR" else "vector" if width > 1 else "value"
    out = numpy.zeros(len(attribute.data) * width, dtype=numpy.float64)
    attribute.data.foreach_get(field, out)
    return out.reshape(-1, width), field


def affine_fit(positions, values):
    design = numpy.hstack([positions, numpy.ones((len(positions), 1))])
    solution, _, _, _ = numpy.linalg.lstsq(design, values, rcond=None)
    scale = max(float(numpy.abs(values).max()), 1e-12)
    residual = float(numpy.abs(design @ solution - values).max()) / scale
    return solution if residual <= AFFINE_RESIDUAL else None


def nearest_values(vertices, triangles, values, points):
    tree = BVHTree.FromPolygons([Vector(point) for point in vertices], [tuple(int(i) for i in face) for face in triangles])
    out = numpy.zeros((len(points), values.shape[1]))
    for index, point in enumerate(points):
        location, _, face, _ = tree.find_nearest(Vector(point))
        a, b, c = vertices[triangles[face]]
        weights = barycentric(numpy.array(location), a, b, c)
        out[index] = weights @ values[triangles[face]]
    return out


def barycentric(p, a, b, c):
    v0, v1, v2 = b - a, c - a, p - a
    d00, d01, d11, d20, d21 = v0 @ v0, v0 @ v1, v1 @ v1, v2 @ v0, v2 @ v1
    denominator = d00 * d11 - d01 * d01
    if abs(denominator) < 1e-30:
        return numpy.array([1.0, 0.0, 0.0])
    v = (d11 * d20 - d01 * d21) / denominator
    w = (d00 * d21 - d01 * d20) / denominator
    return numpy.array([1.0 - v - w, v, w])


def carry_attributes(envelope, mesh):
    found = carried(envelope)
    if not found:
        return []
    source, triangles = mesh_arrays(envelope)
    points, _ = mesh_arrays(mesh)
    names = []
    for attribute in found:
        values, field = values_of(attribute)
        fit = affine_fit(source, values)
        result = numpy.hstack([points, numpy.ones((len(points), 1))]) @ fit if fit is not None else nearest_values(source, triangles, values, points)
        target = mesh.attributes.new(attribute.name, attribute.data_type, "POINT")
        target.data.foreach_set(field, numpy.ascontiguousarray(result, dtype=numpy.float64).reshape(-1))
        names.append({"name": attribute.name, "carried": "affine" if fit is not None else "nearest"})
    return names
