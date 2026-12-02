"""Builds the artifacts whose bytes must match on every host and writes the sha256 of each to hashes.json.

Run: blender -b --factory-startup --python test/host_hashes.py -- <out dir> <artifact>[,<artifact>...]"""

import hashlib
import json
import os
import struct
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bridge"))

from blendworks_bridge.core import Handler

RIVER = [[x + 15.0, y + 15.0, 0.0] for x, y in [(-14.0, -3.0), (-6.0, 0.0), (2.0, 1.0), (8.0, -1.0), (14.0, 1.0)]]


def runner(folder):
    handler = Handler(folder, allow_python=False, desktop=False)

    def cmd(name, /, **args):
        reply = handler.handle({"cmd": name, "args": args})
        if not reply["ok"]:
            raise RuntimeError(f"{name}: {reply['error']['message']}")
        return reply["result"]

    return cmd


def mesh_digest(names):
    digest = hashlib.sha256()
    for name in sorted(names):
        obj = bpy.data.objects[name]
        if obj.type != "MESH":
            continue
        data = obj.data
        digest.update(name.encode())
        coordinates = [0.0] * (len(data.vertices) * 3)
        data.vertices.foreach_get("co", coordinates)
        digest.update(struct.pack(f"<{len(coordinates)}f", *coordinates))
        for attribute in sorted(data.attributes, key=lambda attribute: attribute.name):
            if attribute.name.startswith(".") or attribute.data_type not in {"FLOAT", "FLOAT_VECTOR", "INT", "FLOAT2"}:
                continue
            width = {"FLOAT": 1, "INT": 1, "FLOAT2": 2, "FLOAT_VECTOR": 3}[attribute.data_type]
            field = "value" if width == 1 else "vector"
            values = [0] * (len(attribute.data) * width)
            attribute.data.foreach_get(field, values)
            digest.update(attribute.name.encode())
            digest.update(struct.pack(f"<{len(values)}{'i' if attribute.data_type == 'INT' else 'f'}", *values))
    return digest.hexdigest()


def file_digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def eroded_heightfield(cmd, folder):
    cmd("new_scene")
    cmd("heightfield", name="T", size=[64.0, 64.0], resolution=33, height=30.0, base_height=40.0, form="none", seed=5, scale=32.0, octaves=4, hurst=0.8, mode="ridged", ridge_offset=1.0)
    cmd("erode", name="T", mode="hydraulic", droplets=3000, seed=2)
    return mesh_digest(["T"])


def tree_skeleton(cmd, folder):
    cmd("new_scene")
    cmd("grow_tree", name="broadleaf", height=6.0, trunk_height=1.5, crown_radius=2.0, points=700, influence=0.9, kill=0.2, step=0.12, seed=4, exponent=2.2)
    skeleton = bpy.data.objects["broadleaf"]["blendworks_skeleton"].to_dict()
    return hashlib.sha256(json.dumps(skeleton, sort_keys=True).encode()).hexdigest()


def cover_layout(cmd, folder):
    cmd("new_scene")
    cmd("heightfield", name="land", size=[30.0, 30.0], resolution=150, height=1.2, scale=14.0, octaves=4, hurst=0.75, seed=11)
    cmd("liquid_body", kind="river", name="river", ground=["land"], path=RIVER, width=3.0, depth=0.5, seed=5)
    cmd("meadow_fields", targets=["land"], seed=5)
    cmd("add_camera", name="eye", location=[15.0, 9.0, 1.4], target=[15.0, 15.0, 0.3])
    before = set(bpy.data.objects.keys())
    cmd("ground_cover", target="land", preset="meadow", camera="eye", near=6.0, view_only=True, budget=200_000, seed=5)
    return mesh_digest(set(bpy.data.objects.keys()) - before)


def character(cmd, folder):
    sys.path.insert(0, os.path.join(HERE, "..", "scenes"))
    import character_models

    cmd("new_scene")
    meshes, _ = character_models.hero(cmd)
    cmd("export", path="hero.glb", names=meshes)
    return file_digest(os.path.join(folder, "hero.glb"))


ARTIFACTS = {"eroded-heightfield": eroded_heightfield, "tree-skeleton": tree_skeleton, "cover-layout": cover_layout, "character": character}


def main():
    folder, names = sys.argv[sys.argv.index("--") + 1:][:2]
    os.makedirs(folder, exist_ok=True)
    cmd = runner(folder)
    hashes = {name: ARTIFACTS[name](cmd, folder) for name in names.split(",")}
    with open(os.path.join(folder, "hashes.json"), "w", encoding="utf-8") as handle:
        json.dump(hashes, handle, indent=1)


main()
