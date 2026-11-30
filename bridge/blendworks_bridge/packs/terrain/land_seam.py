"""The seam where distant land meets the region: along the border the land shades with the region's own smooth normals,
so light, shade and the sky's colour run on across the join, and the outward slope of the land's first step matches the
region's last (land_border's slope correction is matched to it), so the surface is C1 at the scale of the region's own
vertices."""
import numpy
from mathutils import Vector

from .land_region import DOWN


def vertex_normals(points, faces):
    """Smooth normals as Blender shades them: each face normal weighted by the corner angle at the vertex."""
    corners = points[faces]
    normals = numpy.zeros_like(points)
    face_normals = numpy.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    face_normals /= numpy.maximum(numpy.linalg.norm(face_normals, axis=1, keepdims=True), 1e-12)
    for corner in range(3):
        first = corners[:, (corner + 1) % 3] - corners[:, corner]
        second = corners[:, (corner + 2) % 3] - corners[:, corner]
        cosine = numpy.einsum("ij,ij->i", first, second) / numpy.maximum(
            numpy.linalg.norm(first, axis=1) * numpy.linalg.norm(second, axis=1), 1e-12)
        numpy.add.at(normals, faces[:, corner], face_normals * numpy.arccos(numpy.clip(cosine, -1.0, 1.0))[:, None])
    return normals / numpy.maximum(numpy.linalg.norm(normals, axis=1, keepdims=True), 1e-12)


def region_normals(region, xy):
    """The region's interpolated smooth normal under each point (just inside the border), or None where it has none."""
    surface = region.ground
    normals = vertex_normals(surface.points, surface.faces)
    result = numpy.full((len(xy), 3), numpy.nan)
    for index, (x, y) in enumerate(numpy.asarray(region.inward(xy), dtype=numpy.float64).tolist()):
        location, _, face, _ = surface.tree.ray_cast(Vector((x, y, surface.top)), DOWN)
        if location is None:
            continue
        corners = surface.points[surface.faces[face]]
        weights = barycentric(numpy.array(location), corners)
        normal = weights @ normals[surface.faces[face]]
        result[index] = normal / max(float(numpy.linalg.norm(normal)), 1e-12)
    return result


def barycentric(point, corners):
    a, b, c = corners
    v0, v1, v2 = b - a, c - a, point - a
    d00, d01, d11 = v0 @ v0, v0 @ v1, v1 @ v1
    d20, d21 = v2 @ v0, v2 @ v1
    denominator = d00 * d11 - d01 * d01
    if abs(denominator) < 1e-18:
        return numpy.full(3, 1.0 / 3.0)
    second = (d11 * d20 - d01 * d21) / denominator
    third = (d00 * d21 - d01 * d20) / denominator
    weights = numpy.clip(numpy.array([1.0 - second - third, second, third]), 0.0, 1.0)
    return weights / weights.sum()


def seam_normals(mesh, region, border_xy):
    """Give the land mesh custom normals: its own smooth normals, and the region's along the border (its first
    vertices). Returns how many border vertices took the region's normal."""
    count = len(mesh.vertices)
    local = numpy.empty(count * 3, dtype=numpy.float64)
    mesh.vertices.foreach_get("co", local)
    faces = numpy.empty(len(mesh.polygons) * 3, dtype=numpy.int64)
    mesh.polygons.foreach_get("vertices", faces)
    normals = vertex_normals(local.reshape(-1, 3), faces.reshape(-1, 3))
    border = region_normals(region, border_xy)
    found = ~numpy.isnan(border[:, 0])
    normals[: len(border_xy)][found] = border[found]
    mesh.normals_split_custom_set_from_vertices([tuple(normal) for normal in normals.tolist()])
    return int(found.sum())


def slope_error(border, normals, top, inner, step, land_height):
    """Outward slope of the land over its first step metres minus the region's over its last step, at every border
    point; land_height(xy) gives the land's surface."""
    outer = land_height(border + normals * step)
    return (outer - top) / step - (top - inner) / step

