import numpy

from ...core import world as world_state
from ..materials import phenology_water
from ..materials.phenology import of_scene


def metres_above_water(water_height, span):
    low, high = span
    return low + numpy.asarray(water_height, dtype=float) * (high - low)


def scene_rain(scene):
    state = world_state.read(None if scene is None else scene.world)
    air = state.air if state.sky is not None else None
    return float((air or {}).get("rain", 0.0) or 0.0)


WATER_INPUTS = ("soil", "water_height", "moisture", "shade")


def site_drought(scene, values, span):
    field = of_scene(scene)
    soil, height, moisture, shade = (numpy.asarray(values[name], dtype=float) for name in WATER_INPUTS)
    found = phenology_water.stress(field.climate, field.day, soil, metres_above_water(height, span), scene_rain(scene), moisture, shade)
    return numpy.asarray(found, dtype=float)
