"""Tool families build sound and to size: a hammer head of its stated steel mass hung and wedged on its handle,
screwdriver tips of the ISO sizes, and spanner jaws and rings that fit their nut."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy
import numpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from harness import run

from blendworks_bridge.packs.products.prop_standards import PHILLIPS_SHAFTS, SLOTTED_TIPS, STEEL_DENSITY
from blendworks_bridge.packs.products.prop_tools_more import CLEARANCE
from prop_helpers import assert_sound, build

CASES = [("tool/hammer", None), ("tool/hammer", 4), ("tool/screwdriver", None), ("tool/screwdriver", 9), ("tool/wrench", None), ("tool/wrench", 3)]


def world_tree(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.transform(obj.matrix_world)
    volume = bm.calc_volume()
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    return tree, volume


def test_every_tool_variant_is_sound(bridge):
    for kind, seed in CASES:
        bridge.ok("new_scene")
        assert_sound(build(bridge, kind, seed), kind)


def test_hammer_heads_weigh_their_stated_mass_and_hang_on_the_handle(bridge):
    for style in ("claw", "ball_peen", "club"):
        bridge.ok("new_scene")
        result = build(bridge, "tool/hammer", None, styles={"style": style})
        _, volume = world_tree(bpy.data.objects["prop_head"])
        mass = result["variant"]["dimensions"]["head_mass"]
        assert abs(volume * STEEL_DENSITY - mass) <= 0.05 * mass, (style, volume * STEEL_DENSITY, mass)
        joints = {joint["kind"]: joint for joint in result["checks"]["joints"]}
        assert joints["hung through the eye"]["gap"] <= 1e-5 and joints["wedged"]["gap"] <= 1e-5, joints


def design_points(obj, result):
    to_design = Matrix(result["design_to_world"]).inverted()
    return numpy.array([tuple(to_design @ (obj.matrix_world @ vertex.co)) for vertex in obj.data.vertices])


def test_screwdriver_tips_have_their_iso_sizes(bridge):
    for tip, size in (("slotted", 1), ("slotted", 4), ("phillips", 2)):
        bridge.ok("new_scene")
        result = build(bridge, "tool/screwdriver", None, styles={"tip": tip, "size": str(size)})
        points = design_points(bpy.data.objects["prop_blade"], result)
        top = points[:, 2].max()
        dims = result["variant"]["dimensions"]
        assert abs(top - dims["handle_length"] - dims["blade_length"]) < 1e-5, (top, dims)
        middle = points[numpy.abs(points[:, 2] - (top - dims["blade_length"] / 2.0)) < 0.008]
        diameter = 2.0 * numpy.hypot(middle[:, 0], middle[:, 1]).max()
        if tip == "slotted":
            thickness, width = SLOTTED_TIPS[size]
            near = points[points[:, 2] > top - 0.0005]
            spans = (near[:, 0].max() - near[:, 0].min(), near[:, 1].max() - near[:, 1].min())
            assert abs(spans[0] - width) < 0.12 * width and spans[1] <= thickness * 1.05, (size, spans, width, thickness)
        else:
            assert abs(diameter - PHILLIPS_SHAFTS[size]) < 0.0002, (diameter, PHILLIPS_SHAFTS[size])
        assert result["notes"]["tip"] == f"{'SL' if tip == 'slotted' else 'PH'}{size}"


def ray_span(tree, origin, direction):
    hits = [tree.ray_cast(origin, sign * direction) for sign in (1.0, -1.0)]
    assert all(hit[0] is not None for hit in hits), (tuple(origin), tuple(direction))
    return hits[0][3] + hits[1][3]


def test_spanner_jaw_and_ring_fit_the_nut(bridge):
    for seed in (None, 1, 2):
        bridge.ok("new_scene")
        result = build(bridge, "tool/wrench", seed, styles={"style": "combination"})
        notes, matrix = result["notes"], Matrix(result["design_to_world"])
        size = result["variant"]["dimensions"]["size"]
        tree, _ = world_tree(bpy.data.objects["prop_wrench"])
        heading = math.radians(notes["jaw_heading_degrees"])
        direction, side = Vector((math.cos(heading), math.sin(heading), 0.0)), Vector((-math.sin(heading), math.cos(heading), 0.0))
        inside = Vector((notes["jaw_centre"][0], notes["jaw_centre"][1], notes["mid_thickness"])) + direction * notes["jaw_reach"] * 0.5
        gap = ray_span(tree, matrix @ inside, (matrix.to_3x3() @ side).normalized())
        assert abs(gap - (size + CLEARANCE)) < 0.0002, (seed, gap, size)
        ring = Vector((notes["far_centre"][0], notes["far_centre"][1], notes["mid_thickness"]))
        ray = Vector((math.cos(math.radians(5.0)), math.sin(math.radians(5.0)), 0.0))
        flats = ray_span(tree, matrix @ ring, (matrix.to_3x3() @ ray).normalized()) * math.cos(math.radians(25.0))
        assert abs(flats - (size + CLEARANCE)) < 0.0003, (seed, flats, size)


run(globals())
