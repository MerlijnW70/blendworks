"""The standing populations a ground_cover call would grow, as occluders: per population its height range, whether its blades
taper, the width a plant shows, the plants per square metre at each vertex of the target before the liquid band, its lean
and its liquid mode, so a camera can predict how the cover dims its view before it is grown."""

import math

import numpy

from . import cover_masks, cover_populations, cover_structure, meadow_fields, meadow_rules
from ...core import mesh_points


def standing(population):
    params = population["params"]
    if "height" not in params:
        return None
    if "blades" in params:
        return params["blades"] * params["width"], True
    if "stem_width" in params:
        return params["stem_width"] + params.get("leaves", 0) * params.get("leaf_width", 0.0), False
    return None


def occluders(target, spec, depsgraph, scene):
    resolved = {"density_scale": 1.0, "seed": 0, **spec}
    populations, _ = cover_populations.resolved_populations(resolved)
    points = mesh_points.vertex_points(target, depsgraph)
    fields = None
    if any(meadow_rules.uses_fields(population) for population in populations):
        values, _, _ = meadow_fields.fields_for(target, scene, depsgraph, cover_structure.settings_of(resolved))
        fields = {name: numpy.asarray(values[name], dtype=float) for name in meadow_fields.FIELDS}
    found = []
    for population in populations:
        shape = standing(population)
        if shape is None:
            continue
        width, tapered = shape
        params = population["params"]
        density = numpy.full(len(points), float(population["density"]))
        if fields is not None and meadow_rules.uses_fields(population):
            density *= numpy.clip(meadow_rules.effect(population, fields, "density"), 0.0, 1.0)
        if "noise" in population:
            density *= cover_masks.noise_mask(points, population["noise"])
        angle = math.radians(min(float(params.get("lean", 0.0)), 90.0))
        low, high = float(params["height"][0]) * math.cos(angle), float(params["height"][1]) * math.cos(angle)
        found.append({"heights": (low, max(high, 1e-3)), "tapered": tapered, "width": width, "density": density,
                      "lean": float(params["height"][1]) * math.sin(angle), "liquid": population["liquid"], "shore": population["shore"]})
    return points, found
