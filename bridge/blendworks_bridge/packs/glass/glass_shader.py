import json

import bpy

from ..render.spectral import BANDS_PROPERTY
from .glass_colour import LATTIMO, OPAL_ALBEDO, transport_lengths
from .glass_optics import band_indices, body_absorption, index_at

POLISHED = 0.0
GROUND = 0.35
CENTRE_NM = 550.0


def fresh(name):
    material = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    material.use_nodes = True
    material.node_tree.nodes.clear()
    return material


def node(tree, kind, location):
    item = tree.nodes.new(kind)
    item.location = location
    return item


def absorbing(tree, coefficients):
    largest = max(coefficients)
    if largest <= 0.0:
        return None
    volume = node(tree, "ShaderNodeVolumeAbsorption", (-300, -600))
    volume.inputs["Color"].default_value = [max(0.0, 1.0 - value / largest) for value in coefficients] + [1.0]
    volume.inputs["Density"].default_value = largest
    return volume.outputs[0]


DUST_COLOUR = [0.42, 0.39, 0.35]
WEATHERED_FILM_IOR = 1.46
SURFACE_SOURCES = {
    "dust": "estimate: house dust is a grey-beige diffuse layer, albedo about 0.4",
    "film": "estimate: the leached weathering layer is hydrated silica, index about 1.46 against the glass beneath",
}


def face_value(tree, name, location):
    attribute = node(tree, "ShaderNodeAttribute", location)
    attribute.attribute_type = "GEOMETRY"
    attribute.attribute_name = name
    return attribute.outputs["Fac"]


def single_surface(tree, glass, roughness):
    bsdf = node(tree, "ShaderNodeBsdfGlass", (-300, 0))
    bsdf.distribution = "MULTI_GGX"
    bsdf.inputs["IOR"].default_value = index_at(glass, CENTRE_NM)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Thin Film IOR"].default_value = WEATHERED_FILM_IOR
    maximum = node(tree, "ShaderNodeMath", (-500, 100))
    maximum.operation = "MAXIMUM"
    maximum.inputs[1].default_value = roughness
    tree.links.new(face_value(tree, "glass_roughness", (-700, 100)), maximum.inputs[0])
    tree.links.new(maximum.outputs[0], bsdf.inputs["Roughness"])
    tree.links.new(face_value(tree, "glass_film", (-700, -100)), bsdf.inputs["Thin Film Thickness"])
    dust = node(tree, "ShaderNodeBsdfDiffuse", (-300, -250))
    dust.inputs["Color"].default_value = DUST_COLOUR + [1.0]
    mix = node(tree, "ShaderNodeMixShader", (-100, 0))
    tree.links.new(face_value(tree, "glass_dust", (-300, 200)), mix.inputs["Fac"])
    tree.links.new(bsdf.outputs[0], mix.inputs[1])
    tree.links.new(dust.outputs[0], mix.inputs[2])
    return mix.outputs[0]


def glass_material(name, glass, oxides=None, roughness=POLISHED):
    material = fresh(name)
    tree = material.node_tree
    output = node(tree, "ShaderNodeOutputMaterial", (200, 0))
    tree.links.new(single_surface(tree, glass, roughness), output.inputs["Surface"])
    coefficients = body_absorption(glass, oxides)
    volume = absorbing(tree, coefficients)
    if volume is not None:
        tree.links.new(volume, output.inputs["Volume"])
    material["glass_type"] = glass
    material[BANDS_PROPERTY] = json.dumps(band_indices(glass))
    material["glass_absorption"] = coefficients
    return material


def lattimo_material(name="glass_lattimo"):
    material = fresh(name)
    tree = material.node_tree
    output = node(tree, "ShaderNodeOutputMaterial", (200, 0))
    shader = node(tree, "ShaderNodeBsdfPrincipled", (-200, 0))
    shader.inputs["Base Color"].default_value = LATTIMO["colour"] + [1.0]
    shader.inputs["Subsurface Weight"].default_value = 1.0
    shader.inputs["Subsurface Radius"].default_value = (1.0, 1.0, 1.0)
    shader.inputs["Subsurface Scale"].default_value = LATTIMO["mean_free_path"]
    shader.inputs["Specular IOR Level"].default_value = 0.0
    shader.inputs["IOR"].default_value = 1.01
    shader.inputs["Roughness"].default_value = 0.3
    tree.links.new(shader.outputs[0], output.inputs["Surface"])
    return material


def air_material(glass, name=None):
    host = band_indices(glass)
    material = fresh(name or f"glass_seed_{glass}")
    tree = material.node_tree
    output = node(tree, "ShaderNodeOutputMaterial", (200, 0))
    bsdf = node(tree, "ShaderNodeBsdfGlass", (-200, 0))
    bsdf.inputs["IOR"].default_value = 1.0 / host[len(host) // 2]["ior"]
    bsdf.inputs["Roughness"].default_value = 0.0
    tree.links.new(bsdf.outputs[0], output.inputs["Surface"])
    return material


def opal_material(name, lengths):
    material = fresh(name)
    tree = material.node_tree
    output = node(tree, "ShaderNodeOutputMaterial", (200, 0))
    shader = node(tree, "ShaderNodeBsdfPrincipled", (-200, 0))
    scale = max(lengths)
    shader.inputs["Base Color"].default_value = [OPAL_ALBEDO] * 3 + [1.0]
    shader.inputs["Subsurface Weight"].default_value = 1.0
    shader.inputs["Subsurface Radius"].default_value = [value / scale for value in lengths]
    shader.inputs["Subsurface Scale"].default_value = scale
    shader.inputs["Specular IOR Level"].default_value = 0.0
    shader.inputs["IOR"].default_value = 1.01
    shader.inputs["Roughness"].default_value = 0.3
    tree.links.new(shader.outputs[0], output.inputs["Surface"])
    return material


def matched_material(name, glass, oxides):
    material = fresh(name)
    tree = material.node_tree
    output = node(tree, "ShaderNodeOutputMaterial", (200, 0))
    bsdf = node(tree, "ShaderNodeBsdfGlass", (-300, 0))
    bsdf.inputs["IOR"].default_value = 1.0
    bsdf.inputs["Roughness"].default_value = 0.0
    tree.links.new(bsdf.outputs[0], output.inputs["Surface"])
    coefficients = layer_absorption(glass, {"oxides": oxides})
    volume = absorbing(tree, coefficients)
    if volume is not None:
        tree.links.new(volume, output.inputs["Volume"])
    material["glass_absorption"] = coefficients
    return material


def layer_absorption(glass, layer):
    base = body_absorption(glass)
    return [value - floor for value, floor in zip(body_absorption(glass, layer.get("oxides") or {}), base)]


def layer_material(glass, layer):
    oxides = layer.get("oxides") or {}
    if layer.get("opacifier", "none") != "none":
        share = layer["volume_share"]
        return opal_material(f"glass_opal_{layer['opacifier']}_{share:g}", transport_lengths(layer["opacifier"], share))
    key = "_".join(f"{oxide}{share:g}" for oxide, share in sorted(oxides.items())) or "clear"
    return matched_material(f"glass_layer_{glass}_{key}", glass, oxides)
