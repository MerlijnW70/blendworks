"""Self-collision of cloth: vertices of layers that meet are kept a radius apart, found through a spatial hash."""

import numpy

from .cloth_bending import scatter

HALF_NEIGHBOURS = numpy.array([(dx, dy, dz) for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)
                               if (dx, dy, dz) > (0, 0, 0)], dtype=numpy.int64)
SPAN = 1 << 20
STIFFNESS = 0.5


def cell_keys(cells):
    shifted = cells + SPAN // 2
    return (shifted[:, 0] * SPAN + shifted[:, 1]) * SPAN + shifted[:, 2]


def expand(starts, counts):
    """Concatenated ranges start..start+count of every row, and the row each element came from."""
    total = int(counts.sum())
    rows = numpy.repeat(numpy.arange(len(counts)), counts)
    offsets = numpy.arange(total) - numpy.repeat(numpy.cumsum(counts) - counts, counts)
    return numpy.repeat(starts, counts) + offsets, rows


class SelfContact:
    """Pairs of vertices closer than radius in space but farther than gap apart in the flat pattern (so neighbours
    along the cloth are never pushed) are moved apart to radius, each by half."""

    def __init__(self, rest, radius, gap):
        self.rest = rest
        self.radius = float(radius)
        self.gap = float(gap)
        self.pairs = 0

    def candidates(self, points):
        cells = numpy.floor(points / self.radius).astype(numpy.int64)
        keys = cell_keys(cells)
        order = numpy.argsort(keys, kind="stable")
        ordered = keys[order]
        firsts, seconds = [], []
        for offset in [numpy.zeros(3, dtype=numpy.int64), *HALF_NEIGHBOURS]:
            wanted = cell_keys(cells + offset)
            low = numpy.searchsorted(ordered, wanted, side="left")
            high = numpy.searchsorted(ordered, wanted, side="right")
            positions, rows = expand(low, high - low)
            others = order[positions]
            keep = others > rows if not offset.any() else numpy.ones(len(rows), dtype=bool)
            firsts.append(rows[keep])
            seconds.append(others[keep])
        return numpy.concatenate(firsts), numpy.concatenate(seconds)

    def resolve(self, points, inverse_mass):
        first, second = self.candidates(points)
        if not len(first):
            return
        apart = numpy.linalg.norm(self.rest[first] - self.rest[second], axis=1) > self.gap
        first, second = first[apart], second[apart]
        delta = points[second] - points[first]
        reach = numpy.linalg.norm(delta, axis=1)
        close = (reach < self.radius) & (reach > 1e-9)
        first, second, delta, reach = first[close], second[close], delta[close], reach[close]
        self.pairs = len(first)
        if not len(first):
            return
        wa, wb = inverse_mass[first], inverse_mass[second]
        total = numpy.maximum(wa + wb, 1e-30)
        push = (STIFFNESS * (self.radius - reach) / total)[:, None] * delta / reach[:, None]
        count = len(points)
        moves = scatter(numpy.concatenate([first, second]), numpy.concatenate([-push * wa[:, None], push * wb[:, None]]), count)
        shares = numpy.bincount(numpy.concatenate([first, second]), minlength=count)
        points += moves / numpy.maximum(shares, 1)[:, None]
