import bpy
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from .. import part_hooks as hooks
from ....core.errors import BridgeError
from ..refusals import ARGUMENT, GEOMETRY, refusal
from ....core.limits import MAX_LENGTH, QUARTER_TURN
from ....core.registry import command
from ....core.schema import boolean, number, ref, string, vector3
from ....core.util import get_object, vec
from ..anchors import (AXIS_ANCHORS, anchor_point, box_signs, axis_from, box_point, face_normal, moved_by, tilted, turned_about, world_box,
                       world_points)

RELATIONS_PROPERTY = "blendworks_relations"
TOUCH = 1e-4


def relations_of(obj):
    return [entry for entry in str(obj.get(RELATIONS_PROPERTY, "")).split(";") if entry]


def related_names(obj):
    names = set()
    for entry in relations_of(obj):
        names.add(entry.split(">", 1)[1].split(":", 1)[0])
    for other in bpy.context.scene.objects:
        if any(entry.split(">", 1)[1].split(":", 1)[0] == obj.name for entry in relations_of(other)):
            names.add(other.name)
    for contribute in hooks.PART_COMPANIONS.contributions():
        names.update(contribute(obj))
    return names


def remember(obj, anchor, target, target_anchor):
    entries = [entry for entry in relations_of(obj) if not entry.startswith(f"{anchor}>")]
    obj[RELATIONS_PROPERTY] = ";".join(entries + [f"{anchor}>{target.name}:{target_anchor}"])


def world_tree(obj):
    points = world_points(obj)
    polygons = [tuple(polygon.vertices) for polygon in obj.data.polygons]
    return BVHTree.FromPolygons([tuple(point) for point in points], polygons)


def boxes_meet(a, b):
    return bool(numpy.all(a[0] <= b[1] + TOUCH) and numpy.all(b[0] <= a[1] + TOUCH))


def overlaps(part, exempt):
    if part.type != "MESH" or not part.data.polygons:
        return []
    box, tree, found = world_box(part), None, []
    for other in bpy.context.scene.objects:
        if other is part or other.name in exempt or other.type != "MESH" or not other.data.polygons or not other.visible_get():
            continue
        if not boxes_meet(box, world_box(other)):
            continue
        tree = tree or world_tree(part)
        if tree.overlap(world_tree(other)):
            found.append(other.name)
    return sorted(found)


def overlap_warnings(part, exempt):
    return [{"code": "constraint", "at": name, "got": f"{part.name} overlaps {name}", "required": "parts that overlap are related by attach or a joint",
             "hint": f"attach {part.name} to {name}, cut a joint between them, or move {part.name}"} for name in overlaps(part, exempt)]


def checked_anchor(field, name):
    if name in AXIS_ANCHORS:
        return
    try:
        box_signs(name)
    except BridgeError as error:
        error.at = field
        raise


def checked_tilt(args, anchor, normal):
    tilt = args["splay"] != 0.0 or args["rake"] != 0.0
    if tilt and anchor not in ("start", "end"):
        raise refusal(ARGUMENT, "splay and rake turn a part about its axis end; anchor it by start or end", at="anchor", got=anchor, required="start or end with splay or rake",
                      hint="use anchor start or end, or leave splay and rake at 0")
    if (tilt or args["align"]) and anchor in ("start", "end") and normal is None:
        raise refusal(ARGUMENT, f"{args['target_anchor']} is not a face, so it gives no direction to align to", at="target_anchor", got=args["target_anchor"],
                      required="a face, edge or corner anchor such as underside or top", hint="attach to a face of the target, or set align false")


@command(
    "attach",
    "Place a part by relation: its anchor on the target's anchor, axis splayed and raked from the face; warns about overlaps with unrelated parts.",
    {
        "name": ref(string("The part to place."), "object"),
        "anchor": string("The part's anchor: a box face, edge or corner (top, underside, left, bottom-left-front, center) or an axis end (start, end, axis).", default="center"),
        "target": ref(string("The part it goes on."), "object"),
        "target_anchor": string("The target's anchor, named the same way; the first word is the face its normal leaves (underside-left-front: the underside).", default="center"),
        "splay": number("Sideways lean of the part's axis from the face normal, degrees, away from the target's middle.", -QUARTER_TURN, QUARTER_TURN, 0.0),
        "rake": number("Front-to-back lean of the part's axis from the face normal, degrees, away from the target's middle.", -QUARTER_TURN, QUARTER_TURN, 0.0),
        "align": boolean("Turn the part so its axis leaves the target face along the normal (plus splay and rake); only for start or end on a face.", True),
        "depth": number("How far the anchor goes into the target past its face, metres (a tenon's length).", 0.0, MAX_LENGTH, 0.0),
        "offset": vector3("Extra move in metres after placing.", [0.0, 0.0, 0.0]),
    },
    ["name", "target"],
    family="objects",
    intents=("put a leg under the seat corner", "place a part on another part by anchors", "splay and rake a chair leg"),
    nearest=(("transform", "to move by coordinates"), ("wood_joint", "to cut the joint once the parts touch")),
)
def attach(ctx, args):
    part, target = get_object(args["name"]), get_object(args["target"])
    if part is target:
        raise refusal(GEOMETRY, f"{part.name} cannot be attached to itself", at="target", got=target.name, required="another part", hint="name the part it goes on")
    anchor, target_anchor = args["anchor"], args["target_anchor"]
    for field in ("anchor", "target_anchor"):
        checked_anchor(field, args[field])
    normal = face_normal(target_anchor)
    checked_tilt(args, anchor, normal)
    goal = anchor_point(target, target_anchor)
    middle = box_point(target, (0, 0, 0))
    direction = None
    if anchor in ("start", "end") and args["align"] and normal is not None:
        direction = tilted(normal, goal - middle, args["splay"], args["rake"])
        pivot = anchor_point(part, anchor)
        turned_about(part, pivot, axis_from(part, anchor).rotation_difference(direction))
        bpy.context.view_layer.update()
    leaving = direction if direction is not None else normal
    move = goal - anchor_point(part, anchor) + Vector(args["offset"])
    if leaving is not None:
        move -= leaving * args["depth"]
    moved_by(part, move)
    bpy.context.view_layer.update()
    remember(part, anchor, target, target_anchor)
    exempt = related_names(part) | {target.name}
    result = {"name": part.name, "anchor": vec(anchor_point(part, anchor)), "target_point": vec(goal), "relation": f"{anchor}>{target.name}:{target_anchor}",
              "location": vec(part.matrix_world.translation)}
    if direction is not None:
        result["axis"] = vec(direction)
    warnings = overlap_warnings(part, exempt)
    if warnings:
        result["warnings"] = warnings
    return result
