import hashlib
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy
import numpy

from harness import run

from blendworks_bridge.packs.glass.glass_blowing import blow
from blendworks_bridge.packs.glass.glass_canes import thread_paths
from blendworks_bridge.packs.glass.glass_data import GLASS_TYPES
from blendworks_bridge.packs.glass.glass_hot import gathered
from blendworks_bridge.packs.glass.glass_optics import LINE_C, LINE_D, LINE_F, body_absorption, index_at, transmittance
from blendworks_bridge.packs.glass.glass_piece import load
from blendworks_bridge.packs.glass.glass_wall import arrays


def closed(name):
    bm = bmesh.new()
    try:
        bm.from_mesh(bpy.data.objects[name].data)
        return all(edge.is_manifold for edge in bm.edges) and len(bm.edges) > 0
    finally:
        bm.free()


def small_goblet(bridge, name, seed=0):
    bridge.ok("new_scene")
    bridge.ok("glass_gather", name=name, glass="cristallo", mass=40, marver_seconds=1, seed=seed)
    bridge.ok("glass_cane", name=name, kind="a_retorti", count=12, cane_diameter=0.004, threads=2, thread_diameter=0.0005, pitch=80)
    bridge.ok("glass_twist", name=name, turns=1.0)
    bridge.ok("glass_blow", name=name, pressure=3000, diameter=0.06)
    bridge.ok("glass_open", name=name, crack_off=0.85, rim_diameter=0.07)
    bridge.ok("glass_pull", name=name, mass=6, length=0.04)
    bridge.ok("glass_attach", name=name, kind="knop", mass=2, at=0.5)
    bridge.ok("glass_attach", name=name, kind="foot", mass=15, diameter=0.06)


def test_a_hot_band_blows_thinner_than_the_cooler_wall_around_it(bridge):
    values = gathered("soda_lime", 40.0, 900.0, 0.0)
    count = len(values["u"])
    band = (values["u"] > 0.35) & (values["u"] < 0.55)
    values["T"] = numpy.where(band, 1000.0, 900.0)
    blown, _ = blow("soda_lime", values, 3000.0, {"diameter": 0.05}, 30.0)
    hot = blown["t"][band].mean()
    near = blown["t"][(values["u"] > 0.15) & (values["u"] < 0.3)].mean()
    assert hot < 0.7 * near, (hot, near, count)


def test_an_even_bubble_is_thinnest_at_the_shoulder_and_thickest_at_the_pipe(bridge):
    values = gathered("soda_lime", 40.0, 1000.0, 0.0)
    blown, _ = blow("soda_lime", values, 3000.0, {"diameter": 0.06}, 30.0)
    t = blown["t"]
    assert t[-1] > 2.0 * t.min()
    assert t[0] > 1.5 * t.min()
    shoulder = int(numpy.argmin(t))
    assert 0 < shoulder < len(t) - 1


def test_canes_stay_inside_the_wall_and_turn_as_twisted(bridge):
    small_goblet(bridge, "Cup")
    piece = load(bpy.data.objects["Cup"])
    values = arrays(piece["wall"])
    layer = dict(piece["canes"][0], birth=piece["births"][piece["canes"][0]["birth"]])
    for path in thread_paths(values, layer):
        t = numpy.interp(path["u"], values["u"], values["t"])
        assert numpy.all(numpy.abs(path["depth"]) * t / 2.0 + path["depth_axis"] <= t / 2.0 + 1e-9)
    bridge.ok("glass_gather", name="Turned", mass=40, marver_seconds=1)
    bridge.ok("glass_cane", name="Turned", kind="a_fili", count=8, cane_diameter=0.004, thread_diameter=0.0005)
    bridge.ok("glass_twist", name="Turned", turns=1.5)
    turned = load(bpy.data.objects["Turned"])
    values = arrays(turned["wall"])
    layer = dict(turned["canes"][0], birth=turned["births"][0])
    path = thread_paths(values, layer)[0]
    angle = numpy.unwrap(numpy.arctan2(path["centre"][:, 1], path["centre"][:, 0]))
    assert abs(abs(float(angle[0] - angle[-1])) - 1.5 * 2.0 * math.pi) < 0.05


def test_ior_and_dispersion_come_from_the_glass_type_data(bridge):
    for name, entry in GLASS_TYPES.items():
        assert abs(index_at(name, LINE_D * 1000.0) - entry["n_d"]) < 1e-9
        spread = index_at(name, LINE_F * 1000.0) - index_at(name, LINE_C * 1000.0)
        assert abs((entry["n_d"] - 1.0) / spread - entry["abbe"]) < 1e-6
    assert index_at("full_lead_crystal", 550.0) > index_at("lead_crystal", 550.0) > index_at("soda_lime", 550.0) > index_at("borosilicate", 550.0)


def test_cobalt_colour_deepens_with_the_thickness_the_light_crosses(bridge):
    blue = body_absorption("soda_lime", {"cobalt": 0.05})
    thin, thick = transmittance(blue, 0.001), transmittance(blue, 0.004)
    assert all(b < a for a, b in zip(thin, thick))
    assert thick[2] > thick[1] > thick[0]
    assert thick[0] / thick[2] < thin[0] / thin[2]


def test_every_part_is_closed_and_the_build_repeats_exactly(bridge):
    small_goblet(bridge, "Cup")
    bridge.ok("glass_attach", name="Cup", kind="wing", at=0.3, length=0.02, reach=0.015, oxide="cobalt", share=0.05)
    bridge.ok("glass_attach", name="Cup", kind="baluster", mass=1.5, at=0.1, length=0.014, diameter=0.016)
    for name in ("Cup", "Cup_canes", "Cup_wings"):
        assert closed(name), name
    first = {name: digest(name) for name in ("Cup", "Cup_canes", "Cup_wings")}
    small_goblet(bridge, "Cup")
    bridge.ok("glass_attach", name="Cup", kind="wing", at=0.3, length=0.02, reach=0.015, oxide="cobalt", share=0.05)
    bridge.ok("glass_attach", name="Cup", kind="baluster", mass=1.5, at=0.1, length=0.014, diameter=0.016)
    assert first == {name: digest(name) for name in ("Cup", "Cup_canes", "Cup_wings")}


def digest(name):
    mesh = bpy.data.objects[name].data
    points = numpy.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", points)
    return hashlib.sha256(numpy.round(points, 7).tobytes()).hexdigest()


if __name__ == "__main__":
    run(globals())
