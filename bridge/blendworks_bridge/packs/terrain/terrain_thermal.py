"""Python reference of thermal slides: slope-limited mass transfer with a critical angle per cell."""

import numpy

from .terrain_grid import INTERIOR, OPPOSITE


def check_settings(heights, tangent, rate, iterations):
    valid = numpy.isfinite(heights)
    if not (numpy.isfinite(rate) and 0.0 < rate <= 1.0):
        raise ValueError(f"the slide rate must be in (0, 1], got {rate}")
    if not 0 <= iterations <= 1_000_000:
        raise ValueError(f"iterations must be 0 to 1000000, got {iterations}")
    if not (numpy.isfinite(tangent[valid]) & (tangent[valid] >= 0.0)).all():
        raise ValueError("the critical tangent must be finite and at least 0 on every valid cell")


SWEEP = (0, 2, 4, 6, 1, 3, 7, 5)


def check_settle(grid, weight, margin, sweep):
    if weight is not None and not ((weight >= 0.0) & (weight <= 1.0)).all():
        raise ValueError("every weight must be in [0, 1]")
    if margin is not None and not (numpy.isfinite(margin) and margin >= 0.0):
        raise ValueError(f"the settling margin must be finite and at least 0, got {margin}")
    if sweep is not None and not (numpy.isfinite(sweep) and sweep > 0.0):
        raise ValueError(f"the diagonal step must be finite and above 0, got {sweep}")


def pair_weights(weight, safe):
    if weight is None:
        return [1.0] * 8
    return [numpy.minimum(weight, weight[safe[slot]]) for slot in range(8)]


def slide(grid, heights, tangent, rate, iterations):
    return settle(grid, heights, tangent, rate, iterations)[0]


def gathered(current, fraction, outgoing, incoming, usable, safe):
    sent = numpy.zeros(current.size)
    received = numpy.zeros(current.size)
    for slot in range(8):
        sent = numpy.where(usable[slot] & (outgoing[slot] > 0.0), sent + fraction * outgoing[slot], sent)
        received = numpy.where(usable[slot] & (incoming[slot] > 0.0), received + fraction[safe[slot]] * incoming[slot], received)
    return current - sent + received


def swept(current, fraction, outgoing, usable, safe):
    value = current
    for slot in SWEEP:
        back = OPPOSITE[slot]
        gone = numpy.where(usable[slot] & (outgoing[slot] > 0.0), fraction * outgoing[slot], 0.0)
        donated = outgoing[slot][safe[back]]
        taken = numpy.where(usable[back] & (donated > 0.0), fraction[safe[back]] * donated, 0.0)
        value = value - gone + taken
    return value


def settle(grid, heights, tangent, rate, iterations, weight=None, margin=None, sweep=None):
    """Slides as the core's settle runs them: each excess scaled by the smaller weight of its two cells, with a margin a
    stop after the first iteration whose largest excess is at most the margin, and with sweep (a diagonal step in metres)
    the sweep order of operations; returns the heights, the iterations run and whether the margin stopped them."""
    current = numpy.asarray(heights, dtype=numpy.float64).ravel().copy()
    tangent = numpy.asarray(tangent, dtype=numpy.float64).ravel()
    check_settings(current, tangent, rate, iterations)
    weight = None if weight is None else numpy.asarray(weight, dtype=numpy.float64).ravel()
    check_settle(grid, weight, margin, sweep)
    free = grid.status(current) == INTERIOR
    table = grid.neighbours()
    inside = table >= 0
    safe = numpy.maximum(table, 0)
    distances = grid.distances()
    if sweep is not None:
        for slot in (1, 3, 5, 7):
            distances[slot] = sweep
    pairs = pair_weights(weight, safe)
    order = SWEEP if sweep is not None else range(8)
    with numpy.errstate(invalid="ignore"):
        for done in range(1, iterations + 1):
            around = numpy.where(inside, current[safe], numpy.nan)
            usable = inside & numpy.isfinite(around) & numpy.isfinite(current)
            outgoing = [((current - around[slot]) - tangent * distances[slot]) * pairs[slot] for slot in range(8)]
            total = numpy.zeros(grid.count)
            largest = numpy.zeros(grid.count)
            for slot in order:
                positive = usable[slot] & (outgoing[slot] > 0.0)
                total = numpy.where(positive, total + outgoing[slot], total)
                largest = numpy.where(positive & (outgoing[slot] > largest), outgoing[slot], largest)
            moving = rate * 0.5 * largest / total if sweep is not None else rate * largest / (2.0 * total)
            fraction = numpy.where(free & (total > 0.0), moving, 0.0)
            if sweep is None:
                incoming = [((around[slot] - current) - tangent[safe[slot]] * distances[OPPOSITE[slot]]) * pairs[slot] for slot in range(8)]
                after = gathered(current, fraction, outgoing, incoming, usable, safe)
            else:
                after = swept(current, fraction, outgoing, usable, safe)
            current = numpy.where(free, after, current)
            if margin is not None and numpy.where(free, largest, 0.0).max(initial=0.0) <= margin:
                return current.reshape(grid.shape), done, True
    return current.reshape(grid.shape), iterations, False
