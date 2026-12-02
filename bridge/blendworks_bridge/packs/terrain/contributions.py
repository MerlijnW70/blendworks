"""Terrain contributions: the height and sediment fields of the ground contract, and ground relief for final renders."""

import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ...core import ground
from ..modelling.ground_surface import Ground
from ..render.render_details import RENDER_DETAILS
from . import ground_relief, relief_fields
from .relief_fields import Relief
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


def centre_of(site):
    if "centre" not in site.memo:
        camera = getattr(site.scene, "camera", None) if site.scene is not None else None
        site.memo["centre"] = numpy.array(camera.matrix_world.translation[:2]) if camera is not None else numpy.zeros(2)
    return site.memo["centre"]


def bare_surface(site):
    if "bare" not in site.memo:
        found = Ground(site.surfaces, site.depsgraph) if site.surface is None else site.surface
        lifts = [lift_of(obj) for obj in site.surfaces]
        if site.surface is None and any(lift is not None for lift in lifts):
            counts = [len(obj.evaluated_get(site.depsgraph).data.vertices) for obj in site.surfaces]
            lowered = numpy.concatenate([lift if lift is not None and len(lift) == count else numpy.zeros(count) for lift, count in zip(lifts, counts)])
            found.points = found.points - numpy.column_stack([numpy.zeros((len(lowered), 2)), lowered])
            found.tree = BVHTree.FromPolygons([Vector(point) for point in found.points], found.faces)
        site.memo["bare"] = found
    return site.memo["bare"]


def lift_of(obj):
    attribute = obj.data.attributes.get(ground.GROUND_MATERIAL.lift_attribute)
    if attribute is None:
        return None
    values = numpy.zeros(len(attribute.data), dtype=numpy.float32)
    attribute.data.foreach_get("value", values)
    return values.astype(float)


def ring_relief(site, ring):
    key = ("relief", ring)
    if key not in site.memo:
        half = relief_fields.ring_half_size(ring)
        centre = centre_of(site)
        site.memo[key] = Relief(centre - half, centre + half, bare_surface(site).heights, margin_cells=0)
    return site.memo[key]


def measured(points, site, measure):
    points = numpy.asarray(points, dtype=float)
    rings = relief_fields.ring_of(points[:, :2] - centre_of(site))
    values = numpy.zeros(len(points))
    for ring in numpy.unique(rings).tolist():
        chosen = rings == ring
        values[chosen] = getattr(ring_relief(site, ring), measure)(points[chosen])
    return values


def slope(points, site, values):
    return measured(points, site, "slope")


def aspect(points, site, values):
    return measured(points, site, "aspect_at")


def wetness(points, site, values):
    return measured(points, site, "wetness")


def soil_depth(points, site, values):
    return measured(points, site, "soil_depth")


def height(points, site, values):
    return surface(site).heights(points)


def sediment_grain(points, site, values):
    return flow(site).grain(points, -values["water_depth"])


def current(points, site, values):
    return flow(site).local_speed(points, -values["water_depth"])


ground.provide("height", "terrain", height)
ground.provide("sediment_grain", "terrain", sediment_grain, needs=("water_depth",))
ground.provide("current", "terrain", current, needs=("water_depth",))
ground.provide("slope", "terrain", slope)
ground.provide("aspect", "terrain", aspect)
ground.provide("wetness", "terrain", wetness)
ground.provide("soil_depth", "terrain", soil_depth)


def ground_detail(scene, view_layer, camera, active):
    return ground_relief.RenderDetail(scene, camera, active)


RENDER_DETAILS.add(20, ground_detail)
