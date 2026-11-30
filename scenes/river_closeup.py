"""A close view of a small river reach: water first, a cobble and boulder shore, its waterside plants, sediment and drift
line, a low camera near the water that compose_camera stands with the river leading into the frame. Every render setting
is the default.

Run: blender -b --factory-startup --python scenes/river_closeup.py -- <out dir> [--profile smoke|final]"""

import os
import sys

import bpy
import numpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge.core import Handler

import scene_profile

PROFILE = scene_profile.load("river-closeup")

import to_the_horizon

OUT = PROFILE.out
TIME = os.environ.get("BLENDWORKS_TIME", "morning")
EYE = [1.2, 2.0]
HANDLER = None


def cmd(name, /, **args):
    reply = HANDLER.handle({"cmd": name, "args": args})
    if not reply["ok"]:
        raise RuntimeError(f"{name}: {reply['error']['message']}")
    return reply["result"]


def heights(name):
    obj = bpy.data.objects[name]
    return numpy.array([list(obj.matrix_world @ v.co) for v in obj.data.vertices])


def main():
    global HANDLER
    HANDLER = Handler(OUT, allow_python=False, desktop=False)
    os.makedirs(OUT, exist_ok=True)
    cmd("new_scene")
    cmd("heightfield", name="land", size=[60.0, 60.0], resolution=500, height=1.6, scale=22.0, octaves=5, hurst=0.75, seed=11)
    path = [[x + 30.0, y + 30.0, 0.0] for x, y in [(-29.0, -6.0), (-16.0, -2.0), (-6.0, 1.5), (3.0, 0.5), (12.0, -2.5), (22.0, -1.0), (29.0, 2.0)]]
    cmd("material_procedural", name="bank", soil={"moisture": 0.45, "pebbles": 0.8})
    cmd("assign_material", name="land", material="bank")
    river = cmd("liquid_body", kind="river", name="river", ground=["land"], path=path, width=5.0, depth=0.7, wind={"speed": 1.5, "direction": 90.0}, seed=5)
    cmd("material_procedural", name="rock", stone={"lithology": "granite", "lichen": 0.25, "moss": 0.3})
    stones = cmd("shore_stones", target="land", name="shore_rocks", material="rock", shore_width=1.8, shore_depth=0.45, cluster_density=0.3,
                 per_cluster=14.0, cluster_radius=0.8, size_range=[0.06, 0.9], worked_distance=1.2, shore_wet=0.35, seed=4, max_count=900)
    cmd("weather", preset="fair_cumulus", time_of_day=TIME, seed=2, haze=False)
    cmd("atmosphere")
    cmd("distant_land", terrain=["land"], style="rolling", seed=11)
    w = heights("river")
    reach = w[(w[:, 0] > 32.0) & (w[:, 0] < 34.0)]
    subject = [33.0, float(numpy.median(reach[:, 1])), float(reach[:, 2].max())]
    rocks = stones.get("objects") or [stones["name"]]
    cmd("meadow_fields", targets=["land"], seed=5, shade=rocks, obstacles=rocks)
    cmd("compose_camera", name="eye", point=subject, radius=3.0, ground=["land"], must_see=["water"], horizon="above", anchors=rocks, eye_height=EYE, lens=[18.0, 35.0],
        distance=[4.0, 30.0], cover={"target": "land", "preset": "meadow"})
    to_the_horizon.living_land(cmd, ["land"], "DistantLand", "eye", species=("willow", "oak", "birch"), seed=11)
    cmd("ground_cover", target="land", preset="meadow", camera="eye", near=8.0, view_only=True, budget=PROFILE.budget(3_000_000), obstacles=rocks, seed=5)
    cmd("save_blend", path=f"river-{TIME}.blend")
    cmd("render_final", **PROFILE.shot(f"river-{TIME}.png", "eye"))


main()
