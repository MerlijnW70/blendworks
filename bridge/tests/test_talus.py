import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from harness import run

import numpy

from blendworks_bridge.packs.terrain import talus, terrain_kernels
from blendworks_bridge.packs.terrain.lithology_data import TALUS_REPOSE

SPACING = (2.0, 2.0)
REPOSE = 0.5 * (TALUS_REPOSE[0] + TALUS_REPOSE[1])


def cliff_bedrock(rows=60, columns=40, height=60.0, foot=24):
    bedrock = numpy.zeros((rows, columns))
    bedrock[foot:, :] = height
    for row in range(foot - 4, foot):
        bedrock[row, :] = height * (row - (foot - 5)) / 5.0
    return bedrock


def test_rockfall_conserves_rock_and_its_pore_space(bridge):
    bedrock = cliff_bedrock()
    fall = talus.rockfall(bedrock, numpy.ones(bedrock.shape, dtype=bool), SPACING, 1.0)
    porosity = 0.5 * (talus.TALUS_POROSITY[0] + talus.TALUS_POROSITY[1])
    assert fall.volume_released > 0.0
    assert math.isclose(fall.volume_deposited, fall.volume_released / (1.0 - porosity), rel_tol=1e-9)


def test_talus_stands_at_the_angle_of_repose(bridge):
    bedrock = cliff_bedrock()
    fall = talus.rockfall(bedrock, numpy.ones(bedrock.shape, dtype=bool), SPACING, 2.0)
    surface = fall.surface
    gradient, _, _, _ = talus.steepest_descent(surface, SPACING)
    apron = (fall.depth > 0.5) & (gradient > 0.3)
    assert apron.sum() > 20
    angles = numpy.degrees(numpy.arctan(gradient[apron]))
    assert angles.max() <= REPOSE + 0.5, angles.max()
    assert abs(float(numpy.median(angles)) - REPOSE) <= 2.0, numpy.median(angles)


def test_rivers_carry_away_the_debris_that_reaches_them(bridge):
    bedrock = cliff_bedrock()
    channel = numpy.zeros(bedrock.shape, dtype=bool)
    channel[:16, :] = True
    kept = talus.rockfall(bedrock, numpy.ones(bedrock.shape, dtype=bool), SPACING, 2.0, channel=channel)
    assert (kept.depth[channel] == 0.0).all()


def test_large_blocks_run_out_further_than_small_ones(bridge):
    bedrock = cliff_bedrock(rows=120, foot=90)
    fall = talus.rockfall(bedrock, numpy.ones(bedrock.shape, dtype=bool), SPACING, 1.0)
    codes = numpy.zeros(bedrock.shape, dtype=numpy.int64)
    blocks = talus.rockfall_blocks(fall.surface, fall.released, codes, SPACING, 3000, 3, 0.2, 4.0, 0.2)
    sizes = numpy.array([block.size for block in blocks])
    runs = numpy.array([block.run for block in blocks])
    large, small = runs[sizes >= numpy.percentile(sizes, 80)], runs[sizes <= numpy.percentile(sizes, 20)]
    assert float(numpy.median(large)) > float(numpy.median(small)), (numpy.median(large), numpy.median(small))
    assert numpy.corrcoef(sizes, runs)[0, 1] > 0.2


def test_the_avalanche_kernel_matches_its_python_reference(bridge):
    bedrock = cliff_bedrock(rows=30, columns=20, foot=15)
    debris = numpy.zeros(bedrock.shape)
    debris[12, 5:15] = 30.0
    kept = numpy.ones(bedrock.shape)
    tangent = math.tan(math.radians(REPOSE))
    native, native_steps = terrain_kernels.avalanche(bedrock, debris, kept, tangent, 0.5, 1e-3, 20000, SPACING, 0, engine="kernels")
    python, python_steps = terrain_kernels.avalanche(bedrock, debris, kept, tangent, 0.5, 1e-3, 20000, SPACING, 0, engine="python")
    assert native_steps == python_steps and numpy.array_equal(native, python)


run(globals())
