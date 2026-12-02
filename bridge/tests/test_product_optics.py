"""Product materials from measured optics: metal F0 and edge tint from (n, k), Beer-Lambert glass, and every preset's
albedo, F0 and roughness inside the cited range of its class."""
import cmath
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import close, run
from texture_helpers import principled

from blendworks_bridge.packs.materials import product_optics
from blendworks_bridge.packs.materials.product_catalog import PRODUCT_NAMES
from product_helpers import VARIANTS, ROUGHNESS_CLASSES, bake_swatch, roughness_class

COSINES = (1.0, 0.8, 0.5, 0.25, 1.0 / 7.0)


def fresnel_by_angle(n, k, cosine):
    """Exact Fresnel reflectance written out from Snell's law and the s and p amplitudes, independent of the bridge."""
    index = complex(n, k)
    sine = math.sqrt(max(0.0, 1.0 - cosine * cosine))
    cos_t = cmath.cos(cmath.asin(sine / index))
    s = (cosine - index * cos_t) / (cosine + index * cos_t)
    p = (cos_t - index * cosine) / (cos_t + index * cosine)
    return (abs(s) ** 2 + abs(p) ** 2) / 2.0


def test_metal_f0_is_the_fresnel_reflectance_of_n_and_k_at_normal_incidence(bridge):
    for metal, entry in product_optics.METALS.items():
        bridge.ok("material_procedural", name=metal, metal={"metal": metal})
        shader = principled(bpy.data.materials[metal])
        assert shader.inputs["Metallic"].default_value == 1.0
        for channel, (n, k) in enumerate(zip(entry["n"], entry["k"])):
            exact = fresnel_by_angle(n, k, 1.0)
            close(shader.inputs["Base Color"].default_value[channel], exact, 1e-5)
            close(product_optics.metal_parameters(metal)["base_color"][channel], exact, 1e-9)
            for cosine in COSINES:
                close(product_optics.conductor_fresnel(n, k, cosine), fresnel_by_angle(n, k, cosine), 1e-9)


def test_the_edge_tint_makes_the_f82_model_meet_the_measured_curve(bridge):
    for metal, entry in product_optics.METALS.items():
        bridge.ok("material_procedural", name=metal, metal={"metal": metal})
        shader = principled(bpy.data.materials[metal])
        for channel, (n, k) in enumerate(zip(entry["n"], entry["k"])):
            f0 = fresnel_by_angle(n, k, 1.0)
            tint = shader.inputs["Specular Tint"].default_value[channel]
            schlick = f0 + (1.0 - f0) * (6.0 / 7.0) ** 5
            close(tint * schlick, fresnel_by_angle(n, k, 1.0 / 7.0), 1e-5)
            assert 0.0 < tint < 1.0, (metal, tint)


def test_glass_absorption_grows_with_thickness(bridge):
    for glass in product_optics.GLASSES:
        coefficients = product_optics.absorption(glass)
        assert all(value > 0.0 for value in coefficients), (glass, coefficients)
        previous = [1.0, 1.0, 1.0]
        for thickness in (0.001, 0.004, 0.01, 0.03):
            through = product_optics.transmittance(coefficients, thickness)
            assert all(now < before for now, before in zip(through, previous)), (glass, thickness, through)
            close(through, [math.exp(-value * thickness) for value in coefficients], 1e-12)
            previous = through
    close(product_optics.absorption("soda_lime"), [4.0 * math.pi * k / (w * 1e-6) for k, w in zip(product_optics.GLASSES["soda_lime"]["k"], product_optics.WAVELENGTHS_UM)], 1e-9)
    tints = []
    for thickness in (0.002, 0.008):
        bridge.ok("material_procedural", name="Pane", glass={"glass": "green", "thin_wall": True, "thickness": thickness})
        shader = principled(bpy.data.materials["Pane"])
        assert shader.inputs["Thin Wall"].default_value is True
        tints.append(list(shader.inputs["Base Color"].default_value)[:3])
    assert all(thick < thin for thin, thick in zip(*tints)), tints
    bridge.ok("material_procedural", name="Solid", glass={"glass": "bronze"})
    volume = next(node for node in bpy.data.materials["Solid"].node_tree.nodes if node.type == "VOLUME_ABSORPTION")
    density, colour = volume.inputs["Density"].default_value, list(volume.inputs["Color"].default_value)[:3]
    close([density * (1.0 - value) for value in colour], product_optics.absorption("bronze"), 1e-3)


def test_custom_tint_is_the_transmittance_at_its_thickness(bridge):
    bridge.ok("material_procedural", name="Amber", glass={"glass": "custom", "tint_color": [0.8, 0.45, 0.1], "tint_thickness": 0.005, "thin_wall": True, "thickness": 0.005})
    close(list(principled(bpy.data.materials["Amber"]).inputs["Base Color"].default_value)[:3], [0.8, 0.45, 0.1], 1e-5)


def test_measured_indices_match_their_sources(bridge):
    close(product_optics.glass_ior(), 1.5252, 1e-4)
    close(product_optics.abbe_number(), 63.94, 0.01)
    close(product_optics.polymer_ior("polystyrene"), 1.5960, 1e-4)
    close(product_optics.polymer_ior("pmma"), 1.4926, 1e-4)
    for name in list(product_optics.METALS.values()) + list(product_optics.GLASSES.values()) + list(product_optics.POLYMERS.values()):
        assert name["source"] in product_optics.SOURCES, name


def test_every_variant_stays_in_the_physical_range_of_its_class(bridge):
    assert sorted({family for family, _ in VARIANTS}) == sorted(PRODUCT_NAMES)
    low_albedo, high_albedo = product_optics.DIELECTRIC_ALBEDO
    low_f0, high_f0 = product_optics.METAL_F0
    for index, (family, params) in enumerate(VARIANTS):
        name = f"V{index}"
        bridge.ok("material_procedural", name=name, **{family: params})
        shader = principled(bpy.data.materials[name])
        baked = bake_swatch(bridge, name, ["base_color", "roughness", "metallic"])
        colour, roughness, metallic = baked["base_color"], baked["roughness"], baked["metallic"]
        label = (family, params)
        if family == "metal":
            assert metallic.min() >= 0.99, label
            assert colour.min() >= low_f0 - 1e-3 and colour.max() <= high_f0, (label, colour.min(), colour.max())
        else:
            assert metallic.max() <= 0.01, label
            if shader.inputs["Transmission Weight"].default_value == 0.0:
                assert colour.min() >= low_albedo - 1e-3 and colour.max() <= high_albedo + 1e-3, (label, colour.min(), colour.max())
            ior = shader.inputs["Coat IOR"].default_value if shader.inputs["Specular IOR Level"].default_value == 0.0 else shader.inputs["IOR"].default_value
            assert product_optics.DIELECTRIC_F0[0] <= product_optics.dielectric_f0(ior) <= product_optics.DIELECTRIC_F0[1], (label, ior)
        low, high = ROUGHNESS_CLASSES[roughness_class(family, params)]
        measured = roughness_class_value(shader, family, roughness)
        assert low <= measured <= high, (label, measured, (low, high))


def roughness_class_value(shader, family, roughness):
    if family in ("ceramic", "paint") or shader.inputs["Coat Weight"].default_value > 0.0 and family == "metal":
        return shader.inputs["Coat Roughness"].default_value
    return float(roughness.mean())


if __name__ == "__main__":
    run(globals())
