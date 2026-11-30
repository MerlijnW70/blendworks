"""Measurements of settled cloth: the drape coefficient and fold count of a circular sample (ISO 9073-9, BS 5058)."""

import math

import numpy

SPECIMEN_RADIUS = 0.15
DISC_RADIUS = 0.09
BINS = 360
HARMONICS = 16
PROMINENCE = 0.15


def shadow_profile(points, centre, bins=BINS):
    """The radius of the cloth's shadow seen from above in each of bins directions around the centre: the farthest
    vertex in each sector, empty sectors filled from their neighbours."""
    offset = points[:, :2] - numpy.asarray(centre[:2])
    angle = numpy.arctan2(offset[:, 1], offset[:, 0])
    reach = numpy.hypot(offset[:, 0], offset[:, 1])
    sector = numpy.minimum(((angle + math.pi) / (2.0 * math.pi) * bins).astype(numpy.int64), bins - 1)
    profile = numpy.zeros(bins)
    numpy.maximum.at(profile, sector, reach)
    filled = numpy.nonzero(profile > 0.0)[0]
    if len(filled) < bins:
        positions = numpy.arange(bins)
        profile = numpy.interp(positions, filled, profile[filled], period=bins)
    return profile


def shadow_area(profile):
    return float((0.5 * profile ** 2).sum() * 2.0 * math.pi / len(profile))


def drape_coefficient(points, centre, specimen=SPECIMEN_RADIUS, disc=DISC_RADIUS):
    """(shadow area - disc area) / (specimen area - disc area): 1 for a stiff flat sample, near 0 for a limp one."""
    area = shadow_area(shadow_profile(points, centre))
    return (area - math.pi * disc ** 2) / (math.pi * specimen ** 2 - math.pi * disc ** 2)


def fold_count(points, centre):
    """Nodes of the drape profile: peaks of the shadow radius after keeping its first harmonics, counting only peaks
    that rise a share PROMINENCE of the profile's range above the troughs beside them."""
    profile = shadow_profile(points, centre)
    spectrum = numpy.fft.rfft(profile)
    spectrum[HARMONICS + 1:] = 0.0
    smooth = numpy.fft.irfft(spectrum, len(profile))
    span = float(smooth.max() - smooth.min())
    if span <= 1e-6:
        return 0
    size = len(smooth)
    peaks = [k for k in range(size) if smooth[k] > smooth[k - 1] and smooth[k] >= smooth[(k + 1) % size]]
    return sum(1 for k in peaks if smooth[k] - max(trough(smooth, k, -1), trough(smooth, k, 1)) > PROMINENCE * span)


def trough(values, start, direction):
    """The lowest value reached walking from start in direction while the values keep falling."""
    size = len(values)
    index = start
    for _ in range(size):
        following = (index + direction) % size
        if values[following] > values[index]:
            break
        index = following
    return values[index]
