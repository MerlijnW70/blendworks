import math

from ...core.schema import number, string
from .limits_timber import FIGURE
from .procedural import Preset
from .timber_figure import (LOG_RADIUS_ATTRIBUTE, CHECKS_ATTRIBUTE, FIBRE_ATTRIBUTE, GRAIN_ATTRIBUTE, LATHE_ATTRIBUTE, LATHE_PITCH, LATHE_SOURCE, PIECE_ATTRIBUTE, PLIES_ATTRIBUTE, PLY_ATTRIBUTE, end_checks, end_grain,
                            fibres_of, grain_frame, lathe_ridges, latewood_of, object_attribute, ply_lines, pores_of, rays_of, ring_field, surface_attribute, vec)
from .timber_finish import (ABRASION_REFERENCE_UM, FINISHES, GRIME_ON_BARE, LATEWOOD_UPTAKE, PORE_UPTAKE, STAIN_SOURCE, STAINS, finish_help, internal_reflectance,
                            stain_transmittance, wetted)
from .timber_scans import SCAN_CHOICES, scan_for, scan_structure
from .timber_species import FIGURE_LIFT, SAPWOOD, SPECIES, lab_to_linear, species

__all__ = ("LOG_RADIUS_ATTRIBUTE", "CHECKS_ATTRIBUTE", "FIBRE_ATTRIBUTE", "GRAIN_ATTRIBUTE", "LATHE_ATTRIBUTE", "LATHE_PITCH", "LATHE_SOURCE", "PIECE_ATTRIBUTE", "PLIES_ATTRIBUTE", "PLY_ATTRIBUTE", "STAIN_SOURCE")

END_GRAIN_SOURCE = "end grain wicks finish and dirt along the open cells and reads darker and duller than face grain (Hoadley, Understanding Wood, 2000; Flexner 2005)"
END_GRAIN_DROP = 24.0
TONE_ATTRIBUTE = "wood_tone"
WEAR_ATTRIBUTE = "wear"
ABRASION_ATTRIBUTE = "abrasion"
SCUFF_ATTRIBUTE = "scuff"
DUST_ATTRIBUTE = "dust"
GRIME_ATTRIBUTE = "grime"
PATINA_ATTRIBUTE = "patina"
FINISH_AGE_ATTRIBUTE = "finish_age"
GLUE_ATTRIBUTE = "glue"
PORE_DIRT = 0.7
CELL_WALL_INDEX = 1.53
RAY_LIGHTER = 6.0
RAY_TONE_SOURCE = "the broad rays of oak are paler and smoother than the fibres around them and show as silver flecks on a quarter-sawn face; the fine rays of diffuse-porous woods read darker (Hoadley 2000; Panshin and de Zeeuw 1980)"
PATINA_DEPTH_UM = 80.0
OXIDISED_DEPTH_UM = 150.0
DEPTH_SOURCE = "light darkens wood only 75-200 um deep (Hon and Minemura 2001), and drying oil oxidises where it soaked in, a few tenths of a millimetre; wear deeper than that shows fresh wood (estimates)"
SAPWOOD_BLEND = 0.006
CELL_WALL_SOURCE = "the cell wall of dry wood has a refractive index of about 1.53 (Hoadley 2000); a finish of nearly the same index on it leaves almost no reflection at that interface, only at the finish's own surface"
AGED_FINISH = {"raw": (0.0, 0.0), "scrubbed": (0.0, 0.0), "soap": (-3.0, 2.0), "wax": (-5.0, -3.0), "oil": (-5.0, 6.0), "varnish": (-7.0, 9.0), "lacquer": (-5.0, 5.0)}
AGED_FINISH_SOURCE = "drying oil and alkyd films keep oxidising for decades and yellow to amber far more than they darken (linseed oil films gain about 5-10 b* and lose a few L*); wax stays clear but gathers grey dust into its soft film, which darkens and dulls it (Flexner 2005; Hon and Minemura 2001)"
SCUFF_LIGHTER = 9.0
SCUFF_RELIEF = 0.25
SCUFF_SOURCE = "grit under shoes and on the floor scratches the surface along the grain; the fine scratches scatter light, so scuffed wood reads lighter and duller (estimate; Flexner 2005 on worn finishes)"
BURNISH_ROUGHNESS = 0.5
BURNISH_DEPTH_UM = 30.0
COAT_FOLLOWS = 1.5
COAT_LEVELLED = 0.8
COAT_FOLLOWS_SOURCE = "a thin coat follows the wood under it: it levels less over open earlywood and rough fibres, so its sheen breaks up with the figure; film finishes 50 um and thicker level it (Flexner 2005; estimate of the exponent)"
BURNISH_SOURCE = "hands and clothing rub without grit and burnish the surface: handled rails and seat fronts take a soft polish (conservators' descriptions of handled furniture)"
GRIME = (31.0, 4.0, 13.0)
GRIME_ABSORBED = 0.85
GRIME_CRUST = 0.25
GRIME_ROUGHNESS = 0.8
GRIME_SOURCE = "skin oil and dirt soak into the wood and its pores and darken it while the figure still shows; only a thick crust in crevices hides it (Flexner 2005; conservators' descriptions of handled furniture)"
BOARD_TONE_SOURCE = "boards of one species differ by a few CIELAB units in lightness and less in hue (Forests 14 (2023) 230: L 56.6-73.6 across oak boards)"


def timber_schema():
    return {
        "species": string("Species; its density, colour, pores and rays come from measured data.", list(SPECIES), "oak"),
        "finish": string("Finish: " + finish_help(), list(FINISHES), "oil"),
        "figure": number("How strongly the growth rings and rays show, 1 as measured.", 0.0, FIGURE, 1.0),
        "stain": string("Stain in the wood under the finish; wear shows the bare wood only where it has cut through film and stain.", list(STAINS), "none"),
        "scan": string("Fine structure: auto takes the species' measured scan from the library when downloaded (else procedural), radial its straight-grained "
                       "scan for a face cut along the rays, none keeps it procedural.", list(SCAN_CHOICES), "auto"),
    }


def lab_shift(lab, dl, da=0.0, db=0.0):
    return (lab[0] + dl, lab[1] + da, lab[2] + db)


def ratio(lab, base):
    return [a / max(b, 1e-4) for a, b in zip(lab_to_linear(lab), lab_to_linear(base))]


def bare_lab(spec, finish):
    return spec.heart_lab if finish.get("leached") else lab_shift(spec.heart_lab, *finish["bleach"])


def leached(graph, colour, spec, finish):
    if not finish.get("leached"):
        return colour
    return graph.mix(finish["leached"], colour, lab_to_linear(lab_shift(spec.heart_lab, *finish["bleach"])))


def scaled(graph, colour, factor):
    return graph.mix(1.0, colour, factor, "RGBA", "MULTIPLY")


def fade(graph, amount, colour, factor):
    return graph.mix(amount, colour, factor, "RGBA", "MULTIPLY")


def procedural_colour(graph, spec, bare, figure, latewood, fibres):
    lift = 1.0 + (FIGURE_LIFT.get(spec.name, 1.0) - 1.0) * min(figure, 1.0)
    early = [value * lift for value in lab_to_linear(bare)]
    late = [value * lift for value in lab_to_linear(lab_shift(bare, -spec.latewood_drop, 1.5, 1.0))]
    colour = graph.mix(latewood, early, late)
    return graph.mix(graph.math("MULTIPLY", fibres, 0.2 * figure), colour, late)


def scanned_colour(graph, structure, bare, figure):
    tone = graph.math("POWER", graph.math("MAXIMUM", structure["tone"], 0.05), figure)
    return graph.mix(1.0, lab_to_linear(bare), vec(graph, tone, tone, tone), "RGBA", "MULTIPLY")


def per_channel(graph, vector, operation):
    parts = graph.node("ShaderNodeSeparateXYZ", {"Vector": vector}).outputs
    return vec(graph, *(graph.math(operation, parts[axis]) for axis in "XYZ"))


def stained_colour(graph, colour, stain, left, pores, latewood, porosity):
    if stain == "none":
        return colour
    uptake = graph.math("MULTIPLY_ADD", pores, PORE_UPTAKE - 1.0, graph.math("MULTIPLY_ADD", latewood, LATEWOOD_UPTAKE[porosity] - 1.0, 1.0))
    log_transmit = [math.log(value) for value in stain_transmittance(stain)]
    exponent = graph.vector_math("SCALE", log_transmit, scale=graph.math("MULTIPLY", uptake, left))
    return scaled(graph, colour, per_channel(graph, exponent, "EXPONENT"))


def wetted_colour(graph, colour, finish, share):
    trapped = internal_reflectance(finish["index"])
    if trapped <= 0.0 or finish["wetting"] <= 0.0:
        return colour
    numerator = graph.vector_math("SCALE", colour, scale=1.0 - trapped)
    denominator = graph.vector_math("SUBTRACT", (1.0, 1.0, 1.0), graph.vector_math("SCALE", colour, scale=trapped))
    return graph.mix(share, colour, graph.vector_math("DIVIDE", numerator, denominator))


def layer_loss(graph, abrasion, depth_um):
    reach = max(depth_um, 1.0)
    return graph.map_range(abrasion, reach * 0.6, reach * 1.4, interpolation="SMOOTHSTEP")


def sapwood(graph, colour, radius, spec):
    width = SAPWOOD.get(spec.name, 0.0)
    if width <= 0.0:
        return colour
    log = object_attribute(graph, LOG_RADIUS_ATTRIBUTE)
    inner = graph.math("SUBTRACT", log, width)
    share = graph.map_range(graph.math("SUBTRACT", radius, inner), -SAPWOOD_BLEND, 0.0, interpolation="SMOOTHSTEP")
    share = graph.math("MULTIPLY", share, graph.math("GREATER_THAN", log, 0.0))
    return fade(graph, share, colour, ratio(spec.sap_lab, spec.heart_lab))


def timber(graph, p):
    spec = species(p["species"])
    finish = FINISHES[p["finish"]]
    figure = p["figure"]
    stain = p.get("stain", "none")
    along, u, v, shift = grain_frame(graph)
    radius, fraction = ring_field(graph, along, u, v, shift, spec, figure)
    latewood = graph.math("MULTIPLY", latewood_of(graph, fraction, spec), figure, clamp=True)
    pores = pores_of(graph, along, u, v, shift, fraction, spec)
    rays = rays_of(graph, along, u, v, radius, shift, spec, figure)
    fibres = fibres_of(graph, along, u, v, shift)
    bare = bare_lab(spec, finish)
    structure = scan_structure(graph, along, u, v, shift, p["_scan"]) if p.get("_scan") else None
    colour = scanned_colour(graph, structure, bare, figure) if structure else procedural_colour(graph, spec, bare, figure, latewood, fibres)
    colour = sapwood(graph, colour, radius, spec)
    colour = fade(graph, rays, colour, ratio(lab_shift(bare, RAY_LIGHTER if spec.porosity == "ring" else -7.0, -1.0 if spec.porosity == "ring" else 1.0), bare))
    if structure is None:
        colour = fade(graph, pores, colour, ratio(lab_shift(bare, -spec.latewood_drop * 1.6 * (1.0 - 0.4 * finish["pores_filled"]), 2.0, 1.0), bare))
    colour = scaled(graph, colour, graph.vector_math("ADD", object_attribute(graph, TONE_ATTRIBUTE, "Vector"), (1.0, 1.0, 1.0)))
    colour = leached(graph, colour, spec, finish)
    response = spec.light_response
    abrasion = surface_attribute(graph, ABRASION_ATTRIBUTE)
    patina = graph.math("MULTIPLY", surface_attribute(graph, PATINA_ATTRIBUTE), graph.math("SUBTRACT", 1.0, layer_loss(graph, abrasion, PATINA_DEPTH_UM)))
    colour = fade(graph, patina, colour, ratio(lab_shift(bare, response["dL"], response.get("da", 0.0), response["db"]), bare))
    film_lost = layer_loss(graph, abrasion, finish["film_um"])
    film_left = graph.math("SUBTRACT", 1.0, film_lost)
    stain_left = graph.math("SUBTRACT", 1.0, layer_loss(graph, abrasion, finish["film_um"] + STAINS[stain]["depth_um"]))
    colour = stained_colour(graph, colour, stain, stain_left, pores, latewood, spec.porosity)
    film_bound = finish["film_um"] > 10.0
    colour = wetted_colour(graph, colour, finish, graph.math("MULTIPLY", film_left, finish["wetting"]) if film_bound else finish["wetting"])
    colour = fade(graph, film_left if film_bound else 1.0, colour, ratio(lab_shift(bare, 0.0, *finish["amber"]), bare))
    finish_age = object_attribute(graph, FINISH_AGE_ATTRIBUTE)
    dl, db = AGED_FINISH[p["finish"]]
    soaked_in = graph.math("SUBTRACT", 1.0, layer_loss(graph, abrasion, finish["film_um"] + OXIDISED_DEPTH_UM * finish["wetting"]))
    colour = fade(graph, graph.math("MULTIPLY", finish_age, soaked_in), colour, ratio(lab_shift(bare, dl, 1.5, db), bare))
    scuff = graph.math("MULTIPLY", surface_attribute(graph, SCUFF_ATTRIBUTE), graph.map_range(abrasion, 0.0, max(finish["film_um"], 5.0)))
    colour = fade(graph, graph.math("MULTIPLY", scuff, 0.6), colour, ratio(lab_shift(bare, SCUFF_LIGHTER, -2.0, -3.0), bare))
    grime = graph.math("ADD", surface_attribute(graph, GRIME_ATTRIBUTE), surface_attribute(graph, DUST_ATTRIBUTE), clamp=True)
    soaked = graph.math("MULTIPLY", grime, graph.math("MULTIPLY_ADD", film_lost, GRIME_ON_BARE - 1.0, 1.0), clamp=True)
    colour = fade(graph, graph.math("MULTIPLY", soaked, GRIME_ABSORBED), colour, ratio(GRIME, bare))
    colour = graph.mix(graph.math("MULTIPLY", grime, GRIME_CRUST), colour, lab_to_linear(GRIME))
    colour = graph.mix(graph.math("MULTIPLY", graph.math("MULTIPLY", pores, finish_age), PORE_DIRT), colour, lab_to_linear(GRIME))
    ends = end_grain(graph)
    cracks = end_checks(graph, along, u, v, radius, shift, ends)
    colour = graph.mix(cracks, colour, lab_to_linear(lab_shift(GRIME, -10.0)))
    colour = fade(graph, graph.math("MULTIPLY", ends, 1.0 if finish["wetting"] > 0.0 else 0.5), colour, ratio(lab_shift(bare, -END_GRAIN_DROP, 1.0, 2.0), bare))
    colour = ply_lines(graph, colour, lab_to_linear(lab_shift(bare, -30.0, 1.0, 3.0)))
    glue = surface_attribute(graph, GLUE_ATTRIBUTE)
    colour = graph.mix(graph.math("MULTIPLY", glue, 0.35), colour, lab_to_linear(lab_shift(bare, -20.0, 2.0, 4.0)))
    return {
        "base_color": colour,
        "roughness": graph.mix(graph.math("MAXIMUM", graph.math("MULTIPLY", grime, GRIME_CRUST), surface_attribute(graph, DUST_ATTRIBUTE)), roughness_of(graph, finish, spec, (pores, latewood, rays, ends), (scuff, polish_of(graph, abrasion), glue, film_lost), structure), GRIME_ROUGHNESS, "FLOAT"),
        "metallic": 0.0,
        "height": height_of(graph, fibres, pores, finish, along, (ends, cracks, scuff, film_lost), structure),
        "inputs": {"Coat Weight": graph.math("MULTIPLY", film_left, finish["coat"]), "Coat Roughness": coat_roughness_of(graph, finish, pores, structure), "Coat IOR": finish["index"] or 1.5,
                   "IOR": CELL_WALL_INDEX, "Specular IOR Level": graph.math("MULTIPLY_ADD", film_left, -0.5 * min(finish["wetting"] + finish["coat"], 1.0), 0.5)},
    }


def roughness_of(graph, finish, spec, figure, use, structure):
    pores, latewood, rays, ends = figure
    scuff, polish, glue, film_lost = use
    open_pores = graph.math("MULTIPLY", pores, 1.0 - finish["pores_filled"])
    base = graph.math("MULTIPLY", structure["roughness"], finish["roughness"]) if structure and "roughness" in structure else graph.value(finish["roughness"])
    roughness = graph.math("MULTIPLY_ADD", open_pores, 0.1, graph.math("MULTIPLY_ADD", latewood, -0.04, base))
    roughness = graph.math("MULTIPLY_ADD", rays, -0.08 if spec.porosity == "ring" else 0.0, roughness)
    roughness = graph.mix(ends, roughness, 0.72, "FLOAT")
    roughness = graph.mix(graph.math("MULTIPLY", film_lost, 0.5), roughness, 0.66, "FLOAT")
    roughness = graph.mix(polish, roughness, BURNISH_ROUGHNESS, "FLOAT")
    roughness = graph.mix(scuff, roughness, 0.8, "FLOAT")
    return graph.mix(graph.math("MULTIPLY", glue, 0.6), roughness, 0.2, "FLOAT")


def coat_roughness_of(graph, finish, pores, structure):
    open_pores = graph.math("MULTIPLY", pores, 1.0 - finish["pores_filled"])
    base = graph.value(finish["coat_roughness"])
    if structure and "roughness" in structure:
        base = graph.math("MULTIPLY", graph.math("POWER", graph.math("MAXIMUM", structure["roughness"], 0.05), COAT_FOLLOWS), finish["coat_roughness"])
    base = graph.math("MAXIMUM", base, finish["coat_roughness"] * COAT_LEVELLED)
    return graph.math("MULTIPLY_ADD", open_pores, 0.25, base, clamp=True)


def polish_of(graph, abrasion):
    rubbed = graph.map_range(abrasion, 0.0, BURNISH_DEPTH_UM)
    return graph.math("MULTIPLY", rubbed, graph.math("SUBTRACT", 1.0, surface_attribute(graph, SCUFF_ATTRIBUTE)))


def height_of(graph, fibres, pores, finish, along, use, structure):
    ends, cracks, scuff, film_lost = use
    open_pores = graph.math("MULTIPLY", pores, 1.0 - finish["pores_filled"])
    height = graph.math("SUBTRACT", graph.math("MULTIPLY", fibres, 0.05), graph.math("MULTIPLY", open_pores, 0.08))
    if structure and "height" in structure:
        height = graph.math("MULTIPLY_ADD", structure["height"], 0.6, height)
    unworn = graph.math("MULTIPLY", graph.math("SUBTRACT", 1.0, ends), graph.math("SUBTRACT", 1.0, film_lost))
    height = graph.math("ADD", height, graph.math("MULTIPLY", lathe_ridges(graph, along), unworn))
    height = graph.math("SUBTRACT", height, graph.math("MULTIPLY", cracks, 0.6))
    return graph.math("ADD", height, graph.math("MULTIPLY", graph.math("MULTIPLY", fibres, scuff), SCUFF_RELIEF))


def prepare(ctx, params):
    root = getattr(getattr(ctx, "workspace", None), "root", None)
    scan, note = scan_for(root, params["species"], params.get("scan", "auto"))
    return dict(params, _scan=scan), {"scan": note}


def viewport(params):
    finish = FINISHES[params.get("finish", "oil")]
    albedo = lab_to_linear(bare_lab(species(params.get("species", "oak")), finish))
    if params.get("stain", "none") != "none":
        albedo = [a * t for a, t in zip(albedo, stain_transmittance(params["stain"]))]
    return wetted(albedo, finish["index"], finish["wetting"]) + [1.0]


def abrasion_um(wear):
    return -math.log(max(1.0 - wear, 1e-9)) * ABRASION_REFERENCE_UM


def timber_presets():
    return (Preset("timber", "Solid wood from its species and how it was cut: rings, pores and rays laid out around the pith the part was cut from (the grain "
                   "attribute the wood_ tools write), the species' measured scan for the fine figure when downloaded, a per-piece tone, and a finish with its "
                   "optics (wetting, coat index, gloss) and a stain in the wood; abrasion, grime and patina from wood_age show where use and light put them.",
                   0.25, timber_schema(), timber, prepare),)
