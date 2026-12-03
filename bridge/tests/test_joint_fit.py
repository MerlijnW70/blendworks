import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run

from blendworks_bridge.packs.modelling.mesh_laws import mesh_laws


def world(name):
    obj = bpy.data.objects[name]
    return numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def bookcase(bridge, shelf_start=-0.39):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="side", species="oak", cut="quarter_sawn", start=[-0.4, 0.0, 0.0], end=[-0.4, 0.0, 1.0], width=0.3, thickness=0.02, up=[1, 0, 0])
    bridge.ok("wood_stock", name="shelf", species="oak", cut="quarter_sawn", start=[shelf_start, 0.0, 0.5], end=[0.39, 0.0, 0.5], width=0.28, thickness=0.02, up=[0, 0, 1])


def refusal(bridge, **args):
    reply = bridge.call("wood_joint", **args)
    assert not reply["ok"], reply.get("result")
    return reply["error"]["detail"]


def test_the_old_square_tenon_names_are_refused_with_the_new_ones_named(bridge):
    bookcase(bridge)
    detail = refusal(bridge, kind="square", host="side", member="shelf", end="start", diameter=0.22, thickness=0.012, depth=0.012)
    assert detail["code"] == "argument" and detail["at"] == "args.thickness" and "across_thickness" in detail["hint"]
    detail = refusal(bridge, kind="square", host="side", member="shelf", end="start", diameter=0.22, depth=0.012)
    assert detail["at"] == "args.diameter" and "across_width" in detail["hint"]


def test_a_tenon_taller_than_its_shelf_is_refused_not_reported_as_a_perfect_fit(bridge):
    bookcase(bridge)
    detail = refusal(bridge, kind="square", host="side", member="shelf", end="start", across_width=0.012, across_thickness=0.22, depth=0.012)
    assert detail["code"] == "constraint" and detail["at"] == "across_thickness" and detail["got"] == {"across_thickness": 0.22}
    assert detail["required"].startswith("across_thickness at most 20.") and "shelf" in detail["hint"]


def test_a_square_tenon_runs_along_the_members_own_width_and_thickness(bridge):
    bookcase(bridge)
    done = bridge.ok("wood_joint", kind="square", host="side", member="shelf", end="start", across_width=0.22, across_thickness=0.008, depth=0.012)
    assert numpy.allclose(numpy.abs(done["width_along"]), [0, 1, 0], atol=1e-6) and numpy.allclose(numpy.abs(done["thickness_along"]), [0, 0, 1], atol=1e-6)
    points = world("shelf")
    inside = points[points[:, 0] < -0.391]
    assert len(inside) and inside[:, 0].min() < -0.4 and numpy.ptp(inside[:, 2]) < 0.0081 and numpy.ptp(inside[:, 1]) > 0.2
    assert done["fit"]["penetration"] <= 0.0005


def test_a_shelf_that_stops_short_of_the_side_is_refused_with_how_far(bridge):
    bookcase(bridge, shelf_start=-0.378)
    detail = refusal(bridge, kind="square", host="side", member="shelf", end="start", across_width=0.22, across_thickness=0.008, depth=0.012)
    assert detail["code"] == "constraint" and abs(detail["got"]["gap_mm"] - 12.0) < 0.5 and "attach" in detail["hint"]


def test_a_shelf_housed_to_the_sides_front_edge_is_a_through_housing_not_a_breakout(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="side", species="oak", cut="quarter_sawn", start=[-0.4, 0.0, 0.0], end=[-0.4, 0.0, 1.0], width=0.28, thickness=0.02, up=[1, 0, 0])
    bridge.ok("wood_stock", name="shelf", species="oak", cut="quarter_sawn", start=[-0.39, 0.0, 0.5], end=[0.39, 0.0, 0.5], width=0.3, thickness=0.02, up=[0, 0, 1])
    done = bridge.ok("wood_joint", kind="square", host="side", member="shelf", end="start", across_width=0.29, across_thickness=0.008, depth=0.012)
    assert "warnings" not in done and done["through_housing"][0]["along"] == "across_width", done


def test_a_member_cut_again_after_its_old_one_was_deleted_finds_the_socket_filled(bridge):
    bench(bridge)
    bridge.ok("wood_joint", kind="round", host="leg_l", member="stretcher", end="start", diameter=0.024, through=True, wedge=True)
    bridge.ok("delete", names=["stretcher", "stretcher_wedge"])
    bridge.ok("wood_stock", name="stretcher", species="oak", cut="riven", start=[-0.32, 0.0, 0.15], end=[0.32, 0.0, 0.15], width=0.04, thickness=0.04)
    bridge.ok("wood_turn", name="stretcher", profile="cylinder", diameter=0.036, seed=2)
    again = bridge.ok("wood_joint", kind="round", host="leg_l", member="stretcher", end="start", diameter=0.024, through=True)
    assert again["refilled"][0]["refilled"] == "stretcher" and again["fit"]["penetration"] <= 0.0005
    assert bpy.data.objects["leg_l"]["wood_joints"].count(":stretcher:") == 1


def bench(bridge):
    bridge.ok("new_scene")
    for name, x in (("leg_l", -0.3), ("leg_r", 0.3)):
        bridge.ok("wood_stock", name=name, species="oak", cut="quarter_sawn", start=[x, 0.0, 0.0], end=[x, 0.0, 0.45], width=0.12, thickness=0.04, up=[1, 0, 0])
    bridge.ok("wood_stock", name="stretcher", species="oak", cut="riven", start=[-0.32, 0.0, 0.15], end=[0.32, 0.0, 0.15], width=0.04, thickness=0.04)
    bridge.ok("wood_turn", name="stretcher", profile="cylinder", diameter=0.036, seed=2)


def test_a_second_wedge_on_one_member_gets_its_own_name(bridge):
    bench(bridge)
    first = bridge.ok("wood_joint", kind="round", host="leg_l", member="stretcher", end="start", diameter=0.024, through=True, wedge=True)
    second = bridge.ok("wood_joint", kind="round", host="leg_r", member="stretcher", end="end", diameter=0.024, through=True, wedge=True)
    assert (first["wedge"]["name"], second["wedge"]["name"]) == ("stretcher_wedge", "stretcher_leg_r_wedge")
    assert all(name in bpy.data.objects for name in ("stretcher_wedge", "stretcher_leg_r_wedge"))
    assert bpy.data.objects["stretcher"]["wood_wedge"] == "stretcher_wedge;stretcher_leg_r_wedge"
    assert world("stretcher_wedge")[:, 0].max() < -0.25 and world("stretcher_leg_r_wedge")[:, 0].min() > 0.25


def test_zero_area_faces_in_a_woven_seat_are_named_in_the_receipt(bridge):
    bridge.ok("new_scene")
    corners = {"fl": (-0.22, -0.19), "fr": (0.22, -0.19), "br": (0.17, 0.19), "bl": (-0.17, 0.19)}
    for name, (a, b, z) in {"front": ("fl", "fr", 0.42), "right": ("fr", "br", 0.40), "back": ("br", "bl", 0.42), "left": ("bl", "fl", 0.40)}.items():
        (xa, ya), (xb, yb) = corners[a], corners[b]
        bridge.ok("wood_stock", name=f"rail_{name}", species="hickory", cut="riven", start=[xa, ya, z], end=[xb, yb, z], width=0.028, thickness=0.028)
    reply = bridge.call("wood_weave", name="seat", rails=["rail_front", "rail_right", "rail_back", "rail_left"], material="tape", pattern="twill", years=0)
    assert reply["ok"], reply
    warned = {warning["at"]: warning for warning in reply["receipt"].get("laws", [])}
    flawed = {obj.name for obj in bpy.data.objects if obj.type == "MESH" and not obj.name.startswith("rail_") and mesh_laws(obj.data)["degenerate_faces"]}
    assert set(warned) <= flawed and len(warned) == min(len(flawed), 20)
    for warning in warned.values():
        assert warning["got"]["non_degenerate"] > 0 and "area" in warning["required"]["non_degenerate"]


if __name__ == "__main__":
    run(globals())
