import math

from .timber_species import lab_to_linear

OPTICS_SOURCES = {
    "lekner_dorf": "Lekner and Dorf, Why some things are darker when wet, Applied Optics 27 (1988) 1278: a wetting liquid of index n traps diffuse light by total internal reflection, A_wet = (1 - r_i) A / (1 - r_i A) with r_i = 1 - (1 - r_e) / n^2",
    "crc": "CRC Handbook of Chemistry and Physics: refractive indices of linseed oil 1.478-1.484, beeswax 1.44, alkyd and polyurethane films about 1.50, nitrocellulose 1.49-1.51",
    "flexner": "Flexner, Understanding Wood Finishing (2005): oil soaks in and leaves no film, wax buffs to a soft sheen, varnish builds a 50-100 um gloss film that fills the pores, lacquer a thinner satin film; stains lodge in the surface cells and pores",
    "gloss": "ASTM D523 and ISO 2813 60-degree gloss: oiled and soaped wood about 5-15 GU, waxed 15-30, satin lacquer 30-50, gloss varnish 80-90; the coat roughness is set so the coat's specular lobe gives those levels (estimate)",
    "soap": "Danish soap finish: soap flakes in water leave a thin fatty film that barely wets the wood, so soaped oak stays pale and matt with a silky sheen (Krenov and Danish furniture makers' practice; estimate)",
    "scrub": "a deal table scrubbed with water, soda and sand leaches the extractives and lignin products from the surface, raises the grain and bleaches it pale grey (Hon and Minemura 2001 on leaching; Feist and Hon 1984 on washed weathered wood); values are estimates",
}

FINISHES = {
    "raw": {"index": None, "wetting": 0.0, "amber": (0.0, 0.0), "coat": 0.0, "coat_roughness": 0.5, "film_um": 0.0, "roughness": 0.62, "pores_filled": 0.0,
            "bleach": (0.0, 0.0, 0.0), "source": "unfinished planed wood scatters at its fibre surface"},
    "oil": {"index": 1.48, "wetting": 0.7, "amber": (0.0, 5.0), "coat": 0.55, "coat_roughness": 0.32, "film_um": 4.0, "roughness": 0.55, "pores_filled": 0.0,
            "bleach": (0.0, 0.0, 0.0), "source": "linseed oil n 1.478-1.484 soaks into the cells and wets them, no film, pores open, satin sheen (CRC; Flexner 2005; Lekner and Dorf 1988); once dry the oil fills only part of the surface cells, so oiled oak darkens about 10 L*, not the 15 of fully wet wood (estimate from oiled-oak colour cards)"},
    "wax": {"index": 1.44, "wetting": 0.4, "amber": (0.5, 3.0), "coat": 0.6, "coat_roughness": 0.26, "film_um": 6.0, "roughness": 0.55, "pores_filled": 0.3,
            "bleach": (0.0, 0.0, 0.0), "source": "beeswax n 1.44 buffed into the surface: wets the top cells a little, soft sheen, fills some pores (CRC; Flexner 2005)"},
    "soap": {"index": 1.45, "wetting": 0.12, "amber": (0.0, -1.0), "coat": 0.3, "coat_roughness": 0.45, "film_um": 2.0, "roughness": 0.6, "pores_filled": 0.1,
             "bleach": (6.0, -1.0, -3.5), "source": "soap flakes leave a thin fatty film that hardly wets the wood and white soap in the pores: pale, matt, silky, a little whitened (estimate after Danish practice)"},
    "scrubbed": {"index": None, "wetting": 0.0, "amber": (0.0, 0.0), "coat": 0.0, "coat_roughness": 0.5, "film_um": 0.0, "roughness": 0.78, "pores_filled": 0.0,
                 "bleach": (-1.5, -0.5, -1.5), "leached": 0.5,
                 "source": "bare wood scrubbed with water, soda and sand: raised grain, extractives and the light-yellowed surface leached from earlywood and latewood alike, so the figure fades and the wood keeps the pale straw of fresh planed wood, a little less yellow; it does not go white (estimate after scrubbed deal tables)"},
    "varnish": {"index": 1.5, "wetting": 0.9, "amber": (1.5, 9.0), "coat": 1.0, "coat_roughness": 0.07, "film_um": 75.0, "roughness": 0.5, "pores_filled": 0.85,
                "bleach": (0.0, 0.0, 0.0), "source": "alkyd or polyurethane varnish film 50-100 um, n about 1.5, gloss, pores filled after several coats (CRC; Flexner 2005)"},
    "lacquer": {"index": 1.49, "wetting": 0.75, "amber": (0.5, 4.0), "coat": 1.0, "coat_roughness": 0.16, "film_um": 50.0, "roughness": 0.5, "pores_filled": 0.6,
                "bleach": (0.0, 0.0, 0.0), "source": "nitrocellulose lacquer n about 1.5, satin rubbed, thin film 25-75 um (CRC; Flexner 2005)"},
}

STAIN_SOURCE = ("a dye or pigment stain colours the surface cells to a depth of a few tenths of a millimetre and lodges deeper in open pores; wear shows the bare wood "
                "only where it has cut through the film and that depth (Flexner 2005). Colours are of each stain on hard maple, read from makers' colour cards (estimates); "
                "walnut-stained beech on the No. 14 chair (Germanisches Nationalmuseum catalogue)")
STAIN_REFERENCE = (80.6, 6.3, 16.5)
STAINS = {
    "none": {"on_maple": None, "depth_um": 0.0},
    "walnut": {"on_maple": (42.0, 12.0, 24.0), "depth_um": 250.0},
    "mahogany": {"on_maple": (40.0, 22.0, 20.0), "depth_um": 250.0},
    "ebony": {"on_maple": (24.0, 4.0, 7.0), "depth_um": 300.0},
}
COATS_SOURCE = ("a dye stain absorbs by Beer-Lambert: each wiped coat adds about the same dye to the surface cells, so two coats square the "
                "transmittance of one (Flexner 2005 on building colour with repeated coats); one coat is the maker's colour card")
RAY_UPTAKE = 0.55
FIBRE_UPTAKE = 0.3
END_UPTAKE = 2.5
UPTAKE_DETAIL_SOURCE = ("dense ray tissue takes up less dye than the fibres around it, so stained beech and oak show paler ray fleck, end grain drinks "
                        "stain along its open cells and goes far darker than face grain, and denser and looser fibre bundles take it unevenly, which draws the "
                        "streaky figure of stained diffuse-porous woods (Flexner 2005; Hoadley 2000; shares are estimates)")
PORE_UPTAKE = 1.8
LATEWOOD_UPTAKE = 0.75
UPTAKE_SOURCE = "open earlywood vessels and pores take up more stain than dense latewood, which is why stain raises the figure contrast of ring-porous woods (Flexner 2005)"
ABRASION_REFERENCE_UM = 50.0
ABRASION_SOURCE = "one wear unit removes about one lacquer film: eight years of daily contact wears a 50 um film through on a seat front (use_dose LACQUER_WEAR_YEARS; Flexner 2005)"
GRIME_ON_BARE = 1.6
GRIME_ON_BARE_SOURCE = "where the film is worn away the open cells soak up skin oil and dirt, so worn feet and handled bare spots go dark rather than bright (conservators' descriptions of old chairs; estimate)"


def fresnel(n, cosine):
    sine_t = math.sqrt(max(0.0, 1.0 - cosine * cosine)) / n
    if sine_t >= 1.0:
        return 1.0
    cos_t = math.sqrt(1.0 - sine_t * sine_t)
    rs = ((cosine - n * cos_t) / (cosine + n * cos_t)) ** 2
    rp = ((cos_t - n * cosine) / (cos_t + n * cosine)) ** 2
    return 0.5 * (rs + rp)


def diffuse_reflectance(n, steps=400):
    total = 0.0
    for index in range(steps):
        cosine = (index + 0.5) / steps
        total += fresnel(n, cosine) * 2.0 * cosine / steps
    return total


def internal_reflectance(n):
    if not n:
        return 0.0
    return 1.0 - (1.0 - diffuse_reflectance(n)) / (n * n)


def wetted(albedo, n, share):
    trapped = internal_reflectance(n)
    out = []
    for value in albedo:
        wet = (1.0 - trapped) * value / max(1.0 - trapped * value, 1e-6)
        out.append(value + (wet - value) * share)
    return out


def stain_transmittance(stain, coats=1.0):
    target = STAINS[stain]["on_maple"]
    if target is None:
        return [1.0, 1.0, 1.0]
    stained, bare = lab_to_linear(target), lab_to_linear(STAIN_REFERENCE)
    return [min(1.0, max(s, 1e-4) / max(b, 1e-4)) ** coats for s, b in zip(stained, bare)]


def finish_help():
    return ("raw (bare), oil (soaks in and darkens, satin), wax (soft sheen), soap (pale, matt), scrubbed (bare, washed pale and grey), "
            "varnish (gloss film, pores filled) or lacquer (thin satin film).")
