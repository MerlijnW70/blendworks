import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy

from harness import close, run

from blendworks_bridge.core.util import bounds_of, evaluated_points

COUNT = 1500


def crowd(count=COUNT):
    collection = bpy.context.scene.collection
    template = bpy.data.meshes.new("unit")
    builder = bmesh.new()
    bmesh.ops.create_cube(builder, size=1.0)
    builder.to_mesh(template)
    builder.free()
    for index in range(count):
        prefix = "Bolt" if index % 3 == 0 else "Plate"
        obj = bpy.data.objects.new(f"{prefix}{index:04d}", template)
        obj.location = (index % 40, index // 40, 0.0)
        collection.objects.link(obj)


def test_the_default_is_totals_and_the_first_100_objects_with_a_note(bridge):
    crowd()
    started = time.perf_counter()
    info = bridge.ok("scene_info")
    elapsed = time.perf_counter() - started
    assert info["detail"] == "objects"
    assert info["totals"]["objects"] == COUNT and info["totals"]["triangles"] == COUNT * 12
    assert info["totals"]["by_type"] == {"mesh": COUNT}
    assert len(info["objects"]) == 100
    assert info["page"] == {"offset": 0, "limit": 100, "returned": 100, "matched": COUNT, "next_offset": 100}
    assert any("offset 100" in note for note in info["notes"])
    names = [entry["name"] for entry in info["objects"]]
    assert names == sorted(names) and names[0] == "Bolt0000"
    close(info["bounds"]["min"], [-0.5, -0.5, -0.5])
    close(info["bounds"]["max"], [39.5, (COUNT - 1) // 40 + 0.5, 0.5])
    size = len(json.dumps(info))
    print(f"scene_info over {COUNT} objects: {size} bytes in {elapsed:.2f} s")
    assert size < 64_000


def test_offsets_walk_every_object_exactly_once(bridge):
    crowd()
    seen = []
    offset = 0
    while offset is not None:
        info = bridge.ok("scene_info", limit=400, offset=offset)
        seen.extend(entry["name"] for entry in info["objects"])
        offset = info["page"]["next_offset"]
    assert seen == sorted(obj.name for obj in bpy.data.objects)
    last = bridge.ok("scene_info", limit=400, offset=1200)
    assert last["page"]["returned"] == 300 and last["page"]["next_offset"] is None and "notes" not in last
    past = bridge.ok("scene_info", offset=5000)
    assert past["objects"] == [] and "past the 1500" in past["notes"][0]


def test_a_glob_filters_the_page_but_not_the_totals(bridge):
    crowd()
    info = bridge.ok("scene_info", names="Bolt*", limit=1000)
    assert info["page"]["matched"] == 500 and info["page"]["names"] == "Bolt*"
    assert all(entry["name"].startswith("Bolt") for entry in info["objects"])
    assert info["totals"]["objects"] == COUNT
    single = bridge.ok("scene_info", names="Plate0001")
    assert [entry["name"] for entry in single["objects"]] == ["Plate0001"]
    assert bridge.ok("scene_info", names="Nothing*")["objects"] == []
    assert bridge.ok("scene_info", names="bolt*")["page"]["matched"] == 0


def test_summary_and_full_detail(bridge):
    bridge.ok("add_primitive", type="cube", name="Box")
    bridge.ok("add_material", name="Steel", base_color=[0.5, 0.5, 0.5])
    bridge.ok("assign_material", name="Box", material="Steel")
    bpy.data.objects["Box"]["part"] = "lid"
    summary = bridge.ok("scene_info", detail="summary")
    assert "objects" not in summary and "page" not in summary
    assert summary["totals"]["objects"] == 1 and summary["materials"] == ["Steel"]
    full = bridge.ok("scene_info", detail="full")
    box = full["objects"][0]
    assert box["custom_properties"] == {"part": "lid"} and box["collections"] == ["Scene Collection"]
    assert box["data"] == "Box" and box["vertex_groups"] == [] and box["shape_keys"] == []
    assert [entry["name"] for entry in full["material_details"]] == ["Steel"]


def test_bounds_match_the_exact_vertices_of_rotated_modified_objects(bridge):
    bridge.ok("add_primitive", type="cylinder", name="Tilted", segments=12)
    bridge.ok("transform", name="Tilted", rotation=[30.0, 15.0, 45.0], scale=[1.0, 2.0, 0.5], location=[1.0, -2.0, 3.0])
    bridge.ok("solidify", name="Tilted", thickness=0.2, apply=False)
    expected = bounds_of(evaluated_points(bpy.data.objects["Tilted"], bpy.context.evaluated_depsgraph_get()))
    info = bridge.info("Tilted")
    close(info["bounds"]["min"], list(expected[0]), 1e-5)
    close(info["bounds"]["max"], list(expected[1]), 1e-5)
    close(bridge.ok("scene_info")["bounds"]["min"], list(expected[0]), 1e-5)


def test_scene_info_refuses_bad_paging(bridge):
    bridge.refuse("scene_info", "bad_args", limit=0)
    bridge.refuse("scene_info", "bad_args", limit=1001)
    bridge.refuse("scene_info", "bad_args", offset=-1)
    bridge.refuse("scene_info", "bad_args", detail="everything")
    bridge.refuse("scene_info", "bad_args", names="")


def test_full_detail_leaves_out_the_glass_piece_record(bridge):
    bridge.ok("glass_gather", name="Gather", glass="soda_lime", mass=40)
    bridge.ok("glass_blow", name="Gather", pressure=3000, diameter=0.06, seconds=30, reheat_seconds=15)
    full = bridge.ok("scene_info", detail="full")
    assert not any(key.startswith("glass") for key in full["objects"][0]["custom_properties"]), full["objects"][0]["custom_properties"]
    assert len(json.dumps(full)) < 6000, len(json.dumps(full))


def mixed_scene(bridge):
    bridge.ok("add_primitive", type="cube", name="OakTrunk", location=[1.5, -2.0, 3.25])
    bridge.ok("add_primitive", type="cube", name="PineTrunk", location=[-1.0, 0.5, 0.0])
    cam_data = bpy.data.cameras.new("OakCam")
    cam = bpy.data.objects.new("OakCam", cam_data)
    cam.location = (4.0, 5.0, 6.0)
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    light_data = bpy.data.lights.new("SunKey", type="SUN")
    light = bpy.data.objects.new("SunKey", light_data)
    light.location = (0.0, 0.0, 10.0)
    bpy.context.scene.collection.objects.link(light)
    empty = bpy.data.objects.new("OakAnchor", None)
    empty.location = (2.0, 2.0, 0.0)
    bpy.context.scene.collection.objects.link(empty)


def test_names_detail_on_empty_scene(bridge):
    info = bridge.ok("scene_info", detail="names")
    assert info["detail"] == "names"
    assert info["objects"] == []
    assert info["page"] == {"offset": 0, "limit": 100, "returned": 0, "matched": 0, "next_offset": None}
    assert info["totals"]["objects"] == 0
    assert info["active_camera"] is None
    assert "notes" not in info
    assert {"detail", "totals", "objects", "page", "active_camera"} <= set(info.keys())
    for key in ("bounds", "materials", "used_materials", "collections", "cameras", "lights", "cursor", "units", "checkpoints", "autosave", "material_details"):
        assert key not in info


def test_names_detail_payload_shape_compactness_and_pagination(bridge):
    mixed_scene(bridge)
    compact = bridge.ok("scene_info", detail="names")
    full_objects = bridge.ok("scene_info", detail="objects")
    assert compact["detail"] == "names"
    assert compact["active_camera"] == "OakCam"
    assert compact["totals"] == full_objects["totals"]
    assert "notes" not in compact
    assert {"detail", "totals", "objects", "page", "active_camera"} <= set(compact.keys())
    for key in ("bounds", "materials", "used_materials", "collections", "cameras", "lights", "cursor", "units", "checkpoints", "autosave", "material_details"):
        assert key not in compact
    assert [entry["name"] for entry in compact["objects"]] == ["OakAnchor", "OakCam", "OakTrunk", "PineTrunk", "SunKey"]
    for entry in compact["objects"]:
        assert set(entry.keys()) == {"name", "type", "location"}
    by_name = {entry["name"]: entry for entry in compact["objects"]}
    assert by_name["OakTrunk"]["type"] == "mesh"
    close(by_name["OakTrunk"]["location"], [1.5, -2.0, 3.25])
    assert by_name["OakCam"]["type"] == "camera"
    close(by_name["OakCam"]["location"], [4.0, 5.0, 6.0])
    assert by_name["SunKey"]["type"] == "light"
    assert by_name["OakAnchor"]["type"] == "empty"
    assert len(json.dumps(compact)) < len(json.dumps(full_objects))
    paged = bridge.ok("scene_info", detail="names", limit=2, offset=1)
    assert [entry["name"] for entry in paged["objects"]] == ["OakCam", "OakTrunk"]
    assert paged["page"] == {"offset": 1, "limit": 2, "returned": 2, "matched": 5, "next_offset": 3}
    assert any("offset 3" in note for note in paged["notes"])


def test_types_filter_alone_with_names_glob_and_pagination(bridge):
    mixed_scene(bridge)
    cams = bridge.ok("scene_info", types=["CAMERA"])
    assert [entry["name"] for entry in cams["objects"]] == ["OakCam"]
    assert cams["page"] == {"offset": 0, "limit": 100, "returned": 1, "matched": 1, "next_offset": None, "types": ["CAMERA"]}
    assert cams["totals"]["objects"] == 5
    oak_meshes = bridge.ok("scene_info", names="Oak*", types=["MESH"])
    assert [entry["name"] for entry in oak_meshes["objects"]] == ["OakTrunk"]
    assert oak_meshes["page"] == {"offset": 0, "limit": 100, "returned": 1, "matched": 1, "next_offset": None, "names": "Oak*", "types": ["MESH"]}
    oak_names = bridge.ok("scene_info", detail="names", names="Oak*", types=["MESH"])
    assert [entry["name"] for entry in oak_names["objects"]] == ["OakTrunk"]
    assert oak_names["page"] == {"offset": 0, "limit": 100, "returned": 1, "matched": 1, "next_offset": None, "names": "Oak*", "types": ["MESH"]}
    multi = bridge.ok("scene_info", detail="names", types=["MESH", "LIGHT"], limit=2, offset=0)
    assert [entry["name"] for entry in multi["objects"]] == ["OakTrunk", "PineTrunk"]
    assert multi["page"] == {"offset": 0, "limit": 2, "returned": 2, "matched": 3, "next_offset": 2, "types": ["MESH", "LIGHT"]}
    assert any("offset 2" in note for note in multi["notes"])
    second = bridge.ok("scene_info", detail="names", types=["MESH", "LIGHT"], limit=2, offset=2)
    assert [entry["name"] for entry in second["objects"]] == ["SunKey"]
    assert second["page"] == {"offset": 2, "limit": 2, "returned": 1, "matched": 3, "next_offset": None, "types": ["MESH", "LIGHT"]}
    assert "notes" not in second
    all_types = bridge.ok("scene_info", detail="names", types=["MESH", "CAMERA", "LIGHT", "CURVE", "EMPTY", "ARMATURE", "FONT"])
    assert all_types["page"]["matched"] == 5


def test_types_filter_validation(bridge):
    bridge.refuse("scene_info", "bad_args", types=["INVALID"])
    bridge.refuse("scene_info", "bad_args", types=["mesh"])
    bridge.refuse("scene_info", "bad_args", types=[])
    bridge.refuse("scene_info", "bad_args", types=["MESH"] * 8)


run(globals())
