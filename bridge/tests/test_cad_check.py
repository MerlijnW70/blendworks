import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy

from harness import run
from blendworks_bridge.packs.cad.cad_check import plausibility
from blendworks_bridge.packs.cad.cad_native import pair_table

CORNERS = numpy.array([[x, y, z] for z in (0, 1) for y in (0, 1) for x in (0, 1)], dtype=float)
FACES = numpy.array([[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4], [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]], dtype=numpy.int32)


def box(low, high, name, material="steel"):
    low, high = numpy.asarray(low, dtype=float), numpy.asarray(high, dtype=float)
    vertices = low + CORNERS * (high - low)
    record = {"name": name, "material": material, "valid": True, "volume": float(numpy.prod(high - low)), "centre": list((low + high) / 2.0)}
    return record, (vertices, FACES.copy())


def check(boxes, connections=()):
    records, meshes = zip(*boxes)
    return plausibility(list(records), list(meshes), list(connections))


def codes(report):
    return sorted({finding["code"] for finding in report["findings"]})


def table():
    return [box([0, 0, 0], [0.4, 0.4, 0.02], "base"), box([0.1, 0.1, 0.02], [0.3, 0.3, 0.5], "post")]


def test_a_post_standing_on_a_base_is_plausible(bridge):
    report = check(table(), [{"a": "base", "b": "post", "kind": "weld"}])
    assert report["plausible"] and report["findings"] == [] and report["warnings"] == [], report
    assert sorted(report["feet"]) == ["base"] and report["contacts"] == 1


def test_overlapping_parts_are_reported_with_their_volume_unless_a_press_fit_joins_them(bridge):
    sunk = [box([0, 0, 0], [0.4, 0.4, 0.02], "base"), box([0.1, 0.1, 0.01], [0.2, 0.2, 0.5], "post")]
    report = check(sunk, [{"a": "base", "b": "post", "kind": "screw"}])
    overlaps = [finding for finding in report["findings"] if finding["code"] == "overlap"]
    assert len(overlaps) == 1 and overlaps[0]["parts"] == ["base", "post"] and abs(overlaps[0]["mm3"] - 100_000.0) < 2_000.0, overlaps
    assert check(sunk, [{"a": "base", "b": "post", "kind": "press_fit"}])["plausible"]


def test_an_overlap_below_the_visible_volume_is_slop(bridge):
    grazing = [box([0, 0, 0], [0.4, 0.4, 0.02], "base"), box([0.1, 0.1, 0.0199], [0.12, 0.12, 0.5], "post")]
    assert check(grazing)["plausible"]


def test_a_part_with_no_contact_chain_to_the_ground_is_floating(bridge):
    report = check(table() + [box([0.0, 0.0, 0.7], [0.1, 0.1, 0.8], "lamp")])
    assert [finding["parts"] for finding in report["findings"] if finding["code"] == "floating"] == [["lamp"]], report["findings"]
    assert not report["plausible"]


def test_a_heavy_arm_reaching_past_the_base_tips_the_object_over(bridge):
    leaning = table() + [box([0.3, 0.0, 0.45], [2.0, 0.4, 0.5], "arm")]
    report = check(leaning, [{"a": "post", "b": "arm", "kind": "bolt"}])
    assert codes(report) == ["tips_over"], report["findings"]
    tipping = report["findings"][0]
    assert tipping["margin_mm"] < 0.0 and report["centre_of_mass"][0] > 0.4


def test_a_cable_on_the_floor_is_not_a_foot(bridge):
    kettle = [box([0.0, 0.0, 0.03], [0.2, 0.2, 0.3], "body"), box([0.09, 0.0, 0.0], [0.11, 0.6, 0.03], "power_cable", "rubber")]
    report = check(kettle, [{"a": "body", "b": "power_cable", "kind": "press_fit"}])
    assert report["not_feet"] == ["power_cable"] and report["feet"] == []
    assert codes(report) == ["no_feet"], report["findings"]
    as_foot = [box([0.0, 0.0, 0.03], [0.2, 0.2, 0.3], "body"), box([0.09, 0.0, 0.0], [0.11, 0.6, 0.03], "power_rail", "rubber")]
    assert check(as_foot)["feet"] == ["power_rail"]


def test_a_chainring_is_not_taken_for_a_chain(bridge):
    ring = [box([0.0, 0.0, 0.0], [0.2, 0.2, 0.02], "chainring")]
    assert check(ring)["feet"] == ["chainring"]


def test_a_broken_solid_is_reported(bridge):
    record, mesh = box([0, 0, 0], [0.1, 0.1, 0.1], "block")
    report = check([(dict(record, valid=False), mesh)])
    assert codes(report) == ["invalid_solid"] and not report["plausible"]


def test_a_declared_connection_between_parts_apart_is_a_warning(bridge):
    apart = table() + [box([0.5, 0.0, 0.0], [0.6, 0.1, 0.1], "stool")]
    report = check(apart, [{"a": "post", "b": "stool", "kind": "glue"}])
    assert report["plausible"] and [warning["code"] for warning in report["warnings"]] == ["declared_apart"]


def test_the_native_pairs_measure_a_box_inside_a_box_and_touching_faces(bridge):
    outer = box([0, 0, 0], [1, 1, 1], "outer")[1]
    inner = box([0.25, 0.25, 0.25], [0.75, 0.5, 0.5], "inner")[1]
    beside = box([1.0, 0.0, 0.0], [1.5, 0.3, 0.2], "beside")[1]
    found = pair_table([outer, inner, beside], 0.01, 0.0004, 4096, threads=2)
    assert abs(found[0][1] - 0.03125) < 1e-4 and found[0][0] >= 0.01, found
    assert found[1][0] <= 1e-9 and found[1][1] < 1e-9, found
    assert found[2][0] > 0.2 and found[2][1] == 0.0, found
    again = pair_table([outer, inner, beside], 0.01, 0.0004, 4096, threads=1)
    assert numpy.array_equal(found, again)


if __name__ == "__main__":
    run(globals())
