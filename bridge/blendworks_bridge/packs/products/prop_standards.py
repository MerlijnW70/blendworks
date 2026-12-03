"""Cited default dimensions, stated ranges and style choices of the prop families, in metres, degrees and litres."""

from collections import namedtuple

from .wood_recipe import load, recipe_exists

Param = namedtuple("Param", "default low high source")

SOURCES = {
    "neufert": "Neufert, Architects' Data, 4th ed. (2012): dining seats 42-48 cm high, 40-50 cm wide and 38-46 cm deep; tables 60 cm of edge per diner and 70-90 cm wide; book shelves 20-32 cm deep with 25-38 cm between shelves.",
    "panero": "Panero and Zelnik, Human Dimension and Interior Space (1979): chair backs 78-95 cm high with a 4-12 degree rake; counter stools 61-66 cm and bar stools 74-79 cm high; foot rests about 45 cm below the seat.",
    "en527": "EN 527-1:2011, office work tables: fixed height 740 mm +- 20 mm.",
    "joyce": "Joyce, The Technique of Furniture Making (1970): chair legs 32-45 mm square, rails 50-80 mm deep and 18-24 mm thick, table legs 45-70 mm, tenons a third of the rail thickness, legs tapered on their inner faces to 55-80 % below the rails, arrises eased 1.5-3 mm.",
    "panels": "Sawn and panel stock: boards 16-22 mm thick (EN 309, EN 13353), plywood backs 4-6 mm.",
    "sagulator": "Shelf deflection at 0.02 inch per foot (Woodbin Sagulator): 18 mm softwood or particle board spans 60-90 cm under books.",
    "din68150": "DIN 68150: beech dowels 8 mm x 35 mm and 10 mm x 40 mm, holes a dowel's length deep in total.",
    "iso3394": "ISO 3394:2012 packaging modules: 600 x 400 mm and 400 x 300 mm footprints of the 1200 x 800 pallet.",
    "en10230": "EN 10230-1 steel wire nails: 2.0 x 35 mm with a 4.5-5 mm head.",
    "crates": "Wooden produce crates: slats 8-12 mm thick and 50-90 mm wide, solid ends 15-22 mm thick, 120-300 mm high.",
    "buckets": "Galvanised steel buckets (catalogue sizes): 10 l at 28 x 25 cm, 12 l at 30 x 26 cm, 14 l at 32 x 28 cm (top diameter x height), 0.4-0.7 mm sheet, 4-5 mm bail wire.",
    "kodak": "Eastman Kodak, Ergonomic Design for People at Work, vol. 1 (1983): power-grip handles 30-40 mm across and at least 100 mm long; screwdriver handles 25-40 mm.",
    "pheasant": "Pheasant, Bodyspace (1996): hand breadth 74-97 mm (5th female to 95th male), so a grip at least 100 mm long.",
    "asme_b107": "ASME B107.41 nail hammers and catalogue sizes: claw hammers 12-24 oz (340-680 g) with 280-400 mm handles; ball-peen 8-32 oz; club hammers 1-2 kg on 250-300 mm handles.",
    "iso2380": "ISO 2380-1: slotted screwdriver tips 0.8 x 4.0, 1.0 x 5.5, 1.2 x 6.5 and 1.2 x 8.0 mm; ISO 2380-2: blades 75-150 mm long.",
    "iso8764": "ISO 8764-1: cross-recess (Phillips) tips PH1, PH2 and PH3 on 4.5, 6 and 8 mm shafts.",
    "iso3318": "ISO 3318 and ISO 7738: combination and open-end wrenches 8-19 mm with the jaw at 15 degrees; head widths about 2.1 s + 6 mm, ring heads 1.55 s + 4 mm, heads 0.35 s + 2 mm thick, length about 11 s + 30 mm (DIN 3113).",
    "gpi": "GPI/SPI 400-series neck finishes: thread diameter T about the nominal size less 0.5 mm, thread depth 1.37 mm, 6 threads per inch (5 for 89 mm), finish height H 10.6 mm (12.7 mm from 58 mm).",
    "bottles": "Glass containers: bottle capacities 330, 500, 750 and 1000 ml, jars 250-1000 ml; brimful capacity 3-7 % above the nominal fill; glass walls 2-4 mm.",
    "densities": "Densities: carbon steel 7850 kg/m3.",
}

MIN_RADII = {
    "furniture": (0.0015, "joyce"),
    "container": (0.0003, "gpi"),
    "tool": (0.0002, "iso2380"),
}

TEXEL_DENSITY = {"furniture": 512.0, "container": 2048.0, "tool": 4096.0}

WOOD = ("oak", "beech", "walnut", "ash")
SOFTWOOD = ("pine", "spruce", "poplar")

TYPES = {
    "furniture/chair": {
        "params": {
            "seat_height": Param(0.45, 0.42, 0.48, "neufert"),
            "seat_width": Param(0.44, 0.40, 0.50, "neufert"),
            "seat_depth": Param(0.42, 0.38, 0.46, "neufert"),
            "seat_thickness": Param(0.022, 0.018, 0.03, "panels"),
            "back_height": Param(0.86, 0.78, 0.95, "panero"),
            "back_rake": Param(8.0, 4.0, 12.0, "panero"),
            "leg_width": Param(0.038, 0.032, 0.045, "joyce"),
            "rail_height": Param(0.06, 0.05, 0.08, "joyce"),
            "rail_thickness": Param(0.02, 0.018, 0.024, "joyce"),
            "edge_radius": Param(0.002, 0.0015, 0.003, "joyce"),
        },
        "styles": {"back": ("slats", "spindles"), "front_leg": ("square_tapered", "turned"), "stretchers": ("none", "side"), "wood": WOOD,
                   "form": ("frame", "windsor", "ladder_back")},
        "fixed_styles": ("form",),
        "triangles": 60000,
    },
    "furniture/table": {
        "params": {
            "height": Param(0.74, 0.72, 0.76, "en527"),
            "length": Param(1.2, 0.8, 1.8, "neufert"),
            "width": Param(0.8, 0.7, 0.9, "neufert"),
            "top_thickness": Param(0.028, 0.022, 0.035, "panels"),
            "overhang": Param(0.04, 0.02, 0.08, "joyce"),
            "corner_radius": Param(0.012, 0.004, 0.05, "joyce"),
            "leg_width": Param(0.055, 0.045, 0.07, "joyce"),
            "rail_height": Param(0.085, 0.07, 0.1, "joyce"),
            "rail_thickness": Param(0.022, 0.02, 0.024, "joyce"),
            "leg_taper": Param(0.65, 0.55, 0.8, "joyce"),
            "edge_radius": Param(0.0025, 0.0015, 0.003, "joyce"),
        },
        "styles": {"leg": ("square_tapered", "turned"), "top": ("solid", "planks"), "edge": ("eased", "thumbnail", "bevelled"), "wood": WOOD},
        "triangles": 50000,
    },
    "furniture/stool": {
        "params": {
            "seat_height": Param(0.45, 0.42, 0.79, "panero"),
            "seat_diameter": Param(0.34, 0.30, 0.38, "neufert"),
            "seat_thickness": Param(0.035, 0.03, 0.045, "panels"),
            "leg_diameter": Param(0.032, 0.028, 0.038, "joyce"),
            "splay": Param(6.0, 0.0, 10.0, "panero"),
            "edge_radius": Param(0.003, 0.0015, 0.004, "joyce"),
        },
        "styles": {"height_class": ("low", "counter", "bar"), "legs": (4, 3), "wood": WOOD},
        "triangles": 50000,
    },
    "furniture/shelf": {
        "params": {
            "height": Param(1.2, 0.8, 2.0, "neufert"),
            "width": Param(0.8, 0.6, 0.9, "sagulator"),
            "depth": Param(0.28, 0.22, 0.32, "neufert"),
            "board_thickness": Param(0.018, 0.016, 0.022, "panels"),
            "plinth_height": Param(0.07, 0.05, 0.1, "joyce"),
            "back_thickness": Param(0.006, 0.004, 0.006, "panels"),
            "edge_radius": Param(0.002, 0.0015, 0.003, "joyce"),
        },
        "styles": {"joint": ("dowel", "housing"), "plinth": ("yes", "no"), "back": ("panel", "none"), "wood": ("oak", "pine", "painted")},
        "triangles": 40000,
    },
    "container/bottle": {
        "params": {
            "volume": Param(0.5, 0.33, 1.0, "bottles"),
            "slenderness": Param(2.7, 2.2, 3.4, "bottles"),
            "wall": Param(0.0025, 0.002, 0.0035, "bottles"),
        },
        "styles": {"finish": ("28-400", "38-400"), "shape": ("round", "flask", "long_neck"), "glass": ("flint", "amber", "green")},
        "choices": {"volume": (0.33, 0.5, 0.75, 1.0)},
        "triangles": 60000,
    },
    "container/jar": {
        "params": {
            "volume": Param(0.5, 0.25, 1.0, "bottles"),
            "slenderness": Param(1.4, 1.0, 1.9, "bottles"),
            "wall": Param(0.003, 0.0025, 0.004, "bottles"),
        },
        "styles": {"finish": ("70-400", "58-400", "89-400"), "shape": ("straight", "shouldered"), "lid": ("gold", "white", "red", "green")},
        "choices": {"volume": (0.25, 0.37, 0.5, 0.75, 1.0)},
        "triangles": 60000,
    },
    "container/crate": {
        "params": {
            "height": Param(0.24, 0.12, 0.30, "crates"),
            "slat_thickness": Param(0.01, 0.008, 0.012, "crates"),
            "slat_width": Param(0.07, 0.05, 0.09, "crates"),
            "end_thickness": Param(0.018, 0.015, 0.022, "crates"),
            "nail_diameter": Param(0.002, 0.002, 0.002, "en10230"),
            "nail_length": Param(0.035, 0.035, 0.035, "en10230"),
            "edge_radius": Param(0.0015, 0.0015, 0.002, "joyce"),
        },
        "styles": {"footprint": ("600x400", "400x300"), "hand_hole": ("yes", "no"), "wood": SOFTWOOD},
        "triangles": 60000,
    },
    "container/bucket": {
        "params": {
            "volume": Param(12.0, 10.0, 14.0, "buckets"),
            "flare": Param(0.8, 0.72, 0.86, "buckets"),
            "sheet": Param(0.0005, 0.0004, 0.0007, "buckets"),
            "bail_diameter": Param(0.0045, 0.004, 0.005, "buckets"),
            "grip_diameter": Param(0.03, 0.026, 0.035, "kodak"),
            "grip_length": Param(0.11, 0.10, 0.13, "pheasant"),
        },
        "styles": {"grip": ("wood", "plastic")},
        "choices": {"volume": (10.0, 12.0, 14.0)},
        "triangles": 60000,
    },
    "tool/hammer": {
        "params": {
            "head_mass": Param(0.45, 0.34, 0.68, "asme_b107"),
            "length": Param(0.33, 0.28, 0.40, "asme_b107"),
            "grip_width": Param(0.032, 0.028, 0.038, "kodak"),
        },
        "styles": {"style": ("claw", "ball_peen", "club"), "wood": ("hickory", "ash")},
        "style_ranges": {
            "ball_peen": {"head_mass": Param(0.45, 0.23, 0.9, "asme_b107"), "length": Param(0.33, 0.28, 0.40, "asme_b107")},
            "club": {"head_mass": Param(1.13, 0.9, 1.8, "asme_b107"), "length": Param(0.27, 0.25, 0.30, "asme_b107")},
        },
        "triangles": 30000,
    },
    "tool/screwdriver": {
        "params": {
            "blade_length": Param(0.1, 0.075, 0.15, "iso2380"),
            "handle_length": Param(0.1, 0.085, 0.12, "kodak"),
            "handle_diameter": Param(0.032, 0.026, 0.04, "kodak"),
        },
        "styles": {"tip": ("slotted", "phillips"), "size": (2, 1, 3, 4), "handle": ("fluted", "wood"), "colour": ("amber", "red", "yellow", "blue")},
        "triangles": 30000,
    },
    "tool/wrench": {
        "params": {
            "size": Param(0.013, 0.008, 0.019, "iso3318"),
            "length_factor": Param(1.0, 0.92, 1.08, "iso3318"),
        },
        "styles": {"style": ("combination", "open_end"), "finish": ("satin", "polished")},
        "choices": {"size": (0.008, 0.01, 0.011, 0.012, 0.013, 0.014, 0.015, 0.016, 0.017, 0.018, 0.019)},
        "triangles": 20000,
    },
}

STOOL_HEIGHTS = {"low": Param(0.45, 0.42, 0.48, "neufert"), "counter": Param(0.635, 0.61, 0.66, "panero"), "bar": Param(0.765, 0.74, 0.79, "panero")}
SLOTTED_TIPS = {1: (0.0008, 0.004), 2: (0.001, 0.0055), 3: (0.0012, 0.0065), 4: (0.0012, 0.008)}
PHILLIPS_SHAFTS = {1: 0.0045, 2: 0.006, 3: 0.008, 4: 0.008}
NECK_FINISHES = {"28-400": (0.028, 6), "38-400": (0.038, 6), "58-400": (0.058, 6), "70-400": (0.070, 6), "89-400": (0.089, 5)}
STEEL_DENSITY = 7850.0


FORM_RECIPES = {"windsor": "windsor_sack_back", "ladder_back": "ladder_back"}
RECIPE_FAMILIES = {"furniture/windsor_chair": "windsor", "furniture/ladder_back_chair": "ladder_back"}
RECIPE_TRIANGLES = 120000


def recipe_type(form):
    recipe = load(FORM_RECIPES[form])
    params, choices = {}, {}
    for name, entry in recipe.get("params", {}).items():
        if entry.get("kind"):
            continue
        key = f"{recipe['name']}:{name}"
        SOURCES[key] = entry["source"]
        params[name] = Param(float(entry["value"]), float(entry["low"]), float(entry["high"]), key)
        if entry.get("choices"):
            choices[name] = tuple(float(value) for value in entry["choices"])
    return {"params": params, "choices": choices, "styles": {"form": (form,)}, "fixed_styles": ("form",), "triangles": RECIPE_TRIANGLES}


for family, form in RECIPE_FAMILIES.items():
    if recipe_exists(FORM_RECIPES[form]):
        TYPES[family] = recipe_type(form)


def family_of(kind):
    return kind.split("/")[0]


def ranges_of(kind, styles):
    spec = TYPES[kind]
    params = dict(spec["params"])
    for style_name in spec.get("style_ranges", {}):
        if style_name in styles.values():
            params.update(spec["style_ranges"][style_name])
    if kind == "furniture/stool":
        params["seat_height"] = STOOL_HEIGHTS[styles["height_class"]]
    return params
