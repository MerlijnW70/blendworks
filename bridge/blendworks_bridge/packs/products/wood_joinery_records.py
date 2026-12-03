from mathutils import Vector

from ..modelling import part_hooks as hooks
from .wood_bark import COMPANIONS
from .wood_grain import frame_of

JOINTS_PROPERTY = "wood_joints"
MOUTH_DIGITS = 4


def entry_text(kind, host, member, mouth, radius):
    return f"{kind}:{host}:{member}:{','.join(f'{value:.5f}' for value in mouth)}:{radius:.5f}"


def parsed(entry):
    kind, host, member, mouth, radius = entry.split(":")
    return {"kind": kind, "host": host, "member": member, "mouth": [float(value) for value in mouth.split(",")], "radius": float(radius)}


def entries_of(obj):
    return [entry for entry in str(obj.get(JOINTS_PROPERTY, "")).split(";") if entry]


def record(host, member, entry):
    text = entry_text(entry["kind"], host.name, member.name, entry["mouth"], entry.get("radius", 0.0))
    for obj in (host, member):
        obj[JOINTS_PROPERTY] = ";".join(entries_of(obj) + [text])


def place_key(joint):
    return (joint["kind"], tuple(round(value, MOUTH_DIGITS) for value in joint["mouth"]))


def joints_of(parts):
    sides = {}
    order = []
    for part in parts:
        for entry in entries_of(part):
            joint = parsed(entry)
            key = place_key(joint)
            if key not in sides:
                sides[key] = dict(joint)
                order.append(key)
            if joint["host"] == part.name:
                sides[key]["host"] = part.name
            if joint["member"] == part.name:
                sides[key]["member"] = part.name
    return [sides[key] for key in order]


def carry_joints(source, copy):
    entries = entries_of(source)
    if not entries:
        return {}
    moved = copy.matrix_world @ source.matrix_world.inverted()
    carried = []
    for entry in entries:
        joint = parsed(entry)
        host = copy.name if joint["host"] == source.name else joint["host"]
        member = copy.name if joint["member"] == source.name else joint["member"]
        carried.append(entry_text(joint["kind"], host, member, list(moved @ Vector(joint["mouth"])), joint["radius"]))
    copy[JOINTS_PROPERTY] = ";".join(carried)
    return {"joints_carried": len(carried)}


def wood_axis(obj):
    try:
        frame = frame_of(obj)
    except ValueError:
        return None
    return [obj.matrix_world @ Vector(point) for point in frame["path"]]


def joined_parts(obj):
    names = set()
    for entry in entries_of(obj):
        joint = parsed(entry)
        names.update((joint["host"], joint["member"]))
    for key in COMPANIONS:
        names.update(name for name in str(obj.get(key, "")).split(";") if name)
    names.discard(obj.name)
    return names


hooks.DUPLICATED.add(20, carry_joints)
hooks.PART_AXES.add(20, wood_axis)
hooks.PART_COMPANIONS.add(20, joined_parts)
