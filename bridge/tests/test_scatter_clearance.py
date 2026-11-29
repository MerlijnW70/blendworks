import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np

from harness import run

REACH = np.hypot(0.5, 0.3)


def scattered(bridge, clearance):
    bridge.ok("new_scene")
    bridge.ok("add_primitive", type="plane", name="Ground", size=4.0)
    for index in range(2):
        bridge.ok("add_primitive", type="cube", name=f"Stone{index}", size=1.0, location=[20.0 + 3.0 * index, 0.0, 0.0])
        bridge.ok("transform", name=f"Stone{index}", scale=[1.0, 0.6, 0.5])
        bridge.ok("apply_transform", name=f"Stone{index}", scale=True)
    bridge.ok("scatter", target="Ground", sources=[{"name": "Stone0"}, {"name": "Stone1"}], min_distance=0.05, scale_range=[0.07, 0.32],
              scale_distribution="lognormal", random_yaw=True, clearance=clearance, seed=4, name="Bar")
    copies = [obj for obj in bpy.data.objects if obj.name.startswith("Bar") and obj.type == "MESH"]
    centres = np.array([list(obj.matrix_world.translation)[:2] for obj in copies])
    scales = np.array([obj.matrix_world.to_scale()[0] for obj in copies])
    gaps = np.linalg.norm(centres[:, None, :] - centres[None, :, :], axis=2)
    needed = REACH * (scales[:, None] + scales[None, :])
    np.fill_diagonal(gaps, np.inf)
    return float((gaps / needed).min()), len(copies)


def test_clearance_keeps_stones_of_mixed_sizes_from_passing_through_each_other(bridge):
    """Stones of scales 0.07 to 0.32 scattered with clearance stand at least the sum of their reaches apart (half the
    farthest horizontal distance from the origin times the scale; a cube centred on its origin reaches half its diagonal), so two never pass through each other and one stone never shows two materials;
    without clearance min_distance alone lets the larger ones overlap. Proven by dropping the footprints from the plan
    (the ratio then falls under 1)."""
    ratio, count = scattered(bridge, True)
    assert count > 20 and ratio >= 1.0 - 1e-6, (ratio, count)
    loose, _ = scattered(bridge, False)
    assert loose < 1.0, loose


run(globals())
