import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
from mathutils import Vector

from harness import run

from blendworks_bridge.core.util import world_coordinates
from blendworks_bridge.packs.modelling.ground_place_math import (
    aligned_up_vector,
    compute_group_translation,
    filter_root_objects,
    slope_degrees_from_normal,
)


def close(a, b, tol=1e-4):
    return abs(a - b) <= tol


def vec_close(a, b, tol=1e-4):
    return all(close(x, y, tol) for x, y in zip(a, b))


def test_math_slope_degrees_from_normal(bridge):
    assert close(slope_degrees_from_normal((0.0, 0.0, 1.0)), 0.0)
    assert close(slope_degrees_from_normal((0.0, 0.0, -1.0)), 0.0)
    assert close(slope_degrees_from_normal((1.0, 0.0, 0.0)), 90.0)
    assert close(slope_degrees_from_normal((0.0, 2.0, 2.0)), 45.0)
    assert close(slope_degrees_from_normal((0.0, 2.0, -2.0)), 45.0)
    assert close(slope_degrees_from_normal((0.0, 0.0, 0.0)), 0.0)


def test_math_aligned_up_vector(bridge):
    assert vec_close(aligned_up_vector((1.0, 2.0, 2.0), "up", 0.5), (0.0, 0.0, 1.0))
    assert vec_close(aligned_up_vector((1.0, 2.0, 2.0), "normal", 0.5), (1.0 / 3.0, 2.0 / 3.0, 2.0 / 3.0))
    assert vec_close(aligned_up_vector((1.0, 2.0, 2.0), "blend", 0.0), (0.0, 0.0, 1.0))
    assert vec_close(aligned_up_vector((1.0, 2.0, 2.0), "blend", 1.0), (1.0 / 3.0, 2.0 / 3.0, 2.0 / 3.0))
    bx, by, bz = 1.0 / 6.0, 2.0 / 6.0, 0.5 + 2.0 / 6.0
    blen = math.sqrt(bx * bx + by * by + bz * bz)
    assert vec_close(aligned_up_vector((1.0, 2.0, 2.0), "blend", 0.5), (bx / blen, by / blen, bz / blen))
    assert vec_close(aligned_up_vector((0.0, 0.0, 0.0), "normal", 0.5), (0.0, 0.0, 1.0))


def test_math_filter_root_objects(bridge):
    assert filter_root_objects(["B", "A", "B", "C", "A"], {}) == ["B", "A", "C"]
    parents = {"Child": "Parent", "Grandchild": "Child", "Parent": None, "Other": "Unlisted"}
    assert filter_root_objects(["Parent", "Child"], parents) == ["Parent"]
    assert filter_root_objects(["Child", "Parent"], parents) == ["Parent"]
    assert filter_root_objects(["Grandchild", "Parent"], parents) == ["Parent"]
    assert filter_root_objects(["Child", "Other"], parents) == ["Child", "Other"]


def test_math_compute_group_translation(bridge):
    assert vec_close(compute_group_translation([1.0, 2.0, 5.0], [3.0, -1.0, 10.0], 0.25), [2.0, -3.0, 4.75])
    assert vec_close(compute_group_translation([1.0, 2.0, 5.0], [3.0, -1.0, 10.0], -0.5, bottom_z=4.0), [2.0, -3.0, 6.5])


def test_flat_ground_origin_bottom_embed_and_xy(bridge):
    bridge.ok("add_primitive", type="plane", name="Ground", size=10.0, location=[0.0, 0.0, 2.0])
    bridge.ok("add_primitive", type="cube", name="Box", size=2.0, location=[1.5, -2.0, 8.0])
    result = bridge.ok("ground_place", target="Ground", name="Box")
    assert result["target"] == "Ground"
    assert result["placed"] == ["Box"]
    assert vec_close(result["hit_point"], [1.5, -2.0, 2.0])
    assert vec_close(result["hit_normal"], [0.0, 0.0, 1.0])
    assert close(result["slope_degrees"], 0.0)
    assert vec_close(result["location"], [1.5, -2.0, 2.0])
    assert vec_close(result["rotation"], [0.0, 0.0, 0.0])

    seated = bridge.ok("ground_place", target="Ground", name="Box", xy=[3.0, 1.0], use_bottom=True, embed=0.25)
    assert vec_close(seated["hit_point"], [3.0, 1.0, 2.0])
    assert vec_close(seated["location"], [3.0, 1.0, 2.75])
    coords = world_coordinates(bpy.data.objects["Box"], bpy.context.evaluated_depsgraph_get())
    assert close(float(coords[:, 2].min()), 1.75)

    lifted = bridge.ok("ground_place", target="Ground", name="Box", embed=-0.5, use_bottom=False)
    assert vec_close(lifted["location"], [3.0, 1.0, 2.5])


def test_sloped_ground_alignment_and_flipped_normal(bridge):
    bridge.ok("add_primitive", type="plane", name="Slope", size=20.0, rotation=[30.0, 0.0, 0.0])
    bridge.ok("add_primitive", type="cube", name="Upright", size=1.0, location=[0.0, 0.0, 10.0])
    up_res = bridge.ok("ground_place", target="Slope", name="Upright", xy=[0.0, 2.0], align="up")
    expected_z = 2.0 * math.tan(math.radians(30.0))
    assert close(up_res["slope_degrees"], 30.0, 1e-3)
    assert vec_close(up_res["hit_normal"], [0.0, -0.5, math.cos(math.radians(30.0))], 1e-3)
    assert vec_close(up_res["location"], [0.0, 2.0, expected_z], 1e-3)
    assert vec_close(up_res["rotation"], [0.0, 0.0, 0.0], 1e-3)

    bridge.ok("add_primitive", type="cube", name="Aligned", size=1.0, location=[0.0, 0.0, 10.0])
    norm_res = bridge.ok("ground_place", target="Slope", name="Aligned", xy=[0.0, 2.0], align="normal", use_bottom=True, embed=0.1)
    aligned_obj = bpy.data.objects["Aligned"]
    world_z = (aligned_obj.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    assert vec_close(world_z, norm_res["hit_normal"], 1e-3)
    coords = world_coordinates(aligned_obj, bpy.context.evaluated_depsgraph_get())
    assert close(float(coords[:, 2].min()), norm_res["hit_point"][2] - 0.1, 1e-3)

    bridge.ok("add_primitive", type="cube", name="Blended", size=1.0, location=[0.0, 0.0, 10.0])
    blend_res = bridge.ok("ground_place", target="Slope", name="Blended", xy=[0.0, 2.0], align="blend", align_factor=0.5)
    blended_z = (bpy.data.objects["Blended"].matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    expected_blend = aligned_up_vector(blend_res["hit_normal"], "blend", 0.5)
    assert vec_close(blended_z, expected_blend, 1e-3)

    bridge.ok("add_primitive", type="plane", name="Flipped", size=20.0, rotation=[210.0, 0.0, 0.0])
    bridge.ok("add_primitive", type="cube", name="OnFlipped", size=1.0, location=[0.0, 0.0, 10.0])
    flip_res = bridge.ok("ground_place", target="Flipped", name="OnFlipped", xy=[0.0, 0.0], align="normal")
    assert flip_res["hit_normal"][2] > 0.0
    assert close(flip_res["slope_degrees"], 30.0, 1e-3)


def test_rigid_group_dedup_and_parent_child(bridge):
    bridge.ok("add_primitive", type="plane", name="Slope", size=20.0, rotation=[30.0, 0.0, 0.0])
    bridge.ok("add_primitive", type="cube", name="Anchor", size=1.0, location=[0.0, 0.0, 5.0])
    bridge.ok("add_primitive", type="cube", name="Rider", size=0.5, location=[1.0, 0.0, 6.0])
    res = bridge.ok("ground_place", target="Slope", names=["Anchor", "Rider"], xy=[2.0, 2.0], align="normal")
    assert res["placed"] == ["Anchor", "Rider"]
    anchor_pos = bpy.data.objects["Anchor"].matrix_world.translation
    rider_pos = bpy.data.objects["Rider"].matrix_world.translation
    assert vec_close(anchor_pos, res["hit_point"], 1e-3)
    expected_offset = Vector((0.0, 0.0, 1.0)).rotation_difference(Vector(res["hit_normal"])) @ Vector((1.0, 0.0, 1.0))
    assert vec_close(rider_pos - anchor_pos, expected_offset, 1e-3)

    dedup = bridge.ok("ground_place", target="Slope", name="Anchor", names=["Anchor", "Rider", "Rider"], xy=[0.0, 0.0])
    assert dedup["placed"] == ["Anchor", "Rider"]
    assert vec_close(bpy.data.objects["Anchor"].matrix_world.translation, [0.0, 0.0, 0.0], 1e-3)

    bridge.ok("add_primitive", type="cube", name="Parent", size=1.0, location=[0.0, 0.0, 4.0])
    bridge.ok("add_primitive", type="cube", name="Child", size=0.5, location=[0.0, 1.0, 5.0])
    bridge.ok("parent", name="Child", parent="Parent")
    pc = bridge.ok("ground_place", target="Slope", names=["Parent", "Child"], xy=[-1.0, 0.0], align="up")
    assert pc["placed"] == ["Parent"]
    parent_pos = bpy.data.objects["Parent"].matrix_world.translation
    child_pos = bpy.data.objects["Child"].matrix_world.translation
    assert vec_close(parent_pos, [-1.0, 0.0, 0.0], 1e-3)
    assert vec_close(child_pos - parent_pos, [0.0, 1.0, 1.0], 1e-3)


def test_ground_place_refusals(bridge):
    bridge.ok("add_primitive", type="plane", name="Ground", size=4.0, location=[0.0, 0.0, 0.0])
    bridge.ok("add_primitive", type="cube", name="Box", size=1.0, location=[0.0, 0.0, 3.0])
    bridge.ok("add_empty", name="Marker", location=[0.0, 0.0, 3.0])
    bridge.ok("curve_from_points", name="Path", points=[[0.0, 0.0, 3.0], [1.0, 0.0, 3.0]])

    bridge.refuse("ground_place", "bad_args", target="Ground")
    bridge.refuse("ground_place", "bad_args", target="Ground", names=[])
    bridge.refuse("ground_place", "bad_args", target="Ground", name="Ground")
    bridge.refuse("ground_place", "bad_args", target="Ground", names=["Box", "Ground"])
    miss = bridge.refuse("ground_place", "bad_args", target="Ground", name="Box", xy=[50.0, 50.0])
    assert "outside" in miss, miss
    empty_err = bridge.refuse("ground_place", "bad_args", target="Ground", name="Marker", use_bottom=True)
    assert "use_bottom" in empty_err and "mesh" in empty_err, empty_err
    curve_err = bridge.refuse("ground_place", "bad_args", target="Ground", name="Path", use_bottom=True)
    assert "use_bottom" in curve_err and "mesh" in curve_err, curve_err
    bridge.refuse("ground_place", "bad_args", target="Marker", name="Box")
    bridge.refuse("ground_place", "not_found", target="Ground", name="MissingObj")


run(globals())
