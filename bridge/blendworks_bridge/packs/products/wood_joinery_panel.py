import bpy
import numpy
from mathutils import Vector

from ..modelling.refusals import CONSTRAINT, GEOMETRY, refusal
from .wood_build import new_part
from .wood_grain import frame_of, new_frame
from .wood_joinery import crossings, cut, fit_of, remove, world_bvh
from .wood_joinery_records import entries_of, parsed, record
from .wood_joinery_shapes import block, centre_of, clean_cut, end_axis, grain_of, make, near_copy, solid, up_of, world_points
from .wood_joinery_trim import extend, place, plane_trim
from .wood_sections import shaped

EDGE_SOURCE = ("boards are edge-jointed straight and glued into a panel, plain, tongued and grooved (tongue a third of the thickness) or with a loose "
               "cross-grain spline in matching grooves (Joyce, The Technique of Furniture Making, 1970)")
BREADBOARD_SOURCE = ("a breadboard end takes a short stopped tongue along the panel's end with longer tenons, pegged; the outer peg holes in the tenons "
                     "are slotted so the panel can move across its grain (Rogowski, Fine Woodworking; Hoadley, Understanding Wood, 2000)")
MOVEMENT_SOURCE = "seasonal movement across the grain about 1.2 % of the width: a tangential change of about 0.3 % per 1 % moisture over a 4 % swing (Wood Handbook, FPL-GTR-282, ch. 13)"
MOVEMENT = 0.012
TONGUE_SHARE = 1.0 / 3.0
SPLINE_SHARE = 0.5
BREADBOARD_SHARE = 0.6
HAUNCH_SHARE = 1.0 / 3.0
TENON_SPACING = 0.3
TENON_WIDTH = 0.05
PEG = 0.0095
STOP = 0.012
SEAT = 0.003
ROOM = 0.01
EDGE_BIN = 0.016
JOINTING = 0.0015


def glued(part):
    found, queue = [part], [part]
    while queue:
        current = queue.pop()
        for entry in entries_of(current):
            joint = parsed(entry)
            if joint["kind"] != "edge":
                continue
            for name in (joint["host"], joint["member"]):
                other = bpy.data.objects.get(name)
                if other is not None and other not in found:
                    found.append(other)
                    queue.append(other)
    return found


def spans_in(points, origin, axes):
    offsets = points - numpy.asarray(origin, dtype=float)
    return [offsets @ numpy.asarray(axis, dtype=float) for axis in axes]


def edge_frame(host, member):
    grain = grain_of(member)
    if abs(grain.dot(grain_of(host))) < 0.95:
        raise refusal(GEOMETRY, f"{member.name} and {host.name} do not run side by side: edge-glued boards share their grain", at="member",
                      got={"grain_angle_cos": round(abs(grain.dot(grain_of(host))), 3)}, required="parallel grain", hint="lay the boards edge to edge, grain the same way")
    normal = up_of(member)
    across = normal.cross(grain).normalized()
    if (centre_of([host]) - centre_of([member])).dot(across) < 0.0:
        across = -across
    return across, normal, grain


def wood_piece(ctx, name, data, start, end, up, species_name, width, thickness):
    frame = new_frame([Vector(start), Vector(end)], Vector(up), species_name, "riven", width, thickness, sum(map(ord, name)) % 1000)
    frame["section"] = {"kind": "board", "shape": "rect", "width": width, "thickness": thickness, "edge": 0.0003}
    return new_part(ctx, name, data if data is not None else shaped(frame), frame)


def edge(ctx, host, member, args):
    style = args.get("style") or "plain"
    if style not in ("plain", "tongue", "spline"):
        raise refusal(GEOMETRY, f"an edge joint is plain, tongue or spline, not {style}", at="style", got=style, required="plain, tongue or spline")
    across, normal, grain = edge_frame(host, member)
    origin = centre_of([member])
    m_across, m_normal, m_grain = spans_in(world_points(member), origin, (across, normal, grain))
    h_across, _, h_grain = spans_in(world_points(host), origin, (across, normal, grain))
    member_edge, host_edge = float(m_across.max()), float(h_across.min())
    if host_edge < float(m_across.min()) + (member_edge - float(m_across.min())) * 0.5:
        raise refusal(CONSTRAINT, f"{host.name} overlaps {member.name} by more than half its width", at="member", got={"overlap_mm": round((member_edge - host_edge) * 1000, 1)},
                      required="the boards laid edge to edge", hint="move the boards apart to meet at their edges")
    thickness = float(m_normal.max() - m_normal.min())
    middle = float(m_normal.max() + m_normal.min()) / 2.0
    tongue = thickness * TONGUE_SHARE
    host_edge = jointed_line(host, origin, (across, normal, grain))
    plane_trim(ctx, host, origin + across * host_edge, -across)
    extend(ctx, member, origin + across * member_edge, across, max(0.0, host_edge - member_edge) + SEAT)
    plane_trim(ctx, member, origin + across * host_edge, across)
    g_lo, g_hi = max(float(m_grain.min()), float(h_grain.min())), min(float(m_grain.max()), float(h_grain.max()))
    line = origin + across * host_edge
    report = {"style": style, "source": EDGE_SOURCE, "panel": []}
    if style == "tongue":
        make(ctx, f"{member.name}__tongue", block(origin, (across, normal, grain), ((host_edge - SEAT, host_edge + tongue), (middle - tongue / 2.0, middle + tongue / 2.0), (g_lo, g_hi))))
        clean_cut(ctx, host.name, f"{member.name}__tongue", keep=True)
        clean_cut(ctx, member.name, f"{member.name}__tongue", operation="union", keep=False)
        report["tongue"] = {"thickness": round(tongue, 4), "length": round(tongue, 4)}
    if style == "spline":
        reach = thickness * SPLINE_SHARE
        name = f"{member.name}_{host.name}_spline"
        data = block(origin, (across, normal, grain), ((host_edge - reach, host_edge + reach), (middle - tongue / 2.0, middle + tongue / 2.0), (g_lo + STOP, g_hi - STOP)))
        start, end = line + normal * middle - across * reach + grain * ((g_lo + g_hi) / 2.0), line + normal * middle + across * reach + grain * ((g_lo + g_hi) / 2.0)
        spline = wood_piece(ctx, name, data, start, end, normal, frame_of(member)["species"], g_hi - g_lo - 2.0 * STOP, tongue)
        for board in (host, member):
            clean_cut(ctx, board.name, spline.name, keep=True)
            record(board, spline, {"kind": "spline", "mouth": list(line + normal * middle + grain * ((g_lo + g_hi) / 2.0)), "radius": 0.0})
        report["spline"] = {"name": spline.name, "thickness": round(tongue, 4), "width": round(reach * 2.0, 4)}
    record(host, member, {"kind": "edge", "mouth": list(line + normal * middle + grain * ((g_lo + g_hi) / 2.0)), "radius": 0.0})
    panel = glued(member)
    flatten_faces(ctx, panel, origin, normal, grain)
    flatten_panel(ctx, panel, origin, grain, JOINTING)
    report["panel"] = [part.name for part in panel]
    report["fit"] = fit_of(host, member)
    return report


def tenon_centres(low, high, count, width):
    if count == 1:
        return [(low + high) / 2.0]
    return [low + width / 2.0 + index * (high - low - width) / (count - 1) for index in range(count)]


def breadboard(ctx, host, member, args):
    boards = glued(member)
    spot = place(host, member, args["end"])
    if spot["thickness"] is None:
        raise refusal(GEOMETRY, f"{member.name}'s axis does not come out of {host.name}", at="member", got=None, required="the breadboard across the panel's end")
    axis, mouth = spot["axis"], spot["mouth"]
    normal = up_of(member)
    normal = (normal - axis * normal.dot(axis)).normalized()
    side = normal.cross(axis).normalized()
    points = numpy.concatenate([world_points(board) for board in boards])
    p_along, p_side, p_normal = spans_in(points, mouth, (axis, side, normal))
    near = p_along > -0.1
    s_lo, s_hi = float(p_side[near].min()), float(p_side[near].max())
    n_lo, n_hi = float(p_normal[near].min()), float(p_normal[near].max())
    middle, thickness = (n_lo + n_hi) / 2.0, n_hi - n_lo
    length = args.get("depth") or spot["thickness"] * BREADBOARD_SHARE
    if length > spot["thickness"] - 0.006:
        raise refusal(CONSTRAINT, f"{length * 1000:.0f} mm tenons break out of {host.name}, {spot['thickness'] * 1000:.0f} mm wide", at="depth",
                      got={"depth": length}, required=f"under {(spot['thickness'] - 0.006) * 1000:.0f} mm", hint="give shorter tenons")
    stop = args.get("stop") if args.get("stop") is not None else STOP
    tongue = thickness * TONGUE_SHARE
    count = args.get("tenons") or max(2, round((s_hi - s_lo) / TENON_SPACING))
    width = min(TENON_WIDTH, (s_hi - s_lo - 2.0 * stop) / (2.0 * count))
    centres = tenon_centres(s_lo + stop, s_hi - stop, count, width)
    axes = (axis, side, normal)
    pieces = [block(mouth, axes, ((-SEAT, length * HAUNCH_SHARE), (s_lo + stop, s_hi - stop), (middle - tongue / 2.0, middle + tongue / 2.0)))]
    pieces += [block(mouth, axes, ((-SEAT, length), (c - width / 2.0, c + width / 2.0), (middle - tongue / 2.0, middle + tongue / 2.0))) for c in centres]
    key = f"{member.name}__tongue"
    make(ctx, key, pieces[0])
    for index, piece in enumerate(pieces[1:]):
        make(ctx, f"{key}{index}", piece)
        cut(ctx, key, f"{key}{index}", operation="union", keep=False)
    for board in boards:
        end_point, direction = end_axis(board, args["end"]) if board is member else nearest_end(board, mouth, axis)
        extend(ctx, board, end_point, axis, max(0.0, (mouth - end_point).dot(axis)) + length + SEAT)
    zone = block(mouth, axes, ((-ROOM, spot["thickness"] + ROOM), (s_lo - ROOM, s_hi + ROOM), (n_lo - ROOM, n_hi + ROOM)))
    waste = near_copy(ctx, [host], f"{member.name}__waste", zone)
    make(ctx, f"{member.name}__past", block(mouth, axes, ((length + SEAT, 2.0), (s_lo - 1.0, s_hi + 1.0), (n_lo - 1.0, n_hi + 1.0))))
    if waste is not None:
        cut(ctx, waste, f"{member.name}__past", operation="union", keep=False)
        cut(ctx, waste, key, keep=True)
        for board in boards:
            clean_cut(ctx, board.name, waste, keep=True)
        remove(waste)
    clean_cut(ctx, host.name, key, keep=False)
    pegs = [peg(ctx, host, boards, mouth, axes, c, length, (s_lo + s_hi) / 2.0, args, index) for index, c in enumerate(centres)]
    for board in boards:
        record(host, board, {"kind": "breadboard", "mouth": list(mouth + side * ((s_lo + s_hi) / 2.0) + normal * middle), "radius": 0.0})
    return {"panel": [board.name for board in boards], "tenons": count, "tenon_length": round(length, 4), "haunch": round(length * HAUNCH_SHARE, 4),
            "tongue_thickness": round(tongue, 4), "stop": round(stop, 4), "pegs": pegs, "sources": [BREADBOARD_SOURCE, MOVEMENT_SOURCE],
            "fit": [dict(fit_of(host, board), member=board.name) for board in boards]}


def nearest_end(board, point, axis):
    ends = [end_axis(board, end) for end in ("start", "end")]
    return max(ends, key=lambda item: item[1].dot(axis))


def peg(ctx, host, boards, mouth, axes, centre, length, middle, args, index):
    axis, side, normal = axes
    spot = mouth + axis * (length / 2.0) + side * centre
    hits = crossings(world_bvh(host), spot - normal * 1.0, normal, 2.0)
    if len(hits) < 2:
        raise refusal(GEOMETRY, f"a peg at {list(spot)} does not pass through {host.name}", at="member", got=None, required="the tenons inside the breadboard")
    start, end = hits[0][0], hits[-1][0]
    diameter = min(PEG, (length / 2.0))
    name = f"{host.name}_peg{index}"
    data_frame = new_frame([start, end], side, args.get("wedge_species", "oak"), "riven", diameter, diameter, index)
    data_frame["section"] = {"kind": "turned", "diameter": diameter, "stations": [[0.0, 1.0], [1.0, 1.0]], "seed": index, "width": diameter, "thickness": diameter}
    pin = new_part(ctx, name, shaped(data_frame), data_frame)
    movement = abs(centre - middle) * MOVEMENT
    reach = (end - start).length
    for board in [board for board in boards if holds(board, spot, side)]:
        if movement > 0.0005:
            make(ctx, f"{name}__slot", block(spot - side * (diameter / 2.0 + movement / 2.0), (side, axis, normal),
                                             ((0.0, diameter + movement), (-diameter / 2.0, diameter / 2.0), (-reach, reach))))
            clean_cut(ctx, board.name, f"{name}__slot", keep=False)
        else:
            clean_cut(ctx, board.name, pin.name, keep=True)
        record(board, pin, {"kind": "peg", "mouth": list(spot), "radius": diameter / 2.0})
    clean_cut(ctx, host.name, pin.name, keep=True)
    record(host, pin, {"kind": "peg", "mouth": list(spot), "radius": diameter / 2.0})
    return {"name": name, "diameter": round(diameter, 4), "slot": round(movement, 4)}


def jointed_line(host, origin, axes):
    across, _, grain = spans_in(world_points(host), origin, axes)
    facing = across < float(across.mean())
    bins = numpy.floor((grain - grain.min()) / EDGE_BIN).astype(int)
    deepest = max(float(across[facing & (bins == index)].min()) for index in sorted(set(bins[facing].tolist())))
    return deepest + JOINTING


def holds(board, point, side):
    across = spans_in(world_points(board), point, (side,))[0]
    return float(across.min()) < 0.0 < float(across.max())


def flatten_panel(ctx, boards, origin, normal, inset):
    faces = [spans_in(world_points(board), origin, (normal,))[0] for board in boards]
    top, bottom = min(float(face.max()) for face in faces) - inset, max(float(face.min()) for face in faces) + inset
    trim_between(ctx, boards, origin, normal, top, bottom)


def flatten_faces(ctx, boards, origin, normal, grain):
    tops, bottoms = [], []
    for board in boards:
        height, along = spans_in(world_points(board), origin, (normal, grain))
        bins = numpy.floor((along - along.min()) / EDGE_BIN).astype(int)
        inner = sorted(set(bins.tolist()))[1:-1] or sorted(set(bins.tolist()))
        tops += [float(height[bins == index].max()) for index in inner]
        bottoms += [float(height[bins == index].min()) for index in inner]
    trim_between(ctx, boards, origin, normal, min(tops), max(bottoms))


def trim_between(ctx, boards, origin, normal, top, bottom):
    for board in boards:
        plane_trim(ctx, board, origin + normal * top, normal)
        plane_trim(ctx, board, origin + normal * bottom, -normal)
