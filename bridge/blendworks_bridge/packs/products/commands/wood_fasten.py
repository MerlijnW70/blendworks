from mathutils import Vector

from ..limits_wood import LEAST_PART_SIZE
from ....core.errors import bad_args
from ....core.limits import MAX_LENGTH
from ....core.registry import command
from ....core.schema import CREATES, names, number, ref, string, vector3
from ....core.util import require_free_name
from ..wood_build import wood_part
from ..wood_hardware import (BOLT_SOURCE, BOLTS, CLEARANCE, METALS, PILOT_SHARE, SCREW_SOURCE, SCREWS, SLOT_DEPTH_SHARE, SLOT_WIDTH_SHARE, hardware_part, head, hex_prism, shank,
                             solid_between, washer)
from ..wood_joinery import axis_hits_along, basis, box, cut, temporary
from ..wood_holes import note_bore
from ..wood_hinge import HINGES, hinge

STEEL_DENSITY = 7850.0
FACE_TOLERANCE = 0.003


def drill(ctx, part, start, axis, length, radius, label, by):
    name = f"{part.name}__{label}"
    temporary(ctx, name, solid_between(start, Vector(start) + axis * length, [(0.0, 0.0), (radius, 0.0), (radius, length), (0.0, length)], 16))
    cut(ctx, part.name, name, keep=False)
    note_bore(part, by, start, Vector(start) + axis * length, radius)


def slot(ctx, name, seat, axis, diameter, height):
    _, side, normal = basis(axis, axis.orthogonal())
    cutter = f"{name}__slot"
    temporary(ctx, cutter, box(Vector(seat) - axis * (height * (1.0 + SLOT_DEPTH_SHARE)), axis, side, normal, height * 2.0, diameter * 1.4, diameter * SLOT_WIDTH_SHARE))
    cut(ctx, name, cutter, keep=False)


@command(
    "wood_fasten",
    "Screw, bolt or hinge wood parts: pilot and clearance holes, slotted wood screws, dome-head bolts with washer and nut, or a butt hinge let into both parts.",
    {
        "name": ref(string("Name of the screw, bolt or hinge (a hinge also makes <name>_leaf, <name>_pin and its screws)."), "object", CREATES),
        "kind": string("screw: a wood screw biting into the last part; bolt: through every part, with a washer and nut; hinge: a butt hinge between the two parts, fixed part first, each leaf let into its part and screwed.", ["screw", "bolt", "hinge"], "screw"),
        "parts": names("Wood parts it passes through, head side first; for a hinge the fixed part, then the part that swings."),
        "point": vector3("Where the head sits, on the surface of the first part, in metres; for a hinge the middle of its pin, on the edge where the parts meet."),
        "direction": vector3("Driving direction, from the head into the parts; for a hinge the direction of its pin."),
        "size": string("Screw gauge (#2-#12) or bolt size (M5-M8).", list(SCREWS) + list(BOLTS), "#8"),
        "head": string("Screw head: countersunk (flush) or round (domed); bolts have a dome head.", ["countersunk", "round"], "round"),
        "length": number("Screw length in metres; default two thirds into the last part.", LEAST_PART_SIZE, MAX_LENGTH),
        "metal": string("Metal of the fastener.", list(METALS), "steel"),
        "hinge": string("Butt hinge size by its length; it brings its own screw gauge.", list(HINGES), "38mm"),
    },
    ["name", "parts", "point", "direction"],
    family="shapes",
    intents=("screw the leg ring to the legs", "bolt the back to the seat ring with a nut", "fasten the bentwood parts with screws", "hinge the lid to the box"),
    nearest=(("boolean", "to cut a hole without a fastener"),),
)
def wood_fasten(ctx, args):
    require_free_name(args["name"])
    parts = [wood_part(name) for name in args["parts"]]
    if args["kind"] == "hinge":
        if len(parts) != 2:
            raise bad_args("a hinge joins two parts: the fixed one, then the one that swings")
        return hinge(ctx, args["name"], parts[0], parts[1], args["point"], args["direction"], args["hinge"], args["metal"])
    axis = Vector(args["direction"]).normalized()
    point = Vector(args["point"])
    table = SCREWS if args["kind"] == "screw" else BOLTS
    if args["size"] not in table:
        raise bad_args(f"a {args['kind']} comes in {', '.join(table)}")
    spec = table[args["size"]]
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
            drill(ctx, part, point + axis * (start - 0.002), axis, end - start + 0.004, major / 2.0 + CLEARANCE, "clearance", args["name"])
        drill(ctx, parts[-1], point + axis * (last_in - 0.002), axis, length - last_in + 0.002, major * PILOT_SHARE / 2.0, "pilot", args["name"])
        body = shank(point, axis, length, major / 2.0)
        cap, height = head(point, axis, args["head"], spec["head"], major)
        body.append(cap)
        obj = hardware_part(ctx, args["name"], body, parts[0], args["metal"])
        slot(ctx, obj.name, point, axis, spec["head"], height)
        report = {"name": obj.name, "kind": "screw", "length": round(length, 4), "source": SCREW_SOURCE}
    else:
        through = spans[-1][1]
        for part, (start, end) in zip(parts, spans):
            drill(ctx, part, point + axis * (start - 0.002), axis, end - start + 0.004, major / 2.0 + CLEARANCE, "clearance", args["name"])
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
