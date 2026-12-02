"""The rock and soil material of layered ground: strata by lithology at every pixel, talus clasts, and soil where the slope holds it."""

import math

import bpy
import numpy

from ...core.nodes import Graph
from . import soil
from .lithology_data import LITHOLOGIES, SAND_COLOR

SOIL_ATTRIBUTE = "soil_depth"
TALUS_ATTRIBUTE = "talus_depth"
TALUS_ROCK_ATTRIBUTE = "talus_lithology"
SEDIMENT_ATTRIBUTE = "sediment_depth"
SEDIMENT_COVERS = (0.02, 0.2)
SOIL_COLOR = (0.06, 0.075, 0.03)
SOIL_ROUGHNESS = 0.92
ROCK_ROUGHNESS = 0.88
SOIL_COVERS = (0.05, 0.5)
TALUS_COVERS = (0.1, 0.5)
CLAST_SIZE = 0.6
WEATHERING_WAVELENGTHS = (9.0, 1.3)
BED_TONE = 0.15
CLAST_TONE = 0.3
MOTTLE_TONE = 0.25
UNBEDDED = 1e6


def constant_ramp(graph, factor, stops):
    node = graph.node("ShaderNodeValToRGB")
    node.color_ramp.interpolation = "CONSTANT"
    elements = node.color_ramp.elements
    elements.remove(elements[1])
    elements[0].position = 0.0
    elements[0].color = list(stops[0][1]) + [1.0]
    for position, color in stops[1:]:
        elements.new(position).color = list(color) + [1.0]
    graph.set(node.inputs[0], factor)
    return node.outputs["Color"]


def bedding_depth(graph, position, strata):
    parts = graph.node("ShaderNodeSeparateXYZ", {"Vector": position}).outputs
    direction = math.radians(strata.dip_direction)
    along = graph.math("ADD", graph.math("MULTIPLY", parts["X"], math.cos(direction)), graph.math("MULTIPLY", parts["Y"], math.sin(direction)))
    if strata.dip == 90.0:
        return graph.math("SUBTRACT", along, strata.offset)
    dip = math.radians(strata.dip)
    below = graph.math("MULTIPLY", graph.math("SUBTRACT", strata.top, parts["Z"]), math.cos(dip))
    return graph.math("SUBTRACT", graph.math("SUBTRACT", below, graph.math("MULTIPLY", along, math.sin(dip))), strata.offset)


def layer_stops(strata, value_of):
    total = float(strata.thicknesses().sum())
    stops, reached = [], 0.0
    for layer in strata.layers:
        stops.append((reached / total, value_of(layer)))
        reached += layer.thickness
    return stops


def layer_color(layer):
    return LITHOLOGIES[layer.lithology]["color"] if layer.lithology else (0.2, 0.18, 0.15)


def layer_bed(layer):
    bed = LITHOLOGIES[layer.lithology]["bed"] if layer.lithology else 0.0
    return (bed / 10.0,) * 3 if bed > 0.0 else (UNBEDDED / 10.0,) * 3


def toned(graph, color, amount, variation):
    scale = graph.math("ADD", 1.0, graph.math("MULTIPLY", graph.math("SUBTRACT", variation, 0.5), 2.0 * amount))
    return graph.mix(1.0, color, graph.node("ShaderNodeCombineXYZ", {"X": scale, "Y": scale, "Z": scale}).outputs[0], blend="MULTIPLY")


def rock_color(graph, position, strata):
    depth = bedding_depth(graph, position, strata)
    total = float(strata.thicknesses().sum())
    within = graph.math("DIVIDE", graph.math("FLOORED_MODULO", depth, total), total)
    color = constant_ramp(graph, within, layer_stops(strata, layer_color))
    bed = graph.math("MULTIPLY", graph.node("ShaderNodeSeparateXYZ", {"Vector": constant_ramp(graph, within, layer_stops(strata, layer_bed))}).outputs["X"], 10.0)
    index = graph.math("FLOOR", graph.math("DIVIDE", depth, bed))
    tone = graph.node("ShaderNodeTexWhiteNoise", {"W": index}, noise_dimensions="1D").outputs["Value"]
    color = toned(graph, color, BED_TONE, tone)
    for wavelength in WEATHERING_WAVELENGTHS:
        color = toned(graph, color, MOTTLE_TONE / len(WEATHERING_WAVELENGTHS), graph.noise(position, 1.0 / wavelength, detail=3.0).outputs["Fac"])
    return color


def talus_color(graph, position):
    color = graph.node("ShaderNodeVertexColor", layer_name=TALUS_ROCK_ATTRIBUTE).outputs["Color"]
    clast = graph.voronoi(position, 1.0 / CLAST_SIZE).outputs["Color"]
    tone = graph.node("ShaderNodeSeparateXYZ", {"Vector": clast}).outputs["X"]
    return toned(graph, color, CLAST_TONE, tone)


def write_talus_colors(mesh, codes):
    names = list(LITHOLOGIES)
    palette = numpy.array([LITHOLOGIES[name]["color"] + (1.0,) for name in names] + [(0.2, 0.18, 0.15, 1.0)])
    colors = palette[numpy.where(codes < 0, len(names), codes).ravel()]
    layer = mesh.color_attributes.new(TALUS_ROCK_ATTRIBUTE, "FLOAT_COLOR", "POINT")
    layer.data.foreach_set("color", colors.astype(numpy.float32).ravel())


def held_soil(graph, normal):
    up = graph.node("ShaderNodeSeparateXYZ", {"Vector": normal}).outputs["Z"]
    up = graph.math("MAXIMUM", up, 1e-3)
    tangent = graph.math("DIVIDE", graph.math("SQRT", graph.math("MAXIMUM", graph.math("SUBTRACT", 1.0, graph.math("MULTIPLY", up, up)), 0.0)), up)
    friction = math.tan(math.radians(soil.FRICTION_ANGLE[0]))
    excess = graph.math("MAXIMUM", graph.math("SUBTRACT", tangent, friction), 1e-6)
    stable = graph.math("DIVIDE", soil.ROOT_COHESION[0] / soil.UNIT_WEIGHT[0], graph.math("MULTIPLY", graph.math("MULTIPLY", up, up), excess))
    held = graph.math("MULTIPLY", stable, graph.math("LESS_THAN", tangent, soil.CRITICAL_SLOPE[0]))
    return graph.math("MINIMUM", graph.attribute(SOIL_ATTRIBUTE), held)


def strata_material(name, strata):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    graph = Graph(tree)
    geometry = graph.node("ShaderNodeNewGeometry")
    position = geometry.outputs["Position"]
    rock = graph.mix(graph.map_range(graph.attribute(TALUS_ATTRIBUTE), *TALUS_COVERS), rock_color(graph, position, strata), talus_color(graph, position))
    cover = graph.map_range(held_soil(graph, geometry.outputs["Normal"]), *SOIL_COVERS)
    color = graph.mix(cover, rock, list(SOIL_COLOR))
    color = graph.mix(graph.map_range(graph.attribute(SEDIMENT_ATTRIBUTE), *SEDIMENT_COVERS), color, list(SAND_COLOR[0]))
    roughness = graph.math("ADD", ROCK_ROUGHNESS, graph.math("MULTIPLY", cover, SOIL_ROUGHNESS - ROCK_ROUGHNESS))
    surface = graph.node("ShaderNodeBsdfPrincipled", {"Base Color": color, "Roughness": roughness})
    output = graph.node("ShaderNodeOutputMaterial")
    graph.set(output.inputs["Surface"], surface.outputs[0])
    graph.layout()
    return material
