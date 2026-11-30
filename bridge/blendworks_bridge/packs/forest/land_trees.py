"""How many trees each land cover carries: stems per hectare by class, groups in open land and rows along water."""

import bpy
import numpy

from ...core.ground import Site, sample
from .forest_place import cell_random

LAND_COVER_CLASSES = ("meadow", "dry_grass", "wet_meadow", "shrub", "forest", "hedgerow", "bare")
OPEN_LAND = ("meadow", "dry_grass", "wet_meadow")
STEMS_PER_HECTARE = {
    "forest": (200.0, 600.0),
    "shrub": (100.0, 300.0),
    "hedgerow": (1500.0, 3000.0),
    "open": (0.5, 2.0),
    "riparian": (60.0, 150.0),
    "sources": {
        "forest": "Pretzsch 2009 Forest Dynamics, Growth and Yield: mature temperate broadleaf and mixed stands hold 200 to 600 stems per ha",
        "shrub": "scrub of hawthorn and blackthorn on grazed slopes, 100 to 300 woody plants per ha (Tansley 1939)",
        "hedgerow": "a laid hedge has a shrub every 0.3 to 0.6 m along its 3 to 4 m width (Pollard, Hooper and Moore 1974)",
        "open": "Manning, Fischer and Lindenmayer 2006: scattered trees stand at about 0.5 to 2 per ha in European farmland",
        "riparian": "Broadmeadow and Nisbet 2004: bankside trees about 10 m apart in a strip 10 m wide",
    },
}
GROUPS = {"cell": 100.0, "share": 0.04, "radius": 18.0, "fill": 0.45,
          "source": "tree groups (copses of 3 to 10 trees) about 4 per km2 in pasture (Rackham 1986)"}
SCALES = {"forest": (0.85, 1.15), "shrub": (0.35, 0.55), "hedgerow": (0.3, 0.45), "open": (1.0, 1.3), "riparian": (0.8, 1.1)}
RIPARIAN_WIDTH = 10.0
GROUP_STREAM = 51


def middle(span):
    return 0.5 * (span[0] + span[1])


def group_nearness(xy, seed):
    side = GROUPS["cell"]
    home = numpy.floor(numpy.asarray(xy, dtype=float)[:, :2] / side)
    nearest = numpy.full(len(home), numpy.inf)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            cells = home + numpy.array([dx, dy])
            present = cell_random(cells, seed, GROUP_STREAM) < GROUPS["share"]
            centre = (cells + numpy.column_stack([cell_random(cells, seed, GROUP_STREAM + 1), cell_random(cells, seed, GROUP_STREAM + 2)])) * side
            gap = numpy.where(present, numpy.hypot(*(xy[:, :2] - centre).T), numpy.inf)
            nearest = numpy.minimum(nearest, gap)
    return nearest


def roles(codes, water_distance, xy, seed):
    names = numpy.array(LAND_COVER_CLASSES)[numpy.asarray(codes, dtype=int)]
    role = numpy.where(numpy.isin(names, OPEN_LAND), "open", names)
    riparian = numpy.isin(names, OPEN_LAND) & (numpy.asarray(water_distance, dtype=float) <= RIPARIAN_WIDTH)
    role = numpy.where(riparian, "riparian", role)
    grouped = (role == "open") & (group_nearness(xy, seed) <= GROUPS["radius"])
    return numpy.where(grouped, "group", role)


def forest_spacing(crown_spacing):
    low, high = STEMS_PER_HECTARE["forest"]
    return min(max(crown_spacing, (10_000.0 / high) ** 0.5), (10_000.0 / low) ** 0.5)


def chances(role, spacing):
    cell = spacing * spacing / 10_000.0
    table = {name: min(1.0, middle(STEMS_PER_HECTARE[name]) * cell) for name in ("shrub", "hedgerow", "open", "riparian")}
    table["forest"] = 1.0
    table["group"] = GROUPS["fill"]
    table["bare"] = 0.0
    return numpy.array([table.get(name, 0.0) for name in role.tolist()])


def scales(role, draw):
    low = numpy.array([SCALES.get("open" if name == "group" else name, (0.0, 0.0))[0] for name in role.tolist()])
    high = numpy.array([SCALES.get("open" if name == "group" else name, (0.0, 0.0))[1] for name in role.tolist()])
    return low + (high - low) * draw


def ground_site(scene, depsgraph, ground, camera, seed):
    site = Site(scene=scene, depsgraph=depsgraph, surfaces=tuple(bpy.data.objects[name] for name in ground))
    site.memo["seed"] = int(seed)
    if camera is not None:
        site.memo["centre"] = numpy.array(bpy.data.objects[camera].matrix_world.translation[:2])
    return site


def cover_at(site, xy):
    points = numpy.column_stack([numpy.asarray(xy, dtype=float)[:, :2], numpy.zeros(len(xy))])
    found = sample(points, ["land_cover", "water_distance"], site)
    return found["land_cover"].astype(int), found["water_distance"]


def dry(site, points):
    depth = sample(numpy.asarray(points, dtype=float), ["water_depth"], site)["water_depth"]
    return numpy.ones(len(points), dtype=bool) if depth is None else numpy.asarray(depth) <= 0.0


def forest_class(codes):
    return (numpy.asarray(codes, dtype=int) == LAND_COVER_CLASSES.index("forest")).astype(float)
