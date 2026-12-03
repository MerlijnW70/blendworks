import math

import numpy

from .wood_turnings import TURNINGS

UP = numpy.array([0.0, 0.0, 1.0])
SPACING = 0.01
EASE_REACH = 0.08
EASE_PASSES = 40
SPAN_POINTS = 6


def turning(name):
    return [[float(t), float(r)] for t, r in TURNINGS[name]["stations"]]


def below(stations, share):
    shown = [[float(t) * share, float(r)] for t, r in sorted(stations)]
    if share < 1.0:
        shown.append([1.0, shown[-1][1]])
    return shown


def ring_at(stations, low, high):
    points = sorted((float(t), float(r)) for t, r in stations)
    best, chosen = 0.0, (low + high) / 2.0
    for before, (t, r), after in zip(points, points[1:], points[2:]):
        if not low <= t <= high or r <= before[1] or r <= after[1]:
            continue
        sharpness = (r - max(before[1], after[1])) / max(after[0] - before[0], 1e-6)
        if sharpness > best:
            best, chosen = sharpness, t
    return chosen


def crossing(points, z, from_end):
    order = range(len(points) - 1, 0, -1) if from_end else range(len(points) - 1)
    for index in order:
        a, b = (points[index], points[index - 1]) if from_end else (points[index], points[index + 1])
        if (a[2] - z) * (b[2] - z) <= 0.0 and a[2] != b[2]:
            share = (z - a[2]) / (b[2] - a[2])
            return a + (b - a) * share, index
    raise ValueError(f"the form does not reach the height {z:.3f} m on both sides")


def plane_of(points):
    centre = points.mean(axis=0)
    _, _, axes = numpy.linalg.svd(points - centre)
    normal = axes[2]
    upward = UP - normal * float(UP @ normal)
    upward = upward / max(numpy.linalg.norm(upward), 1e-9)
    return centre, numpy.cross(upward, normal), upward, normal


def flat(measured):
    measured = numpy.asarray(measured, dtype=float)
    return measured[:, [0, 2]] if measured.shape[1] == 3 else measured


def rounded(points, per_span=SPAN_POINTS):
    padded = numpy.vstack([2 * points[0] - points[1], points, 2 * points[-1] - points[-2]])
    out = []
    for index in range(1, len(padded) - 2):
        p0, p1, p2, p3 = padded[index - 1:index + 3]
        for t in numpy.arange(per_span) / per_span:
            out.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
    out.append(points[-1])
    return numpy.array(out)


def similarity(source, target):
    a = complex(*(target[1] - target[0])) / complex(*(source[1] - source[0]))
    b = complex(*target[0]) - a * complex(*source[0])
    return lambda point: numpy.array([(a * complex(*point) + b).real, (a * complex(*point) + b).imag])


def fitted(default, measured, z):
    default = numpy.asarray(default, dtype=float)
    shape = rounded(flat(measured))
    start, first = crossing(default, z, False)
    end, last = crossing(default, z, True)
    centre, across, upward, normal = plane_of(default[first:last + 1])
    if float((end - start) @ across) < 0.0:
        across = -across
    if shape[-1][0] < shape[0][0]:
        shape = shape * [-1.0, 1.0]
    local = numpy.array([[float((p - centre) @ across), float((p - centre) @ upward)] for p in (start, end)])
    mapped = similarity(shape[[0, -1]], local)
    depth = [float((start - centre) @ normal), float((end - centre) @ normal)]
    shares = numpy.linspace(0.0, 1.0, len(shape))
    middle = [centre + across * x + upward * y + normal * (depth[0] + (depth[1] - depth[0]) * s) for (x, y), s in zip(map(mapped, shape), shares)]
    joined = numpy.array(list(default[:first + 1]) + middle + list(default[last:]) if first < last else middle)
    return [[float(v) for v in point] for point in eased(resampled(joined), (start, end))]


def resampled(points, step=SPACING):
    along = numpy.concatenate([[0.0], numpy.cumsum(numpy.linalg.norm(numpy.diff(points, axis=0), axis=1))])
    targets = numpy.linspace(0.0, along[-1], max(int(along[-1] / step) + 1, len(points) // 2, 3))
    return numpy.stack([numpy.interp(targets, along, points[:, axis]) for axis in range(3)], axis=1)


def eased(points, joins):
    near = numpy.zeros(len(points), dtype=bool)
    for join in joins:
        near |= numpy.linalg.norm(points - join, axis=1) < EASE_REACH
    near[0] = near[-1] = False
    inner = numpy.flatnonzero(near)
    for _ in range(EASE_PASSES):
        points[inner] += 0.5 * ((points[inner - 1] + points[inner + 1]) / 2.0 - points[inner])
    return points


def highest_at_x(points, x):
    points = numpy.asarray(points, dtype=float)
    best = None
    for a, b in zip(points, points[1:]):
        if (a[0] - x) * (b[0] - x) <= 0.0 and a[0] != b[0]:
            point = a + (b - a) * ((x - a[0]) / (b[0] - a[0]))
            if best is None or point[2] > best[2]:
                best = point
    if best is None:
        raise ValueError(f"the form does not pass x {x:.3f} m")
    return [float(v) for v in best]


def at_height(points, z, from_end):
    point, _ = crossing(numpy.asarray(points, dtype=float), z, bool(from_end))
    return [float(v) for v in point]


def meeting(form, other, z, base_z, gap):
    form = numpy.asarray(form, dtype=float).copy()
    for from_end in (False, True):
        mine = at_height(form, z, from_end)[0]
        theirs = at_height(other, z, from_end)[0]
        wanted = theirs - math.copysign(gap, theirs)
        factor = wanted / mine if abs(mine) > 1e-6 else 1.0
        side = form[:, 0] > 0.0 if mine > 0.0 else form[:, 0] <= 0.0
        weight = numpy.clip((form[:, 2] - base_z) / max(z - base_z, 1e-6), 0.0, 1.0)
        form[side, 0] *= 1.0 + (factor - 1.0) * weight[side]
    return [[float(v) for v in point] for point in form]
