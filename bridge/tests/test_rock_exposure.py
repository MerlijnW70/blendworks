import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np

from harness import run
from rock_helpers import jointed_block

from blendworks_bridge.packs.terrain import stone_shape
from blendworks_bridge.packs.modelling.fragments import solid_from_object
from blendworks_bridge.core.handler import Context

RADIUS = 0.08
SHARE_SPREAD = 0.2
FACE_ANGLE = 20.0
WAVINESS_DEGREES = (2.0, 15.0)


def gaps(obj, solid):
    """For each edge of the sharp block, the distance from its midpoint to the rounded mesh over the distance a rounding
    of RADIUS leaves there, r (1 / sin(a / 2) - 1) for the interior angle a: the share of the radius that edge kept."""
    points, _ = stone_shape.mesh_arrays(obj)
    matrix = np.array(obj.matrix_world)
    world = points @ matrix[:3, :3].T + matrix[:3, 3]
    shares, heights = [], []
    for (a, b), owners in solid.edges().items():
        first, second = (solid.face_normal(solid.faces[owner]) for owner in owners)
        inner = np.pi - np.arccos(np.clip(first @ second, -1.0, 1.0))
        if inner > np.radians(150.0):
            continue
        middle = 0.5 * (solid.points[a] + solid.points[b])
        uniform = RADIUS * (1.0 / np.sin(0.5 * inner) - 1.0)
        shares.append(np.linalg.norm(world - middle, axis=1).min() / uniform)
        heights.append(middle[2])
    return np.array(shares), np.array(heights)


def test_edges_round_by_exposure_upper_edges_more_than_the_base(bridge):
    """abrade radius with exposure on a joint block: the share of the radius each edge keeps (gaps) spreads by more than
    SHARE_SPREAD across the edges, and the upper third of the edges is rounded more than the lower third. Proven by
    rounding every point by the full radius (share 1: the spread falls to about 0 and the thirds match)."""
    jointed_block(bridge)
    obj = bpy.data.objects["Block"]
    bpy.context.view_layer.update()
    solid = solid_from_object(obj, bpy.context.evaluated_depsgraph_get())
    bridge.ok("abrade", name="Block", radius=RADIUS, edge_length=0.05, seed=3)
    shares, heights = gaps(obj, solid)
    assert len(shares) >= 8 and shares.std() / shares.mean() > SHARE_SPREAD, (shares.round(2), len(shares))
    low, high = np.percentile(heights, [33.0, 67.0])
    assert shares[heights >= high].mean() > shares[heights <= low].mean(), (shares[heights >= high].mean(), shares[heights <= low].mean())


def test_faces_undulate_like_joints_not_cut_planes(bridge):
    """A talus stone's three largest faces (triangles grown from the largest within FACE_ANGLE of its normal): the area
    weighted mean angle between their triangles and the face's mean plane lies in WAVINESS_DEGREES, the first-order
    asperity angles of natural joints (Patton 1966), widened for the finer relief; a sawn face reads under one degree.
    Proven by building the stone without waviness and relief (WAVINESS and RELIEF 0)."""
    bridge.ok("material_procedural", name="Granite", stone={"lithology": "granite"})
    stone, _, _ = stone_shape.build_stone(Context(bridge.handler, None), "Talus", 0.1, 5, "Granite")
    points, triangles = stone_shape.mesh_arrays(stone)
    corners = points[triangles]
    doubled = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    area = 0.5 * np.linalg.norm(doubled, axis=1)
    normals = doubled / np.maximum(2.0 * area, 1e-300)[:, None]
    free = np.ones(len(triangles), dtype=bool)
    angles = []
    for _ in range(3):
        seed = int(np.argmax(np.where(free, area, -1.0)))
        member = free & (normals @ normals[seed] > np.cos(np.radians(FACE_ANGLE)))
        free &= ~member
        weights = area[member] / area[member].sum()
        plane = (normals[member] * weights[:, None]).sum(axis=0)
        plane /= np.linalg.norm(plane)
        tilt = np.degrees(np.arccos(np.clip(np.abs(normals[member] @ plane), 0.0, 1.0)))
        angles.append(float((tilt * weights).sum()))
    assert all(WAVINESS_DEGREES[0] <= angle <= WAVINESS_DEGREES[1] for angle in angles), angles


run(globals())
