"""Crowns on the world's date: green in summer, colouring and thinning in autumn, bare twigs in winter, with the scene's grow_trees workers."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np

from harness import run


def grown(bridge, date, name, realize):
    bridge.ok("new_scene")
    if date is not None:
        bridge.ok("phenology", date=date, latitude=50.0)
    bridge.ok("grow_tree", name=name, preset="birch", seed=2)
    bridge.ok("tree_mesh", name=name)
    return bridge.ok("tree_leaves", name=f"{name}_bark", seed=2, detail="low", realize=realize)


def leaf_faces(name):
    return sum(1 for polygon in bpy.data.objects[name].data.polygons if polygon.material_index == 0)


def test_summer_crowns_stay_green_and_whole(bridge):
    summer = grown(bridge, "2026-07-10", "Summer", True)
    assert "season" not in summer
    plain = grown(bridge, None, "Plain", True)
    assert plain["count"] == summer["count"] and plain["triangles"] == summer["triangles"]


def test_autumn_crowns_colour_by_cluster_and_lose_their_leaves_by_the_fall_curve(bridge):
    october = grown(bridge, "2026-10-25", "October", True)
    assert october["season"]["autumn"] > 0.3 and 0 < october["season"]["hanging"] < october["season"]["grown_clusters"]
    mesh = bpy.data.objects[october["name"]].data
    values = np.empty(len(mesh.polygons))
    mesh.attributes["leaf_autumn"].data.foreach_get("value", values)
    assert values.max() > values.min() + 0.2
    november = grown(bridge, "2026-11-10", "November", True)
    assert november["season"]["hanging"] < october["season"]["hanging"]


def test_winter_crowns_are_bare_twigs_and_instanced_crowns_bare_too(bridge):
    winter = grown(bridge, "2026-01-20", "Winter", True)
    assert winter["season"]["bare"] and winter["season"]["hanging"] == 0
    assert leaf_faces(winter["name"]) == 0 and len(bpy.data.objects[winter["name"]].data.polygons) > 0
    instanced = grown(bridge, "2026-01-20", "Instanced", False)
    assert instanced["season"]["bare"] and instanced["count"] == 0


def test_the_same_date_and_seed_give_the_same_crown(bridge):
    first = grown(bridge, "2026-10-25", "First", True)
    second = grown(bridge, "2026-10-25", "Second", True)
    assert {key: first[key] for key in ("count", "triangles", "season")} == {key: second[key] for key in ("count", "triangles", "season")}


run(globals())
