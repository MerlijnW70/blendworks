"""The fabric material preset: weave at the yarn scale, fibre sheen, grazing fuzz, a woven or printed pattern, and age."""

from .material_fabric_age import AGE_HELP, aged, age_schema
from .material_weave import WEAVES, components, structure, thread_space
from ...core.limits import FEWEST_THREADS, FRACTION, TEXTURE_FREQUENCY
from .procedural import preset_vector
from ...core.schema import color, length, number, string

LOOKS = {
    "silk": {"weave": "satin", "threads": 5200.0, "ior": 1.345, "sheen": 0.25, "sheen_roughness": 0.35,
               "anisotropic": 0.7, "roughness": 0.35, "color": [0.55, 0.08, 0.1]},
    "cotton": {"weave": "plain", "threads": 4400.0, "ior": 1.53, "sheen": 0.15, "sheen_roughness": 0.5,
               "anisotropic": 0.0, "roughness": 0.8, "color": [0.7, 0.7, 0.68]},
    "linen": {"weave": "plain", "threads": 2000.0, "ior": 1.46, "sheen": 0.12, "sheen_roughness": 0.6,
               "anisotropic": 0.0, "roughness": 0.75, "color": [0.72, 0.68, 0.6]},
    "wool": {"weave": "twill", "threads": 2600.0, "ior": 1.55, "sheen": 0.35, "sheen_roughness": 0.45,
               "anisotropic": 0.0, "roughness": 0.85, "color": [0.3, 0.27, 0.24]},
    "denim": {"weave": "twill", "threads": 2400.0, "ior": 1.53, "sheen": 0.1, "sheen_roughness": 0.6,
               "anisotropic": 0.0, "roughness": 0.85, "color": [0.06, 0.1, 0.2]},
    "velvet": {"weave": "pile", "threads": 3000.0, "ior": 1.53, "sheen": 1.0, "sheen_roughness": 0.3,
               "anisotropic": 0.0, "roughness": 0.9, "color": [0.12, 0.2, 0.15]},
    "fleece": {"weave": "knit", "threads": 1400.0, "ior": 1.54, "sheen": 0.8, "sheen_roughness": 0.6,
               "anisotropic": 0.0, "roughness": 0.95, "color": [0.5, 0.48, 0.45]},
}
LOOK_SOURCES = {"ior": "sadeghi2013", "sheen": "zeltner2022", "sheen_roughness": "zeltner2022", "anisotropic": "irawan2012", "threads": "kawabata1980"}
PATTERNS = ("none", "stripes", "check", "gingham", "dots")
DEFAULT_THREADS = 2400.0
DEFAULT_COLOR = [0.22, 0.28, 0.45]
WEFT_SHADE = 0.8
GAP_SHADE = 0.55
FUZZ_SHEEN = 0.6
DOT_SHARE = 0.3
GINGHAM_MIX = 0.5


def fabric_schema():
    return {
        "fabric": string("Fabric whose measured look sets the defaults (weave, yarn count, sheen, roughness, colour, fibre index).", list(LOOKS)),
        "weave": string("Yarn structure: plain, twill (3/1), satin (5-end), knit (jersey loops) or pile (cut velvet or fleece fibres).", list(WEAVES)),
        "color": color("Warp yarn colour, linear RGB (default: the fabric's).", None, False),
        "thread_color": color("Weft yarn colour, linear RGB; denim has a white weft under an indigo warp (default: a shade of the warp).", None, False),
        "threads": number("Yarns per metre, warp and weft (per UV unit with uv coordinates); 2000 is 20 per cm, a linen tablecloth.", FEWEST_THREADS, TEXTURE_FREQUENCY),
        "sheen": number("Microfibre sheen at grazing angles: about 1 for velvet, 0.1 to 0.3 for flat weaves (default: the fabric's).", 0.0, FRACTION),
        "anisotropic": number("Anisotropic highlight along the warp, as on silk satin (default: the fabric's).", 0.0, FRACTION),
        "fuzz": number("Loose fibre fuzz over the weave; adds grazing sheen and softens the yarns.", 0.0, FRACTION, 0.3),
        "roughness": number("Average roughness of the yarns (default: the fabric's).", 0.0, FRACTION),
        "pattern": string("Pattern in the cloth: woven stripes, check or gingham, or printed dots.", list(PATTERNS), "none"),
        "pattern_color": color("Colour of the pattern, linear RGB.", [0.75, 0.73, 0.68], False),
        "pattern_scale": length("Repeat of the pattern in metres.", 0.02),
        **age_schema(),
    }


def resolved(p):
    """The parameters with the fabric's measured values filled into those not given."""
    data = LOOKS.get(p.get("fabric") or "", {})
    values = dict(p)
    for key, fallback in (("weave", "plain"), ("threads", DEFAULT_THREADS), ("sheen", 0.2), ("anisotropic", 0.0),
                          ("roughness", 0.85), ("color", DEFAULT_COLOR)):
        if values.get(key) is None:
            values[key] = data.get(key, fallback)
    if values.get("thread_color") is None:
        values["thread_color"] = [channel * WEFT_SHADE for channel in values["color"][:3]]
    values["ior"] = data.get("ior", 1.5)
    values["sheen_roughness"] = data.get("sheen_roughness", 0.5)
    return values


def bands(graph, coordinate, repeat):
    return graph.math("LESS_THAN", graph.math("FRACT", graph.math("DIVIDE", coordinate, repeat)), 0.5)


def pattern_mask(graph, p, vector):
    """Share of the pattern colour at each point: woven stripes follow the warp, checks cross them, gingham mixes the
    two bands to three tones, dots are a printed spot grid."""
    if p["pattern"] == "none":
        return None
    x, y = components(graph, vector)
    repeat = p["pattern_scale"]
    if p["pattern"] == "stripes":
        return bands(graph, x, repeat)
    if p["pattern"] == "check":
        return graph.math("FLOORED_MODULO", graph.math("ADD", bands(graph, x, repeat), bands(graph, y, repeat)), 2.0)
    if p["pattern"] == "gingham":
        return graph.math("MULTIPLY", graph.math("ADD", bands(graph, x, repeat), bands(graph, y, repeat)), GINGHAM_MIX)
    spots = graph.voronoi(vector, 1.0 / repeat, randomness=0.0, feature="F1")
    return graph.math("LESS_THAN", spots.outputs["Distance"], DOT_SHARE)


def anisotropy_tangent(graph, p):
    if p["coordinates"] == "uv":
        return graph.node("ShaderNodeTangent", direction_type="UV_MAP").outputs["Tangent"]
    return graph.node("ShaderNodeTangent", direction_type="RADIAL", axis="Z").outputs["Tangent"]


def fabric(graph, params):
    p = resolved(params)
    vector = preset_vector(graph, p, salt=41)
    height, warp_up = structure(graph, p["weave"], thread_space(graph, vector, p["threads"]))
    yarn = graph.mix(warp_up, p["thread_color"], p["color"])
    mask = pattern_mask(graph, p, vector)
    if mask is not None:
        yarn = graph.mix(mask, yarn, p["pattern_color"])
    shade = graph.math("MULTIPLY_ADD", height, 1.0 - GAP_SHADE, GAP_SHADE)
    base = graph.mix(shade, [0.0, 0.0, 0.0], yarn)
    roughness = graph.math("MULTIPLY_ADD", height, -0.1, min(1.0, p["roughness"] + 0.05), clamp=True)
    sheen = min(1.0, p["sheen"] + FUZZ_SHEEN * p["fuzz"])
    result = {"base_color": base, "roughness": roughness, "metallic": 0.0, "height": height,
              "inputs": {"Sheen Tint": yarn}, "constants": {"IOR": p["ior"], "Sheen Weight": sheen, "Sheen Roughness": p["sheen_roughness"]}}
    if p["anisotropic"] > 0.0:
        result["constants"]["Anisotropic"] = p["anisotropic"]
        result["inputs"]["Tangent"] = anisotropy_tangent(graph, p)
    return aged(graph, p, vector, result)


FABRIC_HELP = "Fabric from measured yarn and fibre data: plain, twill, satin, knit or pile weave at the yarn scale, sheen and fuzz, stripes, checks or dots, and " + AGE_HELP
