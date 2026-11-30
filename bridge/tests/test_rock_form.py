import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np

from harness import run
from rock_helpers import jointed_block

from blendworks_bridge.packs.modelling import abrasion
from blendworks_bridge.packs.terrain import rock_joints, rock_rounding, rock_shape, rock_uv, stone_shape
from blendworks_bridge.packs.materials.commands.uv import uv_report

POLES = 4000
MEAN_DEVIATION = (9.0, 13.0)
CHORD_SAG = 0.07
SLIVER = 0.1
OUTLIER = 0.25
PILLOW_PULL = 0.6


def test_joint_poles_scatter_as_measured_joint_sets(bridge):
    """Poles drawn for one joint set deviate from the set's mean pole by a mean angle of about sqrt(pi / (2 k)), 11 degrees
    for the concentration DISPERSION (Fisher 1953), and the fracture joints mode cuts a cube into blocks whose volumes add up
    to it, more than one across each set, none thinner than min_size. Proven by drawing the angle uniformly (the mean
    deviation then grows far past the range)."""
    rng = np.random.default_rng(1)
    poles = np.array([rock_joints.fisher_pole(rng, [0.0, 0.0, 1.0], rock_joints.DISPERSION) for _ in range(POLES)])
    deviation = np.degrees(np.arccos(np.clip(poles[:, 2], -1.0, 1.0))).mean()
    assert MEAN_DEVIATION[0] <= deviation <= MEAN_DEVIATION[1], deviation
    result = jointed_block(bridge)
    assert result["count"] >= 8 and result["volume_error"] < 1e-6, result["count"]


def test_weathering_rounds_every_edge_to_its_radius_and_keeps_faces_planar(bridge):
    """abrade radius on a joint block: every triangle's plane, normal n, lies the radius beyond the support of the block
    eroded by the radius along n, less the sag of a chord: at most CHORD_SAG of the radius for all but the worst half per
    cent of the triangles and OUTLIER of it for those (hull triangles across the smallest corner patches; slivers, whose
    normals say little, are left out) (the surface is the opening of the block by a ball), so every edge and corner has that radius;
    most of the area stays flat on the block's faces; and its UV islands cover at least MIN_COVERAGE of the texture
    square at an even texel density. Proven by growing the eroded block back by twice the radius (the offsets then miss)
    and by packing without scaling the islands (coverage falls)."""
    from blendworks_bridge.packs.modelling.fragments import solid_from_object

    jointed_block(bridge)
    obj = bpy.data.objects["Block"]
    bpy.context.view_layer.update()
    solid = solid_from_object(obj, bpy.context.evaluated_depsgraph_get())
    radius = 0.06
    result = bridge.ok("abrade", name="Block", radius=radius, edge_length=0.05, exposure=False)
    assert abs(result["radius"] - radius) < 1e-9 and result["flat_share"] > 0.5, result
    corners = rock_rounding.eroded(solid, radius).used_points()
    points, triangles = stone_shape.mesh_arrays(obj)
    matrix = np.array(obj.matrix_world)
    world = points @ matrix[:3, :3].T + matrix[:3, 3]
    corner = world[triangles]
    normals = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    area = 0.5 * np.linalg.norm(normals, axis=1)
    edges = sum(np.sum((corner[:, k] - corner[:, (k + 1) % 3]) ** 2, axis=1) for k in range(3))
    keep = 4.0 * np.sqrt(3.0) * area / np.maximum(edges, 1e-300) > SLIVER
    corner, normals = corner[keep], normals[keep] / (2.0 * area[keep])[:, None]
    offset = np.einsum("ij,ij->i", corner.mean(axis=1), normals) - (normals @ corners.T).max(axis=1)
    miss = np.abs(offset - radius)
    assert np.percentile(miss, 99.5) < CHORD_SAG * radius and miss.max() < OUTLIER * radius, (np.percentile(miss, 99.5), miss.max())
    assert result["uv_coverage"] >= rock_uv.MIN_COVERAGE, result
    assert rock_uv.density_spread(obj) < 0.1, rock_uv.density_spread(obj)


def pillow(points, triangles):
    """The same stone smoothed evenly: every point pulled PILLOW_PULL of the way to the ellipsoid of the stone's axes along
    its direction from the centre, so the curvature spreads over the whole surface, the soft blob of uniform smoothing."""
    axes, spans, middle = rock_shape.principal_axes(points, triangles)
    local = (points - middle) @ axes
    reach = np.linalg.norm(local / (0.5 * spans), axis=1)
    on_ellipsoid = local / reach[:, None]
    return middle + ((1.0 - PILLOW_PULL) * local + PILLOW_PULL * on_ellipsoid) @ axes.T


def test_fracture_boulders_hold_their_class_ranges_and_a_pillow_fails(bridge):
    """A talus stone (a joint block, broken, chipped and weathered, not abraded) lies inside every range of its class,
    edge sharpness included; the same stone smoothed evenly into a pillow keeps a roundness the class allows but falls under
    its edge sharpness range, so it fails the class. A sphere reads DENSE_SHARE. Proven by measuring the edge sharpness over
    all directions (DENSE_SHARE 1: every shape then reads 1 and the pillow passes)."""
    bridge.ok("material_procedural", name="Granite", stone={"lithology": "granite"})
    from blendworks_bridge.core.handler import Context
    context = Context(bridge.handler, None)
    stone, _, shape = stone_shape.build_stone(context, "Talus", 0.1, 7, "Granite")
    assert rock_shape.in_ranges(shape, "talus"), shape
    points, triangles = stone_shape.mesh_arrays(stone)
    soft = rock_shape.shape_report(pillow(points, triangles), triangles)
    low = rock_shape.HISTORIES["talus"]["edge_sharpness"][0]
    assert soft["edge_sharpness"] < low and not rock_shape.in_ranges(soft, "talus"), soft
    bridge.ok("add_primitive", type="ico_sphere", name="Ball", radius=0.5, subdivisions=5)
    ball = rock_shape.edge_sharpness(*stone_shape.mesh_arrays(bpy.data.objects["Ball"]))
    assert abs(ball - rock_shape.DENSE_SHARE) < 0.03, ball


def test_fractured_chipped_and_abraded_rocks_cover_the_texture_square_evenly(bridge):
    """Pieces of fracture, a chipped block and an abraded block, each unwrapped by default: UV islands cover at least
    MIN_COVERAGE of the texture square (abraded stones covered 8.8 % before) at a texel density spread under 0.1, inside
    the square and without overlaps. Proven by packing the box-mapped islands without scaling them to the square (they
    then spill out of it)."""
    bridge.ok("add_primitive", type="cube", name="Block", size=1.0)
    pieces = bridge.ok("fracture", name="Block", pieces=4, mode="voronoi", seed=3, min_size=0.1)["pieces"]
    bridge.ok("add_primitive", type="cube", name="Chipped", size=1.0, location=[3.0, 0.0, 0.0])
    bridge.ok("chip", name="Chipped", count=6, depth=0.2, seed=2)
    bridge.ok("add_primitive", type="cube", name="Worn", size=1.0, location=[6.0, 0.0, 0.0])
    bridge.ok("abrade", name="Worn", amount=0.5, edge_length=0.05)
    for name in pieces + ["Chipped", "Worn"]:
        obj = bpy.data.objects[name]
        assert rock_uv.coverage(obj.data) >= rock_uv.MIN_COVERAGE, (name, rock_uv.coverage(obj.data))
        assert rock_uv.density_spread(obj) < 0.1, (name, rock_uv.density_spread(obj))
        report = uv_report(obj)
        assert not report["outside"] and report["overlap"] < 0.01, (name, report)


run(globals())
