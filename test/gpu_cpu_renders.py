"""Renders a product, an interior and a landscape on the CPU at two seeds and on the GPU at the first seed, all denoised, and writes how far the GPU image lies from the CPU image next to the seed-to-seed noise of each scene.

Run: blender -b --factory-startup --python test/gpu_cpu_renders.py -- <out dir>"""

import json
import os
import sys

import bpy
import numpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))

from blendworks_bridge.core import Handler, device

SHOT = {"width": 160, "height": 90, "samples": 32, "denoise": True, "preview": False}
SEEDS = (1, 2)


def runner(folder):
    handler = Handler(folder, allow_python=False, desktop=False)

    def cmd(name, /, **args):
        reply = handler.handle({"cmd": name, "args": args})
        if not reply["ok"]:
            raise RuntimeError(f"{name}: {reply['error']['message']}")
        return reply["result"]

    return cmd


def product(cmd):
    cmd("add_primitive", type="plane", name="Table", size=4.0)
    cmd("material_procedural", name="Wood", wood={})
    cmd("assign_material", name="Table", material="Wood")
    cmd("add_primitive", type="sphere", name="Ball", radius=0.3, location=[0.0, 0.0, 0.3])
    cmd("material_procedural", name="Brass", brass={})
    cmd("assign_material", name="Ball", material="Brass")
    cmd("sky", sun={"elevation": 35.0, "azimuth": 200.0})
    cmd("add_camera", name="Eye", location=[0.0, -1.6, 0.7], target=[0.0, 0.0, 0.3])


def interior(cmd):
    cmd("room", rooms=[{"name": "Living", "plan": [[0.0, 0.0], [5.0, 0.0], [5.0, 4.0], [0.0, 4.0]]}], openings=[{"name": "w", "at": [2.5, 0.0]}])
    cmd("sky", sun={"elevation": 30.0, "azimuth": 170.0})
    cmd("add_camera", name="Eye", location=[4.2, 3.4, 1.5], target=[1.0, 0.5, 1.0])


def landscape(cmd):
    cmd("heightfield", name="Land", size=[200.0, 200.0], resolution=120, height=25.0, scale=60.0, octaves=5, seed=3)
    cmd("sky", sun={"elevation": 20.0, "azimuth": 120.0})
    cmd("add_camera", name="Eye", location=[0.0, -95.0, 30.0], target=[0.0, 20.0, 5.0])


SCENES = {"product": product, "interior": interior, "landscape": landscape}


def pixels(path):
    image = bpy.data.images.load(path)
    values = numpy.array(image.pixels[:], dtype=numpy.float64).reshape(-1, 4)[:, :3]
    bpy.data.images.remove(image)
    return values


def difference(one, two):
    return float(numpy.mean(numpy.abs(one - two)))


def main():
    folder = sys.argv[sys.argv.index("--") + 1]
    os.makedirs(folder, exist_ok=True)
    cmd = runner(folder)
    choice = device.choose_device("auto")
    gpu = choice.device == "gpu"
    results = {"gpu": gpu, "reason": choice.fallback, "scenes": {}}
    if gpu:
        for name, build in SCENES.items():
            cmd("new_scene")
            build(cmd)
            shots = {}
            for label, seed, chosen in (("cpu", SEEDS[0], "cpu"), ("cpu_other_seed", SEEDS[1], "cpu"), ("gpu", SEEDS[0], "gpu")):
                path = f"{name}-{label}.png"
                cmd("render_final", path=path, camera="Eye", seed=seed, device=chosen, **SHOT)
                shots[label] = pixels(os.path.join(folder, path))
            results["scenes"][name] = {"gpu_against_cpu": difference(shots["gpu"], shots["cpu"]), "seed_noise": difference(shots["cpu_other_seed"], shots["cpu"])}
    with open(os.path.join(folder, "gpu-cpu.json"), "w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=1)


main()
