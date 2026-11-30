"""Every prop part gets a preset material for its role, and wear where it is used: feet and seat fronts scuffed,
handles worn where the hand holds them, dust on top surfaces."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy
from mathutils import Matrix

from harness import run

from blendworks_bridge.packs.products.prop_build import WEAR_ATTRIBUTE
from prop_helpers import build


def wear(obj):
    values = numpy.zeros(len(obj.data.vertices))
    obj.data.attributes[WEAR_ATTRIBUTE].data.foreach_get("value", values)
    points = numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])
    return points, values


def reads_wear(material):
    return any(node.type == "ATTRIBUTE" and node.attribute_name == WEAR_ATTRIBUTE for node in material.node_tree.nodes)


def test_every_part_has_its_role_material_with_wear_and_dust(bridge):
    result = build(bridge, "furniture/chair", 2, materials=True)
    for part in result["parts"]:
        obj = bpy.data.objects[part["name"]]
        assert len(obj.data.materials) == 1 and obj.data.materials[0] is not None, part
    presets = {entry["preset"] for entry in result["materials"].values()}
    assert presets == {"wood"}, presets
    worn = [name for name, entry in result["materials"].items() if entry["overlay"]]
    assert worn and all(reads_wear(bpy.data.materials[name]) for name in worn), worn
    for name, entry in result["materials"].items():
        nodes = bpy.data.materials[name].node_tree.nodes
        dusty = any(node.type == "NEW_GEOMETRY" for node in nodes)
        assert dusty == (entry["overlay"] != "handled"), (name, entry["overlay"], dusty)
    bridge.ok("new_scene")
    tools = {"tool/hammer": {"steel", "wood"}, "tool/wrench": {"metal"}, "container/bottle": {"glass", "plastic"}, "container/bucket": {"worn_metal", "metal", "wood"}}
    for kind, expected in tools.items():
        bridge.ok("new_scene")
        found = {entry["preset"] for entry in build(bridge, kind, None, materials=True)["materials"].values()}
        assert found <= expected | {"metal"} and found, (kind, found)


def test_chair_feet_and_seat_front_are_scuffed_and_the_crest_handled(bridge):
    result = build(bridge, "furniture/chair", None, materials=False)
    points, values = wear(bpy.data.objects["prop_leg_fl"])
    assert values[points[:, 2] < 0.002].min() > 0.9 and values[points[:, 2] > 0.1].max() == 0.0
    points, values = wear(bpy.data.objects["prop_seat"])
    to_design = Matrix(result["design_to_world"]).inverted()
    ys = numpy.array([(to_design @ bpy.data.objects["prop_seat"].matrix_world @ vertex.co).y for vertex in bpy.data.objects["prop_seat"].data.vertices])
    assert values[ys < ys.min() + 0.01].mean() > 0.8 and values[ys > ys.max() - 0.05].max() == 0.0
    points, values = wear(bpy.data.objects["prop_crest_rail"])
    assert values[points[:, 2] > points[:, 2].max() - 0.002].min() > 0.9 and values[points[:, 2] < points[:, 2].min() + 0.01].max() == 0.0


def test_tool_handles_are_worn_where_the_hand_holds_them(bridge):
    result = build(bridge, "tool/hammer", None, materials=False)
    to_design = Matrix(result["design_to_world"]).inverted()
    handle = bpy.data.objects["prop_handle"]
    _, values = wear(handle)
    z = numpy.array([(to_design @ handle.matrix_world @ vertex.co).z for vertex in handle.data.vertices])
    length = result["variant"]["dimensions"]["length"]
    assert values[(z > 0.1 * length) & (z < 0.3 * length)].min() > 0.9, "the grip is worn"
    assert values[z > 0.75 * length].max() == 0.0, "the neck under the head is not"
    assert wear(bpy.data.objects["prop_head"])[1].max() == 0.0
    bridge.ok("new_scene")
    build(bridge, "tool/wrench", None, materials=False)
    points, values = wear(bpy.data.objects["prop_wrench"])
    middle = numpy.abs(points[:, 0] - points[:, 0].mean()) < 0.01
    ends = numpy.abs(points[:, 0] - points[:, 0].mean()) > 0.45 * (points[:, 0].max() - points[:, 0].min())
    assert values[middle].min() > 0.9 and values[ends].max() == 0.0


run(globals())
