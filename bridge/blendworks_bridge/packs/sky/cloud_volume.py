"""Cloud volume domains: curved disc and rings to the horizon, fades, scattering lobes and the domain materials."""

import bpy

import math

from . import atmosphere_haze, cloud_aerial, cloud_base, cloud_field, cloud_sheet, cloud_shell, sky_nodes, weather_objects

FORWARD_G = 0.92
FORWARD_SHARE = 0.5
EDGE_FADE = 0.85
CLEAR = 0.05
STORM_STEP = 120.0
HEIGHT_MARGIN = 0.12


def storm_bounds(layer):
    reach = layer["anvil_radius"] * 1.9 + layer["tower_radius"] * 1.6
    middle = layer["centre"]
    observer = layer["observer"]
    farthest = math.hypot(abs(middle[0] - observer[0]) + reach, abs(middle[1] - observer[1]) + reach)
    low = [middle[0] - reach, middle[1] - reach, layer["base"] - cloud_base.BASE_RANGE - cloud_shell.drop(farthest)]
    high = [middle[0] + reach, middle[1] + reach, layer["base"] + layer["thickness"] * (1.0 + HEIGHT_MARGIN)]
    return low, high


def heights(layer):
    """Lowest and highest height above the curved Earth a heap or layer cloud reaches, fractus and turrets included."""
    margin = layer["thickness"] * HEIGHT_MARGIN
    return layer["base"] - cloud_base.LOWEST, layer["base"] + layer["thickness"] + margin


def outer_reach(layer, radius):
    """Where the volumes end: the layer's top meets the observer's horizon, or the haze leaves CLEAR of its light."""
    top = heights(layer)[1]
    seen = cloud_shell.horizon(top) + cloud_shell.horizon(layer["observer_height"])
    middle = layer["base"] + layer["thickness"] * 0.5
    clear = math.log(1.0 / CLEAR) / cloud_sheet.aerial_rate(middle, layer["visibility"])
    return max(min(seen, clear), radius)


def radial_fade(graph, position, centre, radius):
    x, y, _ = graph.separate(position)
    dx = graph.sub(x, centre[0])
    dy = graph.sub(y, centre[1])
    distance = graph.math("SQRT", graph.add(graph.mul(dx, dx), graph.mul(dy, dy)))
    return graph.sub(1.0, graph.smooth(radius * EDGE_FADE, radius, distance))


def material(name, layer, outer):
    material = bpy.data.materials.new(name)
    tree = material.node_tree
    tree.nodes.clear()
    graph = sky_nodes.Graph(tree)
    geometry = graph.node("ShaderNodeNewGeometry")
    position = geometry.outputs["Position"]
    extinction = cloud_field.density(graph, position, layer)
    if layer["genus"] != "cumulonimbus":
        extinction = graph.mul(extinction, radial_fade(graph, position, layer["observer"], outer))
    albedo = layer["albedo"]
    seen, haze = cloud_aerial.hazed(graph, position, geometry.outputs["Incoming"], extinction, layer)
    colour = graph.gray(graph.mul(seen, albedo))
    forward = lobe(graph, "Cloud Scatter", extinction, colour, FORWARD_G, FORWARD_SHARE)
    broad = lobe(graph, "Cloud Scatter Broad", extinction, colour, broad_g(layer["anisotropy"]), 1.0 - FORWARD_SHARE)
    absorb = graph.node("ShaderNodeVolumeAbsorption")
    absorb.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    graph.feed(absorb.inputs["Density"], graph.mul(extinction, graph.sub(1.0, graph.mul(seen, albedo))))
    scattered = graph.node("ShaderNodeAddShader")
    tree.links.new(forward.outputs[0], scattered.inputs[0])
    tree.links.new(broad.outputs[0], scattered.inputs[1])
    both = graph.node("ShaderNodeAddShader")
    tree.links.new(scattered.outputs[0], both.inputs[0])
    tree.links.new(absorb.outputs[0], both.inputs[1])
    lit = graph.node("ShaderNodeAddShader")
    tree.links.new(both.outputs[0], lit.inputs[0])
    tree.links.new(haze.outputs[0], lit.inputs[1])
    output = graph.node("ShaderNodeOutputMaterial")
    tree.links.new(lit.outputs[0], output.inputs["Volume"])
    return material


def broad_g(mean):
    """The second lobe's anisotropy that keeps the mixture's mean cosine at the genus's anisotropy."""
    return (mean - FORWARD_SHARE * FORWARD_G) / (1.0 - FORWARD_SHARE)


def lobe(graph, name, extinction, colour, anisotropy, share):
    scatter = graph.node("ShaderNodeVolumeScatter", name)
    scatter.phase = "HENYEY_GREENSTEIN"
    scatter.inputs["Anisotropy"].default_value = anisotropy
    graph.feed(scatter.inputs["Color"], colour)
    graph.feed(scatter.inputs["Density"], graph.mul(extinction, share))
    return scatter


def domain(scene, name, mesh, material, visible):
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    weather_objects.link(scene, obj, "cloud_volume")
    obj.display_type = "BOUNDS"
    obj.hide_render = not visible
    obj.visible_shadow = True
    return obj


def mesh_bounds(mesh):
    points = [vertex.co for vertex in mesh.vertices]
    return [min(point[axis] for point in points) for axis in range(3)], [max(point[axis] for point in points) for axis in range(3)]


def add_domains(scene, name, layer, radius, visible):
    """The layer's volume objects: one box around a storm cell, else a curved disc and rings out to outer_reach."""
    if layer["genus"] == "cumulonimbus":
        low, high = storm_bounds(layer)
        cloud = material(name, layer, radius)
        cloud.cycles.volume_step_rate = cloud_shell.step_rate(STORM_STEP, low, high)
        return [domain(scene, name, atmosphere_haze.box_mesh(name, low, high), cloud, visible)]
    outer = outer_reach(layer, radius)
    low, high = heights(layer)
    near = material(name, layer, outer)
    far = None
    parts = []
    for index, (start, end) in enumerate(cloud_shell.rings(radius, outer)):
        part = name if index == 0 else f"{name} ring {index}"
        mesh = cloud_shell.shell_mesh(part, layer["observer"], start, end, low, high)
        if index == 0:
            cloud = near
        else:
            far = far or material(part, dict(layer, far=True), outer)
            cloud = far if index == 1 else far.copy()
            cloud.name = part
        cloud.cycles.volume_step_rate = cloud_shell.step_rate(cloud_shell.step_size(start), *mesh_bounds(mesh))
        parts.append(domain(scene, part, mesh, cloud, visible))
    return parts
