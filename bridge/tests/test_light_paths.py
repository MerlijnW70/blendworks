import os
import sys
from types import SimpleNamespace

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


def volume_material(name, with_surface=False):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    vol = tree.nodes.new("ShaderNodeVolumePrincipled")
    tree.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    if with_surface:
        bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
        tree.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def add_volume_box(bridge, name, size, location=(0.0, 0.0, 0.0), mat_name=None):
    bridge.ok("add_primitive", type="cube", name=name, size=size, location=list(location))
    obj = bpy.data.objects[name]
    mat = bpy.data.materials.get(mat_name or f"{name}_vol") or volume_material(mat_name or f"{name}_vol")
    obj.data.materials.append(mat)
    return obj


def test_is_volume_only_classifies_materials_and_object_types(bridge):
    camera_on_y(bridge)
    assert render_kind.is_volume_only(bpy.context.scene.camera) is False
    bridge.ok("add_primitive", type="cube", name="Plain", size=2.0, location=[0.0, 0.0, 0.0])
    plain = bpy.data.objects["Plain"]
    assert render_kind.is_volume_only(plain) is False
    vol_mat = volume_material("VolOnly")
    plain.data.materials.append(None)
    assert render_kind.is_volume_only(plain) is False
    plain.data.materials.append(vol_mat)
    assert render_kind.is_volume_only(plain) is True
    surf_mat = bpy.data.materials.new(name="SurfOnly")
    surf_mat.use_nodes = True
    plain.data.materials.append(surf_mat)
    assert render_kind.is_volume_only(plain) is False
    plain.data.materials.clear()
    plain.data.materials.append(surf_mat)
    assert render_kind.is_volume_only(plain) is False
    both_mat = volume_material("Both", with_surface=True)
    plain.data.materials.clear()
    plain.data.materials.append(both_mat)
    assert render_kind.is_volume_only(plain) is False
    legacy_obj = SimpleNamespace(
        type="MESH",
        material_slots=[SimpleNamespace(material=SimpleNamespace(use_nodes=False, node_tree=vol_mat.node_tree))],
    )
    assert render_kind.is_volume_only(legacy_obj) is False
    no_tree_obj = SimpleNamespace(
        type="MESH",
        material_slots=[SimpleNamespace(material=SimpleNamespace(use_nodes=True, node_tree=None))],
    )
    assert render_kind.is_volume_only(no_tree_obj) is False
    no_out_mat = bpy.data.materials.new(name="NoOut")
    no_out_mat.use_nodes = True
    no_out_mat.node_tree.nodes.clear()
    plain.data.materials.clear()
    plain.data.materials.append(no_out_mat)
    assert render_kind.is_volume_only(plain) is False
    vol_data = bpy.data.volumes.new("FogData")
    vol_obj = bpy.data.objects.new("FogObj", vol_data)
    bpy.context.scene.collection.objects.link(vol_obj)
    assert render_kind.is_volume_only(vol_obj) is True


def test_open_landscape_inside_nested_volume_boxes_is_landscape(bridge):
    camera_on_y(bridge)
    bridge.ok("add_primitive", type="plane", name="Land", size=400.0, location=[0.0, 0.0, -2.0])
    add_volume_box(bridge, "Atmosphere", size=50.0)
    add_volume_box(bridge, "Cloud", size=20.0)
    assert kind() == render_kind.LANDSCAPE


def test_small_product_inside_large_volume_box_is_product(bridge):
    camera_on_y(bridge)
    bridge.ok("add_primitive", type="cube", name="Box", size=1.0, location=[0.0, 3.0, 0.0])
    bridge.ok("add_primitive", type="plane", name="Floor", size=8.0, location=[0.0, 3.0, -0.5])
    add_volume_box(bridge, "Atmosphere", size=400.0)
    add_volume_box(bridge, "InnerMist", size=20.0)
    assert render_kind.horizontal_extent(bpy.context.scene) < render_kind.LANDSCAPE_EXTENT
    assert kind() == render_kind.PRODUCT


def test_room_with_volume_boxes_still_classifies_as_interior(bridge):
    bridge.ok("add_primitive", type="cube", name="Room", size=6.0, location=[0.0, 0.0, 0.0])
    bridge.ok("add_material", name="Wall", base_color=[0.5, 0.5, 0.5])
    bridge.ok("assign_material", name="Room", material="Wall")
    add_volume_box(bridge, "InnerFog", size=5.5)
    add_volume_box(bridge, "OuterFog", size=20.0)
    camera_on_y(bridge)
    assert kind() == render_kind.INTERIOR


def test_ray_step_respects_room_reach_budget(bridge):
    bridge.ok("add_primitive", type="cube", name="FarRoom", size=70.0, location=[0.0, 0.0, 0.0])
    add_volume_box(bridge, "MidFog", size=40.0)
    camera_on_y(bridge)
    bpy.context.view_layer.update()
    share = render_kind.enclosed_share(
        bpy.context.scene,
        bpy.context.evaluated_depsgraph_get(),
        bpy.context.scene.camera.matrix_world.translation,
    )
    assert share == 0.0
    assert kind() == render_kind.PRODUCT


run(globals())
