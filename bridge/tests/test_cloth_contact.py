import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from harness import run

from blendworks_bridge.packs.textiles import cloth_parts

TOLERANCE = 0.002
EDGE_STEP = 0.005
SHELL_TOLERANCE = TOLERANCE


def meshes_under(name):
    root = bpy.data.objects[name]
    return [part for part in [root, *root.children_recursive] if part.type == "MESH"]


def shell_tree(name):
    obj = bpy.data.objects[name]
    matrix = obj.matrix_world
    return BVHTree.FromPolygons([matrix @ v.co for v in obj.data.vertices], [list(p.vertices) for p in obj.data.polygons])


def interpenetration(cloth, colliders, reach):
    """The deepest a cloth vertex lies inside a collider part, and a collider vertex or a point every 5 mm along a
    collider edge inside the closed cloth shell (looked for within reach of the shell, its thickness)."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    parts = cloth_parts.Parts(cloth_parts.world_parts([part for name in colliders for part in meshes_under(name)], depsgraph))
    obj = bpy.data.objects[cloth]
    cloth_points = [obj.matrix_world @ v.co for v in obj.data.vertices]
    cloth_depth = max(0.0, max(-parts.nearest(point, 0.05)[2] for point in cloth_points if parts.nearest(point, 0.05) is not None))
    shell = shell_tree(cloth)
    low = numpy.min(numpy.array(cloth_points), axis=0)
    high = numpy.max(numpy.array(cloth_points), axis=0)
    collider_depth = 0.0
    along, _ = parts.edge_samples(EDGE_STEP, low - reach, high + reach)
    for point in numpy.concatenate([parts.points, along]).tolist():
        if not (numpy.all(numpy.array(point) >= low) and numpy.all(numpy.array(point) <= high)):
            continue
        position = Vector(point)
        location, normal, _, distance = shell.find_nearest(position, reach)
        if location is not None and (position - location).dot(normal) < 0.0 and cloth_parts.inside(shell, position):
            collider_depth = max(collider_depth, distance)
    return cloth_depth, collider_depth


def assert_clean(result, cloth, colliders):
    """No cloth vertex inside a collider part and no collider vertex inside the cloth shell, within TOLERANCE: 2 mm, the
    depth of the seam where two touching prop parts meet, which a vertex lying in it can reach. The reported clearance of
    the cloth's middle surface must be positive, and the reported gap of collider points to the finished shell may fall
    short by at most SHELL_TOLERANCE, the same 2 mm, where the shell's faceted skin meets a faceted collider."""
    cloth_depth, collider_depth = interpenetration(cloth, colliders, result["contact_offset"])
    assert cloth_depth <= TOLERANCE and collider_depth <= TOLERANCE, (cloth, cloth_depth, collider_depth)
    assert result["min_clearance"] is None or result["min_clearance"] >= 0.0, result["min_clearance"]
    assert result["collider_gap"] is None or result["collider_gap"] >= -SHELL_TOLERANCE, result["collider_gap"]


def throw_over_chair(bridge, seed, back):
    bridge.ok("prop_family", family="furniture/chair", name="chair", seed=seed, styles={"back": back})
    parts = meshes_under("chair")
    corners = numpy.array([tuple(part.matrix_world @ Vector(corner)) for part in parts for corner in part.bound_box])
    top = corners[:, 2].max()
    rear = corners[corners[:, 2] > top - 0.05].mean(axis=0)
    return bridge.ok("cloth_item", name="Throw", throw={"location": [float(rear[0]), float(rear[1]), float(top) + 0.25], "heading": 0.0,
                                                        "colliders": ["chair"]}, fabric="fleece", spacing=0.03, age=0.6, seconds=12.0)


def test_a_throw_over_a_slatted_prop_chair_neither_enters_it_nor_lets_it_through(bridge):
    assert_clean(throw_over_chair(bridge, 11, "slats"), "Throw", ["chair"])


def test_a_throw_over_a_spindle_backed_prop_chair_neither_enters_it_nor_lets_it_through(bridge):
    assert_clean(throw_over_chair(bridge, 23, "spindles"), "Throw", ["chair"])


def test_a_towel_over_a_thin_rail_hangs_on_both_sides(bridge):
    bridge.ok("add_primitive", type="cylinder", name="Rail", radius=0.01, depth=0.8, location=[0.0, 0.0, 1.0], rotation=[0.0, 90.0, 0.0], segments=16)
    result = bridge.ok("cloth_item", name="Towel", throw={"location": [0.0, 0.0, 1.15], "size": "hand_towel", "heading": 0.0, "colliders": ["Rail"]},
                       fabric="cotton", spacing=0.02, age=0.0)
    assert_clean(result, "Towel", ["Rail"])
    obj = bpy.data.objects["Towel"]
    points = numpy.array([tuple(obj.matrix_world @ v.co) for v in obj.data.vertices])
    assert points[:, 2].max() < 1.03 and points[:, 1].min() < -0.01 and points[:, 1].max() > 0.01, (points.min(axis=0), points.max(axis=0))


def test_a_disc_over_a_sphere_wraps_it_without_entering(bridge):
    bridge.ok("add_primitive", type="sphere", name="Ball", radius=0.2, location=[0.0, 0.0, 0.2], segments=24, rings=12)
    result = bridge.ok("cloth_drape", name="Wrap", shape="disc", radius=0.4, location=[0.0, 0.0, 0.45], colliders=["Ball"], fabric="silk", spacing=0.02)
    assert_clean(result, "Wrap", ["Ball"])


def test_a_tablecloth_on_a_round_table_with_a_bevelled_edge_stays_out_of_it(bridge):
    bridge.ok("add_primitive", type="cylinder", name="Round", radius=0.55, depth=0.04, location=[0.0, 0.0, 0.73], segments=48)
    bridge.ok("bevel", name="Round", width=0.012, segments=4, angle=30.0)
    result = bridge.ok("cloth_item", name="Cover", tablecloth={"table": "Round", "product": "52x52"}, fabric="cotton", spacing=0.03)
    assert_clean(result, "Cover", ["Round"])


def test_a_tablecloth_on_another_prop_table_hides_its_rounded_top_edge(bridge):
    bridge.ok("prop_family", family="furniture/table", name="table", seed=9)
    result = bridge.ok("cloth_item", name="Cloth", tablecloth={"table": "table"}, fabric="linen", spacing=0.035)
    assert_clean(result, "Cloth", ["table"])


def window_wall(bridge, sill_depth):
    for name, centre, size in (("Wall", [0.0, 0.06, 1.3], [3.0, 0.12, 2.6]), ("Floor", [0.0, 0.0, -0.05], [4.0, 4.0, 0.1]),
                               ("Sill", [0.0, -sill_depth / 2.0, 0.9], [1.2, sill_depth, 0.04])):
        bridge.ok("add_primitive", type="cube", name=name, size=1.0, location=centre)
        bridge.ok("transform", name=name, scale=size)
        bridge.ok("apply_transform", name=name, scale=True)


def test_a_curtain_falls_in_front_of_a_deep_sill_to_the_floor(bridge):
    """The rod given against the wall is moved out by its bracket projection and past a 25 cm sill, so the folds clear
    it; a floor-length curtain ends just above the floor."""
    window_wall(bridge, 0.25)
    result = bridge.ok("cloth_item", name="Curtain", curtain={"start": [-0.5, -0.03, 2.2], "end": [0.1, -0.03, 2.2], "wall": "Wall",
                                                             "drop": "floor", "colliders": ["Sill", "Floor"]}, fabric="linen", spacing=0.035)
    assert result["projection"] > 0.25, result["projection"]
    assert_clean(result, "Curtain", ["Sill", "Floor", "Wall"])
    bottom = min((bpy.data.objects["Curtain"].matrix_world @ v.co).z for v in bpy.data.objects["Curtain"].data.vertices)
    assert 0.0 < bottom < 0.04, bottom


def test_a_sill_length_curtain_ends_just_above_the_sill(bridge):
    window_wall(bridge, 0.25)
    result = bridge.ok("cloth_item", name="Curtain", curtain={"start": [-0.5, -0.03, 2.2], "end": [0.1, -0.03, 2.2], "wall": "Wall",
                                                             "drop": "sill", "colliders": ["Sill", "Floor"]}, fabric="linen", spacing=0.035)
    assert_clean(result, "Curtain", ["Sill", "Floor", "Wall"])
    bottom = min((bpy.data.objects["Curtain"].matrix_world @ v.co).z for v in bpy.data.objects["Curtain"].data.vertices)
    assert 0.92 < bottom < 0.96, bottom


run(globals())
