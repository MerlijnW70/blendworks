import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy

from harness import run
from organic_helpers import RADIUS, capsule, finished, loft, sound, sphere, step, volume

TOP = [0.0, 0.0, RADIUS]


def radial(result):
    return numpy.linalg.norm(result["vertices"], axis=1)


def near_axis(result, width):
    vertices = result["vertices"]
    return vertices[numpy.hypot(vertices[:, 0], vertices[:, 1]) < width]


def equator_arc(count=7, spread=60.0, z=0.0):
    angles = numpy.radians(numpy.linspace(-spread / 2, spread / 2, count))
    return [[RADIUS * math.cos(angle), RADIUS * math.sin(angle), z] for angle in angles]


def on_arc(result, spread=40.0):
    vertices = result["vertices"]
    angle = numpy.degrees(numpy.arctan2(vertices[:, 1], vertices[:, 0]))
    return vertices[(numpy.abs(angle) < spread / 2) & (numpy.abs(vertices[:, 2]) < 0.0005)]


def test_a_spike_grows_the_top_by_its_length_and_adds_about_its_cone(bridge):
    base = finished(sphere(), [{"kind": "smooth", "at": TOP, "radius": 0.001, "strength": 1}])
    length, radius, tip = 0.012, 0.003, 0.0006
    spiked = finished(sphere(), [{"kind": "spike", "at": TOP, "direction": [0, 0, 1], "length": length, "base_radius": radius, "tip_radius": tip, "blend": 0.0}])
    h = step(spiked)
    assert abs(spiked["vertices"][:, 2].max() - (RADIUS + length)) <= h, spiked["vertices"][:, 2].max()
    assert abs(spiked["vertices"][:, 0].max() - base["vertices"][:, 0].max()) <= h
    cone = math.pi / 3.0 * length * (radius * radius + radius * tip + tip * tip)
    side = math.pi * (radius + tip) * math.hypot(length, radius - tip) + math.pi * radius * radius
    gained = volume(spiked["vertices"], spiked["triangles"]) - volume(base["vertices"], base["triangles"])
    assert abs(gained - cone) <= side * h, (gained, cone, side * h)


def test_a_bent_spike_turns_its_tip_toward_the_bend(bridge):
    straight = finished(sphere(), [{"kind": "spike", "at": TOP, "direction": [0, 0, 1], "length": 0.012, "base_radius": 0.003, "blend": 0.0}])
    bent = finished(sphere(), [{"kind": "spike", "at": TOP, "direction": [0, 0, 1], "length": 0.012, "base_radius": 0.003, "bend": 90.0, "bend_toward": [1, 0, 0], "blend": 0.0}])
    h = step(bent)
    arc = 0.003 * 0.5 + 0.012 - 0.00045
    spike = bent["vertices"][bent["vertices"][:, 2] > RADIUS + 0.001]
    assert abs(spike[:, 0].max() - (arc * 2 / math.pi + 0.00045)) <= 2 * h, spike[:, 0].max()
    assert bent["vertices"][:, 2].max() < straight["vertices"][:, 2].max() - 0.003


def test_a_relief_and_a_ridge_rise_by_their_height_along_their_curve(bridge):
    for kind, height in (("relief", 0.0015), ("ridge", 0.004)):
        result = finished(sphere(), [{"kind": kind, "points": equator_arc(), "height": height, "width": 0.002, "blend": 0.0}], resolution=128)
        h = step(result)
        assert abs(radial(result).max() - (RADIUS + height)) <= h, (kind, radial(result).max())
        outside = result["vertices"][numpy.abs(result["vertices"][:, 2]) > 0.004]
        assert numpy.abs(numpy.linalg.norm(outside, axis=1) - RADIUS).max() <= h, kind


def test_a_groove_deeper_than_its_width_opens_at_the_surface_and_a_tall_relief_stands_on_it(bridge):
    depth, width = 0.005, 0.002
    cut = finished(sphere(), [{"kind": "groove", "points": equator_arc(), "depth": depth, "width": width, "blend": 0.0}], resolution=128)
    h = step(cut)
    assert sound(cut)["shells"] == 1 and sound(cut)["closed"]
    assert abs(numpy.linalg.norm(on_arc(cut), axis=1).min() - (RADIUS - depth)) <= h
    gap = cut["vertices"][(numpy.abs(cut["vertices"][:, 1]) < 0.002) & (cut["vertices"][:, 0] > 0)]
    assert numpy.abs(gap[:, 2]).min() > width / 2.0 - h or numpy.linalg.norm(gap, axis=1).min() < RADIUS - depth + h
    opening = gap[numpy.linalg.norm(gap, axis=1) > RADIUS - h]
    assert numpy.abs(opening[:, 2]).min() >= width / 2.0 - h, numpy.abs(opening[:, 2]).min()
    tall = finished(sphere(), [{"kind": "relief", "points": equator_arc(), "height": 0.005, "width": width, "blend": 0.0}], resolution=128)
    assert sound(tall)["shells"] == 1 and abs(radial(tall).max() - (RADIUS + 0.005)) <= h


def test_a_height_profile_tapers_a_relief_along_its_curve(bridge):
    result = finished(sphere(), [{"kind": "relief", "points": equator_arc(), "height": 0.002, "width": 0.0015, "height_profile": [1.0, 0.25], "blend": 0.0}], resolution=128)
    vertices = result["vertices"]
    angle = numpy.degrees(numpy.arctan2(vertices[:, 1], vertices[:, 0]))
    start = numpy.linalg.norm(vertices[angle < -20.0], axis=1).max()
    end = numpy.linalg.norm(vertices[(angle > 20.0) & (angle < 30.0)], axis=1).max()
    assert start - RADIUS > 2.0 * (end - RADIUS) > 0.0, (start, end)


def test_a_groove_cuts_its_depth_along_its_curve(bridge):
    depth = 0.0015
    result = finished(sphere(), [{"kind": "groove", "points": equator_arc(), "depth": depth, "width": 0.002, "blend": 0.0}], resolution=128)
    h = step(result)
    assert abs(numpy.linalg.norm(on_arc(result), axis=1).min() - (RADIUS - depth)) <= h


def test_a_socket_hollows_its_depth_and_keeps_the_rest(bridge):
    depth, radius = 0.004, 0.005
    base = finished(sphere(), [{"kind": "smooth", "at": TOP, "radius": 0.001, "strength": 1}], resolution=128)
    result = finished(sphere(), [{"kind": "socket", "at": TOP, "radius": radius, "depth": depth, "blend": 0.0}], resolution=128)
    h = step(result)
    assert abs(near_axis(result, 0.0008)[:, 2].max() - (RADIUS - depth)) <= h
    cap = RADIUS - math.sqrt(RADIUS * RADIUS - radius * radius)
    hollow = 2.0 / 3.0 * math.pi * radius * radius * depth - math.pi * radius * radius * cap / 2.0
    lost = volume(base["vertices"], base["triangles"]) - volume(result["vertices"], result["triangles"])
    assert abs(lost - hollow) <= 4.0 * math.pi * radius * radius * h, (lost, hollow)


def test_a_bulge_and_a_pinch_move_the_surface_by_their_amount(bridge):
    amount = 0.002
    for kind, sign in (("bulge", 1.0), ("pinch", -1.0)):
        result = finished(sphere(), [{"kind": kind, "at": TOP, "radius": 0.02, "amount": amount}], resolution=128)
        h = step(result)
        assert abs(near_axis(result, 0.0008)[:, 2].max() - (RADIUS + sign * amount)) <= h, kind
        assert abs(result["vertices"][:, 2].min() + RADIUS) <= h, kind


def test_smoothing_rounds_a_sharp_corner_of_a_loft_inward_only_near_it(bridge):
    corner = [0.016, 0.016, 0.0]
    sharp = finished(loft(), [{"kind": "smooth", "at": [0.0, 0.0, 0.06], "radius": 0.001, "strength": 1}], resolution=112)
    smooth = finished(loft(), [{"kind": "smooth", "at": corner, "radius": 0.008, "strength": 40}], resolution=112)
    h = step(smooth)
    diagonal = lambda result: (result["vertices"][:, 0] + result["vertices"][:, 1]).max()
    assert diagonal(sharp) - diagonal(smooth) > h
    assert volume(smooth["vertices"], smooth["triangles"]) < volume(sharp["vertices"], sharp["triangles"])
    far = lambda result: result["vertices"][result["vertices"][:, 2] > 0.04][:, 0].max()
    assert abs(far(sharp) - far(smooth)) <= h


def test_a_spike_on_a_capsule_side_grows_sideways_by_its_length(bridge):
    result = finished(capsule(), [{"kind": "spike", "at": [0.03, 0.0, 0.0], "length": 0.01, "base_radius": 0.002, "tip_radius": 0.001, "blend": 0.0}], resolution=128)
    h = step(result)
    assert abs(result["vertices"][:, 0].max() - 0.022) <= h
    assert abs(result["vertices"][:, 2].max() - 0.032) <= h


def test_every_operation_and_a_sequence_of_twenty_mesh_closed_manifold_and_outward(bridge):
    single = [{"kind": "spike", "at": TOP, "length": 0.01, "base_radius": 0.003, "bend": 60},
              {"kind": "ridge", "points": equator_arc(), "height": 0.003, "width": 0.002},
              {"kind": "relief", "points": equator_arc(z=0.005), "height": 0.001, "width": 0.0015},
              {"kind": "groove", "points": equator_arc(z=-0.005), "depth": 0.001, "width": 0.0015},
              {"kind": "socket", "at": [0, -RADIUS, 0], "radius": 0.004, "depth": 0.003},
              {"kind": "bulge", "at": [0, RADIUS, 0], "radius": 0.008, "amount": 0.002},
              {"kind": "pinch", "at": [-RADIUS, 0, 0], "radius": 0.008, "amount": 0.002},
              {"kind": "smooth", "at": TOP, "radius": 0.006, "strength": 20}]
    for op in single:
        report = sound(finished(sphere(), [op], resolution=64))
        assert report["closed"] and report["non_manifold_edges"] == 0 and report["inverted_shells"] == 0 and report["shells"] == 1, (op["kind"], report)
    twenty = (single * 3)[:20]
    report = sound(finished(sphere(), twenty, resolution=96))
    assert report["closed"] and report["open_edges"] == 0 and report["flipped_edges"] == 0 and report["inverted_shells"] == 0, report


if __name__ == "__main__":
    run(globals())
