import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run

from blendworks_bridge.packs.glass.glass_piece import load

SHALLOW_MOULD = [[0.001, 0.0], [0.02, 0.0], [0.024, 0.005], [0.027, 0.014], [0.028, 0.02]]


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


if __name__ == "__main__":
    run(globals())
