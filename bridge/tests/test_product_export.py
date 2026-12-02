"""Product materials bake to PBR images and export to engines: glass keeps transmission, IOR, volume and dispersion,
paint and glaze keep their clear coat."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import close, run
from texture_helpers import principled

from blendworks_bridge.packs.materials import product_optics
from blendworks_bridge.core.gltf_extras import read_glb
from blendworks_bridge.packs.materials.procedural import OPTICS_PROPERTY
from product_helpers import VARIANTS

CHANNELS = ["base_color", "roughness", "metallic", "normal"]


def unwrapped_cube(bridge, name):
    bridge.ok("add_primitive", type="cube", name=name, size=0.1)
    bridge.ok("uv_smart_project", name=name)


def export(bridge, names, path="asset.glb"):
    result = bridge.ok("export", path=path, names=names)
    document, _ = read_glb(os.path.join(bridge.workspace, path))
    return result, document


def material_entry(document, name):
    return next(entry for entry in document["materials"] if entry["name"] == name)


def test_every_variant_bakes_to_finite_pbr_images_and_rewires(bridge):
    unwrapped_cube(bridge, "Prop")
    for index, (family, params) in enumerate(VARIANTS):
        material = f"P{index}"
        bridge.ok("material_procedural", name=material, **{family: dict(params, wear=0.5, dust=0.3)})
        bridge.ok("assign_material", name="Prop", material=material)
        result = bridge.ok("bake", names=["Prop"], channels=CHANNELS, size=16, overwrite=True, rewire=True, material=f"{material}_baked",
                           samples={key: 1 for key in CHANNELS}, device="cpu", time_limit=600.0)
        assert result["material"] == f"{material}_baked", result
        for key in CHANNELS:
            pixels = numpy.array(bpy.data.images[f"Prop_{key}"].pixels[:])
            assert numpy.isfinite(pixels).all() and pixels.min() >= 0.0, (family, key)
        baked = principled(bpy.data.materials[f"{material}_baked"])
        assert baked.inputs["Base Color"].is_linked and baked.inputs["Roughness"].is_linked, family


def test_baked_glass_keeps_transmission_ior_volume_and_its_measured_absorption(bridge):
    unwrapped_cube(bridge, "Tumbler")
    bridge.ok("material_procedural", name="Glass", glass={"glass": "green", "thickness": 0.004, "wear": 0.4})
    bridge.ok("assign_material", name="Tumbler", material="Glass")
    bridge.ok("bake", names=["Tumbler"], channels=CHANNELS, size=16, overwrite=True, rewire=True, samples={key: 1 for key in CHANNELS}, device="cpu", time_limit=600.0)
    baked = bpy.data.materials["Tumbler_baked"]
    shader = principled(baked)
    assert shader.inputs["Transmission Weight"].default_value == 1.0
    close(shader.inputs["IOR"].default_value, product_optics.glass_ior(), 1e-5)
    close(list(baked[OPTICS_PROPERTY]), product_optics.absorption("green"), 1e-6)
    output = next(node for node in baked.node_tree.nodes if node.type == "OUTPUT_MATERIAL")
    assert output.inputs["Volume"].is_linked and output.inputs["Volume"].links[0].from_node.type == "VOLUME_ABSORPTION"
    _, document = export(bridge, ["Tumbler"])
    entry = material_entry(document, "Tumbler_baked")
    used = set(document.get("extensionsUsed", []))
    for extension in ("KHR_materials_transmission", "KHR_materials_ior", "KHR_materials_volume", "KHR_materials_dispersion"):
        assert extension in used and extension in entry["extensions"], (extension, entry)
    extensions = entry["extensions"]
    close(extensions["KHR_materials_transmission"]["transmissionFactor"], 1.0)
    close(extensions["KHR_materials_ior"]["ior"], product_optics.glass_ior(), 1e-5)
    close(extensions["KHR_materials_dispersion"]["dispersion"], 20.0 / product_optics.abbe_number(), 1e-4)
    volume = extensions["KHR_materials_volume"]
    close(volume["thicknessFactor"], 0.004, 1e-6)
    recovered = [-math.log(colour) / volume["attenuationDistance"] for colour in volume["attenuationColor"]]
    close(recovered, product_optics.absorption("green"), 1e-3)


def test_unbaked_glass_exports_exact_absorption_and_thin_glass_none(bridge):
    unwrapped_cube(bridge, "Solid")
    unwrapped_cube(bridge, "Pane")
    bridge.ok("transform", name="Pane", location=[0.3, 0.0, 0.0])
    bridge.ok("material_procedural", name="Bronze", glass={"glass": "bronze"})
    bridge.ok("material_procedural", name="Thin", glass={"glass": "bronze", "thin_wall": True})
    bridge.ok("assign_material", name="Solid", material="Bronze")
    bridge.ok("assign_material", name="Pane", material="Thin")
    result, document = export(bridge, ["Solid", "Pane"])
    assert result["absorbing_materials"] == ["Bronze"], result
    volume = material_entry(document, "Bronze")["extensions"]["KHR_materials_volume"]
    recovered = [-math.log(colour) / volume["attenuationDistance"] for colour in volume["attenuationColor"]]
    close(recovered, product_optics.absorption("bronze"), 1e-3)
    thin = material_entry(document, "Thin")["extensions"]
    assert "KHR_materials_transmission" in thin and "KHR_materials_volume" not in thin, thin


def test_baked_paint_and_glaze_keep_their_clear_coat(bridge):
    for family, params in (("paint", {}), ("ceramic", {"glaze_tint": [0.3, 0.5, 0.7]})):
        bridge.ok("new_scene")
        unwrapped_cube(bridge, "Box")
        bridge.ok("material_procedural", name="Coated", **{family: dict(params, wear=0.6)})
        bridge.ok("assign_material", name="Box", material="Coated")
        bridge.ok("bake", names=["Box"], channels=CHANNELS, size=16, overwrite=True, rewire=True, samples={key: 1 for key in CHANNELS}, device="cpu", time_limit=600.0)
        shader = principled(bpy.data.materials["Box_baked"])
        assert shader.inputs["Coat Weight"].default_value == 1.0, family
        _, document = export(bridge, ["Box"])
        coat = material_entry(document, "Box_baked")["extensions"]["KHR_materials_clearcoat"]
        close(coat["clearcoatFactor"], 1.0)


def test_a_rebaked_opaque_material_drops_the_glass_optics(bridge):
    unwrapped_cube(bridge, "Cup")
    bridge.ok("material_procedural", name="Glass", glass={})
    bridge.ok("assign_material", name="Cup", material="Glass")
    bridge.ok("bake", names=["Cup"], channels=["base_color"], size=16, overwrite=True, rewire=True, material="Cup_final", samples={"base_color": 1}, device="cpu", time_limit=600.0)
    assert OPTICS_PROPERTY in bpy.data.materials["Cup_final"]
    bridge.ok("material_procedural", name="Rubber", rubber={})
    bridge.ok("assign_material", name="Cup", material="Rubber")
    bridge.ok("bake", names=["Cup"], channels=["base_color"], size=16, overwrite=True, rewire=True, material="Cup_final", samples={"base_color": 1}, device="cpu", time_limit=600.0)
    final = bpy.data.materials["Cup_final"]
    assert OPTICS_PROPERTY not in final and principled(final).inputs["Transmission Weight"].default_value == 0.0


if __name__ == "__main__":
    run(globals())
