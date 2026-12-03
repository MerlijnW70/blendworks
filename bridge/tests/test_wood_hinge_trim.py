import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run

from blendworks_bridge.packs.modelling.mesh_laws import mesh_laws
from blendworks_bridge.packs.products.prop_checks import Solid, pair_fit

TOLERANCE = 0.0005


def world(name):
    obj = bpy.data.objects[name]
    return numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def fit(a, b):
    gap, deepest = pair_fit(Solid(bpy.data.objects[a]), Solid(bpy.data.objects[b]))
    return gap or 0.0, deepest


def volume(name):
    return mesh_laws(bpy.data.objects[name].data)["volume"]


def box_and_lid(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="back", species="cherry", cut="flat_sawn", start=[-0.15, 0.1, 0.06], end=[0.15, 0.1, 0.06], width=0.12, thickness=0.015, up=[0, 1, 0], seed=1)
    bridge.ok("wood_stock", name="lid", species="cherry", cut="flat_sawn", start=[-0.15, 0.0, 0.1285], end=[0.15, 0.0, 0.1285], width=0.215, thickness=0.017, up=[0, 0, 1], seed=2)


def test_a_butt_hinge_is_let_into_both_parts_with_its_axis_and_screws_recorded(bridge):
    box_and_lid(bridge)
    reply = bridge.call("wood_fasten", name="hinge", kind="hinge", parts=["back", "lid"], point=[-0.08, 0.1075, 0.12], direction=[1, 0, 0], hinge="38mm", metal="brass")
    assert reply["ok"], reply.get("error")
    done = reply["result"]
    assert done["axis"]["direction"] == [1.0, 0.0, 0.0] and done["axis"]["moving"] == "lid" and done["screws"]["size"] == "#4"
    assert len(done["screws"]["names"]) == 4
    gap, deepest = fit("hinge", "hinge_leaf")
    assert deepest <= TOLERANCE and gap <= 0.001
    for leaf in ("hinge", "hinge_leaf"):
        gap, deepest = fit(leaf, "hinge_pin")
        assert deepest <= TOLERANCE, leaf
    for part, leaf in (("back", "hinge"), ("lid", "hinge_leaf")):
        gap, deepest = fit(part, leaf)
        assert gap <= TOLERANCE and deepest <= TOLERANCE, leaf
        assert f"hinge:{part}:{leaf}" in bpy.data.objects[part]["wood_joints"]
        assert leaf in bpy.data.objects[part]["wood_hardware"]
    leaf = world("hinge")
    plate = leaf[leaf[:, 1] < 0.1075 - 0.0035]
    assert len(plate) and plate[:, 2].max() < 0.12 + 1e-4 and plate[:, 2].min() > 0.12 - 0.0012 - 1e-4, (plate[:, 2].min(), plate[:, 2].max())
    assert json.loads(bpy.data.objects["lid"]["wood_hinge"])[0]["point"] == [-0.08, 0.1075, 0.12]
    assert not reply.get("receipt", {}).get("laws")


def test_deleting_a_hinge_refills_its_mortises_and_screw_holes(bridge):
    box_and_lid(bridge)
    before = {name: volume(name) for name in ("back", "lid")}
    done = bridge.ok("wood_fasten", name="hinge", kind="hinge", parts=["back", "lid"], point=[-0.08, 0.1075, 0.12], direction=[1, 0, 0], hinge="50mm")
    cut = {name: volume(name) for name in ("back", "lid")}
    assert all(cut[name] < before[name] - 5e-7 for name in before), (before, cut)
    gone = bridge.ok("delete", names=["hinge", "hinge_leaf", "hinge_pin"] + done["screws"]["names"])
    assert sorted(entry["part"] for entry in gone["refilled"]) == ["back", "lid"]
    for name in before:
        assert abs(volume(name) - before[name]) < (before[name] - cut[name]) * 0.05, name
        assert mesh_laws(bpy.data.objects[name].data)["open_edges"] == 0


def test_deleting_a_screw_refills_its_pilot_hole_and_small_gauges_exist(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="cleat", species="oak", cut="quarter_sawn", start=[-0.1, 0.0, 0.0], end=[0.1, 0.0, 0.0], width=0.04, thickness=0.02, up=[0, 0, 1], seed=3)
    bridge.ok("wood_stock", name="top", species="oak", cut="quarter_sawn", start=[-0.1, 0.0, 0.02], end=[0.1, 0.0, 0.02], width=0.1, thickness=0.02, up=[0, 0, 1], seed=4)
    before = volume("top")
    bridge.ok("wood_fasten", name="screw", parts=["cleat", "top"], point=[0.0, 0.0, world("cleat")[:, 2].min()], direction=[0, 0, 1], size="#3", head="countersunk")
    assert volume("top") < before
    gone = bridge.ok("delete", names=["screw"])
    assert {entry["part"] for entry in gone["refilled"]} == {"cleat", "top"}
    assert abs(volume("top") - before) < 2e-8


def splayed(bridge, short):
    bridge.ok("new_scene")
    lean = math.radians(5.0)
    bridge.ok("wood_stock", name="side", species="pine", cut="flat_sawn", start=[0.2 + 0.45 * math.tan(lean), 0.0, 0.0], end=[0.2, 0.0, 0.45], width=0.3, thickness=0.02,
              up=[math.cos(lean), 0, math.sin(lean)], seed=3)
    bridge.ok("wood_stock", name="rail", species="pine", cut="flat_sawn", start=[-0.1, 0.0, 0.3], end=[0.21 - short, 0.0, 0.3], width=0.07, thickness=0.02, up=[0, 1, 0], seed=4)


def test_a_rail_short_of_a_splayed_side_is_extended_and_its_end_follows_the_slope(bridge):
    for short in (0.02, -0.006):
        splayed(bridge, short)
        reply = bridge.call("wood_trim", names=["rail"], to="side", end="end")
        assert reply["ok"], reply.get("error")
        gap, deepest = fit("side", "rail")
        assert gap <= TOLERANCE and deepest <= TOLERANCE
        end = world("rail")
        tip = end[end[:, 0] > end[:, 0].max() - 0.01]
        top, bottom = tip[tip[:, 2] > 0.325], tip[tip[:, 2] < 0.275]
        assert abs((bottom[:, 0].max() - top[:, 0].max()) - 0.07 * math.tan(math.radians(5.0))) < 0.0015
        assert not reply.get("receipt", {}).get("laws")


def test_a_splayed_side_is_levelled_to_stand_on_its_whole_foot(bridge):
    splayed(bridge, 0.0)
    done = bridge.ok("wood_trim", names=["side"], floor=0.0)
    entry = done["levelled"][0]
    assert abs(world("side")[:, 2].min()) < 1e-5
    assert entry["foot_area"] > 0.3 * 0.02 * 0.9


def test_a_part_above_the_floor_is_extended_down_to_it(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="leg", species="oak", cut="quarter_sawn", start=[0.0, 0.0, 0.012], end=[0.05, 0.0, 0.45], width=0.04, thickness=0.04, up=[1, 0, 0], seed=5)
    done = bridge.ok("wood_trim", names=["leg"], floor=0.0)
    assert abs(world("leg")[:, 2].min()) < 1e-5 and done["levelled"][0]["foot_area"] > 0.04 * 0.04 * 0.85



def test_a_part_cannot_be_fitted_to_itself_or_levelled_when_it_lies_flat_above_the_floor(bridge):
    splayed(bridge, 0.0)
    bridge.refuse("wood_trim", "bad_args", names=["side"], to="side")
    bridge.ok("wood_stock", name="shelf", species="pine", cut="flat_sawn", start=[-0.2, 0.0, 0.3], end=[0.1, 0.0, 0.3], width=0.1, thickness=0.02, up=[0, 0, 1], seed=6)
    reply = bridge.call("wood_trim", names=["shelf"], floor=0.0)
    assert not reply["ok"] and reply["error"]["detail"]["got"]["rise_mm"] > 280.0

if __name__ == "__main__":
    run(globals())
