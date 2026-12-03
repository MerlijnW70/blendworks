import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy

from harness import run

from blendworks_bridge.core.topology import manifold_report
from blendworks_bridge.packs.glass.glass_recipes import recipe_names


def test_each_recipe_replays_into_a_closed_piece(bridge):
    assert recipe_names() == ["cased_vase", "cut_crystal_bowl", "winged_goblet"]
    for recipe in recipe_names():
        bridge.ok("new_scene")
        made = bridge.ok("glass_recipe", recipe=recipe, name="piece")
        assert made["closed"], recipe
        assert made["steps"][0] == "glass_gather" and made["calls"] == len(made["steps"])


def test_cut_crystal_exports_closed_at_every_level_after_a_round_trip(bridge):
    bridge.ok("new_scene")
    bridge.ok("glass_recipe", recipe="cut_crystal_bowl", name="bowl")
    exported = bridge.ok("glass_export", name="bowl", path="bowl.glb", ratios=[0.5])
    assert all(level["closed"] for level in exported["levels"])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(bridge.workspace, "bowl.glb"))
    imported = [obj for obj in bpy.data.objects if obj.type == "MESH"]
    bm = bmesh.new()
    try:
        bm.from_mesh(imported[0].data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
        assert manifold_report(bm)["manifold"]
    finally:
        bm.free()


def test_the_export_joins_the_piece_stands_on_its_base_and_keeps_to_its_budget(bridge):
    bridge.ok("new_scene")
    bridge.ok("glass_recipe", recipe="cased_vase", name="vase")
    exported = bridge.ok("glass_export", name="vase", path="vase.glb", triangles=80000, ratios=[0.5])
    assert exported["levels"][0]["triangles"] < exported["source_triangles"]
    assert exported["levels"][1]["triangles"] < exported["levels"][0]["triangles"]
    assert all(level["closed"] for level in exported["levels"])
    lod0 = bpy.data.objects[exported["levels"][0]["name"]]
    origin = lod0.matrix_world.translation
    assert abs(origin.x) < 1e-4 and abs(origin.y) < 1e-4
    assert abs(min((lod0.matrix_world @ vertex.co).z for vertex in lod0.data.vertices) - origin.z) < 1e-6
    for level in exported["levels"]:
        assert os.path.isfile(os.path.join(bridge.workspace, level["file"])), level
    assert exported["spec"]["origin"] == "bottom-centre"


run(globals())
