import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run
from cloth_helpers import drape, face_centres, points_of, signed_distances, table

from blendworks_bridge.packs.textiles import cloth_finish


def test_a_drape_rests_on_the_box_without_passing_through_it(bridge):
    table(bridge)
    result = drape(bridge, "Cloth")
    assert result["settled"] and result["closed"], result
    clearance = signed_distances("Table", numpy.concatenate([points_of("Cloth"), face_centres("Cloth")]))
    assert clearance.min() > 0.0, clearance.min()
    points = points_of("Cloth")
    assert points[:, 2].max() < 1.02 and points[:, 2].min() < 0.95, (points[:, 2].min(), points[:, 2].max())
    assert abs(result["min_clearance"] - clearance.min()) < 0.004 + result["contact_offset"], (result["min_clearance"], clearance.min())


def test_the_settle_energy_falls_below_the_threshold_and_stays_there(bridge):
    table(bridge)
    result = drape(bridge, "Cloth")
    history = result["energy_history"]
    threshold = result["energy_threshold"]
    peak = int(numpy.argmax(history))
    assert history[peak] > 100.0 * threshold, (history, threshold)
    assert result["energy"] < threshold and history[-1] < threshold, (history[-3:], threshold)
    assert result["cloth_seconds"] < 6.0 and result["max_strain"] < 0.5, result
    assert result["calm_seconds"] >= 0.3, result["calm_seconds"]


def test_the_same_seed_gives_the_same_mesh_and_another_seed_another(bridge):
    table(bridge)
    drape(bridge, "First", seed=4)
    drape(bridge, "Second", seed=4)
    drape(bridge, "Third", seed=5)
    first, second, third = points_of("First"), points_of("Second"), points_of("Third")
    assert numpy.array_equal(first, second)
    assert numpy.abs(first - third).max() > 1e-4


def test_a_budget_it_cannot_settle_in_is_refused_before_it_runs(bridge):
    table(bridge)
    before = set(bpy.data.objects.keys())
    message = bridge.refuse("cloth_drape", "bad_args", name="Huge", width=1.6, length=1.6, location=[0.0, 0.0, 1.1], colliders=["Table"],
                            spacing=0.008, time_limit=1.0)
    assert "time_limit" in message, message
    assert set(bpy.data.objects.keys()) == before


def test_items_and_drape_tests_refuse_what_they_cannot_build(bridge):
    table(bridge)
    bridge.refuse("cloth_item", "bad_args", name="Two", tablecloth={"table": "Table"}, rug={"location": [0.0, 0.0, 0.0]})
    bridge.refuse("cloth_item", "bad_args", name="Coarse", tablecloth={"table": "Table"}, spacing=0.2)
    bridge.refuse("drape_test", "bad_args", fabric="silk", spacing=0.03)
    bridge.refuse("cloth_drape", "bad_args", name="Coarse", location=[0.0, 0.0, 1.1], colliders=["Table"], spacing=0.2)


def test_a_run_that_does_not_settle_in_its_cloth_time_fails(bridge):
    table(bridge)
    bridge.refuse("cloth_drape", "failed", name="Short", width=0.9, length=0.8, location=[0.0, 0.0, 1.4], colliders=["Table"],
                  spacing=0.04, seconds=0.5)


def test_the_hemmed_sheet_is_closed_with_uvs_along_the_weave(bridge):
    table(bridge)
    result = drape(bridge, "Cloth", hem=0.04)
    mesh = bpy.data.objects["Cloth"].data
    assert cloth_finish.is_closed(mesh) and result["closed"]
    assert {layer.name for layer in mesh.uv_layers} == {cloth_finish.WEAVE_UV, cloth_finish.BAKE_UV}
    weave = numpy.empty(len(mesh.loops) * 2)
    mesh.uv_layers[cloth_finish.WEAVE_UV].data.foreach_get("uv", weave)
    weave = weave.reshape(-1, 2)
    assert abs(numpy.ptp(weave[:, 0]) - 0.9) < 1e-3 and abs(numpy.ptp(weave[:, 1]) - 0.8) < 1e-3, (numpy.ptp(weave, axis=0))
    bake = numpy.empty(len(mesh.loops) * 2)
    mesh.uv_layers[cloth_finish.BAKE_UV].data.foreach_get("uv", bake)
    assert bake.min() >= 0.0 and bake.max() <= 1.0
    edge = numpy.empty(len(mesh.vertices))
    mesh.attributes[cloth_finish.EDGE_ATTRIBUTE].data.foreach_get("value", edge)
    assert edge.max() == 1.0 and edge.min() == 0.0
    points = points_of("Cloth")
    skins = numpy.linalg.norm(points[: len(mesh.vertices) // 2] - points[len(mesh.vertices) // 2:], axis=1)
    assert abs(skins.min() - 0.0003) < 1e-4 and abs(skins.max() - 0.0009) < 2e-4, (skins.min(), skins.max())


def test_settled_cloth_bakes_and_exports_to_glb(bridge):
    table(bridge)
    bridge.ok("material_procedural", name="Weave", fabric={"fabric": "linen", "coordinates": "uv"})
    drape(bridge, "Cloth", material="Weave", spacing=0.05)
    baked = bridge.ok("bake", names=["Cloth"], channels=["base_color"], size=64, device="cpu", samples={"base_color": 1},
                      uv_map=cloth_finish.BAKE_UV, time_limit=300.0)
    assert baked["images"] == ["Cloth_base_color"], baked
    pixels = numpy.array(bpy.data.images["Cloth_base_color"].pixels[:]).reshape(-1, 4)
    assert pixels[:, :3].max() > 0.2, pixels[:, :3].max()
    bridge.ok("export", path="cloth.glb", names=["Cloth"])
    path = os.path.join(bridge.workspace, "cloth.glb")
    assert os.path.getsize(path) > 1000
    bridge.ok("import", path="cloth.glb")
    imported = [obj for obj in bpy.data.objects if obj.name.startswith("Cloth.")]
    assert imported and len(imported[0].data.polygons) >= len(bpy.data.objects["Cloth"].data.polygons), [obj.name for obj in bpy.data.objects]


run(globals())
