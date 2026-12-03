import math

from ...core.schema import number, string
from .limits_timber import FIGURE
from .procedural import Preset
from .timber_species import SPECIES, lab_to_linear, species

GRAIN_ATTRIBUTE = "grain"
FIBRE_ATTRIBUTE = "fibre"
END_GRAIN_SOURCE = "end grain wicks finish and dirt along the open cells and reads darker and duller than face grain (Hoadley, Understanding Wood, 2000; Flexner 2005)"
END_GRAIN_DROP = 24.0
TONE_ATTRIBUTE = "wood_tone"
PIECE_ATTRIBUTE = "wood_piece"
WEAR_ATTRIBUTE = "wear"
GRIME_ATTRIBUTE = "grime"
PATINA_ATTRIBUTE = "patina"
FINISH_AGE_ATTRIBUTE = "finish_age"
CHECKS_ATTRIBUTE = "checks"
CHECK_SOURCE = "end grain dries and shrinks faster than the wood behind it and splits along the rays into checks (Wood Handbook, FPL-GTR-282, ch. 4)"
PORE_DIRT = 0.7
CHECK_COUNT = 9.0
CHECK_WIDTH = 0.00035
AGED_FINISH = {"raw": (0.0, 0.0), "oil": (-26.0, 6.0), "varnish": (-20.0, 8.0), "lacquer": (-10.0, 4.0)}
AGED_FINISH_SOURCE = "drying oil and alkyd films keep oxidising for decades and darken from amber towards brown (Flexner 2005; Hon and Minemura 2001)"
GLUE_ATTRIBUTE = "glue"
SCUFF_LIGHTER = 9.0
SCUFF_SHARE = 0.55
SCUFF_RELIEF = 0.25
SCUFF_SOURCE = "grit under shoes and clothing scratches the surface along the grain; the fine scratches scatter light, so scuffed wood reads lighter and duller (estimate; Flexner 2005 on worn finishes)"
PLY_ATTRIBUTE = "ply"
PLIES_ATTRIBUTE = "wood_plies"
PLY_LINE = 0.07
PLY_TONE = 0.06
PLY_SOURCE = "a bent lamination shows a thin darker glue line between the plies on its edges, and each ply's veneer is a little different in tone"
AMBER_SOURCE = "drying oils and alkyds yellow as they oxidise, linseed most (Flexner 2005)"
LATHE_ATTRIBUTE = "lathe_pitch"
RAY_RADIAL_RUN = 0.08
RAY_SOURCE = "rays run radially through many growth rings, so end grain shows them as long radial lines (Panshin and de Zeeuw 1980)"
LATHE_PITCH = 0.0008
LATHE_SOURCE = "a skew or gouge fed along a spinning part leaves ridges at its feed per turn, about 0.5-1 mm on hand-fed spindle work (Raffan, Turning Wood, 2008)"
PIECE_SPREAD = 37.0
FINISHES = {
    "raw": {"amber": (0.0, 0.0), "wetting": 0.0, "roughness": 0.62, "coat": 0.0, "coat_roughness": 0.5, "ior": 1.5, "pores_filled": 0.0, "source": "unfinished planed wood scatters at its fibre surface"},
    "oil": {"amber": (1.5, 7.0), "wetting": 9.0, "roughness": 0.56, "coat": 0.12, "coat_roughness": 0.45, "ior": 1.48, "pores_filled": 0.0,
            "source": "linseed oil n 1.478-1.484 (CRC Handbook) soaks in and darkens by matching the cell wall index; no film, pores open (Flexner, Understanding Wood Finishing, 2005)"},
    "varnish": {"amber": (1.5, 9.0), "wetting": 10.0, "roughness": 0.5, "coat": 1.0, "coat_roughness": 0.08, "ior": 1.5, "pores_filled": 0.85,
                "source": "alkyd or polyurethane varnish film 50-100 um, n about 1.5, gloss, pores filled after several coats (Flexner 2005)"},
    "lacquer": {"amber": (0.5, 4.0), "wetting": 8.0, "roughness": 0.5, "coat": 1.0, "coat_roughness": 0.2, "ior": 1.49, "pores_filled": 0.6,
                "source": "nitrocellulose lacquer n about 1.5, satin rubbed, thin film 25-75 um (Flexner 2005)"},
}
GRIME = (30.0, 9.0, 18.0)
GRIME_ABSORBED = 0.85
GRIME_CRUST = 0.25
GRIME_SOURCE = "skin oil and dirt soak into the wood and its pores and darken it while the figure still shows; only a thick crust in crevices hides it (Flexner 2005; conservators' descriptions of handled furniture)"
RAW_RUB_ROUGHNESS = 0.7
STAINS = {
    "none": {"lab": None, "uptake": 0.0},
    "walnut": {"lab": (36.0, 17.0, 28.0), "uptake": 0.75},
    "mahogany": {"lab": (36.0, 22.0, 20.0), "uptake": 0.7},
    "ebony": {"lab": (18.0, 2.0, 4.0), "uptake": 0.85},
}
STAIN_SOURCE = ("a dye or pigment stain lays a colour into the surface cells and is cut through where wear abrades the surface; "
                "walnut-stained beech on the No. 14 chair (Germanisches Nationalmuseum catalogue); stain colours and uptake are estimates")


def stained(lab, stain):
    target, uptake = STAINS[stain]["lab"], STAINS[stain]["uptake"]
    if target is None:
        return lab
    return tuple(value + (goal - value) * uptake for value, goal in zip(lab, target))


def timber_schema():
    return {
        "species": string("Species; its density, colour, pores and rays come from measured data.", list(SPECIES), "oak"),
        "finish": string("Finish: raw, oil (soaks in, satin, pores open), varnish (gloss film, pores filled) or lacquer (thin satin film).", list(FINISHES), "oil"),
        "figure": number("How strongly the growth rings and rays show, 1 as measured.", 0.0, FIGURE, 1.0),
        "stain": string("Stain under the finish; wear cuts through it to the bare wood.", list(STAINS), "none"),
    }


def vec(graph, x, y, z):
    return graph.node("ShaderNodeCombineXYZ", {"X": x, "Y": y, "Z": z}).outputs["Vector"]


def grain_frame(graph):
    grain = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=GRAIN_ATTRIBUTE).outputs["Vector"]
    piece = graph.node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name=PIECE_ATTRIBUTE).outputs["Fac"]
    parts = graph.node("ShaderNodeSeparateXYZ", {"Vector": grain}).outputs
    shift = graph.math("MULTIPLY", piece, PIECE_SPREAD)
    return parts["X"], parts["Y"], parts["Z"], shift


def ring_field(graph, along, u, v, shift, spec, figure):
    radius = graph.math("SQRT", graph.math("ADD", graph.math("MULTIPLY", u, u), graph.math("MULTIPLY", v, v)))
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
    angle = graph.math("ARCTAN2", v, u)
    tangential = graph.math("MULTIPLY", angle, radius)
    cells = graph.voronoi(vec(graph, graph.math("DIVIDE", tangential, spec.ray_width * 6.0), graph.math("DIVIDE", graph.math("ADD", along, shift), spec.ray_height * 1.4),
                              graph.math("DIVIDE", radius, RAY_RADIAL_RUN)), 1.0)
    share = min(0.95, spec.ray_share * figure)
    return graph.map_range(cells.outputs["Distance"], share * 1.6, share)


def fibres_of(graph, along, u, v, shift):
    streak = graph.noise(vec(graph, graph.math("MULTIPLY_ADD", along, 4.0, shift), graph.math("MULTIPLY", u, 500.0), graph.math("MULTIPLY", v, 500.0)), 1.0, detail=4.0, roughness=0.6)
    return graph.map_range(streak.outputs["Fac"], 0.3, 0.7)


def lab_shift(lab, dl, da=0.0, db=0.0):
    return (lab[0] + dl, lab[1] + da, lab[2] + db)


def end_grain(graph):
    fibre = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=FIBRE_ATTRIBUTE).outputs["Vector"]
    fibre = graph.node("ShaderNodeVectorTransform", {"Vector": fibre}, vector_type="VECTOR", convert_from="OBJECT", convert_to="WORLD").outputs["Vector"]
    normal = graph.node("ShaderNodeNewGeometry").outputs["Normal"]
    facing = graph.math("ABSOLUTE", graph.vector_math("DOT_PRODUCT", graph.vector_math("NORMALIZE", fibre), normal))
    return graph.map_range(facing, 0.7, 0.85)


def end_checks(graph, along, u, v, radius, shift, ends):
    amount = graph.node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name=CHECKS_ATTRIBUTE).outputs["Fac"]
    angle = graph.math("ARCTAN2", v, u)
    wobble = graph.noise(vec(graph, graph.math("MULTIPLY", radius, 60.0), shift, 0.0), 1.0, detail=2.0).outputs["Fac"]
    turns = graph.math("MULTIPLY_ADD", angle, CHECK_COUNT / math.tau, graph.math("MULTIPLY", wobble, 0.15))
    nearest = graph.math("ROUND", turns)
    arc = graph.math("MULTIPLY", graph.math("ABSOLUTE", graph.math("SUBTRACT", turns, nearest)), graph.math("MULTIPLY", radius, math.tau / CHECK_COUNT))
    line = graph.map_range(arc, CHECK_WIDTH, 0.0)
    pick = graph.noise(vec(graph, nearest, shift, 1.7), 0.73, detail=0.0).outputs["Fac"]
    chosen = graph.math("LESS_THAN", graph.map_range(pick, 0.35, 0.65), amount)
    return graph.math("MULTIPLY", graph.math("MULTIPLY", line, chosen), ends)


def lathe_ridges(graph, along):
    pitch = graph.node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name=LATHE_ATTRIBUTE).outputs["Fac"]
    turned = graph.math("GREATER_THAN", pitch, 0.0)
    phase = graph.math("DIVIDE", graph.math("MULTIPLY", along, math.tau), graph.math("MAXIMUM", pitch, 1e-4))
    return graph.math("MULTIPLY", graph.math("MULTIPLY", graph.math("SINE", phase), 0.35), turned)


def surface_attribute(graph, name):
    return graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=name).outputs["Fac"]


def ply_lines(graph, colour, wet):
    ply = surface_attribute(graph, PLY_ATTRIBUTE)
    index = graph.math("FLOOR", ply)
    offset = graph.math("ABSOLUTE", graph.math("SUBTRACT", ply, graph.math("ROUND", ply)))
    plies = graph.node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name=PLIES_ATTRIBUTE).outputs["Fac"]
    within = graph.math("MULTIPLY", graph.math("GREATER_THAN", ply, 0.5), graph.math("LESS_THAN", ply, graph.math("SUBTRACT", plies, 0.5)))
    inside = graph.math("MULTIPLY", within, graph.math("LESS_THAN", offset, PLY_LINE))
    tone = graph.math("MULTIPLY", graph.math("SUBTRACT", graph.math("FRACT", graph.math("MULTIPLY", graph.math("SINE", graph.math("MULTIPLY", index, 12.9898)), 43758.5453)), 0.5),
                      graph.math("MULTIPLY", graph.math("GREATER_THAN", ply, 0.001), 2.0 * PLY_TONE))
    colour = graph.mix(1.0, colour, graph.vector_math("ADD", vec(graph, tone, tone, tone), (1.0, 1.0, 1.0)), "RGBA", "MULTIPLY")
    return graph.mix(graph.math("MULTIPLY", inside, 0.8), colour, lab_to_linear(lab_shift(wet, -22.0, 1.0, 3.0)))


def timber(graph, p):
    spec = species(p["species"])
    finish = FINISHES[p["finish"]]
    figure = p["figure"]
    along, u, v, shift = grain_frame(graph)
    radius, fraction = ring_field(graph, along, u, v, shift, spec, figure)
    latewood = graph.math("MULTIPLY", latewood_of(graph, fraction, spec), figure, clamp=True)
    pores = pores_of(graph, along, u, v, shift, fraction, spec)
    rays = rays_of(graph, along, u, v, radius, shift, spec, figure)
    fibres = fibres_of(graph, along, u, v, shift)
    wet = lab_shift(stained(spec.heart_lab, p.get("stain", "none")), -finish["wetting"], *finish["amber"])
    early = lab_to_linear(wet)
    late = lab_to_linear(lab_shift(wet, -spec.latewood_drop, 1.5, 1.0))
    pore_dark = lab_to_linear(lab_shift(wet, -spec.latewood_drop * 1.6 * (1.0 - 0.4 * finish["pores_filled"]), 2.0, 1.0))
    ray_tone = lab_to_linear(lab_shift(wet, 5.0 if spec.porosity == "ring" else -7.0, 1.0 if spec.porosity != "ring" else -1.0))
    colour = graph.mix(latewood, early, late)
    colour = graph.mix(graph.math("MULTIPLY", fibres, 0.2 * figure), colour, late)
    ends = end_grain(graph)
    colour = graph.mix(rays, colour, ray_tone)
    colour = graph.mix(pores, colour, pore_dark)
    tone = graph.node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name=TONE_ATTRIBUTE).outputs["Vector"]
    colour = graph.mix(1.0, colour, graph.vector_math("ADD", tone, (1.0, 1.0, 1.0)), "RGBA", "MULTIPLY")
    patina = surface_attribute(graph, PATINA_ATTRIBUTE)
    aged = [a / max(b, 1e-4) for a, b in zip(lab_to_linear(lab_shift(wet, spec.light_response["dL"], spec.light_response.get("da", 0.0), spec.light_response["db"])), early)]
    colour = graph.mix(patina, colour, aged, "RGBA", "MULTIPLY")
    finish_age = graph.node("ShaderNodeAttribute", attribute_type="OBJECT", attribute_name=FINISH_AGE_ATTRIBUTE).outputs["Fac"]
    dl, db = AGED_FINISH[p["finish"]]
    old_film = [a / max(b, 1e-4) for a, b in zip(lab_to_linear(lab_shift(wet, dl, 1.5, db)), early)]
    colour = graph.mix(finish_age, colour, old_film, "RGBA", "MULTIPLY")
    wear = surface_attribute(graph, WEAR_ATTRIBUTE)
    grime = surface_attribute(graph, GRIME_ATTRIBUTE)
    raw = [a / max(b, 1e-4) for a, b in zip(lab_to_linear(spec.heart_lab), early)]
    colour = graph.mix(graph.math("MULTIPLY", wear, 1.0 - 0.6 * (finish["coat"] < 0.5)), colour, raw, "RGBA", "MULTIPLY")
    scuffed = [a / max(b, 1e-4) for a, b in zip(lab_to_linear(lab_shift(wet, SCUFF_LIGHTER, -2.0, -3.0)), early)]
    colour = graph.mix(graph.math("MULTIPLY", wear, SCUFF_SHARE), colour, scuffed, "RGBA", "MULTIPLY")
    absorbed = [a / max(b, 1e-4) for a, b in zip(lab_to_linear(GRIME), early)]
    colour = graph.mix(graph.math("MULTIPLY", grime, GRIME_ABSORBED), colour, absorbed, "RGBA", "MULTIPLY")
    colour = graph.mix(graph.math("MULTIPLY", grime, GRIME_CRUST), colour, lab_to_linear(GRIME))
    colour = graph.mix(graph.math("MULTIPLY", graph.math("MULTIPLY", pores, finish_age), PORE_DIRT), colour, lab_to_linear(GRIME))
    cracks = end_checks(graph, along, u, v, radius, shift, ends)
    colour = graph.mix(cracks, colour, lab_to_linear(lab_shift(GRIME, -10.0)))
    end_tone = [a / max(b, 1e-4) for a, b in zip(lab_to_linear(lab_shift(wet, -END_GRAIN_DROP, 1.0, 2.0)), early)]
    colour = graph.mix(graph.math("MULTIPLY", ends, 1.0 if finish["wetting"] > 0.0 else 0.5), colour, end_tone, "RGBA", "MULTIPLY")
    colour = ply_lines(graph, colour, wet)
    glue = surface_attribute(graph, GLUE_ATTRIBUTE)
    colour = graph.mix(graph.math("MULTIPLY", glue, 0.35), colour, lab_to_linear(lab_shift(wet, -12.0, 2.0, 4.0)))
    open_pores = graph.math("MULTIPLY", pores, 1.0 - finish["pores_filled"])
    roughness = graph.math("MULTIPLY_ADD", open_pores, 0.1, graph.math("MULTIPLY_ADD", latewood, -0.04, finish["roughness"]))
    roughness = graph.math("MULTIPLY_ADD", rays, -0.08 if spec.porosity == "ring" else 0.0, roughness)
    roughness = graph.mix(ends, roughness, 0.72, "FLOAT")
    roughness = graph.mix(wear, roughness, RAW_RUB_ROUGHNESS, "FLOAT")
    roughness = graph.mix(grime, roughness, 0.3, "FLOAT")
    roughness = graph.mix(graph.math("MULTIPLY", glue, 0.6), roughness, 0.2, "FLOAT")
    coat = graph.math("MULTIPLY", graph.math("SUBTRACT", 1.0, wear, clamp=True), finish["coat"])
    height = graph.math("SUBTRACT", graph.math("MULTIPLY", fibres, 0.05), graph.math("MULTIPLY", open_pores, 0.08))
    unworn = graph.math("MULTIPLY", graph.math("SUBTRACT", 1.0, ends), graph.math("SUBTRACT", 1.0, wear, clamp=True))
    height = graph.math("ADD", height, graph.math("MULTIPLY", lathe_ridges(graph, along), unworn))
    height = graph.math("SUBTRACT", height, graph.math("MULTIPLY", cracks, 0.6))
    height = graph.math("ADD", height, graph.math("MULTIPLY", graph.math("MULTIPLY", fibres, wear), SCUFF_RELIEF))
    return {
        "base_color": colour,
        "roughness": roughness,
        "metallic": 0.0,
        "height": height,
        "inputs": {"Coat Weight": coat, "Coat Roughness": finish["coat_roughness"], "Coat IOR": finish["ior"]},
    }


def viewport(params):
    finish = FINISHES[params.get("finish", "oil")]
    lab = stained(species(params.get("species", "oak")).heart_lab, params.get("stain", "none"))
    return lab_to_linear(lab_shift(lab, -finish["wetting"], *finish["amber"])) + [1.0]


def timber_presets():
    return (Preset("timber", "Solid wood from its species and how it was cut: rings, pores and rays laid out around the pith the part was cut from (the grain "
                   "attribute the wood_ tools write), a per-piece tone, and an oil, varnish or lacquer finish with its measured optics; wear, grime and patina "
                   "attributes from wood_age show where use and light put them.", 0.25, timber_schema(), timber),)
