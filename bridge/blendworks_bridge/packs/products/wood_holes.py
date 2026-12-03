import json

import bpy
from mathutils import Vector

from ...core import hooks
from .wood_grain import write_grain
from .wood_hardware import solid_between
from .wood_joinery import cut, remove, temporary
from .wood_joinery_records import entries_of, parsed
from .wood_joinery_shapes import block, clean_cut
from .wood_joint_refill import partner, stock_of

HOLES_PROPERTY = "wood_holes"
GROW = 0.0003
FASTENING_COMMANDS = ("delete",)


def holes_of(part):
    return json.loads(part.get(HOLES_PROPERTY, "[]"))


def local(part, point):
    return [float(value) for value in part.matrix_world.inverted() @ Vector(point)]


def local_direction(part, direction):
    return [float(value) for value in part.matrix_world.inverted().to_3x3() @ Vector(direction)]


def note_bore(part, by, start, end, radius):
    note(part, {"by": by, "shape": "bore", "start": local(part, start), "end": local(part, end), "radius": radius})


def note_block(part, by, origin, axes, ranges):
    note(part, {"by": by, "shape": "block", "origin": local(part, origin), "axes": [local_direction(part, axis) for axis in axes],
                "ranges": [list(map(float, span)) for span in ranges]})


def note(part, hole):
    part[HOLES_PROPERTY] = json.dumps(holes_of(part) + [hole])


def hole_shape(part, hole, grow):
    matrix = part.matrix_world
    if hole["shape"] == "bore":
        start, end = matrix @ Vector(hole["start"]), matrix @ Vector(hole["end"])
        axis = (end - start).normalized()
        start, end = start - axis * grow, end + axis * grow
        radius = hole["radius"] + grow
        length = (end - start).length
        return solid_between(start, end, [(0.0, 0.0), (radius, 0.0), (radius, length), (0.0, length)], 16)
    axes = [(matrix.to_3x3() @ Vector(axis)).normalized() for axis in hole["axes"]]
    return block(matrix @ Vector(hole["origin"]), axes, [(low - grow, high + grow) for low, high in hole["ranges"]])


def refill_holes(ctx, part, stale, living):
    zone = f"{part.name}__hole_zone"
    stock = stock_of(ctx, part)
    for index, hole in enumerate(stale):
        temporary(ctx, f"{zone}{index}", hole_shape(part, hole, GROW))
        if index:
            cut(ctx, f"{zone}0", f"{zone}{index}", operation="union", keep=False)
    cut(ctx, stock.name, f"{zone}0", operation="intersect", keep=False)
    for index, hole in enumerate(living):
        temporary(ctx, f"{zone}_living{index}", hole_shape(part, hole, 0.0))
        cut(ctx, stock.name, f"{zone}_living{index}", keep=False)
    partners = sorted({partner(parsed(entry), part) for entry in entries_of(part)} & set(bpy.data.objects.keys()))
    for name in partners:
        cut(ctx, stock.name, name, keep=True)
    if len(stock.data.vertices):
        clean_cut(ctx, part.name, stock.name, operation="union", keep=False)
    else:
        remove(stock.name)
    write_grain(part)


def refill_stale(ctx):
    done = []
    for part in [obj for obj in bpy.data.objects if obj.type == "MESH" and obj.get(HOLES_PROPERTY)]:
        holes = holes_of(part)
        stale = [hole for hole in holes if hole["by"] not in bpy.data.objects]
        if not stale:
            continue
        living = [hole for hole in holes if hole["by"] in bpy.data.objects]
        refill_holes(ctx, part, stale, living)
        part[HOLES_PROPERTY] = json.dumps(living)
        done.append({"part": part.name, "refilled": sorted({hole["by"] for hole in stale})})
    return done


def after_delete(command, result, context):
    if command.name not in FASTENING_COMMANDS or not isinstance(result, dict):
        return
    done = refill_stale(context)
    if done:
        result["refilled"] = done


hooks.AFTER_COMMAND.add(60, after_delete)
