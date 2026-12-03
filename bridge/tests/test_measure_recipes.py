import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run

RING_LEG = [[0.0, 0.62], [0.3, 0.78], [0.47, 0.8], [0.5, 1.0], [0.53, 0.8], [0.7, 0.9], [0.85, 0.95], [1.0, 0.72]]
ARCH = [[float(x), 0.0, float(1.1 * math.sqrt(max(0.0, 1.0 - x * x)))] for x in numpy.linspace(-1.0, 1.0, 41)]
THONET_LOOP = [[0.0, 0.0, 0.0], [0.0, 0.0, 0.019], [-0.008, 0.0, 0.081], [-0.03, 0.0, 0.161], [-0.051, 0.0, 0.241], [-0.033, 0.0, 0.32], [0.04, 0.0, 0.356],
               [0.122, 0.0, 0.359], [0.205, 0.0, 0.349], [0.274, 0.0, 0.307], [0.292, 0.0, 0.229], [0.273, 0.0, 0.148], [0.252, 0.0, 0.068], [0.242, 0.0, 0.02]]
SEAT_HEIGHT = 0.44
SEAT_THICKNESS = 0.046


def world(name):
    obj = bpy.data.objects[name]
    return numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def stretcher_height(name):
    points = world(name)
    return float(numpy.median(points[:, 2]))


def test_a_measured_leg_moves_the_stretchers_to_its_ring_and_a_measured_bow_carries_the_spindles(bridge):
    bridge.ok("new_scene")
    made = bridge.ok("wood_recipe", recipe="windsor_sack_back", name="w", params={"years": 0.5, "leg_stations": RING_LEG, "bow_path": ARCH})
    assert not made["misfits"], made["misfits"]
    ring_z = 0.5 * (SEAT_HEIGHT - SEAT_THICKNESS)
    for k in (0, 1):
        assert abs(stretcher_height(f"w_stretcher_{k}") - ring_z) < 0.012
    bow = world("w_bow")
    for i in range(7):
        top = world(f"w_spindle_{i}")
        highest = top[numpy.argmax(top[:, 2])]
        assert numpy.min(numpy.linalg.norm(bow - highest, axis=1)) < 0.03
    seat_top = world("w_seat")[:, 2].max()
    for k in range(4):
        assert world(f"w_leg_{k}")[:, 2].max() < seat_top + 0.004


def test_returning_a_recipe_leg_rebuilds_the_chair_with_every_joint_cut_again(bridge):
    bridge.ok("new_scene")
    first = bridge.ok("wood_recipe", recipe="windsor_sack_back", name="r", params={"years": 0.5})
    turned = bridge.ok("wood_turn", name="r_leg_2", stations=RING_LEG)
    assert turned["rebuilt"]["param"] == "leg_stations"
    assert sorted(turned["rebuilt"]["parts"]) == [f"r_leg_{k}" for k in range(4)]
    assert turned["rebuilt"]["calls"] == first["calls"]
    assert abs(stretcher_height("r_stretcher_0") - 0.5 * (SEAT_HEIGHT - SEAT_THICKNESS)) < 0.012
    seat_top = world("r_seat")[:, 2].max()
    assert all(world(f"r_leg_{k}")[:, 2].max() < seat_top + 0.004 for k in range(4))
    assert "r_leg_2_wedge" in bpy.data.objects


def test_a_measured_loop_replaces_the_bentwood_back_above_the_seat(bridge):
    bridge.ok("new_scene")
    made = bridge.ok("wood_recipe", recipe="bentwood_cafe", name="b", params={"years": 0.5, "loop_path": THONET_LOOP})
    assert "b_back" in made["parts"]
    back = world("b_back")
    assert back[:, 2].max() > 0.8
    assert back[:, 2].min() < 0.01


def test_a_square_span_leaves_the_blank_square(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="leg", species="oak", cut="riven", start=[0, 0, 0], end=[0, 0, 0.7], width=0.07, thickness=0.07, up=[1, 0, 0], seed=1)
    bridge.ok("wood_turn", name="leg", stations=[[0, 0.6], [0.5, 0.8], [0.7, 0.7], [0.75, 1.0], [1, 1.0]], diameter=0.07, squares=[[0.75, 1.0]], sanded=True)
    points = world("leg")
    block = points[(points[:, 2] > 0.56) & (points[:, 2] < 0.69)]
    turned = points[(points[:, 2] > 0.2) & (points[:, 2] < 0.3)]
    assert numpy.max(numpy.abs(block[:, :2])) < 0.0365 and numpy.max(numpy.linalg.norm(block[:, :2], axis=1)) > 0.045
    assert numpy.max(numpy.linalg.norm(turned[:, :2], axis=1)) < 0.0305


def run_all():
    run(globals())


if __name__ == "__main__":
    run_all()
