from .timber_species import lab_to_linear

KNOT_ATTRIBUTE = "wood_knot"
KNOT_SIZE_ATTRIBUTE = "wood_knot_size"
KNOT_DARKER = 16.0
KNOT_RING_DARKER = 8.0
KNOT_RINGS = 0.6
DEAD_RIM = 0.12
DEAD_RIM_DARKER = 28.0
HALO = 2.4
HALO_DARKER = 5.0
KNOT_SOURCE = ("a knot is the end grain of a branch: denser, richer in extractives and darker than the stem wood around it, with its own growth rings; "
               "where the branch had died the stem grew round its bark, which shows as a dark rim, and the stem's fibres swirl round it "
               "(Hoadley, Understanding Wood, 2000; Panshin and de Zeeuw, Textbook of Wood Technology, 1980); tone differences are estimates")


def shifted(bare, dl):
    return [a / max(b, 1e-4) for a, b in zip(lab_to_linear((bare[0] - dl, bare[1] + 1.0, bare[2] + 2.0)), lab_to_linear(bare))]


def darken(graph, colour, amount, bare, dl):
    return graph.mix(amount, colour, graph.mix(1.0, colour, shifted(bare, dl), "RGBA", "MULTIPLY"))


def knotted(graph, colour, bare, spec):
    offset = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=KNOT_ATTRIBUTE).outputs["Vector"]
    size = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=KNOT_SIZE_ATTRIBUTE).outputs["Fac"]
    present = graph.math("GREATER_THAN", size, 1e-5)
    distance = graph.vector_math("LENGTH", offset)
    ratio = graph.math("DIVIDE", distance, graph.math("MAXIMUM", size, 1e-5))
    inside = graph.math("MULTIPLY", graph.map_range(ratio, 1.05, 0.9), present)
    rings = graph.math("FRACT", graph.math("DIVIDE", distance, spec.ring_width * KNOT_RINGS))
    latewood = graph.map_range(rings, 0.6, 0.9)
    halo = graph.math("MULTIPLY", graph.map_range(ratio, HALO, 1.0, interpolation="SMOOTHSTEP"), present)
    rim = graph.math("MULTIPLY", graph.map_range(graph.math("ABSOLUTE", graph.math("SUBTRACT", ratio, 1.0)), DEAD_RIM, 0.0), present)
    colour = darken(graph, colour, halo, bare, HALO_DARKER)
    colour = darken(graph, colour, inside, bare, KNOT_DARKER)
    colour = darken(graph, colour, graph.math("MULTIPLY", inside, latewood), bare, KNOT_RING_DARKER)
    return darken(graph, colour, rim, bare, DEAD_RIM_DARKER)
