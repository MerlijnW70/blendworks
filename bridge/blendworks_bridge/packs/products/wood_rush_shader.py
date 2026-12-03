import random

import numpy

from ...core.nodes import Graph

TONE_ATTRIBUTE = "strand_tone"
LEAF_LENGTH = (0.25, 0.6)
STRAND_SPREAD = 0.55
LEAF_SPREAD = 0.45
LIGHTNESS_SPREAD = 0.22
GREEN_SHIFT = (0.92, 1.0, 0.72)
STRAW_SHIFT = (1.06, 1.0, 1.18)
VEIN_SCALE = 900.0
VEIN_DEPTH = 0.08
RUSH_ROUGHNESS = 0.7
RUSH_SOURCE = ("a rush seat is twisted from dried leaves of bulrush or cattail, a new leaf laid in every 25-60 cm; leaves differ in how long they grew and "
               "dried, so neighbouring coils and stretches of one coil range from olive green to straw and tan, a lightness spread of about a fifth either "
               "way around the seat's colour (rush seating practice; estimate); the leaf surface is waxy, satin, with fine parallel veins")


def strand_tones(travelled, seed):
    rng = random.Random(f"rush:{seed}")
    own = rng.gauss(0.0, STRAND_SPREAD)
    tones, leaf_end, leaf = [], 0.0, 0.0
    for distance in travelled:
        while distance >= leaf_end:
            leaf_end += rng.uniform(*LEAF_LENGTH)
            leaf = rng.gauss(0.0, LEAF_SPREAD)
        tones.append(float(numpy.clip(own + leaf, -2.0, 2.0)))
    return tones


def tone_attribute(mesh, values):
    attribute = mesh.attributes.get(TONE_ATTRIBUTE) or mesh.attributes.new(TONE_ATTRIBUTE, "FLOAT", "POINT")
    attribute.data.foreach_set("value", numpy.asarray(values, dtype=numpy.float32))


def shifted(colour, factor, tint):
    return [min(1.0, value * factor * shift) for value, shift in zip(colour, tint)]


def rush_shader(material, colour):
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    graph = Graph(tree)
    output = graph.node("ShaderNodeOutputMaterial", is_active_output=True)
    shader = graph.node("ShaderNodeBsdfPrincipled")
    tree.links.new(shader.outputs["BSDF"], output.inputs["Surface"])
    tone = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=TONE_ATTRIBUTE).outputs["Fac"]
    share = graph.map_range(tone, -2.0, 2.0, 0.0, 1.0)
    green = shifted(colour, 1.0 - 2.0 * LIGHTNESS_SPREAD, GREEN_SHIFT)
    straw = shifted(colour, 1.0 + 2.0 * LIGHTNESS_SPREAD, STRAW_SHIFT)
    base = graph.mix(share, green, straw)
    position = graph.node("ShaderNodeTexCoord").outputs["Object"]
    veins = graph.noise(position, VEIN_SCALE, detail=2.0, roughness=0.5).outputs["Fac"]
    graph.set(shader.inputs["Base Color"], base)
    graph.set(shader.inputs["Roughness"], RUSH_ROUGHNESS)
    bump = graph.node("ShaderNodeBump", {"Height": graph.math("MULTIPLY", veins, VEIN_DEPTH), "Strength": 0.4})
    graph.set(shader.inputs["Normal"], bump.outputs["Normal"])
    graph.layout()
    material.diffuse_color = list(colour) + [1.0]
    return material
