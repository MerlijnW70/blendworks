"""Product material presets of dielectrics: glass, glazed ceramic, plastic and clear-coated paint, from measured optics."""

from ...core.limits import FRACTION
from .product_base import absorbing_volume, channels, finish
from .product_optics import (GLASSES, absorption, absorption_from_transmittance, glass_ior, gltf_dispersion, metal_parameters, polymer_absorption, polymer_ior,
                             transmittance)
from .product_wear import wear_schema
from ...core.schema import boolean, color, length, number, string

FROSTED_ROUGHNESS = 0.35
GLASS_TYPES = list(GLASSES) + ["custom"]
GLAZES = {"glossy": 0.03, "satin": 0.15, "matte": 0.35}
PLASTIC_FINISHES = {"glossy": 0.06, "matte": 0.45, "translucent": 0.2, "clear": 0.02}
PLASTIC_POLYMERS = ["polystyrene", "polycarbonate", "pet"]
CLEARCOAT = "pmma"
PAINT_FINISHES = {"gloss": 0.02, "satin": 0.12, "matte": None}
MATTE_PAINT_ROUGHNESS = 0.85
PAINT_BASE_ROUGHNESS = 0.35
PRIMER = [0.35, 0.35, 0.33]
SUBSTRATES = ["steel", "aluminium", "primer", "undercoat"]
UNDERCOAT = [0.78, 0.77, 0.73]
WORN_GLAZE_ROUGHNESS = 0.3
SCUFFED_PLASTIC_ROUGHNESS = 0.5


def glass_schema():
    return {
        "finish": string("clear: polished glass; frosted: acid-etched, light scatters through it.", ["clear", "frosted"], "clear"),
        "glass": string("Soda-lime glass measured by Rubin (1985): soda_lime is clear float glass with its green edge, low_iron is water-white, "
                        "green, bronze and grey are tinted; custom tints by tint_color.", GLASS_TYPES, "soda_lime"),
        "tint_color": color("custom: the colour white light takes after passing tint_thickness of the glass, linear RGB.", [0.8, 0.5, 0.2], False),
        "tint_thickness": length("custom: path length in metres at which the glass shows tint_color.", 0.01),
        "thin_wall": boolean("A sheet thickness metres thick with no interior, for single-surface panes and bulbs; false fills a closed mesh "
                             "with absorbing glass, so thick parts look darker.", False),
        "thickness": length("Wall thickness in metres: the thin-wall tint and the glTF thickness of the glass.", 0.003),
        **wear_schema(),
    }


def glass_coefficients(p):
    if p["glass"] == "custom":
        return absorption_from_transmittance(p["tint_color"], p["tint_thickness"])
    return absorption(p["glass"])


def transparent(graph, coefficients, p, roughness, ior, dispersion=None):
    """A clear dielectric that absorbs by Beer-Lambert: a closed mesh filled with absorbing material, or with thin_wall a
    sheet thickness metres thick tinted once per wall."""
    thin = p["thin_wall"]
    tint = transmittance(coefficients, p["thickness"]) if thin else [1.0, 1.0, 1.0]
    result = channels(tint, roughness, IOR=ior, **{"Transmission Weight": 1.0, "Thin Wall": thin})
    if not thin:
        result["volume"] = absorbing_volume(graph, coefficients)
        result["absorption"] = coefficients
    result["gltf"] = {"Thickness": 0.0 if thin else p["thickness"]}
    if dispersion is not None:
        result["gltf"]["Dispersion"] = dispersion
    return result


def glass(graph, p):
    roughness = FROSTED_ROUGHNESS if p["finish"] == "frosted" else 0.0
    result = transparent(graph, glass_coefficients(p), p, roughness, glass_ior(), gltf_dispersion())
    return finish(graph, p, result, glossy=("roughness",))


def ceramic_schema():
    return {
        "body_color": color("Colour of the fired body under the glaze, linear RGB; white porcelain by default.", [0.8, 0.79, 0.76], False),
        "glaze": string("Glaze finish: glossy, satin or matte.", list(GLAZES), "glossy"),
        "glaze_tint": color("Colour of a coloured glaze, linear RGB; white is a clear glaze.", [1.0, 1.0, 1.0], False),
        "body_roughness": number("Roughness of the body under the glaze.", 0.0, FRACTION, 0.6),
        **wear_schema(),
    }


def ceramic(graph, p):
    result = channels(p["body_color"], p["body_roughness"], **{"Specular IOR Level": 0.0, "Coat Weight": 1.0, "Coat Roughness": GLAZES[p["glaze"]],
                                                               "Coat IOR": glass_ior(), "Coat Tint": p["glaze_tint"]})
    return finish(graph, p, result, glossy=("Coat Roughness",), worn_edges={"inputs": {"Coat Roughness": WORN_GLAZE_ROUGHNESS}})


def plastic_schema():
    return {
        "color": color("Plastic colour, linear RGB; for clear plastic the colour white light takes after tint_thickness of it.", [0.6, 0.06, 0.04], False),
        "finish": string("glossy: polished mould; matte: textured mould; translucent: light scatters through the body and glows where it is thin; "
                         "clear: transparent, absorbing as the measured polymer plus its dye.", list(PLASTIC_FINISHES), "glossy"),
        "polymer": string("Polymer whose measured index and absorption set the optics: polystyrene and polycarbonate (Sultanova 2009, Zhang 2020), "
                          "pet (Zhang 2020).", PLASTIC_POLYMERS, "polystyrene"),
        "scatter_distance": length("translucent: how far light travels inside the plastic, in metres.", 0.01),
        "tint_thickness": length("clear: path length in metres at which the plastic shows color.", 0.002),
        "thin_wall": boolean("clear: a sheet thickness metres thick with no interior, for blown bottles and film; false fills a closed mesh.", False),
        "thickness": length("clear: wall thickness in metres, the thin-wall tint and the glTF thickness.", 0.0004),
        **wear_schema(),
    }


def plastic(graph, p):
    ior = polymer_ior(p["polymer"])
    if p["finish"] == "clear":
        dye = absorption_from_transmittance(p["color"], p["tint_thickness"])
        coefficients = [own + added for own, added in zip(polymer_absorption(p["polymer"]), dye)]
        result = transparent(graph, coefficients, p, PLASTIC_FINISHES["clear"], ior)
        return finish(graph, p, result, glossy=("roughness",), worn_edges={"roughness": SCUFFED_PLASTIC_ROUGHNESS})
    inputs = {"IOR": ior}
    if p["finish"] == "translucent":
        inputs.update({"Subsurface Weight": 1.0, "Subsurface Radius": [1.0, 1.0, 1.0], "Subsurface Scale": p["scatter_distance"]})
    result = channels(p["color"], PLASTIC_FINISHES[p["finish"]], **inputs)
    return finish(graph, p, result, glossy=("roughness",), worn_edges={"roughness": SCUFFED_PLASTIC_ROUGHNESS})


def paint_schema():
    return {
        "color": color("Paint colour, linear RGB.", [0.04, 0.1, 0.32], False),
        "finish": string("Finish: gloss or satin under a clear coat; matte is wall emulsion with no coat (EN 13300 matt, under 10 gloss units at 85 degrees).", list(PAINT_FINISHES), "gloss"),
        "substrate": string("What chipped edges show: bare steel, bare aluminium, grey primer, or the white undercoat of painted joinery.", SUBSTRATES, "steel"),
        **wear_schema(),
    }


def substrate(name):
    if name == "undercoat":
        return {"base_color": UNDERCOAT, "roughness": 0.75, "metallic": 0.0, "inputs": {"Coat Weight": 0.0}}
    if name == "primer":
        return {"base_color": PRIMER, "roughness": 0.7, "metallic": 0.0, "inputs": {"Coat Weight": 0.0}}
    optics = metal_parameters("iron" if name == "steel" else "aluminium")
    return {"base_color": optics["base_color"], "roughness": 0.35, "metallic": 1.0, "inputs": {"Coat Weight": 0.0, "Specular Tint": optics["specular_tint"]}}


def paint(graph, p):
    if PAINT_FINISHES[p["finish"]] is None:
        result = channels(p["color"], MATTE_PAINT_ROUGHNESS, **{"Coat Weight": 0.0, "Specular Tint": [1.0, 1.0, 1.0]})
        return finish(graph, p, result, glossy=("roughness",), worn_edges=substrate(p["substrate"]))
    result = channels(p["color"], PAINT_BASE_ROUGHNESS, **{"Coat Weight": 1.0, "Coat Roughness": PAINT_FINISHES[p["finish"]],
                                                           "Coat IOR": polymer_ior(CLEARCOAT), "Specular Tint": [1.0, 1.0, 1.0]})
    return finish(graph, p, result, glossy=("Coat Roughness",), worn_edges=substrate(p["substrate"]))
