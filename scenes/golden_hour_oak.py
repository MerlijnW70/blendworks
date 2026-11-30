"""The Old Oak at Golden Hour: a lone gnarled oak on a grassy hill crest, low sun behind it, boulders half sunk below.
compose_camera stands both cameras: a low one with the boulders before it, and a wide one farther down the hill.

Run: blender -b --factory-startup --python scenes/golden_hour_oak.py -- <out dir> [--profile smoke|final]"""

import os
import sys

import numpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge.core import Handler

import scene_kit
import scene_profile

PROFILE = scene_profile.load("golden-hour-oak")

import to_the_horizon

SIZE = 160.0
WEAR = {"material": "granite", "edge": 20.0, "breaks": 2, "break_depth": 0.4, "chips": 5, "chip_depth": 0.08, "weathering": 0.06, "passes": 1, "noise": 0.005, "noise_scale": 0.25}


def main():
    os.makedirs(PROFILE.out, exist_ok=True)
    cmd = scene_kit.runner(Handler(PROFILE.out, allow_python=False, desktop=False))
    cmd("new_scene")
    cmd("heightfield", name="hill", size=[SIZE, SIZE], resolution=PROFILE.choose(320, 640), height=24.0, scale=90.0, octaves=5, hurst=0.8, seed=21,
        attributes=["slope", "height"])
    cmd("material_procedural", name="meadow_ground", grass_ground={"density": 0.7, "dryness": 0.45})
    cmd("assign_material", name="hill", material="meadow_ground")
    h = scene_kit.points("hill")
    centre = h[(numpy.abs(h[:, 0] - SIZE / 2) < 30.0) & (numpy.abs(h[:, 1] - SIZE / 2) < 30.0)]
    top = centre[numpy.argmax(centre[:, 2])]
    tx, ty, tz = float(top[0]), float(top[1]), float(top[2])

    cmd("grow_tree", name="oak", preset="gnarled_oak", seed=7, points=PROFILE.choose(1500, 4000), location=[tx, ty, tz - 0.05], limit=0, height=18.0,
        trunk_height=3.2, crown_radius=11.0)
    cmd("material_procedural", name="bark", bark={"grain": "y", "coordinates": "uv", "fissure_spacing": 0.035, "bump": 12.0})
    cmd("material_procedural", name="leaf", leaf={"cutout": True})
    cmd("tree_mesh", name="oak", bark_material="bark", wood_material="bark", root_material="bark", flare={"amount": 0.8, "lobes": 0.9})
    cmd("tree_leaves", name="oak_bark", leaves_name="oak_leaves", material="leaf", species="oak", seed=7, detail=PROFILE.choose("low", "full"))

    cmd("material_procedural", name="granite", stone={"lithology": "granite", "lichen": 0.4, "moss": 0.15})
    boulders = []
    for index, (dx, dy, size, yaw) in enumerate([(13.0, -4.5, [2.8, 2.0, 1.4], 25.0), (15.5, -2.2, [1.4, 1.1, 0.9], -40.0), (10.0, 1.5, [1.9, 1.4, 1.0], 70.0)]):
        x, y = tx + dx, ty + dy
        name = f"boulder_{index}"
        scene_kit.stone(cmd, name, size, [x, y], scene_kit.ground_at(h, x, y), 31 + 7 * index, yaw, WEAR, sink=0.4)
        boulders.append(name)

    cmd("weather", preset="clear", time_of_day="golden_hour", seed=2)
    cmd("atmosphere")
    cmd("distant_land", terrain=["hill"], style="rolling", seed=21)

    cmd("meadow_fields", targets=["hill"], seed=5, shade=["oak_bark", *boulders], obstacles=["oak_bark", *boulders])
    cover = {"target": "hill", "preset": "meadow"}
    oak = ["oak_bark", "oak_leaves"]
    cmd("compose_camera", name="eye", subject=oak, ground=["hill"], must_see=["horizon"], anchors=boulders, sun="backlit", eye_height=[0.5, 0.8],
        lens=[24.0, 50.0], distance=[15.0, 45.0], cover=cover)
    cmd("compose_camera", name="wide", subject=oak, ground=["hill"], must_see=["horizon"], sun="backlit", eye_height=[1.5, 2.5], lens=[24.0, 35.0],
        distance=[50.0, 110.0], cover=cover, active=False)
    to_the_horizon.living_land(cmd, ["hill"], "DistantLand", "eye", species=("oak", "maple", "birch"), seed=21, view_only=False)
    cmd("ground_cover", target="hill", preset="meadow", cameras=["eye", "wide"], near=16.0, view_only=True, budget=PROFILE.budget(6_000_000),
        obstacles=["oak_bark", *boulders], trees=["oak_bark"], seed=5, wind=True)
    cmd("save_blend", path="golden-hour-oak.blend")
    for camera in ("eye", "wide"):
        cmd("render_final", **PROFILE.shot(f"oak-{camera}.png", camera))


main()
