import bpy
import numpy
from mathutils import Vector

from ..modelling.refusals import CONSTRAINT, GEOMETRY, refusal
from .wood_joinery import crossings, cut, duplicate, fit_of, remove, world_bvh
from .wood_joinery_records import joined_parts, record
from .wood_joinery_shapes import block, centre_of, clean_cut, grain_of, make, near_copy, up_of, world_points
from .wood_joinery_trim import extend, fit_end, place, plane_trim
from .wood_joint_fit import member_axes

HOUSING_SOURCE = "a housing (dado) is cut a third of the side's thickness deep, through or stopped about 10 mm short of the front edge (Joyce, The Technique of Furniture Making, 1970)"
GROOVE_SOURCE = ("a panel sits in a groove or rebate about 10 mm deep, at most two fifths of the frame across it, and stops short of the bottom so it can move "
                 "across its grain with the seasons, 1.5-3 mm a side (Hoadley, Understanding Wood, 2000)")
HOUSING_SHARE = 1.0 / 3.0
GROOVE_SHARE = 0.4
GROOVE_DEPTH = 0.01
STOP = 0.01
MATE_REACH = 0.06
FLOAT = 0.002
ROOM = 0.01
SEAT = 0.002
STATIONS = 9
SAME_FACE = 1e-4


def spans_in(points, origin, axes):
    offsets = points - numpy.asarray(origin, dtype=float)
    return [offsets @ numpy.asarray(axis, dtype=float) for axis in axes]


def housing_frame(spot, member):
    depth_axis = -Vector(spot["normal"])
    side, _ = member_axes(member, spot["mouth"], spot["axis"])
    side = (side - depth_axis * side.dot(depth_axis)).normalized()
    return depth_axis, side, depth_axis.cross(side).normalized()


def housing(ctx, host, member, args):
    style = args.get("style") or "through"
    if style not in ("through", "stopped"):
        raise refusal(GEOMETRY, f"a housing is through or stopped, not {style}", at="style", got=style, required="through or stopped")
    spot = place(host, member, args["end"])
    if spot["thickness"] is None:
        raise refusal(GEOMETRY, f"{member.name}'s axis does not come out of {host.name}", at="member", got=None, required="a host with a far face")
    depth = args.get("depth") or spot["thickness"] * HOUSING_SHARE
    if depth > spot["thickness"] * 0.6:
        raise refusal(CONSTRAINT, f"a {depth * 1000:.1f} mm housing weakens {host.name}, {spot['thickness'] * 1000:.1f} mm thick, too much", at="depth",
                      got={"depth": depth}, required=f"at most {spot['thickness'] * 600:.1f} mm", hint="housings are about a third of the side's thickness")
    mouth = spot["mouth"]
    fit_end(ctx, host, member, args["end"], bottom=(mouth - spot["normal"] * depth, -spot["normal"]))
    inward, side, other = housing_frame(spot, member)
    along, across, through = spans_in(world_points(member), mouth, (inward, side, other))
    inside = (along > -ROOM) & (along < depth + ROOM)
    s_lo, s_hi, u_lo, u_hi = float(across[inside].min()), float(across[inside].max()), float(through[inside].min()), float(through[inside].max())
    h_along, h_across, _ = spans_in(world_points(host), mouth, (inward, side, other))
    near = (h_along > -ROOM) & (h_along < spot["thickness"] + ROOM)
    host_lo, host_hi = float(h_across[near].min()), float(h_across[near].max())
    zone = block(mouth, (inward, side, other), ((-ROOM, depth + ROOM), (s_lo - ROOM, s_hi + ROOM), (u_lo - ROOM, u_hi + ROOM)))
    report = {"style": style, "depth": round(depth, 4), "source": HOUSING_SOURCE}
    if style == "stopped":
        toward = Vector(args.get("stop_toward") or (0.0, -1.0, 0.0))
        front = 1.0 if toward.dot(side) >= 0.0 else -1.0
        stop = args.get("stop") if args.get("stop") is not None else STOP
        edge = host_hi if front > 0 else host_lo
        line = edge - front * stop
        reach = (s_hi + ROOM) if front > 0 else (s_lo - ROOM)
        if (s_hi - line) * front > 0 or (s_lo - line) * front > 0:
            notch_zone = block(mouth, (inward, side, other), ((-ROOM, depth + ROOM), tuple(sorted((line, reach))), (u_lo - ROOM, u_hi + ROOM)))
            notch = near_copy(ctx, [host], f"{member.name}__notch", notch_zone)
            if notch is not None:
                clean_cut(ctx, member.name, notch, keep=False)
        report.update({"stop": round(stop, 4), "front": [round(v, 4) for v in side * front]})
    cutter = duplicate(ctx, member, f"{member.name}__housing")
    make(ctx, f"{member.name}__housing_zone", zone)
    cut(ctx, cutter.name, f"{member.name}__housing_zone", operation="intersect", keep=False)
    if style == "through":
        for low, high in ((host_lo - ROOM, s_lo + SEAT), (s_hi - SEAT, host_hi + ROOM)):
            if high > low:
                make(ctx, f"{member.name}__run", block(mouth, (inward, side, other), ((-ROOM, depth), (low, high), (u_lo, u_hi))))
                cut(ctx, cutter.name, f"{member.name}__run", operation="union", keep=False)
    clean_cut(ctx, host.name, cutter.name, keep=False)
    remove(f"{member.name}__notch_zone")
    volume = {"origin": list(mouth), "axes": [list(inward), list(side), list(other)], "ranges": [[0.0, depth], [s_lo, s_hi], [u_lo, u_hi]], "radius": 0.0}
    record(host, member, {"kind": "housing", "mouth": list(mouth + inward * (depth / 2.0) + side * ((s_lo + s_hi) / 2.0)), "radius": (s_hi - s_lo) / 2.0, "volume": volume})
    report["fit"] = fit_of(host, member)
    return report


def panel_frame(host, boards):
    grain = grain_of(host)
    normal = up_of(boards[0])
    if abs(normal.dot(grain)) > 0.3:
        raise refusal(GEOMETRY, f"{boards[0].name} does not lie along {host.name}: a groove runs along the host's grain in the panel's plane", at="member",
                      got={"tilt": round(abs(normal.dot(grain)), 3)}, required="the panel's face parallel to the host's grain", hint="turn the panel so its edge runs along the host")
    normal = (normal - grain * normal.dot(grain)).normalized()
    inward = normal.cross(grain).normalized()
    if (centre_of([host]) - centre_of(boards)).dot(inward) < 0.0:
        inward = -inward
    return inward, normal, grain


def groove(ctx, host, boards, args, kind):
    inward, normal, grain = panel_frame(host, boards)
    centre, host_centre = centre_of(boards), centre_of([host])
    origin = centre + grain * (host_centre - centre).dot(grain)
    points = numpy.concatenate([world_points(board) for board in boards])
    levels = host_levels(host, points, origin, inward, grain)
    if levels is None:
        raise refusal(GEOMETRY, f"the panel's plane does not cross {host.name}", at="member", got=None, required="the panel's edge laid into the host")
    mouth = origin + inward * levels[0]
    thickness = levels[1] - levels[0]
    p_in, p_normal, p_grain = spans_in(points, mouth, (inward, normal, grain))
    edge = (p_in > -0.05) & (p_in < thickness + ROOM)
    if not edge.any():
        raise refusal(GEOMETRY, f"the panel's edge does not reach {host.name}: it stops {float(-p_in.max()) * 1000:.1f} mm short of the face the {kind} is cut in",
                      at="member", got={"short_mm": round(float(-p_in.max()) * 1000, 1)}, required="the panel's edge within 50 mm of the host",
                      hint="move the panel up to the host before cutting the groove")
    n_lo, n_hi = float(p_normal[edge].min()), float(p_normal[edge].max())
    depth = args.get("depth") or min(thickness * GROOVE_SHARE, GROOVE_DEPTH)
    gap = args.get("gap") if args.get("gap") is not None else min(FLOAT, depth / 2.0)
    if depth >= thickness * 0.75 or gap >= depth:
        raise refusal(CONSTRAINT, f"a {depth * 1000:.1f} mm {kind} with {gap * 1000:.1f} mm float does not fit {host.name}, {thickness * 1000:.1f} mm thick", at="depth",
                      got={"depth": depth, "gap": gap}, required="depth under three quarters of the host, float under the depth", hint="give a smaller depth or gap")
    width = args.get("width") or (n_hi - n_lo)
    middle = (n_lo + n_hi) / 2.0
    h_in, h_normal, h_grain = spans_in(world_points(host), mouth, (inward, normal, grain))
    stop = args.get("stop")
    if stop:
        g_range = (float(h_grain.min()) + stop, float(h_grain.max()) - stop)
    else:
        line = mouth + inward * (depth / 2.0) + normal * middle
        g_range = hidden_run(host, line, grain, float(h_grain.min()), float(h_grain.max()))
    if kind == "rebate":
        lo, hi = float(h_normal.min()), float(h_normal.max())
        n_range = (middle - width / 2.0, hi + ROOM) if hi - middle < middle - lo else (lo - ROOM, middle + width / 2.0)
    else:
        n_range = (middle - width / 2.0, middle + width / 2.0)
    for board in boards:
        b_in = spans_in(world_points(board), mouth, (inward,))[0]
        extend(ctx, board, mouth + inward * float(b_in.max()), inward, max(0.0, depth - float(b_in.max())) + ROOM)
        plane_trim(ctx, board, mouth + inward * (depth - gap), inward)
        for name in sorted(joined_parts(board) - {host.name}):
            other = bpy.data.objects.get(name)
            if other is not None and other.type == "MESH":
                clean_cut(ctx, board.name, other.name, keep=True)
    cutter = f"{host.name}__{kind}"
    make(ctx, cutter, block(mouth, (inward, normal, grain), ((-ROOM, depth), n_range, g_range)))
    zone = block(mouth, (inward, normal, grain), ((-ROOM, thickness + ROOM), (n_lo - ROOM, n_hi + ROOM), (float(h_grain.min()) - ROOM, float(h_grain.max()) + ROOM)))
    waste = near_copy(ctx, [host], f"{boards[0].name}__waste", zone)
    if waste is not None:
        cut(ctx, waste, cutter, keep=True)
        for board in boards:
            clean_cut(ctx, board.name, waste, keep=True)
        remove(waste)
    clean_cut(ctx, host.name, cutter, keep=False)
    remove(f"{boards[0].name}__waste_zone")
    volume = {"origin": list(mouth), "axes": [list(inward), list(normal), list(grain)], "ranges": [[0.0, depth], list(n_range), list(g_range)], "radius": 0.0}
    for board in boards:
        record(host, board, {"kind": kind, "mouth": list(mouth + inward * (depth / 2.0) + normal * middle), "radius": width / 2.0, "volume": volume})
    return {"depth": round(depth, 4), "width": round(width, 4), "float": round(gap, 4), "panel": [board.name for board in boards], "source": GROOVE_SOURCE,
            "fit": [dict(fit_of(host, board), member=board.name) for board in boards]}


def host_levels(host, points, origin, inward, grain):
    along = spans_in(points, origin, (grain,))[0]
    h_along = spans_in(world_points(host), origin, (grain,))[0]
    low, high = max(float(along.min()), float(h_along.min())), min(float(along.max()), float(h_along.max()))
    tree = world_bvh(host)
    stations = sorted([0.0, *numpy.linspace(low, high, STATIONS)], key=abs) if high > low else [0.0]
    levels = []
    for station in stations:
        hits = crossings(tree, origin + grain * float(station) - inward * 2.0, inward, 4.0)
        if len(hits) >= 2:
            levels.append(tuple(float((hit[0] - origin).dot(inward)) for hit in hits[:2]))
    if not levels:
        return None
    face = min(near for near, _ in levels)
    return next(level for level in levels if level[0] <= face + SAME_FACE)


def hidden_run(host, line, grain, low, high):
    return tuple(end + inward * covered(host, line, grain, end, inward) for end, inward in ((low, 1.0), (high, -1.0)))


def covered(host, line, grain, end, inward):
    reach = STOP
    for name in sorted(joined_parts(host)):
        other = bpy.data.objects.get(name)
        if other is None or other.type != "MESH":
            continue
        along = spans_in(world_points(other), line, (grain,))[0]
        near = along[numpy.abs(along - end) < MATE_REACH]
        if len(near):
            reach = max(reach, float(numpy.abs(near - end).max()) + SEAT)
    return reach
