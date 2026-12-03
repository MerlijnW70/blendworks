import numpy
from mathutils import Vector

from ..materials.timber_species import species
from ..modelling.refusals import CONSTRAINT, GEOMETRY, refusal
from .wood_grain import frame_of
from .wood_joinery import cut, fit_of, remove, world_bvh
from .wood_joinery_records import record
from .wood_joinery_shapes import block, clean_cut, make, near_copy, solid, world_points
from .wood_joinery_trim import fit_end, place, plane_trim
from .wood_joint_fit import member_axes

DOVETAIL_SOURCE = ("dovetails slope 1:6 in softwood and 1:8 in hardwood; half-pins at both edges, the pins narrower than the tails in hand-cut work "
                   "(Joyce, The Technique of Furniture Making, 1970; Frid, The Tage Frid Teaches Woodworking, 1979)")
SLOPES = {"softwood": 6.0, "hardwood": 8.0}
TAIL_PITCH = 0.035
MOST_TAILS = 12
PIN_SHARE = 1.0 / 3.0
LAP_SHARE = 0.25
SEAT = 0.002
ROOM = 0.01
PROUD = 0.002
FACE_SAMPLES = 64


def default_slope(part):
    return SLOPES["softwood" if species(frame_of(part)["species"]).porosity == "conifer" else "hardwood"]


def local_spans(points, origin, axes):
    offsets = points - numpy.asarray(origin, dtype=float)
    return [offsets @ numpy.asarray(axis, dtype=float) for axis in axes]


def tail_layout(width, count, length, slope):
    pin = width / (count * (1.0 + 1.0 / PIN_SHARE))
    tail = pin / PIN_SHARE
    narrow = tail - 2.0 * length / slope
    if narrow <= pin * 0.5:
        return None
    starts = [pin / 2.0 + index * (pin + tail) for index in range(count)]
    return [(start, start + tail) for start in starts], pin, tail, narrow


def fitting_count(width, length, slope, asked):
    count = asked or max(1, min(MOST_TAILS, round(width / TAIL_PITCH)))
    while count >= 1:
        layout = tail_layout(width, count, length, slope)
        if layout is not None:
            return count, layout
        if asked:
            break
        count -= 1
    raise refusal(CONSTRAINT, f"{count or 1} tails at 1:{slope:g} do not fit across {width * 1000:.0f} mm with tails {length * 1000:.0f} mm long", at="tails",
                  got={"tails": asked}, required="tails whose narrow end stays wider than half a pin", hint="give fewer tails or a steeper slope")


def tail_outline(low, high, length, slope, far):
    spread = lambda a: (length - a) / slope
    return [(-SEAT, low + spread(-SEAT)), (far, low + spread(far)), (far, high - spread(far)), (-SEAT, high - spread(-SEAT))]


def outer_face(member, host, exit_point, normal):
    tree = world_bvh(host)
    points = world_points(member)
    normal = numpy.asarray(normal, dtype=float)
    near = points[numpy.abs((points - numpy.asarray(exit_point)) @ normal) < ROOM * 2.0]
    hits = []
    for point in near[:: max(1, len(near) // FACE_SAMPLES)]:
        location, _, _, _ = tree.ray_cast(Vector(point + normal * ROOM * 2.0), Vector(-normal), ROOM * 4.0)
        if location is not None:
            hits.append(numpy.asarray(location))
    if len(hits) < 3:
        return Vector(exit_point), Vector(normal)
    hits = numpy.asarray(hits)
    centre = hits.mean(axis=0)
    fitted = numpy.linalg.svd(hits - centre)[2][-1]
    fitted = fitted if fitted @ normal > 0.0 else -fitted
    return Vector(centre), Vector(fitted)


def dovetail(ctx, host, member, args):
    style = args.get("style") or "through"
    if style not in ("through", "half_blind"):
        raise refusal(GEOMETRY, f"a dovetail is through or half_blind, not {style}", at="style", got=style, required="through or half_blind")
    spot = place(host, member, args["end"])
    if spot["exit"] is None:
        raise refusal(GEOMETRY, f"{member.name}'s axis does not come out of {host.name}, so the corner has no far face", at="member", got=None,
                      required=f"{member.name}'s end at {host.name}'s outer face", hint="lay the boards so they overlap at the corner")
    axis, mouth, thickness = spot["axis"], spot["mouth"], spot["thickness"]
    lap = args.get("lap") if style == "half_blind" else 0.0
    if style == "half_blind":
        lap = lap if lap is not None else thickness * LAP_SHARE
        if lap >= thickness * 0.8:
            raise refusal(CONSTRAINT, f"a {lap * 1000:.1f} mm lap leaves no room for tails in {host.name}, {thickness * 1000:.1f} mm thick", at="lap",
                          got={"lap": lap}, required=f"lap under {thickness * 800:.1f} mm", hint="give a thinner lap")
        spot = fit_end(ctx, host, member, args["end"], bottom=(mouth - spot["normal"] * (thickness - lap), -spot["normal"]))
    else:
        exit_point, exit_normal = spot["exit"], spot["exit_normal"]
        spot = fit_end(ctx, host, member, args["end"], bottom=(exit_point + exit_normal * PROUD, exit_normal))
        plane_trim(ctx, member, *outer_face(member, host, exit_point, exit_normal))
    length = thickness - lap
    side, up = member_axes(member, mouth, axis)
    points = world_points(member)
    along, across, through = local_spans(points, mouth, (axis, side, up))
    inside = (along > -ROOM) & (along < thickness + ROOM)
    s_lo, s_hi = float(across[inside].min()), float(across[inside].max())
    u_lo, u_hi = float(through[inside].min()), float(through[inside].max())
    host_u = float(numpy.mean(local_spans(world_points(host), mouth, (up,))[0]))
    u_range = (u_lo - ROOM, u_hi) if host_u > (u_lo + u_hi) / 2.0 else (u_lo, u_hi + ROOM)
    slope = args.get("slope") or default_slope(member)
    count, (tails, pin, tail, narrow) = fitting_count(s_hi - s_lo, length, slope, args.get("tails"))
    far = length + (ROOM if style == "through" else 0.0)
    names = []
    for index, (low, high) in enumerate(tails):
        name = f"{member.name}__tail{index}"
        make(ctx, name, solid(tail_outline(s_lo + low, s_lo + high, length, slope, far), mouth, axis, side, up, *u_range))
        names.append(name)
    for name in names[1:]:
        cut(ctx, names[0], name, operation="union", keep=False)
    tails_name = names[0]
    zone = block(mouth, (axis, side, up), ((-ROOM, thickness + ROOM), (s_lo - ROOM, s_hi + ROOM), (u_lo - ROOM, u_hi + ROOM)))
    waste = near_copy(ctx, [host], f"{member.name}__waste", zone)
    if waste is not None:
        cut(ctx, waste, tails_name, keep=True)
        clean_cut(ctx, member.name, waste, keep=False)
    clean_cut(ctx, host.name, tails_name, keep=False)
    remove(f"{member.name}__waste_zone")
    centre = mouth + axis * (length / 2.0) + side * ((s_lo + s_hi) / 2.0)
    record(host, member, {"kind": "dovetail", "mouth": list(centre), "radius": (s_hi - s_lo) / 2.0})
    return {"style": style, "tails": count, "slope": f"1:{slope:g}", "tail_length": round(length, 4), "lap": round(lap, 4),
            "pin_narrow": round(pin, 4), "tail_wide": round(tail, 4), "tail_narrow": round(narrow, 4), "moved": spot["moved"],
            "source": DOVETAIL_SOURCE, "fit": fit_of(host, member)}
