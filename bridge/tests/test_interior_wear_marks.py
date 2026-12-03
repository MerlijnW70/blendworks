import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np

from harness import run

from blendworks_bridge.packs.interiors import floor_build, floor_materials, floor_patterns, joinery_materials
from blendworks_bridge.packs.interiors.commands.floor_finish import pattern_params
from blendworks_bridge.packs.interiors.commands.trim import scuffs

STRIP = (1.6, 0.12)
BAKE = 256


class Context:
    scene = property(lambda self: bpy.context.scene)
    view_layer = property(lambda self: bpy.context.view_layer)


def strip_with(material):
    mesh = bpy.data.meshes.new("strip")
    width, height = STRIP
    mesh.from_pydata([(-width / 2.0, 0.0, 0.0), (width / 2.0, 0.0, 0.0), (width / 2.0, 0.0, height), (-width / 2.0, 0.0, height)], [], [(0, 1, 2, 3)])
    layer = mesh.uv_layers.new(name="UVMap")
    for loop, uv in zip(layer.data, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        loop.uv = uv
    obj = bpy.data.objects.new("strip", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mesh.materials.append(material)
    return obj


def baked_lightness(bridge, name):
    bridge.ok("bake", names=[name], channels=["base_color"], size=BAKE, prefix=name, samples={"base_color": 1})
    image = bpy.data.images[f"{name}_base_color"]
    pixels = np.array(image.pixels[:]).reshape(image.size[1], image.size[0], 4)
    return pixels[:, :, :3].mean(axis=2)


def mark_runs(row, dark):
    runs, length = [], 0
    for value in row:
        if value < dark:
            length += 1
        elif length:
            runs.append(length)
            length = 0
    return runs + ([length] if length else [])


def test_skirting_marks_gather_at_the_floor_in_soft_marks_of_many_lengths(bridge):
    bridge.ok("new_scene")
    material = joinery_materials.paint(Context(), "scuffed", 1.0)
    scuffs(material, 0.0, [(0.0, 0.0, 0.0)], joinery_materials.PAINT, 1.0, 3)
    strip_with(material)
    lightness = baked_lightness(bridge, "strip")
    clean = float(np.percentile(lightness, 95))
    darkening = np.clip(clean - lightness, 0.0, None)
    rows = darkening.shape[0]
    low, high = darkening[: rows // 4].mean(), darkening[rows // 2:].mean()
    assert low > 0.01 and low > 4.0 * high, (low, high)
    runs = [run for row in lightness[: rows // 4] for run in mark_runs(row, clean - 0.05)]
    assert len(runs) > 20, len(runs)
    lengths = np.array(runs, dtype=float)
    assert lengths.std() / lengths.mean() > 0.6, (lengths.mean(), lengths.std())
    partial = darkening[: rows // 4][darkening[: rows // 4] > 0.02]
    assert np.percentile(partial, 25) < 0.5 * np.percentile(partial, 90), np.percentile(partial, [25, 90])


def test_old_floorboards_open_uneven_gaps_and_lie_within_a_log_of_their_pith(bridge):
    bridge.ok("new_scene")
    outline = [(0.0, 0.0), (3.0, 0.0), (3.0, 2.0), (0.0, 2.0)]
    params = pattern_params({"pattern": "planks", "angle": 0.0, "stagger": 0.3, "seed": 2})
    elements = floor_patterns.lay(outline, "planks", params)
    gaps = {}
    for shrinkage in (0.0, 0.0024):
        obj, _ = floor_build.build(Context(), f"floor_{shrinkage}", elements, 0.0, 0.015, 0.0, 0.0, 2, [bpy.data.materials.new("board")], 0, shrinkage)
        tops = {}
        uv = obj.data.uv_layers["UVMap"].data
        for polygon in obj.data.polygons:
            if polygon.normal.z > 0.99 and polygon.center.z > 0.014:
                ys = [obj.data.vertices[index].co.y for index in polygon.vertices]
                tops.setdefault(round(polygon.center.y, 1), []).append((min(ys), max(ys)))
                across = [uv[index].uv[1] for index in polygon.loop_indices]
                assert all(abs(value) <= floor_build.LOG_HALF + 0.1 * math.exp(floor_build.GROWTH_SPREAD) for value in across), across
        rows = sorted((min(a for a, _ in spans), max(b for _, b in spans)) for spans in tops.values())
        gaps[shrinkage] = np.array([below[0] - above[1] for above, below in zip(rows, rows[1:])])
    assert gaps[0.0].std() < 1e-5
    assert gaps[0.0024].std() > 2e-4 and gaps[0.0024].max() > gaps[0.0].max()
    sawn = floor_materials.SAWN
    assert sawn["pith_distance"] > 0.0 and sawn["pith_slope"] * floor_build.PITH_RUN + sawn["pith_distance"] < 0.25


def board_tops(obj):
    tops = [polygon for polygon in obj.data.polygons if polygon.normal.z > 0.99 and polygon.center.z > 0.0135]
    return np.array([polygon.center.z for polygon in tops]), np.array([polygon.normal.z for polygon in tops])


def test_old_boards_settle_at_small_steps_and_lean_while_new_ones_lie_level(bridge):
    bridge.ok("new_scene")
    outline = [(0.0, 0.0), (3.0, 0.0), (3.0, 2.0), (0.0, 2.0)]
    elements = floor_patterns.lay(outline, "planks", pattern_params({"pattern": "planks", "angle": 0.0, "stagger": 0.3, "seed": 4}))
    level = floor_build.build(Context(), "level", elements, 0.0, 0.015, 0.0, 0.0, 4, [bpy.data.materials.new("b")], 0, 0.0, 0.0)
    old = floor_build.build(Context(), "old", elements, 0.0, 0.015, 0.0, 0.0, 4, [bpy.data.materials.new("c")], 0, 0.0, 0.0008)
    heights, normals = board_tops(level[0])
    assert heights.std() < 1e-6 and normals.min() > 0.999999
    heights, normals = board_tops(old[0])
    assert 1e-4 < heights.std() < 5e-4 and np.ptp(heights) < 0.0009, (heights.std(), np.ptp(heights))
    assert normals.min() < 0.999998


def floor_plate(name):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(-0.5, -0.15, 0.0), (0.5, -0.15, 0.0), (0.5, 0.15, 0.0), (-0.5, 0.15, 0.0)], [], [(0, 1, 2, 3)])
    layer = mesh.uv_layers.new(name="UVMap")
    for loop, uv in zip(layer.data, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        loop.uv = uv
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def test_corner_dust_stays_in_the_last_centimetres_against_the_wall(bridge):
    bridge.ok("new_scene")
    baked = {}
    for name, edges in (("swept", []), ("cornered", [[(-0.6, 0.15), (0.6, 0.15)]])):
        material = floor_materials.wood(Context(), f"{name}_wood", "old_oak", 0.9, 5)
        floor_materials.age_floor(material, floor_materials.WOODS["old_oak"], 0.9, [], [], 5, edges)
        floor_plate(name).data.materials.append(material)
        baked[name] = baked_lightness(bridge, name)
    change = np.abs(baked["cornered"] - baked["swept"]).mean(axis=1)
    per_row = 0.3 / change.shape[0]
    at_wall = change[-int(0.01 / per_row):].mean()
    away = change[: -int(0.04 / per_row)].max()
    assert at_wall > 0.005 and away < 0.1 * at_wall, (at_wall, away)


if __name__ == "__main__":
    run(globals())
