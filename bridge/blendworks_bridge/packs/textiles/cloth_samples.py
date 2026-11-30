"""The drape tester as a simulation: a 300 mm disc of fabric clamped on a 180 mm support disc, settled and measured."""

import numpy

from . import fabric_data
from .cloth_contact import Pedestal
from .cloth_measure import DISC_RADIUS, SPECIMEN_RADIUS, drape_coefficient, fold_count
from .cloth_mesh import disc
from .cloth_solver import Cloth, Settings, simulate

SAMPLE_SPACING = 0.0075


def drape_sample(fabric, seed=0, spacing=SAMPLE_SPACING, overrides=None, time_limit=120.0, seconds=8.0):
    """Settle a circular specimen of fabric on the tester; returns the run, the cloth and the measurements."""
    mechanics = fabric_data.mechanics(fabric, overrides)
    pattern = disc(SPECIMEN_RADIUS, spacing)
    points = numpy.column_stack([pattern.rest, numpy.zeros(pattern.count)])
    reach = numpy.hypot(pattern.rest[:, 0], pattern.rest[:, 1])
    pins = {int(index): points[index].copy() for index in numpy.nonzero(reach <= DISC_RADIUS)[0]}
    cloth = Cloth(pattern, mechanics, points, pins=pins, colliders=[Pedestal((0.0, 0.0, 0.0), DISC_RADIUS)])
    settings = Settings(seed=seed, seconds=seconds, time_limit=time_limit, jitter=0.02 * spacing)
    run = simulate(cloth, settings)
    measured = {"drape_coefficient": drape_coefficient(run.points, (0.0, 0.0)), "folds": fold_count(run.points, (0.0, 0.0))}
    return run, cloth, measured
