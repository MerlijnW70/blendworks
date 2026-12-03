import math

import numpy
from mathutils import Matrix, Vector

from . import part_hooks as hooks
from .refusals import ARGUMENT, GEOMETRY, refusal

WORDS = {"left": (0, -1), "right": (0, 1), "front": (1, -1), "back": (1, 1), "bottom": (2, -1), "top": (2, 1), "underside": (2, -1)}
CENTRE_WORDS = ("center", "centre")
AXIS_ANCHORS = ("start", "end", "axis")


def box_signs(name):
    if name in CENTRE_WORDS:
        return (0, 0, 0)
    signs = [0, 0, 0]
    for word in name.split("-"):
        if word not in WORDS:
            raise refusal(ARGUMENT, f"unknown anchor word {word} in {name}", at="anchor", got=name, required=f"words from {', '.join(sorted(WORDS))} joined by -, center, start, end or axis",
                          hint="name a face (top, underside, left, right, front, back), an edge or corner (bottom-left-front), center, or an axis end (start, end)")
        axis, sign = WORDS[word]
        if signs[axis]:
            raise refusal(ARGUMENT, f"anchor {name} names one axis twice", at="anchor", got=name, required="at most one word per axis", hint="use one of top or bottom, left or right, front or back")
        signs[axis] = sign
    return tuple(signs)


def world_points(obj):
    if obj.type == "MESH" and len(obj.data.vertices):
        local = numpy.empty(len(obj.data.vertices) * 3)
        obj.data.vertices.foreach_get("co", local)
        local = local.reshape(-1, 3)
    else:
        local = numpy.array([tuple(corner) for corner in obj.bound_box], dtype=float)
    matrix = numpy.array(obj.matrix_world)
    return local @ matrix[:3, :3].T + matrix[:3, 3]


def world_box(obj):
    points = world_points(obj)
    if not len(points):
        raise refusal(GEOMETRY, f"{obj.name} has no geometry to anchor to", at=obj.name, got=0, required="a part with vertices", hint="build the part before attaching to it")
    return points.min(axis=0), points.max(axis=0)


def box_point(obj, signs):
    low, high = world_box(obj)
    centre = (low + high) / 2.0
    return Vector(tuple(centre + (high - low) / 2.0 * numpy.asarray(signs, dtype=float)))


def bounding_axis(obj):
    corners = numpy.array([tuple(corner) for corner in obj.bound_box], dtype=float)
    low, high = corners.min(axis=0), corners.max(axis=0)
    longest = int(numpy.argmax(high - low))
    middle = (low + high) / 2.0
    start, end = middle.copy(), middle.copy()
    start[longest], end[longest] = low[longest], high[longest]
    return [obj.matrix_world @ Vector(tuple(start)), obj.matrix_world @ Vector(tuple(end))]


def part_axis(obj):
    for contribute in hooks.PART_AXES.contributions():
        path = contribute(obj)
        if path:
            return [Vector(point) for point in path]
    return bounding_axis(obj)


def anchor_point(obj, name):
    if name in AXIS_ANCHORS:
        path = part_axis(obj)
        if name == "start":
            return path[0]
        if name == "end":
            return path[-1]
        return (path[0] + path[-1]) / 2.0
    return box_point(obj, box_signs(name))


def face_normal(name):
    if name in AXIS_ANCHORS or name in CENTRE_WORDS:
        return None
    box_signs(name)
    axis, sign = WORDS[name.split("-")[0]]
    normal = Vector((0.0, 0.0, 0.0))
    normal[axis] = float(sign)
    return normal


def axis_from(obj, name):
    path = part_axis(obj)
    if name == "start":
        return (path[-1] - path[0]).normalized()
    return (path[0] - path[-1]).normalized()


def side_axes(normal):
    world = [Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0))]
    ranked = sorted(range(3), key=lambda index: (abs(normal.dot(world[index])), index))
    across, along = world[ranked[0]], world[ranked[1]]
    across = (across - normal * across.dot(normal)).normalized()
    along = (along - normal * along.dot(normal) - across * along.dot(across)).normalized()
    return across, along


def outward(vector, offset):
    return vector if offset.dot(vector) >= 0.0 else -vector


def tilted(normal, offset, splay, rake):
    across, along = side_axes(normal)
    across, along = outward(across, offset), outward(along, offset)
    splay, rake = math.radians(splay), math.radians(rake)
    direction = normal * math.cos(splay) * math.cos(rake) + across * math.sin(splay) * math.cos(rake) + along * math.cos(splay) * math.sin(rake)
    if direction.length < 1e-9:
        raise refusal(ARGUMENT, "splay and rake of 90 degrees together leave no direction", at="splay", got=math.degrees(splay), required="splay or rake below 90 degrees",
                      hint="lean the part fully one way at most")
    return direction.normalized()


def turned_about(obj, pivot, rotation):
    turn = Matrix.Translation(pivot) @ rotation.to_matrix().to_4x4() @ Matrix.Translation(-pivot)
    obj.matrix_world = turn @ obj.matrix_world


def moved_by(obj, delta):
    obj.matrix_world = Matrix.Translation(delta) @ obj.matrix_world
