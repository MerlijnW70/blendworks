import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy

from harness import run
from blendworks_bridge.packs.segment.segment_env import ENV_VARIABLE, SETUP_COMMAND, installed
from blendworks_bridge.packs.segment.segment_regions import components, iou
from segment_scenes import ball, distances_to, drawn_photo, mug, pixels, reference_outline, render_known, ring, studio, vase

LEAST_IOU = 0.98
EDGE_TOLERANCE_PX = 2.0
MOST_OF_OUTLINE = 0.9


def refused_without_runtime(bridge, image):
    saved = os.environ.get(ENV_VARIABLE)
    os.environ[ENV_VARIABLE] = tempfile.mkdtemp(prefix="blendworks-no-segment-")
    try:
        reply = bridge.call("segment", image=image)
    finally:
        if saved is None:
            os.environ.pop(ENV_VARIABLE)
        else:
            os.environ[ENV_VARIABLE] = saved
    assert not reply["ok"], reply.get("result")
    error = reply["error"]
    assert "segment_environment" in error["message"] and SETUP_COMMAND in error["message"] + error.get("hint", ""), error


def runtime_ready(bridge):
    refused_without_runtime(bridge, drawn_photo(bridge))
    if installed() is None:
        print(f"the segmentation runtime is not installed; only its refusal was checked (install it with {SETUP_COMMAND})")
        return False
    return True


def segmented(bridge, image, **args):
    return bridge.ok("segment", image=image, device="cpu", **args)


def mask_of(bridge, result):
    return pixels(os.path.join(bridge.workspace, result["files"]["mask"]))[:, :, 0] > 0.5


def outline_of(bridge, result):
    with open(os.path.join(bridge.workspace, result["files"]["outline"]), encoding="utf-8") as handle:
        return numpy.array(json.load(handle)["points"])


def inside_rightmost(coverage, inset=3):
    rows, columns = numpy.nonzero(coverage > 0.5)
    right = int(numpy.argmax(columns))
    return [float(columns[right] - inset), float(rows[right])]


def assert_matches(bridge, result, coverage):
    mask = mask_of(bridge, result)
    overlap = iou(mask, coverage > 0.5)
    assert overlap >= LEAST_IOU, f"IoU {overlap:.4f} against the rendered silhouette"
    near = distances_to(outline_of(bridge, result), reference_outline(coverage)) <= EDGE_TOLERANCE_PX
    print(f"{result['image']}: IoU {overlap:.4f}, {near.mean():.3f} of the outline within {EDGE_TOLERANCE_PX} px, flags {result['quality']['flags']}")
    assert near.mean() >= MOST_OF_OUTLINE, f"only {near.mean():.3f} of the outline lies within {EDGE_TOLERANCE_PX} px of the silhouette"
    return mask


def test_a_vase_on_a_plain_backdrop_is_cut_to_its_rendered_silhouette(bridge):
    if not runtime_ready(bridge):
        return
    studio(bridge, busy=False)
    vase(bridge)
    coverage = render_known(bridge, "vase.png")
    result = segmented(bridge, "vase.png")
    assert_matches(bridge, result, coverage)
    quality = result["quality"]
    assert not {"cropped", "low_agreement", "fragments", "holes"} & set(quality["flags"]), quality
    assert quality["agreement_iou"] >= 0.9 and result["confidence"] >= 0.8, quality
    refinement = quality["edge_refinement"]
    assert refinement["points"] == result["outline_points"] and refinement["snapped_share"] > 0.9 and "mean_shift_px" in refinement, refinement
    for key in ("mask", "cutout", "outline", "report"):
        assert os.path.isfile(os.path.join(bridge.workspace, result["files"][key])), key
    cutout = pixels(os.path.join(bridge.workspace, result["files"]["cutout"]))
    assert cutout[0, 0, 3] == 0.0 and cutout[int(cutout.shape[0] * 0.55), cutout.shape[1] // 2, 3] == 1.0


def test_a_mug_on_marble_keeps_its_thin_handle_the_hole_through_it_and_the_handle_as_a_part(bridge):
    if not runtime_ready(bridge):
        return
    studio(bridge, busy=True)
    mug(bridge)
    coverage = render_known(bridge, "mug.png")
    result = segmented(bridge, "mug.png", parts=[{"name": "handle", "points": [inside_rightmost(coverage)]}])
    assert_matches(bridge, result, coverage)
    assert "holes" in result["quality"]["flags"] and len(result["quality"]["holes"]) == 1, result["quality"]["holes"]
    part = result["parts"][0]
    assert part["accepted"] and part["pieces"] == 1 and part["holes"] == 0, part
    assert part["box"][0] > result["object_box"][0] + (result["object_box"][2] - result["object_box"][0]) * 0.5, part


def test_a_ring_is_cut_with_its_hole(bridge):
    if not runtime_ready(bridge):
        return
    studio(bridge, busy=False)
    ring(bridge)
    coverage = render_known(bridge, "ring.png")
    result = segmented(bridge, "ring.png")
    mask = assert_matches(bridge, result, coverage)
    holes = result["quality"]["holes"]
    assert len(holes) == 1, holes
    x0, y0, x1, y1 = holes[0]["box"]
    assert not mask[(y0 + y1) // 2, (x0 + x1) // 2]


def test_a_vase_cut_by_the_frame_is_flagged_cropped(bridge):
    if not runtime_ready(bridge):
        return
    studio(bridge, busy=False)
    vase(bridge, location=(1.08, 0.0, 0.0))
    render_known(bridge, "edge.png")
    result = segmented(bridge, "edge.png")
    quality = result["quality"]
    assert "cropped" in quality["flags"] and quality["touches_frame"] == ["right"], quality
    assert quality["confidence_factors"]["frame"] == 0.5 and result["confidence"] <= 0.5, result["confidence"]


def test_two_objects_without_a_hint_are_flagged_and_a_point_picks_one(bridge):
    if not runtime_ready(bridge):
        return
    studio(bridge, busy=False)
    vase(bridge, location=(-0.5, 0.0, 0.0))
    ball(bridge)
    coverage = render_known(bridge, "pair.png")
    result = segmented(bridge, "pair.png")
    quality = result["quality"]
    print(f"pair without a hint: flags {quality['flags']}, agreement {quality['agreement_iou']}")
    assert {"low_agreement", "fragments"} <= set(quality["flags"]) and len(quality["fragments"]) == 1, quality
    assert quality["agreement_iou"] < 0.9 and result["confidence"] < 0.9, quality
    labels, areas = components(coverage > 0.5)
    ball_label = 1 + int(numpy.argmin(areas))
    rows, columns = numpy.nonzero(labels == ball_label)
    picked = bridge.ok("segment", image="pair.png", device="cpu", points=[[float(columns.mean()), float(rows.mean())]], out="segment/ball")
    ball_mask = mask_of(bridge, picked)
    assert iou(ball_mask, labels == ball_label) >= LEAST_IOU and picked["quality"]["fragments"], picked["quality"]


if __name__ == "__main__":
    run(globals())
