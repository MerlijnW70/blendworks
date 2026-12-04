import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run
from blendworks_bridge.packs.segment.segment_lines import line_segmentation
from blendworks_bridge.packs.segment.segment_regions import iou
from segment_scenes import drawn_photo, pixels

WIDTH, HEIGHT = 480, 320
PAPER = (0.02, 0.12, 0.8)
GRID = (0.12, 0.25, 0.85)
INK = (0.95, 0.97, 1.0)
LINE_PX = 2.0


def shape_masks():
    rows, columns = numpy.mgrid[0:HEIGHT, 0:WIDTH].astype(float)
    body = (numpy.abs(columns - 240) < 160) & (numpy.abs(rows - 150) < 60)
    wheel = (columns - 150) ** 2 + (rows - 215) ** 2 < 45 ** 2
    cabin = ((columns - 250) ** 2 / 110 ** 2 + (rows - 95) ** 2 / 70 ** 2) < 1.0
    return body | wheel | cabin, wheel, rows, columns


def edge_of(mask, width):
    grown = mask.copy()
    shrunk = mask.copy()
    for _ in range(int(width)):
        grown[1:] |= grown[:-1].copy()
        grown[:, 1:] |= grown[:, :-1].copy()
        shrunk[1:] &= shrunk[:-1].copy()
        shrunk[:, 1:] &= shrunk[:, :-1].copy()
    return grown & ~shrunk


def blueprint(bridge, name, gap):
    solid, wheel, rows, columns = shape_masks()
    rgb = numpy.empty((HEIGHT, WIDTH, 3), dtype=numpy.float32)
    rgb[:] = PAPER
    rgb[(rows % 24 < 1) | (columns % 24 < 1)] = GRID
    outline = edge_of(solid, LINE_PX)
    if gap:
        outline[(columns > 300) & (columns < 300 + gap) & (rows < 120)] = False
    door = ((numpy.abs(columns - 230) < 1) & (numpy.abs(rows - 150) < 50)) | ((numpy.abs(rows - 130) < 1) & (numpy.abs(columns - 200) < 70))
    window = edge_of(((columns - 250) ** 2 / 70 ** 2 + (rows - 80) ** 2 / 30 ** 2) < 1.0, 1)
    rgb[outline | door | window | edge_of(wheel, LINE_PX)] = INK
    rgba = numpy.concatenate([rgb, numpy.ones((HEIGHT, WIDTH, 1), dtype=numpy.float32)], axis=2)[::-1]
    image = bpy.data.images.new(name, WIDTH, HEIGHT, alpha=True, float_buffer=False)
    try:
        image.pixels.foreach_set(rgba.ravel())
        image.filepath_raw = f"{bridge.workspace}/{name}.png"
        image.file_format = "PNG"
        image.save()
    finally:
        bpy.data.images.remove(image)
    return f"{name}.png", solid


def test_a_blueprint_with_a_grid_and_a_small_gap_is_cut_by_closing_its_outline_and_filling_from_the_border(bridge):
    image, solid = blueprint(bridge, "blueprint", gap=4)
    result = bridge.ok("segment", image=image, device="cpu")
    mask = pixels(os.path.join(bridge.workspace, result["files"]["mask"]))[:, :, 0] > 0.5
    assert result["mode"] == "line_drawing" and result["quality"]["drawing"]["mode"] == "line_drawing", result["quality"]["drawing"]
    assert iou(mask, solid) >= 0.97 and not result["quality"]["holes"], (iou(mask, solid), result["quality"]["holes"])
    assert result["quality"]["agreement_iou"] >= 0.95 and "low_agreement" not in result["quality"]["flags"]
    parted = bridge.ok("segment", image=image, device="cpu", out="segment/wheel", parts=[{"name": "wheel", "points": [[150.0, 240.0]]}])
    wheel = parted["parts"][0]
    assert wheel["accepted"] and abs(wheel["box"][0] - 105) <= 3 and abs(wheel["box"][2] - 195) <= 3 and wheel["box"][1] >= 165, wheel


def test_a_solid_photograph_is_not_taken_for_a_line_drawing(bridge):
    rgb = pixels(os.path.join(bridge.workspace, drawn_photo(bridge)))[:, :, :3]
    drawn, kind = line_segmentation(rgb, {}, [])
    assert drawn is None and kind["mode"] == "photo", kind


if __name__ == "__main__":
    run(globals())
