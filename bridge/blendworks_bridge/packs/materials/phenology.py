"""The phenology field: from the world's date, latitude and climate, the state of every plant group on that date."""

import functools
import json

from ...core import world as world_state
from .phenology_climate import CLIMATE_NORMALS, Climate, day_of_year
from .phenology_grass import GRASS_GROUPS, GrassYear
from .phenology_trees import TREE_SPECIES, TreeYear

DEFAULT = {"date": "2026-07-10", "latitude": 52.0, "climate": "temperate"}
DEFAULT_RULE = "without a date in the world the plants keep the middle of a temperate summer, the date the composer gives summer"
CLIMATES = tuple(CLIMATE_NORMALS)
SOUTHERN_SUMMER = "01-20"
SPECIES_KEY = "blendworks_species"


class Field:
    def __init__(self, section):
        found = dict(DEFAULT, **(section or {}))
        self.section = found
        self.given = section is not None
        self.date = found["date"]
        self.day = day_of_year(found["date"])
        self.climate = Climate(found["climate"], float(found["latitude"]), found.get("temperatures"))

    @functools.lru_cache(maxsize=None)
    def grass_year(self, group):
        return GrassYear(self.climate, group)

    @functools.lru_cache(maxsize=None)
    def tree_year(self, species):
        return TreeYear(self.climate, species)

    def grass(self, group):
        return self.grass_year(group).state(self.day)

    def tree(self, species):
        return self.tree_year(species).state(self.day)

    def reference(self):
        middle = DEFAULT["date"][5:] if self.climate.latitude >= 0.0 else SOUTHERN_SUMMER
        return field({**self.section, "date": f"{self.date[:4]}-{middle}"})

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
