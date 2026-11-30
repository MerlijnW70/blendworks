"""Carries the optics a bake cannot store in images (transmission, IOR, coat, sheen, interior volume) to a baked material."""

from ...core.errors import BridgeError
from .pbr import GLTF_GROUP, gltf_input
from ...core.nodes import Graph
from .procedural import OPTICS_PROPERTY, surface_principled

CARRIED_INPUTS = (
    "IOR", "Transmission Weight", "Thin Wall", "Specular IOR Level", "Specular Tint",
    "Coat Weight", "Coat Roughness", "Coat IOR", "Coat Tint",
    "Sheen Weight", "Sheen Roughness", "Sheen Tint",
    "Subsurface Weight", "Subsurface Radius", "Subsurface Scale",
)
GLTF_VALUES = ("Thickness", "Dispersion")


def principled_of(material):
    try:
        return surface_principled(material)
    except BridgeError:
        return None, None


def carries(material):
    """True when the material has optics beyond its baked channels worth carrying."""
    _, shader = principled_of(material)
    if shader is None:
        return False
    return shader.inputs["Transmission Weight"].default_value > 0.0 or shader.inputs["Coat Weight"].default_value > 0.0 or OPTICS_PROPERTY in material


def gltf_values(material):
    for node in material.node_tree.nodes:
        if node.type == "GROUP" and node.node_tree is not None and node.node_tree.name.startswith(GLTF_GROUP):
            return {name: node.inputs[name].default_value for name in GLTF_VALUES if name in node.inputs}
    return {}


def volume_absorption(output):
    socket = output.inputs["Volume"]
    if not socket.is_linked or socket.links[0].from_node.type != "VOLUME_ABSORPTION":
        return None
    node = socket.links[0].from_node
    return list(node.inputs["Color"].default_value), node.inputs["Density"].default_value


def carry(original, baked):
    """Copy the unbaked optics of original's Principled BSDF onto baked's: the unworn constants, the interior absorption,
    the glTF thickness and dispersion and the measured absorption the glTF export writes."""
    if OPTICS_PROPERTY in baked:
        del baked[OPTICS_PROPERTY]
    if original is None:
        return False
    output, shader = principled_of(original)
    target_output, target = principled_of(baked)
    if shader is None or target is None or not carries(original):
        return False
    for name in CARRIED_INPUTS:
        target.inputs[name].default_value = shader.inputs[name].default_value
    graph = Graph(baked.node_tree)
    volume = volume_absorption(output)
    if volume is not None:
        node = graph.node("ShaderNodeVolumeAbsorption")
        node.inputs["Color"].default_value = volume[0]
        node.inputs["Density"].default_value = volume[1]
        graph.set(target_output.inputs["Volume"], node.outputs[0])
    for name, value in gltf_values(original).items():
        gltf_input(graph, name).default_value = value
    if OPTICS_PROPERTY in original:
        baked[OPTICS_PROPERTY] = list(original[OPTICS_PROPERTY])
    return True


def single_source(materials):
    carrying = [material for material in materials if material is not None and carries(material)]
    return carrying[0] if len(carrying) == 1 and len(materials) == 1 else None
