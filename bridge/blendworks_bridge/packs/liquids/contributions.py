"""Liquids contributions to the core: the water depth field of the ground contract."""

from ...core import ground
from .liquid_world import Water, liquid_objects, target_depth


def water_depth(points, site, values):
    if points is None:
        return target_depth(site.target, site.depsgraph, site.reach)
    liquids = liquid_objects(site.scene)
    return Water(liquids).signed_depth(points, site.reach) if liquids else None


ground.provide("water_depth", "liquids", water_depth)
