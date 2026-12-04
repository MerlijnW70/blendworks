import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy

from harness import run
from organic_helpers import long_capsule, finished, prism, sound, step
from blendworks_bridge.packs.organic import organic_native
from blendworks_bridge.packs.organic.limits_organic import MOST_VOXELS
from blendworks_bridge.packs.organic.organic_mesh_io import mesh_hash

RADIUS, LENGTH = 0.15, 1.8
WIDTH, DEPTH = 0.005, 0.003


def ring(radius, z=0.0, count=25):
    return [[radius * math.cos(a), radius * math.sin(a), z] for a in numpy.linspace(0.0, 2.0 * math.pi, count)]


def groove_depth(vertices, radius_far_band=(0.02, 0.05), centre_band=0.001):
    distance = numpy.hypot(vertices[:, 0], vertices[:, 1])
    angle = numpy.arctan2(vertices[:, 1], vertices[:, 0])
    far = (numpy.abs(vertices[:, 2]) > radius_far_band[0]) & (numpy.abs(vertices[:, 2]) < radius_far_band[1])
    near = numpy.abs(vertices[:, 2]) < centre_band
    bins = numpy.floor((angle[near] + math.pi) / (2.0 * math.pi) * 64).astype(int)
    lowest = [distance[near][bins == k].min() for k in range(64) if (bins == k).any()]
    return float(numpy.median(distance[far]) - numpy.median(lowest))


def assert_sound(result):
    mesh = sound(result)
    assert mesh["closed"] and mesh["shells"] == 1 and mesh["inverted_shells"] == 0 and mesh["non_manifold_edges"] == 0 and mesh["flipped_edges"] == 0, mesh


def capsule_groove(local, engine="kernels"):
    groove = {"kind": "groove", "points": ring(RADIUS), "width": WIDTH, "depth": DEPTH}
    return finished(long_capsule(RADIUS, LENGTH), [groove], resolution=160, engine=engine, local_fields=local, lock_margin=0.0)


def test_a_narrow_groove_on_a_long_capsule_keeps_its_depth_in_a_local_field(bridge):
    if organic_native.core() is None:
        print("skip: the native organic kernels are not built")
        return
    plain, local = capsule_groove(False), capsule_groove(True)
    assert step(plain) > 2.0 * WIDTH and plain["blocks"] == [] and plain["steps"] == [step(plain)]
    assert groove_depth(plain["vertices"]) < DEPTH / 2.0, groove_depth(plain["vertices"])
    assert groove_depth(local["vertices"]) >= DEPTH / 2.0, groove_depth(local["vertices"])
    assert len(local["blocks"]) == 1 and abs(local["steps"][0] - min(WIDTH, DEPTH) / 3.0) < 1e-9
    assert local["grid"].count + sum(block.grid.count for block in local["blocks"]) <= MOST_VOXELS
    assert_sound(local)
    again = capsule_groove(True)
    assert mesh_hash(local["vertices"], local["triangles"]) == mesh_hash(again["vertices"], again["triangles"])


def test_the_surface_is_continuous_across_the_seam_of_a_local_field(bridge):
    if organic_native.core() is None:
        print("skip: the native organic kernels are not built")
        return
    plain, local = capsule_groove(False), capsule_groove(True)
    block = local["blocks"][0]
    vertices = local["vertices"]
    distance = numpy.hypot(vertices[:, 0], vertices[:, 1])
    away = (numpy.abs(vertices[:, 2]) > 0.006) & (numpy.abs(vertices[:, 2]) < 0.2)
    assert numpy.abs(distance[away] - RADIUS).max() <= step(plain) / 4.0, numpy.abs(distance[away] - RADIUS).max()
    kept = {tuple(row) for row in numpy.round(plain["vertices"], 9)}
    far = numpy.abs(vertices[:, 2]) > 4.0 * WIDTH
    assert all(tuple(row) in kept for row in numpy.round(vertices[far], 9))
    a, b, c = (vertices[local["triangles"][:, k]] for k in range(3))
    longest = numpy.maximum.reduce([numpy.linalg.norm(b - a, axis=1), numpy.linalg.norm(c - b, axis=1), numpy.linalg.norm(a - c, axis=1)])
    centres = (a + b + c) / 3.0
    inside = numpy.abs(centres[:, 2]) < WIDTH / 2.0
    assert longest[inside].max() <= 2.5 * block.step, longest[inside].max()


def test_a_crease_of_the_part_near_a_local_field_stays_where_the_part_field_puts_it(bridge):
    if organic_native.core() is None:
        print("skip: the native organic kernels are not built")
        return
    corner = prism([[0.0, 0.0], [1.0, 0.0], [1.0, 0.3], [0.3, 0.3], [0.3, 1.0], [0.0, 1.0]], 0.3, fan_from=3)
    groove = {"kind": "groove", "points": [[0.3, 0.6, 0.15], [0.3, 0.32, 0.15], [0.32, 0.3, 0.15], [0.6, 0.3, 0.15]], "width": WIDTH, "depth": DEPTH}
    plain = finished(corner, [groove], resolution=160, local_fields=False, lock_margin=0.0)
    local = finished(corner, [groove], resolution=160, local_fields=True, lock_margin=0.0)
    assert len(local["blocks"]) == 1
    away = local["vertices"][numpy.abs(local["vertices"][:, 2] - 0.15) > 4.0 * WIDTH]
    kept = {tuple(row) for row in numpy.round(plain["vertices"], 9)}
    moved = [row for row in numpy.round(away, 9) if tuple(row) not in kept]
    assert not moved, (len(moved), moved[:3])
    assert_sound(local)


def test_a_whole_part_operation_is_not_moved_into_a_local_field(bridge):
    bulge = {"kind": "bulge", "at": [RADIUS, 0.0, 0.0], "radius": 0.6, "amount": 0.02}
    coarse = {"kind": "groove", "points": ring(RADIUS), "width": 0.2, "depth": 0.1}
    result = finished(long_capsule(RADIUS, LENGTH), [bulge, coarse], resolution=64, local_fields=True, lock_margin=0.0)
    assert result["blocks"] == [] and result["steps"] == [step(result)] * 2


def test_local_fields_agree_between_the_native_and_the_reference_path(bridge):
    if organic_native.core() is None:
        print("skip: the native organic kernels are not built")
        return
    envelope = long_capsule(0.012, 0.12, segments=24)
    groove = {"kind": "groove", "points": ring(0.012, count=13), "width": 0.0024, "depth": 0.0012, "voxel": 0.0008}
    native = finished(envelope, [groove], resolution=40, engine="kernels", lock_margin=0.0)
    reference = finished(envelope, [groove], resolution=40, engine="python", lock_margin=0.0)
    assert len(native["blocks"]) == 1 and len(reference["blocks"]) == 1
    fine = native["blocks"][0].step
    near = numpy.abs(reference["blocks"][0].fine) < 3.0 * fine
    assert numpy.abs(native["blocks"][0].fine - reference["blocks"][0].fine)[near].max() <= fine
    depth = [0.012 - numpy.hypot(result["vertices"][:, 0], result["vertices"][:, 1])[numpy.abs(result["vertices"][:, 2]) < 0.0004].min() for result in (native, reference)]
    assert abs(depth[0] - depth[1]) <= fine and depth[0] >= 0.0006, depth
    assert_sound(native)
    assert_sound(reference)


if __name__ == "__main__":
    run(globals())
