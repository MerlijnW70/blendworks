import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run


def wavy_arc(radius, ripple):
    return [[radius * math.cos(a) + ripple * math.cos(a) * math.sin(9 * a), radius * math.sin(a) + ripple * math.sin(a) * math.sin(9 * a), 0.7]
            for a in [math.pi * k / 60 for k in range(61)]]


def test_a_rail_shaved_thin_where_it_bends_follows_its_form_as_closely_as_its_waist_allows(bridge):
    bridge.ok("new_scene")
    form = wavy_arc(0.25, 0.006)
    bridge.ok("wood_stock", name="rail", species="oak", cut="riven", start=[-0.42, 2, 0], end=[0.42, 2, 0], width=0.024, thickness=0.08, seed=3)
    bridge.ok("wood_shave", name="rail", shape="rect", width=0.022, thickness=0.078, edge=0.004, wander=0.0, seed=3,
              stations=[[0, 1, 1], [0.08, 1, 0.35], [0.92, 1, 0.35], [1, 1, 1]])
    bent = bridge.ok("wood_bend", name="rail", form=form)["bend"]
    assert bent["fairing"] <= 0.25 * 0.078 * 0.35 * 1.01, ("the waist, not the wide ends, sets how far the rail bridges the form", bent["fairing"])


if __name__ == "__main__":
    run(globals())
