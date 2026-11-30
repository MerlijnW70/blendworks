import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy

from harness import run

from blendworks_bridge.core.handler import Context
from blendworks_bridge.core.registry import COMMANDS
from blendworks_bridge.core.schema import validate
from blendworks_bridge.core.topology import manifold_report
from blendworks_bridge.packs.machines.engine_build import make_engine
from blendworks_bridge.packs.machines.engine_drive import flywheel_bolt_count
from blendworks_bridge.packs.machines.engine_supports import supported

V8 = {"layout": "v", "cylinders": 8, "displacement": 5.0}
JUDGE_WELD = 1e-6


def closed(obj):
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=JUDGE_WELD)
        return manifold_report(bm)["manifold"]
    finally:
        bm.free()


def meshes_of(root):
    found = []
    for child in root.children_recursive:
        if child.type == "MESH":
            found.append(child)
    return found


def test_fasteners_come_at_the_counts_real_engines_use(bridge):
    for args in ({}, V8):
        report = bridge.ok("engine", materials=False, **args)
        design = report["design"]
        cylinders, banks = design["cylinders"], 2 if design["layout"] == "v" else 1
        per_bank = cylinders // banks
        mains = per_bank + 1
        counts = report["fasteners"]
        assert counts["head_bolt"] == banks * 2 * (per_bank + 1), counts
        assert counts["main_cap_bolt"] == 2 * mains, counts
        assert counts["cam_cap_bolt"] == banks * 2 * 2 * (per_bank + 1), counts
        assert counts["rod_bolt"] == 2 * cylinders, counts
        assert counts["flywheel_bolt"] == (8 if cylinders > 4 else 6), counts
        assert counts["intake_manifold_bolt"] == counts["exhaust_manifold_bolt"] == 2 * cylinders, counts
        assert counts["oil_pan_bolt"] >= 8 and counts["cam_cover_bolt"] >= 4 * banks, counts
        assert report["roles"]["washer"] == sum(value for key, value in counts.items() if key not in ("rod_bolt", "flywheel_bolt")), report["roles"]
        assert flywheel_bolt_count(type("D", (), {"cylinders": cylinders})()) == counts["flywheel_bolt"]
        bridge.ok("new_scene")


def test_every_part_is_closed_unwrapped_and_given_a_material(bridge):
    report = bridge.ok("engine")
    root = bpy.data.objects[report["name"]]
    parts = meshes_of(root)
    assert len(parts) == len(report["parts"]), (len(parts), len(report["parts"]))
    open_parts = [obj.name for obj in parts if not closed(obj)]
    assert open_parts == [], open_parts[:10]
    assert [obj.name for obj in parts if not obj.data.uv_layers] == []
    assert [obj.name for obj in parts if not any(obj.data.materials)] == []
    assert report["mass"] > 50.0 and abs(root["mass"] - report["mass"]) < 0.01
    assert len(root["mount_points"]) == 4 and root["rest_on"] == f"{report['name']}_oil_pan"


def test_the_cutaway_caps_are_closed_coloured_and_leave_no_loose_fastener(bridge):
    engine, report = make_engine(Context(bridge.handler, None), validate(COMMANDS["engine"].schema, {"cutaway": True, "materials": False}))
    cut = bpy.data.materials[f"{report['name']}_cut"]
    for key in ("block", "head_1"):
        obj = engine.parts[key]
        assert closed(obj), key
        slot = [index for index, material in enumerate(obj.data.materials) if material == cut]
        assert slot and sum(polygon.area for polygon in obj.data.polygons if polygon.material_index == slot[0]) > 0.005, key
    for key, hosts in engine.hosts.items():
        if key in engine.parts:
            assert all(host in engine.parts for host in hosts), (key, hosts)
    assert all(obj.name in bpy.data.objects for obj in engine.parts.values())


def test_every_moving_part_left_by_a_cutaway_rests_on_a_shaft_or_bearing(bridge):
    for args in ({}, V8):
        engine, report = make_engine(Context(bridge.handler, None), validate(COMMANDS["engine"].schema, dict({"cutaway": True, "materials": False}, **args)))
        held, loose = supported(engine)
        assert loose == [], (args, loose[:10])
        for key in engine.parts:
            if engine.roles[key] == "sprocket" and not key.startswith("tensioner") and not key.endswith("crank"):
                assert f"camshaft_{key.split('_', 1)[1]}" in engine.parts, key
            if engine.roles[key] == "camshaft":
                assert any(other.startswith(f"cam_cap_{key.split('_', 1)[1]}_") for other in engine.parts), key
        assert any(engine.roles[key] == "sprocket" and "crank" not in key for key in engine.parts), args
        bridge.ok("new_scene")


def test_the_clip_exports_to_gltf_and_replays(bridge):
    report = bridge.ok("engine", materials=False, revolutions=1, frames_per_turn=12)
    assert report["clip"]["frames"] == 13
    scene = bpy.context.scene
    names = [f"{report['name']}_piston_1", f"{report['name']}_crankshaft", f"{report['name']}_valve_1_intake_1"]
    recorded = {}
    for frame in range(0, 13, 3):
        scene.frame_set(frame)
        recorded[frame] = {name: bpy.data.objects[name].matrix_world.translation.copy() for name in names}
        recorded[frame]["turn"] = bpy.data.objects[names[1]].matrix_world.to_euler().x
    bridge.ok("export", path="engine.glb", animation="clips")
    bridge.ok("new_scene")
    bridge.ok("import", path="engine.glb")
    assert any(action.name.startswith(report["clip"]["clip"]) for action in bpy.data.actions), [action.name for action in bpy.data.actions]
    for frame, expected in recorded.items():
        scene.frame_set(frame)
        for name in names:
            moved = bpy.data.objects[name].matrix_world.translation
            assert (moved - expected[name]).length < 2e-4, (frame, name, tuple(moved), tuple(expected[name]))


def test_display_stand_carries_an_object_on_its_mounts(bridge):
    report = bridge.ok("engine", materials=False)
    before = bpy.data.objects[report["name"]].location.z
    stand = bridge.ok("display_stand", target=report["name"], text="Blendworks")
    assert stand["mounts"] == 4 and stand["lift"] > 0.0
    assert abs(bpy.data.objects[report["name"]].location.z - before - stand["lift"]) < 1e-5
    assert {f"stand_bracket_{index}" for index in range(1, 5)} <= set(stand["parts"])
    plaque = bpy.data.objects["stand_plaque"]
    assert closed(plaque) and sum(1 for polygon in plaque.data.polygons if polygon.material_index == 1) > 20
    bridge.refuse("display_stand", "not_found", target="nothing_here")


run(globals())
