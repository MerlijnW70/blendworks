import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run
from blendworks_bridge.packs.dataset.dataset_files import decoded, read_png, rle, write_png
from blendworks_bridge.packs.dataset.dataset_meta import describe, stem
from blendworks_bridge.packs.dataset.dataset_semantics import Semantics, phrase

SMALL_MASK = numpy.array([[0, 1, 1, 0], [0, 1, 0, 0], [1, 1, 0, 0]], dtype=bool)


def test_a_mask_encodes_column_first_as_the_coco_run_length_string(bridge):
    encoded = rle(SMALL_MASK)
    assert encoded == {"size": [3, 4], "counts": "255"}
    assert numpy.array_equal(decoded(encoded), SMALL_MASK)


def test_long_and_shrinking_runs_survive_the_coco_string_both_ways(bridge):
    rng = numpy.random.default_rng(3)
    for share in (0.02, 0.5, 0.98):
        mask = rng.random((61, 47)) < share
        mask[10:50, 5:40] = True
        assert numpy.array_equal(decoded(rle(mask)), mask)
    assert numpy.array_equal(decoded(rle(numpy.zeros((5, 5), dtype=bool))), numpy.zeros((5, 5), dtype=bool))


def test_sixteen_bit_id_masks_read_back_exactly(bridge):
    ids = numpy.arange(12 * 9, dtype=numpy.uint16).reshape(12, 9) * 600
    path = os.path.join(tempfile.mkdtemp(), "ids.png")
    write_png(path, ids)
    assert numpy.array_equal(read_png(path), ids)


def test_names_and_custom_properties_give_roles_and_wood_fields(bridge):
    assert stem("b_screw_ring_0", ("b",)) == "screw_ring"
    assert stem("GroundCover_short_grass_e001", ("GroundCover",)) == "short_grass"
    assert stem("b_cane_pass3", ("b",)) == "cane_pass"
    bridge.ok("add_primitive", type="cube", name="Part")
    part = bpy.data.objects["Part"]
    part["wood_frame"] = json.dumps({"species": "ash", "cut": "riven", "finish": "oil", "path": [[0, 0, 0], [0, 0, 1]]})
    labels = describe(part, ["timber_ash_oil"])
    assert labels["species"] == "ash" and labels["cut"] == "riven" and labels["finish"] == "oil" and labels["kind"] == "wood"
    labels = describe(part, ["hardware_blued"])
    assert labels["kind"] == "fastener" and "species" not in labels


def test_semantic_classes_come_from_recipe_sources_then_the_vocabulary_and_gaps_are_listed(bridge):
    assert phrase("turned front leg measured from the floor to the seat ring") == "front_leg"
    assert phrase("back loop centre line measured above the seat") == "back_loop"
    semantics = Semantics()
    assert semantics.part("short_grass", "GroundCover_short_grass_e001", "GroundCover", None) == ("grass", "vocabulary")
    assert semantics.part("cane_pass", "b_cane_pass1", "b", None) == ("cane_seat", "vocabulary")
    assert semantics.part("widget", "x_widget", "x", None) == ("widget", None)
    assert semantics.report() == {"parts": ["widget"]}


if __name__ == "__main__":
    run(globals())
