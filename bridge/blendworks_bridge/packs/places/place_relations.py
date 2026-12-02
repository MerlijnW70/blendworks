"""Placement relations: what an element stands on or around, resolved from the support's measured top and checked after building."""

import bpy
import numpy
from mathutils import Vector

TOLERANCE = 0.02
SETTLED = 1e-5


def parts_of(name):
    root = bpy.data.objects.get(name)
    found = [root] if root is not None else []
    found += [obj for obj in bpy.data.objects if obj.name.startswith(f"{name}_") and obj not in found]
    return [obj for obj in found if obj.type == "MESH"]


def bounds(name):
    bpy.context.view_layer.update()
    corners = [obj.matrix_world @ Vector(corner) for obj in parts_of(name) for corner in obj.bound_box]
    if not corners:
        return None
    array = numpy.array([list(corner) for corner in corners])
    return array.min(axis=0), array.max(axis=0)


def top_of(name):
    found = bounds(name)
    return 0.0 if found is None else float(found[1][2])


def lowest_of(name):
    found = bounds(name)
    return None if found is None else float(found[0][2])


def centre_of(name):
    low, high = bounds(name)
    return 0.5 * (low + high)


def check(placed):
    found = []
    for entry in placed:
        low = lowest_of(entry["object"])
        if low is None:
            continue
        gap = low - entry["support_top"]
        found.append({"object": entry["object"], "on": entry["on"], "gap": round(gap, 4), "holds": abs(gap) <= TOLERANCE})
    return found


def settle(call, name, top):
    low = lowest_of(name)
    root = bpy.data.objects.get(name)
    if low is None or root is None or abs(low - top) <= SETTLED:
        return
    location = list(root.matrix_world.translation)
    call("transform", name=name, location=[location[0], location[1], location[2] + top - low])
