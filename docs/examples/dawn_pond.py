"""First Light on a Hidden Pond: a still pond in a grassy hollow at dawn, a lichened granite boulder half in the water
before the lens, birches on the far bank, thin mist on the water, low sun behind the trees.

Run: blender -b --factory-startup --python docs/examples/dawn_pond.py -- <out dir> [--profile smoke|final]"""

import os
import sys

import numpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "bridge"))
sys.path.insert(0, HERE)

from blendworks_bridge import Handler

import scene_kit
import scene_profile

PROFILE = scene_profile.load("dawn-pond")
SUN_ELEV = 6.0
SUN_AZ = 95.0
SIZE = 160.0
WEAR = {"material": "granite", "edge": 24.0, "breaks": 3, "break_depth": 0.4, "chips": 5, "chip_depth": 0.08, "weathering": 0.1, "noise": 0.008, "noise_scale": 0.3}
cmd = None


def birch(name, x, y, z, seed, height):
    cmd("grow_tree", name=name, preset="birch", seed=seed, location=[x, y, z - 0.05], height=height, limit=0)
    cmd("tree_mesh", name=name, bark_material="birch_bark", wood_material="birch_bark", root_material="birch_bark")
    cmd("tree_leaves", name=f"{name}_bark", leaves_name=f"{name}_leaves", material="birch_leaf", species="birch", seed=seed,
        detail=PROFILE.choose("low", "full"))
    return f"{name}_bark"


def main():
    global cmd
    os.makedirs(PROFILE.out, exist_ok=True)
    cmd = scene_kit.runner(Handler(PROFILE.out, allow_python=False, desktop=False))
    cmd("new_scene")
    cmd("heightfield", name="land", size=[SIZE, SIZE], resolution=PROFILE.choose(320, 640), height=7.0, scale=45.0, octaves=5, hurst=0.75, seed=8)
    cmd("material_procedural", name="meadow_ground", grass_ground={"density": 0.8, "dryness": 0.3})
    cmd("assign_material", name="land", material="meadow_ground")
    h = scene_kit.points("land")
    inner = h[(numpy.abs(h[:, 0] - SIZE / 2) < 25.0) & (numpy.abs(h[:, 1] - SIZE / 2) < 25.0)]
    low = inner[numpy.argmin(inner[:, 2])]
    pond = cmd("liquid_body", kind="pond", name="pond", ground=["land"], point=[float(low[0]), float(low[1]), 0.0], depth=0.7,
               wind={"speed": 0.12, "direction": 90.0}, seed=3)
    level = float(pond["level"])
    w = scene_kit.points("pond")
    cy = float(w[:, 1].mean())
    west = w[w[:, 0] < w[:, 0].min() + 1.5]
    ex, ey = float(numpy.median(west[:, 0])), float(numpy.median(west[:, 1]))
    cmd("material_procedural", name="granite", stone={"lithology": "granite", "lichen": 0.6, "moss": 0.3})
    cmd("material_procedural", name="birch_bark", bark={"grain": "y", "coordinates": "uv", "color": [0.72, 0.7, 0.66], "fissure_color": [0.05, 0.045, 0.04],
                                                        "fissure_spacing": 0.06, "fissure_depth": 0.3, "bump": 3.0})
    cmd("material_procedural", name="birch_leaf", leaf={"cutout": True, "leaf_type": "broadleaf"})
    fx = float(w[:, 0].max()) + 2.5
    trunks = []
    for i, (dy, dx, tall) in enumerate([(-6.0, 0.0, 15.0), (-1.5, 2.5, 17.0), (3.0, 0.8, 13.5), (7.5, 3.5, 16.0), (11.0, 1.0, 12.5)]):
        x, y = fx + dx, cy + dy
        trunks.append(birch(f"birch_{i}", x, y, scene_kit.ground_at(h, x, y), 70 + i, tall))

    eye = [ex - 1.0, ey - 1.0, level + 0.42]
    look = [fx, cy + 2.0, level + 3.2]
    d = numpy.array(look[:2]) - numpy.array(eye[:2])
    d = d / numpy.linalg.norm(d)
    left = numpy.array([-d[1], d[0]])
    b = numpy.array(eye[:2]) + d * 4.2 + left * 1.6
    scene_kit.stone(cmd, "boulder", [1.8, 1.35, 1.1], [float(b[0]), float(b[1])], level - 0.45, 41, 30.0, WEAR)
    c = numpy.array(eye[:2]) + d * 6.5 + left * 0.2
    scene_kit.stone(cmd, "stone_b", [0.6, 0.5, 0.4], [float(c[0]), float(c[1])], level - 0.25, 57, -20.0, WEAR)
    cmd("add_camera", name="eye", location=eye, target=look, lens=24.0)
    cmd("weather", preset="clear", sun={"elevation": SUN_ELEV, "azimuth": SUN_AZ}, wind=0.4, seed=2)
    cmd("valley_mist", ground=["land", "pond"], radius=120.0, valley_width=40.0, thickness=3.5, fade=3.0,
        conditions={"wind": 0.4, "humidity": 0.98, "sun_elevation": SUN_ELEV, "sun_azimuth": SUN_AZ})
    cmd("atmosphere")
    obstacles = ["boulder", "stone_b", *trunks]
    cmd("meadow_fields", targets=["land"], seed=5, shade=obstacles, obstacles=obstacles)
    cmd("ground_cover", target="land", preset="meadow", camera="eye", near=18.0, view_only=True, budget=PROFILE.budget(6_000_000),
        obstacles=obstacles, trees=trunks, seed=6, wind=True)
    cmd("save_blend", path="dawn-pond.blend")
    cmd("render_final", **PROFILE.shot("dawn-pond.png", "eye"))


main()
