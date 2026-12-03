import numpy
from mathutils import Vector

from .wood_grain import transported_frames
from .wood_log import TOP_POINTS, clamp_to_log
from .wood_seat import carve_depth, tool_marks

DISH_SOURCE = "a stool top dished with an adze or a scorp: deepest in the middle, a flat rim left for strength (estimate after the scooped seats in the reference photos)"


def face_coordinates(frame, points):
    a, b = (numpy.asarray(point, dtype=float) for point in (frame["path"][0], frame["path"][-1]))
    tangent, side, normal = transported_frames([a, b], frame["up"])[0]
    middle = (a + b) / 2.0
    relative = points - middle
    return relative @ tangent, relative @ side, relative @ normal, normal


def rim_share(x, y, ring_of, rings):
    lows = numpy.array([y[ring_of == k].min() for k in range(rings)])
    highs = numpy.array([y[ring_of == k].max() for k in range(rings)])
    across = numpy.minimum(y - lows[ring_of], highs[ring_of] - y)
    along = numpy.minimum(x - x.min(), x.max() - x)
    distance = numpy.maximum(numpy.minimum(across, along), 0.0)
    return distance / max(float(distance.max()), 1e-9)


def carved_slab(rings, frame, carve, seed):
    count = len(rings[0])
    verts = [point for ring in rings for point in ring]
    clamped, _, _ = clamp_to_log(verts, frame)
    clamped = clamped.reshape(len(rings), count, 3)
    top = clamped[:, :TOP_POINTS + 1, :].reshape(-1, 3)
    ring_of = numpy.repeat(numpy.arange(len(rings)), TOP_POINTS + 1)
    x, y, _, normal = face_coordinates(frame, top)
    share = rim_share(x, y, ring_of, len(rings))
    points = numpy.stack([x, y], axis=1)
    depth = carve_depth(points, share, (points.min(axis=0), points.max(axis=0)), carve)
    depth = depth + tool_marks(numpy.stack([x, y], axis=1), depth, carve["tool"], seed)
    top = top - normal[None, :] * depth[:, None]
    clamped[:, :TOP_POINTS + 1, :] = top.reshape(len(rings), TOP_POINTS + 1, 3)
    return [[Vector(point) for point in ring] for ring in clamped]
