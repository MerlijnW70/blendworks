import json

import bpy
from mathutils import Vector

from ..limits_wood import LEAST_PART_SIZE
from ....core.errors import bad_args
from ....core.limits import MAX_LENGTH
from ....core.registry import command
from ....core.schema import CREATES, names, number, ref, string, vector3
from ....core.util import require_free_name
from ..prop_build import run
from ..wood_bark import HARDWARE_PROPERTY
from ..wood_build import wood_part
from ..wood_grain import FRAME_PROPERTY, frame_of
from ..wood_hardware import (BOLT_SOURCE, BOLTS, CLEARANCE, METALS, PILOT_SHARE, SCREW_SOURCE, SCREWS, SLOT_DEPTH_SHARE, SLOT_WIDTH_SHARE, head, hex_prism, shank,
                             solid_between, washer)
from ..wood_joinery import axis_hits_along, basis, box, cut, temporary

STEEL_DENSITY = 7850.0
FACE_TOLERANCE = 0.003
SEAT_REACH = 0.012


def metal_material(metal):
    name = f"hardware_{metal}"
    if name not in bpy.data.materials:
        run(None, "material_procedural", name=name, **METALS[metal])
    return bpy.data.materials[name]


def hardware_part(ctx, name, data, host, metal):
    obj = temporary(ctx, name, data)
    frame = dict(frame_of(host), hardware=metal)
    frame.pop("log", None)
    obj[FRAME_PROPERTY] = json.dumps(frame)
    obj.data.materials.clear()
    obj.data.materials.append(metal_material(metal))
    links = [n for n in str(host.get(HARDWARE_PROPERTY, "")).split(";") if n]
    host[HARDWARE_PROPERTY] = ";".join(links + [name])
    return obj


def drill(ctx, part, start, axis, length, radius, label):
    name = f"{part.name}__{label}"
    temporary(ctx, name, solid_between(start, Vector(start) + axis * length, [(0.0, 0.0), (radius, 0.0), (radius, length), (0.0, length)], 16))
    cut(ctx, part.name, name, keep=False)


def slot(ctx, name, seat, axis, diameter, height):
    _, side, normal = basis(axis, axis.orthogonal())
    cutter = f"{name}__slot"
    temporary(ctx, cutter, box(Vector(seat) - axis * (height * (1.0 + SLOT_DEPTH_SHARE)), axis, side, normal, height * 2.0, diameter * 1.4, diameter * SLOT_WIDTH_SHARE))
    cut(ctx, name, cutter, keep=False)


def head_on_surface(parts, point, axis):
    back = 0.0
    for part in parts:
        hits = axis_hits_along(part, point - axis * SEAT_REACH, axis, 1.0)
        depths = sorted((hit - point).dot(axis) for hit in hits)
        if len(depths) >= 2 and -SEAT_REACH <= depths[0] < -FACE_TOLERANCE and depths[1] > 0.0:
            back = min(back, depths[0])
    return point + axis * back


@command(
    "wood_fasten",
    "Screw or bolt wood parts together along an axis: drill pilot and clearance holes, countersink, set a slotted wood screw or a dome-head bolt with washer and nut.",
    {
        "name": ref(string("Name of the screw or bolt."), "object", CREATES),
        "kind": string("screw: a wood screw biting into the last part; bolt: through every part, with a washer and nut.", ["screw", "bolt"], "screw"),
        "parts": names("Wood parts it passes through, head side first."),
        "point": vector3("Where the head sits, on the surface of the first part, in metres."),
        "direction": vector3("Driving direction, from the head into the parts."),
        "size": string("Screw gauge (#6-#12) or bolt size (M5-M8).", list(SCREWS) + list(BOLTS), "#8"),
        "head": string("Screw head: countersunk (flush) or round (domed); bolts have a dome head.", ["countersunk", "round"], "round"),
        "length": number("Screw length in metres; default two thirds into the last part.", LEAST_PART_SIZE, MAX_LENGTH),
        "metal": string("Metal of the fastener.", list(METALS), "steel"),
    },
    ["name", "parts", "point", "direction"],
    family="shapes",
    intents=("screw the leg ring to the legs", "bolt the back to the seat ring with a nut", "fasten the bentwood parts with screws"),
    nearest=(("boolean", "to cut a hole without a fastener"),),
)
def wood_fasten(ctx, args):
    require_free_name(args["name"])
    parts = [wood_part(name) for name in args["parts"]]
    axis = Vector(args["direction"]).normalized()
    point = Vector(args["point"])
    table = SCREWS if args["kind"] == "screw" else BOLTS
    if args["size"] not in table:
        raise bad_args(f"a {args['kind']} comes in {', '.join(table)}")
    spec = table[args["size"]]
    point = head_on_surface(parts, point, axis)
    spans = []
    for part in parts:
        hits = axis_hits_along(part, point - axis * 0.05, axis, 1.0)
        if len(hits) < 2:
            raise bad_args(f"the axis from {list(point)} does not pass through {part.name}")
        depths = sorted((hit - point).dot(axis) for hit in hits)
        ahead = [d for d in depths if d >= -FACE_TOLERANCE]
        if len(ahead) < 2:
            raise bad_args(f"{part.name} lies behind the head at {list(point)}")
        spans.append((ahead[0], ahead[1]))
    major = spec["major"]
    if args["kind"] == "screw":
        last_in, last_out = spans[-1]
        length = args.get("length") or last_in + (last_out - last_in) * 0.67
        if length > last_out - 0.002:
            raise bad_args(f"a {length * 1000:.0f} mm screw comes out of {parts[-1].name}; use a shorter one")
        for part, (start, end) in zip(parts[:-1], spans[:-1]):
            drill(ctx, part, point + axis * (start - 0.002), axis, end - start + 0.004, major / 2.0 + CLEARANCE, "clearance")
        drill(ctx, parts[-1], point + axis * (last_in - 0.002), axis, length - last_in + 0.002, major * PILOT_SHARE / 2.0, "pilot")
        body = shank(point, axis, length, major / 2.0)
        cap, height = head(point, axis, args["head"], spec["head"], major)
        body.append(cap)
        obj = hardware_part(ctx, args["name"], body, parts[0], args["metal"])
        slot(ctx, obj.name, point, axis, spec["head"], height)
        report = {"name": obj.name, "kind": "screw", "length": round(length, 4), "source": SCREW_SOURCE}
    else:
        through = spans[-1][1]
        for part, (start, end) in zip(parts, spans):
            drill(ctx, part, point + axis * (start - 0.002), axis, end - start + 0.004, major / 2.0 + CLEARANCE, "clearance")
        tail = through + spec["washer_height"] + spec["nut_height"] + major * 0.6
        body = shank(point, axis, tail, major / 2.0)
        cap, height = head(point, axis, "round", spec["head"], major)
        body.append(cap)
        obj = hardware_part(ctx, args["name"], body, parts[0], args["metal"])
        seat = point + axis * through
        hardware_part(ctx, f"{args['name']}_washer", washer(seat, axis, spec["washer"] / 2.0, spec["washer_height"]), parts[-1], args["metal"])
        hardware_part(ctx, f"{args['name']}_nut", hex_prism(seat + axis * spec["washer_height"], axis, spec["nut"], spec["nut_height"]), parts[-1], args["metal"])
        report = {"name": obj.name, "kind": "bolt", "grip": round(through, 4), "nut": f"{args['name']}_nut", "source": BOLT_SOURCE}
    report.update({"size": args["size"], "parts": [part.name for part in parts], "mass": round(STEEL_DENSITY * 3.1416 * (major / 2.0) ** 2 * report.get("length", report.get("grip", 0.0)), 5)})
    return report
