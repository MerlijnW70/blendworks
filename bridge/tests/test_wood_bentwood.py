import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run


def world(name):
    obj = bpy.data.objects[name]
    return numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def ring(bridge, name, radius=0.19, z=0.44, width=0.03, thickness=0.026):
    around = math.tau * radius
    bridge.ok("wood_stock", name=name, species="beech", cut="riven", start=[-around / 2 - 0.03, 2, 0], end=[around / 2 + 0.03, 2, 0], width=width + 0.003, thickness=thickness + 0.003, seed=2)
    bridge.ok("wood_shave", name=name, shape="rect", width=width, thickness=thickness, edge=0.006, wander=0.0)
    form = [[radius * math.cos(a), radius * math.sin(a), z] for a in numpy.linspace(0, math.tau, 60, endpoint=False)]
    return bridge.ok("wood_bend", name=name, form=form, closed=True, up=[0, 0, 1])


def test_a_closed_bend_makes_a_seamless_ring_and_checks_the_flatwise_radius(bridge):
    bridge.ok("new_scene")
    bent = ring(bridge, "seat_ring")
    points = world("seat_ring")
    radial = numpy.linalg.norm(points[:, :2], axis=1)
    assert bent["closed"] and bent["bend"]["closed"] and bent["bend"]["springback"] == 0.0
    assert abs(radial.min() - (0.19 - 0.015)) < 0.003 and abs(radial.max() - (0.19 + 0.015)) < 0.003
    assert abs(points[:, 2].max() - (0.44 + 0.013)) < 0.002
    short = bridge.call("wood_stock", name="short", species="beech", cut="riven", start=[0, 3, 0], end=[0.5, 3, 0], width=0.03, thickness=0.03)
    assert short["ok"]
    form = [[0.19 * math.cos(a), 0.19 * math.sin(a), 0] for a in numpy.linspace(0, math.tau, 40, endpoint=False)]
    refused = bridge.call("wood_bend", name="short", form=form, closed=True)
    assert not refused["ok"] and "longer blank" in refused["error"]["message"]


def test_screws_and_bolts_drill_their_holes_and_hold_the_parts(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="rail", species="beech", cut="riven", start=[-0.2, 0, 0.1], end=[0.2, 0, 0.1], width=0.03, thickness=0.03, seed=1)
    bridge.ok("wood_stock", name="post", species="beech", cut="riven", start=[0, 0.03, 0], end=[0, 0.03, 0.3], width=0.03, thickness=0.03, seed=2)
    volume = bridge.ok("wood_shave", name="post", shape="round", width=0.028, thickness=0.028, wander=0.0)["volume"]
    screw = bridge.ok("wood_fasten", name="screw", kind="screw", parts=["rail", "post"], point=[0, -0.015, 0.1], direction=[0, 1, 0], size="#8", head="round")
    assert 0.03 < screw["length"] < 0.03 + 0.028, screw
    assert bpy.data.objects["screw"].data.materials[0].name.startswith("hardware_")
    head = world("screw")
    assert head[:, 1].min() < -0.015 and head[:, 1].max() <= 0.015 + 0.03 + 0.028
    bolt = bridge.ok("wood_fasten", name="bolt", kind="bolt", parts=["rail", "post"], point=[0, -0.015, 0.09], direction=[0, 1, 0], size="M6")
    assert abs(bolt["grip"] - (0.03 + 0.028)) < 0.004, bolt
    nut = world("bolt_nut")
    assert nut[:, 1].min() >= 0.03 + 0.014 - 0.001, "the nut sits on the far side of the post"
    assembled = bridge.ok("wood_assemble", name="frame", names=["rail", "post"])
    assert {"screw", "bolt", "bolt_nut", "bolt_washer"} <= set(assembled["names"])
    wrong = bridge.call("wood_fasten", name="wrong", kind="screw", parts=["rail"], point=[0, -0.015, 0.1], direction=[0, 1, 0], size="M6")
    assert not wrong["ok"]


def test_seven_step_caning_drills_a_hole_ring_and_weaves_seven_passes(bridge):
    bridge.ok("new_scene")
    ring(bridge, "seat")
    caned = bridge.ok("wood_weave", name="cane", ring="seat", material="cane", pattern="seven_step", pitch=0.0127, years=0.0)
    assert caned["holes"] == round(math.tau * 0.19 / 0.0127) and caned["strand_width"] == 0.00225
    assert len(caned["strands"]) == 7
    top = 0.44 + 0.013
    for name in caned["strands"][:6]:
        points = world(name)
        inside = points[numpy.linalg.norm(points[:, :2], axis=1) < 0.15]
        assert inside[:, 2].min() > top - 0.001 and inside[:, 2].max() < top + 0.008, name
    diagonal = world("cane_pass5")
    assert numpy.ptp(diagonal[numpy.linalg.norm(diagonal[:, :2], axis=1) < 0.1][:, 2]) > 0.002, "diagonals weave over and under the pairs"
    bridge.ok("new_scene")
    ring(bridge, "old")
    old = bridge.ok("wood_weave", name="oldcane", ring="old", material="cane", pattern="seven_step", years=60.0)
    assert old["sag"] > 0.01


def test_stain_darkens_the_wood_and_wear_cuts_through_it(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="a", species="beech", cut="riven", start=[0, 0, 0], end=[0.3, 0, 0], width=0.03, thickness=0.03)
    plain = bridge.ok("wood_finish", names=["a"], finish="lacquer")
    stained = bridge.ok("wood_finish", names=["a"], finish="lacquer", stain="walnut")
    assert "stain" not in plain and stained["stain"]["name"] == "walnut"
    light = bpy.data.materials[plain["materials"]["a"]].diffuse_color
    dark = bpy.data.materials[stained["materials"]["a"]].diffuse_color
    assert sum(dark[:3]) < 0.7 * sum(light[:3])


if __name__ == "__main__":
    run(globals())
