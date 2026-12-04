import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy

from harness import run
from organic_helpers import dome_shell, finished, radial, sound, sphere, step, torus
from blendworks_bridge.packs.organic import organic_native
from blendworks_bridge.packs.organic.organic_mesh_io import mesh_hash

OUTER, INNER = 0.05, 0.046
THICKNESS = OUTER - INNER
NEAR_INNER = INNER + 0.3 * THICKNESS
HEIGHT = 0.002


def ring(radius, polar, count=7, spread=120.0):
    points = []
    for azimuth in numpy.radians(numpy.linspace(-spread / 2.0, spread / 2.0, count)):
        theta = math.radians(polar)
        points.append([radius * math.sin(theta) * math.cos(azimuth), radius * math.sin(theta) * math.sin(azimuth), radius * math.cos(theta)])
    return points


def shell_ops(side):
    return [{"kind": "ridge", "points": ring(NEAR_INNER, 25.0), "height": HEIGHT, "width": 0.003, "side": side},
            {"kind": "relief", "points": ring(NEAR_INNER, 42.0), "height": HEIGHT, "width": 0.003, "side": side}]


def on_shell(side, engine="kernels", resolution=128):
    return finished(dome_shell(OUTER, INNER), shell_ops(side), resolution=resolution, engine=engine, lock_margin=0.0)


def grown(result):
    distance = radial(result["vertices"])
    return float(distance.max() - OUTER), float(INNER - distance.min())


def assert_sound(result):
    mesh = sound(result)
    assert mesh["closed"] and mesh["shells"] == 1 and mesh["inverted_shells"] == 0 and mesh["non_manifold_edges"] == 0 and mesh["flipped_edges"] == 0, mesh


def test_a_ridge_and_a_relief_on_a_thin_dome_land_on_the_outer_face_with_side_outer(bridge):
    result = on_shell("outer")
    h = step(result)
    out, into = grown(result)
    assert out >= HEIGHT - h and into <= h, (out, into)
    assert result["faces"] == [{"outer": 7}, {"outer": 7}], result["faces"]
    assert_sound(result)


def test_a_ridge_and_a_relief_on_a_thin_dome_land_on_the_inner_face_with_side_inner(bridge):
    result = on_shell("inner")
    h = step(result)
    out, into = grown(result)
    assert into >= HEIGHT - h and out <= h, (out, into)
    assert result["faces"] == [{"inner": 7}, {"inner": 7}], result["faces"]
    assert_sound(result)


def test_points_nearer_the_inner_face_snap_there_with_side_nearest(bridge):
    result = on_shell("nearest")
    h = step(result)
    out, into = grown(result)
    assert into >= HEIGHT - h and out <= h, (out, into)


def test_along_projects_onto_the_face_looking_against_it_or_along_it(bridge):
    at = [0.01, 0.0, 0.0]
    socket = {"kind": "socket", "at": at, "radius": 0.004, "depth": 0.001, "along": [0.0, 0.0, -1.0]}
    outer = finished(dome_shell(OUTER, INNER), [{**socket, "side": "outer"}], resolution=96, lock_margin=0.0)
    inner = finished(dome_shell(OUTER, INNER), [{**socket, "side": "inner"}], resolution=96, lock_margin=0.0)
    assert numpy.allclose(outer["placed"][0]["centre"], [0.01, 0.0, math.sqrt(OUTER ** 2 - 0.01 ** 2)], atol=1e-4), outer["placed"][0]
    assert numpy.allclose(inner["placed"][0]["centre"], [0.01, 0.0, math.sqrt(INNER ** 2 - 0.01 ** 2)], atol=1e-4), inner["placed"][0]
    assert outer["faces"] == [{"outer": 1}] and inner["faces"] == [{"inner": 1}]
    tilted = finished(dome_shell(OUTER, INNER), [{**socket, "at": [0.0, 0.0, 0.0], "along": [1.0, 0.0, -1.0], "side": "outer"}], resolution=96, lock_margin=0.0)
    assert numpy.allclose(tilted["placed"][0]["centre"], [-OUTER / math.sqrt(2.0), 0.0, OUTER / math.sqrt(2.0)], atol=1e-4), tilted["placed"][0]


def test_a_solid_part_takes_its_closest_face_for_every_side(bridge):
    spike = {"kind": "spike", "at": [0.0, 0.0, 0.017], "length": 0.008, "base_radius": 0.003}
    results = [finished(sphere(), [{**spike, "side": side}], resolution=64) for side in ("outer", "inner", "nearest")]
    assert len({mesh_hash(result["vertices"], result["triangles"]) for result in results}) == 1
    assert results[0]["faces"] == [{"single": 1}] and results[2]["faces"] == [{"nearest": 1}]


def test_a_groove_round_the_inside_of_a_bent_solid_tube_stays_on_its_closest_face(bridge):
    major, minor = 0.06, 0.025
    arc = [[(major - minor - 0.004) * math.cos(a) + 0.0, (major - minor - 0.004) * math.sin(a), 0.004 * math.sin(3 * a)] for a in numpy.radians(numpy.linspace(-50, 50, 9))]
    groove = {"kind": "groove", "points": arc, "width": 0.004, "depth": 0.002}
    results = {side: finished(torus(major, minor), [{**groove, "side": side}], resolution=96, lock_margin=0.0) for side in ("outer", "nearest")}
    assert "outer" not in results["outer"]["faces"][0] and "inner" not in results["outer"]["faces"][0], results["outer"]["faces"]
    assert mesh_hash(results["outer"]["vertices"], results["outer"]["triangles"]) == mesh_hash(results["nearest"]["vertices"], results["nearest"]["triangles"])
    assert_sound(results["outer"])


def test_a_solid_ball_among_others_keeps_its_top_face_though_the_others_sit_higher(bridge):
    radius = 0.01
    vertices, triangles = sphere(radius)
    parts, faces = [vertices], [triangles]
    for angle in numpy.radians([0.0, 90.0, 180.0, 270.0]):
        parts.append(vertices + [3.0 * radius * math.cos(angle), 3.0 * radius * math.sin(angle), 0.3 * radius])
        faces.append(triangles + len(vertices) * (len(parts) - 1))
    cluster = (numpy.vstack(parts), numpy.vstack(faces))
    socket = {"kind": "socket", "at": [0.0, 0.0, radius + 0.001], "radius": 0.003, "depth": 0.001, "side": "outer"}
    result = finished(cluster, [socket], resolution=64, lock_margin=0.0)
    assert result["placed"][0]["centre"][2] > 0.9 * radius, result["placed"][0]
    assert result["faces"] == [{"single": 1}], result["faces"]


def test_sided_finishing_is_deterministic_and_the_native_and_reference_paths_agree(bridge):
    first, second = on_shell("outer"), on_shell("outer")
    assert mesh_hash(first["vertices"], first["triangles"]) == mesh_hash(second["vertices"], second["triangles"])
    if organic_native.core() is None:
        print("skip: the native organic kernels are not built")
        return
    native, reference = on_shell("outer", "kernels", 40), on_shell("outer", "python", 40)
    h = step(native)
    near = numpy.abs(reference["field"]) < 3.0 * h
    assert numpy.abs(native["field"] - reference["field"])[near].max() <= h
    assert abs(grown(native)[0] - grown(reference)[0]) <= h
    assert_sound(reference)


if __name__ == "__main__":
    run(globals())
