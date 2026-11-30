import ast
import hashlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

import numpy
from drainage import drainage

from blendworks_bridge.core import grid_steps
from blendworks_bridge.packs.liquids import liquid_grid
from blendworks_bridge.packs.terrain import terrain_flow, terrain_grid
from blendworks_bridge.core.grid_steps import CLOCKWISE, EIGHT, FOUR, ROW_MAJOR

BRIDGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OFFSET_TUPLE = re.compile(r"\(\(-?[01], -?[01]\)(, \(-?[01], -?[01]\)){3,}\)")
FILLED_DIGEST = "eee3ac9225ecd021fc54ce65fb567cd94eed9f3bffc9c4983d37d4799a59b555"
DESCENT = [(9, 11), (10, 11), (11, 10), (11, 9), (12, 9), (13, 10), (13, 11), (14, 12), (15, 12), (16, 12), (17, 13), (18, 14)]
DRAINAGE = {"channel_share": 0.2837528604118993, "confluences": 20, "sink_volume": 71.88184811197681}


def fill_case():
    rng = numpy.random.default_rng(5)
    heights = 4.0 * rng.random((19, 23))
    heights[rng.random(heights.shape) < 0.08] = numpy.nan
    outlets = rng.random(heights.shape) < 0.04
    return heights, outlets


def is_offsets(text):
    """A tuple of grid steps: at least four, one along a side, none standing still (tile indices and corners are not)."""
    steps = ast.literal_eval(text)
    return (0, 0) not in steps and any(0 in step for step in steps)


def test_offsets_cover_each_neighbour_once_in_their_stated_orders(bridge):
    assert set(FOUR) == {(1, 0), (-1, 0), (0, 1), (0, -1)}
    for offsets in (EIGHT, CLOCKWISE, ROW_MAJOR):
        assert sorted(offsets) == sorted((r, c) for r in (-1, 0, 1) for c in (-1, 0, 1) if r or c)
    assert CLOCKWISE[0] == (0, 1) and CLOCKWISE[2] == (1, 0)
    assert ROW_MAJOR == tuple(sorted(ROW_MAJOR))
    assert terrain_grid.NEIGHBOURS is CLOCKWISE


def test_border_and_neighbour_helpers_stay_inside_the_grid(bridge):
    shape = (3, 4)
    assert grid_steps.on_border(shape, 0, 2) and grid_steps.on_border(shape, 1, 3) and not grid_steps.on_border(shape, 1, 1)
    assert grid_steps.inside(shape, 2, 3) and not grid_steps.inside(shape, 3, 0) and not grid_steps.inside(shape, 0, -1)
    assert list(grid_steps.neighbours(shape, 0, 0, FOUR)) == [(1, 0), (0, 1)]
    assert len(list(grid_steps.neighbours(shape, 1, 1))) == 8
    grid = terrain_grid.TerrainGrid(3, 4)
    assert list(terrain_flow.neighbours_of(grid, 4)) == [5, 9, 8, 0, 1]
    values = numpy.arange(12.0).reshape(shape)
    first, second = grid_steps.shifted_pairs(shape, 1, -1)
    assert numpy.array_equal(values[second] - values[first], numpy.full((2, 3), 3.0))


def test_cell_to_world_mapping_puts_nodes_on_corners_and_centres_in_cells(bridge):
    assert numpy.array_equal(grid_steps.node_coordinates(2.0, 0.5, 3), [2.0, 2.5, 3.0])
    assert numpy.array_equal(grid_steps.centre_coordinates(2.0, 0.5, 3), [2.25, 2.75, 3.25])
    assert grid_steps.centre_of(2.0, 0.5, 2) == 3.25


def test_the_liquid_fill_and_its_callers_keep_their_outputs_on_a_fixed_seed(bridge):
    heights, outlets = fill_case()
    filled = liquid_grid.priority_filled(heights, 1e-5, outlets)
    assert hashlib.sha256(filled.tobytes()).hexdigest() == FILLED_DIGEST
    assert liquid_grid.spill_level(heights, (9, 11)) == 1.545141015923471
    assert liquid_grid.descend(liquid_grid.priority_filled(numpy.nan_to_num(heights), 1e-5, outlets), (9, 11), outlets) == DESCENT
    assert int(liquid_grid.flood(numpy.nan_to_num(heights) < 2.0, [(9, 11)]).sum()) == 92
    assert drainage(numpy.nan_to_num(heights), 4) == DRAINAGE


def test_no_bridge_module_spells_out_its_own_neighbour_offsets(bridge):
    found = []
    for folder, _, names in os.walk(BRIDGE):
        for name in names:
            path = os.path.join(folder, name)
            if not name.endswith(".py") or name in ("grid_steps.py", "test_grid_steps.py"):
                continue
            with open(path, encoding="utf8") as handle:
                found += [f"{name}:{index + 1}" for index, line in enumerate(handle) if any(is_offsets(match.group(0)) for match in OFFSET_TUPLE.finditer(line))]
    assert found == [], found


run(globals())
