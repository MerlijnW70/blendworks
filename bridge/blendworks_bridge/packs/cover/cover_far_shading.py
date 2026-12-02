"""The far cover layer of a ground material: its base colour and roughness turn towards the cover's far look by the
ground share the cover leaves to it (cover_far), and its specular sheen fades by the same share, as a cover of standing
blades shows no mirror-like sheen of a flat surface at grazing views. The layer goes into the target's materials and into every material that
continues one of them, such as the ground of distant land, so the same cover reaches the horizon in any build order."""

import bpy
import numpy

from ...core.ground import GROUND_MATERIAL
from ...core.errors import BAD_ARGS, BridgeError
from ...core.nodes import Graph, find_socket
from ..materials.procedural import surface_principled

FAR_MIX = "gc_far_mix"
FAR_ROUGHNESS_MIX = "gc_far_roughness_mix"
FAR_SPECULAR_MIX = "gc_far_specular_mix"
FAR_COLOUR = "gc_far_colour"
FAR_ROUGHNESS = "gc_far_roughness"
FAR_SHARE = "gc_far_share"
FAR_READER = "gc_far_attribute"
LAND_COVER_COLOUR = "land_cover_colour"
LAND_COVER_READER = "gc_land_cover"
LAND_COVER_KNOWN = "land_cover_known"
MEADOW_MIX = "meadow_ground_mix"
MEADOW_GRASS = "meadow_grass_colour"
FAR_GAIN_MODE = "gc_far_gain_mode"
FAR_LIFT = "gc_far_lift"
UNSCALED_PROPERTY = "gc_far_unscaled"
LEAST_GROUND = 1e-3


def surface_shader(material):
    node = material.node_tree.nodes.get(GROUND_MATERIAL.surface_node)
    if node is not None and node.type == "BSDF_PRINCIPLED":
        return node
    return surface_principled(material)[1]


def continuing(material):
    """The material and every material that continues it, by the property distant land leaves on its copy."""
    return [material] + [other for other in bpy.data.materials
                         if other is not material and other.get(GROUND_MATERIAL.source_property) == material.name]


def on_meadow_ground(material):
    return material.node_tree.nodes.get(MEADOW_GRASS) is not None


def gain_mode(material):
    node = material.node_tree.nodes.get(FAR_GAIN_MODE)
    return node is not None and node.outputs[0].default_value > 0.5


def far_value(material, look):
    colour = numpy.asarray(look["colour"][:3], dtype=float)
    if gain_mode(material):
        return colour / numpy.maximum(numpy.asarray(look.get("ground", colour)[:3], dtype=float), LEAST_GROUND)
    return colour


def write_value(material, value):
    ceiling = None if gain_mode(material) else 1.0
    material.node_tree.nodes[FAR_COLOUR].outputs[0].default_value = [float(v) for v in numpy.clip(value, 0.0, ceiling)[:3]] + [1.0]


def update(material, look, attribute):
    tree = material.node_tree
    tree.nodes[FAR_GAIN_MODE].outputs[0].default_value = 1.0 if on_meadow_ground(material) else 0.0
    material[UNSCALED_PROPERTY] = [float(v) for v in far_value(material, look)]
    write_value(material, far_value(material, look))
    tree.nodes[FAR_ROUGHNESS].outputs[0].default_value = look["roughness"]
    tree.nodes[FAR_SHARE].outputs[0].default_value = look["share"]
    tree.nodes[FAR_READER].attribute_name = attribute


def set_scale(names, scale):
    for name in names:
        material = bpy.data.materials[name]
        write_value(material, numpy.asarray(material[UNSCALED_PROPERTY], dtype=float) * numpy.asarray(scale, dtype=float))


def far_base(tree):
    return find_socket(tree.nodes[FAR_MIX].inputs, "A_Color")


def link_lift(tree, canopy):
    tree.links.new(canopy, find_socket(tree.nodes[FAR_LIFT].inputs, "B_Color"))


def meadow_canopy(tree):
    node = tree.nodes.get(MEADOW_GRASS)
    return None if node is None else find_socket(node.outputs, "Result_Color")


def far_colour_node(graph, canopy):
    mode = named(graph.value(0.0), FAR_GAIN_MODE)
    lift = graph.mix(mode, [1.0, 1.0, 1.0, 1.0], canopy)
    lift.node.name = FAR_LIFT
    value = named(graph.rgb([1.0, 1.0, 1.0]), FAR_COLOUR)
    return graph.mix(1.0, lift, value, blend="MULTIPLY")


def named(socket, name):
    socket.node.name = name
    return socket


def apply_far(material, look, attribute):
    """Add (or update) the far cover layer; returns True when it was added."""
    tree = material.node_tree
    if FAR_MIX in tree.nodes:
        update(material, look, attribute)
        return False
    shader = surface_shader(material)
    graph = Graph(tree)
    marker = tree.nodes.get(GROUND_MATERIAL.base_node)
    colour_socket = marker.inputs[0] if marker is not None else shader.inputs["Base Color"]
    base = graph.source_of(colour_socket)
    reader = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=attribute)
    reader.name = FAR_READER
    share = named(graph.value(look["share"]), FAR_SHARE)
    factor = graph.math("MULTIPLY", share, graph.math("SUBTRACT", 1.0, reader.outputs["Fac"]), clamp=True)
    canopy = meadow_canopy(tree)
    colour = far_colour_node(graph, canopy if canopy is not None else base)
    classes = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=LAND_COVER_COLOUR)
    classes.name = LAND_COVER_READER
    known = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=LAND_COVER_KNOWN)
    colour = graph.mix(known.outputs["Fac"], colour, classes.outputs["Color"])
    mixed = graph.mix(factor, base, colour)
    mixed.node.name = FAR_MIX
    graph.set(colour_socket, mixed)
    rough_socket = shader.inputs["Roughness"]
    rough_base = graph.source_of(rough_socket)
    rough = named(graph.value(look["roughness"]), FAR_ROUGHNESS)
    rough_mixed = graph.mix(factor, rough_base, rough, data_type="FLOAT")
    rough_mixed.node.name = FAR_ROUGHNESS_MIX
    graph.set(rough_socket, rough_mixed)
    specular_socket = shader.inputs["Specular IOR Level"]
    specular = graph.mix(factor, graph.source_of(specular_socket), 0.0, data_type="FLOAT")
    specular.node.name = FAR_SPECULAR_MIX
    graph.set(specular_socket, specular)
    update(material, look, attribute)
    return True


def far_shading(target, look, attribute):
    """The far layer in every material of the target and the materials that continue them: (changed, skipped)."""
    changed, skipped = [], []
    for slot in target.material_slots:
        if slot.material is None or slot.material.node_tree is None:
            continue
        for material in continuing(slot.material):
            if material.name in changed or material.name in skipped:
                continue
            try:
                apply_far(material, look, attribute)
            except BridgeError as error:
                if error.code != BAD_ARGS:
                    raise
                skipped.append(material.name)
                continue
            changed.append(material.name)
    return changed, skipped

