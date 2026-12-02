"""The composer's rules: place types, climates, seasons, times of day and quality profiles that complete a place plan."""

LANDSCAPES = ("lake", "pond", "river", "meadow", "woodland", "valley")
INTERIORS = ("dining_room", "living_room", "kitchen", "bedroom", "workshop", "hall")
STUDIOS = ("product", "machine")
PLACE_TYPES = LANDSCAPES + INTERIORS + STUDIOS
QUALITIES = ("test", "preview", "final")
MOODS = ("wide", "close-up", "detail")
SEASONS = ("spring", "summer", "autumn", "winter")
CLIMATES = ("temperate", "boreal", "mediterranean", "alpine", "arid", "tropical")
DEFAULT_SEED = 3

ROLLING_LAND = {"height": 9.0, "scale": 180.0, "octaves": 5, "hurst": 0.8}
BROAD_HILLS = {"amplitude": 100.0, "seed": 260, "scale": 2500.0, "octaves": 3, "hurst": 0.5}
GRASSLAND = {"grass_ground": {"density": 0.75, "dryness": 0.2}}
FOREST_GROUND = {"grass_ground": {"density": 0.35, "dryness": 0.1}}

LANDSCAPE_RULES = {
    "lake": {"scale": "large", "forest": "far_bank", "extent": 300.0, "resolution": {"test": 151, "final": 301}, "ring": 1, "ring_resolution": 101, "skirt": 4.0, "relief": ROLLING_LAND,
             "hills": BROAD_HILLS, "ground": GRASSLAND, "water": "lake", "views": ["wide", "shore", "edge", "meadow"],
             "elements": ["a river flowing into the lake", "boulders along the shore", "reeds along the shore", "a forest on the far bank", "copses",
                          "a hedgerow", "meadow", "distant forest", "valley mist"]},
    "pond": {"scale": "small", "forest": "far_bank", "extent": 160.0, "resolution": {"test": 161, "final": 321}, "ring": 1, "ring_resolution": 61, "skirt": 2.0,
             "relief": {"height": 4.0, "scale": 90.0, "octaves": 5, "hurst": 0.75}, "hills": BROAD_HILLS, "ground": GRASSLAND, "water": "pond",
             "views": ["wide", "shore"], "elements": ["boulders along the shore", "reeds along the shore", "copses", "meadow", "distant forest"]},
    "river": {"scale": "large", "forest": "far_bank", "extent": 300.0, "resolution": {"test": 151, "final": 301}, "ring": 1, "ring_resolution": 101, "skirt": 4.0, "relief": ROLLING_LAND,
              "hills": BROAD_HILLS, "ground": GRASSLAND, "water": "river", "views": ["wide", "shore"],
              "elements": ["boulders along the shore", "reeds along the shore", "copses", "meadow", "distant forest"]},
    "meadow": {"scale": "large", "forest": "far_bank", "extent": 300.0, "resolution": {"test": 151, "final": 301}, "ring": 1, "ring_resolution": 101, "skirt": 4.0, "relief": ROLLING_LAND,
               "hills": BROAD_HILLS, "ground": GRASSLAND, "water": None, "views": ["wide", "meadow"],
               "elements": ["meadow", "copses", "a hedgerow", "distant forest"]},
    "woodland": {"scale": "small", "forest": "around", "extent": 200.0, "resolution": {"test": 321, "final": 481}, "ring": 1, "ring_resolution": 81, "skirt": 3.0,
                 "relief": {"height": 14.0, "scale": 110.0, "octaves": 5, "hurst": 0.75}, "hills": BROAD_HILLS, "ground": FOREST_GROUND, "water": None,
                 "views": ["wide"], "elements": ["a forest", "forest floor", "distant forest"]},
    "valley": {"scale": "large", "forest": "far_bank", "extent": 300.0, "resolution": {"test": 151, "final": 301}, "ring": 1, "ring_resolution": 101, "skirt": 4.0,
               "relief": {"height": 30.0, "scale": 220.0, "octaves": 5, "hurst": 0.8}, "hills": BROAD_HILLS, "ground": GRASSLAND, "water": "river",
               "views": ["wide", "meadow"], "elements": ["meadow", "copses", "distant forest", "valley mist"]},
}

ROOM_RULES = {
    "dining_room": {"hall": True, "size": [5.2, 4.4], "furniture": ["a table with chairs"], "floor": {"pattern": "planks", "material": "oak"}, "walls": "paint"},
    "living_room": {"hall": True, "size": [5.6, 4.6], "furniture": ["an armchair", "a sideboard"], "floor": {"pattern": "planks", "material": "oak"}, "walls": "wallpaper"},
    "kitchen": {"hall": True, "size": [4.2, 3.6], "furniture": ["a table with chairs"], "floor": {"pattern": "tiles", "material": "terracotta"}, "walls": "paint"},
    "bedroom": {"hall": True, "size": [4.4, 3.8], "furniture": ["a chest of drawers"], "floor": {"pattern": "planks", "material": "oak"}, "walls": "paint"},
    "workshop": {"hall": True, "size": [6.0, 4.6], "furniture": ["a workbench"], "floor": {"pattern": "tiles", "material": "slate", "size": 0.6},
                 "walls": "render", "trim": {"skirting": False, "cornice": 0.0}, "age": 0.6, "wants": ["a concrete floor", "a work light over the workbench"]},
    "hall": {"hall": False, "size": [2.4, 4.4], "furniture": [], "floor": {"pattern": "tiles", "material": "terracotta"}, "walls": "wallpaper"},
}

STUDIO_RULES = {
    "product": {"backdrop": {"width": 7.0, "depth": 4.0, "height": 3.0, "radius": 0.9, "wall": 1.6}, "views": ["hero"]},
    "machine": {"backdrop": {"width": 7.0, "depth": 4.0, "height": 3.0, "radius": 0.9, "wall": 1.6}, "views": ["hero"]},
}

CLIMATE_RULES = {
    "temperate": {"latitude": 52.0, "trees": ["oak", "birch", "maple", "willow"], "far_trees": ["birch", "pine", "oak"], "cover": "meadow"},
    "boreal": {"latitude": 62.0, "trees": ["pine", "birch"], "far_trees": ["pine", "birch"], "cover": "forest_floor"},
    "mediterranean": {"latitude": 40.0, "trees": ["olive", "oak", "pine"], "far_trees": ["pine", "olive"], "cover": "dry_steppe"},
    "alpine": {"latitude": 46.5, "trees": ["pine", "birch"], "far_trees": ["pine"], "cover": "meadow"},
    "arid": {"latitude": 30.0, "trees": ["olive"], "far_trees": ["olive"], "cover": "dry_steppe"},
    "tropical": {"latitude": 10.0, "trees": ["willow"], "far_trees": ["willow"], "cover": "meadow"},
}
CLIMATE_BANDS = ((23.5, "tropical"), (35.0, "arid"), (44.0, "mediterranean"), (58.0, "temperate"), (90.0, "boreal"))

SEASON_RULES = {
    "spring": {"date": "04-25"},
    "summer": {"date": "07-10"},
    "autumn": {"date": "10-15"},
    "winter": {"date": "01-20"},
}
SOUTHERN_SEASON = {"spring": "autumn", "summer": "winter", "autumn": "spring", "winter": "summer"}
CLOCK = {"dawn": "06:00", "morning": "09:00", "noon": "13:00", "afternoon": "15:30", "golden_hour": "19:30", "evening": "19:00",
         "sunset": "20:30", "dusk": "21:00"}
LIT_INTERIOR_TIMES = ("morning", "noon", "afternoon")

QUALITY_RULES = {
    "test": {"tree_detail": 0.25, "tree_variants": 1, "parallel": False, "far_tree_detail": 0.1, "far_frames": 4, "far_detail": 64, "cover_share": 0.05,
             "cloud_form": "sheet", "room_detail": "low", "leaves": "low"},
    "preview": {"tree_detail": 0.5, "tree_variants": 1, "parallel": True, "far_tree_detail": 0.2, "far_frames": 6, "far_detail": 96, "cover_share": 0.25,
                "cloud_form": "auto", "room_detail": "low", "leaves": "low"},
    "final": {"tree_detail": 1.0, "tree_variants": 2, "parallel": True, "far_tree_detail": 0.3, "far_frames": 8, "far_detail": 128, "cover_share": 1.0,
              "cloud_form": "auto", "room_detail": "full", "leaves": "full"},
}

WEATHER_NAMES = ("clear", "hazy", "fair_cumulus", "scattered", "broken", "overcast", "light_rain", "heavy_rain", "thunderstorm")
DEFAULT_WEATHER = {"landscape": "fair_cumulus", "interior": "fair_cumulus", "studio": None}
DEFAULT_TIME = {"landscape": "afternoon", "interior": "afternoon", "studio": None}

STAGE_SEEDS = {"land": 0, "weather": -1, "water": 0, "river": 2, "rocks": 1, "woodland": 4, "fields": 2, "cover": 2, "horizon": -3, "room": 0}


def kind_of(place):
    if place in LANDSCAPES:
        return "landscape"
    if place in INTERIORS:
        return "interior"
    return "studio"


def climate_at(latitude):
    distance = abs(latitude)
    return next(name for edge, name in CLIMATE_BANDS if distance <= edge)


def stage_seed(seed, stage, most):
    return (seed + STAGE_SEEDS[stage]) % (most + 1)

PLACE_NEAREST = {
    "coast": ("lake", "open water with a shore; no sea, surf or beach"),
    "beach": ("lake", "a shore on open water; no sand beach or surf"),
    "seaside": ("lake", "a shore on open water; no sea"),
    "stream": ("river", "running water between banks"),
    "brook": ("river", "running water between banks"),
    "creek": ("river", "running water between banks"),
    "forest": ("woodland", "the same place"),
    "wood": ("woodland", "the same place"),
    "garden": ("meadow", "open grassland; no beds or paths"),
    "park": ("meadow", "open grassland with copses; no paths or benches"),
    "field": ("meadow", "open grassland"),
    "mountain": ("valley", "terrain only: steeper land, no rock faces or snow"),
    "escarpment": ("valley", "terrain only: the landform command grows escarpments with strata and scree; the composer does not place it yet"),
    "glacial valley": ("valley", "terrain only: no glacial trough yet"),
    "glacial lake": ("lake", "a lake in rolling land; no glacial trough yet"),
    "dunes": ("meadow", "open land; no dune field yet"),
    "desert": ("meadow", "open land; no dune field yet"),
    "cliff coast": ("lake", "open water with a shore; no sea cliffs yet"),
    "hills": ("valley", "terrain only: rolling relief"),
    "street": ("valley", "terrain only: no road, pavement or buildings"),
    "swamp": ("pond", "still shallow water with reeds"),
    "marsh": ("pond", "still shallow water with reeds"),
    "snowfield": ("meadow", "open land without snow cover"),
    "garage": ("workshop", "an interior with a workbench"),
    "showroom": ("machine", "a studio for the machine"),
    "office": ("living_room", "a furnished room"),
}
TWILIGHT = {"sun_below": 0.0, "compensation": -1.5,
            "basis": "a twilight landscape is placed one to two stops under the meter so it keeps the low light of dusk (A. Adams, The Negative, 1981: dusk scenes in zones III to IV)"}
