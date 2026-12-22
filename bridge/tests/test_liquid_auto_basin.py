import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy
import numpy as np

from harness import run
from liquid_helpers import dimple

from blendworks_bridge.packs.liquids import liquid_bodies


def plane_mesh(name, size, cells, slope=0.0):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=cells, y_segments=cells, size=size / 2.0)
    for vertex in bm.verts:
        vertex.co.z = slope * vertex.co.x
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def test_find_deepest_basin_single_bowl(bridge):
    y, x = np.mgrid[0:21, 0:21]
    r2 = (y - 12.0) ** 2 + (x - 7.0) ** 2
    heights = np.minimum((r2 - 25.0) / 10.0, 0.0)
    assert liquid_bodies.find_deepest_basin(heights) == (12, 7)

    tiny = np.ones((3, 3))
    tiny[1, 1] = 0.0
    assert liquid_bodies.find_deepest_basin(tiny) == (1, 1)

    flat_bottom = np.ones((7, 7))
    flat_bottom[3, 3] = 0.0
    flat_bottom[3, 4] = 0.0
    assert liquid_bodies.find_deepest_basin(flat_bottom) in {(3, 3), (3, 4)}


def test_find_deepest_basin_picks_deeper_closed_hollow(bridge):
    y, x = np.mgrid[0:25, 0:25]
    heights = np.where(x < 12, -4.5 + 0.02 * (x - 12), 0.02 * (24 - x))
    heights[6, 6] = -5.0
    heights[17, 17] = -3.0
    heights[0, 12] = -10.0
    assert liquid_bodies.find_deepest_basin(heights) == (17, 17)

    heights_cap = np.ones((15, 15))
    count = 0
    for j in range(1, 14, 2):
        for i in range(1, 14, 2):
            if count < 31:
                heights_cap[j, i] = 0.5
            elif count == 31:
                heights_cap[j - 1:j + 2, i - 1:i + 2] = np.maximum(heights_cap[j - 1:j + 2, i - 1:i + 2], 2.0)
                heights_cap[j, i] = 0.6
                target = (j, i)
            elif count == 32:
                heights_cap[j - 1:j + 2, i - 1:i + 2] = np.maximum(heights_cap[j - 1:j + 2, i - 1:i + 2], 3.0)
                heights_cap[j, i] = 0.7
            count += 1
    assert liquid_bodies.find_deepest_basin(heights_cap) == target

    nan_corner = np.ones((5, 5))
    nan_corner[0, 0] = np.nan
    nan_corner[1, 1] = 0.0
    assert liquid_bodies.find_deepest_basin(nan_corner) == (1, 1)


def test_find_deepest_basin_returns_none_without_closed_hollow(bridge):
    y, x = np.mgrid[0:20, 0:20]
    ramp = 0.2 * x + 0.1 * y
    assert liquid_bodies.find_deepest_basin(ramp) is None
    assert liquid_bodies.find_deepest_basin(np.zeros((10, 10))) is None
    assert liquid_bodies.find_deepest_basin(np.full((6, 6), np.nan)) is None
    assert liquid_bodies.find_deepest_basin(np.zeros((2, 6))) is None
    assert liquid_bodies.find_deepest_basin(np.zeros((6, 2))) is None

    diagonal_drain = np.array([
        [0.0, 2.0, 2.0, 2.0, 2.0],
        [2.0, 1.0, 2.0, 2.0, 2.0],
        [2.0, 2.0, 1.5, 2.0, 2.0],
        [2.0, 2.0, 2.0, 2.0, 2.0],
        [2.0, 2.0, 2.0, 2.0, 2.0],
    ])
    assert liquid_bodies.find_deepest_basin(diagonal_drain) is None

    inf_ring = np.full((5, 5), np.inf)
    inf_ring[2, 2] = 0.0
    assert liquid_bodies.find_deepest_basin(inf_ring) is None


def test_lake_and_pond_auto_basin_without_point(bridge):
    dimple("LakeGround", 40.0, 80, 14.0, 80.0)
    auto_lake = bridge.ok("liquid_body", kind="lake", ground=["LakeGround"], name="AutoLake", wet_shore=False, wind={"speed": 0.0})
    explicit_lake = bridge.ok("liquid_body", kind="lake", ground=["LakeGround"], point=[0.0, 0.0, 0.0], name="ExplicitLake", wet_shore=False, wind={"speed": 0.0})
    assert auto_lake["area"] > 100.0
    assert auto_lake["max_depth"] > 0.5
    assert abs(auto_lake["level"] - explicit_lake["level"]) < 1e-4
    assert abs(auto_lake["area"] - explicit_lake["area"]) < 1e-2

    dimple("PondGround", 20.0, 60, 6.0, 40.0)
    auto_pond = bridge.ok("liquid_body", kind="pond", ground=["PondGround"], name="AutoPond", wet_shore=False, wind={"speed": 0.0})
    assert auto_pond["area"] > 20.0
    assert auto_pond["max_depth"] > 0.2


def test_auto_basin_errors_and_puddle_requires_point(bridge):
    dimple("PuddleGround", 2.0, 40, 0.5, 2.0)
    puddle_msg = bridge.refuse("liquid_body", "bad_args", kind="puddle", ground=["PuddleGround"], name="NoPointPuddle")
    assert "point" in puddle_msg

    plane_mesh("FlatPlane", 20.0, 40, slope=0.0)
    flat_msg = bridge.refuse("liquid_body", "bad_args", kind="lake", ground=["FlatPlane"], name="FlatLake")
    assert "no closed hollow" in flat_msg

    plane_mesh("TiltedRamp", 20.0, 40, slope=0.25)
    ramp_msg = bridge.refuse("liquid_body", "bad_args", kind="lake", ground=["TiltedRamp"], name="RampLake")
    assert "no closed hollow" in ramp_msg


run(globals())
