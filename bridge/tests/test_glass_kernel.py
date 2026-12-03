import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy

from harness import run
from terrain_helpers import kernels_ready

from blendworks_bridge.core import kernel_loader
from blendworks_bridge.packs.glass.glass_blowing import NUMERICS, blow
from blendworks_bridge.packs.glass.glass_hot import gathered
from blendworks_bridge.packs.glass.glass_native import chosen_kernels, native_blow

RELATIVE_TOLERANCE = 1e-9
WALL_KEYS = ("r", "z", "t", "T")


def banded(glass, temperature, band_temperature):
    values = gathered(glass, 40.0, temperature, 0.0)
    band = (values["u"] > 0.35) & (values["u"] < 0.55)
    values["T"] = numpy.where(band, band_temperature, temperature)
    return values


def both(values, glass, pressure, until, seconds, **options):
    reference, reference_report = blow(glass, values, pressure, until, seconds, engine="python", **options)
    native, native_report = blow(glass, values, pressure, until, seconds, engine="kernels", **options)
    assert (reference_report["engine"], native_report["engine"]) == ("python", "kernels")
    assert reference_report["steps"] == native_report["steps"], (reference_report, native_report)
    for key in WALL_KEYS:
        gap = numpy.abs(reference[key] - native[key]).max() / max(numpy.abs(reference[key]).max(), 1e-12)
        assert gap <= RELATIVE_TOLERANCE, (key, gap)
    return reference_report


def test_the_native_blow_matches_the_reference_on_a_swung_even_bubble(bridge):
    if not kernels_ready():
        return
    report = both(banded("soda_lime", 1000.0, 1000.0), "soda_lime", 3000.0, {"diameter": 0.06}, 30.0, swing=1.0)
    assert report["diameter"] >= 0.06 and report["steps"] > 100


def test_the_native_blow_matches_the_reference_on_a_hot_band_blown_to_a_volume(bridge):
    if not kernels_ready():
        return
    report = both(banded("lead_crystal", 1000.0, 1060.0), "lead_crystal", 2500.0, {"volume": 8e-5}, 30.0)
    assert report["cavity_volume_ml"] >= 80.0


def test_the_native_blow_refuses_a_wall_with_a_hole_in_it(bridge):
    if not kernels_ready():
        return
    values = banded("soda_lime", 1000.0, 1000.0)
    values["t"][5] = 0.0
    try:
        native_blow(chosen_kernels("kernels"), "soda_lime", values, 3000.0, {"diameter": 0.06}, 10.0, True, 0.0, NUMERICS)
    except kernel_loader.NativeError as error:
        assert "thickness must be positive" in str(error)
    else:
        raise AssertionError("a zero thickness must be refused")


def test_the_blow_uses_the_native_kernel_when_it_is_built(bridge):
    if not kernels_ready():
        return
    _, report = blow("soda_lime", banded("soda_lime", 1000.0, 1000.0), 3000.0, {"diameter": 0.05}, 5.0)
    assert report["engine"] == "kernels"


run(globals())
