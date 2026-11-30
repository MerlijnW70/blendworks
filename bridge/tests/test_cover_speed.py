import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

from blendworks_bridge.packs.terrain import kernel_loader
from cover_speed import measured_ratios, recorded_ratios, slowed


def test_the_cover_kernels_keep_their_calibrated_speed_against_their_references(bridge):
    assert kernel_loader.core() is not None, "the native kernel library is not loaded; build it with npm run build:kernels"
    recorded = recorded_ratios()
    ratios = measured_ratios()
    assert sorted(ratios) == sorted(recorded)
    assert all(ratio < 1.0 for ratio in ratios.values()), ratios
    assert not slowed(ratios, recorded), (ratios, recorded)


run(globals())
