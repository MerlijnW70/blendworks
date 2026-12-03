import bmesh
import bpy
import numpy
from mathutils import Vector

from ...core.errors import BridgeError
from ...core.meshdata import MeshData
from ..modelling.commands.clean import clean_object
from .wood_grain import frame_of, store_frame, write_grain
from .wood_joinery import cut, duplicate, remove, temporary

FAR = 4.0
MERGE = 0.00001
NEEDLE_AREA = 1e-12
FLATNESS = 1e-6
LOOSE_FLATNESS = 1e-4
SHORT_EDGE = 1e-4


def world_points(obj):
    coordinates = numpy.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", coordinates)
    matrix = numpy.array(obj.matrix_world)
    return coordinates.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]


def spans(objs, origin, directions, near=None, reach=None):
    points = numpy.concatenate([world_points(obj) for obj in objs])
    offsets = points - numpy.asarray(origin, dtype=float)
    if near is not None:
        offsets = offsets[numpy.linalg.norm(points - numpy.asarray(near, dtype=float), axis=1) <= reach]
    if not len(offsets):
        return None
    return [(float(values.min()), float(values.max())) for values in (offsets @ numpy.asarray(direction, dtype=float) for direction in directions)]


def solid(points2, origin, e1, e2, e3, low, high):
    data = MeshData()
    origin, e1, e2, e3 = Vector(origin), Vector(e1), Vector(e2), Vector(e3)
    if signed_area(points2) * e1.cross(e2).dot(e3) < 0.0:
        points2 = list(reversed(points2))
    rings = [[data.vertex(origin + e1 * u + e2 * v + e3 * level) for u, v in points2] for level in (low, high)]
    count = len(points2)
    data.face(list(reversed(rings[0])))
    data.face(rings[1])
    for k in range(count):
        n = (k + 1) % count
        data.face([rings[0][k], rings[0][n], rings[1][n], rings[1][k]])
    return data


def signed_area(points2):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points2, points2[1:] + points2[:1])) / 2.0


def block(origin, axes, ranges):
    (e1, e2, e3), ((a0, a1), (b0, b1), (c0, c1)) = axes, ranges
    return solid([(a0, b0), (a1, b0), (a1, b1), (a0, b1)], origin, e1, e2, e3, c0, c1)


def orthonormal(direction, hint=None):
    axis = Vector(direction).normalized()
    hint = Vector(hint) if hint is not None else axis.orthogonal()
    side = hint - axis * hint.dot(axis)
    if side.length < 1e-6:
        side = axis.orthogonal()
    side.normalize()
    return axis, side, axis.cross(side).normalized()


def beyond(point, normal, size=FAR):
    axis, side, other = orthonormal(normal)
    return block(point, (side, other, axis), ((-size, size), (-size, size), (0.0, size)))


def make(ctx, name, data):
    return temporary(ctx, name, data)


def near_copy(ctx, parts, name, zone):
    names = []
    for index, part in enumerate(parts):
        copy = duplicate(ctx, part, f"{name}_{index}")
        temporary(ctx, f"{name}_zone", zone)
        cut(ctx, copy.name, f"{name}_zone", operation="intersect", keep=False)
        if len(copy.data.vertices):
            names.append(copy.name)
        else:
            remove(copy.name)
    if not names:
        return None
    for other in names[1:]:
        cut(ctx, names[0], other, operation="union", keep=False)
    bpy.data.objects[names[0]].name = name
    return name


def refresh(part):
    write_grain(part)


def local_point(part, point):
    return [float(value) for value in part.matrix_world.inverted() @ Vector(point)]


def move_end(part, end, point):
    frame = frame_of(part)
    path = frame["path"]
    path[-1 if end == "end" else 0] = local_point(part, point)
    store_frame(part, frame)
    write_grain(part)


def end_axis(part, end):
    path = [part.matrix_world @ Vector(point) for point in frame_of(part)["path"]]
    if end == "start":
        path = list(reversed(path))
    return path[-1].copy(), (path[-1] - path[-2]).normalized()


def grain_of(part):
    path = [part.matrix_world @ Vector(point) for point in frame_of(part)["path"]]
    return (path[-1] - path[0]).normalized()


def up_of(part):
    frame = frame_of(part)
    up = part.matrix_world.to_3x3() @ Vector(frame["up"])
    grain = grain_of(part)
    return (up - grain * up.dot(grain)).normalized()


def centre_of(parts):
    points = numpy.concatenate([world_points(part) for part in parts])
    return Vector(tuple((points.min(axis=0) + points.max(axis=0)) / 2.0))


def clean_cut(ctx, target, cutter, operation="difference", keep=True):
    cut(ctx, target, cutter, operation=operation, keep=keep)
    obj = bpy.data.objects[target]
    for merge in (MERGE, 0.0):
        try:
            clean_object(obj, merge_distance=merge)
            break
        except BridgeError:
            continue
    flatten_needles(obj)


def flatten_needles(obj):
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        needles = needle_faces(bm)
        if not needles:
            return 0
        count = len(needles)
        short = list(dict.fromkeys(edge for face in needles for edge in face.edges if edge.calc_length() < SHORT_EDGE))
        if short:
            bmesh.ops.collapse(bm, edges=short, uvs=True)
            needles = needle_faces(bm)
        region = list(dict.fromkeys([other for face in needles for edge in face.edges for other in edge.link_faces] + needles))
        made = bmesh.ops.triangulate(bm, faces=region)["faces"]
        inside = set(made)
        inner = [edge for edge in dict.fromkeys(edge for face in made for edge in face.edges) if all(other in inside for other in edge.link_faces) and flat_hinge(edge)]
        bmesh.ops.beautify_fill(bm, faces=made, edges=inner)
        longest = [max(face.edges, key=lambda edge: edge.calc_length()) for face in needle_faces(bm)]
        turnable = [edge for edge in dict.fromkeys(longest) if len(edge.link_faces) == 2 and all(len(other.verts) == 3 for other in edge.link_faces) and flat_hinge(edge, LOOSE_FLATNESS)]
        if turnable:
            bmesh.ops.rotate_edges(bm, edges=turnable, use_ccw=False)
        left = len(needle_faces(bm))
        if left >= count or any(len(edge.link_faces) != 2 for edge in bm.edges):
            return len(needles)
        bm.to_mesh(obj.data)
        obj.data.update()
        return left
    finally:
        bm.free()


def needle_faces(bm):
    found = {}
    for loops in bm.calc_loop_triangles():
        a, b, c = (loop.vert.co for loop in loops)
        if (b - a).cross(c - a).length / 2.0 < NEEDLE_AREA:
            found[loops[0].face] = True
    return list(found)


def flat_hinge(edge, flatness=FLATNESS):
    corners = list(dict.fromkeys(vert for face in edge.link_faces for vert in face.verts))
    if len(corners) != 4:
        return False
    a, b, c, d = (vert.co for vert in corners)
    span = max((b - a).length, (c - a).length, (d - a).length, 1e-9)
    return abs((b - a).cross(c - a).dot(d - a)) <= flatness * span ** 3
