import math

import json

import bmesh
import bpy
from mathutils import Matrix, Vector

from ....core.errors import bad_args
from ....core.registry import command
from ....core.schema import array, number, ref, string
from ..glass_calls import run
from ....core.topology import manifold_report
from ..glass_body import SEGMENTS
from ..glass_piece import load, piece_object, rebuild
from ....core.limits import FRACTION
from ....core.limits_parts_more import TRIANGLE_BUDGET
from ..limits_glass import LEAST_EXPORT_TRIANGLES

LOD_RATIOS = [0.5, 0.25]
LEAST_SEGMENTS = 24
LEVELS_SOURCE = "each level is the piece rebuilt from its recorded process with fewer segments round the axis, so every level stays a closed volume with the same cuts, instead of a decimated copy that tears at sharp cut edges"
REFERENCE_THICKNESS = 0.003
EXPORT_SOURCE = "glTF 2.0 with KHR_materials_transmission, _ior and _volume: game engines read glass as a transmissive PBR surface; the body's oxide absorption goes along as the volume attenuation"


def glass_node(material):
    return next((node for node in material.node_tree.nodes if node.bl_idname == "ShaderNodeBsdfGlass"), None) if material and material.use_nodes else None


def principled_copy(material):
    name = f"{material.name}_pbr"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    copy = bpy.data.materials.new(name)
    copy.use_nodes = True
    tree = copy.node_tree
    shader = tree.nodes.get("Principled BSDF")
    glass = glass_node(material)
    if glass is not None:
        absorption = material.get("glass_absorption", [0.0, 0.0, 0.0])
        shader.inputs["Base Color"].default_value = [math.exp(-value * REFERENCE_THICKNESS) for value in absorption] + [1.0]
        shader.inputs["Transmission Weight"].default_value = 1.0
        shader.inputs["IOR"].default_value = max(glass.inputs["IOR"].default_value, 1.0)
        shader.inputs["Roughness"].default_value = glass.inputs["Roughness"].default_value
        volume = tree.nodes.new("ShaderNodeVolumeAbsorption")
        largest = max(max(absorption), 1e-9)
        volume.inputs["Color"].default_value = [1.0 - value / largest for value in absorption] + [1.0]
        volume.inputs["Density"].default_value = largest
        tree.links.new(volume.outputs[0], tree.nodes.get("Material Output").inputs["Volume"])
    else:
        shader.inputs["Base Color"].default_value = [0.93, 0.93, 0.91, 1.0]
        shader.inputs["Roughness"].default_value = 0.3
    return copy


def joined_copy(ctx, obj, name):
    parts = [obj] + [child for child in obj.children if child.type == "MESH"]
    copies = []
    for part in parts:
        copy = part.copy()
        copy.data = part.data.copy()
        copy.data.materials.clear()
        for material in part.data.materials:
            copy.data.materials.append(principled_copy(material))
        ctx.scene.collection.objects.link(copy)
        copy.parent = None
        copy.matrix_world = part.matrix_world.copy()
        copies.append(copy)
    with bpy.context.temp_override(active_object=copies[0], selected_editable_objects=copies, selected_objects=copies):
        bpy.ops.object.join()
    joined = copies[0]
    joined.name = name
    joined.data.name = name
    return bottom_centred(joined)


def bottom_centred(obj):
    corners = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    base = Vector(((min(c.x for c in corners) + max(c.x for c in corners)) / 2.0, (min(c.y for c in corners) + max(c.y for c in corners)) / 2.0, min(c.z for c in corners)))
    world = obj.matrix_world.copy()
    obj.data.transform(world)
    obj.data.transform(Matrix.Translation(-base))
    obj.matrix_world = Matrix.Translation(base)
    return obj


def triangles(obj):
    return sum(len(polygon.vertices) - 2 for polygon in obj.data.polygons)


def level_build(ctx, piece, name, segments):
    rebuild(ctx, name, json.loads(json.dumps(piece)), segments)
    return bpy.data.objects[name]


def removed(obj):
    for child in list(obj.children):
        mesh = child.data
        bpy.data.objects.remove(child, do_unlink=True)
        bpy.data.meshes.remove(mesh)
    mesh = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(mesh)


def closed_mesh(obj):
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        return manifold_report(bm)["manifold"]
    finally:
        bm.free()


@command(
    "glass_export",
    "Export a glass piece as a game asset: body, layers and canes joined with transmissive PBR glass, closed LODs rebuilt with fewer segments, .glb files and a spec.",
    {
        "name": ref(string("Glass piece to export."), "object"),
        "path": string("Path of the .glb inside the workspace."),
        "triangles": number("Triangle target of LOD0: the piece is rebuilt with fewer segments round its axis to come near it (at least 24 segments).", LEAST_EXPORT_TRIANGLES, TRIANGLE_BUDGET, 60000.0),
        "ratios": array(number("Triangle share of the level against LOD0.", None, FRACTION, None, 0.0), "Triangle share of each LOD after LOD0.", 1, 4, LOD_RATIOS),
    },
    ["name", "path"],
    slow=True,
    family="export",
    intents=("export the glass as a game asset", "export the vase to glb with LODs"),
    nearest=(("export", "to write a scene as it is"),),
)
def glass_export(ctx, args):
    obj = piece_object(args["name"])
    stem_name = f"{obj.name}_asset"
    names = [f"{stem_name}_LOD{level}" for level in range(len(args["ratios"]) + 1)]
    if any(name in bpy.data.objects for name in names):
        raise bad_args(f"{stem_name} levels already exist")
    piece = load(obj)
    full = sum(triangles(part) for part in [obj] + [child for child in obj.children if child.type == "MESH"])
    top = max(LEAST_SEGMENTS, min(SEGMENTS, int(SEGMENTS * args["triangles"] / max(full, 1))))
    stem, _, extension = args["path"].rpartition(".")
    levels = []
    for level, share in enumerate([1.0] + list(args["ratios"])):
        segments = max(LEAST_SEGMENTS, int(round(top * share)))
        source = level_build(ctx, piece, f"{obj.name}_level{level}", segments)
        joined = joined_copy(ctx, source, names[level])
        removed(source)
        path = args["path"] if level == 0 else f"{stem}_LOD{level}.{extension}"
        run(ctx, "export", path=path, names=[joined.name])
        levels.append({"name": joined.name, "file": path, "segments": segments, "triangles": triangles(joined), "closed": closed_mesh(joined)})
        joined.hide_set(True)
        joined.hide_render = True
    size = [round(float(value), 4) for value in bpy.data.objects[names[0]].dimensions]
    spec = {"name": f"{obj.name} game asset", "format": "glb", "size": {axis: [round(value * 0.98, 4), round(value * 1.02, 4)] for axis, value in zip("xyz", size)},
            "origin": "bottom-centre", "triangles": {"max": levels[0]["triangles"]}, "views": ["front", "three-quarter"]}
    return {"path": args["path"], "levels": levels, "source_triangles": full, "spec": spec}
