import json
import math

import bpy
import numpy
from mathutils import Vector

from . import camera_frame, camera_rules
from ...core import world as world_state

HORIZONS = {"lower_third": (-camera_rules.THIRD,), "upper_third": (camera_rules.THIRD,), "middle": (0.0,), "above": (camera_rules.ABOVE,),
            "third": (-camera_rules.THIRD, camera_rules.THIRD), "free": (None,)}
FOCAL_MARKS = (14.0, 16.0, 18.0, 20.0, 24.0, 28.0, 35.0, 50.0, 70.0, 85.0, 105.0, 135.0, 200.0, 300.0, 400.0, 600.0)
SUBJECT_SAMPLES = 48


class Request:
    def __init__(self, args, aspect, sensor=camera_frame.SENSOR):
        self.eye_range = tuple(args["eye_height"])
        self.lenses = [mark for mark in FOCAL_MARKS if args["lens"][0] <= mark <= args["lens"][1]] or [float(args["lens"][0])]
        self.lenses.sort(reverse=True)
        self.relation = args["sun"]
        self.horizons = HORIZONS[args["horizon"]]
        self.must_see = list(args.get("must_see", []))
        self.anchors = set(args.get("anchors", []))
        self.aspect = aspect
        self.sensor = sensor
        self.distance = args.get("distance")


def subject_points(names, point, radius, depsgraph, boxes=None):
    if names:
        corners, samples = [], []
        for name in names:
            obj = bpy.data.objects[name]
            if boxes and name in boxes:
                parts = boxes[name].reshape(-1, 3)
                low, high = parts.min(axis=0), parts.max(axis=0)
                corners.extend([[(low, high)[i][0], (low, high)[j][1], (low, high)[k][2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)])
                centres = boxes[name].mean(axis=1)
                samples.extend(centres[:: max(1, len(centres) // SUBJECT_SAMPLES)].tolist())
                continue
            corners.extend(list(obj.matrix_world @ Vector(corner)) for corner in obj.bound_box)
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh() if obj.type in ("MESH", "CURVE", "FONT") else None
            if mesh is not None and len(mesh.vertices):
                local = numpy.zeros(len(mesh.vertices) * 3)
                mesh.vertices.foreach_get("co", local)
                centres = numpy.zeros(len(mesh.polygons) * 3)
                mesh.polygons.foreach_get("center", centres)
                matrix = numpy.array(obj.matrix_world)
                points = numpy.vstack([local.reshape(-1, 3), centres.reshape(-1, 3)]) @ matrix[:3, :3].T + matrix[:3, 3]
                samples.extend(points[:: max(1, len(points) // SUBJECT_SAMPLES)].tolist())
            if mesh is not None:
                evaluated.to_mesh_clear()
        corners = numpy.array(corners)
        samples = numpy.array(samples) if samples else corners
    else:
        centre = numpy.asarray(point, dtype=float)
        offsets = numpy.array([[i, j, k] for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)], dtype=float) * radius / math.sqrt(3.0)
        corners = centre + offsets
        samples = numpy.vstack([centre[None, :], centre + offsets * 0.5])
    middle = 0.5 * (corners.min(axis=0) + corners.max(axis=0))
    return corners, samples, middle


def scene_footprints(scene):
    boxes = []
    for obj in scene.objects:
        if obj.type == "MESH" and not obj.hide_viewport:
            corners = numpy.array([list(obj.matrix_world @ Vector(corner)) for corner in obj.bound_box])
            boxes.append(corners)
    if not boxes:
        return numpy.zeros((0, 2, 2)), numpy.zeros(3), numpy.zeros(3)
    corners = numpy.concatenate(boxes)
    return numpy.array([[box[:, :2].min(axis=0), box[:, :2].max(axis=0)] for box in boxes]), corners.min(axis=0), corners.max(axis=0)


def toward_sun(scene):
    suns = [obj for obj in scene.objects if obj.type == "LIGHT" and obj.data.type == "SUN" and not obj.hide_render]
    if not suns:
        return None
    return numpy.array(suns[0].matrix_world.to_3x3().col[2])


def water_lines(scene):
    corners, faces = world_state.liquids().surfaces(world_state.liquid_bodies(scene))
    if not len(faces):
        return numpy.zeros((0, 2, 3))
    edges = numpy.sort(numpy.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    unique, counts = numpy.unique(edges, axis=0, return_counts=True)
    outline = unique[counts == 1]
    outline = outline[:: max(1, len(outline) // 1500)]
    return corners[outline]


def path_lines(ground):
    pieces = []
    for name in ground:
        for line in json.loads(bpy.data.objects[name].data.get("meadow_paths", "[]")):
            points = numpy.asarray(line, dtype=float)
            if len(points) >= 2:
                pieces.append(numpy.stack([points[:-1], points[1:]], axis=1))
    return numpy.concatenate(pieces) if pieces else numpy.zeros((0, 2, 3))
