import math

import numpy

from .glass_heat import cooled, viscosity

STATIONS = 48
GROWTH_SHARE = 0.01
MOST_STEPS = 5000


def gob_cylinder(volume, length):
    return math.sqrt(volume / (math.pi * length))


def drawn(glass, volume, start_length, length, temperature, seconds):
    lengths = numpy.full(STATIONS, start_length / STATIONS)
    volumes = numpy.full(STATIONS, volume / STATIONS)
    temperature = numpy.asarray(temperature, dtype=float).copy()
    steps = 0
    step_seconds = seconds / max(1.0, math.log(max(length / start_length, 1.0001)) / GROWTH_SHARE)
    while lengths.sum() < length and steps < MOST_STEPS:
        area = volumes / lengths
        rate = 1.0 / (3.0 * viscosity(glass, temperature) * area)
        growth = min(lengths.sum() * GROWTH_SHARE, length - lengths.sum())
        lengths = lengths + growth * lengths * rate / float(numpy.sum(lengths * rate))
        temperature = cooled(glass, temperature, numpy.sqrt(volumes / lengths / math.pi) * 2.0, step_seconds)
        steps += 1
    radius = numpy.sqrt(volumes / (math.pi * lengths))
    along = numpy.concatenate([[0.0], numpy.cumsum(lengths)])
    middle = (along[1:] + along[:-1]) / 2.0
    return {"along": middle.tolist(), "radius": radius.tolist(), "T": temperature.tolist()}


def drawing_heat(hot, cold, stations=STATIONS, hot_share=0.6):
    position = (numpy.arange(stations) + 0.5) / stations
    profile = numpy.clip(1.0 - numpy.abs(position - 0.5) / (hot_share / 2.0 + 1e-9), 0.0, 1.0)
    return cold + (hot - cold) * numpy.sin(profile * math.pi / 2.0) ** 2
