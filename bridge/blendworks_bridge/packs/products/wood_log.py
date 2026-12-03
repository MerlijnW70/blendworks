import math
import random

import numpy
from mathutils import Vector

from .wood_grain import STEM_TAPER, grain_basis, pith_track, transported_frames
from .wood_stem import scaled_stem, stem_radius, stem_spec

OVALITY = (0.012, 0.035)
OVALITY_SOURCE = "estimate: stems are a few per cent out of round, mostly oval with smaller three- and four-lobed parts (reaction wood and buttress flare)"
LIVE_TOLERANCE = 0.0004
RAY_ITERATIONS = 5
SLAB_STEP = 0.008
TOP_POINTS = 44
SIDE_POINTS = 14
RADIAL_POINTS = 14
ARC_POINTS = 30
INNER_POINTS = 6
END_INSET = 0.0006
SPIRAL_SLOPE = 1.0 / 25.0
SPIRAL_SOURCE = "spiral grain in branch wood runs a few degrees off the axis; riven parts follow it and twist (estimate), within the 1:15 slope that load-bearing and bending stock may have (Peck, USDA Agriculture Handbook 125, 1957)"
SPLIT_WAVE = 0.0012
SPLIT_SOURCE = "a split follows the fibres and rays, so the riven face wanders a millimetre or two and is never flat (Alexander, Make a Chair from a Tree, 1978)"
PITH_CORE = 0.18


def log_spec(diameter, bark, bark_share, seed, length=None):
    rng = random.Random(f"log:{seed}")
    harmonics = [[k, rng.uniform(*OVALITY) / math.sqrt(k - 1.0), rng.uniform(0.0, math.tau), rng.uniform(-2.0, 2.0)] for k in (2, 3, 4)]
    radius = diameter / 2.0
    spec = {"radius": radius, "harmonics": harmonics, "taper": rng.uniform(*STEM_TAPER) / 2.0, "bark": bark,
            "bark_thickness": radius * bark_share if bark != "none" else 0.0}
    if length is not None:
        spec["stem"] = scaled_stem(stem_spec(length, seed))
    return spec


def log_radius(log, theta, along):
    if log.get("stem"):
        return stem_radius(log["stem"], log["radius"], theta, along)
    shape = numpy.ones_like(theta)
    for k, amount, phase, drift in log["harmonics"]:
        shape = shape + amount * numpy.cos(k * theta + phase + drift * along)
    return (log["radius"] - log["taper"] * along) * shape


def ray_to_log(log, origin, direction, along):
    t = numpy.full(len(origin), log["radius"])
    b = numpy.einsum("nk,nk->n", origin, direction)
    for _ in range(RAY_ITERATIONS):
        point = origin + t[:, None] * direction
        radius = log_radius(log, numpy.arctan2(point[:, 1], point[:, 0]), along)
        c = numpy.einsum("nk,nk->n", origin, origin) - radius * radius
        t = -b + numpy.sqrt(numpy.maximum(b * b - c, 0.0))
    return t


def split_angles(section, along):
    twist = section["twist"] * along
    out = []
    for index, angle in enumerate(section["angles"]):
        rng = random.Random(f"split:{section['seed']}:{index}")
        waves = sum(rng.uniform(0.004, 0.012) * math.sin(along * rng.uniform(6.0, 18.0) + rng.uniform(0.0, math.tau)) for _ in range(2))
        out.append(angle + twist + waves)
    return out


def ray_to_sector(section, origin, direction, along):
    t = numpy.full(len(origin), numpy.inf)
    angles = numpy.array([split_angles(section, value) for value in along])
    for index, sign in ((0, 1.0), (1, -1.0)):
        a = angles[:, index]
        normal = numpy.stack([numpy.sin(a) * sign, -numpy.cos(a) * sign], axis=1)
        towards = numpy.einsum("nk,nk->n", normal, direction)
        reach = -numpy.einsum("nk,nk->n", normal, origin) / numpy.where(towards > 1e-9, towards, 1.0)
        t = numpy.where((towards > 1e-9) & (reach >= 0.0), numpy.minimum(t, reach), t)
    return t


def section_centre(frame, along):
    return -pith_track(frame, along)


def clamp_to_log(verts, frame):
    log = frame["log"]
    points = numpy.array([tuple(v) for v in verts], dtype=float)
    coords, _, side, normal = grain_basis(points, frame)
    along, place = coords[:, 0], coords[:, 1:3]
    centre = section_centre(frame, along)
    offset = place - centre
    distance = numpy.linalg.norm(offset, axis=1)
    direction = offset / numpy.maximum(distance, 1e-12)[:, None]
    to_log = ray_to_log(log, centre, direction, along)
    bound = frame.get("bound")
    to_bound = ray_to_sector(bound, centre, direction, along) if bound and bound["kind"] == "sector" else numpy.full(len(points), numpy.inf)
    limit = numpy.minimum(to_log, to_bound)
    reached = numpy.minimum(distance, limit)
    moved = centre + direction * reached[:, None] - place
    points = points + side * moved[:, 0:1] + normal * moved[:, 1:2]
    live = (to_log <= to_bound + 1e-6) & (distance >= to_log - LIVE_TOLERANCE)
    radial = place + moved
    radial = radial / numpy.maximum(numpy.linalg.norm(radial, axis=1), 1e-12)[:, None]
    outward = side * radial[:, 0:1] + normal * radial[:, 1:2]
    return points, live, outward


def outline_interval(outline, x, half_width):
    if not outline:
        return -half_width, half_width
    hits = []
    for (x0, y0), (x1, y1) in zip(outline, outline[1:] + outline[:1]):
        if (x0 - x) * (x1 - x) <= 0.0 and x0 != x1:
            hits.append(y0 + (y1 - y0) * (x - x0) / (x1 - x0))
    if not hits:
        return None
    return max(min(hits), -half_width), min(max(hits), half_width)


def dense_rect(y0, y1, half):
    def run(a, b, count):
        return [(a[0] + (b[0] - a[0]) * k / count, a[1] + (b[1] - a[1]) * k / count) for k in range(count)]
    return (run((y1, half), (y0, half), TOP_POINTS) + run((y0, half), (y0, -half), SIDE_POINTS)
            + run((y0, -half), (y1, -half), TOP_POINTS) + run((y1, -half), (y1, half), SIDE_POINTS))


def slab_rings(frame, section):
    a, b = (numpy.asarray(point, dtype=float) for point in (frame["path"][0], frame["path"][-1]))
    length = float(numpy.linalg.norm(b - a))
    tangent, side, normal = transported_frames([a, b], frame["up"])[0]
    middle = (a + b) / 2.0
    outline = [tuple(point) for point in section.get("outline") or []]
    low, high = (min(p[0] for p in outline), max(p[0] for p in outline)) if outline else (-length / 2.0, length / 2.0)
    count = max(3, int(math.ceil((high - low) / SLAB_STEP)) + 1)
    rings = []
    for x in numpy.linspace(low + END_INSET, high - END_INSET, count):
        interval = outline_interval(outline, x, section["width"] / 2.0)
        if interval is None or interval[1] - interval[0] < 1e-4:
            continue
        ring = dense_rect(interval[0], interval[1], section["thickness"] / 2.0)
        rings.append([Vector(middle + tangent * x + side * u + normal * v) for u, v in ring])
    return rings


def riven_rings(frame, section):
    log = frame["log"]
    a, b = (numpy.asarray(point, dtype=float) for point in (frame["path"][0], frame["path"][-1]))
    length = float(numpy.linalg.norm(b - a))
    tangent, side, normal = transported_frames([a, b], frame["up"])[0]
    count = max(3, int(math.ceil(length / SLAB_STEP * 0.5)) + 1)
    reach = log["radius"] * 1.6
    inner = log["radius"] * PITH_CORE
    rings = []
    for s in numpy.linspace(0.0, length, count):
        a0, a1 = split_angles(section, s)
        rng = random.Random(f"face:{section['seed']}:{int(s * 200)}")
        bulge = [rng.uniform(-1.0, 1.0) * SPLIT_WAVE for _ in range(2)]
        points = []
        for k in range(RADIAL_POINTS):
            r = inner + (reach - inner) * k / RADIAL_POINTS
            wobble = bulge[0] * math.sin(math.pi * k / RADIAL_POINTS)
            points.append((r * math.cos(a0) - wobble * math.sin(a0), r * math.sin(a0) + wobble * math.cos(a0)))
        for k in range(ARC_POINTS):
            angle = a0 + (a1 - a0) * k / ARC_POINTS
            points.append((reach * math.cos(angle), reach * math.sin(angle)))
        for k in range(RADIAL_POINTS):
            r = reach - (reach - inner) * k / RADIAL_POINTS
            wobble = bulge[1] * math.sin(math.pi * k / RADIAL_POINTS)
            points.append((r * math.cos(a1) + wobble * math.sin(a1), r * math.sin(a1) - wobble * math.cos(a1)))
        for k in range(INNER_POINTS):
            angle = a1 + (a0 - a1) * k / INNER_POINTS
            points.append((inner * math.cos(angle), inner * math.sin(angle)))
        offset = pith_track(frame, numpy.array([s]))[0]
        centre = a + tangent * s
        rings.append([Vector(centre + side * (u + offset[0]) + normal * (v + offset[1])) for u, v in points])
    return rings


def piece_layout(log, pieces, piece, seed):
    width = math.tau / pieces
    rng = random.Random(f"rive:{seed}")
    start = rng.uniform(0.0, math.tau) + piece * width
    angles = [start, start + width]
    middle = start + width / 2.0
    radius = log["radius"]
    inner = radius * PITH_CORE
    reach = (radius + inner) / 2.0
    centroid = (reach * math.cos(middle), reach * math.sin(middle))
    chord = 2.0 * radius * math.sin(min(width, math.pi) / 2.0)
    return {"angles": angles, "middle": middle, "centroid": centroid, "width": min(chord, 2.0 * radius), "thickness": radius - inner}


def clamp_to_bound(points, frame):
    points = numpy.asarray(points, dtype=float)
    section = frame["section"]
    if section["kind"] == "slab" and len(frame["path"]) == 2:
        a, b = (numpy.asarray(point, dtype=float) for point in (frame["path"][0], frame["path"][-1]))
        tangent, side, normal = transported_frames([a, b], frame["up"])[0]
        relative = points - (a + b) / 2.0
        x, y, v = relative @ tangent, relative @ side, relative @ normal
        half = section["thickness"] / 2.0
        outline = [tuple(point) for point in section.get("outline") or []]
        low_y, high_y = numpy.full(len(x), -section["width"] / 2.0), numpy.full(len(x), section["width"] / 2.0)
        for index, value in enumerate(x):
            interval = outline_interval(outline, value, section["width"] / 2.0)
            if interval is not None:
                low_y[index], high_y[index] = interval
        new_y, new_v = numpy.clip(y, low_y, high_y), numpy.clip(v, -half, half)
        points = points + side[None, :] * (new_y - y)[:, None] + normal[None, :] * (new_v - v)[:, None]
    bound = frame.get("bound")
    if bound and bound["kind"] == "sector":
        coords, _, side, normal = grain_basis(points, frame)
        along, place = coords[:, 0], coords[:, 1:3]
        centre = section_centre(frame, along)
        offset = place - centre
        distance = numpy.linalg.norm(offset, axis=1)
        direction = offset / numpy.maximum(distance, 1e-12)[:, None]
        reached = numpy.minimum(distance, ray_to_sector(bound, centre, direction, along))
        moved = centre + direction * reached[:, None] - place
        points = points + side * moved[:, 0:1] + normal * moved[:, 1:2]
    return points
