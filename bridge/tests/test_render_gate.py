import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from final_helpers import camera_on_y
from harness import run

from blendworks_bridge.packs.render import render_census, render_gate


def clean_scene(bridge):
    bridge.ok("add_primitive", type="cube", name="Box", size=1.0, location=[0.0, 3.0, 0.0])
    bridge.ok("add_material", name="Red", base_color=[0.8, 0.1, 0.1], roughness=0.6)
    bridge.ok("assign_material", name="Box", material="Red")
    bridge.ok("add_light", type="sun", name="Sun", rotation=[60.0, 0.0, 20.0], energy=3.0)
    camera_on_y(bridge)


def codes():
    return {found["code"]: found for found in render_gate.inspect(bpy.context.scene, bpy.context.view_layer)["findings"]}


def image_material(name):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    texture = material.node_tree.nodes.new("ShaderNodeTexImage")
    texture.image = bpy.data.images.new(f"{name}_image", 8, 8)
    principled = material.node_tree.nodes["Principled BSDF"]
    material.node_tree.links.new(texture.outputs["Color"], principled.inputs["Base Color"])
    return material


def displaced_material(name, scale):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.displacement_method = "DISPLACEMENT"
    tree = material.node_tree
    displacement = tree.nodes.new("ShaderNodeDisplacement")
    displacement.inputs["Scale"].default_value = scale
    noise = tree.nodes.new("ShaderNodeTexNoise")
    tree.links.new(noise.outputs["Fac"], displacement.inputs["Height"])
    tree.links.new(displacement.outputs["Displacement"], tree.nodes["Material Output"].inputs["Displacement"])
    return material


def test_a_clean_scene_has_no_findings(bridge):
    clean_scene(bridge)
    assert codes() == {}


def test_non_finite_vertices_are_found_and_refused(bridge):
    clean_scene(bridge)
    bpy.data.objects["Box"].data.vertices[0].co = (math.nan, 0.0, 0.0)
    found = codes()
    assert found["non_finite_geometry"]["objects"] == ["Box"] and found["non_finite_geometry"]["severity"] == "error"
    message = bridge.refuse("render_final", "bad_args", path="nan.png", width=32, height=24, samples=2, device="cpu")
    assert "non_finite_geometry" in message and "Box" in message


def test_zero_area_faces_are_degenerate(bridge):
    clean_scene(bridge)
    bridge.ok("mesh_from_data", name="Sliver", vertices=[[0.0, 2.0, 0.0], [1.0, 2.0, 0.0], [2.0, 2.0, 0.0]], faces=[[0, 1, 2]])
    found = codes()
    assert set(found) == {"degenerate_geometry"} and found["degenerate_geometry"]["objects"] == ["Sliver"]


def test_a_flattened_object_has_a_singular_transform(bridge):
    clean_scene(bridge)
    bpy.data.objects["Box"].scale = (1.0, 1.0, 0.0)
    assert codes()["singular_transform"]["objects"] == ["Box"]


def test_an_image_texture_on_a_mesh_without_uvs_is_missing_uv(bridge):
    clean_scene(bridge)
    box = bpy.data.objects["Box"]
    box.data.materials[0] = image_material("Printed")
    assert box.data.uv_layers
    assert "missing_uv" not in codes()
    box.data.uv_layers.remove(box.data.uv_layers[0])
    assert codes()["missing_uv"]["objects"] == ["Box"]


def test_a_material_past_the_node_limit_is_too_complex(bridge):
    clean_scene(bridge)
    tree = bpy.data.materials["Red"].node_tree
    for _ in range(render_gate.SHADER_NODES.plain()):
        tree.nodes.new("ShaderNodeMath")
    found = codes()
    assert set(found) == {"shader_complexity"} and found["shader_complexity"]["objects"] == ["Red"]


def test_displacement_beyond_the_object_size_is_unsafe(bridge):
    clean_scene(bridge)
    box = bpy.data.objects["Box"]
    box.data.materials[0] = displaced_material("Fine", 0.02)
    assert "unsafe_displacement" not in codes()
    box.data.materials[0] = displaced_material("Wild", 5.0)
    assert codes()["unsafe_displacement"]["objects"] == ["Box"]


def test_an_object_no_ray_sees_is_hidden_but_rendered(bridge):
    clean_scene(bridge)
    bridge.ok("add_primitive", type="cube", name="Ghost", size=1.0, location=[2.0, 3.0, 0.0])
    ghost = bpy.data.objects["Ghost"]
    for ray in render_gate.RAYS:
        setattr(ghost, ray, False)
    assert codes()["hidden_but_rendered"]["objects"] == ["Ghost"]
    ghost.hide_render = True
    assert "hidden_but_rendered" not in codes()


def test_report_mode_renders_and_lists_the_findings(bridge):
    clean_scene(bridge)
    bpy.data.objects["Box"].scale = (1.0, 1.0, 0.0)
    result = bridge.ok("render_final", path="flat.png", width=32, height=24, samples=2, device="cpu", checks="report")
    assert [found["code"] for found in result["checks"]["findings"]] == ["singular_transform"]
    assert bridge.ok("render_final", path="off.png", width=32, height=24, samples=2, device="cpu", checks="off")["checks"] is None


def instancer(name, count):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(float(index), 6.0, 0.0) for index in range(count)], [], [])
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.instance_type = "VERTS"
    return obj


def test_the_budget_report_names_the_largest_contributors(bridge):
    clean_scene(bridge)
    bridge.ok("add_primitive", type="sphere", name="Ball", radius=0.5, segments=32, rings=16, location=[-2.0, 3.0, 0.0])
    bridge.ok("add_primitive", type="cube", name="Pebble", size=0.1, location=[0.0, 20.0, 0.0])
    bpy.data.objects["Pebble"].parent = instancer("Pebbles", 100)
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    report = render_census.budget_report(depsgraph, set(bpy.data.materials), 500, 1024)
    largest = {entry["name"]: entry for entry in report["largest"]}
    assert [entry["name"] for entry in report["largest"][:3]] == ["Ball", "Pebbles", "Box"]
    assert largest["Pebbles"]["triangles"] == 1200 and largest["Pebbles"]["stored_triangles"] == 12 and largest["Pebbles"]["instances"] == 100
    assert report["stored_triangles"] == 960 + 12 + 12 and report["triangles"] == 960 + 1200 + 12
    assert largest["Ball"]["triangles"] == 32 * 14 * 2 + 2 * 32 and largest["Box"]["triangles"] == 12
    assert report["over_triangles"] and report["over_memory"]
    named = {found["code"] for found in render_gate.budget_findings(report)}
    assert named == {"over_triangle_budget", "over_memory_budget"}
    lines = render_gate.report_lines({"mode": "report", "budget": report, "findings": []})
    assert lines[2].startswith("  Pebbles: 12 stored and 1200 rendered triangles, 100 instances")


run(globals())
