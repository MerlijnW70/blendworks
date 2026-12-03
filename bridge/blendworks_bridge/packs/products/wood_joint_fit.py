import numpy
from mathutils import Vector

from ..modelling.refusals import CONSTRAINT, GEOMETRY, refusal
from .wood_grain import frame_of, transported_frames
from .prop_checks import Solid, pair_fit
from .wood_joinery import fit_of, world_bvh

END_TOLERANCE = 0.0005
FIT_TOLERANCE = 0.0005
BREAKOUT_TOLERANCE = 0.001
MISFIT = 0.0005
PROBE = 0.002
REACH = 2.0
SQUARE_SOURCE = "a square tenon is cut from the rail's own width and a third of its thickness (Joyce, The Technique of Furniture Making, 1970)"


def mm(value):
    return round(value * 1000.0, 1)


def member_axes(member, point, axis):
    frame = frame_of(member)
    path = numpy.asarray(frame["path"], dtype=float)
    frames = transported_frames(path, frame["up"])
    local = numpy.array(member.matrix_world.inverted() @ Vector(point))
    middles = (path[:-1] + path[1:]) / 2.0
    _, side, up = frames[int(numpy.argmin(numpy.linalg.norm(middles - local, axis=1)))]
    turn = member.matrix_world.to_3x3()
    side, up = turn @ Vector(tuple(side)), turn @ Vector(tuple(up))
    side = (side - axis * side.dot(axis)).normalized()
    up = (up - axis * up.dot(axis) - side * up.dot(side)).normalized()
    return side, up


def room(tree, point, direction):
    location, _, _, distance = tree.ray_cast(point, direction, REACH)
    return distance if location is not None else None


def section(obj, point, side, up):
    tree = world_bvh(obj)
    reach = [room(tree, point, direction) for direction in (side, -side, up, -up)]
    if any(value is None for value in reach):
        return None
    return {"width": min(reach[0], reach[1]), "thickness": min(reach[2], reach[3])}


def end_point(member, end):
    path = frame_of(member)["path"]
    return member.matrix_world @ Vector(path[-1] if end == "end" else path[0])


def check_end(host, member, end, mouth, axis):
    gap = (mouth - end_point(member, end)).dot(axis)
    if gap > END_TOLERANCE:
        raise refusal(CONSTRAINT, f"{member.name}'s {end} stops {mm(gap)} mm short of {host.name}, so the tenon would hang in the air", at="member",
                      got={"gap_mm": mm(gap)}, required=f"the member's {end} at {host.name}'s face, within {mm(END_TOLERANCE)} mm",
                      hint=f"move {member.name} {mm(gap)} mm along its axis toward {host.name}, or attach its {end} to {host.name}'s face")


def no_wood(member, host, fields):
    return refusal(GEOMETRY, f"{member.name}'s axis is not inside its own wood where it meets {host.name}, so the tenon cannot be sized from it", at="member",
                   got=None, required="the member's axis inside the member at the mouth", hint=f"give {fields}, or attach the member so its end meets {host.name}")


def tenon_sizes(host, member, args, own, radius):
    if args["kind"] == "square":
        width, thickness = args.get("across_width"), args.get("across_thickness")
        if own is None and not (width and thickness):
            raise no_wood(member, host, "across_width and across_thickness")
        return {"across_width": width or own["width"] * 2.0, "across_thickness": thickness or own["thickness"] * 2.0 / 3.0}
    diameter = args.get("diameter") or (2.0 * radius if radius else None) or (2.0 * min(own.values()) if own else None)
    if diameter is None:
        raise no_wood(member, host, "diameter")
    return {"across_width": diameter, "across_thickness": diameter}


def check_inside(sizes, measured, whose, name, hint, tolerance=FIT_TOLERANCE):
    for field, half in (("across_width", measured["width"]), ("across_thickness", measured["thickness"])):
        if sizes[field] / 2.0 > half + tolerance:
            room_mm = mm(2.0 * half)
            raise refusal(CONSTRAINT, f"a {mm(sizes[field])} mm tenon {field.replace('_', ' ')} does not fit inside {whose} {name}, which is {room_mm} mm there",
                          at=field, got={field: sizes[field]}, required=f"{field} at most {room_mm} mm, inside {whose} {name}", hint=hint(field, room_mm))


def fitted_sizes(host, member, args, mouth, axis, length, radius=None):
    side, up = member_axes(member, mouth, axis)
    own = section(member, mouth - axis * PROBE, side, up)
    sizes = tenon_sizes(host, member, args, own, radius)
    given = any(args.get(field) for field in ("diameter", "across_width", "across_thickness"))
    if own is not None and given:
        check_inside(sizes, own, "the member", member.name, lambda field, room_mm: f"give {field} of at most {room_mm} mm; it runs along {member.name}'s "
                     f"{'width' if field == 'across_width' else 'thickness'}")
    inside = section(host, mouth + axis * min(length / 2.0, PROBE * 4.0), side, up)
    return sizes, side, up, breakouts(sizes, inside, own, host, member) if inside is not None else ([], [])


def runs_past(own, field, half):
    return own is not None and own["width" if field == "across_width" else "thickness"] >= half - BREAKOUT_TOLERANCE


def breakouts(sizes, room, own, host, member):
    found, housings = [], []
    for field, half in (("across_width", room["width"]), ("across_thickness", room["thickness"])):
        out = sizes[field] / 2.0 - half
        if out > BREAKOUT_TOLERANCE and runs_past(own, field, half):
            housings.append({"along": field, "open_mm": mm(out), "why": f"{member.name} runs to {host.name}'s edge, so the housing shows there as in case work"})
        elif out > BREAKOUT_TOLERANCE:
            found.append({"code": "constraint", "at": field, "got": {"breaks_out_mm": mm(out)}, "required": f"the tenon inside {host.name}, within {mm(BREAKOUT_TOLERANCE)} mm",
                          "hint": f"aim {member.name} at the middle of {host.name}'s wood (attach it), or make {field} smaller"})
    return found, housings


def misfit_warning(host, member):
    fit = fit_of(host, member)
    worst = max(fit["gap"] or 0.0, fit["penetration"])
    if worst <= MISFIT:
        return fit, None
    return fit, {"code": "constraint", "at": "member", "got": fit, "required": f"gap and penetration at most {mm(MISFIT)} mm",
                 "hint": f"{member.name} and {host.name} meet {mm(worst)} mm off where they cross; check the parts' placement"}


def zone_fit(host, member, centre, reach):
    solids = [Solid(host), Solid(member)]
    for solid in solids:
        solid.samples = solid.samples[numpy.linalg.norm(solid.samples - numpy.asarray(centre), axis=1) <= reach]
    gap, deepest = pair_fit(*solids)
    return {"gap": None if gap is None else round(gap, 6), "penetration": round(deepest, 6)}


def check_fit(host, member, zone):
    fit = zone_fit(host, member, *zone)
    if (fit["gap"] or 0.0) > MISFIT or fit["penetration"] > MISFIT:
        worst = max(fit["gap"] or 0.0, fit["penetration"])
        raise refusal(CONSTRAINT, f"the joint leaves {member.name} and {host.name} {'apart' if (fit['gap'] or 0.0) > MISFIT else 'interpenetrating'} by {mm(worst)} mm",
                      at="member", got=fit, required=f"gap and penetration at most {mm(MISFIT)} mm",
                      hint=f"place {member.name} so its end meets {host.name} (attach), or size the tenon to the parts")
    return fit
