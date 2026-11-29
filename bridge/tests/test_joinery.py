"""Windows and doors in room openings: double glazing in the glass material that transmits, sashes and bars, sills
inside and out; a door leaf that stands open on its hinges, with handles where the finger marks gather."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

PLANS = [{"name": "Living", "plan": [[0.0, 0.0], [5.0, 0.0], [5.0, 4.0], [0.0, 4.0]]}]
OPENINGS = [{"name": "w", "at": [2.5, 0.0]}, {"name": "d", "kind": "door", "at": [5.0, 2.0]}]


def shell(bridge, age=0.35):
    bridge.ok("room", rooms=PLANS, openings=OPENINGS, age=age)
    return "House_walls"


def principled(material):
    return next(node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED")


def faces_with(obj, name):
    index = [slot.material.name for slot in obj.material_slots].index(name)
    return [polygon for polygon in obj.data.polygons if polygon.material_index == index]


def test_window_glass_uses_the_glass_material_and_transmits(bridge):
    walls = shell(bridge)
    result = bridge.ok("window", walls=walls, opening="w")
    obj = bpy.data.objects[result["name"]]
    glass = bpy.data.materials[result["glass"]]
    node = principled(glass)
    assert node.inputs["Transmission Weight"].default_value >= 0.99 and node.inputs["Thin Wall"].default_value
    assert abs(node.inputs["IOR"].default_value - 1.52) < 0.03
    panes = faces_with(obj, glass.name)
    assert len(panes) == 2 * result["sashes"] == result["panes"], (len(panes), result)
    depths = sorted({round(p.center.y, 4) for p in panes})
    assert len(depths) == 2 and abs(depths[1] - depths[0] - 0.02) < 1e-3, depths
    assert faces_with(obj, f"{result['name']}_board") and faces_with(obj, f"{result['name']}_outer_sill")


def test_glazing_bars_and_an_open_sash(bridge):
    walls = shell(bridge)
    plain = bridge.ok("window", walls=walls, opening="w", name="plain")
    barred = bridge.ok("window", walls=walls, opening="w", name="barred", bars=[2, 1], open=30.0)
    plain_count = len(bpy.data.objects["plain"].data.polygons)
    assert len(bpy.data.objects["barred"].data.polygons) >= plain_count + 3 * 6 * barred["sashes"]
    deepest = max(v.co.y for v in bpy.data.objects["barred"].data.vertices)
    closed = max(v.co.y for v in bpy.data.objects["plain"].data.vertices)
    assert deepest > closed + 0.1, (deepest, closed)


def test_door_opens_on_its_hinge_side(bridge):
    walls = shell(bridge)
    closed = bridge.ok("door", walls=walls, opening="d", name="closed")
    opened = bridge.ok("door", walls=walls, opening="d", name="opened", open=60.0)
    assert abs(closed["lock_edge"][0] - 5.0 + 0.145) < 0.05, closed
    reach = 5.0 - 0.15 - opened["lock_edge"][0]
    leaf = opened["leaf"][0]
    assert abs(reach - leaf * math.sin(math.radians(60.0))) < 0.06, (reach, leaf)
    assert closed["hinges"] and len(closed["hinges"]) == 3
    paint = bpy.data.materials["opened_paint"]
    centres = [list(node.inputs[1].default_value) for node in paint.node_tree.nodes
               if node.type == "VECT_MATH" and node.operation == "DISTANCE" and not node.inputs[1].is_linked]
    handle = opened["handle"]
    assert any(math.dist(centre, handle) < 0.12 for centre in centres), ("no finger marks at the handle", centres, handle)


def test_age_wears_the_joinery(bridge):
    walls = shell(bridge, age=0.0)
    bridge.ok("door", walls=walls, opening="d", name="new_door")
    bridge.ok("door", walls=walls, opening="d", name="old_door", age=0.9)
    new = len(bpy.data.materials["new_door_paint"].node_tree.nodes)
    old = len(bpy.data.materials["old_door_paint"].node_tree.nodes)
    assert old > new, (new, old)


def test_door_lining_is_flush_with_the_wall_faces(bridge):
    walls = shell(bridge)
    bridge.ok("door", walls=walls, opening="d", name="flush", open=0.0)
    obj = bpy.data.objects["flush"]
    painted = {index for polygon in faces_with(obj, "flush_paint") for index in polygon.vertices}
    xs = [round(obj.data.vertices[index].co.x, 5) for index in painted]
    face_in, face_out = 5.0 - 0.15, 5.0 + 0.15
    assert any(abs(x - face_in) < 1e-4 for x in xs) and any(abs(x - face_out) < 1e-4 for x in xs), "lining not flush with both wall faces"
    assert abs(min(xs) - (face_in - 0.022)) < 1e-4, ("architrave does not sit on the room face", min(xs))
    assert max(xs) <= face_out + 1e-4, ("joinery pokes out of an outside wall", max(xs))


def test_a_door_cannot_go_into_a_window(bridge):
    walls = shell(bridge)
    bridge.refuse("door", "bad_args", walls=walls, opening="w")
    bridge.refuse("window", "not_found", walls=walls, opening="nothing")


run(globals())
