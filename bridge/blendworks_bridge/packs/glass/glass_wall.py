import math

import numpy

from . import glass_elementary as elementary

WALL_KEYS = ("u", "r", "z", "t", "T", "twist")
POLE_BLEND = 0.15
CLOSED_BORE = ("the bore has closed: the inner surface meets the axis at the open end, so no opening is left; keep the neck or rim "
               "wider than twice its wall thickness (a larger diameter or rim_diameter, a narrower or gentler squeeze, or blow the piece wider first)")


class ClosedBore(ValueError):
    pass


def arrays(wall):
    return {key: numpy.asarray(wall[key], dtype=float) for key in WALL_KEYS}


def stored(values):
    return {key: [round(float(item), 9) for item in values[key]] for key in WALL_KEYS}


def padded(r, z):
    pole = r[0] <= 1e-9
    first = numpy.array([-r[1], z[1]]) if pole else numpy.array([2.0 * r[0] - r[1], 2.0 * z[0] - z[1]])
    last = numpy.array([2.0 * r[-1] - r[-2], 2.0 * z[-1] - z[-2]])
    return numpy.concatenate([[first[0]], r, [last[0]]]), numpy.concatenate([[first[1]], z, [last[1]]])


def tangents(r, z):
    pr, pz = padded(r, z)
    dr = (pr[2:] - pr[:-2]) / 2.0
    dz = (pz[2:] - pz[:-2]) / 2.0
    length = numpy.maximum(numpy.hypot(dr, dz), 1e-12)
    return dr / length, dz / length


def normals(r, z):
    tr, tz = tangents(r, z)
    return tz, -tr


def segment_lengths(r, z):
    return numpy.hypot(numpy.diff(r), numpy.diff(z))


def segment_volumes(r, z, t):
    mean_r = (r[1:] + r[:-1]) / 2.0
    mean_t = (t[1:] + t[:-1]) / 2.0
    return 2.0 * math.pi * numpy.maximum(mean_r, 1e-9) * segment_lengths(r, z) * mean_t


def thickness_from_volumes(r, z, volumes):
    mean_r = numpy.maximum((r[1:] + r[:-1]) / 2.0, 1e-9)
    segment_t = volumes / (2.0 * math.pi * mean_r * numpy.maximum(segment_lengths(r, z), 1e-12))
    t = numpy.empty(len(r))
    t[-1] = segment_t[-1]
    t[1:-1] = (segment_t[1:] + segment_t[:-1]) / 2.0
    t[0] = t[1]
    return t


def glass_volume(values):
    return float(segment_volumes(values["r"], values["z"], values["t"]).sum())


def surfaces(values):
    nr, nz = normals(values["r"], values["z"])
    half = values["t"] / 2.0
    outer = numpy.stack([values["r"] + nr * half, values["z"] + nz * half], axis=1)
    inner = numpy.stack([values["r"] - nr * half, values["z"] - nz * half], axis=1)
    outer[0, 0] = inner[0, 0] = 0.0
    return outer, cavity_from_axis(inner)


def cavity_from_axis(inner):
    crossed = numpy.nonzero(inner[:, 0] <= 0.0)[0]
    last = int(crossed.max()) if len(crossed) else 0
    if last == 0:
        return inner
    if last >= len(inner) - 1:
        raise ClosedBore(CLOSED_BORE)
    a, b = inner[last], inner[last + 1]
    share = -a[0] / max(b[0] - a[0], 1e-12)
    bottom = numpy.array([0.0, a[1] + (b[1] - a[1]) * share])
    return numpy.vstack([bottom[None, :], inner[last + 1:]])


LOOP_WINDOW = 60


def crossing(a, b, c, d):
    ab, cd = b - a, d - c
    cross = ab[0] * cd[1] - ab[1] * cd[0]
    if abs(cross) < 1e-18:
        return None
    offset = c - a
    s = (offset[0] * cd[1] - offset[1] * cd[0]) / cross
    t = (offset[0] * ab[1] - offset[1] * ab[0]) / cross
    if 0.0 < s < 1.0 and 0.0 < t < 1.0:
        return s
    return None


def unlooped(points, u):
    kept, kept_u = [points[0]], [u[0]]
    index = 0
    count = len(points)
    while index < count - 1:
        a, b = points[index], points[index + 1]
        jump = None
        for other in range(min(count - 2, index + LOOP_WINDOW), index + 1, -1):
            share = crossing(a, b, points[other], points[other + 1])
            if share is not None:
                jump = (other, share)
                break
        if jump is None:
            kept.append(b)
            kept_u.append(u[index + 1])
            index += 1
            continue
        other, share = jump
        kept.append(a + (b - a) * share)
        kept_u.append(u[index] + (u[index + 1] - u[index]) * share)
        kept.append(points[other + 1])
        kept_u.append(u[other + 1])
        index = other + 1
    return numpy.array(kept), numpy.array(kept_u)


def depth_surface(values, depth):
    nr, nz = normals(values["r"], values["z"])
    half = values["t"] / 2.0 * depth
    points = numpy.stack([values["r"] + nr * half, values["z"] + nz * half], axis=1)
    points[0, 0] = 0.0
    kept = cavity_from_axis(points)
    dropped = len(points) - len(kept)
    u = numpy.concatenate([[values["u"][dropped]], values["u"][dropped + 1:]]) if dropped else values["u"]
    return unlooped(kept, u)


def cavity_volume(values):
    _, inner = surfaces(values)
    r, z = inner[:, 0], inner[:, 1]
    return float(abs(numpy.sum(math.pi * (r[1:] ** 2 + r[1:] * r[:-1] + r[:-1] ** 2) * numpy.diff(z) / 3.0)))


def curvatures(r, z):
    pr, pz = padded(r, z)
    steps = numpy.hypot(numpy.diff(pr), numpy.diff(pz))
    heading = numpy.unwrap(elementary.arctan2(numpy.diff(pz), numpy.diff(pr)))
    meridional = numpy.diff(heading) / numpy.maximum((steps[1:] + steps[:-1]) / 2.0, 1e-12)
    nr, _ = normals(r, z)
    near_axis = numpy.clip(r / (POLE_BLEND * max(float(r.max()), 1e-9)), 0.0, 1.0)
    hoop = near_axis * nr / numpy.maximum(r, 1e-9) + (1.0 - near_axis) * meridional
    return meridional, hoop


def sampled(values, u):
    u = numpy.clip(numpy.asarray(u, dtype=float), values["u"][0], values["u"][-1])
    return {key: numpy.interp(u, values["u"], values[key]) for key in WALL_KEYS}


def frames_at(values, u):
    point = sampled(values, u)
    nr_all, nz_all = normals(values["r"], values["z"])
    nr = numpy.interp(point["u"], values["u"], nr_all)
    nz = numpy.interp(point["u"], values["u"], nz_all)
    length = numpy.maximum(numpy.hypot(nr, nz), 1e-12)
    return point, nr / length, nz / length


def parison(radius_outer, radius_inner, pipe_radius, centre_z, stations, temperature):
    middle = (radius_outer + radius_inner) / 2.0
    top = math.pi - math.asin(min(pipe_radius / middle, 0.95))
    angle = numpy.linspace(0.0, top, stations)
    return {
        "u": angle / top,
        "r": middle * numpy.sin(angle),
        "z": centre_z - middle * numpy.cos(angle),
        "t": numpy.full(stations, radius_outer - radius_inner),
        "T": numpy.full(stations, float(temperature)),
        "twist": numpy.zeros(stations),
    }


LONGEST_SEGMENT = 0.002
MOST_STATIONS = 480
REFINE_SOURCE = "numerics: a blown wall stretches its stations apart; segments longer than 2 mm are split at Catmull-Rom midpoints, so the meridian stays smooth for the solver and the mesh"


def catmull_midpoints(points):
    padded = numpy.vstack([2.0 * points[0] - points[1], points, 2.0 * points[-1] - points[-2]])
    p0, p1, p2, p3 = padded[:-3], padded[1:-2], padded[2:-1], padded[3:]
    return (-p0 + 9.0 * p1 + 9.0 * p2 - p3) / 16.0


def refined(values, longest=LONGEST_SEGMENT):
    for _ in range(8):
        lengths = segment_lengths(values["r"], values["z"])
        split = lengths > longest
        if not split.any() or len(values["r"]) + int(split.sum()) > MOST_STATIONS:
            return values
        middle = catmull_midpoints(numpy.stack([values["r"], values["z"]], axis=1))
        out = {key: [] for key in WALL_KEYS}
        for index in range(len(values["r"])):
            for key in WALL_KEYS:
                out[key].append(values[key][index])
            if index < len(split) and split[index]:
                for key in WALL_KEYS:
                    out[key].append((values[key][index] + values[key][index + 1]) / 2.0)
                out["r"][-1], out["z"][-1] = max(float(middle[index, 0]), 0.0), float(middle[index, 1])
        values = {key: numpy.asarray(item, dtype=float) for key, item in out.items()}
    return values
