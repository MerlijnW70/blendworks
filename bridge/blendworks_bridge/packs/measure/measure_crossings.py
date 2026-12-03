import numpy

from .measure_walk import ONE_SIDED, median_filter, narrower_side

TREND_SHARE = 0.07
NOTCH = 0.12
LONGEST_CROSSING = 0.06
STEEPEST_WALL = 0.006
CROSSING_DEPTH = 0.25


def odd(count):
    return int(count) | 1


def notched(edge, window):
    trend = median_filter(edge, window)
    return edge < trend - NOTCH * numpy.maximum(trend, 1.0)


def runs(flags):
    edges = numpy.diff(numpy.concatenate([[0], flags.astype(int), [0]]))
    return list(zip(numpy.flatnonzero(edges == 1), numpy.flatnonzero(edges == -1)))


def steep_walls(radius, low, high, count):
    reach = max(2, int(round(STEEPEST_WALL * count)))
    before = radius[max(low - reach, 0)]
    after = radius[min(high - 1 + reach, count - 1)]
    floor = float(numpy.min(radius[low:high]))
    around = min(before, after)
    return around > 0 and (around - floor) / around > CROSSING_DEPTH and min(radius[min(low + reach, high - 1)], radius[max(high - 1 - reach, low)]) <= floor * 1.15


def crossings(left, right, both, count):
    mean = (left + right) / 2.0
    out = numpy.zeros(count, dtype=bool)
    for low, high in runs(both):
        if high - low <= LONGEST_CROSSING * count and steep_walls(mean, low, high, count):
            out[low:high] = True
    return out


def sided_radius(left, right):
    count = len(left)
    window = odd(max(15, TREND_SHARE * count))
    radius, one_sided, disagree = narrower_side(left, right)
    left_notch, right_notch = notched(left, window), notched(right, window)
    uneven = disagree > ONE_SIDED
    only_left, only_right = left_notch & ~right_notch & uneven, right_notch & ~left_notch & uneven
    radius = numpy.where(only_left, right, numpy.where(only_right, left, radius))
    crossed = crossings(left, right, left_notch & right_notch, count)
    radius = numpy.where(crossed, numpy.nan, radius)
    return radius, one_sided & ~only_left & ~only_right, only_left | only_right, crossed, disagree
