import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run

from blendworks_bridge.packs.modelling.mesh_laws import mesh_laws
from blendworks_bridge.packs.products.prop_checks import Solid

TOLERANCE = 0.0005


def world(name):
    obj = bpy.data.objects[name]
    return numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def inside(name, point):
    return Solid(bpy.data.objects[name]).depth(point) < 0.0


def corner(bridge, species="cherry", side_end=-0.0925):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="front", species=species, cut="flat_sawn", start=[0.0, -0.1, 0.06], end=[0.0, 0.1, 0.06], width=0.12, thickness=0.015, up=[1, 0, 0], seed=1)
    bridge.ok("wood_stock", name="side", species=species, cut="flat_sawn", start=[0.3, side_end, 0.06], end=[0.004, side_end, 0.06], width=0.12, thickness=0.015, up=[0, 1, 0], seed=2)


def clean(reply, *names):
    assert not reply.get("receipt", {}).get("laws"), reply["receipt"]["laws"]
    for name in names:
        assert mesh_laws(bpy.data.objects[name].data)["degenerate_faces"] == 0, name


def recorded(name, kind):
    return any(entry.startswith(f"{kind}:") for entry in str(bpy.data.objects[name].get("wood_joints", "")).split(";"))


def test_a_through_dovetail_cuts_tails_on_the_member_and_pins_in_the_host_flush_with_its_face(bridge):
    corner(bridge)
    reply = bridge.call("wood_joint", kind="dovetail", host="front", member="side", end="end")
    assert reply["ok"], reply.get("error")
    done = reply["result"]
    assert done["style"] == "through" and done["slope"] == "1:8" and done["tails"] >= 2
    assert done["fit"]["penetration"] <= TOLERANCE and (done["fit"]["gap"] or 0.0) <= TOLERANCE
    assert abs(world("side")[:, 0].min() - world("front")[:, 0].min()) < 0.001
    assert recorded("front", "dovetail") and recorded("side", "dovetail")
    pin_line = done["tail_wide"] / 2.0
    across = numpy.linspace(0.0, 0.12, 241) + 0.0
    probe = [(-0.004, -0.0925, z) for z in across]
    owners = {("front" if inside("front", point) else "side" if inside("side", point) else None) for point in probe}
    assert {"front", "side"} <= owners and pin_line > 0.0
    clean(reply, "front", "side")


def test_dovetails_slope_one_in_six_in_softwood_and_the_tails_widen_toward_the_end(bridge):
    corner(bridge, species="pine")
    done = bridge.ok("wood_joint", kind="dovetail", host="front", member="side", end="end", tails=3)
    assert done["slope"] == "1:6" and done["tails"] == 3
    assert abs((done["tail_wide"] - done["tail_narrow"]) / 2.0 - done["tail_length"] / 6.0) < 1e-4
    flanks = flank_slopes(bpy.data.objects["side"])
    sloped = [(slope, toward) for slope, toward in flanks if abs(abs(slope) - 1.0 / 6.0) < 0.01]
    assert len(sloped) >= 2 * done["tails"] and all(toward > 0.0 for _, toward in sloped), flanks


def flank_slopes(obj):
    found = []
    for polygon in obj.data.polygons:
        normal, centre = polygon.normal, obj.matrix_world @ polygon.center
        if -0.0075 < centre.x < 0.0075 and abs(normal.y) < 0.1 and abs(normal.z) > 0.5 and abs(normal.x) > 0.02 and polygon.area > 1e-6:
            found.append((normal.x / normal.z, normal.x))
    return found


def test_a_half_blind_dovetail_leaves_the_lap_whole_on_the_hosts_face(bridge):
    corner(bridge)
    reply = bridge.call("wood_joint", kind="dovetail", host="front", member="side", end="end", style="half_blind", lap=0.004)
    assert reply["ok"], reply.get("error")
    done = reply["result"]
    assert done["style"] == "half_blind" and abs(done["lap"] - 0.004) < 1e-9
    assert world("side")[:, 0].min() > world("front")[:, 0].min() + 0.0035
    face = [(-0.006, y, z) for y in (-0.098, -0.094, -0.09) for z in (0.02, 0.06, 0.1)]
    assert all(inside("front", point) for point in face)
    assert done["fit"]["penetration"] <= TOLERANCE
    clean(reply, "front", "side")


def test_a_dovetail_refuses_more_tails_than_the_slope_leaves_room_for(bridge):
    corner(bridge)
    reply = bridge.call("wood_joint", kind="dovetail", host="front", member="side", end="end", tails=12, slope=4.0)
    assert not reply["ok"] and reply["error"]["detail"]["at"] == "tails"


def shelf(bridge, start_x=0.012, width=0.24):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="side", species="pine", cut="flat_sawn", start=[0.0, 0.0, 0.0], end=[0.0, 0.0, 0.8], width=0.25, thickness=0.02, up=[1, 0, 0], seed=3)
    bridge.ok("wood_stock", name="shelf", species="pine", cut="flat_sawn", start=[start_x, 0.0, 0.4], end=[0.5, 0.0, 0.4], width=width, thickness=0.018, up=[0, 0, 1], seed=4)


def test_a_through_housing_lets_the_shelf_in_by_the_depth_and_runs_out_at_both_edges(bridge):
    shelf(bridge, width=0.2)
    reply = bridge.call("wood_joint", kind="housing", host="side", member="shelf", end="start", depth=0.006)
    assert reply["ok"], reply.get("error")
    done = reply["result"]
    assert abs(world("shelf")[:, 0].min() - (0.01 - 0.006)) < 0.0012
    assert done["fit"]["penetration"] <= TOLERANCE and (done["fit"]["gap"] or 0.0) <= TOLERANCE
    for y in (-0.12, 0.12):
        assert not inside("side", (0.007, y, 0.4)), y
    assert inside("side", (0.007, 0.0, 0.43))
    assert recorded("side", "housing")
    clean(reply, "side", "shelf")


def test_a_stopped_housing_keeps_the_front_edge_whole_and_notches_the_shelf(bridge):
    shelf(bridge)
    reply = bridge.call("wood_joint", kind="housing", host="side", member="shelf", end="start", style="stopped", depth=0.006, stop=0.015)
    assert reply["ok"], reply.get("error")
    done = reply["result"]
    assert done["style"] == "stopped" and done["front"][1] < 0.0
    assert inside("side", (0.008, -0.118, 0.4))
    assert not inside("shelf", (0.008, -0.118, 0.4)) and inside("shelf", (0.008, 0.0, 0.4))
    assert done["fit"]["penetration"] <= TOLERANCE
    clean(reply, "side", "shelf")


def frame_and_panel(bridge, panel_z=0.08):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="rail", species="oak", cut="quarter_sawn", start=[-0.3, 0.0, 0.0], end=[0.3, 0.0, 0.0], width=0.08, thickness=0.02, up=[0, 1, 0], seed=5)
    bridge.ok("wood_stock", name="panel", species="oak", cut="quarter_sawn", start=[-0.25, 0.0, panel_z], end=[0.25, 0.0, panel_z], width=0.12, thickness=0.006, up=[0, 1, 0], seed=6)


def test_a_panel_floats_in_its_groove_short_of_the_bottom(bridge):
    frame_and_panel(bridge)
    reply = bridge.call("wood_joint", kind="groove", host="rail", member="panel", depth=0.01, gap=0.002)
    assert reply["ok"], reply.get("error")
    done = reply["result"]
    top = world("rail")[:, 2].max()
    edge = world("panel")[:, 2].min()
    assert abs(edge - (top - 0.008)) < 0.0015
    assert not inside("rail", (0.0, 0.0, edge - 0.001)) and not inside("panel", (0.0, 0.0, edge - 0.001))
    assert inside("rail", (0.0, 0.0, edge - 0.003)) and inside("rail", (0.0, 0.008, edge + 0.003))
    assert done["fit"][0]["penetration"] <= TOLERANCE and (done["fit"][0]["gap"] or 0.0) <= TOLERANCE
    assert recorded("rail", "groove")
    clean(reply, "rail", "panel")


def test_a_panel_short_of_its_groove_is_extended_into_it(bridge):
    frame_and_panel(bridge, panel_z=0.105)
    done = bridge.ok("wood_joint", kind="groove", host="rail", member="panel", depth=0.01, gap=0.002)
    assert abs(world("panel")[:, 2].min() - (world("rail")[:, 2].max() - 0.008)) < 0.0015 and done["fit"][0]["penetration"] <= TOLERANCE


def test_a_groove_in_a_dovetailed_corner_never_opens_on_the_outside(bridge):
    corner(bridge)
    bridge.ok("wood_joint", kind="dovetail", host="front", member="side", end="end", tails=3)
    bridge.ok("wood_stock", name="panel", species="cherry", cut="flat_sawn", start=[0.012, -0.05, 0.03], end=[0.25, -0.05, 0.03], width=0.09, thickness=0.006, up=[0, 0, 1], seed=7)
    for host in ("side", "front"):
        reply = bridge.call("wood_joint", kind="groove", host=host, member="panel", depth=0.006)
        assert reply["ok"], reply.get("error")
    for x in numpy.linspace(-0.005, 0.004, 19):
        point = (float(x), -0.0925, 0.03)
        assert inside("front", point) or inside("side", point), point
    for y in numpy.linspace(-0.099, -0.086, 14):
        point = (-0.0045, float(y), 0.03)
        assert inside("front", point) or inside("side", point), point
    assert reply["result"]["fit"][0]["penetration"] <= TOLERANCE

def test_a_rebate_opens_on_the_face_the_panel_lies_against(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="rail", species="oak", cut="quarter_sawn", start=[-0.3, 0.0, 0.0], end=[0.3, 0.0, 0.0], width=0.08, thickness=0.02, up=[0, 1, 0], seed=5)
    bridge.ok("wood_stock", name="panel", species="oak", cut="quarter_sawn", start=[-0.25, 0.006, 0.08], end=[0.25, 0.006, 0.08], width=0.12, thickness=0.006, up=[0, 1, 0], seed=6)
    reply = bridge.call("wood_joint", kind="rebate", host="rail", member="panel", depth=0.01, gap=0.0)
    assert reply["ok"], reply.get("error")
    top = world("rail")[:, 2].max()
    assert not inside("rail", (0.0, 0.0095, top - 0.004)) and inside("rail", (0.0, -0.006, top - 0.004))
    assert reply["result"]["fit"][0]["penetration"] <= TOLERANCE
    clean(reply, "rail", "panel")



def test_a_dovetailed_box_with_a_grooved_bottom_and_two_hinges_builds_without_flaws(bridge):
    bridge.ok("new_scene")
    boards = (("front", [-0.15, -0.1, 0.06], [0.15, -0.1, 0.06], [0, 1, 0]), ("back", [-0.15, 0.1, 0.06], [0.15, 0.1, 0.06], [0, 1, 0]),
              ("left", [-0.1425, 0.1, 0.06], [-0.1425, -0.1, 0.06], [1, 0, 0]), ("right", [0.1425, 0.1, 0.06], [0.1425, -0.1, 0.06], [1, 0, 0]))
    for seed, (name, start, end, up) in enumerate(boards):
        bridge.ok("wood_stock", name=name, species="cherry", cut="flat_sawn", start=start, end=end, width=0.12, thickness=0.015, up=up, seed=seed)
    replies = []
    for side in ("left", "right"):
        replies.append(bridge.call("wood_joint", kind="dovetail", host="back", member=side, end="start"))
        replies.append(bridge.call("wood_joint", kind="dovetail", host="front", member=side, end="end"))
    bridge.ok("wood_stock", name="bottom", species="cherry", cut="flat_sawn", start=[-0.13, 0.0, 0.03], end=[0.13, 0.0, 0.03], width=0.18, thickness=0.006, up=[0, 0, 1], seed=5)
    for host in ("front", "back", "left", "right"):
        replies.append(bridge.call("wood_joint", kind="groove", host=host, member="bottom", depth=0.006))
    bridge.ok("wood_stock", name="lid", species="cherry", cut="flat_sawn", start=[-0.15, 0.0, 0.1285], end=[0.15, 0.0, 0.1285], width=0.215, thickness=0.017, up=[0, 0, 1], seed=6)
    for name, x in (("hinge_l", -0.08), ("hinge_r", 0.08)):
        replies.append(bridge.call("wood_fasten", name=name, kind="hinge", parts=["back", "lid"], point=[x, 0.1075, 0.12], direction=[1, 0, 0], hinge="38mm"))
    for index, reply in enumerate(replies):
        assert reply["ok"], (index, reply.get("error"))
        assert not reply.get("receipt", {}).get("laws"), (index, reply["receipt"]["laws"])
    for name in ("front", "back", "left", "right", "bottom", "lid"):
        assert mesh_laws(bpy.data.objects[name].data)["degenerate_faces"] == 0, name
    for index, reply in enumerate(replies):
        fits = reply["result"]["fit"]
        for fit in (fits if isinstance(fits, list) else fits.values() if "gap" not in fits else [fits]):
            assert fit["penetration"] <= TOLERANCE and (fit["gap"] or 0.0) <= TOLERANCE, (index, fits)

if __name__ == "__main__":
    run(globals())
