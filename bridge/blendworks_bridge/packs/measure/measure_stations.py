import numpy

SHOULDER = 0.002


def deviation_stations(t, radius, count, fixed=()):
    chosen = sorted({0, len(t) - 1} | {int(index) for index in fixed})
    while len(chosen) < count:
        best, pick = -1.0, None
        for low, high in zip(chosen[:-1], chosen[1:]):
            if high - low < 2:
                continue
            inner = numpy.arange(low + 1, high)
            line = numpy.interp(t[inner], [t[low], t[high]], [radius[low], radius[high]])
            gaps = numpy.abs(radius[inner] - line)
            j = int(numpy.argmax(gaps))
            if gaps[j] > best:
                best, pick = float(gaps[j]), int(inner[j])
        if pick is None:
            break
        chosen = sorted(chosen + [pick])
    return numpy.array(chosen)


def boundary_rows(t, spans):
    rows = []
    for low, high, kind in spans:
        if kind == "round":
            continue
        for edge in (low, high):
            if 0.0 < edge < 1.0:
                index = int(numpy.searchsorted(t, edge))
                rows += [max(index - 1, 0), min(index, len(t) - 1)]
    return rows


def largest_error(t, radius, chosen):
    line = numpy.interp(t, t[chosen], radius[chosen])
    return float(numpy.max(numpy.abs(line - radius)))


def turned_output(t, radius_m, spans, count):
    fixed = boundary_rows(t, spans)
    chosen = deviation_stations(t, radius_m, max(count, len(fixed) + 2), fixed)
    largest = float(radius_m.max())
    stations = [[round(float(t[i]), 4), round(float(radius_m[i] / largest), 4)] for i in chosen]
    squares = [[round(low, 4), round(high, 4)] for low, high, kind in spans if kind == "square"]
    octagons = [[round(low, 4), round(high, 4)] for low, high, kind in spans if kind == "octagonal"]
    return stations, squares, octagons, largest_error(t, radius_m, chosen)


def lathe_profile(stations, length, diameter):
    radius = diameter / 2.0
    points = [[0.0, 0.0]] + [[round(share * radius, 5), round(t * length, 5)] for t, share in stations] + [[0.0, round(length, 5)]]
    return points
