import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy

from harness import run
from segment_scenes import drawn_photo
from blendworks_bridge.packs.segment.segment_outline import hole_outline, matte_outline, outward_normals, refined_outline, signed_area
from blendworks_bridge.packs.segment.segment_parts import judged_part
from blendworks_bridge.packs.segment.segment_quality import quality
from blendworks_bridge.packs.segment.segment_raster import filled
from blendworks_bridge.packs.segment.segment_regions import hole_masks, iou

SIZE = 200


def soft_disc(radius, centre=(100.0, 100.0), size=SIZE, width=1.0):
    rows, columns = numpy.mgrid[0:size, 0:size] + 0.5
    distance = numpy.hypot(columns - centre[0], rows - centre[1])
    return numpy.clip((radius - distance) / width + 0.5, 0.0, 1.0)


def radii(points, centre=(100.0, 100.0)):
    return numpy.hypot(points[:, 0] - centre[0], points[:, 1] - centre[1])


def test_a_filled_polygon_holds_the_pixels_whose_centres_lie_inside(bridge):
    angles = numpy.linspace(0.0, 2.0 * numpy.pi, 400, endpoint=False)
    circle = numpy.stack([100.0 + 50.0 * numpy.cos(angles), 100.0 + 50.0 * numpy.sin(angles)], axis=1)
    mask = filled(circle, (SIZE, SIZE))
    assert abs(mask.sum() - numpy.pi * 50.0 ** 2) < 0.004 * numpy.pi * 50.0 ** 2, mask.sum()
    assert mask[100, 100] and not mask[100, 152] and mask[100, 148]
    square = numpy.array([[10.0, 10.0], [20.0, 10.0], [20.0, 20.0], [10.0, 20.0]])
    assert filled(square, (SIZE, SIZE)).sum() == 100
    assert filled(square[::-1], (SIZE, SIZE)).sum() == 100


def test_the_matte_outline_traces_the_half_level_and_its_normals_point_out(bridge):
    matte = soft_disc(40.0, width=6.0)
    outline = matte_outline(matte, matte > 0.5)
    assert numpy.abs(radii(outline) - 40.0).max() < 0.1
    normals = outward_normals(outline)
    outward = (outline - 100.0) / radii(outline)[:, None]
    assert (normals * outward).sum(axis=1).min() > 0.9
    assert (outward_normals(outline[::-1]) * outward[::-1]).sum(axis=1).min() > 0.9
    assert signed_area(outline) * signed_area(outline[::-1]) < 0


def test_refinement_moves_a_loose_matte_outline_onto_the_sharp_image_edge(bridge):
    gray = 0.2 + 0.6 * soft_disc(40.0, width=1.0)
    loose = soft_disc(38.6, width=8.0)
    outline = matte_outline(loose, loose > 0.5)
    refined, holes, report = refined_outline(gray, outline)
    assert numpy.abs(radii(outline) - 38.6).max() < 0.1 and holes == []
    assert numpy.abs(radii(refined) - 40.0).max() < 0.15, numpy.abs(radii(refined) - 40.0).max()
    assert 1.2 < report["mean_shift_px"] < 1.6 and report["snapped_share"] == 1.0, report


def test_a_hole_gets_its_own_refined_outline(bridge):
    gray = 0.2 + 0.6 * (soft_disc(60.0) - soft_disc(25.0))
    matte = soft_disc(60.0, width=4.0) - soft_disc(26.0, width=4.0)
    mask = matte > 0.5
    found = hole_masks(mask)
    assert len(found) == 1
    ring = hole_outline(matte, found[0])
    assert numpy.abs(radii(ring) - 26.0).max() < 0.1
    refined, holes, _ = refined_outline(gray, matte_outline(matte, mask), [ring])
    assert numpy.abs(radii(holes[0]) - 25.0).max() < 0.15 and numpy.abs(radii(refined) - 60.0).max() < 0.15


def test_the_quality_report_flags_a_cropped_object_fragments_holes_and_disagreement(bridge):
    matte = soft_disc(60.0, centre=(30.0, 100.0)) - soft_disc(15.0, centre=(40.0, 100.0)) + soft_disc(8.0, centre=(170.0, 170.0))
    mask = matte > 0.5
    main = mask & (numpy.mgrid[0:SIZE, 0:SIZE][1] < 120)
    outline = matte_outline(matte, main)
    refinement = {"snapped_share": 1.0}
    other = soft_disc(60.0, centre=(70.0, 100.0)) > 0.5
    confidence, report = quality(matte, main, iou(mask, other), mask, [{"pixels": int((mask & ~main).sum()), "box": None}], outline, refinement, {"mode": "photo"})
    assert set(report["flags"]) == {"cropped", "low_agreement", "fragments", "holes"}, report["flags"]
    assert report["touches_frame"] == ["left"] and len(report["holes"]) == 1
    assert confidence < 0.5 * report["agreement_iou"] + 1e-9


def test_a_part_is_accepted_only_whole_without_holes_and_with_a_high_score(bridge):
    inside = numpy.ones((SIZE, SIZE), dtype=bool)
    whole = soft_disc(30.0) > 0.5
    accepted, _ = judged_part({"name": "knob"}, whole, 0.97, inside)
    assert accepted["accepted"] and accepted["pieces"] == 1 and "reason" not in accepted
    split = whole | (soft_disc(20.0, centre=(170.0, 30.0)) > 0.5)
    broken, _ = judged_part({"name": "boiler"}, split, 0.97, inside)
    assert not broken["accepted"] and "2 pieces" in broken["reason"] and "material" in broken["reason"]
    holed, _ = judged_part({"name": "lid"}, whole & ~(soft_disc(8.0) > 0.5), 0.97, inside)
    assert not holed["accepted"] and "holes" in holed["reason"]
    unsure, _ = judged_part({"name": "collector"}, whole, 0.87, inside)
    assert not unsure["accepted"] and "score" in unsure["reason"]


def test_segment_refuses_bad_hints_parts_and_photographs_before_running_any_model(bridge):
    photo = drawn_photo(bridge)
    assert "negative points need points or a box" in bridge.refuse("segment", "bad_args", image=photo, negative=[[10.0, 10.0]])
    twice = [{"name": "knob", "points": [[40.0, 40.0]]}, {"name": "knob", "points": [[50.0, 50.0]]}]
    assert "unique" in bridge.refuse("segment", "bad_args", image=photo, parts=twice)
    assert "must start with a letter" in bridge.refuse("segment", "bad_args", image=photo, parts=[{"name": "../knob", "points": [[40.0, 40.0]]}])
    assert "does not exist" in bridge.refuse("segment", "not_found", image="missing.png")


if __name__ == "__main__":
    run(globals())
