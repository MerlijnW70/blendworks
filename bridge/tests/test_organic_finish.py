import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run
from measure_helpers import WOOD, canvas, paint, polygon_cover, saved
from organic_helpers import RADIUS, mesh_object, sphere
from test_cad_scene import built
from test_cad_check import box
from blendworks_bridge.packs.organic.organic_mesh_io import mesh_arrays

SPIKE = {"kind": "spike", "at": [0.0, 0.0, RADIUS], "length": 0.012, "base_radius": 0.004, "bend": 30}
GROOVE = {"kind": "groove", "points": [[RADIUS, -0.006, 0.0], [RADIUS, 0.006, 0.0]], "depth": 0.0015, "width": 0.002}


def ball(bridge, name="Ball"):
    obj = mesh_object(name, sphere())
    bridge.ok("add_material", name="Bronze", base_color=[0.6, 0.4, 0.2], metallic=1.0)
    bridge.ok("assign_material", name=name, material="Bronze")
    holder = bpy.data.objects.new("Holder", None)
    bpy.context.scene.collection.objects.link(holder)
    obj.parent = holder
    return obj


def test_finishing_replaces_the_mesh_and_keeps_name_material_parent_and_budget(bridge):
    ball(bridge)
    result = bridge.ok("organic_finish", name="Ball", operations=[SPIKE, GROOVE], resolution=96, triangles=3000)
    obj = bpy.data.objects["Ball"]
    assert obj.parent.name == "Holder" and obj.data.materials[0].name == "Bronze"
    assert obj.data.name == "Ball" and 2000 < len(obj.data.polygons) <= 3000
    mesh = result["mesh"]
    assert mesh["closed"] and mesh["shells"] == 1 and mesh["inverted_shells"] == 0 and mesh["non_manifold_edges"] == 0 and mesh["triangles"] <= 3000, mesh
    assert mesh["marched_triangles"] > 3000 and result["engine"] in ("kernels", "python")
    assert [entry["kind"] for entry in result["operations"]] == ["spike", "groove"] and result["operations"][0]["voxels_added"] > 0
    vertices, _ = mesh_arrays(obj.data)
    assert vertices[:, 2].max() > RADIUS + 0.008


def test_finishing_again_starts_from_the_envelope_and_repeats_the_same_hash(bridge):
    ball(bridge)
    first = bridge.ok("organic_finish", name="Ball", operations=[SPIKE], resolution=80, triangles=4000)
    bridge.ok("organic_finish", name="Ball", operations=[GROOVE], resolution=80, triangles=4000)
    again = bridge.ok("organic_finish", name="Ball", operations=[SPIKE], resolution=80, triangles=4000)
    assert first["mesh"]["hash"] == again["mesh"]["hash"] and first["envelope"] == again["envelope"]
    assert len(bpy.data.meshes[first["envelope"]].vertices) == len(sphere()[0])


def test_point_attributes_of_the_envelope_carry_over_affinely_or_from_the_nearest_surface(bridge):
    obj = ball(bridge)
    coords = numpy.array([vertex.co[:] for vertex in obj.data.vertices])
    grain = obj.data.attributes.new("grain", "FLOAT_VECTOR", "POINT")
    grain.data.foreach_set("vector", (coords * [2.0, 3.0, 4.0] + 1.0).reshape(-1))
    side = obj.data.attributes.new("side", "FLOAT", "POINT")
    side.data.foreach_set("value", (coords[:, 0] > 0).astype(float))
    result = bridge.ok("organic_finish", name="Ball", operations=[SPIKE], resolution=72, triangles=4000)
    assert result["attributes"] == [{"name": "grain", "carried": "affine"}, {"name": "side", "carried": "nearest"}]
    mesh = bpy.data.objects["Ball"].data
    vertices, _ = mesh_arrays(mesh)
    carried = numpy.zeros(len(vertices) * 3)
    mesh.attributes["grain"].data.foreach_get("vector", carried)
    assert numpy.allclose(carried.reshape(-1, 3), vertices * [2.0, 3.0, 4.0] + 1.0, atol=1e-5)
    sides = numpy.zeros(len(vertices))
    mesh.attributes["side"].data.foreach_get("value", sides)
    assert (sides[vertices[:, 0] > 0.003] == 1.0).all() and (sides[vertices[:, 0] < -0.003] == 0.0).all()


def test_operations_missing_their_sizes_are_refused_by_name(bridge):
    ball(bridge)
    message = bridge.refuse("organic_finish", "bad_args", name="Ball", operations=[{"kind": "spike", "at": [0, 0, RADIUS]}])
    assert "length" in message and "base_radius" in message
    assert bridge.refuse("organic_finish", "bad_args", name="Ball", operations=[{"kind": "horn", "at": [0, 0, RADIUS]}])
    too_fine = bridge.refuse("organic_finish", "bad_args", name="Ball", operations=[SPIKE], resolution=1000)
    assert "more than 16777216" in too_fine and "use at most" in too_fine


def test_a_cad_part_keeps_its_contact_with_the_part_on_it_and_the_check_still_holds(bridge):
    boxes = [box([0.0, 0.0, 0.0], [0.06, 0.06, 0.03], "block"), box([0.02, 0.02, 0.03], [0.04, 0.04, 0.05], "cap", "brass")]
    built(bridge, boxes, [{"a": "cap", "b": "block", "kind": "weld"}])
    ops = [{"kind": "bulge", "at": [0.03, 0.03, 0.03], "radius": 0.03, "amount": 0.004}, {"kind": "spike", "at": [0.06, 0.03, 0.015], "direction": [1, 0, 0], "length": 0.01, "base_radius": 0.004}]
    result = bridge.ok("organic_finish", name="piece_block", operations=ops, resolution=112, lock_margin=0.003)
    assert [entry["part"] for entry in result["locks"]["touching"]] == ["piece_cap"]
    assert any(clip["by"] == "lock" for clip in result["operations"][0]["clipped"]) and result["operations"][1]["clipped"] == []
    vertices, _ = mesh_arrays(bpy.data.objects["piece_block"].data)
    under = vertices[(numpy.abs(vertices[:, 0] - 0.03) < 0.01) & (numpy.abs(vertices[:, 1] - 0.03) < 0.01) & (vertices[:, 2] > 0.02)]
    assert len(under) and numpy.abs(under[:, 2] - 0.03).max() <= result["field"]["voxel_mm"] / 1000.0
    assert vertices[:, 0].max() > 0.068
    check = result["check"]
    assert check["envelopes"]["plausible"] and check["finished"]["plausible"] and check["finished"]["contacts"] == check["envelopes"]["contacts"], check


def test_the_finished_mesh_unwraps_takes_materials_bakes_and_exports(bridge):
    ball(bridge)
    bridge.ok("organic_finish", name="Ball", operations=[SPIKE, GROOVE], resolution=72, triangles=4000)
    bridge.ok("uv_smart_project", name="Ball")
    assert len(bpy.data.objects["Ball"].data.uv_layers) == 1
    bridge.ok("bake", names=["Ball"], channels=["base_color"], size=64, device="cpu", samples={"base_color": 1}, prefix="Ball", time_limit=120.0)
    assert "Ball_base_color" in bpy.data.images
    exported = bridge.ok("export", path="ball.glb", names=["Ball"])
    assert os.path.getsize(os.path.join(bridge.workspace, "ball.glb")) > 10000, exported


def test_photo_fidelity_scores_the_finished_object_closer_to_a_photo_of_the_spiked_form(bridge):
    pixels = canvas(600, 700)
    outline = [[200, 600], [400, 600], [400, 300], [320, 300], [300, 150], [280, 300], [200, 300]]
    paint(pixels, polygon_cover(pixels, outline), WOOD)
    image = saved(bridge.workspace, "spiked", pixels)
    known = {"dimension": "height", "metres": 0.45, "source": "synthetic photograph"}
    record = bridge.ok("measure_part", image=image, kind="outline", crop=[150, 100, 450, 650], known=known)["record"]
    scale = 0.45 / 450.0
    low, high = numpy.array([-100.0, -40.0, 0.0]) * scale, numpy.array([100.0, 40.0, 300.0]) * scale
    corners = numpy.array([[x, y, z] for z in (low[2], high[2]) for y in (low[1], high[1]) for x in (low[0], high[0])])
    faces = numpy.array([[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4], [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]])
    mesh_object("Post", (corners, faces))
    plain = bridge.ok("photo_fidelity", name="Post", record=record, view="front")
    spike = {"kind": "spike", "at": [0.0, 0.0, high[2]], "direction": [0, 0, 1], "length": 150 * scale, "base_radius": 20 * scale, "tip_radius": 2 * scale, "blend": 0.0}
    bridge.ok("organic_finish", name="Post", operations=[spike], resolution=128, max_out=0.2, lock_margin=0.0)
    finished = bridge.ok("photo_fidelity", name="Post", record=record, view="front")
    assert finished["iou"] > plain["iou"] + 0.03, (plain["iou"], finished["iou"])


if __name__ == "__main__":
    run(globals())
