"""Terrain contributions to the core: the height and sediment fields of the ground contract."""

from ...core import ground
from ..modelling.ground_surface import Ground
from .sediment import Flow


def flow(site):
    if "flow" not in site.memo:
        site.memo["flow"] = Flow(site.scene)
    return site.memo["flow"]


def surface(site):
    if site.surface is not None:
        return site.surface
    if "ground" not in site.memo:
        site.memo["ground"] = Ground(site.surfaces, site.depsgraph)
    return site.memo["ground"]


def height(points, site, values):
    return surface(site).heights(points)


def sediment_grain(points, site, values):
    return flow(site).grain(points, -values["water_depth"])


def current(points, site, values):
    return flow(site).local_speed(points, -values["water_depth"])


ground.provide("height", "terrain", height)
ground.provide("sediment_grain", "terrain", sediment_grain, needs=("water_depth",))
ground.provide("current", "terrain", current, needs=("water_depth",))
