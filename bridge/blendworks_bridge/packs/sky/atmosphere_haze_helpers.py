import math

import bpy
from mathutils import Vector

from ...core.edge_order import canonical_edges

KOSCHMIEDER = -math.log(0.02)
ADD_NODE = "Atmosphere Add"
MATERIAL_NAME = "Atmosphere"
VOLUME_NODE = "Atmosphere Scatter"


def extinction(visibility):
    return KOSCHMIEDER / visibility


def layers_of(settings):
    layers = [(extinction(settings["visibility"]), settings["base_height"], settings.get("height_falloff"), None)]
    fog = settings.get("ground_fog")
    if fog is not None:
        base = fog.get("base", settings["base_height"])
        layers.append((extinction(fog["visibility"]), base, fog["height"], base + fog.get("thickness", 0.0)))
    return layers


def density_socket(tree, settings, position_z):
    total = None
    for index, (sigma, base, scale, top) in enumerate(layers_of(settings)):
        if scale is None:
            value = tree.nodes.new("ShaderNodeValue")
            value.outputs[0].default_value = sigma
            term = value.outputs[0]
        else:
            term = exponential(tree, position_z, sigma, base if top is None else top, scale, capped=top is not None)
        if total is None:
            total = term
        else:
            add = math_node(tree, "ADD", (-200, -200 * index))
            tree.links.new(total, add.inputs[0])
            tree.links.new(term, add.inputs[1])
            total = add.outputs[0]
    return total


def math_node(tree, operation, location, second=None):
    node = tree.nodes.new("ShaderNodeMath")
    node.operation = operation
    node.location = location
    if second is not None:
        node.inputs[1].default_value = second
    return node


def exponential(tree, position_z, sigma, base, scale, capped=False):
    shifted = math_node(tree, "SUBTRACT", (-800, 0), base)
    tree.links.new(position_z, shifted.inputs[0])
    scaled = math_node(tree, "DIVIDE", (-650, 0), -scale)
    tree.links.new(shifted.outputs[0], scaled.inputs[0])
    raised = math_node(tree, "EXPONENT", (-500, 0))
    tree.links.new(scaled.outputs[0], raised.inputs[0])
    if capped:
        bounded = math_node(tree, "MINIMUM", (-425, 0), 1.0)
        tree.links.new(raised.outputs[0], bounded.inputs[0])
        raised = bounded
    weighted = math_node(tree, "MULTIPLY", (-350, 0), sigma)
    tree.links.new(raised.outputs[0], weighted.inputs[0])
    return weighted.outputs[0]


def scatter_node(tree, settings):
    scatter = tree.nodes.new("ShaderNodeVolumeScatter")
    scatter.name = VOLUME_NODE
    scatter.inputs["Color"].default_value = list(settings["tint"]) + [1.0]
    scatter.inputs["Anisotropy"].default_value = settings["anisotropy"]
    return scatter


def volume_material(settings):
    material = bpy.data.materials.new(MATERIAL_NAME)
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    scatter = scatter_node(tree, settings)
    geometry = tree.nodes.new("ShaderNodeNewGeometry")
    separate = tree.nodes.new("ShaderNodeSeparateXYZ")
    geometry.location = (-1200, 0)
    separate.location = (-1000, 0)
    tree.links.new(geometry.outputs["Position"], separate.inputs[0])
    tree.links.new(density_socket(tree, settings, separate.outputs["Z"]), scatter.inputs["Density"])
    tree.links.new(scatter.outputs[0], output.inputs["Volume"])
    return material


def box_mesh(name, low, high):
    corners = [Vector((x, y, z)) for z in (low[2], high[2]) for y in (low[1], high[1]) for x in (low[0], high[0])]
    faces = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(corner) for corner in corners], [], faces)
    canonical_edges(mesh)
    mesh.update()
    return mesh


def add_world_volume(world, settings):
    tree = world.node_tree
    output = next((node for node in tree.nodes if node.type == "OUTPUT_WORLD" and node.is_active_output), None)
    if output is None:
        output = tree.nodes.new("ShaderNodeOutputWorld")
    scatter = scatter_node(tree, settings)
    scatter.inputs["Density"].default_value = extinction(settings["visibility"])
    scatter.location = (output.location.x - 450, output.location.y - 250)
    socket = output.inputs["Volume"]
    if socket.is_linked:
        previous = socket.links[0].from_socket
        combined = tree.nodes.new("ShaderNodeAddShader")
        combined.name = ADD_NODE
        combined.location = (output.location.x - 220, output.location.y - 250)
        tree.links.new(previous, combined.inputs[0])
        tree.links.new(scatter.outputs[0], combined.inputs[1])
        tree.links.new(combined.outputs[0], socket)
    else:
        tree.links.new(scatter.outputs[0], socket)


def remove_world_volume(world):
    if world is None or world.node_tree is None:
        return False
    tree = world.node_tree
    node = tree.nodes.get(VOLUME_NODE)
    if node is None:
        return False
    combined = tree.nodes.get(ADD_NODE)
    if combined is not None:
        targets = [link.to_socket for link in combined.outputs[0].links]
        if combined.inputs[0].is_linked:
            source = combined.inputs[0].links[0].from_socket
            for target in targets:
                tree.links.new(source, target)
        tree.nodes.remove(combined)
    tree.nodes.remove(node)
    return True
