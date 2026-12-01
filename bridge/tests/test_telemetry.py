import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from final_helpers import camera_on_y
from harness import run

from blendworks_bridge.packs.render import telemetry
from blendworks_bridge.core.registry import COMMANDS
from blendworks_bridge.packs.render.scene_counts import evaluated_counts


def stages_of(summary):
    return {entry["stage"]: entry for entry in summary["stages"]}


def test_every_stage_has_commands_and_every_command_a_stage(bridge):
    staged = {name: telemetry.stage_of(command) for name, command in COMMANDS.items()}
    assert set(telemetry.STAGES) <= set(staged.values())
    assert all(isinstance(stage, str) and stage for stage in staged.values())
    assert staged["heightfield"] == "terrain" and staged["meadow_fields"] == "fields" and staged["ground_cover"] == "scatter"
    assert staged["grow_tree"] == "trees" and staged["woodland"] == "forest" and staged["liquid_body"] == "liquids"
    assert staged["sky"] == "sky" and staged["material_procedural"] == "materials" and staged["render_final"] == "render"


def test_a_render_writes_the_stages_since_the_new_scene_next_to_its_image(bridge):
    bridge.ok("new_scene")
    bridge.ok("heightfield", name="Land", size=[20.0, 20.0], resolution=33, height=2.0, form="none")
    bridge.ok("add_primitive", type="cube", name="Box", size=1.0, location=[0.0, 3.0, 0.0])
    bridge.ok("add_material", name="Red", base_color=[0.8, 0.1, 0.1])
    bridge.ok("assign_material", name="Box", material="Red")
    camera_on_y(bridge)
    result = bridge.ok("render_final", path="shots/hero.png", width=32, height=24, samples=2, device="cpu")
    assert result["telemetry"] == "shots/hero.telemetry.json"
    with open(os.path.join(bridge.workspace, result["telemetry"]), encoding="utf-8") as handle:
        summary = json.load(handle)
    stages = stages_of(summary)
    assert {"terrain", "materials", "render", "modelling"} <= set(stages)
    for entry in summary["stages"]:
        assert set(entry) >= {"wall_seconds", "cpu_seconds", "peak_memory_mb", "objects", "instances", "triangles"}
        assert entry["wall_seconds"] >= 0.0 and entry["peak_memory_mb"] > 0.0
    assert stages["terrain"]["added"]["triangles"] == 2 * 32 * 32 and stages["terrain"]["added"]["objects"] == 1
    rendered = {entry["command"]: entry for entry in summary["commands"]}["render_final"]
    assert rendered["calls"] == 1 and rendered["stage"] == "render" and stages["render"]["triangles"] == evaluated_counts()["triangles"]
    assert summary["totals"]["objects"] == len(bpy.context.scene.objects)
    assert summary["commands"][0]["wall_seconds"] >= summary["commands"][-1]["wall_seconds"]


def test_instances_are_counted_with_their_triangles(bridge):
    bridge.ok("new_scene")
    bridge.ok("add_primitive", type="cube", name="Pebble", size=0.1)
    mesh = bpy.data.meshes.new("Spots")
    mesh.from_pydata([(float(index), 0.0, 0.0) for index in range(7)], [], [])
    spots = bpy.data.objects.new("Spots", mesh)
    bpy.context.scene.collection.objects.link(spots)
    spots.instance_type = "VERTS"
    bpy.data.objects["Pebble"].parent = spots
    bpy.context.view_layer.update()
    assert evaluated_counts() == {"objects": 2, "instances": 7, "triangles": 7 * 12}


def test_a_failed_command_leaves_the_record_running(bridge):
    bridge.ok("new_scene")
    before = len(telemetry.SESSION.events)
    bridge.refuse("heightfield", "bad_args", name="Land", size=[20.0, 20.0], resolution=33, height=2.0, form="no such form")
    bridge.ok("add_primitive", type="cube", name="Box", size=1.0)
    recorded = [event["command"] for event in telemetry.SESSION.events[before:] if event["stage"] != telemetry.SCRIPT]
    assert recorded == ["add_primitive"]


run(globals())
