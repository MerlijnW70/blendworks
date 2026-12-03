import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np

from harness import run
from timber_look_helpers import albedo_image, to_lab

RUBBED_APART = 8.0
UNDERSIDE_DARKER = 3.0
CENTURY = 100.0
SEAT = ((0.0, 0.0, 0.47), 0.5)
RAIL = ((0.0, 0.3, 0.73), 0.62)


def bench(bridge, years):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="seat", species="oak", cut="flat_sawn", start=[-0.22, 0, 0.45], end=[0.22, 0, 0.45], width=0.36, thickness=0.04, up=[0, 0, 1], seed=1)
    bridge.ok("wood_stock", name="rail", species="ash", cut="riven", start=[-0.3, 0.3, 0.72], end=[0.3, 0.3, 0.72], width=0.05, thickness=0.03, up=[0, 0, 1], seed=2)
    bridge.ok("wood_finish", names=["seat", "rail"], finish="oil")
    if years:
        bridge.ok("wood_age", names=["seat", "rail"], years=years, only_given=True, dents=False,
                  contacts=[{"kind": "body", "point": [0.0, -0.17, 0.47], "radius": 0.08, "per_day": 6, "facing": [0, -0.35, 0.94]},
                            {"kind": "hand", "point": [0.28, 0.3, 0.74], "radius": 0.05, "per_day": 8}])


def lab(image, rows, columns):
    return to_lab(image[rows, columns].reshape(-1, 3).mean(axis=0))


def distance(first, second):
    return float(np.linalg.norm(first - second))


def underside(name, view):
    obj = bpy.data.objects[name]
    obj.rotation_euler.x = math.pi
    bpy.context.view_layer.update()
    try:
        return albedo_image(name, *view, pixels=50)
    finally:
        obj.rotation_euler.x = 0.0
        bpy.context.view_layer.update()


def test_a_century_of_grime_darkens_what_nobody_rubs_while_used_spots_stay_light_and_undersides_go_darkest(bridge):
    bench(bridge, CENTURY)
    seat = albedo_image("seat", *SEAT, pixels=50)
    rail = albedo_image("rail", *RAIL, pixels=62)
    front, side = lab(seat, slice(39, 42), slice(21, 29)), lab(seat, slice(12, 18), slice(5, 9))
    tip, middle = lab(rail, slice(30, 32), slice(57, 59)), lab(rail, slice(30, 32), slice(28, 34))
    below = lab(underside("seat", ((0.0, 0.0, 0.47 - 0.45 * 2 + 0.94), 0.5)), slice(12, 18), slice(5, 9))
    assert distance(front, side) > RUBBED_APART and front[0] > side[0], (front, side)
    assert distance(tip, middle) > RUBBED_APART, (tip, middle)
    assert below[0] < side[0] - UNDERSIDE_DARKER, (below, side)


if __name__ == "__main__":
    run(globals())
