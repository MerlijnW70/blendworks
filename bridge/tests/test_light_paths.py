import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from final_helpers import camera_on_y
from harness import run

from blendworks_bridge.packs.render import light_paths, render_kind


def kind():
    bpy.context.view_layer.update()
    return render_kind.scene_kind(bpy.context.scene, bpy.context.evaluated_depsgraph_get(), bpy.context.scene.camera)


def test_a_room_around_the_camera_is_an_interior(bridge):
    bridge.ok("add_primitive", type="cube", name="Room", size=6.0, location=[0.0, 0.0, 1.0])
    camera_on_y(bridge)
    assert kind() == render_kind.INTERIOR


def test_open_land_is_a_landscape_and_a_studio_object_a_product(bridge):
    camera_on_y(bridge)
    bridge.ok("add_primitive", type="cube", name="Box", size=1.0, location=[0.0, 3.0, 0.0])
    bridge.ok("add_primitive", type="plane", name="Floor", size=8.0, location=[0.0, 3.0, -0.5])
    assert kind() == render_kind.PRODUCT
    bridge.ok("add_primitive", type="plane", name="Land", size=400.0, location=[0.0, 0.0, -2.0])
    assert kind() == render_kind.LANDSCAPE


def test_the_budget_of_the_kind_is_rendered_and_the_scene_keeps_its_own(bridge):
    bridge.ok("add_primitive", type="cube", name="Box", size=1.0, location=[0.0, 3.0, 0.0])
    bridge.ok("add_light", type="sun", name="Sun", rotation=[60.0, 0.0, 20.0], energy=3.0)
    camera_on_y(bridge)
    cycles = bpy.context.scene.cycles
    cycles.diffuse_bounces = 1
    result = bridge.ok("render_final", path="product.png", width=32, height=24, samples=2, device="cpu")
    budget = light_paths.BUDGETS[render_kind.PRODUCT]
    rendered = result["light_paths"]
    assert rendered["kind"] == render_kind.PRODUCT and all(rendered[name] == budget[name] for name in light_paths.BOUNCES + light_paths.FIREFLIES)
    assert rendered["caustics"] is False and result["samples"]["noise_threshold"] == budget["adaptive_threshold"]
    assert result["samples"]["min_samples"] == budget["adaptive_min_samples"]
    assert cycles.diffuse_bounces == 1
    kept = bridge.ok("render_final", path="scene.png", width=32, height=24, samples=2, device="cpu", light_paths="scene")
    assert kept["light_paths"]["kind"] is None and kept["light_paths"]["diffuse_bounces"] == 1
    assert kept["samples"]["noise_threshold"] == 0.01 and kept["samples"]["min_samples"] == 0
    glass = bridge.ok("add_material", name="Glass", base_color=[1.0, 1.0, 1.0])
    principled = bpy.data.materials["Glass"].node_tree.nodes["Principled BSDF"]
    principled.inputs["Transmission Weight"].default_value = 1.0
    bridge.ok("assign_material", name="Box", material="Glass")
    assert glass is not None and light_paths.has_refraction(bpy.context.scene)


run(globals())
