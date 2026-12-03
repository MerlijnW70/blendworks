import math

import bmesh
import bpy
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ...core.meshdata import MeshData
from ..modelling.shading import apply_shading
from .prop_build import make_object, run
from .prop_checks import Solid, pair_fit
from .prop_shapes import aligned, turned
from .wood_grain import frame_of

SEGMENTS = 48
SMOOTH_ANGLE = 35.0
SOLVER = "manifold"
WEDGE_PROUD = 0.02
HALF_SPACE = 0.4
CHAMFER = 0.001
APPROACH = 0.12
JOINTS_PROPERTY = "wood_joints"
JOINT_SOURCES = {
    "tapered": "reamed tapered socket and tenon, 6-12.8 degrees included (Galbert's reamer, Fine Woodworking; Veritas tapered tenon cutter)",
    "round": "round tenon in a bored socket, shoulderless or shouldered (Langsner, The Chairmaker's Workshop, 1997)",
    "through": "a part passing through a bored hole in another, glued (Windsor spindles through the arm rail)",
    "slot": "an open slot or bridle sawn and chopped to the member's thickness, the member glued and pinned in it (rockers in slotted legs; Moser and Shaker practice)",
    "square": "square mortise and tenon, tenon a third of the rail thickness (Joyce, The Technique of Furniture Making, 1970)",
    "wedge": "through-tenon split by a wedge across the host's grain so it spreads along the grain and cannot split the host (Galbert 2015; Alexander 1978)",
}


def world_axis(obj):
    frame = frame_of(obj)
    matrix = obj.matrix_world
    path = [matrix @ Vector(point) for point in frame["path"]]
    return path


def world_bvh(obj):
    matrix = obj.matrix_world
    verts = [matrix @ vertex.co for vertex in obj.data.vertices]
    polygons = [tuple(polygon.vertices) for polygon in obj.data.polygons]
    return BVHTree.FromPolygons(verts, polygons)


def crossings(tree, origin, direction, reach):
    hits, start, travelled = [], Vector(origin), 0.0
    while travelled < reach:
        location, normal, _, distance = tree.ray_cast(start, direction, reach - travelled)
        if location is None:
            break
        hits.append((location.copy(), normal.normalized()))
        travelled += distance + 1e-5
        start = location + direction * 1e-5
    return hits


def entry_and_exit(host, member, end):
    path = world_axis(member)
    if end == "start":
        path = list(reversed(path))
    lengths = [(b - a).length for a, b in zip(path, path[1:])]
    back = min(sum(lengths) * 0.5, APPROACH)
    origin, index = path[-1], len(path) - 1
    while index > 0 and back > 1e-9:
        step = lengths[index - 1]
        if step >= back:
            origin = path[index] + (path[index - 1] - path[index]) * (back / step)
            back = 0.0
        else:
            back -= step
            index -= 1
            origin = path[index]
    direction = (path[-1] - origin).normalized()
    hits = crossings(world_bvh(host), origin, direction, 3.0)
    if not hits:
        raise ValueError(f"{member.name}'s axis does not reach {host.name} at its {end}; move it so its {end} goes into {host.name}")
    return direction, hits


def share_along(obj, point):
    path = world_axis(obj)
    lengths = [(b - a).length for a, b in zip(path, path[1:])]
    total, best, travelled = sum(lengths), (math.inf, 0.0), 0.0
    for a, b, length in zip(path, path[1:], lengths):
        t = min(max((point - a).dot(b - a) / max(length * length, 1e-12), 0.0), 1.0)
        distance = (a + (b - a) * t - point).length
        if distance < best[0]:
            best = (distance, (travelled + t * length) / total)
        travelled += length
    return best[1]


def axis_hits_along(obj, origin, direction, reach):
    return [location for location, _ in crossings(world_bvh(obj), Vector(origin), Vector(direction).normalized(), reach)]


def axis_hits(host, member):
    path = world_axis(member)
    tree = world_bvh(host)
    for a, b in zip(path, path[1:]):
        hits = crossings(tree, a, (b - a).normalized(), (b - a).length)
        if hits:
            return (b - a).normalized(), hits
    raise ValueError(f"{member.name} does not pass through {host.name}")


def radius_at(obj, point, direction):
    section = frame_of(obj)["section"]
    t = share_along(obj, point)
    stations = section.get("stations") or []
    if section["kind"] == "turned":
        return section["diameter"] / 2.0 * float(numpy.interp(t, [s[0] for s in stations], [s[1] for s in stations]))
    if section["kind"] == "shaved" and section.get("shape") in ("round", "sculpted"):
        shares = [float(numpy.interp(t, [s[0] for s in stations], [s[k] for s in stations])) for k in (1, 2)] if stations else [1.0, 1.0]
        return min(section["width"] * shares[0], section["thickness"] * shares[1]) / 2.0
    return None


def cone(start, end, start_radius, end_radius):
    length = (Vector(end) - Vector(start)).length
    profile = [(0.0, 0.0), (start_radius, 0.0), (end_radius, length), (0.0, length)]
    return aligned(turned(profile, SEGMENTS, step=length + 1.0), start, end)


def basis(direction, hint):
    axis = Vector(direction).normalized()
    side = Vector(hint) - axis * Vector(hint).dot(axis)
    if side.length < 1e-6:
        side = axis.orthogonal()
    side.normalize()
    return axis, side, axis.cross(side)


def box(centre, axis, side, normal, along, across, through):
    data = MeshData()
    corners = []
    for a in (-1.0, 1.0):
        for b in (-1.0, 1.0):
            for c in (-1.0, 1.0):
                corners.append(Vector(centre) + axis * (along * (a + 1.0) / 2.0) + side * (across * b / 2.0) + normal * (through * c / 2.0))
    indices = [data.vertex(point) for point in corners]
    for face in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
        data.face([indices[i] for i in face])
    return data


def half_space(point, normal):
    axis, side, other = basis(normal, (1.0, 0.0, 0.0) if abs(Vector(normal).x) < 0.9 else (0.0, 1.0, 0.0))
    return box(Vector(point), axis, side, other, HALF_SPACE, HALF_SPACE * 2.0, HALF_SPACE * 2.0)


def wedge_prism(top, axis, spread, across, depth, width, length):
    data = MeshData()
    tip = Vector(top) - axis * depth
    points = [Vector(top) + spread * (width / 2.0) * s + across * (length / 2.0) * a for s in (-1.0, 1.0) for a in (-1.0, 1.0)]
    points = [point + axis * WEDGE_PROUD for point in points]
    points += [tip + spread * (width * 0.06) * s + across * (length / 2.0) * a for s in (-1.0, 1.0) for a in (-1.0, 1.0)]
    indices = [data.vertex(point) for point in points]
    for face in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
        data.face([indices[i] for i in face])
    return data


def temporary(ctx, name, data):
    if name in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)
    return make_object(ctx, name, data, None)


def duplicate(ctx, obj, name):
    remove(name)
    copy = obj.copy()
    copy.data = obj.data.copy()
    copy.name = name
    copy.parent = None
    copy.matrix_world = obj.matrix_world.copy()
    ctx.scene.collection.objects.link(copy)
    return copy


def cut(ctx, target, cutter, operation="difference", keep=True):
    run(ctx, "boolean", name=target, cutter=cutter, operation=operation, solver=SOLVER, cutter_action="keep" if keep else "delete", manifold=True, clean=False)
    reshade(bpy.data.objects[target])


def reshade(obj):
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        apply_shading(bm, "auto", SMOOTH_ANGLE)
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    obj.data.update()


def remove(name):
    if name in bpy.data.objects:
        mesh = bpy.data.objects[name].data
        bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)


def fit_of(host, member):
    gap, deepest = pair_fit(Solid(host), Solid(member))
    return {"gap": None if gap is None else round(gap, 6), "penetration": round(deepest, 6)}


def record(host, member, entry):
    for obj in (host, member):
        joints = list(obj.get(JOINTS_PROPERTY, "").split(";")) if obj.get(JOINTS_PROPERTY) else []
        joints.append(f"{entry['kind']}:{host.name}:{member.name}:{','.join(f'{v:.5f}' for v in entry['mouth'])}:{entry.get('radius', 0.0):.5f}")
        obj[JOINTS_PROPERTY] = ";".join(joints)


def grain_across(host, point, axis):
    frame = frame_of(host)
    path = [host.matrix_world @ Vector(p) for p in frame["path"]]
    nearest = min(range(len(path) - 1), key=lambda k: ((path[k] + path[k + 1]) / 2.0 - point).length)
    grain = (path[nearest + 1] - path[nearest]).normalized()
    grain = grain - axis * grain.dot(axis)
    if grain.length < 1e-6:
        grain = axis.orthogonal()
    return grain.normalized()


def ring_distance(points, mouths, radii):
    if not len(mouths):
        return numpy.full(len(points), numpy.inf)
    centre = numpy.linalg.norm(points[:, None, :] - numpy.asarray(mouths)[None, :, :], axis=2)
    return numpy.min(numpy.abs(centre - numpy.asarray(radii)[None, :]), axis=1)


def taper_end_radius(start_radius, length, included):
    return max(start_radius - length * math.tan(math.radians(included) / 2.0), start_radius * 0.35)
