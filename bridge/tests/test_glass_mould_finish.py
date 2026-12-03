import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run

from blendworks_bridge.packs.glass.glass_piece import load
from blendworks_bridge.packs.glass.glass_wall import arrays, surfaces

BOTTLE_MOULD = [[0.001, 0.0], [0.03, 0.0], [0.032, 0.004], [0.032, 0.034], [0.024, 0.044], [0.0165, 0.05], [0.0165, 0.058]]
SHALLOW_MOULD = [[0.001, 0.0], [0.02, 0.0], [0.024, 0.005], [0.027, 0.014], [0.028, 0.02]]


def outer_surface(name):
    return surfaces(arrays(load(bpy.data.objects[name])["wall"]))[0]


def face_values(name, attribute):
    mesh = bpy.data.objects[name].data
    values = numpy.zeros(len(mesh.polygons))
    mesh.attributes[attribute].data.foreach_get("value", values)
    centres = numpy.zeros(len(mesh.polygons) * 3)
    mesh.polygons.foreach_get("center", centres)
    return values, centres.reshape(-1, 3)[:, 2]


def test_a_parison_blown_into_a_shallow_mould_takes_its_shape(bridge):
    bridge.ok("new_scene")
    bridge.ok("glass_gather", name="moulded", glass="soda_lime", mass=40, temperature=1000, marver_seconds=2)
    report = bridge.ok("glass_mould", name="moulded", profile=SHALLOW_MOULD, seconds=10, reheat_seconds=15)
    assert report["mould"]["contact_share"] > 0.2, report["mould"]
    width = bpy.data.objects["moulded"].dimensions.x
    assert width <= 2 * 0.028 + 0.002, width
    assert "mould" in " ".join(load(bpy.data.objects["moulded"])["history"])


def test_a_mould_with_a_zero_radius_is_refused_with_a_hint(bridge):
    bridge.ok("new_scene")
    bridge.ok("glass_gather", name="pointed", glass="soda_lime", mass=40, temperature=1000)
    message = bridge.refuse("glass_mould", "bad_args", name="pointed", profile=[[0.0, 0.0], [0.02, 0.03]])
    assert "0.001" in message, message


def test_acid_etching_frosts_only_the_chosen_band(bridge):
    bridge.ok("new_scene")
    bridge.ok("glass_gather", name="etched", glass="soda_lime", mass=60, temperature=1000, marver_seconds=2)
    bridge.ok("glass_blow", name="etched", pressure=3000, diameter=0.06, seconds=30, reheat_seconds=15)
    bridge.ok("glass_open", name="etched", crack_off=0.85, rim_diameter=0.06, start=0.6)
    report = bridge.ok("glass_finish", name="etched", process="acid_etch", **{"from": 0.0, "to": 0.4})
    assert report["finish"] == {"process": "acid_etch", "from": 0.0, "to": 0.4}
    roughness, heights = face_values("etched", "glass_roughness")
    low, high = heights.min(), heights.max()
    share = (heights - low) / (high - low)
    assert roughness[share < 0.3].max() > 0.1, roughness[share < 0.3].max()
    assert roughness[share > 0.6].max() < 0.05, roughness[share > 0.6].max()


def test_a_finish_band_that_runs_backwards_is_refused(bridge):
    bridge.ok("new_scene")
    bridge.ok("glass_gather", name="band", glass="soda_lime", mass=40, temperature=1000)
    bridge.refuse("glass_finish", "bad_args", name="band", process="sandblast", **{"from": 0.6, "to": 0.2})


def test_a_bottle_mould_narrower_than_the_parison_closes_round_it(bridge):
    bridge.ok("new_scene")
    bridge.ok("glass_gather", name="bottle", glass="soda_lime", mass=60, temperature=1000, marver_seconds=2)
    blown = bridge.ok("glass_blow", name="bottle", pressure=3000, diameter=0.05, seconds=30, reheat_seconds=15)
    assert blown["blow"]["diameter"] > 2 * 0.0165, blown["blow"]
    rim = outer_surface("bottle")[:, 1].max()
    report = bridge.ok("glass_mould", name="bottle", profile=BOTTLE_MOULD, seconds=15, reheat_seconds=10)["mould"]
    assert report["pressed_share"] > 0.05 and report["contact_share"] > 0.5, report
    outer = outer_surface("bottle")
    depth = numpy.asarray(BOTTLE_MOULD)[:, 1]
    below_rim = rim - outer[:, 1]
    inside = below_rim < depth[-1]
    allowed = numpy.interp(depth[-1] - below_rim[inside], depth, numpy.asarray(BOTTLE_MOULD)[:, 0])
    assert float((outer[inside, 0] - allowed).max()) < 0.0011, float((outer[inside, 0] - allowed).max())


def test_a_mould_too_narrow_for_the_glass_names_the_width_it_needs(bridge):
    bridge.ok("new_scene")
    bridge.ok("glass_gather", name="tight", glass="soda_lime", mass=80, temperature=1000, marver_seconds=2)
    bridge.ok("glass_blow", name="tight", pressure=3000, diameter=0.055, seconds=30, reheat_seconds=15)
    bridge.ok("glass_shape", name="tight", tool="jacks", at=0.85, diameter=0.02)
    message = bridge.refuse("glass_mould", "bad_args", name="tight", profile=BOTTLE_MOULD, seconds=15, reheat_seconds=10)
    assert "widen the mould there to at least" in message, message


if __name__ == "__main__":
    run(globals())
