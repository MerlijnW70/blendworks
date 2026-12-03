import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy
from mathutils import Vector

from harness import run

from blendworks_bridge.packs.modelling.mesh_laws import mesh_laws
from blendworks_bridge.packs.products.prop_checks import Solid, pair_fit
from blendworks_bridge.packs.products.wood_grain import frame_of
from blendworks_bridge.packs.products.wood_joinery import crossings, world_bvh

TOLERANCE = 0.0005


def world(name):
    obj = bpy.data.objects[name]
    return numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def inside(name, point):
    return Solid(bpy.data.objects[name]).depth(point) < 0.0


def fit(a, b):
    gap, deepest = pair_fit(Solid(bpy.data.objects[a]), Solid(bpy.data.objects[b]))
    return gap or 0.0, deepest


def boards(bridge, count=3, spacing=0.15):
    bridge.ok("new_scene")
    for index in range(count):
        bridge.ok("wood_stock", name=f"top{index}", species="oak", cut="flat_sawn", start=[-0.6, index * spacing, 0.75], end=[0.6, index * spacing, 0.75],
                  width=0.15, thickness=0.025, up=[0, 0, 1], seed=10 + index)


def no_flaws(reply, names):
    assert not reply.get("receipt", {}).get("laws"), reply["receipt"]["laws"]
    for name in names:
        assert mesh_laws(bpy.data.objects[name].data)["degenerate_faces"] == 0, name


def test_boards_laid_apart_are_glued_edge_to_edge_into_one_panel(bridge):
    boards(bridge, count=2, spacing=0.153)
    reply = bridge.call("wood_joint", kind="edge", host="top0", member="top1")
    assert reply["ok"], reply.get("error")
    done = reply["result"]
    assert done["style"] == "plain" and sorted(done["panel"]) == ["top0", "top1"]
    gap, deepest = fit("top0", "top1")
    assert gap <= TOLERANCE and deepest <= TOLERANCE
    assert "edge:top0:top1" in bpy.data.objects["top1"]["wood_joints"]
    no_flaws(reply, ["top0", "top1"])


def test_a_tongued_edge_joint_puts_a_third_thick_tongue_into_a_groove(bridge):
    boards(bridge, count=2)
    reply = bridge.call("wood_joint", kind="edge", host="top0", member="top1", style="tongue")
    assert reply["ok"], reply.get("error")
    tongue = reply["result"]["tongue"]
    assert abs(tongue["thickness"] - 0.025 / 3.0) < 0.002
    edge = world("top0")[:, 1].max()
    probe = (0.0, edge - tongue["length"] / 2.0 - 0.0015, 0.75)
    assert inside("top1", probe) and not inside("top0", probe)
    assert inside("top0", (0.0, probe[1], 0.75 + 0.0085))
    no_flaws(reply, ["top0", "top1"])


def test_a_splined_edge_joint_adds_a_cross_grain_spline_held_by_both_boards(bridge):
    boards(bridge, count=2)
    reply = bridge.call("wood_joint", kind="edge", host="top0", member="top1", style="spline")
    assert reply["ok"], reply.get("error")
    name = reply["result"]["spline"]["name"]
    path = frame_of(bpy.data.objects[name])["path"]
    grain = (Vector(path[-1]) - Vector(path[0])).normalized()
    assert abs(grain.y) > 0.99
    for board in ("top0", "top1"):
        gap, deepest = fit(board, name)
        assert gap <= TOLERANCE and deepest <= TOLERANCE, board
        assert f"spline:{board}:{name}" in bpy.data.objects[board]["wood_joints"]


def test_a_breadboard_end_takes_a_stopped_tongue_and_pegged_tenons_across_the_whole_panel(bridge):
    boards(bridge)
    bridge.ok("wood_joint", kind="edge", host="top0", member="top1")
    bridge.ok("wood_joint", kind="edge", host="top1", member="top2", style="tongue")
    bridge.ok("wood_stock", name="bread", species="oak", cut="quarter_sawn", start=[0.635, -0.08, 0.75], end=[0.635, 0.38, 0.75], width=0.07, thickness=0.025, up=[0, 0, 1], seed=20)
    reply = bridge.call("wood_joint", kind="breadboard", host="bread", member="top1", end="end", tenons=3)
    assert reply["ok"], reply.get("error")
    done = reply["result"]
    assert sorted(done["panel"]) == ["top0", "top1", "top2"] and done["tenons"] == 3 and len(done["pegs"]) == 3
    slots = sorted(peg["slot"] for peg in done["pegs"])
    assert slots[0] < 0.0005 < slots[-1]
    for entry in done["fit"]:
        assert entry["penetration"] <= TOLERANCE and (entry["gap"] or 0.0) <= TOLERANCE, entry
    inner = world("bread")[:, 0].min()
    for board in ("top0", "top1", "top2"):
        points = world(board)
        mouth = crossings(world_bvh(bpy.data.objects["bread"]), Vector((0.5, float(points[:, 1].mean()), 0.75)), Vector((1.0, 0.0, 0.0)), 1.0)[0][0].x
        assert points[:, 0].max() <= mouth + done["tenon_length"] + 0.001, board
    assert inside("bread", (inner + 0.004, -0.075 + done["stop"] / 2.0, 0.75))
    for peg in done["pegs"]:
        gap, deepest = fit("bread", peg["name"])
        assert deepest <= TOLERANCE
    no_flaws(reply, ["bread", "top0", "top1", "top2"])


if __name__ == "__main__":
    run(globals())
