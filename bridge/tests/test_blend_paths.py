import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from autosave_helpers import write_png
from harness import run, skip_on_ci

from blendworks_bridge.commands.blend_paths import external_map


def outside_folder():
    return tempfile.mkdtemp(prefix="blendworks-outside-")


def textured_box(bridge, texture):
    bridge.ok("add_primitive", type="cube", name="Box", size=1.0)
    material = bpy.data.materials.new("Painted")
    material.use_nodes = True
    node = material.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.load(texture)
    material.node_tree.links.new(node.outputs["Color"], material.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    bpy.data.objects["Box"].data.materials.append(material)


def forget_images():
    for image in list(bpy.data.images):
        bpy.data.images.remove(image)
    for material in list(bpy.data.materials):
        bpy.data.materials.remove(material)


@skip_on_ci("the Linux FBX exporter does not write the absolute texture path this test imports back")
def test_an_fbx_with_an_absolute_texture_path_outside_does_not_load_it(bridge):
    outside = outside_folder()
    try:
        texture = os.path.join(outside, "secret.png")
        write_png(texture, (200, 10, 10))
        textured_box(bridge, texture)
        bpy.ops.export_scene.fbx(filepath=os.path.join(bridge.workspace, "absolute.fbx"), path_mode="ABSOLUTE", embed_textures=False)
        bridge.ok("new_scene")
        forget_images()
        result = bridge.ok("import", path="absolute.fbx")
        assert result["objects"] == ["Box"], result
        reported = [entry for entry in result.get("external_files", []) if entry["kind"] == "image"]
        assert len(reported) == 1 and reported[0]["path"].endswith("secret.png"), result
        assert reported[0]["action"] == "replaced by a blank image"
        images = [image for image in bpy.data.images if image.name.startswith("secret")]
        assert len(images) == 1 and images[0].source == "GENERATED" and images[0].filepath == "", [(i.name, i.source, i.filepath) for i in images]
        assert external_map(bridge.handler.workspace) == []
    finally:
        forget_images()
        shutil.rmtree(outside, ignore_errors=True)


def test_an_import_leaves_the_scenes_own_files_alone(bridge):
    outside = outside_folder()
    try:
        texture = os.path.join(outside, "own.png")
        write_png(texture, (10, 200, 10))
        own = bpy.data.images.load(texture)
        bridge.ok("add_primitive", type="cube", name="Box", size=1.0)
        bridge.ok("export", path="box.glb")
        result = bridge.ok("import", path="box.glb")
        assert "external_files" not in result and own.filepath == texture and own.source == "FILE"
    finally:
        forget_images()
        shutil.rmtree(outside, ignore_errors=True)


def build_external_scene(bridge, outside):
    library_path = os.path.join(outside, "library.blend")
    shared = bpy.data.meshes.new("Shared")
    bpy.data.libraries.write(library_path, {shared})
    bpy.data.meshes.remove(shared)
    with bpy.data.libraries.load(library_path, link=True) as (source, target):
        target.meshes = ["Shared"]
    linked = bpy.data.objects.new("Linked", target.meshes[0])
    bpy.context.scene.collection.objects.link(linked)
    texture = os.path.join(outside, "far.png")
    write_png(texture, (10, 10, 200))
    image = bpy.data.images.load(texture)
    image.use_fake_user = True
    bridge.ok("add_primitive", type="cube", name="Cached", size=1.0)
    cache = bpy.data.objects["Cached"].modifiers.new("Cache", "MESH_CACHE")
    cache.filepath = os.path.join(outside, "motion.mdd")
    text = bpy.data.texts.new("Notes")
    text.write("kept")
    text.filepath = os.path.join(outside, "notes.py")
    text.use_fake_user = True
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(bridge.workspace, "external.blend"), copy=True, relative_remap=False)


def test_load_blend_cuts_every_outside_path_loose_and_reports_it(bridge):
    outside = outside_folder()
    try:
        build_external_scene(bridge, outside)
        result = bridge.ok("load_blend", path="external.blend")
        actions = sorted((entry["kind"], entry["action"]) for entry in result["external_files"])
        assert actions == [("image", "replaced by a blank image"), ("library", "removed"), ("object", "cleared"), ("text", "path cleared, text kept")], result
        assert external_map(bridge.handler.workspace) == []
        assert len(bpy.data.libraries) == 0 and "Shared" not in bpy.data.meshes
        assert bpy.data.objects["Cached"].modifiers["Cache"].filepath == ""
        assert bpy.data.texts["Notes"].as_string() == "kept" and bpy.data.texts["Notes"].filepath == ""
        assert bpy.data.images["far.png"].source == "GENERATED"
    finally:
        forget_images()
        for text in list(bpy.data.texts):
            bpy.data.texts.remove(text)
        shutil.rmtree(outside, ignore_errors=True)


def test_load_blend_keeps_paths_inside_the_workspace(bridge):
    texture = os.path.join(bridge.workspace, "textures", "near.png")
    os.makedirs(os.path.dirname(texture))
    write_png(texture, (100, 100, 100))
    bpy.data.images.load(texture).use_fake_user = True
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(bridge.workspace, "inside.blend"), copy=True)
    result = bridge.ok("load_blend", path="inside.blend")
    assert "external_files" not in result and bpy.data.images["near.png"].source == "FILE"
    forget_images()


run(globals())
