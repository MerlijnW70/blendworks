import bpy
import numpy

from ...modelling.commands.modifiers import add_modifier

PANEL_ATTRIBUTE = "relief_panel"
MODELLED = 1
WALL = 2
GROUND = 3
COLLECTION = "__relief_operands"


def operand_mesh(name, verts, faces, uvs, kinds, uv_name):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(map(float, point)) for point in verts], [], [tuple(face) for face in faces])
    attribute = mesh.attributes.new(PANEL_ATTRIBUTE, "INT", "FACE")
    attribute.data.foreach_set("value", numpy.asarray(kinds, dtype=numpy.int32))
    layer = mesh.uv_layers.new(name=uv_name)
    corners = numpy.empty(len(mesh.loops), dtype=numpy.int32)
    mesh.loops.foreach_get("vertex_index", corners)
    layer.uv.foreach_set("vector", numpy.asarray(uvs, dtype=numpy.float32)[corners].ravel())
    return mesh


def apply_boolean(ctx, target, solids, operation):
    if not solids:
        return
    collection = bpy.data.collections.new(COLLECTION)
    ctx.scene.collection.children.link(collection)
    uv_name = target.data.uv_layers.active.name if target.data.uv_layers.active else "UVMap"
    made = []
    try:
        for index, (verts, faces, uvs, kinds) in enumerate(solids):
            obj = bpy.data.objects.new(f"{COLLECTION}{index}", operand_mesh(f"{COLLECTION}{index}", verts, faces, uvs, kinds, uv_name))
            obj.matrix_world = target.matrix_world.copy()
            collection.objects.link(obj)
            made.append(obj)
        slots = len(target.data.materials)
        add_modifier(ctx, target, "BOOLEAN", {"operation": operation, "solver": "MANIFOLD", "operand_type": "COLLECTION", "collection": collection,
                                              "material_mode": "INDEX"}, True)
        while len(target.data.materials) > slots:
            target.data.materials.pop()
    finally:
        for obj in made:
            mesh = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
        bpy.data.collections.remove(collection)


def panel_kinds(mesh):
    attribute = mesh.attributes.get(PANEL_ATTRIBUTE)
    kinds = numpy.zeros(len(mesh.polygons), dtype=numpy.int32)
    if attribute is not None:
        attribute.data.foreach_get("value", kinds)
    return kinds


def panel_flags(mesh):
    return panel_kinds(mesh) > 0


def panel_triangles(mesh):
    sizes = numpy.empty(len(mesh.polygons), dtype=numpy.int32)
    mesh.polygons.foreach_get("loop_total", sizes)
    return int((sizes - 2)[panel_flags(mesh)].sum())
