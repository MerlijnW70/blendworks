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


def test_a_slab_keeps_the_round_edge_of_its_log_and_the_bark_is_sawn_flush(bridge):
    bridge.ok("new_scene")
    slab = bridge.ok("wood_stock", name="slab", species="elm", cut="slab", start=[-0.2, 0, 0], end=[0.2, 0, 0], width=0.34, thickness=0.044, log_diameter=0.3, seed=3)
    assert slab["closed"] and slab["log"]["bark"] == "kept" and slab["log"]["bark_thickness"] > 0.005, slab["log"]
    wood, bark = world("slab"), world("slab_bark")
    assert numpy.abs(wood[:, 1]).max() < 0.3 / 2.0 * 1.06, "the board is no wider than its log"
    assert numpy.abs(wood[:, 1]).max() < 0.34 / 2.0 - 0.005, "where the board runs past the log the round edge stays"
    assert bark[:, 2].max() <= 0.022 + 1e-4 and bark[:, 2].min() >= -0.022 - 1e-4, "the saw cut through bark and wood alike"
    assert numpy.abs(bark[:, 1]).min() > 0.1, "bark only on the live edges"
    assert bpy.data.objects["slab_bark"].data.materials[0].name.startswith("bark_elm")
    peeled = bridge.ok("wood_stock", name="peeled", species="elm", cut="slab", start=[-0.2, 1, 0], end=[0.2, 1, 0], width=0.34, thickness=0.044, log_diameter=0.3, bark="none", seed=3)
    assert peeled["log"]["bark_thickness"] == 0.0 and "peeled_bark" not in bpy.data.objects


def test_a_sawn_outline_on_a_slab_keeps_the_live_edge_where_it_runs_past_the_log(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="seat", species="ash", cut="slab", start=[-0.2, 0, 0], end=[0.2, 0, 0], width=0.33, thickness=0.044, log_diameter=0.31, seed=11)
    outline = [[0.2 * math.cos(a), 0.19 * math.sin(a)] for a in numpy.linspace(0.0, math.tau, 48, endpoint=False)]
    sawn = bridge.ok("wood_saw", name="seat", outline=outline)
    points = world("seat")
    assert sawn["closed"] and points[:, 0].max() <= 0.2 + 1e-3
    assert numpy.abs(points[:, 1]).max() < 0.31 / 2.0 * 1.06
    assert "seat_bark" in bpy.data.objects and numpy.abs(world("seat_bark")[:, 0]).max() < 0.2


def test_a_dished_slab_is_deepest_in_the_middle_with_a_flat_rim(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="top", species="ash", cut="slab", start=[-0.2, 0, 0], end=[0.2, 0, 0], width=0.3, thickness=0.044, log_diameter=0.4, bark="none", seed=1)
    carved = bridge.ok("wood_carve", name="top", shape="dish", depth=0.02, tool="scraper", deck=0.25)
    points = world("top")
    middle = points[numpy.linalg.norm(points[:, :2], axis=1) < 0.02]
    rim = points[(numpy.abs(points[:, 0]) > 0.18) & (points[:, 2] > 0.0)]
    assert carved["closed"] and carved["carve"]["shape"] == "dish"
    assert abs(middle[:, 2].max() - (0.022 - 0.02)) < 0.002, middle[:, 2].max()
    assert rim[:, 2].max() > 0.022 - 1e-4


def test_riving_keeps_one_wedge_of_the_round_that_twists_with_the_grain(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="branch", species="ash", cut="round", start=[0, 0, 0], end=[0, 0, 0.4], width=0.11, thickness=0.11, log_diameter=0.11, seed=2)
    riven = bridge.ok("wood_rive", name="branch", pieces=4, piece=1, seed=5)
    points = world("branch")
    assert riven["closed"] and riven["piece"]["twist_degrees_per_metre"] > 10.0, riven["piece"]
    assert numpy.ptp(points[:, 0]) < 0.11 * 0.8 and numpy.ptp(points[:, 1]) < 0.11 * 0.8, "one quarter, not the whole round"
    pith = numpy.array(riven["grain"]["pith_offset"])
    assert numpy.linalg.norm(pith) > 0.01, "the pith lies off the riven piece"
    bottom, top = points[points[:, 2] < 0.02], points[points[:, 2] > 0.38]
    angle = math.atan2(*(top[:, :2].mean(axis=0) - bottom[:, :2].mean(axis=0))[::-1])
    assert numpy.isfinite(angle)
    assert "branch_bark" in bpy.data.objects, "the back of the piece keeps its bark"
    shaved = bridge.ok("wood_shave", name="branch", shape="round", width=0.038, thickness=0.038, facets=6, rough=1.0, seed=4)
    assert shaved["closed"]
    bad = bridge.call("wood_shave", name="branch", shape="round", width=0.06, thickness=0.06)
    assert not bad["ok"] and "only removes wood" in bad["error"]["message"]
    whole = bridge.call("wood_rive", name="branch", pieces=4, piece=0)
    assert not whole["ok"] and "whole round" in whole["error"]["message"]


def test_a_joint_trims_the_bark_with_the_wood(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="seat", species="ash", cut="flat_sawn", start=[-0.2, 0, 0.3], end=[0.2, 0, 0.3], width=0.3, thickness=0.044, up=[0, 0, 1], seed=1)
    bridge.ok("wood_stock", name="leg", species="ash", cut="round", start=[0.02, 0.0, 0.0], end=[0.0, 0.0, 0.335], width=0.05, thickness=0.05, log_diameter=0.05, seed=2)
    assert "leg_bark" in bpy.data.objects
    bridge.ok("wood_joint", kind="tapered", host="seat", member="leg", end="end", diameter=0.026, through=True)
    assert world("leg_bark")[:, 2].max() <= 0.3 - 0.022 + 1e-3, "no bark left inside or above the seat"


def test_rough_shaving_leaves_broad_facets_that_run_the_length(bridge):
    bridge.ok("new_scene")
    for name, rough in (("smooth", 0.0), ("hewn", 1.0)):
        bridge.ok("wood_stock", name=name, species="oak", cut="riven", start=[0, 0, 0], end=[0, 0, 0.4], width=0.05, thickness=0.05, seed=1)
        bridge.ok("wood_shave", name=name, shape="round", width=0.04, thickness=0.04, facets=6, rough=rough, wander=0.0, seed=1)
    spread = {}
    for name in ("smooth", "hewn"):
        points = world(name)
        ring = points[numpy.abs(points[:, 2] - 0.2) < 0.009]
        radius = numpy.linalg.norm(ring[:, :2] - ring[:, :2].mean(axis=0), axis=1)
        spread[name] = radius.std() / radius.mean()
    assert spread["hewn"] > 2.0 * spread["smooth"], spread


if __name__ == "__main__":
    run(globals())
