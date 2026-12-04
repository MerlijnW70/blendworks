import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy

from harness import run
from blendworks_bridge.core.topology import manifold_report

INNER, OUTER, HEIGHT = 0.009, 0.011, 0.006


def ring(bridge, name):
    bridge.ok("lathe", name=name, profile=[[INNER, 0], [OUTER, 0], [OUTER, HEIGHT], [INNER, HEIGHT]], segments=128, closed=True, shading="flat")


def closed(name):
    bm = bmesh.new()
    try:
        bm.from_mesh(bpy.data.objects[name].data)
        return manifold_report(bm)["manifold"]
    finally:
        bm.free()


def test_cleaning_a_ring_engraved_all_round_keeps_it_closed_and_reports_the_step_it_skipped(bridge):
    ring(bridge, "Ring")
    text = {"text": "OBO888", "repeat": {"count": 6, "step": 40.0}, "cylinder": {"radius": OUTER, "axis": [0, 0, 1], "centre": [0, 0, 0]},
            "size": 0.0025, "depth": 0.0002, "shift": HEIGHT / 2}
    result = bridge.ok("engrave", name="Ring", clean=True, **text)
    assert result["manifold"] and closed("Ring"), result
    assert "sliver repair" in [entry["step"] for entry in result["cleaned"]["steps_skipped"]], result["cleaned"]
    ring(bridge, "Plain")
    plain = bridge.ok("engrave", name="Plain", clean=False, **text)
    assert abs(plain["volume_after"] - result["volume_after"]) < 1e-12 + 1e-6 * abs(plain["volume_after"]), (plain["volume_after"], result["volume_after"])


if __name__ == "__main__":
    run(globals())
