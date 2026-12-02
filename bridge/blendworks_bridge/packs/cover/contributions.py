"""Ground cover contributions to the core: the cover a ground_cover call would grow, as occluders a camera predicts."""

import numpy

from ...core import ground, hooks
from ..terrain import contributions as terrain_contributions, relief_fields
from . import land_cover as land_cover_rules
from .cover_occlusion import occluders
from .cover_weather import refresh_water

hooks.OCCLUDERS.add(10, occluders)
hooks.AFTER_COMMAND.add(50, refresh_water)


def ranking(site, ring):
    key = ("land_rank", ring)
    if key not in site.memo:
        relief = terrain_contributions.ring_relief(site, ring)
        suitability = land_cover_rules.farm_suitability(relief.grid_fields())
        site.memo[key] = (relief, land_cover_rules.standing(suitability, relief_fields.blurred, relief.cell))
    return site.memo[key]


def land_cover(points, site, values):
    points = numpy.asarray(points, dtype=float)
    rings = relief_fields.ring_of(points[:, :2] - terrain_contributions.centre_of(site))
    codes = numpy.zeros(len(points), dtype=numpy.int32)
    for ring in numpy.unique(rings).tolist():
        chosen = rings == ring
        subset = {name: numpy.asarray(value)[chosen] for name, value in values.items()}
        relief, rank = ranking(site, ring)
        codes[chosen] = land_cover_rules.classify(subset, points[chosen], relief.sample(rank, points[chosen]), site.memo.get("seed", 0))
    return codes


ground.provide("land_cover", "cover", land_cover, needs=("slope", "aspect", "wetness", "soil_depth", "water_distance"))
