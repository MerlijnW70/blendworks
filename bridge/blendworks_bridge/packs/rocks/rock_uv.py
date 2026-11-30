"""UV islands of rocks: few, compact, at one texel density, packed to cover at least MIN_COVERAGE of the texture square.

A rock is unwrapped by projection along the six directions of its own principal axes, a box map in the rock's frame: each
face goes to the axis its normal is nearest, so a rock gives about six compact islands, each a convex patch seen from
outside (no overlaps) and no face stretched by more than sqrt(3); islands under MIN_ISLAND of the area join a neighbour,
every island is scaled to the mean texel density and the islands are packed by their bounding boxes, turned freely,
MARGIN apart, four pixels of a 1024 texture (the outline packers take seconds for a few islands, too slow for a fracture of many pieces).
"""
import numpy

from ..materials.texel import run_pack
from ..materials.uv_islands import UVGraph, equalize_density, merge_small_islands

MIN_ISLAND = 0.02
SIDE_FACING = 0.02
MARGIN = 0.004
MIN_COVERAGE = 0.35


def unwrap(view_layer, obj):
    """Unwrap a rock mesh into its active UV layer (made when missing) and pack it; returns its coverage."""
    mesh = obj.data
    if len(mesh.uv_layers) == 0:
        mesh.uv_layers.new(name="UVMap")
    project_box(mesh)
    graph = UVGraph(obj, mesh.uv_layers.active)
    merge_small_islands(graph, MIN_ISLAND)
    graph.write()
    graph = UVGraph(obj, mesh.uv_layers.active)
    equalize_density([graph])
    graph.write()
    run_pack(view_layer, [obj], MARGIN, True, True, "ANY", "AABB", "FRACTION")
    return coverage(mesh)


def project_box(mesh):
    """UVs by projection along the rock's principal axes (of its vertices' spread): each face onto the plane of the axis
    its normal is nearest, mirrored on the negative side so every island keeps the face's winding."""
    points = numpy.zeros(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", points)
    points = points.reshape(-1, 3)
    centred = points - points.mean(axis=0)
    _, vectors = numpy.linalg.eigh(centred.T @ centred)
    if numpy.linalg.det(vectors) < 0.0:
        vectors[:, 0] = -vectors[:, 0]
    local = centred @ vectors
    normals = numpy.zeros(len(mesh.polygons) * 3)
    mesh.polygons.foreach_get("normal", normals)
    facing = normals.reshape(-1, 3) @ vectors
    areas = numpy.zeros(len(mesh.polygons))
    mesh.polygons.foreach_get("area", areas)
    side = absorb_slivers(face_pairs(mesh), facing, areas)
    axis, sign = side // 2, numpy.where(side % 2 == 0, 1.0, -1.0)
    starts = numpy.zeros(len(mesh.polygons), dtype=numpy.int64)
    totals = numpy.zeros(len(mesh.polygons), dtype=numpy.int64)
    mesh.polygons.foreach_get("loop_start", starts)
    mesh.polygons.foreach_get("loop_total", totals)
    owner = numpy.repeat(numpy.arange(len(starts)), totals)
    corners = numpy.zeros(len(mesh.loops), dtype=numpy.int64)
    mesh.loops.foreach_get("vertex_index", corners)
    at = local[corners]
    first, second = (axis[owner] + 1) % 3, (axis[owner] + 2) % 3
    rows = numpy.arange(len(corners))
    uv = numpy.column_stack([at[rows, first] * sign[owner], at[rows, second]])
    mesh.uv_layers.active.uv.foreach_set("vector", uv.ravel())


def face_pairs(mesh):
    """Pairs of faces that share an edge."""
    keys = numpy.zeros(len(mesh.loops), dtype=numpy.int64)
    mesh.loops.foreach_get("edge_index", keys)
    starts = numpy.zeros(len(mesh.polygons), dtype=numpy.int64)
    totals = numpy.zeros(len(mesh.polygons), dtype=numpy.int64)
    mesh.polygons.foreach_get("loop_start", starts)
    mesh.polygons.foreach_get("loop_total", totals)
    owner = numpy.repeat(numpy.arange(len(starts)), totals)
    order = numpy.argsort(keys, kind="stable")
    keys, owner = keys[order], owner[order]
    same = numpy.nonzero(keys[1:] == keys[:-1])[0]
    return numpy.column_stack([owner[same], owner[same + 1]])


def components(pairs, side, count):
    """Connected groups of faces on the same side: a label per face."""
    parent = numpy.arange(count)

    def find(item):
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    for a, b in pairs[side[pairs[:, 0]] == side[pairs[:, 1]]].tolist():
        parent[find(a)] = find(b)
    return numpy.array([find(item) for item in range(count)])


def absorb_slivers(pairs, facing, areas, rounds=30):
    """The side (axis * 2, + 1 when negative) of each face: the axis its normal is nearest, then faces of groups under
    MIN_ISLAND of the area move, a ring at a time, to the side most of their neighbours in larger groups are on, where that
    side faces them by more than SIDE_FACING, so bands between sides do not break into slivers."""
    axis = numpy.argmax(numpy.abs(facing), axis=1)
    side = axis * 2 + (facing[numpy.arange(len(axis)), axis] < 0.0)
    signed = numpy.concatenate([facing, -facing], axis=1)[:, [0, 3, 1, 4, 2, 5]]
    for _ in range(rounds):
        labels = components(pairs, side, len(side))
        group_area = numpy.bincount(labels, weights=areas, minlength=len(side))
        small = group_area[labels] < MIN_ISLAND * areas.sum()
        if not small.any():
            break
        votes = numpy.zeros((len(side), 6))
        for ordered in (pairs, pairs[:, ::-1]):
            settled = ordered[~small[ordered[:, 1]]]
            numpy.add.at(votes, (settled[:, 0], side[settled[:, 1]]), 1.0)
        votes[signed < SIDE_FACING] = 0.0
        votes[numpy.arange(len(side)), side] = 0.0
        moving = small & (votes.max(axis=1) > 0.0)
        side = numpy.where(moving, numpy.argmax(votes, axis=1), side)
    return side


def loop_triangles(mesh):
    mesh.calc_loop_triangles()
    loops = numpy.zeros(len(mesh.loop_triangles) * 3, dtype=numpy.int64)
    mesh.loop_triangles.foreach_get("loops", loops)
    vertices = numpy.zeros(len(mesh.loop_triangles) * 3, dtype=numpy.int64)
    mesh.loop_triangles.foreach_get("vertices", vertices)
    return loops.reshape(-1, 3), vertices.reshape(-1, 3)


def uv_of(mesh):
    flat = numpy.zeros(len(mesh.loops) * 2)
    mesh.uv_layers.active.uv.foreach_get("vector", flat)
    return flat.reshape(-1, 2)


def coverage(mesh):
    """Share of the texture square covered by the mesh's UV triangles (the raster of uv_info)."""
    from ..materials.commands.uv import GRID, rasterize

    covered, _, _, _ = rasterize(mesh, mesh.uv_layers.active)
    return covered / (GRID * GRID)


def density_spread(obj):
    """Spread of the texel density over the triangles of a mesh: the coefficient of variation of the square root of UV area
    over world area, each triangle weighted by its world area."""
    mesh = obj.data
    loops, vertices = loop_triangles(mesh)
    uv = uv_of(mesh)[loops]
    points = numpy.zeros(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", points)
    world = points.reshape(-1, 3)[vertices]
    uv_area = 0.5 * numpy.abs((uv[:, 1, 0] - uv[:, 0, 0]) * (uv[:, 2, 1] - uv[:, 0, 1]) - (uv[:, 1, 1] - uv[:, 0, 1]) * (uv[:, 2, 0] - uv[:, 0, 0]))
    world_area = 0.5 * numpy.linalg.norm(numpy.cross(world[:, 1] - world[:, 0], world[:, 2] - world[:, 0]), axis=1)
    keep = world_area > 1e-12
    ratio = numpy.sqrt(uv_area[keep] / world_area[keep])
    weight = world_area[keep] / world_area[keep].sum()
    mean = float((ratio * weight).sum())
    return float(numpy.sqrt((weight * (ratio - mean) ** 2).sum()) / max(mean, 1e-300))
