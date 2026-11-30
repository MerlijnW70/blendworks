"""Shared checks of built props: sound joints, rounded edges, closed parts, even texel density and the generated spec's size."""
import bpy
import numpy

from blendworks_bridge.packs.products.prop_checks import CONTACT, PENETRATION, RADIUS_SLACK
from blendworks_bridge.packs.products.prop_standards import TYPES

TEXEL_SPREAD = 1.05


def build(bridge, kind, seed=None, name="prop", **extra):
    args = {"family": kind, "name": name, "materials": False}
    if seed is not None:
        args["seed"] = seed
    args.update(extra)
    return bridge.ok("prop_family", **args)


def bounds(name):
    root = bpy.data.objects[name]
    points = numpy.concatenate([numpy.array([tuple(child.matrix_world @ vertex.co) for vertex in child.data.vertices]) for child in root.children])
    return points.min(axis=0), points.max(axis=0)


def joint_faults(result):
    return [joint for joint in result["checks"]["joints"] if joint["gap"] is None or joint["gap"] > CONTACT or joint["penetration"] > PENETRATION]


def assert_sound(result, kind):
    """Every prop: closed parts that all touch, joints that meet without gaps or deep overlap, no sharp edge, even texels, size and budget."""
    checks = result["checks"]
    label = (kind, result["variant"]["seed"])
    assert checks["manifold"] and not checks["open_parts"], (label, checks["open_parts"])
    assert checks["floating"] == [], (label, checks["floating"])
    assert joint_faults(result) == [], (label, joint_faults(result)[:4])
    assert checks["deepest_penetration"]["depth"] <= PENETRATION, (label, checks["deepest_penetration"])
    edges = checks["edges"]
    assert edges["sharp"] == 0, (label, edges["worst"][:4])
    assert edges["smallest_radius"] >= RADIUS_SLACK * result["min_edge_radius"]["radius"], (label, edges["smallest_radius"])
    texels = checks["texel_density"]
    assert texels["uv"] and texels["spread"] <= TEXEL_SPREAD, (label, texels)
    assert result["triangles"] <= TYPES[kind]["triangles"], (label, result["triangles"])
    low, high = bounds(result["name"])
    size = high - low
    for index, axis in enumerate("xyz"):
        if axis in result["spec"]["size"]:
            least, most = result["spec"]["size"][axis]
            assert least <= size[index] <= most, (label, axis, size[index], least, most)
    assert abs(low[2]) < 1e-6 and abs(low[0] + high[0]) < 1e-6 and abs(low[1] + high[1]) < 1e-6, (label, low, high)
