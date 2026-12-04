import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run
from organic_helpers import RADIUS, box_mesh, finished, sound, sphere, step
from test_cad_scene import built
from test_cad_check import box
from blendworks_bridge.packs.organic import organic_native
from blendworks_bridge.packs.organic.organic_mesh_io import mesh_arrays, mesh_hash
from blendworks_bridge.packs.organic.organic_neighbours import Neighbour
from blendworks_bridge.packs.organic.organic_records import REPORT_RECORD

GAP = 0.002
LOW, HIGH = numpy.array([RADIUS + GAP, -0.01, -0.01]), numpy.array([RADIUS + GAP + 0.02, 0.01, 0.01])
BULGE = {"kind": "bulge", "at": [RADIUS, 0.0, 0.0], "radius": 0.012, "amount": 0.006}


def block():
    vertices, triangles = box_mesh(LOW, HIGH)
    return Neighbour("Block", vertices, triangles)


def box_distance(points, low=LOW, high=HIGH):
    outside = numpy.maximum(numpy.maximum(low - points, points - high), 0.0)
    inside = numpy.minimum(numpy.maximum(low - points, points - high).max(axis=1), 0.0)
    return numpy.linalg.norm(outside, axis=1) + inside


def assert_sound(result):
    mesh = sound(result)
    assert mesh["closed"] and mesh["shells"] == 1 and mesh["inverted_shells"] == 0 and mesh["non_manifold_edges"] == 0 and mesh["flipped_edges"] == 0, mesh


def test_a_bulge_next_to_a_neighbour_is_cut_back_to_the_clearance_and_reported(bridge):
    free = finished(sphere(), [BULGE], resolution=96, lock_margin=0.0)
    assert box_distance(free["vertices"]).min() < -0.002
    result = finished(sphere(), [BULGE], resolution=96, lock_margin=0.0, clearance=0.0005, neighbours=[block()])
    h = step(result)
    assert box_distance(result["vertices"]).min() >= 0.0005 - h, box_distance(result["vertices"]).min()
    assert result["vertices"][:, 0].max() > RADIUS + GAP - 0.0005 - h
    row = result["report"][0]
    assert row[REPORT_RECORD] > 0 and abs(row[REPORT_RECORD + 1] - (row[3] - GAP + 0.0005)) <= 2.0 * h, row
    assert_sound(result)
    again = finished(sphere(), [BULGE], resolution=96, lock_margin=0.0, clearance=0.0005, neighbours=[block()])
    assert mesh_hash(result["vertices"], result["triangles"]) == mesh_hash(again["vertices"], again["triangles"])


def test_a_wider_clearance_keeps_the_growth_further_off(bridge):
    result = finished(sphere(), [BULGE], resolution=96, lock_margin=0.0, clearance=0.0015, neighbours=[block()])
    h = step(result)
    assert box_distance(result["vertices"]).min() >= 0.0015 - h
    assert result["vertices"][:, 0].max() <= RADIUS + GAP - 0.0015 + h


def test_an_envelope_already_inside_the_clearance_is_kept_and_only_growth_is_cut(bridge):
    near = Neighbour("Near", *box_mesh([RADIUS + 0.0002, -0.01, -0.01], [RADIUS + 0.02, 0.01, 0.01]))
    socket = {"kind": "socket", "at": [0.0, 0.0, RADIUS], "radius": 0.005, "depth": 0.002}
    result = finished(sphere(), [socket], resolution=96, lock_margin=0.0, clearance=0.0005, neighbours=[near])
    h = step(result)
    assert abs(result["vertices"][:, 0].max() - RADIUS) <= h
    assert result["report"][0][REPORT_RECORD] == 0
    axis = result["vertices"][numpy.hypot(result["vertices"][:, 0], result["vertices"][:, 1]) < 0.001]
    assert axis[:, 2].max() < RADIUS - 0.001, axis[:, 2].max()


def test_neighbour_clipping_agrees_between_the_native_and_the_reference_path(bridge):
    if organic_native.core() is None:
        print("skip: the native organic kernels are not built")
        return
    native = finished(sphere(), [BULGE], resolution=40, engine="kernels", lock_margin=0.0, neighbours=[block()])
    reference = finished(sphere(), [BULGE], resolution=40, engine="python", lock_margin=0.0, neighbours=[block()])
    h = step(native)
    near = numpy.abs(reference["field"]) < 3.0 * h
    assert numpy.abs(native["field"] - reference["field"])[near].max() <= h
    assert numpy.abs(native["vertices"].max(axis=0) - reference["vertices"].max(axis=0)).max() <= h
    assert native["report"][0][REPORT_RECORD] > 0 and reference["report"][0][REPORT_RECORD] > 0
    assert abs(native["report"][0][REPORT_RECORD + 1] - reference["report"][0][REPORT_RECORD + 1]) <= h
    assert_sound(reference)


def test_the_command_clips_growth_at_a_connected_part_and_names_it(bridge):
    boxes = [box([0.0, 0.0, 0.0], [0.04, 0.04, 0.03], "block"), box([0.042, 0.0, 0.0], [0.07, 0.04, 0.03], "wall", "brass")]
    built(bridge, boxes, [{"a": "wall", "b": "block", "kind": "rest"}])
    bulge = {"kind": "bulge", "at": [0.04, 0.02, 0.015], "radius": 0.012, "amount": 0.006}
    result = bridge.ok("organic_finish", name="piece_block", operations=[bulge], resolution=96, lock_margin=0.0)
    clips = [clip for clip in result["operations"][0]["clipped"] if clip["by"] == "neighbour"]
    assert [clip["part"] for clip in clips] == ["piece_wall"] and clips[0]["beyond_mm"] > 2.0, result["operations"][0]["clipped"]
    totals = {entry["part"]: entry for entry in result["neighbours"]["parts"]}
    assert totals["piece_wall"]["clipped_voxels"] > 0 and totals["piece_wall"]["operations"] == [0] and result["neighbours"]["clearance_mm"] == 0.5
    vertices, _ = mesh_arrays(bpy.data.objects["piece_block"].data)
    h = result["field"]["voxel_mm"] / 1000.0
    assert vertices[:, 0].max() <= 0.042 - 0.0005 + h and vertices[:, 0].max() > 0.040 + h
    assert result["check"]["finished"]["plausible"], result["check"]


if __name__ == "__main__":
    run(globals())
