"""The weather the clouds stand for: the storm value of the continuum closest to the stored cloud layers, and the wind it blows at the ground."""

import math

from ...core import world as world_state
from . import cloud_forms, weather_continuum


WIND_BY_STORM = ((0.0, 2.0), (0.18, 3.5), (0.32, 5.0), (0.46, 6.5), (0.6, 7.5), (0.72, 8.5), (0.86, 11.0), (1.0, 14.0))


def piecewise(points, value):
    if value <= points[0][0]:
        return points[0][1]
    for (left, low), (right, high) in zip(points, points[1:]):
        if value <= right:
            return low + (value - left) / (right - left) * (high - low)
    return points[-1][1]


def storm_of(layers):
    """The storm value of the continuum whose cloud layers are closest to the stored ones (weather keeps no other trace)."""
    stored = {layer["genus"]: layer["coverage"] for layer in layers}
    best, chosen = math.inf, 0.0
    for step in range(201):
        storm = step / 200.0
        expected = {layer["genus"]: layer.get("coverage", 1.0) for layer in weather_continuum.state(storm, 0)["layers"]}
        error = sum((stored.get(genus, 0.0) - expected.get(genus, 0.0)) ** 2 for genus in dict.fromkeys([*stored, *expected]))
        if error < best - 1e-12:
            best, chosen = error, storm
    return chosen, best


def weather(scene):
    clouds = cloud_forms.stored(scene)
    if clouds is None or not clouds.get("layers"):
        return None
    layers = clouds["layers"]
    lowest = min(layers, key=lambda layer: layer["base"])
    storm, error = storm_of(layers)
    source = f"weather: storm {round(storm, 3)} (layer match error {round(error, 6)}), drift of the {lowest['genus']} layer"
    return world_state.Weather(storm, piecewise(WIND_BY_STORM, storm), lowest["wind_direction"], source)
