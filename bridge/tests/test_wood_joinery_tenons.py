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

TOLERANCE = 0.0005


def world(name):
    obj = bpy.data.objects[name]
    return numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def fit(a, b):
    gap, deepest = pair_fit(Solid(bpy.data.objects[a]), Solid(bpy.data.objects[b]))
    return gap or 0.0, deepest


def trestle(bridge, end_x=0.025):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="post", species="oak", cut="quarter_sawn", start=[0.0, 0.0, 0.0], end=[0.0, 0.0, 0.7], width=0.08, thickness=0.05, up=[1, 0, 0], seed=30)
    bridge.ok("wood_stock", name="stretcher", species="oak", cut="quarter_sawn", start=[0.6, 0.0, 0.3], end=[end_x, 0.0, 0.3], width=0.07, thickness=0.03, up=[0, 1, 0], seed=31)


def test_a_through_tenon_stands_proud_by_the_projection_asked(bridge):
    trestle(bridge)
    done = bridge.ok("wood_joint", kind="square", host="post", member="stretcher", end="end", through=True, projection=0.012, across_width=0.05, across_thickness=0.012)
    far = world("post")[:, 0].min()
    assert abs(world("stretcher")[:, 0].min() - (far - 0.012)) < 0.0015
    assert done["fit"]["penetration"] <= TOLERANCE


def test_a_tusk_tenon_takes_a_tapered_key_bearing_on_the_far_face(bridge):
    trestle(bridge, end_x=0.027)
    reply = bridge.call("wood_joint", kind="square", host="post", member="stretcher", end="end", through=True, key=True, fit=True, across_width=0.05,
                        across_thickness=0.012)
    assert reply["ok"], reply.get("error")
    key = reply["result"]["key"]
    assert key["taper"] == "1:8" and abs(world("stretcher")[:, 0].min() - (world("post")[:, 0].min() - key["projection"])) < 0.003
    path = frame_of(bpy.data.objects[key["name"]])["path"]
    assert abs((Vector(path[-1]) - Vector(path[0])).normalized().z) > 0.99
    points = world(key["name"])
    widths = [numpy.ptp(points[numpy.abs(points[:, 2] - z) < 0.002][:, 0]) for z in (points[:, 2].min() + 0.001, points[:, 2].max() - 0.001)]
    assert widths[1] > widths[0] + 0.005
    gap, deepest = fit("post", key["name"])
    assert gap <= TOLERANCE and deepest <= TOLERANCE
    gap, deepest = fit("stretcher", key["name"])
    assert gap <= TOLERANCE and deepest <= TOLERANCE
    assert not reply.get("receipt", {}).get("laws")


def test_a_drawbored_peg_bends_through_a_hole_bored_nearer_the_shoulder(bridge):
    trestle(bridge, end_x=0.026)
    reply = bridge.call("wood_joint", kind="square", host="post", member="stretcher", end="end", depth=0.035, across_width=0.05, across_thickness=0.012,
                        drawbore=True, offset=0.0025, fit=True)
    assert reply["ok"], reply.get("error")
    peg = reply["result"]["drawbore"]
    path = [Vector(point) for point in frame_of(bpy.data.objects[peg["name"]])["path"]]
    outer, middle = (path[0].x + path[-1].x) / 2.0, (path[2].x + path[3].x) / 2.0
    assert abs((middle - outer) - 0.0025) < 1e-6
    for part in ("post", "stretcher"):
        gap, deepest = fit(part, peg["name"])
        assert deepest <= TOLERANCE, part
    assert f"peg:stretcher:{peg['name']}" in bpy.data.objects["stretcher"]["wood_joints"]



def test_a_drawbore_peg_crosses_the_post_not_along_it_when_the_rail_lies_flat(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="post", species="oak", cut="quarter_sawn", start=[0.0, 0.0, 0.0], end=[0.0, 0.0, 0.7], width=0.08, thickness=0.08, up=[1, 0, 0], seed=30)
    bridge.ok("wood_stock", name="rail", species="oak", cut="quarter_sawn", start=[0.6, 0.0, 0.3], end=[0.041, 0.0, 0.3], width=0.1, thickness=0.04, up=[0, 0, 1], seed=31)
    done = bridge.ok("wood_joint", kind="square", host="post", member="rail", end="end", depth=0.05, across_width=0.07, across_thickness=0.012, drawbore=True, fit=True)
    peg = world(done["drawbore"]["name"])
    assert numpy.ptp(peg[:, 2]) < 0.012 and 0.075 < numpy.ptp(peg[:, 1]) < 0.09, (numpy.ptp(peg, axis=0), done["drawbore"])
    gap, deepest = fit("post", done["drawbore"]["name"])
    assert deepest <= TOLERANCE

def test_options_that_need_a_through_square_tenon_are_refused_without_one(bridge):
    trestle(bridge)
    for args in ({"key": True}, {"projection": 0.01}, {"drawbore": True, "kind": "round"}):
        reply = bridge.call("wood_joint", **dict({"kind": "square", "host": "post", "member": "stretcher", "end": "end"}, **args))
        assert not reply["ok"], args


def rough_leg(bridge, seed):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="leg", species="oak", cut="riven", start=[0.0, 0.0, 0.0], end=[0.0, 0.0, 0.8], width=0.07, thickness=0.07, seed=seed)
    bridge.ok("wood_shave", name="leg", shape="rect", rough=1.0, seed=seed, wander=2.0)
    bridge.ok("wood_stock", name="rail", species="oak", cut="riven", start=[0.6, 0.0, 0.5], end=[0.04, 0.0, 0.5], width=0.05, thickness=0.03, seed=seed + 1)
    bridge.ok("wood_shave", name="rail", shape="rect", rough=1.0, seed=seed + 1)


def test_a_shouldered_tenon_into_a_hand_irregular_leg_is_cut_to_fit_and_left_clean(bridge):
    for seed in range(3):
        rough_leg(bridge, seed)
        leg = bpy.data.objects["leg"]
        before = {tuple(numpy.round(leg.matrix_world @ vertex.co, 6)) for vertex in leg.data.vertices if abs((leg.matrix_world @ vertex.co).z - 0.5) > 0.1}
        uv_before = len(leg.data.uv_layers)
        reply = bridge.call("wood_joint", kind="square", host="leg", member="rail", end="end", depth=0.03, across_width=0.035, across_thickness=0.01, fit=True)
        assert reply["ok"], (seed, reply.get("error"))
        assert reply["result"]["fit"]["penetration"] <= TOLERANCE and (reply["result"]["fit"]["gap"] or 0.0) <= TOLERANCE
        assert not reply.get("receipt", {}).get("laws"), reply["receipt"]["laws"]
        for name in ("leg", "rail"):
            assert mesh_laws(bpy.data.objects[name].data)["degenerate_faces"] == 0, (seed, name)
        after = {tuple(numpy.round(leg.matrix_world @ vertex.co, 6)) for vertex in leg.data.vertices if abs((leg.matrix_world @ vertex.co).z - 0.5) > 0.1}
        assert before == after and len(leg.data.uv_layers) == uv_before


def test_without_fit_a_short_rail_into_a_hand_irregular_leg_is_still_refused(bridge):
    rough_leg(bridge, 0)
    reply = bridge.call("wood_joint", kind="square", host="leg", member="rail", end="end", depth=0.03, across_width=0.035, across_thickness=0.01)
    assert not reply["ok"] and "short" in reply["error"]["message"]


if __name__ == "__main__":
    run(globals())
