"""Where the distant forest's trees stand: the land cover and rules per land vertex, the trees on a grid in view, and switch distances by screen size."""

import math

import numpy

from . import forest_place, land_trees
from .forest_canopy import LIFT_ATTRIBUTE
from .limits_forest import CANOPY_PIXELS, CARD_PIXELS
from ...core.errors import bad_args
from ...core.ground import GROUND_MATERIAL

EMBED = 0.15


def screen_switches(scene, camera, spheres, args):
    data = camera.data
    render = scene.render
    width = render.resolution_x * render.resolution_percentage / 100.0
    focal = data.lens / data.sensor_width * width
    height = float(numpy.mean([tall for _, _, tall in spheres]))
    near = args.get("near", height * focal / CARD_PIXELS.plain())
    far = args.get("far", height * focal / CANOPY_PIXELS.plain())
    if near >= far:
        raise bad_args("near must be below far")
    return {"near": near, "far": far}


def forest_share(land, points, faces, args, site):
    mesh = land.data
    normals = numpy.empty(len(mesh.vertices) * 3, dtype=numpy.float32)
    mesh.vertex_normals.foreach_get("vector", normals)
    water = numpy.zeros(len(mesh.vertices), dtype=numpy.float32)
    if mesh.attributes.get(GROUND_MATERIAL.water_attribute) is not None:
        mesh.attributes[GROUND_MATERIAL.water_attribute].data.foreach_get("value", water)
    lift = numpy.zeros(len(mesh.vertices), dtype=numpy.float32)
    if mesh.attributes.get(LIFT_ATTRIBUTE) is not None:
        mesh.attributes[LIFT_ATTRIBUTE].data.foreach_get("value", lift)
    ground = points.copy()
    ground[:, 2] -= lift
    allowed = forest_place.rules(ground, normals.reshape(-1, 3).astype(numpy.float64), water.astype(numpy.float64), args)
    share = allowed * land_trees.forest_class(land_trees.cover_at(site, ground)[0])
    dry = forest_place.vertex_areas(points[:, :2], faces) * (water < 0.5)
    return allowed, share, float((share * dry).sum() / max(float(dry.sum()), 1e-9))


def ground_allowed(obj, args):
    points, _ = forest_place.mesh_points(obj)
    normals = numpy.empty(len(obj.data.vertices) * 3, dtype=numpy.float32)
    obj.data.vertex_normals.foreach_get("vector", normals)
    normals = normals.reshape(-1, 3).astype(numpy.float64) @ numpy.array(obj.matrix_world.to_3x3()).T
    normals /= numpy.maximum(numpy.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    return forest_place.rules(points, normals, numpy.zeros(len(points)), args)


CANDIDATE_CHUNK = 20_000


def standing_trees(xy, cells, tree, faces, allowed, top, spacing, site, args):
    heights, free = forest_place.ground_hits(tree, faces, allowed, xy, top)
    codes, water = land_trees.cover_at(site, xy)
    role = land_trees.roles(codes, water, xy, args["seed"])
    chance = forest_place.cell_random(cells, args["seed"], 3)
    keep = ~numpy.isnan(heights) & (chance < free * land_trees.chances(role, spacing))
    xy, cells, heights, role = xy[keep], cells[keep], heights[keep], role[keep]
    above = land_trees.dry(site, numpy.column_stack([xy, heights]))
    return xy[above], cells[above], heights[above], role[above]


def budget_reach(found, eye, args):
    base = numpy.concatenate([numpy.column_stack([entry[0], entry[2] - EMBED]) for entry in found])
    distance = numpy.sort(numpy.linalg.norm(base - eye, axis=1))
    return float(distance[args["budget"] - 1])


def place_trees(ctx, args, camera, tree, faces, allowed, spacing, spheres, points, site):
    eye = numpy.array(camera.matrix_world.translation)
    forward = -numpy.array(camera.matrix_world.to_3x3().col[2])[:2]
    forward = forward / numpy.linalg.norm(forward) if numpy.linalg.norm(forward) > 1e-6 else None
    data = camera.data
    half = math.atan(max(data.sensor_width, data.sensor_height) / (2.0 * data.lens)) if data.type == "PERSP" else math.pi
    reach = args["far"] * (1.0 + args["band"])
    xy, cells = forest_place.candidates(eye, forward, half, reach, spacing, args["seed"], args["view_only"])
    order = numpy.argsort(numpy.hypot(*(xy - eye[:2]).T), kind="stable")
    xy, cells = xy[order], cells[order]
    top = float(points[:, 2].max()) + 1000.0
    found, kept = [], 0
    for start in range(0, len(xy), CANDIDATE_CHUNK):
        part = slice(start, start + CANDIDATE_CHUNK)
        if kept >= args["budget"] and float(numpy.hypot(*(xy[start] - eye[:2]))) > budget_reach(found, eye, args):
            break
        found.append(standing_trees(xy[part], cells[part], tree, faces, allowed, top, spacing, site, args))
        kept += len(found[-1][0])
    if not found:
        found.append((numpy.zeros((0, 2)), numpy.zeros((0, 2)), numpy.zeros(0), numpy.zeros(0, dtype=str)))
    xy, cells, heights, role = (numpy.concatenate([entry[index] for entry in found]) for index in range(4))
    base = numpy.column_stack([xy, heights - EMBED])
    distance = numpy.linalg.norm(base - eye, axis=1)
    keys = numpy.column_stack([forest_place.cell_random(cells, args["seed"], 4), forest_place.cell_random(cells, args["seed"], 5)])
    far = args["far"]
    order = numpy.sort(distance)
    if len(order) > args["budget"]:
        far = min(far, float(order[args["budget"] - 1]) / (1.0 + args["band"]))
    kind = forest_place.classes(distance, keys, args["near"], far, args["band"])
    if (kind < 2).sum() > args["budget"]:
        kind[numpy.argsort(distance)[args["budget"]:]] = 2
    count = len(spheres)
    variant = numpy.minimum((forest_place.cell_random(cells, args["seed"], 6) * count).astype(int), count - 1)
    scale = land_trees.scales(role, forest_place.cell_random(cells, args["seed"], 7))
    turn = 2.0 * math.pi * forest_place.cell_random(cells, args["seed"], 8)
    roles = {name: int((role == name).sum()) for name in sorted(set(role.tolist()))}
    return {"base": base, "kind": kind, "variant": variant, "scale": scale, "turn": turn, "key": keys[:, 0], "far": far, "roles": roles}
