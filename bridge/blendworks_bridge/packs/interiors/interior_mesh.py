"""Mesh pieces for interior builders: prisms, wall rings, boxes, booleans with cutters, metre UVs and material slots."""

import json

import bmesh
import bpy
from mathutils import Vector

from ..modelling.commands.modifiers import apply_modifiers
from ...core.errors import failed
from ...core.topology import manifold_report
from ...core.util import check_vertex_cap, link_object, require_free_name

MERGE = 1e-5
HORIZONTAL = 0.9


class Builder:
    """A bmesh that welds equal points, so separately added faces close into one solid."""

    def __init__(self):
        self.bm = bmesh.new()
        self.points = {}
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.slot = {}

    def vertex(self, point):
        found = tuple(round(value / MERGE) for value in point)
        if found not in self.points:
            self.points[found] = self.bm.verts.new(point)
        return self.points[found]

    def face(self, points, material=0, uvs=None):
        verts = []
        for point in points:
            vert = self.vertex(point)
            if vert not in verts:
                verts.append(vert)
        if len(verts) < 3:
            return None
        try:
            face = self.bm.faces.new(verts)
        except ValueError:
            return None
        face.material_index = material
        if uvs is not None and len(uvs) == len(face.loops):
            for loop, uv in zip(face.loops, uvs):
                loop[self.uv].uv = uv
        return face

    def prism(self, loop, z0, z1, material=0):
        self.face([(x, y, z1) for x, y in loop], material)
        self.face([(x, y, z0) for x, y in reversed(loop)], material)
        for index, (ax, ay) in enumerate(loop):
            bx, by = loop[(index + 1) % len(loop)]
            self.face([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)], material)

    def ring(self, outer, clear, z0, z1, material=0):
        count = len(outer)
        for index in range(count):
            following = (index + 1) % count
            o0, o1, c0, c1 = outer[index], outer[following], clear[index], clear[following]
            self.face([(*o0, z1), (*o1, z1), (*c1, z1), (*c0, z1)], material)
            self.face([(*c0, z0), (*c1, z0), (*o1, z0), (*o0, z0)], material)
            self.face([(*o0, z0), (*o1, z0), (*o1, z1), (*o0, z1)], material)
            self.face([(*c1, z0), (*c0, z0), (*c0, z1), (*c1, z1)], material)

    def box(self, centre, axes, half, material=0):
        centre = Vector(centre)
        u, v, w = (Vector(axis) * size for axis, size in zip(axes, half))
        corners = [centre + su * u + sv * v + sw * w for sw in (-1, 1) for sv in (-1, 1) for su in (-1, 1)]
        for a, b, c, d in ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)):
            self.face([corners[a], corners[b], corners[c], corners[d]], material)

    def to_object(self, ctx, name, materials=()):
        require_free_name(name)
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        check_vertex_cap(len(self.bm.verts))
        mesh = bpy.data.meshes.new(name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        obj = link_object(ctx, name, mesh)
        for material in materials:
            mesh.materials.append(material)
        return obj


def cut(ctx, obj, cutters, operation="DIFFERENCE"):
    """Apply one boolean with every cutter at once; the manifold solver first, the exact one when it leaves holes."""
    if not cutters:
        return
    collection = bpy.data.collections.new(f"{obj.name}_cutters")
    for cutter in cutters:
        collection.objects.link(cutter)
    try:
        for solver in ("MANIFOLD", "EXACT"):
            keep = obj.data.copy()
            modifier = obj.modifiers.new(name="Interior Boolean", type="BOOLEAN")
            modifier.operation = operation
            modifier.operand_type = "COLLECTION"
            modifier.collection = collection
            modifier.solver = solver
            apply_modifiers(ctx, obj, [modifier.name])
            if closed(obj.data):
                bpy.data.meshes.remove(keep)
                return
            obj.data, old = keep, obj.data
            bpy.data.meshes.remove(old)
        raise failed(f"{obj.name}: the boolean leaves the mesh open")
    finally:
        for cutter in cutters:
            mesh = cutter.data
            bpy.data.objects.remove(cutter)
            if mesh.users == 0:
                bpy.data.meshes.remove(mesh)
        bpy.data.collections.remove(collection)
        ctx.view_layer.update()


def closed(mesh):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        return manifold_report(bm)["manifold"]
    finally:
        bm.free()


def weld(obj, distance=MERGE):
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=distance)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=distance)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(obj.data)
    finally:
        bm.free()


def metre_uvs(mesh):
    """UVs in metres: along the wall and up on vertical faces, plan x and y on horizontal ones."""
    layer = mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")
    for polygon in mesh.polygons:
        normal = polygon.normal
        tangent = Vector((-normal.y, normal.x, 0.0))
        horizontal = abs(normal.z) >= HORIZONTAL or tangent.length < 1e-6
        if not horizontal:
            tangent.normalize()
        for index in polygon.loop_indices:
            point = mesh.vertices[mesh.loops[index].vertex_index].co
            layer.data[index].uv = (point.x, point.y) if horizontal else (point.x * tangent.x + point.y * tangent.y, point.z)


def metre_uvs_keep(mesh):
    """Metre UVs on every face that has none yet; faces given their own UVs, such as panes, keep them."""
    layer = mesh.uv_layers.get("UVMap")
    kept = {}
    if layer is not None:
        for polygon in mesh.polygons:
            values = [tuple(layer.data[index].uv) for index in polygon.loop_indices]
            if any(abs(u) + abs(v) > 0.0 for u, v in values):
                kept[polygon.index] = values
    metre_uvs(mesh)
    layer = mesh.uv_layers["UVMap"]
    for polygon_index, values in kept.items():
        for index, value in zip(mesh.polygons[polygon_index].loop_indices, values):
            layer.data[index].uv = value


def face_up(mesh):
    """Turn every face of an open, flat mesh so its normal points up."""
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        down = [face for face in bm.faces if face.normal.z < 0.0]
        if down:
            bmesh.ops.reverse_faces(bm, faces=down)
        bm.to_mesh(mesh)
    finally:
        bm.free()


def store(obj, key, data):
    obj[key] = json.dumps(data, sort_keys=True)


def stored(obj, key):
    if obj is None or key not in obj:
        return None
    return json.loads(obj[key])
