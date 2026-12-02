"""Land cover classes from the ground fields, by cited land capability and indicator-value thresholds."""

import math

import numpy

from ..materials import leaf_optics

CLASSES = ("meadow", "dry_grass", "wet_meadow", "shrub", "forest", "hedgerow", "bare")
CODE = {name: index for index, name in enumerate(CLASSES)}
THRESHOLDS = {
    "bare_slope": 38.0,
    "bare_soil": 0.08,
    "farmed_slope": 25.0,
    "rooting_soil": 0.5,
    "waterlogged_moisture": 10.0,
    "wet_moisture": 7.0,
    "dry_moisture": 4.5,
    "sun_drying": 1.5,
    "riparian_width": 10.0,
    "sources": {
        "bare_slope": "scree and rock stand at the angle of repose of coarse debris, 35 to 40 degrees (Carson 1977)",
        "bare_soil": "lithosols under 0.1 m carry no closed sward (FAO WRB Leptosols)",
        "farmed_slope": "Bibby et al. 1982 Land Capability for Agriculture: no farming over 25 degrees, falling capability from 3 degrees",
        "rooting_soil": "Bibby et al. 1982: soils under 0.5 m limit grassland capability",
        "waterlogged_moisture": "Ellenberg et al. 1992: moisture value 10 is ground waterlogged all year",
        "wet_moisture": "Ellenberg et al. 1992: moisture value 7 and up marks wet meadows (Molinietalia)",
        "dry_moisture": "Ellenberg et al. 1992: moisture value 4 and under marks dry grassland (Festuco-Brometea)",
        "sun_drying": "McCune and Keon 2002 heat load: south-west slopes run about 1.5 moisture steps drier",
        "riparian_width": "Broadmeadow and Nisbet 2004: a riparian strip of trees about 10 m wide",
    },
}
ALLOCATION = {
    "forest": 0.33,
    "shrub": 0.05,
    "parish": 1000.0,
    "region": 6000.0,
    "least_spread": 0.03,
    "sources": {
        "least_spread": "land whose suitability varies less than 0.03 is uniform farmland and keeps few woods",
        "method": "Verburg et al. 2002 CLUE-S: the area a land use claims comes from statistics, its place from the land's suitability",
        "forest": "Forest Europe 2020 State of Europe's Forests: forest covers about a third of Europe's land",
        "shrub": "EEA CORINE Land Cover 2018: transitional woodland-shrub covers about 5 % of the land",
        "region": "Rackham 1986: whole districts differ, wooded hill country beside open champion lowland, so a parish poorer than its district keeps more wood",
        "parish": "Rackham 1986 The History of the Countryside: each parish, about 3 km across, kept its woods on its own poorest land",
    },
}
HEDGES = {
    "field_side": 200.0,
    "hedged_share": 0.45,
    "half_width": 2.0,
    "sources": {
        "field_side": "Fritz et al. 2015: European fields are mostly 2 to 16 ha; 4 ha squares are 200 m",
        "hedged_share": "Carey et al. 2008 Countryside Survey 2007: 477 000 km of managed hedges in Great Britain, about 4.5 km per km2 of farmland, 0.45 of 10 km/km2 of field boundary",
        "half_width": "hedges are kept 3 to 4 m wide (Carey et al. 2008)",
    },
}
APPEARANCE = {
    "meadow": {"leaf": "grass", "lai": 2.5, "dry": 0.1, "inclination": leaf_optics.ERECTOPHILE_MEAN},
    "dry_grass": {"leaf": "grass", "lai": 1.2, "dry": 0.45, "inclination": leaf_optics.ERECTOPHILE_MEAN},
    "wet_meadow": {"leaf": "grass", "lai": 4.0, "dry": 0.05, "inclination": leaf_optics.ERECTOPHILE_MEAN},
    "shrub": {"leaf": "grass", "lai": 2.0, "dry": 0.3, "inclination": leaf_optics.ERECTOPHILE_MEAN},
    "forest": {"leaf": "grass", "lai": 1.0, "dry": 0.0, "inclination": leaf_optics.ERECTOPHILE_MEAN, "soil": "litter"},
    "hedgerow": {"leaf": "grass", "lai": 2.5, "dry": 0.2, "inclination": leaf_optics.ERECTOPHILE_MEAN},
    "bare": {"leaf": None, "lai": 0.0, "dry": 0.0, "inclination": 0.0},
    "ground": "the colour is the ground under the class: trees and shrubs on it are drawn as plants; the forest floor is a sparse herb layer (LAI about 1, Ellenberg 1988) over leaf litter",
    "sources": ("Asner, Scurlock and Hicke 2003: leaf area index of grassland, shrubland and temperate deciduous forest",
                "Grime et al. 1988: dry calcareous swards are sparse and half senescent by midsummer"),
}
BARE_SOIL = (0.16, 0.13, 0.1)
VISIBLE_ALBEDO = {
    "meadow": (0.03, 0.10), "wet_meadow": (0.03, 0.08), "shrub": (0.03, 0.10), "hedgerow": (0.03, 0.10),
    "dry_grass": (0.05, 0.15), "forest": (0.03, 0.12), "bare": (0.10, 0.25),
    "sources": {
        "grass": "Asner 1998 and Hall et al. 1990: green grass canopies reflect 3 to 10 % of visible light",
        "dry_grass": "senescent grass reflects 5 to 15 % of visible light (Asner 1998)",
        "forest": "a forest floor of herbs over leaf litter, 3 to 12 % (Hall et al. 1990)",
        "bare": "dry loam and silt soils reflect 10 to 25 % of visible light (Bowers and Hanks 1965)",
    },
}


def heat_load(slope, aspect):
    folded = numpy.abs(180.0 - numpy.abs(numpy.asarray(aspect, dtype=float) - 225.0))
    return (1.0 - numpy.cos(numpy.radians(folded))) * 0.5 * numpy.sin(numpy.radians(numpy.clip(slope, 0.0, 90.0)))


def effective_moisture(wetness, slope, aspect):
    return numpy.asarray(wetness, dtype=float) - THRESHOLDS["sun_drying"] * 2.0 * heat_load(slope, aspect)


def cell_hash(cells, seed, stream):
    value = (cells[:, 0].astype(numpy.int64) * 73856093) ^ (cells[:, 1].astype(numpy.int64) * 19349663) ^ (int(seed) * 83492791 + stream * 2654435761)
    value = value.astype(numpy.uint64)
    for shift, factor in ((33, 0xFF51AFD7ED558CCD), (33, 0xC4CEB9FE1A85EC53)):
        value ^= value >> numpy.uint64(shift)
        value *= numpy.uint64(factor)
    value ^= value >> numpy.uint64(33)
    return (value >> numpy.uint64(11)).astype(numpy.float64) / float(1 << 53)


def field_centres(cells, seed):
    jitter = numpy.column_stack([cell_hash(cells, seed, 41), cell_hash(cells, seed, 43)])
    return (cells + 0.2 + 0.6 * jitter) * HEDGES["field_side"]


def boundary_distance(xy, seed):
    home = numpy.floor(numpy.asarray(xy, dtype=float)[:, :2] / HEDGES["field_side"])
    offsets = numpy.array([(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)], dtype=float)
    cells = home[:, None, :] + offsets[None, :, :]
    centres = field_centres(cells.reshape(-1, 2), seed).reshape(cells.shape)
    gaps = numpy.hypot(xy[:, None, 0] - centres[:, :, 0], xy[:, None, 1] - centres[:, :, 1])
    order = numpy.argsort(gaps, axis=1)[:, :2]
    rows = numpy.arange(len(home))
    first, second = cells[rows, order[:, 0]], cells[rows, order[:, 1]]
    keys = numpy.sort(numpy.column_stack([first[:, 0] * 7919 + first[:, 1], second[:, 0] * 7919 + second[:, 1]]), axis=1)
    hedged = cell_hash(keys, seed, 47) < HEDGES["hedged_share"]
    near, far = gaps[rows, order[:, 0]], gaps[rows, order[:, 1]]
    separation = numpy.hypot(*(centres[rows, order[:, 1]] - centres[rows, order[:, 0]]).T)
    return (far * far - near * near) / (2.0 * numpy.maximum(separation, 1e-9)), hedged


def farm_suitability(fields):
    limits = THRESHOLDS
    slope = numpy.asarray(fields["slope"], dtype=float)
    moisture = effective_moisture(fields["wetness"], slope, fields["aspect"])
    steep = numpy.clip(1.0 - slope / limits["farmed_slope"], 0.0, 1.0)
    rooted = numpy.clip(numpy.asarray(fields["soil_depth"], dtype=float) / limits["rooting_soil"], 0.0, 1.0)
    drained = numpy.clip((limits["waterlogged_moisture"] - moisture) / (limits["waterlogged_moisture"] - limits["wet_moisture"]), 0.0, 1.0)
    warm = 0.85 + 0.3 * heat_load(slope, fields["aspect"])
    return steep * rooted * drained * warm


def normal_quantile(share):
    low, high = -8.0, 8.0
    for _ in range(60):
        middle = 0.5 * (low + high)
        if 0.5 * (1.0 + math.erf(middle / math.sqrt(2.0))) < share:
            low = middle
        else:
            high = middle
    return 0.5 * (low + high)


def window(values, blur, sigma):
    mean = blur(values, sigma)
    spread = numpy.sqrt(numpy.maximum(blur(values * values, sigma) - mean * mean, ALLOCATION["least_spread"] ** 2))
    return mean, spread


def standing(suitability, blur, cell):
    parish_mean, parish_spread = window(suitability, blur, ALLOCATION["parish"] / cell)
    region_mean, region_spread = window(suitability, blur, ALLOCATION["region"] / cell)
    within = (suitability - parish_mean) / parish_spread
    between = (parish_mean - region_mean) / region_spread
    return (within + between) / math.sqrt(2.0)


def claims():
    return {"forest": normal_quantile(ALLOCATION["forest"]), "shrub": normal_quantile(ALLOCATION["forest"] + ALLOCATION["shrub"])}


def classify(fields, xy, rank, seed=0):
    slope = numpy.asarray(fields["slope"], dtype=float)
    soil = numpy.asarray(fields["soil_depth"], dtype=float)
    moisture = effective_moisture(fields["wetness"], slope, fields["aspect"])
    water = numpy.asarray(fields["water_distance"], dtype=float)
    limits_of_use = claims()
    limits = THRESHOLDS
    found = numpy.full(len(slope), CODE["meadow"], dtype=numpy.int32)
    found[moisture <= limits["dry_moisture"]] = CODE["dry_grass"]
    found[(moisture >= limits["wet_moisture"]) | (water <= limits["riparian_width"])] = CODE["wet_meadow"]
    beside_water = water <= limits["riparian_width"]
    found[~beside_water & (rank <= limits_of_use["shrub"])] = CODE["shrub"]
    found[~beside_water & (rank <= limits_of_use["forest"])] = CODE["forest"]
    gap, hedged = boundary_distance(numpy.asarray(xy, dtype=float), seed)
    farmed = numpy.isin(found, [CODE["meadow"], CODE["dry_grass"], CODE["wet_meadow"]]) & ~beside_water
    found[farmed & hedged & (gap <= HEDGES["half_width"])] = CODE["hedgerow"]
    found[(slope >= limits["bare_slope"]) | (soil < limits["bare_soil"])] = CODE["bare"]
    return found


CLASS_GROUPS = {"meadow": "meadow_grass", "dry_grass": "steppe_grass", "wet_meadow": "tall_grass", "shrub": "tall_grass"}


def seasonal_dead(field):
    return {name: field.grass(group)["standing_dead"] for name, group in CLASS_GROUPS.items()}


def class_colour(name, sun_elevation=leaf_optics.REFERENCE_SUN, dead=None):
    look = APPEARANCE[name]
    if look["leaf"] is None:
        return tuple(BARE_SOIL)
    soil = leaf_optics.OPTICS[look["soil"]]["reflectance"] if "soil" in look else leaf_optics.MEADOW_SOIL
    green = leaf_optics.canopy_reflectance(look["leaf"], look["lai"], soil, sun_elevation, look["inclination"])
    straw = leaf_optics.canopy_reflectance("straw", look["lai"], soil, sun_elevation, look["inclination"])
    dry = 1.0 - (1.0 - look["dry"]) * (1.0 - (dead or {}).get(name, 0.0))
    return tuple(float(value) for value in green * (1.0 - dry) + straw * dry)


def colours(codes, dead=None):
    table = numpy.array([class_colour(name, dead=dead) for name in CLASSES])
    return table[numpy.asarray(codes, dtype=int)]


def shares(codes):
    codes = numpy.asarray(codes, dtype=int)
    return {name: round(float((codes == index).mean()), 4) if len(codes) else 0.0 for index, name in enumerate(CLASSES)}
