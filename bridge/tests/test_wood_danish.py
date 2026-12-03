import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run


def world(name):
    obj = bpy.data.objects[name]
    return numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def section_shape(points, z):
    ring = points[numpy.abs(points[:, 2] - z) < 0.006][:, :2]
    ring = ring - ring.mean(axis=0)
    radius = numpy.linalg.norm(ring, axis=1)
    return radius.max() / radius.min()


def test_a_sculpted_part_blends_from_round_to_square_along_its_length(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="leg", species="oak", cut="rift_sawn", start=[0, 0, 0], end=[0, 0, 0.5], width=0.045, thickness=0.045, seed=1)
    shaved = bridge.ok("wood_shave", name="leg", shape="sculpted", width=0.04, thickness=0.04, squareness=[[0, 0.0], [0.3, 0.0], [1, 1.0]], wander=0.0)
    points = world("leg")
    assert shaved["closed"]
    assert section_shape(points, 0.03) < 1.03, "round at the foot"
    assert section_shape(points, 0.47) > 1.2, "close to square at the top"


def test_a_lamination_bends_tighter_than_solid_wood_and_shows_its_plies(bridge):
    bridge.ok("new_scene")
    form = [[0.12 * math.cos(a), 0.12 * math.sin(a), 0.0] for a in numpy.linspace(0.0, math.pi, 30)]
    for name in ("solid", "laminated"):
        bridge.ok("wood_stock", name=name, species="oak", cut="rift_sawn", start=[-0.2, 1, 0], end=[0.2, 1, 0], width=0.04, thickness=0.025, seed=1)
    solid = bridge.call("wood_bend", name="solid", form=form)
    assert solid["ok"] is False or solid["result"]["bend"]["least_radius"] <= 0.12
    laminated = bridge.ok("wood_bend", name="laminated", form=form, plies=12)
    assert laminated["bend"]["plies"] == 12 and laminated["bend"]["springback_left"] <= 0.06 / 144 + 1e-9
    ply = numpy.array([item.value for item in bpy.data.objects["laminated"].data.attributes["ply"].data])
    assert ply.min() > -0.5 and ply.max() < 12.5 and numpy.ptp(ply) > 10.0
    assert bpy.data.objects["laminated"]["wood_plies"] == 12.0
    too_tight = bridge.call("wood_bend", name="solid", form=[[0.03 * math.cos(a), 0.03 * math.sin(a), 0.0] for a in numpy.linspace(0.0, math.pi, 30)], plies=4)
    assert not too_tight["ok"] and "plies" in too_tight["error"]["message"]


def test_a_four_corner_seat_builds_four_triangles_that_meet_in_the_middle(bridge):
    bridge.ok("new_scene")
    posts = {"fl": (-0.22, -0.19), "fr": (0.22, -0.19), "br": (0.18, 0.19), "bl": (-0.18, 0.19)}
    for key, (x, y) in posts.items():
        bridge.ok("wood_stock", name=f"post_{key}", species="oak", cut="riven", start=[x, y, 0], end=[x, y, 0.5], width=0.04, thickness=0.04)
    rails = {"front": ("fl", "fr", 0.43), "right": ("fr", "br", 0.41), "back": ("br", "bl", 0.43), "left": ("bl", "fl", 0.41)}
    for name, (a, b, z) in rails.items():
        bridge.ok("wood_stock", name=f"rail_{name}", species="oak", cut="riven", start=[*posts[a], z], end=[*posts[b], z], width=0.026, thickness=0.026)
    seat = bridge.ok("wood_weave", name="seat", rails=[f"rail_{n}" for n in ("front", "right", "back", "left")], material="cord", pattern="four_corner", years=10.0)
    assert seat["rounds"] > 30 and len(seat["strands"]) == 5 and seat["middle"] > 0
    corner = world("seat_corner_0")
    assert corner[:, 0].mean() < 0.0 and corner[:, 1].mean() < 0.05, "the first corner is the front left"
    top = corner[corner[:, 2] > 0.43 + 0.013 + 0.001]
    assert len(top) > 0 and top[:, 2].max() < 0.43 + 0.013 + 0.0035 * 2 + 0.008
    rush = bridge.ok("wood_weave", name="rush", rails=[f"rail_{n}" for n in ("front", "right", "back", "left")], material="rush", pattern="four_corner")
    assert rush["rounds"] < seat["rounds"]
    refused = bridge.call("wood_weave", name="tape", rails=[f"rail_{n}" for n in ("front", "right", "back", "left")], material="tape", pattern="four_corner")
    assert not refused["ok"]



def test_a_tape_seat_is_woven_in_two_layers_round_the_rails_in_two_colours(bridge):
    bridge.ok("new_scene")
    corners = {"fl": (-0.22, -0.19), "fr": (0.22, -0.19), "br": (0.17, 0.19), "bl": (-0.17, 0.19)}
    for name, (a, b, z) in {"front": ("fl", "fr", 0.42), "right": ("fr", "br", 0.40), "back": ("br", "bl", 0.42), "left": ("bl", "fl", 0.40)}.items():
        bridge.ok("wood_stock", name=f"rail_{name}", species="cherry", cut="riven", start=[*corners[a], z], end=[*corners[b], z], width=0.026, thickness=0.026)
    seat = bridge.ok("wood_weave", name="seat", rails=["rail_front", "rail_right", "rail_back", "rail_left"], material="tape", pattern="plain",
                     color=[0.04, 0.05, 0.11], weft_color=[0.62, 0.52, 0.36])
    warp, weft = world("seat_warp"), world("seat_weft")
    middle = warp[(numpy.abs(warp[:, 0]) < 0.05) & (numpy.abs(warp[:, 1]) < 0.05)]
    assert middle[:, 2].max() > 0.42 + 0.013 and middle[:, 2].min() < 0.42 - 0.013, "a top layer over the rails and a bottom layer under them"
    assert weft[:, 0].max() > 0.17 and weft[:, 0].min() < -0.17
    assert bpy.data.objects["seat_warp"].data.materials[0].name != bpy.data.objects["seat_weft"].data.materials[0].name
    assert seat["warps"] >= 10 and seat["wefts"] >= 11


if __name__ == "__main__":
    run(globals())
