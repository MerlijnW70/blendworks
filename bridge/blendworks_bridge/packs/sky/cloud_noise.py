"""Cloud noise terms: seed offsets, the wind frame and Blender noise rescaled by its measured distribution."""

import math

SEED_STEP = (7.31, 3.77, 11.13)
SEED_WRAP = 97.0
SMOOTH = {"detail": 1.0, "roughness": 0.5, "std": 0.0951}
RIPPLED = {"detail": 3.0, "roughness": 0.55, "std": 0.0759}
SMOOTH_UPPER = ((0.5, 0.0), (0.6, 0.249), (0.65, 0.408), (0.7, 0.557), (0.75, 0.686), (0.8, 0.847))


def seed_offset(seed):
    return tuple(((seed + 1) * step) % SEED_WRAP + 13.0 for step in SEED_STEP)


def wind_frame(layer):
    angle = math.radians(layer["wind_direction"])
    along = (math.sin(angle), math.cos(angle))
    return along, (along[1], -along[0])


def standard(graph, point, kind):
    """Noise of one measured kind at a point, in standard deviations from its mean of 0.5."""
    value = graph.noise(point, 1.0, kind["detail"], kind["roughness"])
    return graph.div(graph.sub(value, 0.5), kind["std"])


def quantile_of(probability):
    """The value of the standardised SMOOTH noise below which the share `probability` of points lies (0.5 to 0.8)."""
    for (low_p, low_z), (high_p, high_z) in zip(SMOOTH_UPPER, SMOOTH_UPPER[1:]):
        if low_p <= probability <= high_p:
            return low_z + (probability - low_p) / (high_p - low_p) * (high_z - low_z)
    raise ValueError(f"probability {probability} is outside the measured table")
