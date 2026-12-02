import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from harness import run

import numpy

from blendworks_bridge.packs.terrain import coast, dunes

CELL = 2.0


def test_the_beach_follows_deans_profile_seaward_of_its_berm(bridge):
    rows, columns = 20, 200
    heights = numpy.tile(-0.05 * (numpy.arange(columns) * CELL - 40.0), (rows, 1))
    surface, sand = coast.beach(heights, 0.0, 4000.0 * rows * CELL / 40.0, 0.3, 2.0, CELL, numpy.ones(heights.shape, dtype=bool))
    scale = coast.dean_scale(0.3)
    assert math.isclose(scale, 0.21 * 0.3 ** 0.48, rel_tol=1e-9)
    berm = coast.RUNUP_SHARE[0] * 2.0
    profile = surface[rows // 2]
    shore = int(numpy.argmax(profile < 0.0))
    assert (profile[:shore][sand[rows // 2, :shore] > 0.0] == berm).all()
    offshore = numpy.arange(columns - shore) * CELL + CELL
    beach = sand[rows // 2, shore:] > 0.0
    expected = -scale * offshore ** (2.0 / 3.0)
    found = profile[shore:]
    assert beach.sum() > 10
    assert numpy.max(numpy.abs(found[beach] - expected[beach])) <= scale * CELL ** (2.0 / 3.0), numpy.max(numpy.abs(found[beach] - expected[beach]))


def test_weak_joints_cut_back_faster_than_sound_rock(bridge):
    rows, columns = 40, 60
    heights = numpy.where(numpy.arange(rows)[:, None] * CELL >= 20.0, 15.0, -3.0) * numpy.ones((1, columns))
    strength = numpy.full(heights.shape, coast.COMPRESSIVE_STRENGTH["sandstone"])
    strength[:, 28:32] *= coast.JOINT_STRENGTH_SHARE
    cut, _ = coast.wave_cut(heights, strength, 0.0, 3.0, 90.0, 400.0, CELL, math.tan(math.radians(70.0)))
    land_rows = (cut > 0.0).argmax(axis=0)
    assert land_rows[28:32].min() > land_rows[:20].max(), (land_rows[28:32], land_rows[:20])
    sound = coast.COMPRESSIVE_STRENGTH["granite"] * 1e3
    untouched, _ = coast.wave_cut(heights, numpy.full(heights.shape, sound), 0.0, 3.0, 90.0, 400.0, CELL, math.tan(math.radians(70.0)))
    assert numpy.array_equal(untouched > 0.0, heights > 0.0), "below the rock's resistance waves cut nothing"


def test_a_dune_advances_at_its_crest_flux_over_its_height(bridge):
    rows, columns, cell = 8, 160, 1.0
    x = numpy.arange(columns) * cell
    sand = 0.1 * numpy.round(numpy.tile(numpy.maximum(0.0, 4.0 - numpy.abs(x - 40.0) * 0.25), (rows, 1)) / 0.1)
    ground = numpy.zeros(sand.shape)
    flux = dunes.sand_flux()
    years = 2.0 * cell * dunes.HOP_CELLS * 10.0 / max(flux / 4.0, 1e-9)
    moved = dunes.dune_field(ground, sand, cell, [dunes.Wind(0.0)], years, 5, slab=0.1, flux=flux)
    before = float((sand.sum(axis=0) * x).sum() / sand.sum())
    after = float((moved.sand.sum(axis=0) * x).sum() / moved.sand.sum())
    height = float(sand.max())
    expected = flux / height * moved.years
    assert math.isclose(moved.sand.sum(), sand.sum(), rel_tol=1e-9)
    assert abs((after - before) - expected) <= 0.35 * expected, (after - before, expected)



def test_the_dune_kernel_matches_its_python_reference_slab_for_slab(bridge):
    from blendworks_bridge.packs.terrain import terrain_kernels
    rng = numpy.random.default_rng(2)
    ground = numpy.zeros((24, 30))
    sand = rng.random(ground.shape) * 1.5
    law = {"hops": [5, 0, 0, 5], "shares": [0.7, 0.3], "slab": 0.1, "shadow_tangent": math.tan(math.radians(15.0)), "repose_tangent": math.tan(math.radians(33.0)),
           "settle_sand": 0.6, "settle_bare": 0.4, "held_cover": 0.5, "reach": 20, "most_hops": 50, "picks": 3000, "seed": 9}
    plants = numpy.zeros(ground.shape)
    native, moved = terrain_kernels.dune_field(ground, sand, plants, law, (1.0, 1.0), engine="kernels")
    python, python_moved = terrain_kernels.dune_field(ground, sand, plants, law, (1.0, 1.0), engine="python")
    assert moved == python_moved and moved > 100 and numpy.array_equal(native, python)
    assert math.isclose(native.sum(), sand.sum(), rel_tol=1e-9)


run(globals())
