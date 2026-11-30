"""Weathering rounding of a convex solid: faces stay planar and every edge and corner gets one stated radius.

Weathering attacks a joint block from its faces, an edge from two sides and a corner from three, so edges and corners round
first while the faces between them stay planar (spheroidal weathering, Ollier 1971). The rounded block is the morphological
opening of the solid by a ball: the solid eroded by the radius (every face plane moved in by it), grown again by the same
ball. Its surface is the set of points v + r n over directions n, v the vertex of the eroded solid furthest along n. Its
convex hull is meshed from the corners of the eroded faces moved out along their normals (the planar faces, exactly),
arcs along every edge (the bands, exactly) and a sphere of directions for the corners, spaced so that neighbouring
points on a rounded edge lie about the wanted edge length apart, between FINEST_STEP and COARSEST_STEP of turn, so the
mesh is even enough to abrade on. A radius above the solid's inscribed radius is cut to it. rock_exposure varies the
rounding over the block.
"""
import math

import bmesh
import numpy

from .rock_joints import cut

FINEST_STEP = math.radians(4.0)
COARSEST_STEP = math.radians(20.0)
LEAST_SUBDIVISIONS = 2
MOST_SUBDIVISIONS = 5
ICOSAHEDRON_STEP = math.radians(63.43)
FLAT_TOLERANCE = 1e-6
FLAT_SAG = 1.0 - math.cos(COARSEST_STEP)
INSCRIBED_STEPS = 30
INSCRIBED_SHARE = 0.98


def eroded(solid, radius):
    """The solid with every face plane moved inward by radius, or None when nothing is left."""
    current = solid
    for normal, origin in solid.planes():
        current = cut(current, normal, float(normal @ origin) - radius, 0)
        if current is None:
            return None
    return current


def inscribed_radius(solid):
    """The radius of the largest ball inside a convex solid: the largest erosion that leaves a solid, by bisection."""
    low, high = 0.0, 0.5 * float(numpy.ptp(solid.used_points(), axis=0).min())
    for _ in range(INSCRIBED_STEPS):
        middle = 0.5 * (low + high)
        if eroded(solid, middle) is None:
            high = middle
        else:
            low = middle
    return low


def directions(radius_step):
    """Unit vectors of an ico sphere subdivided until neighbouring directions are at most radius_step apart."""
    level = LEAST_SUBDIVISIONS
    while level < MOST_SUBDIVISIONS and ICOSAHEDRON_STEP / (2 ** level) > radius_step:
        level += 1
    scratch = bmesh.new()
    try:
        bmesh.ops.create_icosphere(scratch, subdivisions=level, radius=1.0)
        points = numpy.array([tuple(vert.co) for vert in scratch.verts])
    finally:
        scratch.free()
    return points / numpy.linalg.norm(points, axis=1)[:, None]


def hull_triangles(points):
    """The convex hull of points as triangles of indices into points, wound outward."""
    scratch = bmesh.new()
    try:
        verts = [scratch.verts.new(point) for point in points]
        scratch.verts.index_update()
        result = bmesh.ops.convex_hull(scratch, input=verts)
        faces = [face for face in result["geom"] if isinstance(face, bmesh.types.BMFace)]
        bmesh.ops.triangulate(scratch, faces=faces)
        scratch.faces.ensure_lookup_table()
        triangles = [[vert.index for vert in face.verts] for face in scratch.faces if face.is_valid]
    finally:
        scratch.free()
    triangles = numpy.array(triangles, dtype=numpy.int64)
    centre = points.mean(axis=0)
    corners = points[triangles]
    normal = numpy.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    inward = numpy.einsum("ij,ij->i", normal, corners.mean(axis=1) - centre) < 0.0
    triangles[inward] = triangles[inward][:, ::-1]
    return triangles


def face_labels(solid, points, triangles, radius):
    """For each triangle the face of the solid it lies on (its plane and normal), else the face whose normal is nearest
    (the triangle is on a rounded edge or corner); returns the face indices and whether the triangle is flat on its face."""
    planes = solid.planes()
    normals = numpy.array([normal for normal, _ in planes])
    offsets = numpy.array([float(normal @ origin) for normal, origin in planes])
    corners = points[triangles]
    facing = numpy.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    facing /= numpy.maximum(numpy.linalg.norm(facing, axis=1), 1e-300)[:, None]
    nearest = numpy.argmax(facing @ normals.T, axis=1)
    extent = float(numpy.ptp(points, axis=0).max())
    heights = numpy.einsum("tcj,tj->tc", corners, normals[nearest]) - offsets[nearest][:, None]
    flat = numpy.abs(heights).max(axis=1) <= FLAT_TOLERANCE * max(extent, 1.0) + FLAT_SAG * radius
    return nearest, flat


def edge_arcs(core, radius, step):
    """Points of each rounded edge: at both ends of an edge of the eroded solid, the radius out along normals turning from
    one face's to the other's in steps of at most step, so every band is sampled however narrow its normals' arc."""
    normals = [core.face_normal(face) for face in core.faces]
    arcs = []
    for (a, b), owners in core.edges().items():
        if len(owners) != 2:
            continue
        first, second = normals[owners[0]], normals[owners[1]]
        angle = float(numpy.arccos(numpy.clip(first @ second, -1.0, 1.0)))
        if angle < 1e-6:
            continue
        turns = numpy.linspace(0.0, 1.0, int(numpy.ceil(angle / step)) + 1)[1:-1]
        weights = numpy.sin(numpy.outer(1.0 - turns, [angle])) * first + numpy.sin(numpy.outer(turns, [angle])) * second
        bend = weights / numpy.sin(angle)
        arcs.extend([core.points[a] + radius * bend, core.points[b] + radius * bend])
    return arcs


def rounded(solid, radius, edge_length):
    """The opening of a convex solid by a ball of radius (cut to INSCRIBED_SHARE of its inscribed radius), its rounded edges
    divided about edge_length apart: points (n, 3), outward triangles (m, 3), each triangle's source face and whether it
    lies flat on it, and the radius used."""
    radius = min(radius, INSCRIBED_SHARE * inscribed_radius(solid))
    core = eroded(solid, radius) if radius > 0.0 else solid
    vertices = core.used_points()
    if radius <= 0.0:
        points = vertices
    else:
        step = min(max(edge_length / radius, FINEST_STEP), COARSEST_STEP)
        sphere = directions(step)
        support = numpy.argmax(sphere @ vertices.T, axis=1)
        faces = [core.points[face] + radius * core.face_normal(face) for face in core.faces]
        points = numpy.concatenate([vertices[support] + radius * sphere, *faces, *edge_arcs(core, radius, step)])
        points = numpy.unique(numpy.round(points, 12), axis=0)
    triangles = hull_triangles(points)
    used = numpy.unique(triangles)
    remap = numpy.full(len(points), -1, dtype=numpy.int64)
    remap[used] = numpy.arange(len(used))
    points, triangles = points[used], remap[triangles]
    labels, flat = face_labels(solid, points, triangles, radius)
    return points, triangles, labels, flat, radius
