"""Sandstone beds: thickness, laminae, colour and relief that change from bed to bed and along each bed.

Sources (docs/research/rock-realism.md):
- Bed thicknesses of sandstone successions are log-normal (Talling 2001; Carlson and Grotzinger 2001); here a bed is a cell
  of a jittered one-dimensional lattice of a bed coordinate, BED_JITTER of a bed; the coordinate stretches and squeezes
  with height (a monotone warp of SWELL beds over 1 / SWELL_SCALE beds), so neighbouring beds differ widely in thickness,
  and a smooth field moves it by up to PINCH of a bed over PINCH_LENGTH beds sideways, so a bed swells and thins along its
  length and some pinch out between their neighbours.
- Laminae are under 1 cm and thin beds 3 to 10 cm (Campbell 1967). A share CROSS_SHARE of the beds is cross-bedded: its
  laminae are foresets dipping at up to FORESET_DIP, below the angle of repose of sand, about 30 degrees (Allen 1963), each
  set to its own direction, truncated at the bed's top and base.
- Iron oxide stains sandstone in patches and along the more porous beds (Liesegang banding and mottling, Ortoleva 1994).
- Beds weather back unevenly on steep faces: softer, less cemented beds recess behind harder ones by up to RECESS relief
  units (8 mm at the stone preset's 2 mm bump), stepping over a ramp of 2 LIP of a bed, so a hard bed keeps a lip over a
  soft one, and bedding planes open into grooves.
"""
from .procedural import seed_offset

BED_JITTER = 1.0
PINCH = 0.8
PINCH_LENGTH = 6.0
SWELL = 1.6
SWELL_SCALE = 0.5
CROSS_SHARE = 0.45
FORESET_DIP = 0.5
LAMINA_RANGE = (1.0, 2.5)
IRON_PATCH = 0.12
IRON_COLOR = (0.2, 0.075, 0.025)
PALE_COLOR = (0.38, 0.32, 0.24)
RECESS = 4.0
LIP = 0.08
PLANE_GROOVE = 0.3
GROOVE_DEPTH = 0.25


def separated(graph, vector):
    return graph.node("ShaderNodeSeparateXYZ", {"Vector": vector}).outputs


def bed_coordinate(graph, vector, bed):
    """The bed coordinate: height over the mean bed thickness, moved by a smooth field of PINCH beds that changes over
    PINCH_LENGTH beds sideways and a few beds upward."""
    scaled = graph.vector_math("MULTIPLY", vector, (1.0 / (PINCH_LENGTH * bed), 1.0 / (PINCH_LENGTH * bed), 1.0 / (1.5 * bed)))
    field = graph.noise(graph.vector_math("ADD", scaled, seed_offset(211)), 1.0, detail=2.0, roughness=0.5).outputs["Factor"]
    height = graph.math("DIVIDE", separated(graph, vector)["Z"], bed)
    swell = graph.node("ShaderNodeTexNoise", {"W": height, "Scale": SWELL_SCALE, "Detail": 2.0}, noise_dimensions="1D").outputs["Factor"]
    height = graph.math("MULTIPLY_ADD", graph.math("SUBTRACT", swell, 0.5), SWELL, height)
    return graph.math("MULTIPLY_ADD", graph.math("SUBTRACT", field, 0.5), 2.0 * PINCH, height)


def beds(graph, coordinate):
    """The bed a point is in: a one-dimensional Voronoi cell of the bed coordinate, its three random draws, a fourth to
    sixth by white noise of the cell, and the distance to the nearest bedding plane in beds."""
    cell = graph.node("ShaderNodeTexVoronoi", {"W": coordinate, "Scale": 1.0, "Randomness": BED_JITTER}, voronoi_dimensions="1D", feature="F1")
    edge = graph.node("ShaderNodeTexVoronoi", {"W": coordinate, "Scale": 1.0, "Randomness": BED_JITTER}, voronoi_dimensions="1D", feature="DISTANCE_TO_EDGE")
    draws = graph.node("ShaderNodeSeparateColor", {"Color": cell.outputs["Color"]}).outputs
    more = graph.node("ShaderNodeTexWhiteNoise", {"W": graph.math("ADD", cell.outputs["W"], 17.3)}, noise_dimensions="1D").outputs["Color"]
    extra = graph.node("ShaderNodeSeparateColor", {"Color": more}).outputs
    return cell.outputs["W"], [draws[0], draws[1], draws[2], extra[0], extra[1], extra[2]], edge.outputs["Distance"]


def hardness_at(graph, coordinate, shift):
    cell = graph.node("ShaderNodeTexVoronoi", {"W": graph.math("ADD", coordinate, shift), "Scale": 1.0, "Randomness": BED_JITTER}, voronoi_dimensions="1D", feature="F1")
    return graph.node("ShaderNodeSeparateColor", {"Color": cell.outputs["Color"]}).outputs[2]


def weathered_back(graph, coordinate):
    """How far a point's bed has weathered back, 0 for the hardest to -1 for the softest: one less the bed's hardness,
    averaged with the beds LIP of a bed above and below, so the face steps between beds over a short ramp instead of a
    cliff a displaced surface would tear at."""
    total = graph.value(0.0)
    for shift in (-LIP, 0.0, LIP):
        total = graph.math("ADD", total, hardness_at(graph, coordinate, shift))
    return graph.math("SUBTRACT", graph.math("DIVIDE", total, 3.0), 1.0)


def steep(graph):
    """1 on steep faces, where beds crop out and weather back, falling to 0 on faces within about 25 degrees of level."""
    normal = graph.node("ShaderNodeNewGeometry").outputs["Normal"]
    level = graph.math("ABSOLUTE", graph.node("ShaderNodeSeparateXYZ", {"Vector": normal}).outputs["Z"])
    return graph.map_range(level, 0.6, 0.9, 1.0, 0.0)


def laminae(graph, vector, table, draws):
    """The laminae of a bed: horizontal, or for a cross-bedded bed foresets dipping at up to FORESET_DIP towards the bed's
    own direction, each bed with its lamina thickness drawn from LAMINA_RANGE times the table's."""
    x, y, z = (separated(graph, vector)[axis] for axis in "XYZ")
    crossed = graph.math("LESS_THAN", draws[3], CROSS_SHARE)
    turn = graph.math("MULTIPLY", draws[4], 6.2832)
    across = graph.math("ADD", graph.math("MULTIPLY", x, graph.math("COSINE", turn)), graph.math("MULTIPLY", y, graph.math("SINE", turn)))
    dip = graph.math("MULTIPLY", crossed, graph.math("MULTIPLY_ADD", draws[5], 0.5 * FORESET_DIP, 0.5 * FORESET_DIP))
    level = graph.math("MULTIPLY_ADD", across, dip, z)
    thickness = graph.math("MULTIPLY", graph.map_range(draws[5], 0.0, 1.0, *LAMINA_RANGE), table["lamina"])
    return graph.math("SINE", graph.math("MULTIPLY", graph.math("DIVIDE", level, thickness), 6.2832))


def sandstone(graph, vector, table):
    """Colour and relief of sandstone: beds of their own tone (buff, banded or pale), laminae that are flat or cross-bedded,
    fine speckle of sand grains, iron stain in patches that favours some beds; soft beds and bedding planes recessed."""
    bed = table["bed"]
    coordinate = bed_coordinate(graph, vector, bed)
    bed_id, draws, plane = beds(graph, coordinate)
    tone = graph.mix(graph.map_range(draws[0], 0.45, 0.8), table["color"], table["band_color"])
    tone = graph.mix(graph.map_range(draws[0], 0.12, 0.0), tone, PALE_COLOR)
    lamina = laminae(graph, vector, table, draws)
    speck = graph.noise(vector, 0.5 / max(table["grain"], 1e-4), detail=1.0).outputs["Factor"]
    fine = graph.map_range(graph.math("MULTIPLY_ADD", lamina, 0.03, speck), 0.2, 1.1, 0.72, 1.2)
    color = graph.mix(1.0, tone, graph.node("ShaderNodeCombineXYZ", {"X": fine, "Y": fine, "Z": fine}).outputs[0], blend="MULTIPLY")
    patches = graph.noise(graph.vector_math("ADD", vector, seed_offset(223)), 1.0 / IRON_PATCH, detail=4.0, roughness=0.6).outputs["Factor"]
    porous = graph.map_range(draws[1], 0.3, 0.9, 0.0, 0.35)
    iron = graph.map_range(graph.math("ADD", patches, porous), 0.62, 0.78)
    color = graph.mix(graph.math("MULTIPLY", iron, 0.7), color, IRON_COLOR)
    recess = graph.math("MULTIPLY", graph.math("MULTIPLY", weathered_back(graph, coordinate), RECESS), steep(graph))
    groove = graph.math("MULTIPLY", graph.map_range(plane, 0.0, PLANE_GROOVE, -GROOVE_DEPTH, 0.0, "SMOOTHSTEP"), steep(graph))
    soft_laminae = graph.math("MULTIPLY", lamina, 0.5 * table["relief_share"]["bedding"])
    relief = graph.math("ADD", graph.math("ADD", recess, groove), soft_laminae)
    grain = graph.math("MULTIPLY", graph.math("SUBTRACT", speck, 0.5), 2.0 * table["relief_share"]["grain"])
    return color, graph.math("ADD", relief, grain), {"rock_bed": graph.math("FRACT", graph.math("MULTIPLY", bed_id, 0.618034))}
