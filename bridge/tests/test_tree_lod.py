"""Leafless crowns keep their woody silhouette at lower detail: the dropped shoots come back as sibling twig cards of the kept tips."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

from blendworks_bridge.packs.trees.tree_presets import PRESETS as TREE_PRESETS

SILHOUETTE_TOLERANCE = 0.15
DETAILS = (0.1, 0.25)


def lowered(species, detail):
    preset = TREE_PRESETS[species]
    if preset["method"] == "colonization":
        return {"points": max(1, int(preset["points"] * detail))}, {"points": preset["points"]}
    branches = list(preset["branches"])
    return {"branches": [max(1, int(round(branches[0] * detail)))] + branches[1:]}, {"branches": branches}


def woody_silhouette(names):
    total = 0.0
    for name in names:
        obj = bpy.data.objects.get(name)
        if obj is None:
            continue
        area = sum(polygon.area for polygon in obj.data.polygons)
        total += area / 2.0 if name.endswith("_twigs") else area / math.pi
    return total


def grown(bridge, species, name, fields):
    bridge.ok("grow_tree", name=name, preset=species, seed=4, **fields)
    reply = bridge.ok("tree_mesh", name=name)
    return woody_silhouette([f"{name}_bark", f"{name}_bark_twigs"]), reply


def test_lower_detail_keeps_the_leafless_woody_silhouette(bridge):
    bridge.ok("new_scene")
    bridge.ok("phenology", date="2026-01-20", latitude=50.0)
    for species in ("birch", "oak", "maple"):
        full, _ = grown(bridge, species, f"{species}_full", {})
        for detail in DETAILS:
            fields, reference = lowered(species, detail)
            plain, _ = grown(bridge, species, f"{species}_plain_{detail}", fields)
            kept, reply = grown(bridge, species, f"{species}_kept_{detail}", {**fields, "full_detail": reference})
            assert abs(kept / full - 1.0) <= SILHOUETTE_TOLERANCE, (species, detail, kept, full, plain)
            assert reply["twigs"]["siblings"] > 0 or abs(plain / full - 1.0) <= SILHOUETTE_TOLERANCE, (species, detail, reply)


def test_leafy_crowns_and_full_detail_grow_no_siblings(bridge):
    bridge.ok("new_scene")
    bridge.ok("phenology", date="2026-07-10", latitude=50.0)
    fields, reference = lowered("oak", 0.25)
    bridge.ok("grow_tree", name="summer", preset="oak", seed=4, **fields, full_detail=reference)
    assert "blendworks_woody_lod" not in bpy.data.objects["summer"].keys()
    assert "twigs" not in bridge.ok("tree_mesh", name="summer")


run(globals())
