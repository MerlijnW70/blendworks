"""Every prop part gets a material for its role, and wear where it is used: feet and seat fronts worn, crests handled,
handles worn where the hand holds them."""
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


def attribute(obj, name):
    values = numpy.zeros(len(obj.data.vertices))
    obj.data.attributes[name].data.foreach_get("value", values)
    return values


def test_every_wood_part_has_timber_with_its_grain_and_other_parts_their_role_material(bridge):
    result = build(bridge, "furniture/chair", 2, materials=True)
    for part in result["parts"]:
        obj = bpy.data.objects[part["name"]]
        assert len(obj.data.materials) == 1 and obj.data.materials[0] is not None, part
        assert obj.data.materials[0].name.startswith("timber_"), (part, obj.data.materials[0].name)
        grain = obj.data.attributes.get("grain")
        assert grain is not None and grain.data_type == "FLOAT_VECTOR" and grain.domain == "POINT", part
    presets = {entry["preset"] for entry in result["materials"].values()}
    assert presets == {"timber"}, presets
    bridge.ok("new_scene")
    tools = {"tool/hammer": {"steel", "wood"}, "tool/wrench": {"metal"}, "container/bottle": {"glass", "plastic"}, "container/bucket": {"worn_metal", "metal", "wood"}}
    for kind, expected in tools.items():
        bridge.ok("new_scene")
        found = {entry["preset"] for entry in build(bridge, kind, None, materials=True)["materials"].values()}
        assert found <= expected | {"metal"} and found, (kind, found)


def test_chair_wears_at_the_feet_and_seat_front_and_soils_at_the_crest_from_use(bridge):
    result = build(bridge, "furniture/chair", None, materials=True)
    leg = bpy.data.objects["prop_leg_fl"]
    points, values = wear(leg)
    assert values[points[:, 2] < 0.002].min() > 0.5 and values[points[:, 2] > 0.1].max() < 0.02
    seat = bpy.data.objects["prop_seat"]
    _, values = wear(seat)
    to_design = Matrix(result["design_to_world"]).inverted()
    ys = numpy.array([(to_design @ seat.matrix_world @ vertex.co).y for vertex in seat.data.vertices])
    zs = numpy.array([(to_design @ seat.matrix_world @ vertex.co).z for vertex in seat.data.vertices])
    front_top = (ys < ys.min() + 0.01) & (zs > zs.max() - 0.003)
    assert values[front_top].mean() > 0.5 and values[ys > ys.max() - 0.05].max() < 0.02
    crest = bpy.data.objects["prop_crest_rail"]
    points = numpy.array([tuple(crest.matrix_world @ vertex.co) for vertex in crest.data.vertices])
    grime = attribute(crest, "grime")
    open_span = numpy.abs(points[:, 0] - points[:, 0].mean()) < (points[:, 0].max() - points[:, 0].min()) / 2.0 - 0.03
    assert grime[open_span & (points[:, 2] > points[:, 2].max() - 0.002)].min() > 0.5, "the crest is soiled where hands lift the chair"
    leg_grime = attribute(leg, "grime")
    leg_points = numpy.array([tuple(leg.matrix_world @ vertex.co) for vertex in leg.data.vertices])
    assert leg_grime[(leg_points[:, 2] > 0.1) & (leg_points[:, 2] < 0.3)].max() < 0.02, "hands do not reach the legs"


def test_more_use_wears_more(bridge):
    from blendworks_bridge.packs.products.wood_use import aged
    points = numpy.array([[0.0, 0.0, 0.0], [0.03, 0.0, 0.0], [0.08, 0.0, 0.0]])
    normals = numpy.array([[0.0, 0.0, 1.0]] * 3)
    worn = []
    for per_day in (1.0, 2.0, 4.0, 8.0):
        contact = [{"kind": "body", "point": [0.0, 0.0, 0.0], "radius": 0.05, "per_day": per_day}]
        worn.append(aged(points, normals, contact, {"share": 0.0}, 5.0, -1.0, "oak", "oil", ([], []))[0])
    for less, more in zip(worn, worn[1:]):
        assert numpy.all(more >= less) and more[0] > less[0], (less, more)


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
