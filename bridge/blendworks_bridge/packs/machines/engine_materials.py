import bmesh
import bpy

from ...core.registry import COMMANDS
from ...core.schema import validate
from .machined import machined_faces

CAST_ALUMINIUM = {"metal": "aluminium", "finish": "cast", "scratch_direction": "around_z"}
MACHINED_ALUMINIUM = {"metal": "aluminium", "finish": "satin", "scratch_direction": "around_z"}
STEEL = {"metal": "iron", "finish": "satin", "scratch_direction": "x"}
POLISHED_STEEL = {"metal": "stainless", "finish": "polished", "scratch_direction": "around_z"}
CAST_IRON = {"metal": "iron", "finish": "cast", "scratch_direction": "x"}
CHROME = {"metal": "chrome", "finish": "satin", "scratch_direction": "around_z"}
WELD = 0.000001
LOFTED = ("spring", "belt")
COVER_PAINT = [0.035, 0.037, 0.042]
BLACK_PAINT = [0.012, 0.012, 0.013]
CARBON = [0.02, 0.018, 0.016]
OIL = [0.035, 0.026, 0.012]
HEAT_TINT = [0.09, 0.06, 0.07]

MATERIALS = {
    "cast_aluminium": ("metal", CAST_ALUMINIUM, 0.3, 0.5),
    "machined_aluminium": ("metal", MACHINED_ALUMINIUM, 0.25, 0.15),
    "forged_steel": ("metal", STEEL, 0.4, 0.1),
    "polished_steel": ("metal", POLISHED_STEEL, 0.3, 0.05),
    "cast_iron": ("metal", CAST_IRON, 0.5, 0.4),
    "chrome": ("metal", CHROME, 0.4, 0.2),
    "zinc": ("worn_metal", {"color": [0.58, 0.6, 0.61], "roughness": 0.4, "scratch_direction": "around_z"}, 0.5, 0.2),
    "piston_aluminium": ("metal", MACHINED_ALUMINIUM, 0.2, 0.05),
    "forging_skin": ("metal", {"metal": "iron", "finish": "cast", "scratch_direction": "x"}, 0.3, 0.1),
    "skirt_coating": ("plastic", {"color": [0.03, 0.03, 0.032], "finish": "matte", "polymer": "polystyrene"}, 0.3, 0.0),
    "nitrided_stem": ("metal", {"metal": "iron", "finish": "satin", "scratch_direction": "z"}, 0.2, 0.05),
    "oily_steel": ("worn_metal", {"color": [0.16, 0.155, 0.15], "roughness": 0.45, "scratch_direction": "x"}, 0.5, 0.0),
    "cover_paint": ("paint", {"color": COVER_PAINT, "finish": "satin", "substrate": "aluminium"}, 0.35, 0.4),
    "black_paint": ("paint", {"color": BLACK_PAINT, "finish": "satin", "substrate": "steel"}, 0.4, 0.4),
    "rubber": ("rubber", {}, 0.3, 0.3),
    "coil_plastic": ("plastic", {"color": [0.015, 0.015, 0.016], "finish": "glossy", "polymer": "polystyrene"}, 0.3, 0.3),
    "insulator": ("ceramic", {"glaze_tint": [0.85, 0.85, 0.82]}, 0.2, 0.2),
}
DENSITIES = {"cast_aluminium": 2700.0, "machined_aluminium": 2700.0, "piston_aluminium": 2700.0, "forged_steel": 7850.0, "forging_skin": 7850.0,
             "polished_steel": 7850.0, "cast_iron": 7200.0, "chrome": 7850.0, "zinc": 7850.0, "cover_paint": 2700.0, "black_paint": 7850.0, "rubber": 1200.0,
             "coil_plastic": 1100.0, "insulator": 3900.0, "nitrided_stem": 7850.0, "oily_steel": 7850.0, "skirt_coating": 2700.0}
DENSITY_SOURCE = "ASM Handbook vol. 2 (aluminium 2700), vol. 1 (steel 7850, grey iron 7200); rubber 1200, polystyrene 1050, alumina 3900 kg/m3"

CAST = {"block": "cast_aluminium", "head": "cast_aluminium", "main_cap": "cast_aluminium", "cam_cap": "cast_aluminium", "intake": "cast_aluminium",
        "alternator": "cast_aluminium", "timing_cover": "cover_paint", "cam_cover": "cover_paint", "oil_pan": "black_paint", "bracket": "black_paint",
        "exhaust": "cast_iron", "crankshaft": "forging_skin", "rod": "forging_skin", "camshaft": "polished_steel", "piston": "piston_aluminium",
        "rings": "chrome", "wrist_pin": "polished_steel", "valve": "nitrided_stem", "bucket": "polished_steel", "retainer": "forged_steel",
        "spring": "forged_steel", "sprocket": "forged_steel", "chain": "oily_steel", "flywheel": "forged_steel", "pulley": "black_paint",
        "belt": "rubber", "gasket_pan": "rubber", "gasket_head": "polished_steel", "spark_plug": "chrome", "coil": "coil_plastic", "bolt": "chrome",
        "washer": "zinc"}
FINISHED = {"block": "machined_aluminium", "head": "machined_aluminium", "main_cap": "machined_aluminium", "cam_cap": "machined_aluminium",
            "intake": "machined_aluminium", "crankshaft": "polished_steel", "rod": "polished_steel", "valve": "polished_steel", "piston": "skirt_coating"}


def run(ctx, command, **args):
    entry = COMMANDS[command]
    return entry.run(ctx, validate(entry.schema, args))


def make_materials(ctx, prefix, wear):
    made = {}
    for key, (preset, params, edge_wear, dust) in MATERIALS.items():
        name = f"{prefix}_{key}"
        values = dict(params, wear=round(edge_wear * wear, 4), dust=round(dust * wear, 4))
        if preset == "worn_metal":
            values = {k: v for k, v in values.items() if k != "dust"}
        run(ctx, "material_procedural", name=name, **{preset: values})
        made[key] = bpy.data.materials[name]
    return made


def give(obj, materials):
    obj.data.materials.clear()
    for material in materials:
        obj.data.materials.append(material)


def assign_materials(ctx, engine, wear):
    made = make_materials(ctx, engine.name, wear)
    done = set()
    for key, obj in engine.parts.items():
        role = engine.roles[key]
        if role not in CAST or obj.data.name in done:
            continue
        done.add(obj.data.name)
        base = made[CAST[role]]
        if role in FINISHED:
            give(obj, [base, made[FINISHED[role]]])
            for index in machined_faces(engine, key, obj):
                obj.data.polygons[index].material_index = 1
        else:
            give(obj, [base])
    return made


def unwrap(ctx, engine):
    done = set()
    for obj in engine.parts.values():
        if obj.type != "MESH" or obj.data.name in done:
            continue
        done.add(obj.data.name)
        finish_mesh(ctx, engine, obj)
    return len(done)


def triangulate(mesh):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="BEAUTY", ngon_method="BEAUTY")
    bm.to_mesh(mesh)
    bm.free()


def finish_mesh(ctx, engine, obj):
    original = obj.data
    users = [other for other in engine.parts.values() if other.type == "MESH" and other.data is original]
    single = original.copy()
    holder = bpy.data.objects.new(f"{obj.name}_finish", single)
    ctx.scene.collection.objects.link(holder)
    holder.matrix_world = obj.matrix_world.copy()
    try:
        triangulate(single)
        if engine.roles[next(key for key, part in engine.parts.items() if part is obj)] not in LOFTED or not single.uv_layers:
            run(ctx, "uv_smart_project", name=holder.name, angle_limit=60.0, island_margin=0.01)
    finally:
        bpy.data.objects.remove(holder)
    for user in users:
        user.data = single
    if original.users == 0:
        bpy.data.meshes.remove(original)
