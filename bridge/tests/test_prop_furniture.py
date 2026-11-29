"""Furniture families build sound: legs, rails and tops joined as made, every joint touching, every arris eased."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

from prop_helpers import assert_sound, build

CASES = [("furniture/chair", None), ("furniture/chair", 5), ("furniture/table", None), ("furniture/table", 2), ("furniture/table", 6), ("furniture/stool", None),
         ("furniture/stool", 4), ("furniture/shelf", None), ("furniture/shelf", 3)]


def test_every_furniture_variant_is_sound_and_stands_on_all_its_feet(bridge):
    for kind, seed in CASES:
        bridge.ok("new_scene")
        result = build(bridge, kind, seed)
        assert_sound(result, kind)
        for part in result["parts"]:
            if "_leg" in part["name"] or part["name"].startswith("prop_side_"):
                obj = bpy.data.objects[part["name"]]
                lowest = min((obj.matrix_world @ vertex.co).z for vertex in obj.data.vertices)
                assert lowest < 2e-4, (kind, seed, part["name"], lowest)


def test_the_chair_is_joined_with_tenons_and_dowels(bridge):
    result = build(bridge, "furniture/chair")
    kinds = {joint["kind"] for joint in result["joints"]}
    assert {"mortise and tenon", "dowel", "notched tenon"} <= kinds, kinds
    tenoned = [joint for joint in result["checks"]["joints"] if joint["kind"] == "mortise and tenon"]
    assert tenoned and all(joint["gap"] <= 1e-5 for joint in tenoned), tenoned[:3]
    seat = bpy.data.objects["prop_seat"]
    top = max((seat.matrix_world @ vertex.co).z for vertex in seat.data.vertices)
    assert abs(top - result["variant"]["dimensions"]["seat_height"]) < 1e-4, (top, result["variant"]["dimensions"]["seat_height"])


def test_the_table_top_and_legs_follow_their_styles(bridge):
    planks = build(bridge, "furniture/table", None, name="planked", styles={"top": "planks", "leg": "square_tapered"})
    names = [part["name"] for part in planks["parts"]]
    count = sum(1 for name in names if name.startswith("planked_plank_"))
    assert count >= 3 and "planked_top" not in names, names
    assert sum(1 for joint in planks["joints"] if joint["kind"] == "edge glued") == count - 1
    leg = bpy.data.objects["planked_leg_fl"]
    points = [leg.matrix_world @ vertex.co for vertex in leg.data.vertices]
    foot = [point for point in points if point.z < 0.01]
    top = [point for point in points if point.z > 0.6]
    width = lambda group: max(point.x for point in group) - min(point.x for point in group)
    taper = planks["variant"]["dimensions"]["leg_taper"]
    assert abs(width(foot) / width(top) - taper) < 0.08, (width(foot), width(top), taper)
    assert abs(min(point.x for point in foot) - min(point.x for point in top)) < 0.004
    solid = build(bridge, "furniture/table", None, name="moulded", styles={"top": "solid", "edge": "bevelled"})
    top = bpy.data.objects["moulded_top"]
    lowest = min((top.matrix_world @ vertex.co).z for vertex in top.data.vertices)
    under = [top.matrix_world @ vertex.co for vertex in top.data.vertices if (top.matrix_world @ vertex.co).z < lowest + 1e-5]
    span = max(point.x for point in under) - min(point.x for point in under)
    assert span < solid["variant"]["dimensions"]["length"] - 0.025, span


run(globals())
