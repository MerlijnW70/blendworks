import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from harness import run

import numpy

from land_helpers import grid, heights, region, surface
from blendworks_bridge.core.noise_stack import STACK_FIELDS, stack_field

HILLS = {"amplitude": 100.0, "seed": 260, "scale": 2500.0, "octaves": 3, "hurst": 0.5}
FAR = 3000.0


def hill_field(xy):
    params = {key: spec.get("default") for key, spec in STACK_FIELDS.items()}
    params.update(HILLS)
    return HILLS["amplitude"] * stack_field(numpy.column_stack([xy, numpy.zeros(len(xy))]), params)


def hilly_land(bridge, with_hills):
    name = region(bridge)
    bridge.ok("noise_displace", name=name, direction="z", **HILLS)
    extra = {"hills": HILLS} if with_hills else {}
    result = bridge.ok("distant_land", terrain=[name], distance=80000.0, seed=1, **extra)
    tree, _, _ = surface(result["name"])
    xy, _ = grid((0.0, 0.0), 2.0 * FAR, 40)
    far = numpy.max(numpy.abs(xy), axis=1) > 1000.0
    found = heights(tree, xy[far])
    return result, found, hill_field(xy[far])


def test_the_far_land_carries_the_scene_hills_past_the_region(bridge):
    result, found, field = hilly_land(bridge, True)
    keep = ~numpy.isnan(found)
    correlation = float(numpy.corrcoef(found[keep], field[keep])[0, 1])
    assert correlation > 0.8, correlation
    assert float(numpy.std(found[keep])) >= 0.7 * float(numpy.std(field[keep])), (numpy.std(found[keep]), numpy.std(field[keep]))
    assert result["border"]["max_gap"] <= result["border"]["tolerance"], result["border"]


def test_without_the_hill_field_the_far_land_stays_gentler_than_the_scene(bridge):
    _, found, field = hilly_land(bridge, False)
    keep = ~numpy.isnan(found)
    assert float(numpy.std(found[keep])) < 0.7 * float(numpy.std(field[keep])), (numpy.std(found[keep]), numpy.std(field[keep]))


run(globals())
