"""Settled cloth as a Blender mesh: thickness with doubled-over hems, a closed shell, UVs along the weave and for baking."""

import bmesh
import bpy
import numpy

from .cloth_bending import scatter

WEAVE_UV = "weave"
BAKE_UV = "bake"
HEM_LAYERS = 3.0
EDGE_ATTRIBUTE = "fabric_edge"
EDGE_REACH = 0.01
BAKE_MARGIN = 0.02


def vertex_normals(points, quads):
    a, b, c, d = (points[quads[:, k]] for k in range(4))
    normals = numpy.cross(c - a, d - b)
    summed = scatter(quads.ravel(), numpy.repeat(normals, 4, axis=0), len(points))
    return summed / numpy.maximum(numpy.linalg.norm(summed, axis=1), 1e-12)[:, None]


def boundary_edges(quads):
    """Sides used by one quad, in that quad's winding."""
    sides = numpy.concatenate([quads[:, [0, 1]], quads[:, [1, 2]], quads[:, [2, 3]], quads[:, [3, 0]]])
    keys = numpy.sort(sides, axis=1)
    _, inverse, counts = numpy.unique(keys, axis=0, return_inverse=True, return_counts=True)
    return sides[counts[inverse.ravel()] == 1]


def edge_distance(pattern):
    """Distance of every vertex from the nearest free edge of the flat pattern, in metres."""
    edge = pattern.groups.get("boundary")
    if edge is None or len(edge) == 0:
        return numpy.full(pattern.count, numpy.inf)
    points = pattern.rest
    result = numpy.full(pattern.count, numpy.inf)
    for start in range(0, len(edge), 256):
        chunk = points[edge[start:start + 256]]
        reach = numpy.linalg.norm(points[:, None, :] - chunk[None, :, :], axis=2).min(axis=1)
        result = numpy.minimum(result, reach)
    return result


def half_thickness(pattern, thickness, hem_layers=HEM_LAYERS):
    """Half the cloth's thickness at every vertex: hem_layers layers along the hem band."""
    hem = numpy.zeros(pattern.count)
    hem[pattern.groups.get("hem", numpy.zeros(0, dtype=numpy.int64))] = 1.0
    return 0.5 * thickness * (1.0 + (hem_layers - 1.0) * hem)


def shell(points, pattern, thickness, hem_layers=HEM_LAYERS):
    """A sheet thickened about its middle: two offset skins joined by a rim along the free edges. The hem band takes
    hem_layers layers: three for a double-folded hem, under one for a rug's binding, lower than its pile."""
    half = half_thickness(pattern, thickness, hem_layers)
    normals = vertex_normals(points, pattern.quads)
    count = pattern.count
    vertices = numpy.concatenate([points + normals * half[:, None], points - normals * half[:, None]])
    rim = boundary_edges(pattern.quads)
    faces = numpy.concatenate([pattern.quads, (pattern.quads + count)[:, ::-1],
                               numpy.column_stack([rim[:, 1], rim[:, 0], rim[:, 0] + count, rim[:, 1] + count])])
    return vertices, faces, rim


PIPING_SIDES = 8


def piping(points, loop, radius):
    """A cord sewn into a seam: a closed tube of radius along the seam loop, its section turned to face away from the
    middle of the cover. Returns vertices, quads and per-corner UVs along the cord."""
    path = points[loop]
    centre = points.mean(axis=0)
    tangent = numpy.roll(path, -1, axis=0) - numpy.roll(path, 1, axis=0)
    tangent /= numpy.maximum(numpy.linalg.norm(tangent, axis=1), 1e-12)[:, None]
    outward = path - centre
    outward -= (outward * tangent).sum(axis=1)[:, None] * tangent
    outward /= numpy.maximum(numpy.linalg.norm(outward, axis=1), 1e-12)[:, None]
    binormal = numpy.cross(tangent, outward)
    angles = numpy.linspace(0.0, 2.0 * numpy.pi, PIPING_SIDES, endpoint=False)
    rings = path[:, None, :] + radius * (numpy.cos(angles)[None, :, None] * outward[:, None, :] + numpy.sin(angles)[None, :, None] * binormal[:, None, :])
    count = len(loop)
    ring = numpy.arange(count)[:, None] * PIPING_SIDES
    side = numpy.arange(PIPING_SIDES)[None, :]
    following = (numpy.arange(count)[:, None] + 1) % count * PIPING_SIDES
    quads = numpy.stack([ring + side, following + side, following + (side + 1) % PIPING_SIDES, ring + (side + 1) % PIPING_SIDES], axis=2).reshape(-1, 4)
    along = numpy.concatenate([[0.0], numpy.cumsum(numpy.linalg.norm(numpy.diff(path, axis=0), axis=1))])
    step = numpy.linalg.norm(path[0] - path[-1])
    lengths = numpy.concatenate([along, [along[-1] + step]])
    around = 2.0 * numpy.pi * radius / PIPING_SIDES
    corner_u = numpy.stack([lengths[:-1, None].repeat(PIPING_SIDES, 1), lengths[1:, None].repeat(PIPING_SIDES, 1),
                            lengths[1:, None].repeat(PIPING_SIDES, 1), lengths[:-1, None].repeat(PIPING_SIDES, 1)], axis=2).reshape(-1, 4)
    corner_v = numpy.stack([side, side, side + 1, side + 1], axis=2).repeat(count, 0).reshape(-1, 4) * around
    return rings.reshape(-1, 3), quads, numpy.stack([corner_u, corner_v], axis=2)


def bake_layout(weave_uvs, halves):
    """The weave UVs scaled into the unit square without overlap: the front skin left, the back skin right."""
    low = weave_uvs.reshape(-1, 2).min(axis=0)
    span = float((weave_uvs.reshape(-1, 2).max(axis=0) - low).max()) or 1.0
    width = (1.0 - (halves + 1) * BAKE_MARGIN) / halves
    return lambda uvs, slot: (uvs - low) / span * width + numpy.array([BAKE_MARGIN + slot * (width + BAKE_MARGIN), BAKE_MARGIN])


def write_uvs(mesh, name, corners):
    layer = mesh.uv_layers.new(name=name)
    layer.uv.foreach_set("vector", corners.astype(numpy.float32).ravel())
    return layer


def build_mesh(name, points, pattern, thickness, closed, cord=0.0, hem_layers=HEM_LAYERS):
    """The cloth mesh: the pattern's quads at the settled points, thickened unless the cover is closed (a cushion),
    with a piping cord of radius cord along a closed cover's seam."""
    if closed:
        vertices, faces, rim = points, pattern.quads, numpy.zeros((0, 2), dtype=numpy.int64)
    else:
        vertices, faces, rim = shell(points, pattern, thickness, hem_layers)
    cord_uvs = numpy.zeros((0, 4, 2))
    if closed and cord > 0.0 and "seam" in pattern.loops:
        tube, tube_quads, cord_uvs = piping(points, pattern.loops["seam"], cord)
        faces = numpy.concatenate([faces, tube_quads + len(vertices)])
        vertices = numpy.concatenate([vertices, tube])
    centre = vertices.mean(axis=0)
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(vertices))
    mesh.vertices.foreach_set("co", (vertices - centre).astype(numpy.float32).ravel())
    mesh.loops.add(faces.size)
    mesh.polygons.add(len(faces))
    mesh.loops.foreach_set("vertex_index", faces.ravel().astype(numpy.int32))
    mesh.polygons.foreach_set("loop_start", numpy.arange(0, faces.size, 4, dtype=numpy.int32))
    mesh.polygons.foreach_set("loop_total", numpy.full(len(faces), 4, dtype=numpy.int32))
    mesh.polygons.foreach_set("use_smooth", numpy.ones(len(faces), dtype=bool))
    mesh.update(calc_edges=True)
    quads = len(pattern.quads)
    weave = pattern.uvs
    rim_uvs = numpy.stack([pattern.rest[rim[:, 1]], pattern.rest[rim[:, 0]], pattern.rest[rim[:, 0]], pattern.rest[rim[:, 1]]], axis=1)
    if closed:
        layout = bake_layout(weave, 2)
        bake = numpy.concatenate([layout(weave, 0), bake_layout(cord_uvs, 2)(cord_uvs, 1) if len(cord_uvs) else cord_uvs])
        weave_all = numpy.concatenate([weave, cord_uvs])
    else:
        layout = bake_layout(weave, 2)
        weave_all = numpy.concatenate([weave, weave[:, ::-1], rim_uvs])
        bake = numpy.concatenate([layout(weave, 0), layout(weave[:, ::-1], 1), layout(rim_uvs, 0)])
    write_uvs(mesh, WEAVE_UV, weave_all)
    write_uvs(mesh, BAKE_UV, bake)
    mesh.uv_layers.active = mesh.uv_layers[WEAVE_UV]
    mesh.uv_layers[WEAVE_UV].active_render = True
    edge = numpy.clip(1.0 - edge_distance(pattern) / EDGE_REACH, 0.0, 1.0)
    values = numpy.concatenate([edge, numpy.zeros(len(vertices) - len(edge))]) if closed else numpy.concatenate([edge, edge])
    attribute = mesh.attributes.new(EDGE_ATTRIBUTE, "FLOAT", "POINT")
    attribute.data.foreach_set("value", values.astype(numpy.float32))
    consistent_normals(mesh)
    return mesh, centre, quads


def consistent_normals(mesh):
    work = bmesh.new()
    work.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(work, faces=work.faces)
    work.to_mesh(mesh)
    work.free()
    mesh.update()


def is_closed(mesh):
    """Every edge has exactly two faces: a closed shell that bakes and exports without open borders."""
    work = bmesh.new()
    work.from_mesh(mesh)
    closed = all(len(edge.link_faces) == 2 for edge in work.edges)
    work.free()
    return closed
