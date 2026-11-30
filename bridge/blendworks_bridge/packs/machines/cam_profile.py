import math
from dataclasses import dataclass

import numpy

SAMPLES = 1440
RISE_SHARE = 0.28
TAPPET_MARGIN = 0.0015
LEAST_BASE_OVER_LIFT = 1.1


@dataclass(frozen=True)
class Lobe:
    lift: float
    half_duration: float
    base_radius: float
    table: numpy.ndarray

    def cam_lift(self, cam_degrees):
        offset = abs((cam_degrees + 180.0) % 360.0 - 180.0)
        return float(numpy.interp(offset, numpy.linspace(0.0, 180.0, SAMPLES // 2 + 1), self.table))

    def support(self):
        angles = numpy.linspace(0.0, 360.0, SAMPLES, endpoint=False)
        return angles, self.base_radius + numpy.array([self.cam_lift(angle) for angle in angles])

    def contour(self, samples=180):
        angles, support = self.support()
        radians = numpy.radians(angles)
        step = radians[1] - radians[0]
        slope = (numpy.roll(support, -1) - numpy.roll(support, 1)) / (2.0 * step)
        x = support * numpy.cos(radians) - slope * numpy.sin(radians)
        y = support * numpy.sin(radians) + slope * numpy.cos(radians)
        pick = numpy.linspace(0, SAMPLES, samples, endpoint=False).astype(int)
        return [(float(x[k]), float(y[k])) for k in pick]

    def curvature_radius(self):
        angles, support = self.support()
        step = math.radians(angles[1] - angles[0])
        second = (numpy.roll(support, -1) - 2.0 * support + numpy.roll(support, 1)) / step ** 2
        return float(numpy.min(support + second))

    def contact_offset(self):
        angles, support = self.support()
        step = math.radians(angles[1] - angles[0])
        slope = (numpy.roll(support, -1) - numpy.roll(support, 1)) / (2.0 * step)
        return float(numpy.max(numpy.abs(slope)))

    def tappet_diameter(self):
        return 2.0 * (self.contact_offset() + TAPPET_MARGIN)


def acceleration(share):
    if share < RISE_SHARE:
        return math.sin(math.pi * share / RISE_SHARE) / RISE_SHARE
    return -math.sin(0.5 * math.pi * (share - RISE_SHARE) / (1.0 - RISE_SHARE)) / (1.0 - RISE_SHARE)


def rise(steps=SAMPLES // 2):
    shares = numpy.linspace(0.0, 1.0, steps + 1)
    accel = numpy.array([acceleration(share) for share in shares])
    step = shares[1] - shares[0]
    velocity = numpy.concatenate([[0.0], numpy.cumsum((accel[1:] + accel[:-1]) / 2.0) * step])
    position = numpy.concatenate([[0.0], numpy.cumsum((velocity[1:] + velocity[:-1]) / 2.0) * step])
    return shares, position / position[-1]


def lift_table(lift, half_duration_degrees):
    shares, shape = rise()
    offsets = numpy.linspace(0.0, 180.0, SAMPLES // 2 + 1)
    from_peak = numpy.clip(offsets / half_duration_degrees, 0.0, 1.0)
    return lift * numpy.interp(1.0 - from_peak, shares, shape)


def make_lobe(lift, duration_crank_degrees, nose_radius):
    half = duration_crank_degrees / 4.0
    table = lift_table(lift, half)
    probe = Lobe(lift, half, 0.0, table)
    needed = nose_radius - probe.curvature_radius()
    base = max(needed, lift * LEAST_BASE_OVER_LIFT)
    return Lobe(lift, half, base, table)
