import json
import math

import bpy
from mathutils import Vector

from ..modelling.refusals import GEOMETRY, refusal
from .wood_hardware import SCREWS, hardware_part, head, shank, solid_between
from .wood_holes import note_block, note_bore
from .wood_joinery import crossings, cut, fit_of, remove, temporary, world_bvh
from .wood_grain import frame_of
from .wood_joinery_records import record
from .prop_checks import Solid
from .wood_joinery_shapes import block, clean_cut, orthonormal, solid

HINGE_SOURCE = ("solid brass butt hinges: length, open width, leaf thickness, knuckle and screw gauge after common cabinet-hinge catalogues "
                "(recalled; check before relying on them); both leaves are let into their parts by their own thickness so the parts close flush")
HINGES = {
    "25mm": {"length": 0.025, "open": 0.022, "leaf": 0.0008, "knuckle": 0.0035, "screw": "#2", "screws": 2, "knuckles": 3, "screw_length": 0.0095},
    "38mm": {"length": 0.038, "open": 0.032, "leaf": 0.0012, "knuckle": 0.0045, "screw": "#4", "screws": 2, "knuckles": 3, "screw_length": 0.0127},
    "50mm": {"length": 0.05, "open": 0.038, "leaf": 0.0015, "knuckle": 0.0055, "screw": "#5", "screws": 3, "knuckles": 5, "screw_length": 0.016},
    "63mm": {"length": 0.063, "open": 0.045, "leaf": 0.0018, "knuckle": 0.0065, "screw": "#6", "screws": 3, "knuckles": 5, "screw_length": 0.019},
    "75mm": {"length": 0.075, "open": 0.05, "leaf": 0.002, "knuckle": 0.0075, "screw": "#8", "screws": 3, "knuckles": 5, "screw_length": 0.0254},
}
HINGE_PROPERTY = "wood_hinge"
CLEARANCE = 0.0003
PIN_SHARE = 0.4
SCREW_REACH = 0.6
ROUND = 24
AIR = 0.003
FACE_SNAP = 20.0


def sector(solid, point, axis, reach):
    _, side, other = orthonormal(axis)
    total = Vector()
    for k in range(ROUND):
        angle = math.tau * k / ROUND
        direction = side * math.cos(angle) + other * math.sin(angle)
        if solid.depth(Vector(point) + direction * reach) < 0.0:
            total += direction
    return total


def hinge_frame(fixed, moving, point, direction, reach):
    axis = Vector(direction).normalized()
    below, above = sector(Solid(fixed), point, axis, reach), sector(Solid(moving), point, axis, reach)
    if below.length < 1e-6 or above.length < 1e-6:
        raise refusal(GEOMETRY, f"the hinge pin at {list(point)} does not lie on the edge where {fixed.name} and {moving.name} meet", at="point", got=list(point),
                      required=f"both parts within {reach * 1000:.0f} mm around the pin", hint="put the point on the edge of the joint, where the knuckle goes")
    normal = (above.normalized() - below.normalized())
    inward = above.normalized() + below.normalized()
    if normal.length < 1e-6 or inward.length < 1e-6:
        raise refusal(GEOMETRY, "the parts do not meet along a plane through the hinge pin", at="point", got=list(point),
                      required="the pin on the outer edge of the joint", hint="put the point on the back edge of the joint")
    normal = face_aligned(moving, axis, normal.normalized())
    inward = inward - normal * inward.dot(normal)
    return axis, normal, inward.normalized()


def face_aligned(part, axis, normal):
    turn = part.matrix_world.to_3x3()
    frame = frame_of(part)
    grain = (turn @ (Vector(frame["path"][-1]) - Vector(frame["path"][0]))).normalized()
    up = turn @ Vector(frame["up"])
    faces = [face - axis * face.dot(axis) for face in (grain, up, grain.cross(up))]
    best = max((face.normalized() for face in faces if face.length > 1e-6), key=lambda face: abs(face.dot(normal)), default=None)
    if best is None or abs(best.dot(normal)) < math.cos(math.radians(FACE_SNAP)):
        return normal
    return best if best.dot(normal) > 0.0 else -best


def circle(radius):
    return [(radius * math.cos(math.tau * k / ROUND), radius * math.sin(math.tau * k / ROUND)) for k in range(ROUND)]


def knuckle(point, axis, normal, inward, radius, low, high):
    return solid(circle(radius), point, inward, normal, axis, low, high)


def leaf_object(ctx, name, spec, point, axes, side, host, metal):
    axis, normal, inward = axes
    half, count = spec["length"] / 2.0, spec["knuckles"]
    plate = block(point, (inward, axis, normal), ((0.0, spec["open"] / 2.0), (-half, half), (-spec["leaf"], 0.0) if side < 0 else (0.0, spec["leaf"])))
    obj = hardware_part(ctx, name, plate, host, metal)
    step = spec["length"] / count
    own = 0 if side < 0 else 1
    for index in range(count):
        low, high = -half + index * step, -half + (index + 1) * step
        if index % 2 == own:
            temporary(ctx, f"{name}__knuckle", knuckle(point, axis, normal, inward, spec["knuckle"] / 2.0, low, high))
            cut(ctx, name, f"{name}__knuckle", operation="union", keep=False)
        else:
            temporary(ctx, f"{name}__notch", knuckle(point, axis, normal, inward, spec["knuckle"] / 2.0 + CLEARANCE, low - CLEARANCE, high + CLEARANCE))
            clean_cut(ctx, name, f"{name}__notch", keep=False)
    return obj


def mortise(ctx, part, by, spec, point, axes, side):
    axis, normal, inward = axes
    half = spec["length"] / 2.0 + CLEARANCE
    ranges = ((-CLEARANCE, spec["open"] / 2.0 + CLEARANCE), (-half, half), (-spec["leaf"], AIR) if side < 0 else (-AIR, spec["leaf"]))
    temporary(ctx, f"{part.name}__mortise", block(point, (inward, axis, normal), ranges))
    clean_cut(ctx, part.name, f"{part.name}__mortise", keep=False)
    note_block(part, by, point, (inward, axis, normal), ranges)
    radius = spec["knuckle"] / 2.0 + CLEARANCE
    start, end = point - axis * half, point + axis * half
    temporary(ctx, f"{part.name}__knuckle", solid_between(start, end, [(0.0, 0.0), (radius, 0.0), (radius, 2.0 * half), (0.0, 2.0 * half)], ROUND))
    clean_cut(ctx, part.name, f"{part.name}__knuckle", keep=False)
    note_bore(part, by, start, end, radius)


def screws(ctx, name, leaf, part, spec, point, axes, side, metal):
    axis, normal, inward = axes
    gauge = SCREWS[spec["screw"]]
    count, half = spec["screws"], spec["length"] / 2.0
    across = spec["knuckle"] / 2.0 + (spec["open"] / 2.0 - spec["knuckle"] / 2.0) * SCREW_REACH
    drive = normal if side < 0 else -normal
    made = []
    for index in range(count):
        along = (-half + spec["length"] * (index + 0.5) / count) * 0.8
        seat = point + inward * across + axis * along
        hits = crossings(world_bvh(part), seat - drive * 0.001, -drive, 0.5)
        room = (hits[-1][0] - seat).dot(-drive) if hits else spec["screw_length"]
        length = min(spec["screw_length"], room * 0.8)
        body = shank(seat, -drive, length, gauge["major"] / 2.0)
        cap, _ = head(seat, -drive, "countersunk", gauge["head"], gauge["major"])
        body.append(cap)
        screw_name = f"{name}_screw{len(made)}" if side < 0 else f"{name}_leaf_screw{len(made)}"
        hardware_part(ctx, screw_name, body, part, metal)
        for target in (leaf, part):
            clean_cut(ctx, target.name, screw_name, keep=True)
        note_bore(part, screw_name, seat, seat - drive * length, gauge["major"] / 2.0)
        record(part, bpy.data.objects[screw_name], {"kind": "screw", "mouth": list(seat), "radius": gauge["major"] / 2.0})
        made.append(screw_name)
    return made


def hinge(ctx, name, fixed, moving, point, direction, size, metal):
    spec = HINGES[size]
    axes = hinge_frame(fixed, moving, point, direction, spec["open"] / 4.0)
    axis, normal, inward = axes
    point = Vector(point)
    for part, side, by in ((fixed, -1, name), (moving, 1, f"{name}_leaf")):
        mortise(ctx, part, by, spec, point, axes, side)
    leaf_a = leaf_object(ctx, name, spec, point, axes, -1, fixed, metal)
    leaf_b = leaf_object(ctx, f"{name}_leaf", spec, point, axes, 1, moving, metal)
    half = spec["length"] / 2.0
    pin = hardware_part(ctx, f"{name}_pin", knuckle(point, axis, normal, inward, spec["knuckle"] / 2.0 * PIN_SHARE, -half, half), fixed, metal)
    for leaf in (leaf_a, leaf_b):
        clean_cut(ctx, leaf.name, pin.name, keep=True)
        record(leaf, pin, {"kind": "pin", "mouth": list(point), "radius": spec["knuckle"] / 2.0 * PIN_SHARE})
    record(leaf_a, leaf_b, {"kind": "knuckle", "mouth": list(point), "radius": spec["knuckle"] / 2.0})
    fixed_screws = screws(ctx, name, leaf_a, fixed, spec, point, axes, -1, metal)
    moving_screws = screws(ctx, name, leaf_b, moving, spec, point, axes, 1, metal)
    for part, leaf in ((fixed, leaf_a), (moving, leaf_b)):
        record(part, leaf, {"kind": "hinge", "mouth": list(point + inward * spec["open"] / 4.0), "radius": spec["open"] / 4.0})
    turning = {"point": [round(v, 5) for v in point], "direction": [round(v, 5) for v in axis], "fixed": fixed.name, "moving": moving.name,
               "leaves": [leaf_a.name, leaf_b.name], "pin": pin.name}
    for obj in (fixed, moving, leaf_a, leaf_b):
        obj[HINGE_PROPERTY] = json.dumps(json.loads(obj.get(HINGE_PROPERTY, "[]")) + [turning])
    remove(f"{fixed.name}__knuckle")
    return {"name": name, "kind": "hinge", "size": size, "axis": turning, "screws": {"size": spec["screw"], "names": fixed_screws + moving_screws},
            "source": HINGE_SOURCE, "fit": {leaf.name: fit_of(part, leaf) for part, leaf in ((fixed, leaf_a), (moving, leaf_b))}}
