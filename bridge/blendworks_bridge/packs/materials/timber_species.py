from collections import namedtuple

Species = namedtuple("Species", "name density heart_lab sap_lab porosity ring_width latewood_drop ray_width ray_height ray_share interlock pore_size hardness light_response bending_ratio sources radial_shrink light_years", defaults=(0.045, 3.0))
SAPWOOD = {"elm": 0.03, "ash": 0.08, "oak": 0.03, "white_oak": 0.03, "beech": 0.0, "maple": 0.1, "hickory": 0.04, "walnut": 0.03, "pine": 0.06, "spruce": 0.0,
           "poplar": 0.05, "cherry": 0.015, "birch": 0.1, "mahogany": 0.04}
FIGURE_LIFT = {"elm": 1.28, "ash": 1.176, "oak": 1.318, "beech": 1.087, "maple": 1.032, "hickory": 1.263, "walnut": 1.258, "pine": 1.249, "spruce": 1.154,
               "poplar": 0.98, "cherry": 1.063, "birch": 0.991, "white_oak": 1.357, "mahogany": 1.067}
FIGURE_LIFT_SOURCE = ("measured: the cited CIELAB is the mean of a planed surface with its latewood, pores and rays, so the procedural figure's base is lifted by the "
                      "cited luminance over the rendered mean of six raw boards per species (test_timber_look keeps the rendered mean within the spread)")
SAPWOOD_SOURCE = ("sapwood is the outer, living band of the stem, pale where the heartwood is coloured: 2-5 cm in oak, elm and walnut, 1-2 cm in cherry, wide in ash, "
                  "maple, birch and pine, not distinct in beech and spruce (Wood Handbook, FPL-GTR-282, ch. 2-3; Hoadley 2000)")

SOURCES = {
    "wood_database": "Meier, The Wood Database: average dried weight at 12 % moisture content and Janka hardness.",
    "dallwitz": "Richter and Dallwitz, Commercial timbers: descriptions, illustrations, identification (Ulmus, Fraxinus, Quercus, Fagus, Acer): porosity, rays, heartwood colour.",
    "forests_14_1103": "Forests 14 (2023) 1103: CIELAB of planed Acer platanoides and Fagus sylvatica.",
    "forests_14_230": "Forests 14 (2023) 230: CIELAB of planed oak species, L 56.6-73.6, a up to 8.3, b 20.4-27.9.",
    "beech_colour": "Liu et al., Studies on European beech, part 1 (arXiv q-bio/0503033): L 76.0, a 6.6, b 17.6.",
    "temperate_range": "Temperate hardwoods span L 20-90, a 0-20, b 10-30 (thermal modification studies of European hardwoods); elm and ash values are estimates inside it from the Dallwitz colour descriptions (elm a dull mid brown with a greyish cast, less yellow than oak).",
    "hon_minemura": "Hon and Minemura, Color and discoloration, in Wood and Cellulosic Chemistry (2001): lignin photo-oxidation yellows and darkens light woods; dark woods fade.",
    "cherry_light": "Black cherry darkens from pale pink to deep reddish brown within months of daylight and goes on for years (Hoadley, Understanding Wood, 2000; Flexner 2005); maple and birch only yellow slightly.",
    "peck": "Peck, Bending Solid Wood to Form, USDA Agriculture Handbook 125 (1957): least radius to thickness ratio of steamed, strapped stock.",
    "calibrated": "latewood drops of species without a scan are set so the rendered figure contrast falls in the range the CC0 scans measure (timber_scans.SCAN_CONTRAST)",
    "pine_colour": "planed Scots pine heartwood reads about L 78-82, a 4-6, b 20-24 and its sapwood paler and less yellow (estimate from colour measurements in thermal-modification studies of Pinus sylvestris); the earlier b 26 sat at the yellow edge and oil and light pushed it to orange",
    "panshin": "Panshin and de Zeeuw, Textbook of Wood Technology (1980): ray heights, earlywood vessel diameters, ring widths of temperate hardwoods.",
}

SPECIES = {
    "elm": Species("elm", 560.0, (55.0, 7.5, 18.0), (74.0, 5.0, 18.0), "ring", 0.0035, 14.0, 0.00008, 0.0015, 0.04, 0.9, 0.00025, 3690.0,
                   {"dL": -8.0, "db": 4.0}, 1.7, ("wood_database", "dallwitz", "temperate_range", "panshin", "hon_minemura", "peck"), 0.042),
    "ash": Species("ash", 680.0, (76.0, 4.0, 20.0), (80.0, 3.0, 17.0), "ring", 0.003, 16.0, 0.00006, 0.001, 0.1, 0.15, 0.0003, 6580.0,
                   {"dL": -7.0, "db": 6.0}, 1.2, ("wood_database", "dallwitz", "temperate_range", "panshin", "hon_minemura", "peck"), 0.049),
    "oak": Species("oak", 675.0, (65.0, 7.0, 23.0), (78.0, 4.0, 18.0), "ring", 0.0022, 18.0, 0.0004, 0.03, 0.18, 0.2, 0.00032, 4980.0,
                   {"dL": -9.0, "db": 5.0}, 1.3, ("wood_database", "dallwitz", "forests_14_230", "panshin", "hon_minemura", "peck"), 0.056),
    "beech": Species("beech", 710.0, (75.4, 8.5, 20.0), (78.0, 7.0, 18.0), "diffuse", 0.0028, 12.0, 0.0002, 0.003, 0.16, 0.1, 0.00007, 6460.0,
                     {"dL": -6.0, "db": 6.0}, 1.4, ("wood_database", "dallwitz", "beech_colour", "forests_14_1103", "panshin", "hon_minemura", "peck"), 0.055),
    "maple": Species("maple", 705.0, (80.6, 6.3, 16.5), (82.0, 5.0, 15.0), "diffuse", 0.003, 10.0, 0.00008, 0.0008, 0.1, 0.1, 0.00006, 6450.0,
                     {"dL": -6.0, "db": 8.0}, 2.5, ("wood_database", "dallwitz", "forests_14_1103", "panshin", "hon_minemura", "peck"), 0.048, 6.0),
    "hickory": Species("hickory", 820.0, (68.0, 8.0, 24.0), (80.0, 4.0, 18.0), "ring", 0.003, 15.0, 0.00006, 0.0008, 0.1, 0.15, 0.00028, 8100.0,
                       {"dL": -7.0, "db": 5.0}, 1.0, ("wood_database", "dallwitz", "temperate_range", "panshin", "hon_minemura", "peck"), 0.07),
    "walnut": Species("walnut", 610.0, (42.0, 8.0, 16.0), (70.0, 6.0, 18.0), "semi", 0.003, 9.0, 0.00006, 0.0008, 0.1, 0.2, 0.00018, 4490.0,
                      {"dL": 4.0, "db": 3.0}, 1.9, ("wood_database", "dallwitz", "temperate_range", "panshin", "hon_minemura", "peck"), 0.055),
    "pine": Species("pine", 500.0, (80.0, 5.0, 22.0), (84.0, 3.0, 18.0), "conifer", 0.004, 18.0, 0.00003, 0.0005, 0.05, 0.05, 0.0, 2420.0,
                    {"dL": -6.0, "db": 5.0}, 6.0, ("wood_database", "dallwitz", "pine_colour", "panshin", "hon_minemura", "peck"), 0.038),
    "spruce": Species("spruce", 450.0, (84.0, 3.0, 22.0), (86.0, 2.0, 18.0), "conifer", 0.0035, 13.0, 0.00003, 0.0005, 0.05, 0.05, 0.0, 2180.0,
                      {"dL": -6.0, "db": 9.0}, 6.0, ("wood_database", "dallwitz", "temperate_range", "panshin", "hon_minemura", "peck"), 0.038),
    "poplar": Species("poplar", 455.0, (80.0, 2.0, 18.0), (84.0, 1.0, 14.0), "diffuse", 0.004, 6.0, 0.00006, 0.0006, 0.08, 0.05, 0.00008, 2400.0,
                      {"dL": -6.0, "db": 7.0}, 2.0, ("wood_database", "dallwitz", "temperate_range", "panshin", "hon_minemura", "peck"), 0.046),
    "cherry": Species("cherry", 560.0, (64.0, 13.0, 24.0), (78.0, 7.0, 18.0), "diffuse", 0.003, 8.0, 0.00006, 0.001, 0.1, 0.15, 0.00006, 4230.0,
                      {"dL": -18.0, "da": 7.0, "db": 6.0}, 1.6, ("wood_database", "dallwitz", "temperate_range", "panshin", "cherry_light", "peck"), 0.037, 0.5),
    "birch": Species("birch", 640.0, (79.0, 5.0, 19.0), (82.0, 4.0, 16.0), "diffuse", 0.003, 9.0, 0.00005, 0.0008, 0.08, 0.1, 0.00007, 5610.0,
                     {"dL": -5.0, "db": 7.0}, 1.6, ("wood_database", "dallwitz", "temperate_range", "panshin", "hon_minemura", "peck"), 0.073, 3.0),
    "white_oak": Species("white_oak", 755.0, (62.0, 7.0, 22.0), (78.0, 4.0, 18.0), "ring", 0.0024, 18.0, 0.0004, 0.035, 0.2, 0.2, 0.0003, 5990.0,
                         {"dL": -10.0, "db": 5.0}, 1.2, ("wood_database", "dallwitz", "forests_14_230", "panshin", "hon_minemura", "peck"), 0.056, 3.0),
    "mahogany": Species("mahogany", 590.0, (45.0, 16.0, 20.0), (70.0, 8.0, 18.0), "diffuse", 0.004, 6.0, 0.00008, 0.001, 0.1, 0.5, 0.00018, 4020.0,
                        {"dL": 3.0, "da": -2.0, "db": 4.0}, 2.0, ("wood_database", "dallwitz", "temperate_range", "panshin", "hon_minemura", "peck"), 0.03, 4.0),
}


def species(name):
    if name not in SPECIES:
        raise KeyError(f"no timber species {name}; use one of {', '.join(SPECIES)}")
    return SPECIES[name]


def lab_to_linear(lab):
    l_star, a_star, b_star = lab
    fy = (l_star + 16.0) / 116.0
    fx, fz = fy + a_star / 500.0, fy - b_star / 200.0

    def inverse(f):
        return f ** 3 if f ** 3 > 0.008856 else (f - 16.0 / 116.0) / 7.787

    x, y, z = 0.95047 * inverse(fx), inverse(fy), 1.08883 * inverse(fz)
    rows = ((3.2406, -1.5372, -0.4986), (-0.9689, 1.8758, 0.0415), (0.0557, -0.2040, 1.0570))
    return [round(min(max(sum(m * v for m, v in zip(row, (x, y, z))), 0.0), 1.0), 5) for row in rows]


def linear_to_lab(rgb):
    rows = ((0.4124, 0.3576, 0.1805), (0.2126, 0.7152, 0.0722), (0.0193, 0.1192, 0.9505))
    x, y, z = (sum(m * v for m, v in zip(row, rgb)) / white for row, white in zip(rows, (0.95047, 1.0, 1.08883)))

    def forward(t):
        return t ** (1.0 / 3.0) if t > 0.008856 else 7.787 * t + 16.0 / 116.0

    fx, fy, fz = forward(x), forward(y), forward(z)
    return (116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz))
