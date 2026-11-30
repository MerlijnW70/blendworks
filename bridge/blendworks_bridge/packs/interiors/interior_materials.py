"""Materials of interior parts built from the procedural and product presets, with wear layered through attribute masks."""

import bpy

from .interior_masks import WEAR_PROPERTY
from ...core.registry import COMMANDS
from ...core.schema import validate

PLASTER = [0.72, 0.7, 0.66]
FACADE = [0.5, 0.47, 0.42]
SCREED = [0.32, 0.31, 0.29]
TRIM_WHITE = [0.8, 0.79, 0.76]
DEFAULTS = {
    "wall": {"concrete": {"color": PLASTER, "variation": 0.08, "pores": 0.0, "roughness": 0.9, "scale": 0.5}},
    "ceiling": {"concrete": {"color": [0.78, 0.77, 0.74], "variation": 0.05, "pores": 0.0, "roughness": 0.92, "scale": 0.5}},
    "floor": {"concrete": {"color": SCREED, "variation": 0.3, "pores": 0.2, "roughness": 0.8}},
    "facade": {"concrete": {"color": FACADE, "variation": 0.25, "pores": 0.15, "roughness": 0.9}},
    "joinery": {"paint": {"color": TRIM_WHITE, "finish": "satin", "substrate": "undercoat", "wear": 0.25}},
    "glass": {"glass": {"glass": "soda_lime", "thin_wall": True, "thickness": 0.004}},
    "outer_sill": {"stone": {"color": [0.42, 0.41, 0.39], "secondary_color": [0.3, 0.3, 0.29], "roughness": 0.75}},
    "inner_sill": {"marble": {}},
    "metal": {"metal": {"metal": "stainless", "finish": "brushed", "wear": 0.3}},
    "oak": {"wood": {"light_color": [0.36, 0.22, 0.11], "dark_color": [0.16, 0.085, 0.04], "ring_density": 120.0, "roughness": 0.45, "coordinates": "uv"}},
    "joint": {"concrete": {"color": [0.03, 0.025, 0.02], "variation": 0.2, "pores": 0.0, "roughness": 0.9}},
}


def call(ctx, name, args):
    entry = COMMANDS[name]
    return entry.run(ctx, validate(entry.schema, args))


def preset(ctx, name, preset_args, rebuild=True):
    material = bpy.data.materials.get(name)
    if material is not None and not rebuild:
        return material
    call(ctx, "material_procedural", dict({"name": name}, **preset_args))
    material = bpy.data.materials[name]
    if WEAR_PROPERTY in material:
        del material[WEAR_PROPERTY]
    return material


def default(ctx, name, role):
    return preset(ctx, name, DEFAULTS[role], rebuild=False)


def only(obj, material):
    obj.data.materials.clear()
    obj.data.materials.append(material)
    for polygon in obj.data.polygons:
        polygon.material_index = 0
