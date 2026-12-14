import math

from mathutils import Vector

from ....core.meshdata import MeshData
from .curves import counts_for, offset_loop, sampled, segments_for
from .sources import QUIRK

OVERSHOOT = 0.002


def profile(edge, size):
    if edge == "square":
        return [("front", -OVERSHOOT, 0.0), ("back", -OVERSHOOT, 0.0)]
    if edge == "chamfer":
        return [("front", -OVERSHOOT, size + OVERSHOOT), ("front", size, 0.0), ("back", size, 0.0), ("back", -OVERSHOOT, size + OVERSHOOT)]
    quirk = size * QUIRK["value"]
    steps = max(2, segments_for(size, math.pi / 2.0))
    hollow = [("front", quirk + size * math.sin(math.pi / 2.0 * k / steps), size * math.cos(math.pi / 2.0 * k / steps)) for k in range(steps + 1)]
    return [("front", -OVERSHOOT, size)] + hollow + [("back", -OVERSHOOT, 0.0)]


def profile_depth(edge, size):
    layers = profile(edge, size)
    return max((depth for side, depth, _ in layers if side == "front"), default=0.0) + max((depth for side, depth, _ in layers if side == "back"), default=0.0)


def layer_points(loop, layers):
    made = [offset_loop(loop, offset) for _, _, offset in layers]
    counts = counts_for(made)
    return [sampled(pieces, starts, counts) for pieces, starts in made]


def indexed(data, points, heights, matrix):
    ids, seen = [], {}
    for (x, y), z in zip(points, heights):
        key = (round(float(x), 12), round(float(y), 12))
        if key not in seen:
            seen[key] = data.vertex(matrix @ Vector((float(x), float(y), float(z))))
        ids.append(seen[key])
    return ids


def face(data, ids):
    kept = [index for k, index in enumerate(ids) if index != ids[k - 1]]
    if len(set(kept)) >= 3:
        data.face(kept)


def add_light(data, loop, layers, surface, matrix):
    rings = []
    for (side, depth, _), points in zip(layers, layer_points(loop, layers)):
        top, bottom = surface(points)
        heights = top - depth if side == "front" else bottom + depth
        rings.append(indexed(data, points, heights, matrix))
    count = len(rings[0])
    for upper, lower in zip(rings, rings[1:]):
        for k in range(count):
            following = (k + 1) % count
            face(data, [upper[k], lower[k], lower[following], upper[following]])
    face(data, rings[0])
    face(data, list(reversed(rings[-1])))


def cutter(loops, edge, size, surface, matrix):
    data = MeshData()
    layers = profile(edge, size)
    for loop in loops:
        add_light(data, loop, layers, surface, matrix)
    return data
