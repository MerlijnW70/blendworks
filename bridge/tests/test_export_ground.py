import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from harness import run

import bpy
import numpy

from blendworks_bridge.core.mesh_attributes import write_float_attribute
from blendworks_bridge.packs.terrain import raster_files

SIZE, RESOLUTION = 40.0, 41


def tiles(bridge):
    for index in range(2):
        bridge.ok("heightfield", name=f"t{index}", size=[SIZE, SIZE], tile=[index, 0], resolution=RESOLUTION, height=6.0, scale=15.0, octaves=4, seed=2, form="none")
        obj = bpy.data.objects[f"t{index}"]
        points = numpy.array([list(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])
        write_float_attribute(obj.data, "soil_depth", 0.5 + 0.4 * numpy.sin(points[:, 0] / 7.0))
        write_float_attribute(obj.data, "talus_depth", numpy.maximum(points[:, 1] - 30.0, 0.0))
    return bridge.ok("export_ground", names=["t0", "t1"], folder="out")


def read(bridge, name):
    with open(os.path.join(bridge.workspace, "out", name), "rb") as handle:
        return handle.read()


def sidecar(bridge, tile):
    return json.loads(read(bridge, f"{tile}.json").decode())


def mesh_grid(name):
    obj = bpy.data.objects[name]
    points = numpy.array([list(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices], dtype=numpy.float32)
    order = numpy.lexsort((points[:, 0], points[:, 1]))
    return points[order].reshape(RESOLUTION, RESOLUTION, 3), order


def test_heights_round_trip_within_the_16_bit_step_and_exactly_in_exr(bridge):
    result = tiles(bridge)
    low, high = result["height_range"]
    for tile in ("t0", "t1"):
        meta = sidecar(bridge, tile)
        grid, _ = mesh_grid(tile)
        heights = grid[:, :, 2].astype(numpy.float64)
        exr = raster_files.read_exr(read(bridge, meta["files"]["height_exr"]))
        assert numpy.array_equal(exr, heights.astype(numpy.float32).astype(numpy.float64))
        png = raster_files.read_png(read(bridge, meta["files"]["height_png"]))
        rebuilt = low + png / 65535.0 * (high - low)
        assert numpy.abs(rebuilt - heights).max() <= 0.5 * (high - low) / 65535.0 + 1e-6
        assert meta["origin"] == [round(float(grid[0, 0, 0]), 6), round(float(grid[0, 0, 1]), 6)] and meta["units"] == "m"


def test_neighbouring_tiles_share_their_edge_samples(bridge):
    tiles(bridge)
    left = raster_files.read_exr(read(bridge, "t0_height.exr"))
    right = raster_files.read_exr(read(bridge, "t1_height.exr"))
    assert numpy.array_equal(left[:, -1], right[:, 0])
    assert numpy.array_equal(raster_files.read_png(read(bridge, "t0_height.png"))[:, -1], raster_files.read_png(read(bridge, "t1_height.png"))[:, 0])


def test_layer_masks_line_up_with_the_mesh_attributes(bridge):
    tiles(bridge)
    meta = sidecar(bridge, "t0")
    grid, order = mesh_grid("t0")
    soil = meta["layers"]["soil"]
    mask = raster_files.read_png(read(bridge, soil["file"]))
    values = soil["low"] + mask / 65535.0 * (soil["high"] - soil["low"])
    expected = 0.5 + 0.4 * numpy.sin(grid[:, :, 0].astype(numpy.float64) / 7.0)
    assert numpy.abs(values - expected).max() <= (soil["high"] - soil["low"]) / 65535.0 + 1e-6
    cover = raster_files.read_png(read(bridge, meta["files"]["cover"]))
    assert ((cover == 2) == (grid[:, :, 1] - 30.0 >= 0.05)).all()


def test_the_same_tiles_write_the_same_bytes(bridge):
    tiles(bridge)
    first = {name: read(bridge, name) for name in sorted(os.listdir(os.path.join(bridge.workspace, "out")))}
    bridge.ok("export_ground", names=["t0", "t1"], folder="out")
    second = {name: read(bridge, name) for name in sorted(os.listdir(os.path.join(bridge.workspace, "out")))}
    assert first == second


run(globals())
