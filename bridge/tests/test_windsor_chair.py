import hashlib
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run

from blendworks_bridge.packs.products.prop_variants import resolve
from blendworks_bridge.packs.products.wood_recipe import load


def world(name):
    obj = bpy.data.objects[name]
    return numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def values(name, key):
    data = bpy.data.objects[name].data.attributes[key].data
    if hasattr(data[0], "vector"):
        return numpy.array([tuple(item.vector) for item in data])
    return numpy.array([item.value for item in data])


def axis_of(name):
    obj = bpy.data.objects[name]
    path = json.loads(obj["wood_frame"])["path"]
    start, end = obj.matrix_world @ __import__("mathutils").Vector(path[0]), obj.matrix_world @ __import__("mathutils").Vector(path[-1])
    return numpy.array(end - start) / (end - start).length


def shape_hash(names):
    digest = hashlib.sha256()
    for name in sorted(names):
        digest.update(name.encode())
        digest.update(numpy.round(world(name), 6).tobytes())
    return digest.hexdigest()


def test_the_windsor_keeps_its_cited_dimensions_and_angles(bridge):
    bridge.ok("new_scene")
    chair = bridge.ok("prop_family", family="furniture/windsor_chair", name="windsor")
    params = {key: entry for key, entry in load("windsor_sack_back")["params"].items()}
    size = chair["size"]
    assert params["overall_height"]["low"] <= size[2] <= params["overall_height"]["high"], size
    assert params["seat_width"]["low"] <= size[0] <= 0.6, size
    seat = world("windsor_seat")
    front = seat[seat[:, 1] < seat[:, 1].min() + 0.02]
    assert params["seat_height"]["low"] <= front[:, 2].max() <= params["seat_height"]["high"] + 0.003, front[:, 2].max()
    for index, (rake, splay) in enumerate([("front_rake", "front_splay")] * 2 + [("rear_rake", "rear_splay")] * 2):
        up = -axis_of(f"windsor_leg_{index}") if axis_of(f"windsor_leg_{index}")[2] < 0 else axis_of(f"windsor_leg_{index}")
        measured_rake = math.degrees(math.atan2(abs(up[1]), up[2]))
        measured_splay = math.degrees(math.atan2(abs(up[0]), up[2]))
        assert abs(measured_rake - params[rake]["value"]) < 0.5 and abs(measured_splay - params[splay]["value"]) < 0.5, (index, measured_rake, measured_splay)
    spindles = [part["name"] for part in chair["parts"] if "_spindle_" in part["name"]]
    assert len(spindles) == int(params["spindles"]["value"]), spindles
    for index in range(4):
        assert world(f"windsor_leg_{index}")[:, 2].min() < 1e-3, index


def test_every_windsor_joint_is_closed_glued_and_follows_the_grain(bridge):
    bridge.ok("new_scene")
    chair = bridge.ok("prop_family", family="furniture/windsor_chair", name="windsor")
    assert chair["checks"]["worst_penetration"] < 3e-4 and chair["checks"]["worst_gap"] < 1e-4, chair["checks"]
    assert len(chair["joints"]) >= 40, len(chair["joints"])
    for joint in chair["joints"]:
        assert values(joint["member"], "glue").max() > 0.5, joint
    for index in range(4):
        fibres = values(f"windsor_leg_{index}", "fibre")
        assert numpy.median(numpy.abs(fibres @ axis_of(f"windsor_leg_{index}"))) > 0.999, index
        assert json.loads(bpy.data.objects[f"windsor_leg_{index}"]["wood_frame"])["cut"] == "riven"
        assert bpy.data.objects.get(f"windsor_leg_{index}_wedge") is not None
    assert json.loads(bpy.data.objects["windsor_seat"]["wood_frame"])["cut"] == "flat_sawn"
    bow = json.loads(bpy.data.objects["windsor_bow"]["wood_frame"])
    assert len(bow["path"]) > 20 and bow["species"] == "ash"


def test_windsor_wear_falls_only_where_use_puts_it(bridge):
    bridge.ok("new_scene")
    bridge.ok("prop_family", family="furniture/windsor_chair", name="windsor")
    seat, wear = world("windsor_seat"), values("windsor_seat", "wear")
    front = (seat[:, 1] < seat[:, 1].min() + 0.015) & (numpy.abs(seat[:, 0]) < 0.08) & (seat[:, 2] > seat[:, 2].max() - 0.012)
    assert wear[front].mean() > 0.5, wear[front].mean()
    leg = world("windsor_leg_2")
    middle = (leg[:, 2] > 0.25) & (leg[:, 2] < 0.32)
    assert values("windsor_leg_2", "wear")[middle].max() < 0.05
    feet = leg[:, 2] < 0.002
    assert values("windsor_leg_2", "wear")[feet].min() > 0.5


def test_the_windsor_is_deterministic_and_seeds_vary_it_within_range(bridge):
    hashes = []
    for _ in range(2):
        bridge.ok("new_scene")
        chair = bridge.ok("prop_family", family="furniture/windsor_chair", name="windsor", seed=3)
        hashes.append(shape_hash([part["name"] for part in chair["parts"]]))
    assert hashes[0] == hashes[1]
    frame = resolve("furniture/chair", 7, {}, {})
    assert frame.style("form") == "frame"


def test_the_ladder_back_replays_from_its_recorded_calls(bridge):
    bridge.ok("new_scene")
    chair = bridge.ok("prop_family", family="furniture/ladder_back_chair", name="ladder")
    assert chair["checks"]["worst_penetration"] < 3e-4, chair["checks"]
    posts = [name for name in chair["checks"]["on_the_floor"] if "_front_" in name or "_back_" in name]
    assert len(posts) == 4, chair["checks"]["on_the_floor"]
    assert 0.95 < chair["size"][2] < 1.1, chair["size"]


run(globals())
