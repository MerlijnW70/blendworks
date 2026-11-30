import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

import bpy
import numpy

from blendworks_bridge.core.gltf_extras import read_glb
from blendworks_bridge.packs.vegetation.tree_instances import MODIFIER_NAME, set_realized
from blendworks_bridge.packs.vegetation.cover_nodes import get_input
from crown_helpers import evaluated_triangles, grow
from view_helpers import render

LIT = dict(width=96, height=96, samples=16)
BRIGHTER = 3.0
BLOCK = 8


def crown(bridge, **extra):
    grow(bridge)
    bridge.ok("material_procedural", name="Leaf", leaf={"cutout": True})
    return bridge.ok("tree_leaves", name="Grown", leaves_name="Crown", material="Leaf", seed=2, **extra)


def instanced_state(name="Crown"):
    return not get_input(bpy.data.objects[name].modifiers[MODIFIER_NAME], "Realize")


def instancing_nodes(document):
    return [node for node in document.get("nodes", []) if "EXT_mesh_gpu_instancing" in node.get("extensions", {})]


def test_a_glb_keeps_the_crown_as_gpu_instances_with_both_materials_and_imports_back(bridge):
    reply = crown(bridge)
    exported = bridge.ok("export", path="crown.glb", names=["Crown"])
    assert "realized_crowns" not in exported and instanced_state()
    document, _ = read_glb(os.path.join(bridge.workspace, "crown.glb"))
    assert "EXT_mesh_gpu_instancing" in document["extensionsUsed"]
    nodes = instancing_nodes(document)
    accessors = document["accessors"]
    count = sum(accessors[node["extensions"]["EXT_mesh_gpu_instancing"]["attributes"]["TRANSLATION"]]["count"] for node in nodes)
    assert count == reply["clusters"]
    assert {len(document["meshes"][node["mesh"]]["primitives"]) for node in nodes} == {2}
    bridge.ok("new_scene")
    bridge.ok("import", path="crown.glb")
    names = {obj.name for obj in bpy.context.scene.objects}
    assert evaluated_triangles(names) == reply["triangles"]


def test_fbx_obj_and_a_glb_without_instances_get_the_realized_crown(bridge):
    reply = crown(bridge)
    for path, extra in (("crown.obj", {}), ("crown.fbx", {}), ("flat.glb", {"instances": False})):
        exported = bridge.ok("export", path=path, names=["Crown"], **extra)
        assert exported["realized_crowns"] == ["Crown"] and instanced_state(), path
    document, _ = read_glb(os.path.join(bridge.workspace, "flat.glb"))
    assert not instancing_nodes(document)
    for path in ("crown.obj", "flat.glb"):
        bridge.ok("new_scene")
        bridge.ok("import", path=path)
        names = {obj.name for obj in bpy.context.scene.objects}
        assert evaluated_triangles(names) == reply["triangles"], path


def test_levels_of_detail_decimate_the_realized_crown_and_leave_it_instanced(bridge):
    reply = crown(bridge, detail="low")
    levels = bridge.ok("generate_lods", names=["Crown"], count=1, ratios=[0.5], rename_source=False)["levels"]
    assert levels[0]["triangles"] == reply["triangles"]
    assert 0 < levels[1]["triangles"] < reply["triangles"]
    assert instanced_state()


def shifted(name, key, value):
    mesh = bpy.data.objects[name].data
    values = numpy.zeros(len(mesh.vertices), dtype=numpy.float32)
    mesh.attributes[key].data.foreach_get("value", values)
    mesh.attributes[key].data.foreach_set("value", numpy.full_like(values, value))
    mesh.update()


def blocks(image):
    """The image summed over BLOCK by BLOCK pixel blocks, so path-tracing noise averages out."""
    height, width = image.shape[0] // BLOCK, image.shape[1] // BLOCK
    return image[: height * BLOCK, : width * BLOCK].reshape(height, BLOCK, width, BLOCK, -1).sum(axis=(1, 3))


def relative(first, second, mask):
    """Mean difference of the leaf pixels of mostly leafy blocks, as a share of the first image's."""
    share = blocks(mask[..., None].astype(float))
    kept = share[..., 0] > 0.5 * BLOCK * BLOCK
    first, second = (blocks(image * mask[..., None])[kept] / share[kept] for image in (first, second))
    return float(numpy.abs(first - second).mean() / first.mean())


def test_instanced_leaves_shade_as_the_realized_crown(bridge):
    crown(bridge)
    bpy.data.objects["Grown"].hide_render = True
    bridge.ok("add_camera", name="Cam", location=[0.0, -6.0, 4.5], target=[0.0, 0.0, 4.0], lens=40.0)
    bridge.ok("add_light", type="sun", name="Sun", rotation=[-60.0, 0.0, 0.0], energy=4.0)
    bridge.ok("set_world", color=[0.4, 0.5, 0.6], strength=0.5)
    plain, _ = render(bridge, "plain", **LIT)
    shifted("Crown", "crown_value", BRIGHTER)
    instanced, _ = render(bridge, "instanced", **LIT)
    set_realized(bpy.data.objects["Crown"], True)
    realized, _ = render(bridge, "realized", **LIT)
    set_realized(bpy.data.objects["Crown"], False)
    leafy = numpy.abs(instanced - instanced[0, 0]).sum(axis=-1) > 0.02
    assert leafy.mean() > 0.2
    assert relative(instanced, plain, leafy) > 0.2
    assert relative(instanced, realized, leafy) < 0.03


run(globals())
