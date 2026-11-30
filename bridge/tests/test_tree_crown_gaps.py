import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

import bpy

from blendworks_bridge.packs.vegetation.tree_species import OPEN_GROWN_OAK

OAK = dict(preset="gnarled_oak", seed=7, points=4000, limit=0, height=18.0, trunk_height=3.2, crown_radius=11.0)


def test_the_open_grown_oak_crown_lets_through_as_much_sky_as_a_measured_summer_oak(bridge):
    bridge.ok("grow_tree", name="Oak", **OAK)
    reply = bridge.ok("tree_leaves", name="Oak", leaves_name="Crown", species="oak", seed=7, measure=True)
    gaps = {view: round(1.0 - entry["fill"], 4) for view, entry in reply["crown"]["views"].items()}
    low, high = OPEN_GROWN_OAK["gap_fraction"]
    for view, gap in gaps.items():
        assert low <= gap <= high, (view, gaps)
    low, high = OPEN_GROWN_OAK["leaf_area_index"]
    assert low <= reply["foliage"]["leaf_area_index"] <= high, reply["foliage"]
    assert bpy.data.objects["Crown"].modifiers, "the crown is instanced"


run(globals())
