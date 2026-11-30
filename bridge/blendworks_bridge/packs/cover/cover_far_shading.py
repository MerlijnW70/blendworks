"""The far cover layer of a ground material: its base colour and roughness turn towards the cover's far look by the
ground share the cover leaves to it (cover_far), and its specular sheen fades by the same share, as a cover of standing
blades shows no mirror-like sheen of a flat surface at grazing views. The layer goes into the target's materials and into every material that
continues one of them, such as the ground of distant land, so the same cover reaches the horizon in any build order."""

import bpy

from ...core.ground import GROUND_MATERIAL
from ...core.errors import BAD_ARGS, BridgeError
from ...core.nodes import Graph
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


def surface_shader(material):
    node = material.node_tree.nodes.get(GROUND_MATERIAL.surface_node)
    if node is not None and node.type == "BSDF_PRINCIPLED":
        return node
    return surface_principled(material)[1]


def continuing(material):
    """The material and every material that continues it, by the property distant land leaves on its copy."""
    return [material] + [other for other in bpy.data.materials
                         if other is not material and other.get(GROUND_MATERIAL.source_property) == material.name]


def update(tree, look, attribute):
    tree.nodes[FAR_COLOUR].outputs[0].default_value = list(look["colour"]) + [1.0]
    tree.nodes[FAR_ROUGHNESS].outputs[0].default_value = look["roughness"]
    tree.nodes[FAR_SHARE].outputs[0].default_value = look["share"]
    tree.nodes[FAR_READER].attribute_name = attribute


def set_colour(names, colour):
    for name in names:
        bpy.data.materials[name].node_tree.nodes[FAR_COLOUR].outputs[0].default_value = [float(v) for v in colour[:3]] + [1.0]


def named(socket, name):
    socket.node.name = name
    return socket


def apply_far(material, look, attribute):
    """Add (or update) the far cover layer; returns True when it was added."""
    tree = material.node_tree
    if FAR_MIX in tree.nodes:
        update(tree, look, attribute)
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
    colour = named(graph.rgb(list(look["colour"])), FAR_COLOUR)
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

