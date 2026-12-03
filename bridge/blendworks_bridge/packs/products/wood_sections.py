import math
import random

import numpy
from mathutils import Vector

from ...core.meshdata import MeshData

from .prop_shapes import closed_tube, eased_rings, fillet
from .wood_grain import transported_frames
from .wood_dress import carved_slab
from .wood_log import clamp_to_log, riven_rings, slab_rings
from .wood_seat import carved_board, sawn_board
from .wood_turnings import faceted, turned_between

SECTION_STEP = 0.016
ROUND_FACETS = 12
DRAWKNIFE_FLAT = 0.03
STATION_ERROR = 0.04
PATH_ERROR = 0.0015
LATHE_POINTS = 32
HEWN_DEPTH = 0.06
SCULPT_ROUND = 2.0
SCULPT_SQUARE = 7.0
HEWN_SHARE = 0.5
ROUGH_STATIONS = 1.5


def resampled(path, step=SECTION_STEP):
    points = [numpy.asarray(point, dtype=float) for point in path]
    lengths = [float(numpy.linalg.norm(b - a)) for a, b in zip(points, points[1:])]
    total = sum(lengths)
    count = max(2, int(math.ceil(total / step)) + 1)
    targets = numpy.linspace(0.0, total, count)
    out, segment, start = [], 0, 0.0
    for target in targets:
        while segment < len(lengths) - 1 and target > start + lengths[segment]:
            start += lengths[segment]
            segment += 1
        t = 0.0 if lengths[segment] == 0.0 else min(max((target - start) / lengths[segment], 0.0), 1.0)
        out.append(points[segment] + (points[segment + 1] - points[segment]) * t)
    return out, total


def station_scale(stations, t):
    ts = [s[0] for s in stations]
    return [float(numpy.interp(t, ts, [s[k] for s in stations])) for k in (1, 2)]


def hewn_section(width, thickness, facets, seed, rough, t):
    rng = random.Random(f"hewn:{seed}")
    half = math.pi / facets
    starts = sorted(rng.uniform(-0.35, 0.35) * half * 2.0 + k * 2.0 * half for k in range(facets))
    waves = [(rng.uniform(-1.0, 1.0), rng.uniform(0.3, 1.0), rng.uniform(0.6, 2.2), rng.uniform(0.0, math.tau)) for _ in range(facets)]
    depths = [1.0 + HEWN_DEPTH * rough * (a + b * math.sin(math.tau * f * t + phase)) / 2.0 for a, b, f, phase in waves]
    points = []
    for index in range(ROUND_FACETS * 2):
        angle = math.tau * index / (ROUND_FACETS * 2)
        radius = math.inf
        for start, depth in zip(starts, depths):
            middle = start + half
            facing = math.cos(angle - middle)
            if facing > 1e-6:
                radius = min(radius, depth * math.cos(half) / facing)
        radius = 1.0 + (min(radius, 1.2) - 1.0) * (HEWN_SHARE + (1.0 - HEWN_SHARE) * rough)
        points.append((width / 2.0 * radius * math.cos(angle), thickness / 2.0 * radius * math.sin(angle)))
    return points


def round_section(width, thickness, facets, rng, rough=0.0, seed=0, t=0.0):
    if rough > 0.0:
        return hewn_section(width, thickness, facets, seed, rough, t)
    flat = DRAWKNIFE_FLAT
    depths = [1.0 + rng.uniform(-flat, flat) * 0.5 for _ in range(facets)]
    half = math.pi / facets
    points = []
    for index in range(ROUND_FACETS * 2):
        angle = math.tau * index / (ROUND_FACETS * 2)
        facet = int(angle / (2.0 * half)) % facets
        offset = angle - (facet * 2.0 + 1.0) * half
        chord = math.cos(half) / math.cos(offset)
        radius = depths[facet] * (1.0 - flat + flat * chord / max(chord, 1.0)) * (0.6 + 0.4 * chord)
        points.append((width / 2.0 * radius * math.cos(angle), thickness / 2.0 * radius * math.sin(angle)))
    return points


def rect_section(width, thickness, edge):
    corners = [(width / 2.0, thickness / 2.0), (-width / 2.0, thickness / 2.0), (-width / 2.0, -thickness / 2.0), (width / 2.0, -thickness / 2.0)]
    return fillet(corners, min(edge, width * 0.3, thickness * 0.3))


def sculpted_section(width, thickness, squareness):
    exponent = SCULPT_ROUND + (SCULPT_SQUARE - SCULPT_ROUND) * squareness
    points = []
    for index in range(LATHE_POINTS):
        angle = math.tau * index / LATHE_POINTS
        c, s = math.cos(angle), math.sin(angle)
        points.append((width / 2.0 * math.copysign(abs(c) ** (2.0 / exponent), c), thickness / 2.0 * math.copysign(abs(s) ** (2.0 / exponent), s)))
    return points


def profile_at(section, width, thickness, rng, t=0.0):
    if section.get("shape") == "sculpted":
        table = section.get("squareness") or [(0.0, 0.0), (1.0, 0.0)]
        return sculpted_section(width, thickness, float(numpy.interp(t, [p[0] for p in table], [p[1] for p in table])))
    if section.get("shape") == "lathe":
        return [(width / 2.0 * math.cos(math.tau * k / LATHE_POINTS), thickness / 2.0 * math.sin(math.tau * k / LATHE_POINTS)) for k in range(LATHE_POINTS)]
    if section.get("shape", "rect") == "round":
        return round_section(width, thickness, section.get("facets", 8), rng, section.get("rough", 0.0), section.get("seed", 0), t)
    return rect_section(width, thickness, section.get("edge", 0.0015))


def swept_rings(frame, section):
    path, total = resampled(frame["path"])
    frames = transported_frames(path, frame["up"])
    frames.append(frames[-1])
    rng = random.Random(f"section:{section.get('seed', 0)}")
    stations = section.get("stations") or [(0.0, 1.0, 1.0), (1.0, 1.0, 1.0)]
    error = 0.0 if section.get("shape") in ("lathe", "sculpted") else STATION_ERROR * (1.0 + ROUGH_STATIONS * section.get("rough", 0.0))
    jitter = [(t, 1.0 + rng.uniform(-error, error), 1.0 + rng.uniform(-error, error)) for t, _, _ in stations]
    if frame.get("closed"):
        jitter[-1] = (jitter[-1][0],) + jitter[0][1:]
    wander = section.get("wander", 0.0)
    phase = [rng.uniform(0.0, math.tau) for _ in range(2)]
    rings, travelled = [], 0.0
    for index, point in enumerate(path):
        if index:
            travelled += float(numpy.linalg.norm(point - path[index - 1]))
        t = travelled / total if total > 0 else 0.0
        sw, st = station_scale(stations, t)
        jw, jt = station_scale(jitter, t)
        width, thickness = section["width"] * sw * jw, section["thickness"] * st * jt
        tangent, side, normal = frames[index]
        bend = wander * math.sin(math.pi * t) * PATH_ERROR
        centre = point + side * bend * math.sin(phase[0]) + normal * bend * math.cos(phase[1])
        local = random.Random(f"ring:{section.get('seed', 0)}:{index // 6}")
        profile = profile_at(section, width, thickness, local, t)
        rings.append([Vector(centre + side * u + normal * v) for u, v in profile])
    return rings


def ends_eased(rings, ease):
    if ease <= 0.0:
        return closed_tube(rings)
    first = sum(rings[0], Vector()) / len(rings[0])
    second = sum(rings[1], Vector()) / len(rings[1])
    last = sum(rings[-1], Vector()) / len(rings[-1])
    before = sum(rings[-2], Vector()) / len(rings[-2])
    head = list(reversed(eased_rings(rings[0], first - second, ease)))
    tail = eased_rings(rings[-1], last - before, ease)
    return closed_tube(head + rings + tail)


def deformed(data, straight, path, up):
    a, b = numpy.asarray(straight["path"][0], dtype=float), numpy.asarray(straight["path"][-1], dtype=float)
    tangent, side, normal = transported_frames([a, b], straight["up"])[0]
    points, total = resampled(path)
    points = numpy.asarray(points)
    frames = transported_frames(points, up)
    frames.append(frames[-1])
    lengths = numpy.concatenate([[0.0], numpy.cumsum(numpy.linalg.norm(points[1:] - points[:-1], axis=1))])
    for index, vertex in enumerate(data.verts):
        offset = numpy.asarray(vertex) - a
        s, u, v = float(offset @ tangent), float(offset @ side), float(offset @ normal)
        k = int(numpy.clip(numpy.searchsorted(lengths, s) - 1, 0, len(points) - 2))
        t = (s - lengths[k]) / max(lengths[k + 1] - lengths[k], 1e-12)
        centre = points[k] + (points[k + 1] - points[k]) * t
        blend_side = frames[k][1] * (1.0 - t) + frames[k + 1][1] * t
        blend_normal = frames[k][2] * (1.0 - t) + frames[k + 1][2] * t
        data.verts[index] = Vector(centre + blend_side / numpy.linalg.norm(blend_side) * u + blend_normal / numpy.linalg.norm(blend_normal) * v)
    return data


def flat_frame(frame):
    straight = frame.get("straight")
    return dict(frame, path=straight["path"], up=straight["up"]) if straight else frame


def shaped(frame):
    data = raw_shape(frame)
    if frame.get("log"):
        points, live, outward = clamp_to_log(data.verts, frame)
        data.verts = [Vector(point) for point in points]
        data.live, data.outward = live, outward
    return data


def ring_tube(rings):
    data = MeshData()
    indices = [[data.vertex(point) for point in ring] for ring in rings]
    count = len(rings[0])
    for a, b in zip(indices, indices[1:] + indices[:1]):
        for k in range(count):
            n = (k + 1) % count
            data.face([a[k], a[n], b[n], b[k]])
    return data


def closed_shape(frame):
    section = frame["section"]
    if section["kind"] == "turned":
        section = {"shape": "lathe", "width": section["diameter"], "thickness": section["diameter"], "seed": section.get("seed", 0),
                   "stations": [(t, r, r) for t, r in section["stations"]], "wander": 0.0}
    return ring_tube(swept_rings(frame, section)[:-1])


def raw_shape(frame):
    section = frame["section"]
    if frame.get("closed"):
        return closed_shape(frame)
    if section["kind"] == "slab":
        rings = slab_rings(frame, section)
        if section.get("carve"):
            rings = carved_slab(rings, frame, section["carve"], section.get("seed", 0))
        return closed_tube(rings)
    if section["kind"] == "riven":
        return closed_tube(riven_rings(frame, section))
    if section["kind"] in ("sawn", "carved"):
        flat = flat_frame(frame)
        data = sawn_board(flat, section["outline"], section["edge"]) if section["kind"] == "sawn" else carved_board(flat, section["outline"], section["carve"], section.get("seed", 0))
        return deformed(data, frame["straight"], frame["path"], frame["up"]) if frame.get("straight") else data
    if section["kind"] == "turned" and len(frame["path"]) > 2:
        lathe = {"shape": "lathe", "width": section["diameter"], "thickness": section["diameter"], "seed": section.get("seed", 0),
                 "stations": [(t, r, r) for t, r in section["stations"]], "wander": 0.0}
        return ends_eased(swept_rings(frame, lathe), 0.0)
    if section["kind"] == "turned":
        data = turned_between(frame["path"][0], frame["path"][-1], section["diameter"], section["stations"], section.get("seed", 0))
        return faceted(data, frame["path"][0], frame["path"][-1], frame["up"], section["faceted"]) if section.get("faceted") else data
    rings = swept_rings(frame, section)
    if section.get("shape") in ("round", "sculpted"):
        return ends_eased(rings, 0.0)
    ease = min(section.get("edge", 0.0015), section["width"] * 0.2, section["thickness"] * 0.2) * 0.5
    return ends_eased(rings, ease)
