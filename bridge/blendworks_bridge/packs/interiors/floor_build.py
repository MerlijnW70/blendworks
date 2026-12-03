"""Floor elements as solids: each laid piece a slab with chamfered top edges, its own UVs along its grain at a random
offset, a tone attribute per element, and the ends of old boards lifted a little."""

import math
import random

from . import interior_mesh, room_plan

CHAMFER = 0.0012
TONE = "board_tone"


def piece_uvs(points, axis, offset):
    c, s = math.cos(math.radians(axis)), math.sin(math.radians(axis))
    return [(x * c + y * s + offset[0], -x * s + y * c + offset[1]) for x, y, _ in points]


def lifted(point, element, lift):
    """Raise the ends of a board: the height grows with the distance from its middle along its axis."""
    if lift <= 0.0:
        return point
    whole = element["whole"]
    centre = (sum(p[0] for p in whole) / len(whole), sum(p[1] for p in whole) / len(whole))
    c, s = math.cos(math.radians(element["axis"])), math.sin(math.radians(element["axis"]))
    half = max(abs((p[0] - centre[0]) * c + (p[1] - centre[1]) * s) for p in whole)
    share = abs((point[0] - centre[0]) * c + (point[1] - centre[1]) * s) / max(half, 1e-9)
    return (point[0], point[1], point[2] + lift * share ** 3)


def element_solid(builder, element, base, thickness, lift, offset, material, groove):
    polygon = element["polygon"]
    top, _ = room_plan.offset_loop(polygon, [CHAMFER] * len(polygon))
    if room_plan.signed_area(top) <= 0.0:
        top = polygon
    shoulder = base + thickness - CHAMFER
    rings = [[(x, y, base) for x, y in polygon], [(x, y, shoulder) for x, y in polygon], [(x, y, base + thickness) for x, y in top]]
    rings = [[lifted(point, element, lift) for point in ring] for ring in rings]
    faces = [builder.face(rings[2], material, piece_uvs(rings[2], element["axis"], offset)),
             builder.face(list(reversed(rings[0])), material, piece_uvs(list(reversed(rings[0])), element["axis"], offset))]
    count = len(polygon)
    for (lower, upper), slot in (((rings[0], rings[1]), material), ((rings[1], rings[2]), groove)):
        for index in range(count):
            j = (index + 1) % count
            quad = [lower[index], lower[j], upper[j], upper[index]]
            faces.append(builder.face(quad, slot, piece_uvs(quad, element["axis"], offset)))
    return [face for face in faces if face is not None]


def build(ctx, name, elements, base, thickness, lift_share, lift, seed, materials, groove=0):
    """One mesh of every element; returns the object and per element whether its ends were lifted."""
    generator = random.Random(seed)
    builder = interior_mesh.Builder()
    tone = builder.bm.faces.layers.float.new(TONE)
    lifts = []
    for element in elements:
        offset = (generator.uniform(0.0, 40.0), generator.uniform(0.0, 40.0))
        raised = lift if generator.random() < lift_share else 0.0
        lifts.append(raised)
        value = generator.random()
        for face in element_solid(builder, element, base, thickness, raised, offset, 0, groove):
            face[tone] = value
    obj = builder.to_object(ctx, name, materials)
    return obj, lifts
