FIXTURE_DEPS = ("bridge/blendworks_bridge",)
import math
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "bridge"))

import bpy
import numpy
from mathutils import Matrix

from blendworks_bridge.core import Handler
from blendworks_bridge.packs.vegetation.tree_skeleton import PROPERTY, plain

SPECIES = ("oak", "birch", "pine", "willow", "maple", "olive")
SPACING = 16.0
GRID = 4
SKELETON_DIGITS = 7


def on_grid(names):
    for name in names:
        obj = bpy.data.objects[name]
        if obj.type != "MESH":
            continue
        points = numpy.zeros(3 * len(obj.data.vertices))
        obj.data.vertices.foreach_get("co", points)
        obj.data.vertices.foreach_set("co", numpy.round(points, GRID))
        obj.data.update()
        if PROPERTY in obj:
            skeleton = plain(obj[PROPERTY])
            for key in ("position", "radius"):
                skeleton[key] = [round(value, SKELETON_DIGITS + (2 if key == "radius" else 0)) for value in skeleton[key]]
            obj[PROPERTY] = skeleton


def snap_crown(name):
    """Put every cluster of an instanced crown on a 1/64 m grid and a right-angle turn about Z, and its prototypes on
    the grid, so every platform writes the same instances."""
    mesh = bpy.data.objects[name].data
    count = len(mesh.vertices)
    flags = numpy.zeros(count, dtype=bool)
    mesh.attributes["cluster_point"].data.foreach_get("value", flags)
    matrices = numpy.zeros(16 * count, dtype=numpy.float32)
    mesh.attributes["crown_transform"].data.foreach_get("value", matrices)
    matrices = matrices.reshape(-1, 4, 4).transpose(0, 2, 1)
    points = numpy.zeros(3 * count)
    mesh.vertices.foreach_get("co", points)
    points = numpy.round(points.reshape(-1, 3), GRID)
    for index in numpy.flatnonzero(flags):
        quarter = round(math.atan2(matrices[index, 1, 0], matrices[index, 0, 0]) / (0.5 * math.pi))
        snapped = numpy.array(Matrix.Rotation(quarter * 0.5 * math.pi, 4, "Z"))
        snapped[:3, 3] = numpy.round(matrices[index, :3, 3] * 64.0) / 64.0
        matrices[index] = snapped
        points[index] = snapped[:3, 3]
    mesh.attributes["crown_transform"].data.foreach_set("value", matrices.transpose(0, 2, 1).ravel())
    mesh.vertices.foreach_set("co", points.ravel())
    mesh.update()


def main():
    folder = sys.argv[sys.argv.index("--") + 1 :][0]
    os.makedirs(folder, exist_ok=True)
    handler = Handler(folder, allow_python=False, desktop=False)

    def cmd(name, /, **args):
        reply = handler.handle({"cmd": name, "args": args})
        if not reply["ok"]:
            raise RuntimeError(f"{name}: {reply['error']['message']}")
        return reply["result"]

    cmd("new_scene")
    barks = []
    for index, species in enumerate(SPECIES):
        cmd("grow_tree", name=species, preset=species, seed=index + 1, location=[SPACING * index, 0.0, 0.0], limit=0)
        bark = cmd("tree_mesh", name=species, ring_segments={"min": 5, "max": 10, "per_metre": 12.0}, rings_per_segment=1)["name"]
        barks.append(bark)
    on_grid(barks)
    cmd("export", path="barks.glb", names=barks)
    cmd("new_scene")
    cmd("grow_tree", name="maple", preset="maple", seed=4, limit=0)
    bark = cmd("tree_mesh", name="maple", ring_segments={"min": 5, "max": 10, "per_metre": 12.0}, rings_per_segment=1)["name"]
    linked = cmd("tree_leaves", name=bark, seed=4, realize=False)["name"]
    on_grid([bark])
    snap_crown(linked)
    cmd("export", path="linked.glb")
    shutil.rmtree(os.path.join(folder, ".blendworks"), ignore_errors=True)


main()
