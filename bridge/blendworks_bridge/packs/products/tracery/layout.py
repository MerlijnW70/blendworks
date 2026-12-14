import math

import numpy

from .curves import CHORD_ERROR
from .sources import LAND, SHORT_GRAIN

ACROSS = math.sqrt(0.5)


def segments(polygon):
    return polygon, numpy.roll(polygon, -1, axis=0)


def nearest_on(points, polygon):
    starts, ends = segments(polygon)
    span = ends - starts
    lengths = numpy.maximum(numpy.einsum("mk,mk->m", span, span), 1e-24)
    share = numpy.clip(numpy.einsum("nmk,mk->nm", points[:, None, :] - starts[None, :, :], span) / lengths[None, :], 0.0, 1.0)
    feet = starts[None, :, :] + share[:, :, None] * span[None, :, :]
    distance = numpy.linalg.norm(points[:, None, :] - feet, axis=2)
    choice = numpy.argmin(distance, axis=1)
    rows = numpy.arange(len(points))
    return distance[rows, choice], feet[rows, choice]


def gap(first, second):
    one, feet_one = nearest_on(first, second)
    two, feet_two = nearest_on(second, first)
    if one.min() <= two.min():
        k = int(numpy.argmin(one))
        return float(one[k]), first[k], feet_one[k]
    k = int(numpy.argmin(two))
    return float(two[k]), feet_two[k], second[k]


def contains(polygon, points):
    starts, ends = segments(polygon)
    x, y = points[:, 0][:, None], points[:, 1][:, None]
    spans = (starts[None, :, 1] > y) != (ends[None, :, 1] > y)
    rise = numpy.where(numpy.abs(ends[:, 1] - starts[:, 1]) < 1e-30, 1e-30, ends[:, 1] - starts[:, 1])
    meet = starts[None, :, 0] + (y - starts[None, :, 1]) * (ends[:, 0] - starts[:, 0])[None, :] / rise[None, :]
    return numpy.count_nonzero(spans & (x < meet), axis=1) % 2 == 1


def orientation(a, b, c):
    return (b[..., 0] - a[..., 0]) * (c[..., 1] - a[..., 1]) - (b[..., 1] - a[..., 1]) * (c[..., 0] - a[..., 0])


def crossing_pairs(first, second):
    a, b = segments(first)
    c, d = segments(second)
    a, b, c, d = a[:, None, :], b[:, None, :], c[None, :, :], d[None, :, :]
    return (orientation(a, b, c) * orientation(a, b, d) < 0.0) & (orientation(c, d, a) * orientation(c, d, b) < 0.0)


def crosses_itself(polygon):
    hits = crossing_pairs(polygon, polygon)
    count = len(polygon)
    rows, columns = numpy.nonzero(hits)
    return any(abs(int(r) - int(c)) not in (0, 1, count - 1) for r, c in zip(rows, columns))


def overlapping(first, second):
    return bool(crossing_pairs(first, second).any() or contains(second, first[:1]).any() or contains(first, second[:1]).any())


def box_gap(first, second):
    low = numpy.maximum(first.min(axis=0) - second.max(axis=0), second.min(axis=0) - first.max(axis=0))
    return float(numpy.linalg.norm(numpy.maximum(low, 0.0)))


def bar_entry(width, names, near, far, thickness, bar):
    direction = far - near
    length = float(numpy.linalg.norm(direction))
    along = abs(float(direction[0])) / length if length > 0.0 else 0.0
    return {"width": width, "bar": bar, "between": names, "at": [float(value) for value in (near + far) / 2.0], "across_grain": along > ACROSS,
            "short_grain": along > ACROSS and width < SHORT_GRAIN["value"] * thickness}


def board_bars(lights, outer, holes, thickness):
    bars = []
    for light in lights:
        polygon = light["polygon"]
        if not contains(outer, polygon).all() or crossing_pairs(polygon, outer).any():
            raise ValueError(f"{light['name']} crosses the board's outline")
        width, near, far = gap(polygon, outer)
        bars.append(bar_entry(width, [light["name"], "the board's edge"], near, far, thickness, light["bar"]))
        for hole in holes:
            if overlapping(polygon, hole["polygon"]):
                raise ValueError(f"{light['name']} overlaps {hole['name']}")
            if box_gap(polygon, hole["polygon"]) < SHORT_GRAIN["value"] * thickness:
                width, near, far = gap(polygon, hole["polygon"])
                bars.append(bar_entry(width, [light["name"], hole["name"]], near, far, thickness, light["bar"]))
    return bars


def light_bars(lights, thickness, reach):
    bars = []
    for i, first in enumerate(lights):
        for second in lights[i + 1:]:
            if box_gap(first["polygon"], second["polygon"]) > reach:
                continue
            if overlapping(first["polygon"], second["polygon"]):
                raise ValueError(f"{first['name']} and {second['name']} overlap")
            width, near, far = gap(first["polygon"], second["polygon"])
            bars.append(bar_entry(width, [first["name"], second["name"]], near, far, thickness, max(first["bar"], second["bar"])))
    return bars


def checked(lights, outer, holes, thickness, edge, size):
    for light in lights:
        if light["outline"] and crosses_itself(light["polygon"]):
            raise ValueError(f"{light['name']} crosses itself")
    reach = max([SHORT_GRAIN["value"] * thickness] + [light["bar"] for light in lights])
    bars = board_bars(lights, outer, holes, thickness) + light_bars(lights, thickness, reach)
    tolerance = 2.0 * CHORD_ERROR
    for entry in sorted(bars, key=lambda item: item["width"]):
        if entry["width"] < entry["bar"] - tolerance:
            raise ValueError(f"{entry['between'][0]} and {entry['between'][1]} leave {entry['width'] * 1000:.1f} mm of wood, less than the {entry['bar'] * 1000:.1f} mm bar")
        sides = 2 if entry["between"][1] in {light["name"] for light in lights} else 1
        least = sides * size + LAND["value"] if edge != "square" else 0.0
        if entry["width"] < least - tolerance:
            raise ValueError(f"{entry['between'][0]} and {entry['between'][1]} leave {entry['width'] * 1000:.1f} mm of wood, too little for a {size * 1000:.1f} mm {edge} edge on "
                             f"{sides} side(s) and {LAND['value'] * 1000:.0f} mm of face")
    narrowest = min(bars, key=lambda item: item["width"])
    return narrowest, [entry for entry in bars if entry["short_grain"]]
