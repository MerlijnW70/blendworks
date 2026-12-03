import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy
import numpy

from harness import run

from blendworks_bridge.core.topology import manifold_report


def beaker(bridge, name, glass="roman_natron", **gather):
    bridge.ok("new_scene")
    made = bridge.ok("glass_gather", name=name, glass=glass, mass=160, temperature=950, marver_seconds=4, **gather)
    bridge.ok("glass_blow", name=name, pressure=3000, diameter=0.075, seconds=30, reheat_seconds=15)
    bridge.ok("glass_open", name=name, crack_off=0.88, rim_diameter=0.085, start=0.6)
    return made


def closed(name):
    bm = bmesh.new()
    try:
        bm.from_mesh(bpy.data.objects[name].data)
        return manifold_report(bm)["manifold"]
    finally:
        bm.free()


def test_prunts_and_a_trail_fuse_into_one_closed_wall_in_their_own_colour(bridge):
    beaker(bridge, "decorated")
    prunts = bridge.ok("glass_attach", name="decorated", kind="raspberry", at=0.45, count=6, size=0.012, height=0.004, oxide="cobalt", share=1.0)
    assert prunts["closed"] and prunts["applied"]["parts"] > 6
    trailed = bridge.ok("glass_attach", name="decorated", kind="trail", turns=2, size=0.002, oxide="cobalt", share=1.0, **{"from": 0.82, "to": 0.88})
    assert trailed["closed"] and closed("decorated")
    mesh = bpy.data.objects["decorated"].data
    blue = [polygon for polygon in mesh.polygons if mesh.materials[polygon.material_index].name.endswith("cobalt1")]
    centres = numpy.array([polygon.center[:] for polygon in blue])
    radius = numpy.hypot(centres[:, 0], centres[:, 1])
    assert len(blue) > 500 and radius.min() > 0.02


def test_gather_colour_is_reported_and_roman_glass_is_blue_green_through_three_millimetres(bridge):
    made = beaker(bridge, "roman")
    red, green, blue = made["colour"]["transmittance"]
    assert made["colour"]["thickness_mm"] == 3.0 and red < green and red < blue
    coloured = beaker(bridge, "cobalt", glass="soda_lime", oxide="cobalt", share=0.1)
    red, green, blue = coloured["colour"]["transmittance"]
    assert blue > 2.0 * red


def test_rim_report_measures_the_lip_and_the_collar_below_it(bridge):
    bridge.ok("new_scene")
    bridge.ok("glass_gather", name="rim", glass="soda_lime", mass=160, temperature=950, marver_seconds=4)
    bridge.ok("glass_blow", name="rim", pressure=3000, diameter=0.075, seconds=30, reheat_seconds=15)
    opened = bridge.ok("glass_open", name="rim", crack_off=0.88, rim_diameter=0.085, start=0.6)["open"]
    assert 0.0 < opened["rim_thickness"] <= opened["collar_thickness"]


def test_the_studio_can_be_set_up_again_and_replaces_its_own_objects(bridge):
    beaker(bridge, "shot")
    bridge.ok("glass_studio", name="shot")
    again = bridge.ok("glass_studio", name="shot", lighting="soft_front")
    assert "studio_sweep" in again["replaced"] and "studio_camera" in again["replaced"]


def test_burial_weathering_varies_with_exposure_and_grows_with_time(bridge):
    beaker(bridge, "buried")
    young = bridge.ok("glass_age", name="buried", years=200, setting="burial", coverage=0.6)["surface"]
    old = bridge.ok("glass_age", name="buried", years=1800, setting="burial", coverage=0.6)["surface"]
    low, high = old["film_nm_range"]
    assert high > 3.0 * low and 0.5 < old["weathered_share"] < 0.7
    assert old["film_nm"] > young["film_nm"]


run(globals())
