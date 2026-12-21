import bmesh
import bpy

from ...core.edge_order import canonical_edges
from ...core.errors import bad_args, failed
from ...core.meshdata import MeshData
from ...core.topology import mesh_report
from ...core.util import check_vertex_cap, mesh_counts


def add_modifier(ctx, obj, kind, settings, apply):
    modifier = obj.modifiers.new(name=kind.title(), type=kind)
    for key, value in settings.items():
        setattr(modifier, key, value)
    return finish_modifier(ctx, obj, modifier, kind, apply)


def finish_modifier(ctx, obj, modifier, kind, apply):
    name = modifier.name
    if apply:
        apply_modifiers(ctx, obj, [name])
        check_vertex_cap(len(obj.data.vertices))
        return {"name": obj.name, "modifier": name, "applied": True, "mesh": mesh_counts(obj.data)}
    evaluated = evaluated_counts(ctx, obj)
    if evaluated["faces"] == 0 and len(obj.data.polygons) > 0:
        raise failed(f"the {kind.lower()} modifier leaves {obj.name} with no faces")
    check_vertex_cap(evaluated["vertices"])
    return {"name": obj.name, "modifier": name, "applied": False, "mesh": mesh_counts(obj.data), "evaluated_mesh": evaluated}


def evaluated_counts(ctx, obj):
    evaluated = obj.evaluated_get(ctx.depsgraph())
    mesh = evaluated.to_mesh()
    try:
        return mesh_counts(mesh)
    finally:
        evaluated.to_mesh_clear()


def apply_modifiers(ctx, obj, names):
    if obj.data.users > 1:
        raise bad_args(f"{obj.name} shares its mesh with other objects; duplicate it without linking first")
    if obj.data.shape_keys is not None:
        raise bad_args(f"{obj.name} has shape keys; modifiers cannot be applied to it")
    shown = {modifier.name: modifier.show_viewport for modifier in obj.modifiers}
    for modifier in obj.modifiers:
        modifier.show_viewport = modifier.name in names
    try:
        evaluated = obj.evaluated_get(ctx.depsgraph())
        result = bpy.data.meshes.new_from_object(evaluated)
    finally:
        for modifier in obj.modifiers:
            modifier.show_viewport = shown[modifier.name]
    try:
        if len(result.polygons) == 0 and len(obj.data.polygons) > 0:
            raise failed(f"applying {', '.join(names)} leaves {obj.name} with no faces")
        check_vertex_cap(len(result.vertices))
        replace_geometry(obj, result)
    finally:
        bpy.data.meshes.remove(result)
    for name in names:
        obj.modifiers.remove(obj.modifiers[name])


def replace_geometry(obj, source):
    canonical_edges(source)
    bm = bmesh.new()
    try:
        bm.from_mesh(source)
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    obj.data.materials.clear()
    for material in source.materials:
        obj.data.materials.append(material)
    drop_unused_empty_slots(obj.data)
    obj.data.update()


def drop_unused_empty_slots(mesh):
    used = {polygon.material_index for polygon in mesh.polygons}
    while len(mesh.materials) > 0 and mesh.materials[len(mesh.materials) - 1] is None and len(mesh.materials) - 1 not in used:
        mesh.materials.pop(index=len(mesh.materials) - 1)


def evaluated_report(ctx, obj):
    evaluated = obj.evaluated_get(ctx.depsgraph())
    mesh = bpy.data.meshes.new_from_object(evaluated)
    try:
        return mesh_report(mesh)
    finally:
        bpy.data.meshes.remove(mesh)


def union_of_cutters(ctx, cutters):
    merged = MeshData()
    for cutter in cutters:
        mesh = bpy.data.meshes.new_from_object(cutter.evaluated_get(ctx.depsgraph()))
        try:
            merged.append(MeshData.from_mesh(mesh), cutter.matrix_world)
        finally:
            bpy.data.meshes.remove(mesh)
    mesh = bpy.data.meshes.new("Cutters")
    merged.to_mesh(mesh)
    stand_in = bpy.data.objects.new("Cutters", mesh)
    ctx.scene.collection.objects.link(stand_in)
    return stand_in


def remove_stand_in(stand_in):
    mesh = stand_in.data
    bpy.data.objects.remove(stand_in)
    bpy.data.meshes.remove(mesh)


def dispose_cutters(ctx, cutters, action):
    for cutter in cutters:
        if action == "hide":
            cutter.hide_set(True, view_layer=ctx.view_layer)
            cutter.hide_render = True
        elif action == "delete":
            data = cutter.data
            bpy.data.objects.remove(cutter)
            if data.users == 0:
                bpy.data.meshes.remove(data)
