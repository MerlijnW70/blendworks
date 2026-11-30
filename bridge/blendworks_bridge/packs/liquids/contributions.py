"""Liquids contributions to the core: the water depth field of the ground contract, the scene's liquid bodies, their water and wet shores for the world, and the render settings refractive liquids need."""

from ...core import ground, hooks, world as world_state
from . import liquid_render, liquid_world
from .liquid_world import Water, liquid_objects, target_depth


def water_depth(points, site, values):
    if points is None:
        return target_depth(site.target, site.depsgraph, site.reach)
    liquids = liquid_objects(site.scene)
    return Water(liquids).signed_depth(points, site.reach) if liquids else None


def water_distance(points, site, values):
    if "water_reach" not in site.memo:
        site.memo["water_reach"] = liquid_world.Shoreline(liquid_objects(site.scene))
    return site.memo["water_reach"].distance(points)


class Liquids:
    def bodies(self, scene):
        return liquid_world.liquid_objects(scene)

    def water(self, objects):
        return liquid_world.Water(objects)

    def surfaces(self, objects):
        return liquid_world.top_triangles(objects)

    def depth_at(self, obj, depsgraph, reach):
        return liquid_world.target_depth(obj, depsgraph, reach)

    def wet_shores(self, ctx, width, names=None, body=None):
        return liquid_world.wet_shores(ctx, width, names, body)


ground.provide("water_depth", "liquids", water_depth)
ground.provide("water_distance", "liquids", water_distance)
world_state.register("liquids", Liquids())
hooks.LIQUID_RENDERING.add(10, liquid_render.configure)
