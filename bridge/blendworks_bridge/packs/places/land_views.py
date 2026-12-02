"""The landscape's cameras, stood by compose_camera: the wide view over the water, and the shore, forest-edge and meadow views."""

import math

import bpy
import numpy

from . import land_rules, land_stands
from .land_terrain import LAND, ground_at, object_points, points
from . import land_water
from .land_water import mouth

VIEW_CAMERAS = {"wide": "eye", "shore": "shore", "edge": "edge", "meadow": "meadow"}


def eye_band(site, view, rule):
    height = site.plan["camera"].get("eye_height")
    if view == "wide" and height is not None:
        return [max(0.2, height - 0.2), height + 0.2]
    return list(rule["eye_height"])


def framing(site, view):
    rule = land_rules.views(site.rule)[view]
    return rule, {"ground": [LAND], "eye_height": eye_band(site, view, rule), "lens": list(rule["lens"]), "distance": list(rule["distance"])}


def must_see(site, rule):
    features = [feature for feature in rule["must_see"] if feature != "water" or site.water is not None]
    return {"must_see": features} if features else {}


def water_radius(site):
    return math.sqrt(site.water["area"] / math.pi) if "area" in site.water else 0.0


def near_share(name, reach, columns, rows):
    camera = bpy.data.objects[name]
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    corners = [camera.matrix_world @ corner for corner in camera.data.view_frame(scene=scene)]
    eye = camera.matrix_world.translation
    hits = 0
    for u in numpy.linspace(0.05, 0.95, columns):
        for v in numpy.linspace(0.05, 0.95, rows):
            top = corners[0].lerp(corners[3], u)
            bottom = corners[1].lerp(corners[2], u)
            direction = (top.lerp(bottom, v) - eye).normalized()
            found, *_ = scene.ray_cast(depsgraph, eye, direction, distance=reach)
            hits += bool(found)
    return hits / (columns * rows)


def along_river(site, rule, frame):
    spots = site.water["along"]
    for spot in spots[:-1]:
        if site.call.attempt("compose_camera", name="eye", point=spot, radius=rule["margin"], **must_see(site, rule), **frame) is not None:
            return "eye"
    site.call("compose_camera", name="eye", point=spots[-1], radius=rule["margin"], **must_see(site, rule), **frame)
    return "eye"


def wide(site):
    rule, frame = framing(site, "wide")
    if site.water is None:
        heights = points()
        site.call("compose_camera", name="eye", point=[0.0, 0.0, ground_at(heights, 0.0, 0.0)], radius=rule["margin"], **must_see(site, rule), **frame)
        return "eye"
    if "along" in site.water:
        return along_river(site, rule, frame)
    centre = numpy.array(site.water["centre"])
    end = mouth(site)
    middle = centre if end is None else 0.5 * (end[:2] + centre)
    reach = rule["margin"] + (water_radius(site) if end is None else 0.5 * float(numpy.linalg.norm(end[:2] - centre)))
    site.call("compose_camera", name="eye", point=[float(middle[0]), float(middle[1]), site.water["level"]], radius=reach, **must_see(site, rule), **frame)
    return "eye"


def height_over_water(site, points_here, level):
    if "along" not in site.water:
        return points_here[:, 2] - level
    return -land_water.signed_depth(points_here)


def groups(near, crowded, shore_view):
    found = []
    for index in numpy.argsort(-crowded, kind="stable"):
        if crowded[index] < 0 or len(found) == shore_view["groups"]:
            break
        if all(numpy.hypot(*(near[index][:2] - other[:2])) > shore_view["group_gap"] for other in found):
            found.append(near[index])
    return found or [near[numpy.argmax(crowded)]]


def shore(site):
    if site.water is None:
        return None
    rule, frame = framing(site, "shore")
    level = site.water["level"]
    shore_view = land_rules.SHORE_VIEW
    if site.stones:
        rocks = object_points(site.stones)
        near = rocks[numpy.abs(height_over_water(site, rocks, level)) < shore_view["water_line"]]
        near = near[:: max(1, len(near) // shore_view["most_points"])]
        crowded = (numpy.hypot(near[:, None, 0] - near[None, :, 0], near[:, None, 1] - near[None, :, 1]) < shore_view["crowd_radius"]).sum(axis=1)
        crowded = numpy.where(numpy.abs(near[:, :2]).max(axis=1) < shore_view["inner"] * site.extent, crowded, -1)
        spots = groups(near, crowded, shore_view)
        anchors = {"anchors": list(site.stones)}
        radius = shore_view["group_spread"] * land_rules.stones_for(site.rule)["shore"]["cluster_radius"]
    else:
        spots = [numpy.array(site.water["centre"] + [level])]
        anchors = {}
        radius = rule["radius"]
    for index, spot in enumerate(spots):
        point = [float(spot[0]), float(spot[1]), (float(spot[2]) if "along" in site.water else level) + rule["lift"]]
        stand = site.call if index == len(spots) - 1 else site.call.attempt
        if stand("compose_camera", name="shore", point=point, radius=radius, **must_see(site, rule), cover=site.cover_wish(), active=False, **anchors, **frame) is not None:
            return "shore"
    return None


def edge(site):
    rim = land_stands.rim_middle(site)
    if rim is None:
        return None
    rule, frame = framing(site, "edge")
    base = ground_at(points(), *rim)
    site.call("compose_camera", name="edge", point=[float(rim[0]), float(rim[1]), base + rule["lift"]], radius=rule["radius"], cover=site.cover_wish(),
              active=False, **frame)
    return "edge"


def meadow(site):
    rule, frame = framing(site, "meadow")
    if site.water is not None:
        point = [float(site.water["centre"][0]), float(site.water["centre"][1]), site.water["level"]]
    else:
        point = [0.0, 0.0, ground_at(points(), 0.0, 0.0)]
    site.call("compose_camera", name="meadow", point=point, radius=rule["radius"], **must_see(site, rule), cover=site.cover_wish(), active=False, **frame)
    return "meadow"


DETAIL = {"shore": shore, "edge": edge, "meadow": meadow}


def eye_location():
    return numpy.array(bpy.data.objects["eye"].location)


def reframe(site):
    rule = land_rules.CLEAR_VIEW
    shut = near_share("eye", rule["reach"], rule["columns"], rule["rows"])
    if shut <= rule["most_shut"]:
        return None
    wide(site)
    return {"shut": round(shut, 4), "stood_again": True}
