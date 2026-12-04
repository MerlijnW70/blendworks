import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

from measure_helpers import WOOD, canvas, paint, polygon_cover, saved

STEPPED = [[200, 600], [400, 600], [400, 334], [350, 334], [350, 200], [250, 200], [250, 334], [200, 334]]
HEIGHT_M = 0.4


def measured(bridge, name, polygon):
    pixels = canvas(600, 700)
    paint(pixels, polygon_cover(pixels, polygon), WOOD)
    image = saved(bridge.workspace, name, pixels)
    known = {"dimension": "height", "metres": HEIGHT_M, "source": "synthetic photograph"}
    return bridge.ok("measure_part", image=image, kind="outline", crop=[150, 150, 450, 650], known=known)["record"]


def block(name, size, location, rotation=(0.0, 0.0, 0.0), parent=None):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location, rotation=[math.radians(value) for value in rotation])
    item = bpy.context.active_object
    item.name = name
    item.scale = size
    if parent is not None:
        item.parent = parent
    return item


def test_an_exact_block_scores_near_one_and_a_wider_one_shows_its_excess_in_square_centimetres(bridge):
    record = measured(bridge, "plain_block", [[200, 600], [400, 600], [400, 200], [200, 200]])
    block("exact", (0.2, 0.1, 0.4), (3.0, 1.0, 0.2))
    exact = bridge.ok("photo_fidelity", name="exact", record=record)
    assert exact["iou"] >= 0.98 and exact["mean_mm"] <= 1.0, exact
    assert abs(exact["height_mm"]["model"] - 400.0) < 0.5 and abs(exact["height_mm"]["photo"] - 400.0) < 3.0
    assert os.path.isfile(os.path.join(bridge.workspace, exact["image"]))
    block("wide", (0.22, 0.1, 0.4), (-2.0, 0.0, 0.2))
    wide = bridge.ok("photo_fidelity", name="wide", record=record)
    assert abs(wide["iou"] - 0.2 / 0.22) < 0.015, wide["iou"]
    assert abs(wide["too_wide_cm2"] - 2.0 * 40.0) < 8.0 and wide["too_narrow_cm2"] < 3.0, wide
    assert 8.0 <= wide["largest_mm"] <= 13.0, wide["largest_mm"]


def test_a_block_turned_in_the_photo_plane_is_aligned_back(bridge):
    record = measured(bridge, "turned_block", [[200, 600], [400, 600], [400, 200], [200, 200]])
    block("turned", (0.2, 0.1, 0.4), (0.7, 0.0, 0.25), rotation=(0.0, 3.0, 0.0))
    result = bridge.ok("photo_fidelity", name="turned", record=record)
    assert result["iou"] >= 0.97 and abs(abs(result["alignment"]["rotation_deg"]) - 3.0) <= 0.5, result
    still = bridge.ok("photo_fidelity", name="turned", record=record, rotate=False)
    assert still["alignment"]["rotation_deg"] == 0.0 and still["iou"] < result["iou"]


def test_regions_and_parts_score_on_their_own_and_the_thinnest_is_named(bridge):
    record = measured(bridge, "stepped", STEPPED)
    root = block("cabinet", (0.2, 0.1, 0.266), (0.0, 0.0, 0.133))
    block("lid", (1.0, 1.0, 0.5), (0.0, 0.0, 0.75), parent=root)
    regions = [{"name": "base", "from": 0.0, "to": 0.6}, {"name": "top", "from": 0.72, "to": 1.0}, {"name": "lid", "part": "lid"}]
    result = bridge.ok("photo_fidelity", name="cabinet", record=record, regions=regions)
    by_name = {region["name"]: region for region in result["regions"]}
    assert by_name["base"]["iou"] >= 0.97, by_name["base"]
    assert abs(by_name["top"]["iou"] - 0.5) < 0.04, by_name["top"]
    assert by_name["top"]["too_wide_cm2"] > 25.0 and by_name["top"]["too_narrow_cm2"] < 2.0
    assert by_name["lid"]["part"] == "lid" and by_name["lid"]["iou"] < 0.6
    assert result["thinnest_region"] == "top"


def test_a_stand_left_out_by_pattern_does_not_count(bridge):
    record = measured(bridge, "stand_block", [[200, 600], [400, 600], [400, 200], [200, 200]])
    root = block("display", (0.2, 0.1, 0.4), (0.0, 0.0, 0.2))
    block("display_stand", (2.0, 0.5, 0.1), (0.0, 0.0, -0.6), parent=root)
    whole = bridge.ok("photo_fidelity", name="display", record=record)
    alone = bridge.ok("photo_fidelity", name="display", record=record, exclude=["*stand*"])
    assert alone["iou"] >= 0.98 and whole["iou"] < 0.9, (alone["iou"], whole["iou"])


def test_a_guessed_depth_cannot_hide_behind_a_good_front(bridge):
    front = canvas(600, 700)
    paint(front, polygon_cover(front, [[200, 600], [400, 600], [400, 200], [200, 200]]), WOOD)
    side = canvas(600, 700)
    paint(side, polygon_cover(side, [[250, 600], [350, 600], [350, 200], [250, 200]]), WOOD)
    known = {"dimension": "height", "metres": HEIGHT_M, "source": "synthetic photograph"}
    measured_both = bridge.ok("measure_part", image=saved(bridge.workspace, "two_front", front), kind="outline", crop=[150, 150, 450, 650], known=known,
                              side={"image": saved(bridge.workspace, "two_side", side), "crop": [200, 150, 400, 650]})
    assert measured_both["dimensions"]["depth"]["from"] == "measured" and measured_both["dimensions"]["height"]["from"] == "given"
    block("deep", (0.2, 0.15, 0.4), (0.0, 0.0, 0.2))
    result = bridge.ok("photo_fidelity", name="deep", record=measured_both["record"])
    assert result["view"] == "front" and result["iou"] >= 0.98
    assert abs(result["side"]["iou"] - 0.1 / 0.15) < 0.02, result["side"]["iou"]
    assert result["checked"]["depth"] == "checked against the side photograph"


def test_a_front_only_record_says_depth_was_not_checked(bridge):
    record = measured(bridge, "front_alone", [[200, 600], [400, 600], [400, 200], [200, 200]])
    block("alone", (0.2, 0.3, 0.4), (0.0, 0.0, 0.2))
    result = bridge.ok("photo_fidelity", name="alone", record=record)
    assert result["checked"]["depth"] == "not checked: no side photograph" and "side" not in result
    assert result["checked"]["width"] == "checked against the front photograph"


def test_a_record_without_a_side_view_refuses_the_side(bridge):
    record = measured(bridge, "front_only", [[200, 600], [400, 600], [400, 200], [200, 200]])
    block("lonely", (0.2, 0.1, 0.4), (0.0, 0.0, 0.2))
    message = bridge.refuse("photo_fidelity", "bad_args", name="lonely", record=record, view="side")
    assert "side" in message


def run_all():
    run(globals())


if __name__ == "__main__":
    run_all()
