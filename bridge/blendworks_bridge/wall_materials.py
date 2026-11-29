"""Wall finishes as materials: plaster with its waviness, emulsion paint over plaster with a roller's stipple, and
wallpaper printed with a repeating pattern in roll widths."""

import math

from . import interior_masks, interior_materials

PATTERNS = ("stripes", "diamonds", "dots")
SEAM_WIDTH = 0.0015


def plaster(ctx, name, colour):
    material = interior_materials.preset(ctx, name, {"concrete": {"color": colour, "variation": 0.12, "pores": 0.05, "roughness": 0.9, "bump": 0.3}})
    interior_masks.relief(material, 1.2, 0.5)
    return material


def paint(ctx, name, colour):
    material = interior_materials.preset(ctx, name, {"concrete": {"color": colour, "variation": 0.04, "pores": 0.0, "roughness": 0.9, "bump": 0.15}})
    interior_masks.layer(material, {"paint": {"color": colour, "finish": "matte", "substrate": "undercoat"}}, lambda graph: graph.value(1.0), kind="finish")
    interior_masks.relief(material, 1.0, 0.35)
    interior_masks.relief(material, 260.0, 0.04, (1.0, 1.0, 0.5))
    return material


def uv_parts(graph):
    split = graph.node("ShaderNodeSeparateXYZ", {"Vector": graph.node("ShaderNodeTexCoord").outputs["UV"]})
    return split.outputs["X"], split.outputs["Y"]


def fraction(graph, value, period):
    return graph.math("FRACT", graph.math("DIVIDE", value, period))


def pattern_mask(graph, pattern, repeat):
    """The printed figure on metre UVs (along the wall, up): stripes, a half-drop diamond lattice, or dots."""
    u, v = uv_parts(graph)
    if pattern == "stripes":
        wave = graph.math("SINE", graph.math("MULTIPLY", u, 2.0 * math.pi / repeat))
        return graph.map_range(wave, 0.2, 0.35)
    column = graph.math("FLOOR", graph.math("DIVIDE", u, repeat / 2.0))
    drop = graph.math("MULTIPLY", graph.math("MODULO", column, 2.0), 0.5)
    fu = graph.math("ABSOLUTE", graph.math("SUBTRACT", fraction(graph, u, repeat / 2.0), 0.5))
    fv = graph.math("ABSOLUTE", graph.math("SUBTRACT", graph.math("FRACT", graph.math("ADD", graph.math("DIVIDE", v, repeat), drop)), 0.5))
    if pattern == "diamonds":
        return graph.map_range(graph.math("ADD", fu, fv), 0.36, 0.34)
    radius = graph.math("SQRT", graph.math("ADD", graph.math("MULTIPLY", fu, fu), graph.math("MULTIPLY", fv, fv)))
    return graph.map_range(radius, 0.13, 0.11)


def seams(graph, roll):
    u, _ = uv_parts(graph)
    near = graph.math("MULTIPLY", graph.math("MINIMUM", fraction(graph, u, roll), graph.math("SUBTRACT", 1.0, fraction(graph, u, roll))), roll)
    return graph.map_range(near, SEAM_WIDTH * 0.5, SEAM_WIDTH, 1.0, 0.0)


def wallpaper(ctx, name, colour, ink, pattern, repeat, roll):
    material = interior_materials.preset(ctx, name, {"paper": {"color": colour, "coordinates": "uv"}})
    interior_masks.layer(material, {"paper": {"color": ink, "coordinates": "uv"}}, lambda graph: pattern_mask(graph, pattern, repeat), kind="finish")
    interior_masks.layer(material, {"paper": {"color": [min(1.0, value * 1.12) for value in colour], "coordinates": "uv"}},
                         lambda graph: seams(graph, roll), 0.8, kind="finish")
    return material
