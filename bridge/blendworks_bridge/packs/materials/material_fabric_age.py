"""Age of a fabric's surface: pilling, fading on the faces the light falls on, faint stains and lint, from one age value."""

from ...core.limits import FRACTION
from ...core.schema import number, vector3

LIVED_IN = 0.35
AGE_HELP = "age: 0 is new, 0.35 lived-in (the default), 1 old and worn: pilling, sun fading, faint stains and lint."
PILL_SIZE = 0.0015
PILL_SHARE = 0.22
STAIN_SCALE = 3.0
STAIN_SHARE = 0.14
LINT_SCALE = 220.0
LINT_SHARE = 0.05
FADE_LIFT = 0.12
FADE_GREY = 0.5
STAIN_TINT = [0.62, 0.52, 0.38]
LINT_COLOR = [0.7, 0.7, 0.68]
SUN = [0.3, -0.4, 0.86]
FRAY_AGE = 0.55
EDGE_ATTRIBUTE = "fabric_edge"
FRAY_YARNS = 0.3


def age_schema():
    return {
        "age": number(AGE_HELP, 0.0, FRACTION, LIVED_IN),
        "pilling": number("Pills of tangled fibre on rubbed faces, 0 to 1 (default: from age).", 0.0, FRACTION),
        "fading": number("Fading of the dye on faces turned to the light, 0 to 1 (default: from age).", 0.0, FRACTION),
        "stains": number("Faint stains, 0 to 1 (default: from age).", 0.0, FRACTION),
        "lint": number("Specks of lint and fluff, 0 to 1 (default: from age).", 0.0, FRACTION),
        "fray": number("Frayed hems: loose yarn ends along the cloth's free edges (cloth_item and cloth_drape mark them), 0 to 1 (default: from age, only on old cloth).", 0.0, FRACTION),
        "light": vector3("Direction the light that fades the dye comes from, in world space; a window's daylight.", SUN),
    }


def amounts(p):
    """Each effect's amount: its own value when given, else a share of age that grows as cloth is used and washed."""
    age = p["age"]
    defaults = {"pilling": age ** 1.5, "fading": 0.8 * age, "stains": max(0.0, age - 0.15) * 0.9, "lint": 0.7 * age,
                "fray": max(0.0, age - FRAY_AGE) / (1.0 - FRAY_AGE)}
    return {key: p[key] if p.get(key) is not None else value for key, value in defaults.items()}


def threshold(graph, value, share):
    """1 where value falls in its lowest share, with a soft edge."""
    return graph.map_range(value, share, share * 0.6, 0.0, 1.0)


def fade_mask(graph, p, strength):
    normal = graph.node("ShaderNodeNewGeometry").outputs["Normal"]
    facing = graph.vector_math("DOT_PRODUCT", normal, graph.vector_math("NORMALIZE", list(p["light"])))
    return graph.math("MULTIPLY", graph.math("MAXIMUM", facing, 0.0), strength)


def faded(graph, colour, mask):
    """Dye bleached by light: towards its own grey and a little lighter."""
    grey = graph.node("ShaderNodeRGBToBW")
    graph.set(grey.inputs[0], colour)
    pale = graph.mix(FADE_GREY, colour, grey.outputs[0])
    pale = graph.mix(1.0, pale, [FADE_LIFT] * 3, blend="ADD")
    return graph.mix(mask, colour, pale)


def aged(graph, p, vector, result):
    """Layer the age effects over the weave's channels; at age 0 with no effect given the cloth is untouched."""
    amount = amounts(p)
    colour, roughness, height = result["base_color"], result["roughness"], result["height"]
    if amount["fading"] > 0.0:
        colour = faded(graph, colour, fade_mask(graph, p, amount["fading"]))
    if amount["stains"] > 0.0:
        blot = graph.noise(vector, STAIN_SCALE, detail=4.0, roughness=0.55, distortion=0.4).outputs["Factor"]
        stain = threshold(graph, graph.math("SUBTRACT", 1.0, blot), STAIN_SHARE * amount["stains"])
        colour = graph.mix(graph.math("MULTIPLY", stain, 0.35), colour, STAIN_TINT, blend="MULTIPLY")
    if amount["pilling"] > 0.0:
        pills = graph.voronoi(vector, 1.0 / PILL_SIZE, feature="F1").outputs["Distance"]
        pill = threshold(graph, pills, PILL_SHARE * amount["pilling"])
        colour = graph.mix(graph.math("MULTIPLY", pill, 0.5), colour, graph.mix(0.4, colour, [0.6, 0.6, 0.6]))
        roughness = graph.math("MAXIMUM", roughness, graph.math("MULTIPLY", pill, 0.95))
        height = graph.math("MAXIMUM", height, graph.math("MULTIPLY", pill, 1.6))
    if amount["lint"] > 0.0:
        specks = graph.voronoi(vector, LINT_SCALE, feature="F1").outputs["Distance"]
        lint = threshold(graph, specks, LINT_SHARE * amount["lint"])
        colour = graph.mix(lint, colour, LINT_COLOR)
    if amount["fray"] > 0.0:
        colour, result["alpha"] = frayed(graph, p, colour, amount["fray"])
    result.update(base_color=colour, roughness=roughness, height=height)
    result["age"] = amount
    return result


def frayed(graph, p, colour, amount):
    """Loose yarn ends at the free edges: the edge attribute (1 at the cut edge, 0 a centimetre in) against streaks
    along the yarns, cut out where the weave has come apart and paled where it is loosening."""
    edge = graph.node("ShaderNodeAttribute", attribute_name=EDGE_ATTRIBUTE, attribute_type="GEOMETRY").outputs["Fac"]
    uv = graph.node("ShaderNodeTexCoord").outputs["UV"]
    yarns = graph.noise(graph.vector_math("MULTIPLY", uv, (p["threads"] * FRAY_YARNS, 4.0, 1.0)), 1.0, detail=3.0).outputs["Factor"]
    reach = graph.math("MULTIPLY", edge, amount)
    loose = graph.math("GREATER_THAN", graph.math("MULTIPLY_ADD", reach, 0.8, graph.math("MULTIPLY", yarns, 0.5)), 0.75)
    pale = graph.mix(graph.math("MULTIPLY", reach, 0.6), colour, graph.mix(0.5, colour, [0.8, 0.78, 0.72]))
    return pale, graph.math("SUBTRACT", 1.0, loose)
