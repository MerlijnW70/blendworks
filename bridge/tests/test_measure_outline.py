import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy

from harness import run

from measure_helpers import WOOD, busy, canvas, paint, polygon_cover, saved

CENTRE = 300.0
BOTTOM = 760.0
VASE_PX = 600.0
VASE_M = 0.3
PIXEL_TOLERANCE = 1.5


def vase_radius(share):
    return 60.0 + 40.0 * math.sin(math.pi * 1.2 * share) - 20.0 * share


def vase_polygon(centre=CENTRE, bottom=BOTTOM):
    shares = numpy.linspace(0.0, 1.0, 160)
    right = [[centre + vase_radius(s), bottom - s * VASE_PX] for s in shares]
    left = [[centre - vase_radius(s), bottom - s * VASE_PX] for s in shares[::-1]]
    return right + left


def vase_photo(bridge, name, background=None):
    pixels = canvas(600, 800)
    if background is not None:
        pixels = background(pixels)
    paint(pixels, polygon_cover(pixels, vase_polygon()), WOOD)
    return saved(bridge.workspace, name, pixels)


def known(dimension, metres):
    return {"dimension": dimension, "metres": metres, "source": "synthetic photograph"}


def check_vase(result, tolerance_px):
    scale = VASE_M / VASE_PX
    for z, left, right in result["stations"]:
        share = z / result["height_m"]
        if 0.03 < share < 0.97:
            half = (right - left) / 2.0
            assert abs(half - vase_radius(share) * scale) <= tolerance_px * scale, (share, half, vase_radius(share) * scale)
            assert abs((right + left) / 2.0) <= tolerance_px * scale, (share, left, right)


def test_a_revolved_vase_comes_back_as_width_per_height_and_a_revolve_profile(bridge):
    image = vase_photo(bridge, "vase")
    result = bridge.ok("measure_part", image=image, kind="outline", crop=[150, 120, 450, 790], known=known("height", VASE_M), stations=40)
    assert abs(result["height_m"] - VASE_M) < 1e-6
    assert len(result["stations"]) == 40
    check_vase(result, PIXEL_TOLERANCE)
    profile = result["lathe"]["profile"]
    assert profile[0] == [0.0, 0.0] and profile[-1][0] == 0.0 and abs(profile[-1][1] - VASE_M) < 1e-4
    xs = [x for x, _ in result["outline"]]
    zs = [z for _, z in result["outline"]]
    assert abs(min(zs)) < 0.002 and abs(max(zs) - VASE_M) < 0.002
    assert abs(max(xs) - max(vase_radius(s) for s in numpy.linspace(0, 1, 400)) * VASE_M / VASE_PX) < 0.002
    with open(os.path.join(bridge.workspace, result["record"]), encoding="utf-8") as handle:
        record = json.load(handle)
    assert record["kind"] == "outline" and record["views"][0]["role"] == "front"
    assert abs(record["views"][0]["scale_m_per_px"] - VASE_M / VASE_PX) < 1e-7
    assert "sections" not in result
    assert result["dimensions"]["height"] == {"from": "given", "metres": VASE_M, "source": "synthetic photograph"}
    assert result["dimensions"]["width"]["from"] == "measured" and result["dimensions"]["depth"]["from"] == "assumed"


def test_a_point_on_the_object_finds_its_crop_on_a_busy_background(bridge):
    image = vase_photo(bridge, "busy_vase", busy)
    result = bridge.ok("measure_part", image=image, kind="outline", point=[300, 500], known=known("height", VASE_M))
    found = result["segmentation"][0]["crop_found"]
    assert found[0] <= 300 - 115 and found[2] >= 300 + 115 and found[1] <= BOTTOM - VASE_PX and found[3] >= BOTTOM, found
    check_vase(result, 2.5)


def box_side(pixels, share_bulge):
    shares = numpy.linspace(0.0, 1.0, 100)
    back = [[340.0 + share_bulge * s, 600.0 - 400.0 * s] for s in shares]
    return [[260.0, 600.0], *back, [260.0, 200.0]]


def test_a_side_photograph_adds_depth_per_height_on_the_side_the_front_faces(bridge):
    front = canvas(600, 700)
    paint(front, polygon_cover(front, [[200, 600], [400, 600], [400, 200], [200, 200]]), WOOD)
    side = canvas(600, 700)
    paint(side, polygon_cover(side, box_side(side, 30.0)), WOOD)
    front_image = saved(bridge.workspace, "box_front", front)
    side_image = saved(bridge.workspace, "box_side", side)
    for facing, sign in (("left", 1.0), ("right", -1.0)):
        result = bridge.ok("measure_part", image=front_image, kind="outline", crop=[170, 170, 430, 630], known=known("height", 0.4), stations=21,
                           side={"image": side_image, "crop": [230, 170, 400, 630], "facing": facing}, record=f"measure/box_{facing}.json")
        assert result["views"]["height_spread"] < 0.01
        for z, x_left, x_right, y_front, y_back in result["stations"][1:-1]:
            share = z / 0.4
            assert abs(x_left + 0.1) < 0.0015 and abs(x_right - 0.1) < 0.0015
            centre = (260.0 + 370.0) / 2.0
            near, far = (260.0 - centre) / 1000.0, (340.0 + 30.0 * share - centre) / 1000.0
            expected = (near, far) if sign > 0 else (-far, -near)
            assert abs(y_front - expected[0]) < 0.0015 and abs(y_back - expected[1]) < 0.0015, (facing, share, y_front, y_back, expected)
        middle = result["sections"][10]
        assert abs(middle["width"] - 0.2) < 0.002 and abs(middle["depth"] - 0.095) < 0.002


def keystoned(pixels):
    paint(pixels, polygon_cover(pixels, [[180, 650], [420, 650], [400, 150], [200, 150]]), WOOD)
    return pixels


def widths(result):
    inner = [right - left for z, left, right in result["stations"][2:-2]]
    return (max(inner) - min(inner)) / numpy.mean(inner)


def test_a_camera_looking_up_is_found_from_the_vertical_edges_and_corrected_on_request(bridge):
    image = saved(bridge.workspace, "keystone", keystoned(canvas(600, 800)))
    plain = bridge.ok("measure_part", image=image, kind="outline", crop=[150, 120, 450, 680], known=known("height", 0.5), record="measure/plain.json")
    assert plain["perspective"]["corrected"] is False
    assert abs(plain["perspective"]["edge_convergence_deg"] - 2.0 * math.degrees(math.atan(20.0 / 500.0))) < 0.3
    assert plain["perspective"]["camera"] == "looking up" and "vertical_edges" in plain["perspective"]["note"]
    assert widths(plain) > 0.15
    fixed = bridge.ok("measure_part", image=image, kind="outline", crop=[150, 120, 450, 680], known=known("height", 0.5), perspective="vertical_edges",
                      record="measure/fixed.json")
    assert fixed["perspective"]["corrected"] is True
    assert widths(fixed) < 0.02, widths(fixed)


def test_an_object_without_straight_sides_is_left_uncorrected(bridge):
    image = vase_photo(bridge, "round_vase")
    result = bridge.ok("measure_part", image=image, kind="outline", crop=[150, 120, 450, 790], known=known("height", VASE_M), perspective="vertical_edges")
    assert result["perspective"]["corrected"] is False
    check_vase(result, PIXEL_TOLERANCE)


def test_a_mask_from_elsewhere_replaces_the_segmentation(bridge):
    image = vase_photo(bridge, "masked_vase", busy)
    white = canvas(600, 800, (0.0, 0.0, 0.0))
    paint(white, polygon_cover(white, vase_polygon()), (1.0, 1.0, 1.0))
    mask = saved(bridge.workspace, "masked_vase_mask", white)
    result = bridge.ok("measure_part", image=image, kind="outline", mask=mask, known=known("height", VASE_M))
    assert result["segmentation"][0]["method"] == "mask"
    check_vase(result, PIXEL_TOLERANCE)
    small = saved(bridge.workspace, "small_mask", canvas(300, 400, (1.0, 1.0, 1.0)))
    message = bridge.refuse("measure_part", "bad_args", image=image, kind="outline", mask=small, known=known("height", VASE_M))
    assert "300x400" in message


def test_neither_crop_nor_point_is_refused(bridge):
    image = vase_photo(bridge, "lonely")
    message = bridge.refuse("measure_part", "bad_args", image=image, kind="outline", known=known("height", VASE_M))
    assert "crop" in message and "point" in message


def run_all():
    run(globals())


def lying_bar_photo(bridge):
    pixels = canvas(600, 800)
    paint(pixels, polygon_cover(pixels, [[60.0, 470.0], [480.0, 470.0], [540.0, 420.0], [120.0, 420.0]]), WOOD)
    return saved(bridge.workspace, "lying", pixels)


def test_an_overall_length_scales_a_lying_outline_by_its_long_axis_and_height_and_width_keep_their_spans(bridge):
    image = lying_bar_photo(bridge)
    by_length = bridge.ok("measure_part", image=image, kind="outline", crop=[30, 380, 570, 500], known=known("length", 0.48), record="measure/by_length.json")
    assert abs(by_length["length_m"] - 0.48) < 0.003 and abs(by_length["width_m"] - 0.42) < 0.008 and abs(by_length["height_m"] - 0.05) < 0.003
    assert by_length["scaled_by"]["dimension"] == "length" and "long axis" in by_length["scaled_by"]["measured_as"]
    assert by_length["dimensions"]["length"]["from"] == "given" and by_length["dimensions"]["width"]["from"] == "measured"
    by_width = bridge.ok("measure_part", image=image, kind="outline", crop=[30, 380, 570, 500], known=known("width", 0.42), record="measure/by_width.json")
    assert abs(by_width["length_m"] - 0.48) < 0.008 and by_width["scaled_by"]["measured_as"] == "the widest row of the outline"
    by_height = bridge.ok("measure_part", image=image, kind="outline", crop=[30, 380, 570, 500], known=known("height", 0.05), record="measure/by_height.json")
    assert abs(by_height["width_m"] - 0.42) < 0.01 and by_height["scaled_by"]["measured_as"] == "the outline's height, bottom to top"


if __name__ == "__main__":
    run_all()
