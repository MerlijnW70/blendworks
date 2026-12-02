"""The landscape's water: a standing body in the lowest ground near the middle, and a river from the source that drains into it most calmly."""

import bpy
import numpy

from . import land_rules
from .land_terrain import LAND, object_points, points
from ...core import world as world_state


def hollows(heights, reach, count):
    side = int(round(len(heights) ** 0.5))
    if side * side != len(heights):
        return heights[:0]
    grid = numpy.pad(heights[:, 2].reshape(side, side), 1, constant_values=numpy.inf)
    centre = grid[1:-1, 1:-1]
    lowest = numpy.ones_like(centre, dtype=bool)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if dx or dy:
                lowest &= centre <= grid[1 + dx:grid.shape[0] - 1 + dx, 1 + dy:grid.shape[1] - 1 + dy]
    found = heights[lowest.ravel() & (numpy.abs(heights[:, 0]) < reach) & (numpy.abs(heights[:, 1]) < reach)]
    return found[numpy.argsort(found[:, 2])][:count]


def candidates(site, rule, heights):
    reach = site.extent * rule["inner"]
    inner = heights[(numpy.abs(heights[:, 0]) < reach) & (numpy.abs(heights[:, 1]) < reach)]
    return [inner[numpy.argmin(inner[:, 2])]] + list(hollows(heights, reach, rule["hollows"]))


def standing(site, item):
    kind = item["args"]["kind"]
    rule = land_rules.WATER[kind]
    heights = points()
    report = None
    for spot in candidates(site, rule, heights):
        report = site.call.attempt("liquid_body", kind=kind, name=kind, ground=[LAND], point=[float(spot[0]), float(spot[1]), 0.0], **rule["args"],
                                   seed=site.seed("water"))
        if report is not None and report["area"] >= rule["least_area"]:
            break
        if report is not None:
            site.call("delete", names=[kind])
        report = None
    if report is None:
        return None
    near = heights[numpy.abs(heights[:, 2] - report["level"]) < land_rules.WATER_LINE_BAND]
    report["centre"] = [float(numpy.median(near[:, 0])), float(numpy.median(near[:, 1]))]
    report["name"] = kind
    site.water = report
    return report


def sources(site, rule, heights):
    reach = site.extent * rule["reach"]
    if site.water is not None:
        floor = site.water["level"] + rule["rise"]
        centre = numpy.array(site.water["centre"])
    else:
        floor = float(numpy.percentile(heights[:, 2], land_rules.SOURCE_PERCENTILE))
        centre = numpy.zeros(2)
    ring = heights[(heights[:, 2] > floor) & (numpy.abs(heights[:, 0]) < reach) & (numpy.abs(heights[:, 1]) < reach)]
    distance = numpy.hypot(ring[:, 0] - centre[0], ring[:, 1] - centre[1])
    ring, distance = ring[distance > rule["least_reach"]], distance[distance > rule["least_reach"]]
    return ring[numpy.argsort(-distance)][: rule["sources"]: rule["stride"]]


def accepted(site, rule, trial):
    if trial["length"] <= rule["least_length"]:
        return False
    return site.water is None or trial["joins"] == "water"


def river(site, item):
    rule = land_rules.river(site.place)
    heights = points()
    found = []
    for source in sources(site, rule, heights):
        point = [float(source[0]), float(source[1]), 0.0]
        trial = site.call.attempt("liquid_body", kind="river", name="river", ground=[LAND], point=point, width=rule["width"], depth=rule["depth"],
                                  carve=False, wet_shore=False)
        if trial is None:
            continue
        site.call("delete", names=["river"])
        if accepted(site, rule, trial):
            found.append((trial["mean_speed"], point))
            if len(found) == rule["trials"]:
                break
    if not found:
        return None
    _, point = min(found)
    report = site.call("liquid_body", kind="river", name="river", ground=[LAND], point=point, width=rule["width"], depth=rule["depth"],
                       seed=site.seed("river"))
    report["name"] = "river"
    site.river = report
    if site.water is None:
        path = numpy.asarray(report["path"], dtype=float)
        spots = path[numpy.argsort(numpy.hypot(path[:, 0], path[:, 1]))][:: rule["view_stride"]][: rule["view_spots"]]
        site.water = {"level": float(spots[0][2]), "centre": [float(spots[0][0]), float(spots[0][1])], "name": "river",
                      "along": [[float(value) for value in spot] for spot in spots]}
    return report


def mouth(site):
    if site.river is not None and site.water.get("name") != "river":
        return numpy.array(site.river["path"][-1])
    return None


def bodies(site):
    found = [site.water["name"]] if site.water is not None and site.water["name"] != "river" else []
    return found + (["river"] if site.river is not None else [])


def signed_depth(points_here):
    water = world_state.liquids().water(world_state.liquid_bodies(bpy.context.scene))
    return water.signed_depth(points_here, land_rules.WATER_REACH)


def water_line(names):
    above = -signed_depth(object_points(names))
    return {"highest_above_water": round(float(above.max()), 4), "deepest_under_water": round(float(-above.min()), 4)}
