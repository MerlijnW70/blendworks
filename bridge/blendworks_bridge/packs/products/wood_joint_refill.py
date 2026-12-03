import bpy
from mathutils import Vector

from .wood_grain import frame_of
from .wood_joinery import box, cut, remove, temporary
from .wood_joinery_records import JOINTS_PROPERTY, entries_of, parsed, place_key
from .wood_sections import shaped

REACH_SHARE = 2.5
LEAST_REACH = 0.03


def partner(joint, part):
    return joint["member"] if joint["host"] == part.name else joint["host"]


def still_joined(joint, part):
    other = bpy.data.objects.get(partner(joint, part))
    return other is not None and any(place_key(parsed(entry)) == place_key(joint) for entry in entries_of(other))


def stale_joints(part):
    return [(entry, parsed(entry)) for entry in entries_of(part) if not still_joined(parsed(entry), part)]


def stock_of(ctx, part):
    stock = temporary(ctx, f"{part.name}__stock", shaped(frame_of(part)))
    stock.matrix_world = part.matrix_world.copy()
    return stock


def refill(ctx, part, joint, living):
    reach = max(joint["radius"] * REACH_SHARE, LEAST_REACH)
    corner = Vector(joint["mouth"]) - Vector((reach, 0.0, 0.0))
    zone = temporary(ctx, f"{part.name}__zone", box(corner, Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0)), reach * 2.0, reach * 2.0,
                                                    reach * 2.0))
    stock = stock_of(ctx, part)
    cut(ctx, stock.name, zone.name, operation="intersect", keep=False)
    for name in living:
        cut(ctx, stock.name, name, keep=True)
    cut(ctx, part.name, stock.name, operation="union", keep=False, clean=True)


def refilled(ctx, part):
    stale = stale_joints(part)
    if not stale:
        return []
    living = sorted({partner(joint, part) for entry in entries_of(part) for joint in [parsed(entry)]} - {partner(joint, part) for _, joint in stale})
    for _, joint in stale:
        refill(ctx, part, joint, living)
    gone = [entry for entry, _ in stale]
    part[JOINTS_PROPERTY] = ";".join(entry for entry in entries_of(part) if entry not in gone)
    remove(f"{part.name}__zone")
    remove(f"{part.name}__stock")
    return [{"refilled": partner(joint, part), "mouth": [round(value, 4) for value in joint["mouth"]]} for _, joint in stale]
