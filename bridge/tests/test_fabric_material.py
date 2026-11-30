import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run

from blendworks_bridge.packs.materials import material_fabric_age

SIZE = 512
SPAN = 0.02


def baked_colour(bridge, material, name="Swatch"):
    """Base colour of a 2 cm plane facing up, baked at SIZE pixels: one pixel is SPAN / SIZE metres."""
    if name not in bpy.data.objects:
        bridge.ok("add_primitive", type="plane", name=name, size=SPAN)
    bpy.data.objects[name].data.materials.clear()
    bridge.ok("assign_material", name=name, material=material)
    bridge.ok("bake", names=[name], channels=["base_color"], size=SIZE, device="cpu", samples={"base_color": 1}, overwrite=True,
              margin=0, time_limit=300.0)
    return numpy.array(bpy.data.images[f"{name}_base_color"].pixels[:]).reshape(SIZE, SIZE, 4)[:, :, :3]


def dominant_frequency(colour):
    """Strongest repeat across the swatch along x and along y, in cycles per metre."""
    luminance = colour.mean(axis=2)
    found = []
    for profile in (luminance.mean(axis=0), luminance.mean(axis=1)):
        spectrum = numpy.abs(numpy.fft.rfft(profile - profile.mean()))
        spectrum[:3] = 0.0
        found.append(int(numpy.argmax(spectrum)) / SPAN)
    return found


def test_the_weave_repeats_at_the_stated_yarn_count(bridge):
    for threads in (2000.0, 3000.0):
        bridge.ok("material_procedural", name=f"Plain{int(threads)}", fabric={"weave": "plain", "threads": threads, "age": 0.0, "fuzz": 0.0})
        along_x, along_y = dominant_frequency(baked_colour(bridge, f"Plain{int(threads)}"))
        assert abs(along_x - threads) <= 2.0 / SPAN and abs(along_y - threads) <= 2.0 / SPAN, (threads, along_x, along_y)


def test_twill_and_satin_interlace_differently_from_plain(bridge):
    shares = {}
    for weave in ("plain", "twill", "satin"):
        bridge.ok("material_procedural", name=weave, fabric={"weave": weave, "threads": 1500.0, "color": [0.8, 0.1, 0.1],
                                                             "thread_color": [0.1, 0.1, 0.8], "age": 0.0, "fuzz": 0.0})
        colour = baked_colour(bridge, weave)
        shares[weave] = float((colour[:, :, 0] > colour[:, :, 2]).mean())
    assert abs(shares["plain"] - 0.5) < 0.08, shares
    assert abs(shares["twill"] - 0.75) < 0.08, shares
    assert abs(shares["satin"] - 0.8) < 0.08, shares


def test_velvet_and_silk_take_their_sheen_lobes(bridge):
    sockets = {}
    for fabric in ("velvet", "silk", "cotton"):
        bridge.ok("material_procedural", name=fabric, fabric={"fabric": fabric, "coordinates": "uv"})
        shader = next(node for node in bpy.data.materials[fabric].node_tree.nodes if node.type == "BSDF_PRINCIPLED")
        sockets[fabric] = {key: shader.inputs[key].default_value for key in ("Sheen Weight", "Anisotropic", "IOR")}
        sockets[fabric]["tangent"] = shader.inputs["Tangent"].is_linked
    assert sockets["velvet"]["Sheen Weight"] > 0.9 > sockets["cotton"]["Sheen Weight"], sockets
    assert sockets["silk"]["Anisotropic"] > 0.5 and sockets["silk"]["tangent"] and sockets["cotton"]["Anisotropic"] == 0.0, sockets
    assert abs(sockets["silk"]["IOR"] - 1.345) < 1e-6


def test_age_fades_stains_pills_and_frays(bridge):
    new = bridge.ok("material_procedural", name="New", fabric={"fabric": "cotton", "color": [0.1, 0.2, 0.6], "age": 0.0})
    old = bridge.ok("material_procedural", name="Old", fabric={"fabric": "cotton", "color": [0.1, 0.2, 0.6], "age": 1.0, "light": [0.0, 0.0, 1.0]})
    assert old["nodes"] > new["nodes"] + 10, (new["nodes"], old["nodes"])
    assert material_fabric_age.amounts({"age": 0.0}) == {"pilling": 0.0, "fading": 0.0, "stains": 0.0, "lint": 0.0, "fray": 0.0}
    nodes = bpy.data.materials["Old"].node_tree.nodes
    assert any(node.type == "ATTRIBUTE" and node.attribute_name == material_fabric_age.EDGE_ATTRIBUTE for node in nodes)
    shader = next(node for node in nodes if node.type == "BSDF_PRINCIPLED")
    assert shader.inputs["Alpha"].is_linked
    fresh, aged = baked_colour(bridge, "New"), baked_colour(bridge, "Old")
    saturation = lambda colour: float((colour.max(axis=2) - colour.min(axis=2)).mean())
    assert saturation(aged) < 0.8 * saturation(fresh), (saturation(fresh), saturation(aged))
    assert aged.mean(axis=2).std() > fresh.mean(axis=2).std() * 0.9


def test_patterns_print_their_repeat(bridge):
    bridge.ok("material_procedural", name="Stripes", fabric={"weave": "plain", "threads": 3000.0, "color": [0.9, 0.9, 0.9],
                                                             "pattern": "stripes", "pattern_color": [0.05, 0.05, 0.3], "pattern_scale": 0.005, "age": 0.0})
    colour = baked_colour(bridge, "Stripes")
    profile = colour[:, :, 0].mean(axis=0)
    spectrum = numpy.abs(numpy.fft.rfft(profile - profile.mean()))
    assert abs(int(numpy.argmax(spectrum[:20])) - SPAN / 0.005) <= 1, numpy.argmax(spectrum[:20])


run(globals())
