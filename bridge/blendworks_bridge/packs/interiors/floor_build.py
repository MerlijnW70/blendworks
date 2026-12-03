"""Floor elements as solids: each laid piece a slab with chamfered top edges, its own UVs along its grain at a random
offset, a tone attribute per element, and the ends of old boards lifted a little."""

import math
import random

from . import floor_features, interior_mesh, room_plan

CHAMFER = 0.0012
TONE = "board_tone"
PITH_RUN = 14.0
LOG_HALF = 0.2
SETTLE_TILT = 5.0
GROWTH_SPREAD = 0.35
FILL_DEPTH = 0.002
FILL_SOURCE = "the joints of a used floor are packed with dirt, fluff and old wax to a millimetre or two below the faces (estimate)"
GROWTH_SOURCE = ("the boards of one floor come from many trees, whose growth rings run from about half to twice the mean width "
                 "(Hoadley, Understanding Wood, 2000), so each board's figure is scaled by its own factor")
SETTLE_SOURCE = ("old boards settle on their joists and cup with the seasons by fractions of a millimetre, so neighbours stand at small steps "
                 "and lean a little across their width (up to about 0.5 % over a board), which breaks one sheen into many (USDA Wood Handbook "
                 "FPL-GTR-190, ch. 13 on cupping; estimate of the size)")
LOG_SOURCE = ("floorboards are sawn across logs of about 0.25-0.5 m: each board lies within a log radius of its pith, sideways and in depth "
              "(the depth follows the grain offset along the board through the wood preset's pith slope)")


def piece_uvs(points, axis, offset, centre=(0.0, 0.0), scale=1.0):
    c, s = math.cos(math.radians(axis)), math.sin(math.radians(axis))
    return [(((x - centre[0]) * c + (y - centre[1]) * s) * scale + offset[0], (-(x - centre[0]) * s + (y - centre[1]) * c) * scale + offset[1])
            for x, y, _ in points]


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


def settled(point, element, centre, step, tilt):
    c, s = math.cos(math.radians(element["axis"])), math.sin(math.radians(element["axis"]))
    across = -(point[0] - centre[0]) * s + (point[1] - centre[1]) * c
    return (point[0], point[1], point[2] + step + tilt * across)


def element_solid(builder, element, base, thickness, lift, offset, material, groove, settle=(0.0, 0.0), growth=1.0):
    polygon = element["polygon"]
    top, _ = room_plan.offset_loop(polygon, [CHAMFER] * len(polygon))
    if room_plan.signed_area(top) <= 0.0:
        top = polygon
    shoulder = base + thickness - CHAMFER
    rings = [[(x, y, base) for x, y in polygon], [(x, y, shoulder) for x, y in polygon], [(x, y, base + thickness) for x, y in top]]
    whole = element.get("whole", polygon)
    centre = (sum(p[0] for p in whole) / len(whole), sum(p[1] for p in whole) / len(whole))
    rings = [[settled(lifted(point, element, lift), element, centre, *settle) for point in ring] for ring in rings]
    faces = [builder.face(rings[2], material, piece_uvs(rings[2], element["axis"], offset, centre, growth)),
             builder.face(list(reversed(rings[0])), material, piece_uvs(list(reversed(rings[0])), element["axis"], offset, centre, growth))]
    count = len(polygon)
    for (lower, upper), slot in (((rings[0], rings[1]), material), ((rings[1], rings[2]), groove)):
        for index in range(count):
            j = (index + 1) % count
            quad = [lower[index], lower[j], upper[j], upper[index]]
            faces.append(builder.face(quad, slot, piece_uvs(quad, element["axis"], offset, centre, growth)))
    return [face for face in faces if face is not None]


def shrunk(element, extra):
    if extra <= 0.0:
        return element
    polygon, _ = room_plan.offset_loop(element["polygon"], [extra] * len(element["polygon"]))
    if room_plan.signed_area(polygon) <= 0.0:
        return element
    return dict(element, polygon=polygon)


def filled_joints(builder, outline, top, depth, material):
    builder.face([(x, y, top - depth) for x, y in outline], material, [(x, y) for x, y in outline])


def top_height(element, base, thickness, raised, steps):
    whole = element.get("whole", element["polygon"])
    centre = (sum(p[0] for p in whole) / len(whole), sum(p[1] for p in whole) / len(whole))
    return lambda point: settled(lifted((point[0], point[1], base + thickness), element, raised), element, centre, *steps)[2]


def build(ctx, name, elements, base, thickness, lift_share, lift, seed, materials, groove=0, shrinkage=0.0, settle=0.0, fill=None, features=None):
    """One mesh of every element; returns the object and per element whether its ends were lifted. Each element
    shrinks by its own share of shrinkage, so the joints of an old floor open unevenly; features adds knots and
    nail heads of old boards."""
    generator = random.Random(seed)
    builder = interior_mesh.Builder()
    tone = builder.bm.faces.layers.float.new(TONE)
    features = features or {}
    knots = [builder.bm.faces.layers.float.new(key) for key in (floor_features.KNOT_U, floor_features.KNOT_V, floor_features.KNOT_R)] if features.get("knots") else None
    lifts = []
    for element in elements:
        offset = (generator.uniform(0.0, PITH_RUN), generator.uniform(-LOG_HALF, LOG_HALF))
        raised = lift if generator.random() < lift_share else 0.0
        lifts.append(raised)
        value = generator.random()
        extra = generator.uniform(0.0, shrinkage) / 2.0 if shrinkage > 0.0 else 0.0
        steps = (generator.uniform(-0.5, 0.5) * settle, generator.uniform(-1.0, 1.0) * settle * SETTLE_TILT) if settle > 0.0 else (0.0, 0.0)
        growth = math.exp(generator.uniform(-1.0, 1.0) * GROWTH_SPREAD)
        knot = floor_features.knot_of(generator, element, offset, growth, features["knots"]) if knots else None
        board = shrunk(element, extra)
        for face in element_solid(builder, board, base, thickness, raised, offset, 0, groove, steps, growth):
            face[tone] = value
            for layer, number in zip(knots or (), knot or ()):
                face[layer] = number
        if features.get("nails"):
            floor_features.nail_heads(builder, board, top_height(board, base, thickness, raised, steps), features["nails"], features["nail_slot"])
    if fill is not None:
        filled_joints(builder, fill["outline"], base + thickness, fill["depth"], groove)
    obj = builder.to_object(ctx, name, materials)
    return obj, lifts
