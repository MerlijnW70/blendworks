"""Rules of the landscape stages: how water, stones, stands, views and cover are laid for each landscape place type."""

LAKE_VIEWS = {
    "wide": {"eye_height": [10.0, 14.0], "lens": [20.0, 35.0], "distance": [90.0, 200.0], "margin": 20.0, "must_see": ["water", "horizon"]},
    "shore": {"eye_height": [1.0, 1.6], "lens": [20.0, 50.0], "distance": [3.0, 40.0], "radius": 4.0, "lift": 0.2, "must_see": ["water"]},
    "edge": {"eye_height": [1.5, 1.7], "lens": [24.0, 35.0], "distance": [25.0, 70.0], "radius": 15.0, "lift": 8.0, "must_see": []},
    "meadow": {"eye_height": [0.8, 1.1], "lens": [24.0, 35.0], "distance": [40.0, 140.0], "radius": 15.0, "must_see": ["water"]},
}
SMALL_VIEWS = {
    "wide": {"eye_height": [1.4, 1.8], "lens": [18.0, 35.0], "distance": [12.0, 60.0], "margin": 8.0, "must_see": ["water"]},
    "shore": {"eye_height": [1.0, 1.6], "lens": [20.0, 50.0], "distance": [3.0, 25.0], "radius": 4.0, "lift": 0.2, "must_see": ["water"]},
    "edge": {"eye_height": [1.5, 1.7], "lens": [24.0, 35.0], "distance": [15.0, 50.0], "radius": 10.0, "lift": 6.0, "must_see": []},
    "meadow": {"eye_height": [0.8, 1.1], "lens": [24.0, 35.0], "distance": [15.0, 60.0], "radius": 10.0, "must_see": []},
}
INSIDE_VIEWS = {
    "wide": {"eye_height": [1.5, 1.7], "lens": [18.0, 35.0], "distance": [3.0, 24.0], "margin": 6.0, "must_see": ["water"]},
    "shore": {"eye_height": [1.0, 1.6], "lens": [20.0, 50.0], "distance": [2.0, 12.0], "radius": 3.0, "lift": 0.2, "must_see": ["water"]},
    "edge": {"eye_height": [1.5, 1.7], "lens": [24.0, 35.0], "distance": [8.0, 30.0], "radius": 8.0, "lift": 4.0, "must_see": []},
    "meadow": {"eye_height": [0.8, 1.1], "lens": [24.0, 35.0], "distance": [5.0, 25.0], "radius": 6.0, "must_see": []},
}
WATER = {
    "lake": {"inner": 0.3, "args": {}, "least_area": 1000.0, "hollows": 8},
    "pond": {"inner": 0.18, "args": {}, "least_area": 150.0, "hollows": 8},
}
RIVER = {
    "lake": {"width": 4.0, "depth": 0.6, "trials": 6, "least_length": 80.0, "rise": 2.0, "reach": 0.45, "least_reach": 45.0, "stride": 40, "sources": 8000, "view_stride": 6, "view_spots": 6},
    "woodland": {"width": 1.6, "depth": 0.3, "trials": 6, "least_length": 60.0, "rise": 4.0, "reach": 0.45, "least_reach": 20.0, "stride": 40, "sources": 8000, "view_stride": 6, "view_spots": 6},
    "default": {"width": 3.0, "depth": 0.5, "trials": 6, "least_length": 80.0, "rise": 2.0, "reach": 0.45, "least_reach": 30.0, "stride": 40, "sources": 8000, "view_stride": 6, "view_spots": 6},
}
STONES = {
    "material": {"stone": {"lithology": "granite", "lichen": 0.3, "moss": 0.25}},
    "shore": {"shore_width": 2.5, "shore_depth": 0.3, "cluster_density": 0.03, "per_cluster": 9.0, "cluster_radius": 0.7, "size_range": [0.12, 1.4],
              "burial": [0.2, 0.55], "worked_distance": 0.9, "shore_wet": 0.3, "max_count": 700},
}
SHADED_STONES = {
    "material": {"stone": {"lithology": "sandstone", "lichen": 0.1, "moss": 0.65}},
    "shore": {"shore_width": 1.5, "shore_depth": 0.2, "cluster_density": 0.05, "per_cluster": 7.0, "cluster_radius": 0.6, "size_range": [0.1, 1.1],
              "burial": [0.25, 0.6], "worked_distance": 0.3, "shore_wet": 0.6, "max_count": 500},
    "basis": {"moss": "bryophytes cover shaded, humid stream boulders in closed woodland (J. M. Glime, Bryophyte Ecology, vol. 1, ch. 8 and 11)",
              "worked_distance": "a small stream reworks only the stones in its wetted channel; above it boulders stay subangular",
              "lithology": "a plan gives no bedrock; a shaded stream takes sandstone, a fine sedimentary stone that wets darker than granite"},
}
STANDS = {
    "forest": {"rim": 30.0, "depth": 300.0, "half": 130.0, "slant": 70.0},
    "copses": {"area": 140.0, "count": 5, "radius": 11.0},
    "hedgerow": {"side": 60.0, "length": 240.0, "bends": [[0.5, 8.0], [1.0, 22.0]]},
    "rim_wander": 8.0,
    "rim_wavelength": 60.0,
}
SMALL_STANDS = {
    "forest": {"rim": 12.0, "depth": 120.0, "half": 60.0, "slant": 25.0},
    "copses": {"area": 50.0, "count": 4, "radius": 7.0},
    "hedgerow": {"side": 25.0, "length": 100.0, "bends": [[0.5, 4.0], [1.0, 10.0]]},
    "rim_wander": 4.0,
    "rim_wavelength": 30.0,
}
HORIZON = {"style": "rolling", "mist": {"radius": 2500.0, "fade": 6.0, "valley_width": 250.0}, "haze": {"height_falloff": 1200.0, "method": "depth"}}
SMALL_MIST = {"radius": 120.0, "valley_width": 40.0, "thickness": 3.5, "fade": 3.0}
COVER = {"near": 120.0, "most": 5_000_000, "least": 1000}
SMALL_COVER = {"near": 30.0, "most": 6_000_000, "least": 1000}
POPULATIONS = {
    "sedge": {"density": 25.0, "shore": 1.2, "clumping": {"radius": 0.6, "per_clump": 12.0}},
    "reed": {"density": 8.0, "shore": 1.2, "clumping": {"radius": 1.2, "per_clump": 18.0}},
    "leaf": {"density": 60.0},
    "flower": {"density": 6.0, "clumping": {"radius": 1.5, "per_clump": 8.0}},
    "tuft": {"density": 4.0},
    "grass": {"density": 400.0},
    "twig": {"density": 3.0},
    "pebble": {"density": 2.0},
    "mound": {"density": 0.3},
}
SHORE_RELATIONS = ("along", "beside", "by", "near", "at", "on", "in")
WATER_WORDS = ("shore", "water", "lake", "pond", "river", "stream", "bank", "banks", "edge of the water", "water's edge")
SHORE_VIEW = {"water_line": 0.8, "most_points": 1500, "crowd_radius": 2.0, "inner": 0.45, "group_spread": 2.0, "groups": 4, "group_gap": 6.0}
WATER_LINE_BAND = 0.5
CLEAR_VIEW = {"reach": 3.0, "columns": 9, "rows": 5, "most_shut": 0.2}
WATER_REACH = 100.0
SOURCE_PERCENTILE = 60.0


def views(rule):
    if rule["forest"] == "around":
        return INSIDE_VIEWS
    return LAKE_VIEWS if rule["scale"] == "large" else SMALL_VIEWS


def stands(rule):
    return STANDS if rule["scale"] == "large" else SMALL_STANDS


def cover(rule):
    return COVER if rule["scale"] == "large" else SMALL_COVER


def river(place):
    return RIVER.get(place, RIVER["default"])


def stones_for(rule):
    return SHADED_STONES if rule["forest"] == "around" else STONES


def mist(rule):
    return dict(HORIZON["mist"] if rule["scale"] == "large" else SMALL_MIST)


def by_water(item):
    return item["relation"] in SHORE_RELATIONS and any(word in (item["target"] or "") for word in WATER_WORDS)
