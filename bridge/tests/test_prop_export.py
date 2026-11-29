"""Props bake to image textures and export to .glb, and the file reads back with the same parts, triangles, size and UVs."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run

from prop_helpers import bounds, build

CHANNELS = ["base_color", "roughness", "metallic", "normal"]


def triangles(objects):
    return sum(sum(len(polygon.vertices) - 2 for polygon in obj.data.polygons) for obj in objects)


def meshes():
    return [obj for obj in bpy.data.objects if obj.type == "MESH"]


def world_box(objects):
    points = numpy.concatenate([numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices]) for obj in objects])
    return points.min(axis=0), points.max(axis=0)


def test_props_bake_export_and_round_trip(bridge):
    for kind in ("furniture/stool", "container/jar", "tool/hammer"):
        bridge.ok("new_scene")
        result = build(bridge, kind, 1, materials=True)
        parts = [part["name"] for part in result["parts"]]
        bridge.ok("bake", names=parts, channels=CHANNELS, size=64, samples={key: 1 for key in CHANNELS}, rewire=True, device="cpu", margin=2,
                  time_limit=600.0, prefix="prop")
        low, high = bounds("prop")
        expected = triangles(bpy.data.objects[name] for name in parts)
        path = f"{kind.split('/')[1]}.glb"
        bridge.ok("export", path=path, names=parts)
        assert os.path.getsize(os.path.join(bridge.workspace, path)) > 10_000
        bridge.ok("new_scene")
        bridge.ok("import", path=path)
        read = meshes()
        assert sorted(obj.name for obj in read) == sorted(parts), (kind, sorted(obj.name for obj in read))
        assert triangles(read) == expected, (kind, triangles(read), expected)
        back_low, back_high = world_box(read)
        assert numpy.abs(back_low - low).max() < 1e-4 and numpy.abs(back_high - high).max() < 1e-4, (kind, back_low, low, back_high, high)
        for obj in read:
            assert obj.data.uv_layers and obj.data.materials[0] is not None, obj.name
            assert any(node.type == "TEX_IMAGE" for node in obj.data.materials[0].node_tree.nodes), obj.name


run(globals())
