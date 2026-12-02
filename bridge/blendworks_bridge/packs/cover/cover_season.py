"""Ground cover through the year: each population's dry share, seed heads, lodging and litter from the world's phenology field."""

import math

import numpy

from ..materials.phenology_grass import GRASS_GROUPS, KIND_GROUPS
from ..materials.leaf_pigments import pigments_at, reflectance
from ..materials.phenology_trees import TREE_SPECIES
from .cover_kinds import BLADE_KINDS

BLOOM_SHAPE = 0.5
GROUP_CHOICES = tuple(GRASS_GROUPS) + ("leaf_litter", "none")
LITTER_GROUPS = {"leaf": "leaf_litter"}
DEAD_LENGTH = (1.0, 1.0)
LODGED_LEAN = 80.0
LODGED_CURVATURE = 0.9
DECIDUOUS = tuple(name for name, rule in TREE_SPECIES.items() if rule["habit"] == "deciduous")


def group_of(population):
    return population.get("phenology") or KIND_GROUPS.get(population["element"]) or LITTER_GROUPS.get(population["element"], "none")


def blended(own, target, share):
    return [round(low + (high - low) * share, 4) for low, high in zip(own, target)]


def blade_params(params, state, given=()):
    dead = state["standing_dead"]
    lodged = state["lodged"]
    shares = {"dry_tips": state["dry_tips"], "seed_heads": state["seed_heads"]}
    if params.get("species"):
        shares["ripe"] = state["ripe"]
    if "dead" in params:
        shares.update({"dead": dead, "shed": state["shed"]})
    changed = dict(params, **{key: value for key, value in shares.items() if key not in given})
    changed["dry_length"] = blended(params["dry_length"], DEAD_LENGTH, dead / max(changed["dry_tips"], dead, 1e-6))
    changed["lean"] = round(params["lean"] + (LODGED_LEAN - params["lean"]) * lodged, 4)
    changed["curvature"] = round(params["curvature"] + (LODGED_CURVATURE - params["curvature"]) * lodged, 4)
    return changed


def deciduous_of(species):
    return [name for name in species if name in DECIDUOUS] or list(DECIDUOUS)


def litter_share(field, species):
    deciduous = deciduous_of(species)
    reference = field.reference()
    now = numpy.mean([field.tree(name)["litter"] for name in deciduous])
    then = numpy.mean([reference.tree(name)["litter"] for name in deciduous])
    return float(now / then)


def litter_colour(field, species, brown):
    deciduous = deciduous_of(species)
    fresh = float(numpy.mean([field.tree(name)["fallen"] * (field.tree(name)["colour"] > 0.0) / field.tree(name)["litter"] for name in deciduous]))
    coloured = numpy.mean([reflectance(pigments_at(1.0, TREE_SPECIES[name]["anthocyanin"], TREE_SPECIES[name]["browning"])) for name in deciduous], axis=0)
    return [round(float(old + (new - old) * fresh), 4) for old, new in zip(brown[:3], coloured)], fresh


def bloom(day, window):
    first, last = window
    if day < first or day > last:
        return 0.0
    share = (day - first) / max(1.0, last - first)
    return float(math.sin(math.pi * share) ** BLOOM_SHAPE)


def seasonal(population, field, species=()):
    group = group_of(population)
    changed = dict(population)
    if population.get("flowering"):
        changed["density"] = population["density"] * bloom(field.day, population["flowering"])
        changed["season"] = {"bloom": round(bloom(field.day, population["flowering"]), 4)}
    if population["element"] in BLADE_KINDS and group != "none":
        state = field.grass(group)
        changed["params"] = blade_params(population["params"], state, population.get("given_params", ()))
        changed["season"] = {"group": group, **state, "drought": field.drought()}
    elif group == "leaf_litter":
        share = litter_share(field, species)
        colour, fresh = litter_colour(field, species, population["params"]["color"])
        changed["density"] = population["density"] * share
        changed["params"] = dict(population["params"], color=colour)
        changed["season"] = {"group": "leaf_litter", "litter": round(share, 4), "fresh": round(fresh, 4)}
    return changed


def straw_share(dryness, population):
    season = population.get("season")
    if season is None or "standing_dead" not in season:
        return dryness
    return numpy.clip(numpy.asarray(dryness) * (1.0 + season["standing_dead"]), 0.0, 1.0)


def ground_straw(dryness, dead):
    straw = numpy.minimum(numpy.asarray(dryness) * (1.0 + dead), 1.0)
    return straw + dead * (1.0 - straw)
