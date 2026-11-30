"""Weave structure at the yarn scale as shader nodes: plain, twill, satin, knit and pile, one yarn per unit of thread space."""

import math

WEAVES = ("plain", "twill", "satin", "knit", "pile")
TWILL_REPEAT = 4.0
TWILL_UP = 3.0
SATIN_REPEAT = 5.0
SATIN_STEP = 2.0
PILE_FIBRES = 6.0


def thread_space(graph, vector, threads):
    """Coordinates in yarns: one unit per warp end along u and per weft pick along v."""
    return graph.vector_math("MULTIPLY", vector, (threads, threads, threads))


def components(graph, vector):
    node = graph.node("ShaderNodeSeparateXYZ")
    graph.set(node.inputs[0], vector)
    return node.outputs["X"], node.outputs["Y"]


def yarn_profile(graph, fraction):
    """The rounded height across one yarn: sin(pi * f), 0 at the gaps and 1 on the crown."""
    return graph.math("SINE", graph.math("MULTIPLY", fraction, math.pi))


def interlacing(graph, weave, column, row):
    """1 where the warp yarn lies on top, 0 where the weft does."""
    if weave == "plain":
        return graph.math("FLOORED_MODULO", graph.math("ADD", column, row), 2.0)
    if weave == "twill":
        phase = graph.math("FLOORED_MODULO", graph.math("SUBTRACT", column, row), TWILL_REPEAT)
        return graph.math("LESS_THAN", phase, TWILL_UP)
    phase = graph.math("FLOORED_MODULO", graph.math("ADD", column, graph.math("MULTIPLY", row, SATIN_STEP)), SATIN_REPEAT)
    return graph.math("GREATER_THAN", phase, 0.5)


def woven(graph, weave, vector):
    """Height (0 to 1) and warp share of a woven fabric in thread space."""
    x, y = components(graph, vector)
    column, row = graph.math("FLOOR", x), graph.math("FLOOR", y)
    across, along = graph.math("FRACT", x), graph.math("FRACT", y)
    warp_up = interlacing(graph, weave, column, row)
    warp_height = graph.math("MULTIPLY", yarn_profile(graph, across), graph.math("MULTIPLY_ADD", yarn_profile(graph, along), 0.25, 0.75))
    weft_height = graph.math("MULTIPLY", yarn_profile(graph, along), graph.math("MULTIPLY_ADD", yarn_profile(graph, across), 0.25, 0.75))
    height = graph.mix(warp_up, weft_height, warp_height, "FLOAT")
    return height, warp_up


def knitted(graph, vector):
    """Jersey: columns of V-shaped loops (wales), each loop a leg leaning left and one leaning right."""
    x, y = components(graph, vector)
    across = graph.math("FRACT", x)
    lean = graph.math("ABSOLUTE", graph.math("SUBTRACT", across, 0.5))
    phase = graph.math("FRACT", graph.math("ADD", y, lean))
    leg = yarn_profile(graph, graph.math("FRACT", graph.math("MULTIPLY", across, 2.0)))
    height = graph.math("MULTIPLY", leg, graph.math("MULTIPLY_ADD", yarn_profile(graph, phase), 0.4, 0.6))
    return height, graph.math("LESS_THAN", across, 0.5)


def piled(graph, vector):
    """Cut pile: dense upright fibre tips, several per yarn, with no visible interlacing."""
    tips = graph.voronoi(vector, PILE_FIBRES, feature="F1")
    height = graph.map_range(tips.outputs["Distance"], 0.0, 0.5, 1.0, 0.3)
    return height, graph.value(1.0)


def structure(graph, weave, vector):
    if weave == "knit":
        return knitted(graph, vector)
    if weave == "pile":
        return piled(graph, vector)
    return woven(graph, weave, vector)
