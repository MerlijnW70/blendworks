"""A close view of a small river reach: water first, a cobble and boulder shore, its waterside plants, sediment and drift
line, a low camera near the water. Every render setting is the default.

Run: blender -b --factory-startup --python docs/examples/river_closeup.py -- <out dir>"""

import os
import sys

import bpy
import numpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "bridge"))

from blendworks_bridge import Handler

OUT = os.path.abspath(sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.join(os.getcwd(), "river-closeup"))
TIME = os.environ.get("BLENDWORKS_TIME", "morning")
SAMPLES = int(os.environ.get("BLENDWORKS_SHOT_SAMPLES", "256"))
WIDTH = int(os.environ.get("BLENDWORKS_SHOT_WIDTH", "1600"))
HEIGHT = int(os.environ.get("BLENDWORKS_SHOT_HEIGHT", "900"))
SECONDS = float(os.environ.get("BLENDWORKS_SHOT_SECONDS", "300"))
DEVICE = os.environ.get("BLENDWORKS_DEVICE", "auto")
EYE = 1.1
HANDLER = None


def cmd(name, /, **args):
    reply = HANDLER.handle({"cmd": name, "args": args})
    if not reply["ok"]:
        raise RuntimeError(f"{name}: {reply['error']['message']}")
    return reply["result"]


def heights(name):
    obj = bpy.data.objects[name]
    return numpy.array([list(obj.matrix_world @ v.co) for v in obj.data.vertices])


def ground_at(h, x, y):
    return float(h[numpy.argmin(numpy.hypot(h[:, 0] - x, h[:, 1] - y)), 2])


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
    h = heights("land")
    level = river.get("level", None)
    w = heights("river")
    near = w[(w[:, 0] > 22.0) & (w[:, 0] < 24.0)]
    edge_y = float(near[:, 1].min())
    water_z = float(numpy.median(near[:, 2]))
    cx, cy = 23.0, edge_y - 0.35
    cam = [cx, cy, max(ground_at(h, cx, cy), water_z) + EYE]
    far = w[(w[:, 0] > 32.0) & (w[:, 0] < 34.0)]
    look = [33.0, float(numpy.median(far[:, 1])) + 1.0, float(numpy.median(far[:, 2])) + 0.05]
    cmd("add_camera", name="eye", location=cam, target=look, lens=24.0)
    cmd("ground_cover", target="land", preset="meadow", camera="eye", near=8.0, view_only=True, budget=3_000_000, obstacles=stones.get("objects") or [stones["name"]], seed=5)
    cmd("save_blend", path=f"river-{TIME}.blend")
    cmd("render_final", path=f"river-{TIME}.png", camera="eye", width=WIDTH, height=HEIGHT, samples=SAMPLES, time_limit=SECONDS, device=DEVICE, preview=False)


main()
