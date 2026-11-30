"""The Wentworth grain classes and the grain field: (8 - phi) / 16 on the phi scale of grain size."""

import numpy

FINEST_GRAIN = 0.004
COARSEST_GRAIN = 256.0
SEDIMENT_CLASSES = {"mud": (FINEST_GRAIN, 0.0625), "sand": (0.0625, 2.0), "gravel": (2.0, 64.0), "cobble": (64.0, COARSEST_GRAIN)}


def grain_field(millimetres):
    phi = -numpy.log2(numpy.asarray(millimetres, dtype=float))
    return numpy.clip((8.0 - phi) / 16.0, 0.0, 1.0)


def grain_of_field(values):
    return 2.0 ** (numpy.asarray(values, dtype=float) * 16.0 - 8.0)
