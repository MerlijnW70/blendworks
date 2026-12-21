"""The phenology field: from the world's date, latitude and climate, the state of every plant group on that date."""

import functools
import json

import numpy

from ...core import world as world_state
from . import phenology_water
from .phenology_climate import CLIMATE_NORMALS, Climate, day_of_year
from .phenology_grass import GRASS_GROUPS, GrassYear
from .phenology_trees import TREE_SPECIES, TreeYear

DEFAULT = {"date": "2026-07-10", "latitude": 52.0, "climate": "temperate"}
DEFAULT_RULE = "without a date in the world the plants keep the middle of a temperate summer, the date the composer gives summer"
CLIMATES = tuple(CLIMATE_NORMALS)
SOUTHERN_SUMMER = "01-20"
SPECIES_KEY = "blendworks_species"


REFERENCE_SITE = {"soil": 0.5, "above_water": 10.0, "source": "the site the season report quotes: a mid-deep soil away from any water table"}


class Field:
    def __init__(self, section):
        found = dict(DEFAULT, **(section or {}))
        self.section = found
        self.given = section is not None
        self.date = found["date"]
        self.day = day_of_year(found["date"])
        self.climate = Climate(found["climate"], float(found["latitude"]), found.get("temperatures"))
        self._grass_years = {}
        self._tree_years = {}

    def grass_year(self, group):
        if group not in self._grass_years:
            self._grass_years[group] = GrassYear(self.climate, group)
        return self._grass_years[group]

    def tree_year(self, species):
        if species not in self._tree_years:
            self._tree_years[species] = TreeYear(self.climate, species)
        return self._tree_years[species]

    def grass(self, group):
        return self.grass_year(group).state(self.day)

    def tree(self, species):
        return self.tree_year(species).state(self.day)

    def reference(self):
        middle = DEFAULT["date"][5:] if self.climate.latitude >= 0.0 else SOUTHERN_SUMMER
        return field({**self.section, "date": f"{self.date[:4]}-{middle}"})

    def drought(self, soil=REFERENCE_SITE["soil"], metres_above_water=REFERENCE_SITE["above_water"], rain_rate=0.0):
        found = numpy.asarray(phenology_water.stress(self.climate, self.day, soil, metres_above_water, rain_rate))
        return round(float(found), 4) if found.ndim == 0 else found

    def summary(self):
        report = {"date": self.date, "latitude": self.climate.latitude, "climate": self.climate.name, "day_of_year": self.day, "given": self.given,
                  "grass": {group: {**self.grass(group), "dates": self.grass_year(group).dates()} for group in GRASS_GROUPS},
                  "trees": {name: {**self.tree(name), "dates": self.tree_year(name).dates()} for name in TREE_SPECIES}}
        if not self.given:
            report["rule"] = DEFAULT_RULE
        return report


@functools.lru_cache(maxsize=32)
def cached_field(key):
    return Field(json.loads(key))


def field(section):
    return cached_field(json.dumps(section, sort_keys=True))


def scene_species():
    import bpy
    return sorted({obj[SPECIES_KEY] for obj in bpy.data.objects if isinstance(obj.get(SPECIES_KEY), str)})


def of_scene(scene):
    return field(world_state.read(None if scene is None else scene.world).phenology)
