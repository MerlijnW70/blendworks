import math

GRAIN_ATTRIBUTE = "grain"
FIBRE_ATTRIBUTE = "fibre"
PIECE_ATTRIBUTE = "wood_piece"
LOG_RADIUS_ATTRIBUTE = "wood_log_radius"
CHECKS_ATTRIBUTE = "checks"
LATHE_ATTRIBUTE = "lathe_pitch"
PLY_ATTRIBUTE = "ply"
PLIES_ATTRIBUTE = "wood_plies"
PIECE_SPREAD = 37.0
RAY_RADIAL_RUN = 0.03
RAY_WANDER = 3.0
RAY_WANDER_SOURCE = "rays are not flat planes: they wander a few ray spacings sideways as they run out through the rings, so a radial cut crosses each one in an irregular fleck (Panshin and de Zeeuw 1980)"
RAY_SOURCE = ("a ray is a thin radial ribbon a few cells wide and up to several centimetres tall along the grain: a tangential face cuts it into a fine streak "
              "as wide as the ray, a radial face runs along it and shows a fleck as long as the cut stays inside it (Panshin and de Zeeuw 1980; Hoadley 2000)")
CHECK_SOURCE = "end grain dries and shrinks faster than the wood behind it and splits along the rays into checks (Wood Handbook, FPL-GTR-282, ch. 4)"
CHECK_COUNT = 9.0
CHECK_WIDTH = 0.00035
CHECK_REACH = (0.04, 0.15)
CHECK_OPENING = 3.0
LENGTH_ATTRIBUTE = "wood_length"
CHECK_REACH_SOURCE = "a drying check opens widest at the end and runs a few centimetres to a hand's width into the face along a ray before it closes (Wood Handbook, FPL-GTR-282, ch. 4 on end checks; reach is an estimate)"
LATHE_PITCH = 0.0008
LATHE_SOURCE = "a skew or gouge fed along a spinning part leaves ridges at its feed per turn, about 0.5-1 mm on hand-fed spindle work (Raffan, Turning Wood, 2008)"
PLY_LINE = 0.07
PLY_TONE = 0.06
PLY_SOURCE = "a bent lamination shows a thin darker glue line between the plies on its edges, and each ply's veneer is a little different in tone"


def vec(graph, x, y, z):
    return graph.node("ShaderNodeCombineXYZ", {"X": x, "Y": y, "Z": z}).outputs["Vector"]


def surface_attribute(graph, name, output="Fac"):
    return graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=name).outputs[output]


def grain_frame(graph):
    grain = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=GRAIN_ATTRIBUTE).outputs["Vector"]
    parts = graph.node("ShaderNodeSeparateXYZ", {"Vector": grain}).outputs
    shift = graph.math("MULTIPLY", surface_attribute(graph, PIECE_ATTRIBUTE), PIECE_SPREAD)
    return parts["X"], parts["Y"], parts["Z"], shift


def polar(graph, u, v):
    radius = graph.math("SQRT", graph.math("ADD", graph.math("MULTIPLY", u, u), graph.math("MULTIPLY", v, v)))
    return radius, graph.math("ARCTAN2", v, u)


def ring_field(graph, along, u, v, shift, spec, figure):
    radius, _ = polar(graph, u, v)
    wander = graph.noise(vec(graph, graph.math("MULTIPLY_ADD", along, 0.5, shift), u, v), 6.0, detail=3.0, roughness=0.55)
    interlock = graph.math("MULTIPLY", graph.math("SUBTRACT", wander.outputs["Fac"], 0.5), spec.ring_width * (2.0 + 10.0 * spec.interlock) * figure)
    years = graph.noise(vec(graph, radius, shift, 0.0), 1.0 / (spec.ring_width * 6.0), detail=1.0)
    stretch = graph.math("MULTIPLY_ADD", graph.math("SUBTRACT", years.outputs["Fac"], 0.5), 0.6, 1.0)
    phase = graph.math("DIVIDE", graph.math("ADD", radius, interlock), graph.math("MULTIPLY", stretch, spec.ring_width))
    return radius, graph.math("FRACT", phase)


def latewood_of(graph, fraction, spec):
    if spec.porosity == "conifer":
        rise = graph.map_range(fraction, 0.55, 0.8)
        return graph.math("MULTIPLY", rise, graph.map_range(fraction, 1.0, 0.97))
    if spec.porosity in ("ring", "semi"):
        rise = graph.map_range(fraction, 0.25, 0.55)
        plateau = graph.math("MULTIPLY", rise, graph.map_range(fraction, 1.0, 0.9))
        band = graph.math("MULTIPLY", graph.map_range(fraction, 0.2, 0.08), graph.map_range(fraction, 0.0, 0.03))
        return graph.math("MAXIMUM", graph.math("MULTIPLY", plateau, 0.55), band)
    return graph.math("MULTIPLY", graph.map_range(fraction, 0.8, 0.97), graph.map_range(fraction, 1.0, 0.985))


def pores_of(graph, along, u, v, shift, fraction, spec):
    if spec.pore_size <= 0.0:
        return graph.value(0.0)
    scale = 1.0 / (spec.pore_size * 4.0)
    cells = graph.voronoi(vec(graph, graph.math("MULTIPLY_ADD", along, scale * 0.06, shift), graph.math("MULTIPLY", u, scale), graph.math("MULTIPLY", v, scale)), 1.0)
    dots = graph.map_range(cells.outputs["Distance"], 0.28, 0.12)
    if spec.porosity == "ring":
        return graph.math("MULTIPLY", dots, graph.map_range(fraction, 0.3, 0.12))
    return graph.math("MULTIPLY", dots, 0.55)


def rays_of(graph, along, u, v, radius, shift, spec, figure):
    _, angle = polar(graph, u, v)
    spacing = spec.ray_width / max(min(spec.ray_share * figure, 0.6), 1e-3)
    wander = graph.noise(vec(graph, graph.math("DIVIDE", along, spec.ray_height * 3.0), graph.math("DIVIDE", radius, RAY_RADIAL_RUN * 0.5), shift), 1.0, detail=2.0)
    drift = graph.math("MULTIPLY", graph.math("SUBTRACT", wander.outputs["Fac"], 0.5), RAY_WANDER)
    tangential = graph.math("ADD", graph.math("DIVIDE", graph.math("MULTIPLY", angle, radius), spacing), drift)
    lengthwise = graph.math("DIVIDE", graph.math("ADD", along, shift), spec.ray_height)
    cells = graph.voronoi(vec(graph, tangential, lengthwise, graph.math("DIVIDE", radius, RAY_RADIAL_RUN)), 1.0)
    centre = graph.node("ShaderNodeSeparateXYZ", {"Vector": cells.outputs["Position"]}).outputs
    tallness = graph.math("MULTIPLY_ADD", graph.node("ShaderNodeSeparateColor", {"Color": cells.outputs["Color"]}).outputs["Red"], 0.8, 0.2)
    across = graph.math("ABSOLUTE", graph.math("MULTIPLY", graph.math("SUBTRACT", tangential, centre["X"]), spacing))
    tall = graph.math("DIVIDE", graph.math("ABSOLUTE", graph.math("SUBTRACT", lengthwise, centre["Y"])), tallness)
    sheet = graph.map_range(across, spec.ray_width * 0.5, spec.ray_width * 0.3)
    lens = graph.map_range(graph.math("ADD", tall, graph.math("MULTIPLY", across, 0.5 / spec.ray_width)), 0.5, 0.35)
    return graph.math("MULTIPLY", graph.math("MULTIPLY", sheet, lens), min(1.0, figure))


def fibres_of(graph, along, u, v, shift):
    streak = graph.noise(vec(graph, graph.math("MULTIPLY_ADD", along, 4.0, shift), graph.math("MULTIPLY", u, 500.0), graph.math("MULTIPLY", v, 500.0)), 1.0, detail=4.0, roughness=0.6)
    return graph.map_range(streak.outputs["Fac"], 0.3, 0.7)


def end_grain(graph):
    fibre = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=FIBRE_ATTRIBUTE).outputs["Vector"]
    fibre = graph.node("ShaderNodeVectorTransform", {"Vector": fibre}, vector_type="VECTOR", convert_from="OBJECT", convert_to="WORLD").outputs["Vector"]
    normal = graph.node("ShaderNodeNewGeometry").outputs["Normal"]
    facing = graph.math("ABSOLUTE", graph.vector_math("DOT_PRODUCT", graph.vector_math("NORMALIZE", fibre), normal))
    return graph.map_range(facing, 0.7, 0.85)


def end_checks(graph, along, u, v, radius, shift, ends):
    amount = surface_attribute(graph, CHECKS_ATTRIBUTE)
    _, angle = polar(graph, u, v)
    wobble = graph.noise(vec(graph, graph.math("MULTIPLY", radius, 60.0), shift, 0.0), 1.0, detail=2.0).outputs["Fac"]
    turns = graph.math("MULTIPLY_ADD", angle, CHECK_COUNT / math.tau, graph.math("MULTIPLY", wobble, 0.15))
    nearest = graph.math("ROUND", turns)
    arc = graph.math("MULTIPLY", graph.math("ABSOLUTE", graph.math("SUBTRACT", turns, nearest)), graph.math("MULTIPLY", radius, math.tau / CHECK_COUNT))
    pick = graph.noise(vec(graph, nearest, shift, 1.7), 0.73, detail=0.0).outputs["Fac"]
    near_end = towards_end(graph, along, pick)
    width = graph.math("MULTIPLY", graph.math("MULTIPLY_ADD", near_end, CHECK_OPENING, 1.0), CHECK_WIDTH)
    line = graph.map_range(arc, width, 0.0)
    chosen = graph.math("LESS_THAN", graph.map_range(pick, 0.35, 0.65), amount)
    return graph.math("MULTIPLY", graph.math("MULTIPLY", line, chosen), graph.math("MAXIMUM", ends, near_end))


def towards_end(graph, along, pick):
    length = surface_attribute(graph, LENGTH_ATTRIBUTE)
    from_end = graph.math("MINIMUM", along, graph.math("SUBTRACT", length, along))
    reach = graph.map_range(pick, 0.0, 1.0, CHECK_REACH[0], CHECK_REACH[1])
    return graph.math("MULTIPLY", graph.map_range(from_end, reach, 0.0), graph.math("GREATER_THAN", length, 0.0))


def lathe_ridges(graph, along):
    pitch = surface_attribute(graph, LATHE_ATTRIBUTE)
    turned = graph.math("GREATER_THAN", pitch, 0.0)
    phase = graph.math("DIVIDE", graph.math("MULTIPLY", along, math.tau), graph.math("MAXIMUM", pitch, 1e-4))
    return graph.math("MULTIPLY", graph.math("MULTIPLY", graph.math("SINE", phase), 0.35), turned)


def ply_lines(graph, colour, glue_line):
    ply = surface_attribute(graph, PLY_ATTRIBUTE)
    index = graph.math("FLOOR", ply)
    offset = graph.math("ABSOLUTE", graph.math("SUBTRACT", ply, graph.math("ROUND", ply)))
    plies = surface_attribute(graph, PLIES_ATTRIBUTE)
    within = graph.math("MULTIPLY", graph.math("GREATER_THAN", ply, 0.5), graph.math("LESS_THAN", ply, graph.math("SUBTRACT", plies, 0.5)))
    inside = graph.math("MULTIPLY", within, graph.math("LESS_THAN", offset, PLY_LINE))
    tone = graph.math("MULTIPLY", graph.math("SUBTRACT", graph.math("FRACT", graph.math("MULTIPLY", graph.math("SINE", graph.math("MULTIPLY", index, 12.9898)), 43758.5453)), 0.5),
                      graph.math("MULTIPLY", graph.math("GREATER_THAN", ply, 0.001), 2.0 * PLY_TONE))
    colour = graph.mix(1.0, colour, graph.vector_math("ADD", vec(graph, tone, tone, tone), (1.0, 1.0, 1.0)), "RGBA", "MULTIPLY")
    return graph.mix(graph.math("MULTIPLY", inside, 0.8), colour, glue_line)
