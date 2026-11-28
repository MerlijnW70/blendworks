"""Helpers for the instanced crown tests: a small grown tree, the crown's evaluated instances and its point attributes."""

import bpy
import numpy

from tree_mesh_helpers import SMALL


def grow(bridge, name="Grown", **extra):
    return bridge.ok("grow_tree", name=name, limit=0, **{**SMALL, **extra})


def crown_instances(crown):
    """(mesh pointer, world matrix) of every instance the crown object draws."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    found = []
    for instance in depsgraph.object_instances:
        if instance.is_instance and instance.parent is not None and instance.parent.original == crown:
            found.append((instance.object.data.as_pointer() if instance.object.type == "MESH" else None, instance.matrix_world.copy()))
    return found


def point_values(crown, key):
    """The values of a per-cluster point attribute on the crown's cluster points."""
    mesh = crown.data
    values = numpy.zeros(len(mesh.vertices), dtype=numpy.float32)
    mesh.attributes[key].data.foreach_get("value", values)
    flags = numpy.zeros(len(mesh.vertices), dtype=bool)
    mesh.attributes["cluster_point"].data.foreach_get("value", flags)
    return values[flags]


def evaluated_triangles(names):
    """Triangles of the named objects as the scene draws them, instances included."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    total = 0
    for instance in depsgraph.object_instances:
        owner = instance.parent.original if instance.is_instance and instance.parent is not None else instance.object.original
        if owner.name not in names or instance.object.type != "MESH":
            continue
        mesh = instance.object.data
        mesh.calc_loop_triangles()
        total += len(mesh.loop_triangles)
    return total
