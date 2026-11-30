"""The prop measurements catch what they guard against: a part moved off its joint, a part pushed into another, an unrounded edge."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

from blendworks_bridge.packs.products.prop_build import Plan
from blendworks_bridge.packs.products.prop_checks import CONTACT, PENETRATION, inspect
from blendworks_bridge.packs.products.prop_shapes import board, rounded_rect
from prop_helpers import build, joint_faults


def parts_of(name):
    return {child.name[len(name) + 1:]: child for child in bpy.data.objects[name].children}


class Joints:
    def __init__(self, result):
        self.joints = [type("Joint", (), joint) for joint in result["joints"]]


def measured(result, min_radius=0.0002):
    return inspect(bpy.context, result["name"], Joints(result), parts_of(result["name"]), min_radius)


def test_a_part_moved_off_its_joint_floats_and_a_pushed_part_interpenetrates(bridge):
    result = build(bridge, "tool/screwdriver", None, styles={"handle": "wood"})
    assert joint_faults(result) == [] and result["checks"]["floating"] == []
    ferrule = bpy.data.objects["prop_ferrule"]
    ferrule.location.z += 0.2
    moved = measured(result)
    assert moved["floating"] == ["prop_ferrule"], moved["floating"]
    assert any(joint["member"] == "ferrule" and joint["gap"] is None for joint in moved["joints"])
    ferrule.location.z -= 0.2
    blade = bpy.data.objects["prop_blade"]
    blade.location.y += 0.001
    pushed = measured(result)
    joint = next(joint for joint in pushed["joints"] if joint["member"] == "blade")
    assert joint["penetration"] > PENETRATION and pushed["deepest_penetration"]["depth"] > PENETRATION, joint
    blade.location.y -= 0.001
    assert all(joint["gap"] is not None and joint["gap"] <= CONTACT for joint in measured(result)["joints"])


def test_a_square_edge_is_sharp_and_an_eased_one_is_not(bridge):
    bridge.ok("add_primitive", type="cube", name="block_box", size=0.1)
    bridge.ok("add_empty", name="block")
    bpy.data.objects["block_box"].parent = bpy.data.objects["block"]
    square = inspect(bpy.context, "block", Plan([], [], {}), {"box": bpy.data.objects["block_box"]}, 0.0015)
    assert square["edges"]["sharp"] == 12 and square["edges"]["sharpest_angle"] == 90.0, square["edges"]
    bridge.ok("mesh_from_data", name="slab_board", vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0]], faces=[[0, 1, 2]])
    mesh = bpy.data.objects["slab_board"].data
    board(rounded_rect(0.3, 0.2, 0.01), 0.02, 0.002).to_mesh(mesh)
    bridge.ok("recalc_normals", name="slab_board")
    eased = inspect(bpy.context, "slab", Plan([], [], {}), {"board": bpy.data.objects["slab_board"]}, 0.0015)
    assert eased["edges"]["sharp"] == 0 and eased["edges"]["smallest_radius"] >= 0.9 * 0.0015, eased["edges"]


run(globals())
