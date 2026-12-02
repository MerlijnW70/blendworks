"""Rendered reflectance of every product preset under a standard light: an 18 % grey card and a sphere per preset in a
uniform white environment, each sphere's centre matching the reflectance its cited optics give at normal incidence."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from final_helpers import EXACT
from harness import run

from blendworks_bridge.packs.render import exr_read
from blendworks_bridge.packs.materials import product_optics
from product_helpers import bake_swatch

GREY_CARD = 0.18
RADIUS = 0.05
SPACING = 0.25
PIXELS_PER_SPHERE = 32
SAMPLES = 128
ABSOLUTE = 0.015
RELATIVE = 0.05
GLASS_F0 = product_optics.dielectric_f0(product_optics.glass_ior())


def opaque(f0, albedo):
    return [f0 + (1.0 - f0) * value for value in albedo]


def coated(coat_f0, under):
    return [coat_f0 + (1.0 - coat_f0) * value for value in under]


def solid_glass(glass, radius):
    """Reflection at the front face plus light that crosses the sphere's diameter, absorbed by Beer-Lambert."""
    through = product_optics.transmittance(product_optics.absorption(glass), 2.0 * radius)
    return [GLASS_F0 + (1.0 - GLASS_F0) ** 2 * value for value in through]


def plastic_f0(polymer):
    return product_optics.dielectric_f0(product_optics.polymer_ior(polymer))


def cases(bridge):
    paint_coat = product_optics.dielectric_f0(product_optics.polymer_ior("pmma"))
    textured = {family: bake_swatch(bridge, family, ["base_color"])["base_color"].reshape(-1, 3).mean(axis=0).tolist()
                for family in ("leather", "rubber", "paper") if built(bridge, family, family, {})}
    bpy.data.objects.remove(bpy.data.objects["Swatch"])
    entries = [
        ("chrome", "metal", {"metal": "chrome"}, product_optics.metal_parameters("chrome")["base_color"], RADIUS),
        ("stainless", "metal", {"metal": "stainless"}, product_optics.metal_parameters("stainless")["base_color"], RADIUS),
        ("aluminium", "metal", {"metal": "aluminium", "finish": "brushed"}, product_optics.metal_parameters("aluminium")["base_color"], RADIUS),
        ("copper", "metal", {"metal": "copper"}, product_optics.metal_parameters("copper")["base_color"], RADIUS),
        ("iron", "metal", {"metal": "iron", "finish": "satin"}, product_optics.metal_parameters("iron")["base_color"], RADIUS),
        ("glass_big", "glass", {"glass": "green"}, solid_glass("green", RADIUS), RADIUS),
        ("glass_small", "glass", {"glass": "green"}, solid_glass("green", RADIUS / 2.0), RADIUS / 2.0),
        ("glossy", "plastic", {"color": [0.5, 0.05, 0.04]}, opaque(plastic_f0("polystyrene"), [0.5, 0.05, 0.04]), RADIUS),
        ("matte", "plastic", {"color": [0.2, 0.3, 0.05], "finish": "matte", "polymer": "polycarbonate"}, opaque(plastic_f0("polycarbonate"), [0.2, 0.3, 0.05]), RADIUS),
        ("ceramic", "ceramic", {}, coated(GLASS_F0, [0.8, 0.79, 0.76]), RADIUS),
        ("paint", "paint", {}, coated(paint_coat, opaque(product_optics.dielectric_f0(1.5), [0.04, 0.1, 0.32])), RADIUS),
    ]
    entries += [(family, family, {}, opaque(product_optics.dielectric_f0(1.5), textured[family]), RADIUS) for family in textured]
    return entries


def built(bridge, name, family, params):
    bridge.ok("material_procedural", name=name, **{family: params})
    return True


def scene(bridge, entries):
    bridge.ok("set_world", color=[1.0, 1.0, 1.0], strength=1.0)
    bridge.ok("add_material", name="GreyCard", base_color=[GREY_CARD] * 3, roughness=1.0)
    for node in bpy.data.materials["GreyCard"].node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            node.inputs["Specular IOR Level"].default_value = 0.0
    bridge.ok("add_primitive", type="plane", name="Card", size=2.0 * RADIUS, location=[0.0, 0.0, 0.0], rotation=[90.0, 0.0, 0.0])
    bridge.ok("assign_material", name="Card", material="GreyCard")
    for index, (name, family, params, _, radius) in enumerate(entries, start=1):
        bridge.ok("material_procedural", name=f"M_{name}", **{family: params})
        bridge.ok("add_primitive", type="sphere", name=name, radius=radius, segments=96, rings=48, location=[index * SPACING, 0.0, 0.0])
        bridge.ok("shade_smooth", name=name)
        bridge.ok("uv_smart_project", name=name)
        bridge.ok("assign_material", name=name, material=f"M_{name}")
    width = (len(entries) + 1) * SPACING
    bridge.ok("add_camera", name="Eye", location=[width / 2.0 - SPACING / 2.0, -2.0, 0.0], rotation=[90.0, 0.0, 0.0], orthographic_scale=width)
    pixels = (len(entries) + 1) * int(PIXELS_PER_SPHERE * SPACING / (2.0 * RADIUS))
    bridge.ok("render_final", path="swatches.png", camera="Eye", width=pixels, height=PIXELS_PER_SPHERE * 2, samples=SAMPLES, exr=True, **EXACT)
    return exr_read.read_exr(os.path.join(bridge.workspace, "swatches.exr")).stack("", "RGB"), width


def centre(image, width, index, radius):
    rows, columns = image.shape[:2]
    column = int(round((index * SPACING + SPACING / 2.0) / width * columns))
    reach = max(1, int(round(0.25 * radius / width * columns)))
    middle = rows // 2
    return image[middle - reach : middle + reach + 1, column - reach : column + reach + 1].reshape(-1, 3).mean(axis=0)


def test_each_preset_reflects_what_its_optics_give_beside_a_grey_card(bridge):
    entries = cases(bridge)
    image, width = scene(bridge, entries)
    card = centre(image, width, 0, RADIUS)
    assert numpy.all(numpy.abs(card - GREY_CARD) <= 0.01), card
    misses = []
    for index, (name, _, _, expected, radius) in enumerate(entries, start=1):
        measured = centre(image, width, index, radius)
        for channel in range(3):
            allowed = ABSOLUTE + RELATIVE * expected[channel]
            if not math.isfinite(measured[channel]) or abs(measured[channel] - expected[channel]) > allowed:
                misses.append((name, channel, round(float(measured[channel]), 4), round(expected[channel], 4)))
    assert not misses, misses
    big, small = centre(image, width, 6, RADIUS), centre(image, width, 7, RADIUS / 2.0)
    assert numpy.all(small > big), ("a thinner path through the glass must absorb less", big, small)


SLAB = 0.002
SLAB_TOLERANCE = 0.02


def slab_transmittance(polymer, thickness):
    """A clear slab at normal incidence: two Fresnel faces, Beer-Lambert inside, and the light bounced between the faces."""
    r = product_optics.dielectric_f0(product_optics.polymer_ior(polymer))
    inside = product_optics.transmittance(product_optics.polymer_absorption(polymer), thickness)
    return [(1.0 - r) ** 2 * value / (1.0 - (r * value) ** 2) for value in inside]


def test_a_thin_clear_pet_slab_transmits_its_measured_share(bridge):
    bridge.ok("set_world", color=[0.0, 0.0, 0.0], strength=1.0)
    bridge.ok("add_material", name="Lamp", base_color=[0.0, 0.0, 0.0], roughness=1.0, emission_color=[1.0, 1.0, 1.0], emission_strength=1.0)
    bridge.ok("add_primitive", type="plane", name="Panel", size=1.0, location=[0.0, 0.5, 0.0], rotation=[90.0, 0.0, 0.0])
    bridge.ok("assign_material", name="Panel", material="Lamp")
    bridge.ok("add_primitive", type="cube", name="Slab", size=1.0, location=[-0.1, 0.0, 0.0])
    bridge.ok("transform", name="Slab", scale=[0.2, SLAB, 0.4])
    bridge.ok("apply_transform", name="Slab", scale=True)
    bridge.ok("material_procedural", name="Pet", plastic={"finish": "clear", "polymer": "pet", "color": [1.0, 1.0, 1.0]})
    bridge.ok("assign_material", name="Slab", material="Pet")
    bridge.ok("add_camera", name="Eye", location=[0.0, -1.0, 0.0], rotation=[90.0, 0.0, 0.0], orthographic_scale=0.4)
    bridge.ok("render_final", path="slab.png", camera="Eye", width=64, height=64, samples=SAMPLES, exr=True, **EXACT)
    image = exr_read.read_exr(os.path.join(bridge.workspace, "slab.exr")).stack("", "RGB")
    through = image[24:40, 4:28].reshape(-1, 3).mean(axis=0)
    beside = image[24:40, 36:60].reshape(-1, 3).mean(axis=0)
    expected = slab_transmittance("pet", SLAB)
    assert numpy.all(numpy.abs(beside - 1.0) <= 0.01), beside
    assert numpy.all(numpy.abs(through - numpy.array(expected)) <= SLAB_TOLERANCE), (through, expected)


if __name__ == "__main__":
    run(globals())
