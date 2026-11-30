import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from ..modelling.commands.modifiers import apply_modifiers
from ...core.errors import failed
from ...core.topology import manifold_report

LOFT_UV_SHARE = 0.98
SOLVERS = ("MANIFOLD", "EXACT")


def ring_points(radius, segments, phase=0.0):
    return [(radius * math.cos(phase + 2.0 * math.pi * k / segments), radius * math.sin(phase + 2.0 * math.pi * k / segments)) for k in range(segments)]


def revolve(profile, segments, phase=0.0):
    bm = bmesh.new()
    rings = []
    for radius, height in profile:
        if radius <= 1e-9:
            rings.append([bm.verts.new((0.0, 0.0, height))])
        else:
            rings.append([bm.verts.new((x, y, height)) for x, y in ring_points(radius, segments, phase)])
    for lower, upper in zip(rings, rings[1:]):
        for k in range(segments):
            a, b = k, (k + 1) % segments
            if len(lower) == 1 and len(upper) == 1:
                continue
            if len(lower) == 1:
                bm.faces.new((lower[0], upper[b], upper[a]))
            elif len(upper) == 1:
                bm.faces.new((lower[a], lower[b], upper[0]))
            else:
                bm.faces.new((lower[a], lower[b], upper[b], upper[a]))
    if len(rings[0]) > 1:
        bm.faces.new(list(reversed(rings[0])))
    if len(rings[-1]) > 1:
        bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def tube(inner, outer, low, high, segments, phase=0.0):
    bm = bmesh.new()
    loops = [[bm.verts.new((x, y, z)) for x, y in ring_points(radius, segments, phase)] for radius, z in ((outer, low), (outer, high), (inner, high), (inner, low))]
    for index in range(4):
        first, second = loops[index], loops[(index + 1) % 4]
        for k in range(segments):
            a, b = k, (k + 1) % segments
            bm.faces.new((first[a], first[b], second[b], second[a]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def prism(outline, low, high):
    bm = bmesh.new()
    bottom = [bm.verts.new((x, y, low)) for x, y in outline]
    top = [bm.verts.new((x, y, high)) for x, y in outline]
    count = len(outline)
    for k in range(count):
        a, b = k, (k + 1) % count
        bm.faces.new((bottom[a], bottom[b], top[b], top[a]))
    bm.faces.new(list(reversed(bottom)))
    bm.faces.new(top)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def loft(sections, closed=False):
    bm = bmesh.new()
    layer = bm.loops.layers.uv.new("UVMap")
    rings = [[bm.verts.new(point) for point in section] for section in sections]
    count = len(sections[0])
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    span = max(len(pairs), 1)
    for index, (first, second) in enumerate(pairs):
        for k in range(count):
            a, b = k, (k + 1) % count
            face = bm.faces.new((first[a], first[b], second[b], second[a]))
            corners = ((index / span, k / count), (index / span, (k + 1) / count), ((index + 1) / span, (k + 1) / count), ((index + 1) / span, k / count))
            for loop, uv in zip(face.loops, corners):
                loop[layer].uv = (uv[0] * LOFT_UV_SHARE, uv[1] * LOFT_UV_SHARE)
    if not closed:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def box(low, high):
    (x0, y0, z0), (x1, y1, z1) = low, high
    return prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1)


def rounded_rectangle(width, depth, radius, steps=4):
    radius = min(radius, width / 2.0 - 1e-6, depth / 2.0 - 1e-6)
    points = []
    corners = ((width / 2 - radius, depth / 2 - radius, 0.0), (-width / 2 + radius, depth / 2 - radius, 90.0),
               (-width / 2 + radius, -depth / 2 + radius, 180.0), (width / 2 - radius, -depth / 2 + radius, 270.0))
    for cx, cy, start in corners:
        for k in range(steps + 1):
            angle = math.radians(start + 90.0 * k / steps)
            points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return points


def stadium(length, radius, steps=8):
    points = []
    for cx, start in ((length / 2.0, -90.0), (-length / 2.0, 90.0)):
        for k in range(steps + 1):
            angle = math.radians(start + 180.0 * k / steps)
            points.append((cx + radius * math.cos(angle), radius * math.sin(angle)))
    return points


def hull(points):
    points = sorted(set(points))

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for point in points:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], point) <= 0:
            lower.pop()
        lower.append(point)
    for point in reversed(points):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], point) <= 0:
            upper.pop()
        upper.append(point)
    return lower[:-1] + upper[:-1]


def transformed(bm, matrix):
    bmesh.ops.transform(bm, matrix=matrix, verts=bm.verts)
    return bm


def along_x():
    return Matrix.Rotation(math.radians(90.0), 4, "Y")


def merged(parts):
    mesh = bpy.data.meshes.new("merge")
    bm = bmesh.new()
    for part in parts:
        part.to_mesh(mesh)
        bm.from_mesh(mesh)
        part.free()
    bpy.data.meshes.remove(mesh)
    return bm


def new_object(ctx, name, bm, parent=None, smooth_angle=35.0):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    ctx.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    shade(mesh, smooth_angle)
    return obj


def shade(mesh, smooth_angle):
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    limit = math.radians(smooth_angle)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    for edge in bm.edges:
        edge.smooth = not (edge.is_manifold and edge.calc_face_angle(0.0) > limit) and edge.is_manifold
    bm.to_mesh(mesh)
    bm.free()


def linked_copy(ctx, name, source, parent=None):
    obj = bpy.data.objects.new(name, source.data)
    ctx.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def is_closed(mesh):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        return manifold_report(bm)["manifold"]
    finally:
        bm.free()


def cutter_objects(ctx, bms):
    objects = []
    for index, bm in enumerate(bms):
        mesh = bpy.data.meshes.new(f"cutter_{index}")
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(mesh.name, mesh)
        objects.append(obj)
    return objects


def boolean(ctx, obj, bms, operation="DIFFERENCE"):
    if not bms:
        return obj
    cutters = cutter_objects(ctx, bms)
    ctx.view_layer.update()
    for cutter in cutters:
        cutter.matrix_world = obj.matrix_world.copy()
    collection = bpy.data.collections.new(f"{obj.name}_operands")
    for cutter in cutters:
        collection.objects.link(cutter)
    try:
        for solver in SOLVERS:
            keep = obj.data.copy()
            modifier = obj.modifiers.new(name="Engine Boolean", type="BOOLEAN")
            modifier.operation = operation
            modifier.operand_type = "COLLECTION"
            modifier.collection = collection
            modifier.solver = solver
            apply_modifiers(ctx, obj, [modifier.name])
            if is_closed(obj.data) and len(obj.data.polygons) > 0:
                bpy.data.meshes.remove(keep)
                return obj
            obj.data, old = keep, obj.data
            bpy.data.meshes.remove(old)
        raise failed(f"{obj.name}: the boolean leaves the mesh open")
    finally:
        for cutter in cutters:
            mesh = cutter.data
            bpy.data.objects.remove(cutter)
            bpy.data.meshes.remove(mesh)
        bpy.data.collections.remove(collection)


def solid(ctx, name, base, unions=(), cuts=(), parent=None, smooth_angle=35.0):
    obj = new_object(ctx, name, base, parent, smooth_angle)
    boolean(ctx, obj, list(unions), "UNION")
    boolean(ctx, obj, list(cuts), "DIFFERENCE")
    shade(obj.data, smooth_angle)
    return obj


def frame(origin, x_axis, z_axis):
    x = Vector(x_axis).normalized()
    z = Vector(z_axis).normalized()
    y = z.cross(x)
    matrix = Matrix((x, y, z)).transposed().to_4x4()
    matrix.translation = Vector(origin)
    return matrix


def path_frames(points):
    points = [Vector(point) for point in points]
    tangents = []
    for index in range(len(points)):
        before = points[max(index - 1, 0)]
        after = points[min(index + 1, len(points) - 1)]
        tangents.append((after - before).normalized())
    seed = Vector((0.0, 0.0, 1.0)) if abs(tangents[0].z) < 0.9 else Vector((1.0, 0.0, 0.0))
    normal = (seed - tangents[0] * seed.dot(tangents[0])).normalized()
    frames = []
    for index, tangent in enumerate(tangents):
        if index > 0:
            normal = (normal - tangent * normal.dot(tangent)).normalized()
        frames.append((points[index], tangent, normal, tangent.cross(normal)))
    return frames


def pipe(points, radius, segments=16, radii=None):
    sections = []
    for index, (point, tangent, normal, binormal) in enumerate(path_frames(points)):
        size = radius if radii is None else radii[index]
        sections.append([tuple(point + (normal * math.cos(2.0 * math.pi * k / segments) + binormal * math.sin(2.0 * math.pi * k / segments)) * size)
                         for k in range(segments)])
    return loft(sections)


def smooth_path(points, steps=6):
    points = [Vector(point) for point in points]
    if len(points) < 3:
        return [tuple(point) for point in points]
    out = [points[0]]
    for index in range(1, len(points) - 1):
        before, corner, after = points[index - 1], points[index], points[index + 1]
        start = corner + (before - corner) * 0.5
        end = corner + (after - corner) * 0.5
        for k in range(steps + 1):
            t = k / steps
            out.append(start * (1 - t) ** 2 + corner * 2 * t * (1 - t) + end * t ** 2)
    out.append(points[-1])
    return [tuple(point) for point in out]


def clip(bm, point, normal):
    geometry = bm.verts[:] + bm.edges[:] + bm.faces[:]
    result = bmesh.ops.bisect_plane(bm, geom=geometry, plane_co=point, plane_no=normal, clear_outer=True)
    cut_edges = [item for item in result["geom_cut"] if isinstance(item, bmesh.types.BMEdge)]
    bmesh.ops.holes_fill(bm, edges=cut_edges, sides=0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm
