import math

import numpy
from mathutils import Vector

from ...core.meshdata import MeshData
from .wood_grain import transported_frames
from .wood_weave import over, sag_at

TAPE_SOURCE = ("a tape or splint seat is woven in two layers: the warp is wound round and round the front and back rails, then the weft is woven "
               "side to side through the top layer and back through the bottom layer, wrapping the side rails (Shaker Workshops seat-weaving guide; "
               "Alexander, Make a Chair from a Tree, 1978)")
STEP = 0.004
WRAP = 14
EASE = 0.03
LIFT = 1.15
BEND_SHARE = 0.35


def unit(vector):
    return vector / max(numpy.linalg.norm(vector), 1e-12)


def loop_tube(path, width, thickness, axis):
    points = [numpy.asarray(p, dtype=float) for p in path]
    frames = transported_frames(points + [points[0]], axis)
    data = MeshData()
    rings = []
    for point, (_, side, normal) in zip(points, frames):
        rings.append([data.vertex(Vector(point + side * u + normal * v)) for u, v in
                      ((width / 2, thickness / 2), (-width / 2, thickness / 2), (-width / 2, -thickness / 2), (width / 2, -thickness / 2))])
    along = numpy.concatenate([[0.0], numpy.cumsum([numpy.linalg.norm(q - p) for p, q in zip(points, points[1:] + points[:1])])])
    for index, (a, b) in enumerate(zip(rings, rings[1:] + rings[:1])):
        u0, u1 = along[index], along[index + 1]
        for k in range(4):
            n = (k + 1) % 4
            data.face([a[k], a[n], b[n], b[k]], [(u0, k / 4.0 * width), (u0, (k + 1) / 4.0 * width), (u1, (k + 1) / 4.0 * width), (u1, k / 4.0 * width)])
    return data


def wrap(centre, radius, outward, start_up):
    up = numpy.array([0.0, 0.0, 1.0])
    angles = numpy.linspace(0.5 * math.pi, -0.5 * math.pi, WRAP) if start_up else numpy.linspace(-0.5 * math.pi, 0.5 * math.pi, WRAP)
    return [centre + radius * (math.cos(a) * outward + math.sin(a) * up) for a in angles][1:-1]


def crossed(crossings, s, share):
    if s <= crossings[0][0]:
        return crossings[0][1]
    if s >= crossings[-1][0]:
        return crossings[-1][1]
    for (s0, a), (s1, b) in zip(crossings, crossings[1:]):
        if s0 <= s <= s1:
            f = min(max(((s - s0) / max(s1 - s0, 1e-9) - 0.5) / share + 0.5, 0.0), 1.0)
            w = (1.0 - math.cos(math.pi * f)) / 2.0
            return a * (1.0 - w) + b * w
    return 0.0


def drop_at(frame, point, sag):
    front = (frame.front["ends"][0] + frame.front["ends"][1]) / 2.0
    back = (frame.back["ends"][0] + frame.back["ends"][1]) / 2.0
    depth = back[:2] - front[:2]
    v = float(numpy.clip((point[:2] - front[:2]) @ depth / (depth @ depth), 0.0, 1.0))
    left, right = frame.side_at(frame.left, v), frame.side_at(frame.right, v)
    across = right[:2] - left[:2]
    u = float(numpy.clip((point[:2] - left[:2]) @ across / (across @ across), 0.0, 1.0))
    return sag_at(u, v, sag)


def warp_loop(frame, strand, x, widths, sag, plane):
    a, b = frame.front_at(0.5 + x / widths[0]), frame.back_at(0.5 + x / widths[1])
    towards = unit(numpy.array([b[0] - a[0], b[1] - a[1], 0.0]))
    t = strand["thickness"]
    front_r, back_r = frame.front["radius"] + t / 2.0, frame.back["radius"] + t / 2.0
    front_c = numpy.array([a[0], a[1], frame.front["top"] - frame.front["radius"]])
    back_c = numpy.array([b[0], b[1], frame.back["top"] - frame.back["radius"]])
    count = max(3, int(numpy.linalg.norm(b[:2] - a[:2]) / STEP))
    top, bottom = [], []
    for v in numpy.linspace(0.0, 1.0, count)[1:-1]:
        point = front_c + (back_c - front_c) * v
        drop = drop_at(frame, point, sag)
        top.append(numpy.array([point[0], point[1], plane - drop]))
        bottom.append(numpy.array([point[0], point[1], plane - (front_r + back_r) - drop * 0.6]))
    return top + wrap(back_c, back_r, towards, True) + bottom[::-1] + wrap(front_c, front_r, -towards, False)


def weft_loop(frame, strand, v, warps, row, pattern, sag, plane):
    left, right = frame.side_at(frame.left, v), frame.side_at(frame.right, v)
    across = unit(numpy.array([right[0] - left[0], right[1] - left[1], 0.0]))
    t = strand["thickness"]
    left_r, right_r = frame.left["radius"] + t / 2.0, frame.right["radius"] + t / 2.0
    left_c = numpy.array([left[0], left[1], frame.left["top"] - frame.left["radius"]])
    right_c = numpy.array([right[0], right[1], frame.right["top"] - frame.right["radius"]])
    span = float(numpy.linalg.norm(right_c[:2] - left_c[:2]))
    crossings = [(float((point[:2] - left_c[:2]) @ across[:2]) / span, 1.0 if over(pattern, index, row) else -1.0) for index, point in warps]
    crossings.sort()
    count = max(3, int(span / STEP))
    top, bottom = [], []
    for s in numpy.linspace(0.0, 1.0, count)[1:-1]:
        point = left_c + (right_c - left_c) * s
        edge = min(s * span, (1.0 - s) * span)
        blend = min(edge / EASE, 1.0)
        rail_top = point[2] + left_r
        weave = crossed(crossings, s, BEND_SHARE) * t * LIFT if crossings else 0.0
        drop = drop_at(frame, point, sag)
        top.append(numpy.array([point[0], point[1], rail_top + (plane + weave - rail_top) * blend - drop]))
        bottom.append(numpy.array([point[0], point[1], point[2] - left_r + (plane - 2.0 * left_r - weave - (point[2] - left_r)) * blend - drop * 0.6]))
    return top + wrap(right_c, right_r, across, True) + bottom[::-1] + wrap(left_c, left_r, -across, False)


def gusset_loop(frame, strand, u, side, sag, plane):
    a = frame.front_at(u)
    rail = frame.left if side < 0 else frame.right
    towards = unit(numpy.array([frame.back_at(u)[0] - a[0], frame.back_at(u)[1] - a[1], 0.0]))
    t = strand["thickness"]
    front_r = frame.front["radius"] + t / 2.0
    front_c = numpy.array([a[0], a[1], frame.front["top"] - frame.front["radius"]])
    r0, r1 = rail["ends"]
    direction = unit(r1 - r0)
    cross = towards[0] * direction[1] - towards[1] * direction[0]
    gap = r0 - front_c
    reach = (gap[0] * direction[1] - gap[1] * direction[0]) / cross if abs(cross) > 1e-6 else 0.0
    depth = float(numpy.linalg.norm(r1 - r0))
    end = front_c + towards * min(max(reach - rail["radius"] - t, 0.02), depth)
    count = max(3, int(numpy.linalg.norm(end[:2] - front_c[:2]) / STEP))
    top, bottom = [], []
    for v in numpy.linspace(0.0, 1.0, count)[1:]:
        point = front_c + (end - front_c) * v
        top.append(numpy.array([point[0], point[1], plane - t]))
        bottom.append(numpy.array([point[0], point[1], plane - 2.0 * front_r - t]))
    fold = numpy.array([end[0], end[1], plane - t - front_r])
    return top + wrap(fold, front_r, towards, True) + bottom[::-1] + wrap(front_c, front_r, -towards, False)


def tape_seat(frame, strand, pattern, sag, gussets, density):
    pitch = strand["width"] / density
    back = float(numpy.linalg.norm(frame.back["ends"][1] - frame.back["ends"][0]))
    front = float(numpy.linalg.norm(frame.front["ends"][1] - frame.front["ends"][0]))
    depth = float(numpy.linalg.norm(frame.left["ends"][1] - frame.left["ends"][0]))
    plane = max(frame.front["top"], frame.back["top"]) + strand["thickness"] * 1.5
    count = max(2, int(back / pitch))
    offsets = [(k - (count - 1) / 2.0) * pitch for k in range(count)]
    warps = [(x, warp_loop(frame, strand, x, (front, back), sag, plane)) for x in offsets]
    marks = [(index, frame.front_at(0.5 + x / front)) for index, x in enumerate(offsets)]
    rows = max(2, int(depth / pitch))
    wefts = [weft_loop(frame, strand, (j + 0.5) / rows, marks, j, pattern, sag, plane) for j in range(rows)]
    extra = []
    if gussets:
        spare = int(max(0.0, (front - count * pitch) / 2.0) / pitch)
        for k in range(spare):
            offset = (count / 2.0 + k + 0.5) * pitch / front
            extra.append(gusset_loop(frame, strand, 0.5 - offset, -1, sag, plane))
            extra.append(gusset_loop(frame, strand, 0.5 + offset, 1, sag, plane))
    return [path for _, path in warps], wefts, extra
