import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy

from harness import run
from organic_helpers import RADIUS, box_mesh, finished, sound, sphere, step
from blendworks_bridge.packs.organic import organic_native
from blendworks_bridge.packs.organic.organic_mesh_io import mesh_hash
from blendworks_bridge.packs.organic.organic_records import REPORT_FIELDS

TOP = [0.0, 0.0, RADIUS]
SPIKE = {"kind": "spike", "at": TOP, "direction": [0, 0, 1], "length": 0.012, "base_radius": 0.004, "tip_radius": 0.001}
MOST_SECONDS = 10.0


def row(result, index=0):
    return dict(zip(REPORT_FIELDS, result["report"][index]))


def off_envelope(vertices):
    return numpy.abs(numpy.linalg.norm(vertices, axis=1) - RADIUS)


def test_a_kept_region_stays_on_the_envelope_and_a_spike_into_it_is_reported(bridge):
    keep = {"at": [0.0, 0.0, RADIUS], "radius": 0.005}
    result = finished(sphere(), [SPIKE], resolution=128, keep=[keep], lock_margin=0.0)
    h = step(result)
    near = result["vertices"][numpy.linalg.norm(result["vertices"] - keep["at"], axis=1) <= keep["radius"]]
    assert len(near) > 20 and off_envelope(near).max() <= h, off_envelope(near).max()
    assert row(result)["voxels_locked"] > 0
    free = finished(sphere(), [SPIKE], resolution=128, lock_margin=0.0)
    assert row(free)["voxels_locked"] == 0 and free["vertices"][:, 2].max() > RADIUS + 0.01


def test_contact_points_lock_their_margin_and_leave_the_rest_free(bridge):
    contact = [[0.0, 0.0, RADIUS, 0.0, 0.0, 1.0]]
    result = finished(sphere(), [{**SPIKE, "at": [0.0, 0.0, RADIUS]}, {**SPIKE, "at": [0.0, 0.0, -RADIUS], "direction": [0, 0, -1]}], resolution=128, locks=contact, lock_margin=0.004)
    h = step(result)
    near = result["vertices"][numpy.linalg.norm(result["vertices"] - contact[0][:3], axis=1) <= 0.004]
    assert off_envelope(near).max() <= h
    assert row(result, 0)["voxels_locked"] > 0 and row(result, 1)["voxels_locked"] == 0
    assert result["vertices"][:, 2].min() < -RADIUS - 0.01


def test_a_contact_locks_its_own_face_and_not_the_far_face_of_a_thin_plate(bridge):
    plate = box_mesh([-0.02, -0.02, 0.0], [0.02, 0.02, 0.002])
    contacts = [[x, y, 0.0, 0.0, 0.0, -1.0] for x in numpy.linspace(-0.018, 0.018, 10) for y in numpy.linspace(-0.018, 0.018, 10)]
    relief = {"kind": "relief", "points": [[-0.012, 0.0, 0.002], [0.012, 0.0, 0.002]], "height": 0.0008, "width": 0.001}
    under = {"kind": "relief", "points": [[-0.012, 0.0, 0.0], [0.012, 0.0, 0.0]], "height": 0.0008, "width": 0.001}
    result = finished(plate, [relief, under], resolution=160, locks=contacts, lock_margin=0.003)
    h = step(result)
    assert abs(result["vertices"][:, 2].max() - 0.0028) <= h and row(result, 0)["voxels_locked"] == 0
    assert result["vertices"][:, 2].min() >= -h and row(result, 1)["voxels_locked"] > 0


def test_max_out_cuts_an_oversized_spike_at_its_offset_and_reports_it(bridge):
    result = finished(sphere(), [{**SPIKE, "length": 0.04}], resolution=128, max_out=0.006)
    h = step(result)
    assert abs(result["vertices"][:, 2].max() - (RADIUS + 0.006)) <= h, result["vertices"][:, 2].max()
    assert row(result)["growth"] > 0.006 + h / 2.0
    loose = finished(sphere(), [{**SPIKE, "length": 0.04}], resolution=128, max_out=0.05)
    assert loose["vertices"][:, 2].max() > RADIUS + 0.035


def test_max_in_fills_back_a_socket_deeper_than_it_and_reports_it(bridge):
    socket = {"kind": "socket", "at": TOP, "radius": 0.006, "depth": 0.015, "blend": 0.0}
    result = finished(sphere(), [socket], resolution=128, max_in=0.004)
    h = step(result)
    axis = result["vertices"][numpy.hypot(result["vertices"][:, 0], result["vertices"][:, 1]) < 0.001]
    assert abs(axis[:, 2].max() - (RADIUS - 0.004)) <= h, axis[:, 2].max()
    assert row(result)["cut"] > 0.004 + h / 2.0


def test_the_default_limits_follow_the_envelope(bridge):
    result = finished(sphere(), [SPIKE], resolution=64)
    assert abs(result["limits"]["max_out"] - 0.35 * 2 * RADIUS) < 2e-4
    assert abs(result["limits"]["max_in"] - 0.5 * RADIUS) <= step(result)


def test_the_native_and_the_reference_path_agree_within_a_voxel(bridge):
    if organic_native.core() is None:
        print("skip: the native organic kernels are not built")
        return
    ops = [SPIKE, {"kind": "socket", "at": [RADIUS, 0, 0], "radius": 0.005, "depth": 0.003}, {"kind": "bulge", "at": [0, RADIUS, 0], "radius": 0.01, "amount": 0.002},
           {"kind": "smooth", "at": [0, -RADIUS, 0], "radius": 0.006, "strength": 5}, {"kind": "groove", "points": [[RADIUS, -0.005, 0.005], [RADIUS, 0.005, 0.005]], "depth": 0.001, "width": 0.002}]
    native = finished(sphere(), ops, resolution=40, engine="kernels", locks=[[0.0, 0.0, -RADIUS, 0.0, 0.0, -1.0]])
    reference = finished(sphere(), ops, resolution=40, engine="python", locks=[[0.0, 0.0, -RADIUS, 0.0, 0.0, -1.0]])
    assert native["engine"] == "kernels" and reference["engine"] == "python"
    h = step(native)
    band = numpy.abs(reference["envelope"]) < 3.0 * h
    assert numpy.abs(native["envelope"] - reference["envelope"])[band].max() <= h
    near = numpy.abs(reference["field"]) < 3.0 * h
    assert numpy.abs(native["field"] - reference["field"])[near].max() <= h
    assert numpy.abs(native["vertices"].max(axis=0) - reference["vertices"].max(axis=0)).max() <= h
    assert numpy.abs(native["vertices"].min(axis=0) - reference["vertices"].min(axis=0)).max() <= h
    assert numpy.allclose(native["report"][:, :3], reference["report"][:, :3], atol=max(4, 0.05 * native["report"][:, :3].max()))
    assert sound(reference)["closed"] and sound(reference)["inverted_shells"] == 0


def test_the_same_inputs_give_the_same_mesh_hash(bridge):
    ops = [SPIKE, {"kind": "ridge", "points": [[RADIUS, -0.01, 0.0], [RADIUS, 0.0, 0.005], [RADIUS, 0.01, 0.0]], "height": 0.003, "width": 0.002}]
    first, second = finished(sphere(), ops), finished(sphere(), ops)
    assert mesh_hash(first["vertices"], first["triangles"]) == mesh_hash(second["vertices"], second["triangles"])
    moved = finished(sphere(), [{**SPIKE, "length": 0.013}, ops[1]])
    assert mesh_hash(first["vertices"], first["triangles"]) != mesh_hash(moved["vertices"], moved["triangles"])


def test_a_192_cubed_field_with_twenty_operations_finishes_within_ten_cpu_seconds(bridge):
    if organic_native.core() is None:
        print("skip: the native organic kernels are not built")
        return
    ops = []
    for index in range(20):
        angle = 2.0 * math.pi * index / 20.0
        at = [RADIUS * math.cos(angle), RADIUS * math.sin(angle), RADIUS * 0.3 * math.sin(3 * angle)]
        kinds = [{"kind": "spike", "at": at, "length": 0.008, "base_radius": 0.002, "bend": 30},
                 {"kind": "relief", "points": [at, [at[0], at[1], at[2] + 0.008]], "height": 0.001, "width": 0.0015},
                 {"kind": "socket", "at": at, "radius": 0.002, "depth": 0.0015},
                 {"kind": "smooth", "at": at, "radius": 0.004, "strength": 10}]
        ops.append(kinds[index % 4])
    began = time.process_time()
    result = finished(sphere(), ops, resolution=192)
    spent = time.process_time() - began
    assert max(result["grid"].size) == 192
    assert sound(result)["closed"]
    assert spent <= MOST_SECONDS, f"{spent:.2f} s of CPU time"


if __name__ == "__main__":
    run(globals())
