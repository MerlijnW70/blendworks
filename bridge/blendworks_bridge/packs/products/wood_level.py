import numpy
from mathutils import Vector

from .wood_grain import FRAME_PROPERTY, frame_of, write_grain
from .wood_joinery import cut, half_space, temporary

FOOT_BAND = 0.02
TRIM_TOLERANCE = 0.0002
UPRIGHT = 0.5
LEVEL_SOURCE = ("a splayed leg is cut square to its own axis, so its foot meets the floor on one edge; the maker stands the piece on a flat board, "
                "scribes every foot at the height the legs were laid out to and saws them level, so each foot sits flat on the floor (Langsner, The "
                "Chairmaker's Workshop, 1997; Galbert, Chairmaker's Notebook, 2015)")


def world_points(obj):
    count = len(obj.data.vertices)
    local = numpy.empty(count * 3)
    obj.data.vertices.foreach_get("co", local)
    matrix = numpy.array(obj.matrix_world)
    return local.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]


def axis_ends(obj):
    frame = frame_of(obj)
    matrix = obj.matrix_world
    return matrix @ Vector(frame["path"][0]), matrix @ Vector(frame["path"][-1])


def upright(obj):
    start, end = axis_ends(obj)
    span = end - start
    return span.length > 0.0 and abs(span.z) / span.length >= UPRIGHT


def standing(parts):
    lows = {part.name: float(world_points(part)[:, 2].min()) for part in parts if len(part.data.vertices)}
    if not lows:
        return [], None
    ground = min(lows.values())
    feet = [part for part in parts if part.name in lows and lows[part.name] < ground + FOOT_BAND and part.get(FRAME_PROPERTY)
            and not frame_of(part).get("bark_of") and not frame_of(part).get("hardware") and not frame_of(part).get("textile") and upright(part)]
    return feet, lows


def levelled_feet(ctx, parts):
    feet, lows = standing(parts)
    if not feet:
        return {"floor": None, "trimmed": []}
    floor = min(min(end.z for end in axis_ends(part)) for part in feet)
    trimmed = []
    names = {part.name for part in feet}
    for part in parts:
        owner = frame_of(part).get("bark_of") if part.get(FRAME_PROPERTY) else None
        if (part.name not in names and owner not in names) or part.name not in lows or lows[part.name] >= floor - TRIM_TOLERANCE:
            continue
        name = f"{part.name}__floor"
        temporary(ctx, name, half_space(Vector((0.0, 0.0, floor)), Vector((0.0, 0.0, -1.0))))
        cut(ctx, part.name, name, keep=False)
        if part.get(FRAME_PROPERTY):
            write_grain(part)
        trimmed.append(part.name)
    return {"floor": round(floor, 5), "trimmed": trimmed, "source": LEVEL_SOURCE}
