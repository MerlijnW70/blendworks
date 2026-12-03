import math
import zlib

import bpy

from ..limits_wood import LEAST_PART_SIZE, LEAST_TAPER, MOST_TAPER

from ....core.errors import bad_args
from ...modelling.refusals import STATE, refusal
from ....core.limits import MAX_LENGTH
from ....core.registry import command
from ....core.schema import EXISTS, boolean, number, ref, string
from ...materials.timber_species import SPECIES
from ..wood_bark import BARK_PROPERTY, WEDGE_PROPERTY
from ..wood_build import wood_part
from ..wood_grain import frame_of, new_frame, store_frame, write_grain
from ..wood_joinery import (CHAMFER, JOINT_SOURCES, axis_hits, fit_of, box, cone, cut, duplicate, entry_and_exit, grain_across, half_space, radius_at, record, remove,
                            taper_end_radius, temporary, wedge_prism)
from ..wood_joint_refill import refilled
from ..wood_joint_fit import SQUARE_SOURCE, check_end, check_fit, fitted_sizes, misfit_warning

KINDS = ("tapered", "round", "through", "slot", "square")
PROUD = 0.02
TENON_ROOT = 0.01
SCRIBE_REACH = 0.06
BEYOND_GAP = 0.0015
ROOT_SHARE = 0.97
WEDGE_TOP = 0.005
WEDGE_PAST = 0.004
ZONE_MARGIN = 0.005


def flat_host(host):
    section = frame_of(host)["section"]
    return section["kind"] in ("board", "sawn", "carved") or section.get("shape") == "rect"


def chamfer_mouth(ctx, host, point, axis, radius, outward):
    name = f"{host.name}__chamfer"
    temporary(ctx, name, cone(point - outward * CHAMFER * 3.0, point + outward * CHAMFER * 1.2, radius * 0.8, radius + CHAMFER * 2.4))
    cut(ctx, host.name, name, keep=False)


def flush(ctx, pristine, part, exit_point, axis, radius, depth):
    name = f"{part.name}__proud"
    temporary(ctx, name, cone(exit_point - axis * depth, exit_point + axis * 0.06, radius * 2.5, radius * 2.5))
    cut(ctx, name, pristine, keep=True)
    cut(ctx, part.name, name, keep=False)


def scribe(ctx, host, member, beyond, mouth, axis, radius):
    name = f"{host.name}__solid"
    duplicate(ctx, host, name)
    near = f"{member.name}__near"
    reach = max(radius * 3.0, SCRIBE_REACH)
    temporary(ctx, near, cone(mouth - axis * reach * 2.0, mouth + axis * reach * 2.0, reach, reach))
    cut(ctx, name, near, operation="intersect", keep=False)
    if beyond is not None:
        far = f"{member.name}__beyond"
        point, normal = beyond
        temporary(ctx, far, half_space(point + normal.normalized() * BEYOND_GAP, normal))
        cut(ctx, name, far, operation="union", keep=False)
    cut_bark(ctx, member, name)
    cut(ctx, member.name, name, keep=False)


def cut_bark(ctx, part, cutter):
    bark = part.get(BARK_PROPERTY)
    if bark and bark in bpy.data.objects:
        cut(ctx, bark, cutter, keep=True, clean=True)


def add_tenon(ctx, host, member, tenon_data, planed):
    tenon = f"{member.name}__tenon"
    temporary(ctx, tenon, tenon_data)
    cut(ctx, host.name, tenon, keep=True)
    if planed is not None:
        pristine, exit_point, axis, radius, depth = planed
        flush(ctx, pristine, bpy.data.objects[tenon], exit_point, axis, radius, depth)
    cut(ctx, member.name, tenon, operation="union", keep=False)


def clear_through(ctx, pristine, member, exit_point, axis, radius, depth):
    name = f"{member.name}__clear"
    temporary(ctx, name, cone(exit_point - axis * depth, exit_point + axis * 0.06, radius * 2.5, radius * 2.5))
    cut(ctx, name, pristine, operation="union", keep=True)
    cut_bark(ctx, member, name)
    cut(ctx, member.name, name, keep=False)


def wedge_name(member, host):
    for name in (f"{member.name}_wedge", f"{member.name}_{host.name}_wedge"):
        if name not in bpy.data.objects:
            return name
    raise refusal(STATE, f"{member.name} is wedged into {host.name} already", at="member", got=f"{member.name}_{host.name}_wedge",
                  required="one wedge per joint", hint="cut each joint once; delete the old wedge first to cut it again")


def wedge_span(shape, across):
    if isinstance(shape, tuple):
        side, up, sizes = shape
        span = abs(across.dot(side)) * sizes["across_width"] + abs(across.dot(up)) * sizes["across_thickness"]
        return span, span
    return shape * 2.0 + WEDGE_PAST, shape * 2.0


def wedge(ctx, host, member, top, axis, shape, length, species_name, seed, socket):
    spread = grain_across(host, top, axis)
    across = axis.cross(spread).normalized()
    depth = length * 0.6
    span, thickness = wedge_span(shape, across)
    prism = wedge_prism(top, axis, spread, across, depth, WEDGE_TOP, span)
    kerf = f"{member.name}__kerf"
    temporary(ctx, kerf, prism)
    cut(ctx, member.name, kerf, keep=True)
    name = wedge_name(member, host)
    frame = new_frame([top, top - axis * depth], spread, species_name, "riven", WEDGE_TOP, thickness, seed)
    frame["section"] = {"kind": "board", "shape": "rect", "width": WEDGE_TOP, "thickness": thickness, "edge": 0.0}
    obj = temporary(ctx, name, prism)
    store_frame(obj, frame)
    remove(kerf)
    bound = f"{member.name}__bound"
    temporary(ctx, bound, socket)
    cut(ctx, name, bound, operation="intersect", keep=False)
    write_grain(obj)
    return obj, {"spreads_along": [round(v, 4) for v in spread], "source": JOINT_SOURCES["wedge"], "depth": round(depth, 4), "span": round(span, 4)}


def old_name_problem(field, value, instead):
    return {"argument": f"args.{field}", "value": value, "message": f"args.{field} is not a square tenon size: give {instead}, measured along the member's own axes",
            "instead": instead}


def joint_rules(args):
    problems = []
    if "thickness" in args:
        problems.append(old_name_problem("thickness", args["thickness"], "across_thickness (along the member's thickness)"))
    if args["kind"] == "square" and "diameter" in args:
        problems.append(old_name_problem("diameter", args["diameter"], "across_width (along the member's width)"))
    if args["kind"] != "square":
        problems += [{"argument": f"args.{field}", "value": args[field], "message": f"args.{field} sizes a square tenon; a {args['kind']} tenon takes diameter",
                      "instead": "diameter"} for field in ("across_width", "across_thickness") if field in args]
    return problems


@command(
    "wood_joint",
    "Cut a joint between two wood parts: bore or ream the socket in the host and fit the member's tenon (tapered, round, through or square), wedged if asked.",
    {
        "kind": string("tapered: reamed taper (Windsor legs); round: bored socket (stretchers, spindles); through: the host is bored to the member's own shape where they cross (spindles through an arm, a post with a wider cap seats on the cap); slot: the same as an open slot or bridle (a rocker in a slotted leg); square: mortise and tenon.",
                       list(KINDS), "round"),
        "host": ref(string("The part that gets the socket or mortise."), "object", EXISTS),
        "member": ref(string("The part whose end becomes the tenon."), "object", EXISTS),
        "end": string("Which end of the member goes into the host.", ["start", "end"], "end"),
        "diameter": number("Round or tapered tenon diameter at the mouth; default the member's own size there, shoulderless.", LEAST_PART_SIZE, MAX_LENGTH),
        "across_width": number("Square tenon size along the member's own width, metres; default the member's width there.", LEAST_PART_SIZE, MAX_LENGTH),
        "across_thickness": number("Square tenon size along the member's own thickness, metres; default a third of the member's thickness.", LEAST_PART_SIZE, MAX_LENGTH),
        "thickness": number("Old name, refused: use across_thickness.", LEAST_PART_SIZE, MAX_LENGTH),
        "taper": number("Included angle of a tapered tenon, degrees.", LEAST_TAPER, MOST_TAPER, 6.0),
        "depth": number("Socket depth of a blind tenon, metres; default three quarters of the host's thickness along the axis.", LEAST_PART_SIZE, MAX_LENGTH),
        "through": boolean("A tapered or round tenon goes right through the host and is cut flush.", False),
        "wedge": boolean("Split the through tenon's end and drive a wedge across the host's grain.", False),
        "wedge_species": string("Species of the wedge.", list(SPECIES), "oak"),
    },
    ["kind", "host", "member"],
    family="shapes",
    intents=("wedge a Windsor leg through the seat", "socket the stretchers into the legs", "fit the spindles into the seat and the bow", "mortise a slat into a post"),
    nearest=(("boolean", "for a cut that is not a joint"), ("attach", "to bring the member's end to the host's face first")),
    rules=joint_rules,
)
def wood_joint(ctx, args):
    host, member = wood_part(args["host"]), wood_part(args["member"])
    if args["wedge"] and not args["through"]:
        raise bad_args("only a through tenon can be wedged; set through")
    refills = refilled(ctx, host)
    try:
        axis, hits = axis_hits(host, member) if args["kind"] in ("through", "slot") else entry_and_exit(host, member, args["end"])
    except ValueError as error:
        raise bad_args(str(error)) from error
    mouth = hits[0][0]
    report = {"kind": args["kind"], "host": host.name, "member": member.name, "source": JOINT_SOURCES[args["kind"]]}
    if refills:
        report["refilled"] = refills
    if args["kind"] in ("through", "slot"):
        duplicate(ctx, member, f"{member.name}__copy")
        cut(ctx, host.name, f"{member.name}__copy", keep=False)
        report.update(joint_tail(host, member, mouth, args, report, radius_at(member, mouth, axis) or 0.0))
        return report
    exit_point = hits[1][0] if len(hits) > 1 else None
    if args["through"] and exit_point is None:
        raise bad_args(f"{member.name}'s axis does not come out of {host.name}")
    if args["through"]:
        length = (exit_point - mouth).length + PROUD
    else:
        thickness = (exit_point - mouth).length if exit_point is not None else 0.03
        length = args.get("depth") or thickness * 0.75
        if exit_point is not None and length > thickness - 0.003:
            raise bad_args(f"a {length * 1000:.0f} mm socket breaks out of {host.name}, which is {thickness * 1000:.0f} mm thick there")
    check_end(host, member, args["end"], mouth, axis)
    sizes, side, up, (warnings, housings) = fitted_sizes(host, member, args, mouth, axis, length, None if args["kind"] == "square" else radius_at(member, mouth, axis))
    radius = sizes["across_width"] / 2.0
    reach = math.hypot(sizes["across_width"], sizes["across_thickness"]) / 2.0
    start = mouth - axis * TENON_ROOT
    end_radius = taper_end_radius(radius, length, args["taper"]) if args["kind"] == "tapered" else radius
    pristine = f"{host.name}__pristine"
    depth = (exit_point - mouth).length * 0.5 if exit_point is not None else 0.0
    if args["through"]:
        duplicate(ctx, host, pristine)
        clear_through(ctx, pristine, member, exit_point, axis, reach, depth)
    else:
        scribe(ctx, host, member, (exit_point, hits[1][1]) if exit_point is not None else None, mouth, axis, reach)
    if args["kind"] == "square":
        tenon = box(start, axis, side, up, length + TENON_ROOT, sizes["across_width"], sizes["across_thickness"])
    else:
        tenon = cone(start, mouth + axis * length, radius * ROOT_SHARE, end_radius)
    add_tenon(ctx, host, member, tenon, (pristine, exit_point, axis, reach, depth) if args["through"] else None)
    if flat_host(host):
        chamfer_mouth(ctx, host, mouth, axis, radius, -axis)
    if args["through"]:
        if args["wedge"]:
            square = args["kind"] == "square"
            socket = box(start, axis, side, up, length + TENON_ROOT, sizes["across_width"], sizes["across_thickness"]) if square else cone(start, mouth + axis * length, radius * ROOT_SHARE, end_radius)
            wedge_obj, wedge_report = wedge(ctx, host, member, exit_point, axis, (side, up, sizes) if square else end_radius, length, args["wedge_species"],
                                            zlib.crc32(member.name.encode()) % 100000, socket)
            flush(ctx, pristine, wedge_obj, exit_point, axis, reach, depth)
            write_grain(wedge_obj)
            report["wedge"] = dict(wedge_report, name=wedge_obj.name)
            member[WEDGE_PROPERTY] = ";".join([name for name in str(member.get(WEDGE_PROPERTY, "")).split(";") if name] + [wedge_obj.name])
        remove(pristine)
    report.update({"mouth": [round(v, 4) for v in mouth], "tenon_diameter": round(radius * 2.0, 4), "tenon_length": round(length, 4),
                   "end_diameter": round(end_radius * 2.0, 4)})
    if args["kind"] == "square":
        report.update({"across_width": round(sizes["across_width"], 4), "across_thickness": round(sizes["across_thickness"], 4),
                       "width_along": [round(v, 4) for v in side], "thickness_along": [round(v, 4) for v in up], "sizing": SQUARE_SOURCE})
    report.update(joint_tail(host, member, mouth, args, report, radius, (mouth + axis * (length / 2.0), length / 2.0 + reach + ZONE_MARGIN)))
    if warnings:
        report["warnings"] = warnings
    if housings:
        report["through_housing"] = housings
    return report


def joint_tail(host, member, mouth, args, report, radius=0.0, zone=None):
    write_grain(host)
    write_grain(member)
    record(host, member, {"kind": args["kind"], "mouth": list(mouth), "radius": radius})
    if args["kind"] in ("through", "slot"):
        fit, warning = misfit_warning(host, member)
        return {"fit": fit, "warnings": [warning]} if warning else {"fit": fit}
    check_fit(host, member, zone)
    return {"fit": fit_of(host, member)}
