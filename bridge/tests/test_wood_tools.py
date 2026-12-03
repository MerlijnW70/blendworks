import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run


def attribute(name, key):
    data = bpy.data.objects[name].data.attributes[key].data
    if hasattr(data[0], "vector"):
        return numpy.array([tuple(item.vector) for item in data])
    return numpy.array([item.value for item in data])


def world(name):
    obj = bpy.data.objects[name]
    return numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def test_the_cut_puts_the_pith_where_the_sawyer_leaves_it(bridge):
    bridge.ok("new_scene")
    flat = bridge.ok("wood_stock", name="flat", species="elm", cut="flat_sawn", start=[-0.3, 0, 0], end=[0.3, 0, 0], width=0.3, thickness=0.04, up=[0, 0, 1], seed=2)
    quarter = bridge.ok("wood_stock", name="quarter", species="oak", cut="quarter_sawn", start=[-0.3, 1, 0], end=[0.3, 1, 0], width=0.12, thickness=0.025, up=[0, 0, 1], seed=2)
    assert flat["grain"]["pith_offset"][1] < -0.02 and abs(flat["grain"]["pith_offset"][0]) < 0.3 * 0.3, flat["grain"]
    assert quarter["grain"]["pith_offset"][0] < -0.06 and abs(quarter["grain"]["pith_offset"][1]) < 0.025, quarter["grain"]
    assert abs(flat["grain"]["along"][0]) > 0.999 and flat["closed"]
    fibres = attribute("flat", "fibre")
    assert numpy.all(numpy.abs(fibres[:, 0]) > 0.999)


def test_turning_and_bending_keep_the_grain_along_the_part(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="spindle", species="ash", cut="riven", start=[0, 0, 0], end=[0, 0, 0.5], width=0.03, thickness=0.03, seed=1)
    turned = bridge.ok("wood_turn", name="spindle", profile="spindle", diameter=0.024, seed=1)
    assert turned["closed"] and turned["lathe_ridges"]["pitch"] > 0
    assert numpy.all(numpy.abs(attribute("spindle", "fibre")[:, 2]) > 0.999)
    bridge.ok("wood_stock", name="hoop", species="ash", cut="riven", start=[-0.5, 0, 0], end=[0.5, 0, 0], width=0.025, thickness=0.02, seed=3)
    bridge.ok("wood_shave", name="hoop", shape="round", width=0.022, thickness=0.018, seed=3)
    form = [[0.25 * numpy.cos(a), 0.0, 0.25 * numpy.sin(a)] for a in numpy.linspace(0.0, numpy.pi, 40)]
    bent = bridge.ok("wood_bend", name="hoop", form=form)
    assert bent["closed"] and 0.0 < bent["bend"]["largest_offset_from_form"] < 0.01, bent["bend"]
    points, fibres = world("hoop"), attribute("hoop", "fibre")
    radial = points[:, [0, 2]] / numpy.linalg.norm(points[:, [0, 2]], axis=1)[:, None]
    assert numpy.mean(numpy.abs(numpy.sum(radial * fibres[:, [0, 2]], axis=1))) < 0.1
    tight = bridge.call("wood_stock", name="tight", species="oak", cut="riven", start=[0, 2, 0], end=[0.2, 2, 0], width=0.05, thickness=0.05, seed=4)
    assert tight["ok"]
    refused = bridge.call("wood_bend", name="tight", form=[[0.02 * numpy.cos(a), 2.0, 0.02 * numpy.sin(a)] for a in numpy.linspace(0.0, numpy.pi, 20)])
    assert not refused["ok"] and "breaks below a radius" in refused["error"]["message"]


def test_a_wedged_through_tenon_fills_its_reamed_socket_flush(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="slab", species="elm", cut="flat_sawn", start=[-0.2, 0, 0.3], end=[0.2, 0, 0.3], width=0.3, thickness=0.05, up=[0, 0, 1], seed=5)
    bridge.ok("wood_stock", name="post", species="beech", cut="riven", start=[0.02, 0.01, 0.0], end=[0.0, 0.0, 0.36], width=0.045, thickness=0.045, seed=5)
    bridge.ok("wood_turn", name="post", profile="vase_ring_taper", diameter=0.042, seed=5)
    joint = bridge.ok("wood_joint", kind="tapered", host="slab", member="post", end="end", through=True, wedge=True, wedge_species="oak", taper=6.0)
    assert joint["fit"]["penetration"] < 3e-4 and (joint["fit"]["gap"] or 0.0) < 1e-4, joint["fit"]
    assert joint["end_diameter"] < joint["tenon_diameter"], joint
    spread = numpy.array(joint["wedge"]["spreads_along"])
    assert abs(spread[0]) > 0.95, spread
    top = world("post")[:, 2].max()
    assert top < 0.325 + 1e-3, top
    assert world("post_wedge")[:, 2].max() < 0.325 + 1e-3
    blind = bridge.call("wood_joint", kind="round", host="slab", member="post", end="start", depth=0.2)
    assert not blind["ok"]


def test_a_carved_seat_is_hollowed_to_depth_with_tool_facets(bridge):
    bridge.ok("new_scene")
    outline = [[0.25 * numpy.cos(a), 0.2 * numpy.sin(a)] for a in numpy.linspace(0.0, 2 * numpy.pi, 48, endpoint=False)]
    bridge.ok("wood_stock", name="seat", species="elm", cut="flat_sawn", start=[-0.27, 0, 0.42], end=[0.27, 0, 0.42], width=0.42, thickness=0.046, up=[0, 0, 1], seed=1)
    bridge.ok("wood_saw", name="seat", outline=outline)
    flat_top = world("seat")[:, 2].max()
    carved = bridge.ok("wood_carve", name="seat", depth=0.02, tool="travisher", seed=1)
    points = world("seat")
    middle = points[(numpy.abs(points[:, 0] - 0.064) < 0.02) & (numpy.abs(points[:, 1] - 0.04) < 0.03)]
    assert carved["closed"] and 0.012 < flat_top - middle[:, 2].min() < 0.03, flat_top - middle[:, 2].min()
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="seat", species="elm", cut="flat_sawn", start=[-0.27, 0, 0.42], end=[0.27, 0, 0.42], width=0.42, thickness=0.046, up=[0, 0, 1], seed=1)
    bridge.ok("wood_saw", name="seat", outline=outline)
    bridge.ok("wood_carve", name="seat", depth=0.02, tool="scraper", seed=1)
    smooth = world("seat")
    assert numpy.abs(smooth[:, 2] - points[:, 2]).max() > 1e-4


def test_age_wears_only_where_use_and_light_reach(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="rail", species="ash", cut="riven", start=[-0.4, 0, 0.7], end=[0.4, 0, 0.7], width=0.04, thickness=0.03, seed=2)
    bridge.ok("wood_finish", names=["rail"], finish="oil")
    report = bridge.ok("wood_age", names=["rail"], years=30, dents=False, light={"share": 0.3},
                       contacts=[{"kind": "hand", "point": [0.35, 0, 0.72], "radius": 0.04, "per_day": 10}])
    points, wear, grime = world("rail"), attribute("rail", "wear"), attribute("rail", "grime")
    near, far = points[:, 0] > 0.3, points[:, 0] < -0.2
    assert grime[near].max() > 0.5 and grime[far].max() < 0.01, (grime[near].max(), grime[far].max())
    assert wear[far].max() < 0.01 and report["parts"]["rail"]["patina"]["max"] > 0.5


run(globals())
