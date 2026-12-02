import numpy

SEARCH_STEPS = 48
FLOOR_ROUNDS = 4


def side_area(points):
    points = numpy.asarray(points, dtype=float).reshape(-1, 3)
    if len(points) == 0:
        return 0.0
    spans = numpy.ptp(points, axis=0)
    return float(max(spans[0], spans[1]) * spans[2])


def seen_area(population, elements):
    low, high = population["scale_range"]
    mean_square = (low * low + low * high + high * high) / 3.0
    return float(numpy.mean(numpy.maximum(elements.footprint, elements.side_area))) * mean_square


def screen_weight(population, elements):
    seen = seen_area(population, elements)
    return population["density"] * seen * seen


def allocate(caps, weights, total):
    caps = numpy.asarray(caps, dtype=float)
    weights = numpy.maximum(numpy.asarray(weights, dtype=float), 0.0)
    if caps.sum() <= total:
        return caps
    shares = numpy.zeros(len(caps))
    open_ = (weights > 0.0) & (caps > 0.0)
    while open_.any():
        remaining = total - shares[~open_].sum()
        fair = remaining * weights / weights[open_].sum()
        filled = open_ & (caps <= fair)
        if not filled.any():
            shares[open_] = fair[open_]
            break
        shares[filled] = caps[filled]
        open_ &= ~filled
    return shares


def solve_factor(count, target, high):
    if count(high) <= target:
        return high
    low = 0.0
    for _ in range(SEARCH_STEPS):
        middle = 0.5 * (low + high)
        if count(middle) <= target:
            low = middle
        else:
            high = middle
    return low


def factors_for(counts, weights, total, high, sward=None):
    caps = [count(high_one) for count, high_one in zip(counts, high)]
    shares = allocate(caps, caps if weights is None else weights, total)
    factors = [solve_factor(count, share, high_one) for count, share, high_one in zip(counts, shares, high)]
    if sward is None:
        return factors, shares
    return within_the_sward(counts, total, high, factors, *sward), shares


def within_the_sward(counts, total, high, factors, lead, small):
    held = [index for index in range(len(counts)) if index == lead or index in small]

    def cost(floor):
        return sum(counts[index](min(floor, high[index])) if index in held else counts[index](factors[index]) for index in range(len(counts)))

    floor = solve_factor(cost, total, high[lead])
    return [min(floor, high[index]) if index in held else factor for index, factor in enumerate(factors)]
