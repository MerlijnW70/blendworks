import random

import numpy

from ...core.nodes import Graph
from .wood_rush_shader import TONE_ATTRIBUTE, shifted

NODE_SPACING = (0.25, 0.45)
NODE_LENGTH = 0.012
STRAND_SPREAD = 0.8
LIGHTNESS_SPREAD = 0.16
PALE_SHIFT = (1.04, 1.0, 0.9)
HONEY_SHIFT = (0.96, 1.0, 1.08)
NODE_DARKER = 0.55
GLAZE_ROUGHNESS = (0.32, 0.55)
SKIN_COAT = 0.12
FIBRE_SCALE = 1400.0
FIBRE_DEPTH = 0.05
CANE_SOURCE = ("strand cane is the glossy, silica-rich outer skin of rattan stems split into strips; each stem's strands differ a little in shade, and "
               "every 25-45 cm a node crosses the strand as a raised, darker band; the glaze of the skin dulls with use and differs between stems, so strands range from "
               "satin to matt (caning suppliers' descriptions of strand cane; estimates of the spreads)")


def cane_tones(travelled, seed):
    rng = random.Random(f"cane:{seed}")
    own = rng.gauss(0.0, STRAND_SPREAD)
    node = rng.uniform(*NODE_SPACING) * rng.random()
    tones = []
    for distance in travelled:
        while distance > node + NODE_LENGTH:
            node += rng.uniform(*NODE_SPACING)
        at_node = abs(distance - node) < NODE_LENGTH
        tones.append(float(numpy.clip(own, -2.0, 2.0)) - (4.0 if at_node else 0.0))
    return tones


def cane_shader(material, colour):
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    graph = Graph(tree)
    output = graph.node("ShaderNodeOutputMaterial", is_active_output=True)
    shader = graph.node("ShaderNodeBsdfPrincipled")
    tree.links.new(shader.outputs["BSDF"], output.inputs["Surface"])
    tone = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=TONE_ATTRIBUTE).outputs["Fac"]
    share = graph.map_range(tone, -2.0, 2.0, 0.0, 1.0)
    honey = shifted(colour, 1.0 - 2.0 * LIGHTNESS_SPREAD, HONEY_SHIFT)
    pale = shifted(colour, 1.0 + 2.0 * LIGHTNESS_SPREAD, PALE_SHIFT)
    base = graph.mix(share, honey, pale)
    node = graph.map_range(tone, -3.0, -2.5, 1.0, 0.0)
    base = graph.mix(node, base, [value * NODE_DARKER for value in colour])
    position = graph.node("ShaderNodeTexCoord").outputs["Object"]
    fibres = graph.noise(position, FIBRE_SCALE, detail=2.0, roughness=0.5).outputs["Fac"]
    graph.set(shader.inputs["Base Color"], base)
    graph.set(shader.inputs["Roughness"], graph.map_range(tone, -2.0, 2.0, GLAZE_ROUGHNESS[1], GLAZE_ROUGHNESS[0]))
    graph.set(shader.inputs["Coat Weight"], SKIN_COAT)
    bump = graph.node("ShaderNodeBump", {"Height": graph.math("ADD", graph.math("MULTIPLY", fibres, FIBRE_DEPTH), graph.math("MULTIPLY", node, 0.2)), "Strength": 0.3})
    graph.set(shader.inputs["Normal"], bump.outputs["Normal"])
    graph.layout()
    material.diffuse_color = list(colour) + [1.0]
    return material
