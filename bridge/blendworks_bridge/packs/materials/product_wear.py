"""Wear and age of product materials: smudges and fingerprints, worn edges, directional scratches and cavity dust."""

import math

from ...core.limits import FRACTION, LEAST_SCRATCH_DENSITY, MAX_SCRATCH_DENSITY
from ..materials.occlusion import FULL_OCCLUSION, SAMPLES
from ..materials.procedural import preset_vector
from ..materials.scratches import DIRECTIONS, SCRATCH_DIRECTION_HELP, scratch_axis_schema, scratch_lines
from ...core.schema import color, number, string

EDGE_REACH = 0.008
EDGE_TURN = 0.03
EDGE_GAIN = 1.2
CHIP_FREQUENCY = 90.0
PRINT_FILM = 0.4
CAVITY_REACH = 0.02
SMUDGE_FREQUENCY = 5.0
FINGER_SPACING = 0.04
PRINT_RADIUS = 0.3
PRINT_EDGE = 0.06
RIDGE_PERIOD = 0.0005
PRINT_SHARE = 0.6
RESIDUE_ROUGHNESS = 0.38
RESIDUE_STRENGTH = 0.8
SMUDGE_STRENGTH = 0.55
DUST_ROUGHNESS = 0.95
DUST_OPACITY = 0.9
UP_SHARE = 0.55
BORDER = 0.2
FLOOR = 0.05
SCRATCH_WIDTH = 0.02
SCRATCH_FREQUENCY = 6.0
SCRATCH_ROUGHNESS = 0.3
DEFAULT_DUST = [0.32, 0.29, 0.25]


def wear_schema(scratches=False):
    fields = {
        "wear": number("Handling wear, 0 to 1: smudges and fingerprints on glossy surfaces, worn and chipped edges, scratches on metal.", 0.0, FRACTION, 0.0),
        "dust": number("Dust, 0 to 1: settles in cavities first, then on surfaces that face up.", 0.0, FRACTION, 0.0),
        "dust_color": color("Dust colour, linear RGB.", DEFAULT_DUST, False),
    }
    if scratches:
        fields.update({
            "scratch_direction": string(SCRATCH_DIRECTION_HELP, DIRECTIONS, "x"),
            "scratch_axis": scratch_axis_schema(),
            "scratch_scale": number("Scratch density multiplier.", LEAST_SCRATCH_DENSITY, MAX_SCRATCH_DENSITY, 1.0),
        })
    return fields


def occlusion_mask(graph, distance, inside):
    """Occlusion by the object's own geometry only, so its wear and dust follow its own edges and cavities wherever it stands."""
    node = graph.node("ShaderNodeAmbientOcclusion", {"Distance": distance}, inside=inside, only_local=True, samples=SAMPLES)
    return graph.map_range(graph.math("SUBTRACT", 1.0, node.outputs["AO"]), 0.0, FULL_OCCLUSION)


def threshold(graph, value, amount):
    """Share amount of the mask's range switched on, from its highest values down, with a soft border; where the mask
    is 0 the wear never reaches, however high the amount."""
    middle = max(FLOOR, 1.0 - amount * (1.0 + BORDER))
    return graph.map_range(value, middle, middle + BORDER)


def breakup(graph, p, salt, frequency):
    noise = graph.noise(preset_vector(graph, p, salt=salt), frequency, detail=4.0, roughness=0.6)
    return graph.map_range(noise.outputs["Factor"], 0.3, 0.7)


def exposure(graph):
    """1 on open, convex surfaces that hands and cloths reach, falling into cavities."""
    return graph.math("SUBTRACT", 1.0, occlusion_mask(graph, CAVITY_REACH, False))


def up_facing(graph):
    normal = graph.node("ShaderNodeNewGeometry").outputs["Normal"]
    up = graph.node("ShaderNodeSeparateXYZ", {"Vector": normal}).outputs["Z"]
    return graph.map_range(up, 0.3, 1.0)


def fingerprints(graph, p):
    """Sparse prints about one finger wide, each a film of grease with concentric ridges half a millimetre apart."""
    cells = graph.voronoi(preset_vector(graph, p, salt=11), 1.0 / FINGER_SPACING)
    chance = graph.node("ShaderNodeSeparateColor", {"Color": cells.outputs["Color"]}).outputs["Red"]
    chosen = graph.math("LESS_THAN", chance, PRINT_SHARE * p["wear"])
    distance = cells.outputs["Distance"]
    patch = graph.map_range(distance, PRINT_RADIUS - PRINT_EDGE, PRINT_RADIUS, 1.0, 0.0)
    wobble = graph.noise(preset_vector(graph, p, salt=12), 1.0 / FINGER_SPACING, detail=2.0).outputs["Factor"]
    radius = graph.math("MULTIPLY_ADD", wobble, 0.15, distance)
    phase = graph.math("MULTIPLY", radius, 2.0 * math.pi * FINGER_SPACING / RIDGE_PERIOD)
    ridges = graph.math("MULTIPLY_ADD", graph.math("SINE", phase), 0.5, 0.5)
    film = graph.math("MULTIPLY_ADD", ridges, 1.0 - PRINT_FILM, PRINT_FILM)
    return graph.math("MULTIPLY", graph.math("MULTIPLY", chosen, patch), film)


def smudges(graph, p):
    patches = breakup(graph, p, 13, SMUDGE_FREQUENCY)
    return graph.math("MULTIPLY", threshold(graph, patches, p["wear"] * 0.6), SMUDGE_STRENGTH)


def handling(graph, p):
    """Grease of hands on open surfaces: fingerprints and smudges, kept out of cavities."""
    residue = graph.math("MAXIMUM", fingerprints(graph, p), smudges(graph, p))
    return graph.math("MULTIPLY", residue, exposure(graph))


def convex_edges(graph):
    """Edges from how far a rounded normal (the Bevel node, EDGE_REACH in radius) turns from the true one, kept to convex
    edges by leaving out cavities; unlike inward occlusion it does not mistake a thin wall for an edge."""
    rounded = graph.node("ShaderNodeBevel", {"Radius": EDGE_REACH}, samples=8).outputs["Normal"]
    normal = graph.node("ShaderNodeNewGeometry").outputs["Normal"]
    turn = graph.math("SUBTRACT", 1.0, graph.vector_math("DOT_PRODUCT", rounded, normal))
    return graph.math("MULTIPLY", graph.map_range(turn, 0.0, EDGE_TURN), graph.math("SUBTRACT", 1.0, occlusion_mask(graph, CAVITY_REACH, False)))


def edges(graph, p):
    raw = graph.math("MULTIPLY", convex_edges(graph), breakup(graph, p, 14, CHIP_FREQUENCY))
    return threshold(graph, raw, min(1.0, p["wear"] * EDGE_GAIN))


def dust(graph, p):
    cavity = occlusion_mask(graph, CAVITY_REACH, False)
    settled = graph.math("MAXIMUM", cavity, graph.math("MULTIPLY", up_facing(graph), UP_SHARE))
    raw = graph.math("MULTIPLY", settled, graph.math("MULTIPLY_ADD", breakup(graph, p, 15, 25.0), 0.4, 0.6))
    return graph.math("MULTIPLY", threshold(graph, raw, p["dust"]), DUST_OPACITY)


def scratches(graph, p):
    lines = scratch_lines(graph, preset_vector(graph, p), p, SCRATCH_WIDTH, SCRATCH_FREQUENCY)
    density = threshold(graph, breakup(graph, p, 16, 3.0), p["wear"])
    return graph.math("MULTIPLY", lines, density)


def greasy(graph, roughness, residue):
    """Finger grease levels a glossy surface's roughness towards that of a thin sebum film."""
    film = graph.math("MAXIMUM", roughness, RESIDUE_ROUGHNESS)
    return graph.mix(graph.math("MULTIPLY", residue, RESIDUE_STRENGTH), roughness, film, "FLOAT")


def apply_handling(graph, p, channels, glossy):
    """Fingerprints and smudges on the glossy roughness inputs named in glossy (Roughness or a Principled input)."""
    if p["wear"] <= 0.0:
        return channels
    residue = handling(graph, p)
    for key in glossy:
        if key == "roughness":
            channels["roughness"] = greasy(graph, channels["roughness"], residue)
        else:
            channels["inputs"][key] = greasy(graph, channels["inputs"][key], residue)
    channels["height"] = graph.math("SUBTRACT", channels["height"], graph.math("MULTIPLY", residue, 0.1))
    return channels


def apply_scratches(graph, p, channels):
    if p["wear"] <= 0.0:
        return channels
    lines = scratches(graph, p)
    channels["roughness"] = graph.math("MULTIPLY_ADD", lines, SCRATCH_ROUGHNESS, channels["roughness"], clamp=True)
    channels["height"] = graph.math("SUBTRACT", channels["height"], lines)
    return channels


def apply_edges(graph, p, channels, worn):
    """Blend the worn look (a dict of channel values, Principled inputs under inputs) in along the worn edges."""
    if p["wear"] <= 0.0:
        return channels
    mask = edges(graph, p)
    blend(graph, channels, mask, worn)
    channels["height"] = graph.math("SUBTRACT", channels["height"], graph.math("MULTIPLY", mask, 0.5))
    return channels


def apply_dust(graph, p, channels):
    if p["dust"] <= 0.0:
        return channels
    mask = dust(graph, p)
    covered = {"base_color": p["dust_color"], "roughness": DUST_ROUGHNESS, "metallic": 0.0, "inputs": {}}
    for key in ("Coat Weight", "Transmission Weight", "Sheen Weight", "Subsurface Weight"):
        if key in channels["inputs"]:
            covered["inputs"][key] = 0.0
    blend(graph, channels, mask, covered)
    channels["height"] = graph.math("MULTIPLY_ADD", mask, 0.3, channels["height"])
    return channels


def blend(graph, channels, mask, target):
    for key, value in target.items():
        if key == "inputs":
            for name, item in value.items():
                channels["inputs"][name] = mixed(graph, mask, channels["inputs"].get(name, 0.0), item)
        else:
            channels[key] = mixed(graph, mask, channels[key], value)


def mixed(graph, mask, first, second):
    is_colour = isinstance(first, (list, tuple)) or isinstance(second, (list, tuple)) or getattr(first, "type", None) == "RGBA" or getattr(second, "type", None) == "RGBA"
    return graph.mix(mask, first, second, "RGBA" if is_colour else "FLOAT")
