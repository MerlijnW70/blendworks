import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy

from harness import run
from measure_helpers import WOOD, bead_and_cove, busy, canvas, paint, polygon_cover, saved, tube_cover, turned_cover

LENGTH_M = 0.5
FOOT = (200.0, 860.0)
TOP = (236.0, 60.0)
AXIS_PX = float(numpy.hypot(TOP[0] - FOOT[0], TOP[1] - FOOT[1]))
KNOWN = {"dimension": "length", "metres": LENGTH_M, "source": "synthetic test silhouette"}
TURNED_TOLERANCE_PX = 1.5


def leg_photo(workspace, name, background=None, occluder=None):
    pixels = canvas(420, 920) if background is None else background
    paint(pixels, turned_cover(pixels, FOOT, TOP, bead_and_cove), WOOD)
    if occluder is not None:
        paint(pixels, occluder(pixels), WOOD)
    return saved(workspace, name, pixels)


def measure_leg(bridge, image, **extra):
    args = dict(image=image, kind="turned", crop=[120, 30, 330, 890], axis=[[FOOT[0] + 4, FOOT[1] - 6], [TOP[0] - 3, TOP[1] + 6]], known=KNOWN, ends=["clean", "clean"])
    args.update(extra)
    return bridge.ok("measure_part", **args)


def recovered_error_px(result):
    scale = LENGTH_M / AXIS_PX
    shares = numpy.array([t for t, _ in result["diameters_m"]])
    measured = numpy.array([d for _, d in result["diameters_m"]]) / 2.0 / scale
    return float(numpy.max(numpy.abs(measured - bead_and_cove(shares))))


def test_a_turned_profile_with_a_bead_and_a_cove_is_recovered_and_its_stations_keep_both(bridge):
    result = measure_leg(bridge, leg_photo(bridge.workspace, "plain_leg"))
    assert result["verdict"] == "clean", result["advice"]
    assert recovered_error_px(result) < TURNED_TOLERANCE_PX
    assert abs(result["length_m"] - LENGTH_M) < 0.004
    stations = numpy.array(result["wood_turn"]["stations"])
    bead = stations[numpy.argmin(numpy.abs(stations[:, 0] - 0.3))]
    cove = stations[numpy.argmin(numpy.abs(stations[:, 0] - 0.62))]
    largest = result["wood_turn"]["diameter"] / 2.0 / (LENGTH_M / AXIS_PX)
    assert abs(bead[0] - 0.3) < 0.02 and abs(bead[1] * largest - bead_and_cove(0.3)) < 2.0
    assert abs(cove[0] - 0.62) < 0.02 and abs(cove[1] * largest - bead_and_cove(0.62)) < 2.0
    assert os.path.isfile(os.path.join(bridge.workspace, result["overlay"]))
    assert result["segmentation"][0]["method"] == "threshold"


def neighbour(pixels):
    return tube_cover(pixels, [[246.0, 600.0], [256.0, 340.0]], 14.0)


def test_a_neighbour_on_one_side_widens_only_that_side_and_the_narrower_side_is_used(bridge):
    result = measure_leg(bridge, leg_photo(bridge.workspace, "occluded_leg", occluder=neighbour))
    assert result["verdict"] == "occluded", result
    assert 0.1 < result["confidence"]["occluded_share"] < 0.4
    assert recovered_error_px(result) < TURNED_TOLERANCE_PX * 1.5


def test_a_busy_scene_is_cut_from_the_crop_by_colour(bridge):
    background = busy(canvas(420, 920))
    result = measure_leg(bridge, leg_photo(bridge.workspace, "busy_leg", background=background))
    assert result["segmentation"][0]["method"] == "cut"
    assert recovered_error_px(result) < TURNED_TOLERANCE_PX * 2


def test_an_axis_across_the_part_is_unusable(bridge):
    image = leg_photo(bridge.workspace, "off_axis_leg")
    result = measure_leg(bridge, image, axis=[[10.0, 450.0], [410.0, 450.0]], crop=[0, 0, 420, 920])
    assert result["verdict"] == "unusable"


def test_a_turned_part_without_an_axis_or_with_a_tiny_crop_is_refused(bridge):
    image = leg_photo(bridge.workspace, "refused_leg")
    bridge.refuse("measure_part", "bad_args", image=image, kind="turned", crop=[120, 30, 330, 890], known=KNOWN)
    bridge.refuse("measure_part", "bad_args", image=image, kind="turned", crop=[120, 30, 125, 40], axis=[[121, 31], [124, 39]], known=KNOWN)
    bridge.refuse("measure_part", "bad_args", image=image, kind="bent", crop=[120, 30, 330, 890], known=KNOWN)


def run_all():
    run(globals())


if __name__ == "__main__":
    run_all()
