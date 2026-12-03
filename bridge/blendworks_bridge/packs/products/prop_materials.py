"""Default materials of prop parts from the presets: wood species by colour, product materials, and per-part wear layers."""

import bpy
import numpy

from .prop_build import WEAR_ATTRIBUTE, run
from .wood_props import aged_wood
from .wood_build import timber_material

WOOD_LAB = {
    "oak": (68.0, 7.0, 22.0),
    "beech": (72.0, 9.0, 19.0),
    "walnut": (42.0, 8.0, 16.0),
    "ash": (78.0, 4.0, 19.0),
    "pine": (80.0, 6.0, 26.0),
    "spruce": (84.0, 3.0, 22.0),
    "poplar": (80.0, 2.0, 18.0),
    "hickory": (70.0, 8.0, 24.0),
}
LATEWOOD_DROP = 22.0
OILED_DROP = 8.0
DUST = [0.42, 0.4, 0.37]
SCUFF = [0.035, 0.03, 0.027]
GLASS = {"flint": {"glass": "soda_lime"}, "amber": {"glass": "custom", "tint_color": [0.45, 0.16, 0.02], "tint_thickness": 0.003}, "green": {"glass": "green"}}
LIDS = {"gold": [0.42, 0.26, 0.06], "white": [0.75, 0.74, 0.7], "red": [0.45, 0.03, 0.02], "green": [0.05, 0.18, 0.07]}
PAINTED_WOOD = [0.72, 0.71, 0.67]
GRIP_COLOURS = {"amber": [0.62, 0.36, 0.04], "red": [0.55, 0.05, 0.03], "yellow": [0.75, 0.55, 0.03], "blue": [0.05, 0.16, 0.45]}


def lab_to_linear(lab):
    l_star, a_star, b_star = lab
    fy = (l_star + 16.0) / 116.0
    fx, fz = fy + a_star / 500.0, fy - b_star / 200.0

    def inverse(f):
        return f ** 3 if f ** 3 > 0.008856 else (f - 16.0 / 116.0) / 7.787

    x, y, z = 0.95047 * inverse(fx), inverse(fy), 1.08883 * inverse(fz)
    matrix = numpy.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]])
    return [round(float(value), 4) for value in numpy.clip(matrix @ numpy.array([x, y, z]), 0.0, 1.0)]


def wood_params(species, finished, axis):
    l_star, a_star, b_star = WOOD_LAB[species]
    if finished:
        l_star -= OILED_DROP
    return {
        "light_color": lab_to_linear((l_star, a_star * 1.1, b_star * 1.1)),
        "dark_color": lab_to_linear((l_star - LATEWOOD_DROP, a_star * 1.2, b_star * 1.1)),
        "grain": axis,
        "ring_density": 40.0 if species in ("oak", "ash", "pine", "hickory") else 70.0,
        "roughness": 0.45 if finished else 0.7,
    }


def base_material(role, styles):
    """The preset and parameters of a part role; the overlay after the colon is applied separately."""
    wood = styles.get("wood", "oak")
    if role in ("frame", "seat", "top", "back", "board", "panel"):
        if wood == "painted":
            return "paint", {"color": PAINTED_WOOD, "finish": "satin", "substrate": "primer", "wear": 0.3, "dust": 0.2}
        return "wood", wood_params(wood, True, "x")
    if role in ("dowel", "wedge_wood"):
        return "wood", wood_params("beech", False, "x")
    if role in ("slat", "crate_end"):
        return "wood", wood_params(wood, False, "x")
    if role == "handle":
        return "wood", wood_params(wood if wood in WOOD_LAB else "hickory", True, "x")
    if role == "grip":
        if styles.get("handle") == "fluted":
            return "plastic", {"color": GRIP_COLOURS[styles.get("colour", "amber")], "finish": "translucent", "polymer": "polycarbonate", "scatter_distance": 0.003,
                               "wear": 0.3, "dust": 0.05}
        if styles.get("grip") == "plastic":
            return "plastic", {"color": GRIP_COLOURS["red"], "finish": "glossy", "polymer": "polystyrene", "wear": 0.3, "dust": 0.05}
        return "wood", wood_params("beech", True, "x")
    if role == "steel":
        return "metal", {"metal": "iron", "finish": "satin", "wear": 0.5, "scratch_direction": "x"}
    if role == "chrome":
        return "metal", {"metal": "chrome", "finish": "polished" if styles.get("finish") == "polished" else "satin", "wear": 0.4, "scratch_direction": "x"}
    if role == "zinc":
        return "worn_metal", {"color": [0.58, 0.6, 0.61], "roughness": 0.4, "wear": 0.5, "scratch_direction": "around_z"}
    if role == "nail":
        return "worn_metal", {"color": [0.45, 0.45, 0.46], "roughness": 0.45, "wear": 0.6}
    if role == "glass":
        return "glass", dict(GLASS[styles.get("glass", "flint")], wear=0.06, dust=0.03)
    if role == "cap":
        return "plastic", {"color": [0.8, 0.8, 0.78], "finish": "glossy", "polymer": "polystyrene", "wear": 0.2}
    if role == "lid":
        return "paint", {"color": LIDS[styles.get("lid", "gold")], "finish": "gloss", "substrate": "steel", "wear": 0.12, "dust": 0.05}
    raise ValueError(f"no material for role {role}")


def grain_axis(obj):
    extent = obj.dimensions
    return "xyz"[max(range(3), key=lambda index: extent[index])]


def overlay(ctx, material, kind, seed, worn_color):
    """Wear where the part's wear weight is high: dark scuffs, hand-burnished grime, or finish rubbed off convex edges."""
    common = {"material": material, "mask": "attribute", "attribute": WEAR_ATTRIBUTE, "value_min": 0.0, "value_max": 1.0, "seed": seed}
    if kind == "scuff":
        run(ctx, "material_layer", **common, breakup=0.6, dirt={"color": SCUFF, "amount": 0.5, "roughness": 0.8})
    elif kind == "handled":
        run(ctx, "material_layer", **common, dirt={"color": [0.07, 0.045, 0.028], "amount": 0.1, "roughness": 0.35})
    elif kind == "edges":
        run(ctx, "material_layer", **dict(common, mask="edges", with_masks=["attribute"]), amount=0.35, distance=0.006, breakup=0.7,
            dirt={"color": worn_color, "amount": 0.3, "roughness": 0.75})


def dust(ctx, material, seed, amount):
    run(ctx, "material_layer", material=material, mask="up_facing", strength=0.15, with_masks=["noise"], amount=amount, mask_scale=400.0, seed=seed + 1,
        softness=0.6, dirt={"color": DUST, "amount": 0.05, "roughness": 0.95})


def worn_color(preset, params):
    if preset == "wood":
        return [min(1.0, value * 1.35) for value in params["light_color"]]
    return [0.3, 0.3, 0.3]


def solid_wood(base, styles):
    wood = styles.get("wood", "oak")
    if base in ("frame", "seat", "top", "back", "board", "panel"):
        return None if wood == "painted" else wood
    if base in ("dowel", "wedge_wood"):
        return "beech"
    return None


def assign_timber(ctx, prop, plan, objects, styles, seed):
    wooden = [part for part in plan.parts if solid_wood(part.role.partition(":")[0], styles)]
    made = {}
    if not wooden:
        return made, set()
    aged_wood(wooden, objects, lambda part: solid_wood(part.role.partition(":")[0], styles), seed % 100000)
    for part in wooden:
        material = timber_material(ctx, solid_wood(part.role.partition(":")[0], styles), "oil", 1.0)[0]
        obj = objects[part.name]
        obj.data.materials.clear()
        obj.data.materials.append(material)
        entry = made.setdefault(material.name, {"preset": "timber", "overlay": None, "parts": [], "worn": None})
        entry["parts"].append(part.name)
    return made, {part.name for part in wooden}


def assign(ctx, prop, plan, objects, styles, seed, family=None):
    """Creates one material per role and grain axis, assigns it and adds the role's wear overlay and dust."""
    made, done = assign_timber(ctx, prop, plan, objects, styles, seed) if family == "furniture" else ({}, set())
    for part in plan.parts:
        if part.name in done:
            continue
        obj = objects[part.name]
        base, _, kind = part.role.partition(":")
        preset, params = base_material(base, styles)
        axis = grain_axis(obj) if preset == "wood" else ""
        if preset == "wood":
            params = dict(params, grain=axis)
        name = f"{prop}_{base}{'_' + kind if kind else ''}{'_' + axis if axis else ''}"
        if name not in made:
            run(ctx, "material_procedural", name=name, **{preset: dict(params, seed=seed % 100000)})
            made[name] = {"preset": preset, "overlay": kind or None, "parts": [], "worn": worn_color(preset, params)}
        made[name]["parts"].append(part.name)
        obj.data.materials.clear()
        obj.data.materials.append(bpy.data.materials[name])
    for name, entry in made.items():
        if entry["preset"] == "timber":
            continue
        if entry["overlay"]:
            overlay(ctx, name, entry["overlay"], seed % 100000, entry["worn"])
        if entry["preset"] == "wood" and entry["overlay"] != "handled":
            dust(ctx, name, seed % 100000, 0.2)
    return made
