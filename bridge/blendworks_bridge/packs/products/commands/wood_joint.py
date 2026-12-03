import bpy
import zlib

from ..limits_wood import LEAST_PART_SIZE, LEAST_TAPER, MOST_TAPER
from mathutils import Vector

from ....core.errors import bad_args
from ....core.limits import MAX_LENGTH
from ....core.registry import command
from ....core.schema import EXISTS, boolean, number, ref, string
from ...materials.timber_species import SPECIES
from ..wood_bark import BARK_PROPERTY, WEDGE_PROPERTY
from ..wood_build import wood_part
from ..wood_grain import frame_of, new_frame, store_frame, write_grain
from ..wood_joinery import (CHAMFER, JOINT_SOURCES, axis_hits, box, basis, cone, cut, duplicate, entry_and_exit, fit_of, grain_across, half_space, radius_at, record, remove,
                            taper_end_radius, temporary, wedge_prism)

KINDS = ("tapered", "round", "through", "slot", "square")
PROUD = 0.02
TENON_ROOT = 0.01
SCRIBE_REACH = 0.06
BEYOND_GAP = 0.0015
ROOT_SHARE = 0.97
WEDGE_TOP = 0.005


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
        cut(ctx, bark, cutter, keep=True)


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


def wedge(ctx, host, member, top, axis, top_radius, length, species_name, seed, socket):
    spread = grain_across(host, top, axis)
    across = axis.cross(spread).normalized()
    depth = length * 0.6
    prism = wedge_prism(top, axis, spread, across, depth, WEDGE_TOP, top_radius * 2.0 + 0.004)
    kerf = f"{member.name}__kerf"
    temporary(ctx, kerf, prism)
    cut(ctx, member.name, kerf, keep=True)
    name = f"{member.name}_wedge"
    remove(name)
    frame = new_frame([top, top - axis * depth], spread, species_name, "riven", WEDGE_TOP, top_radius * 2.0, seed)
    frame["section"] = {"kind": "board", "shape": "rect", "width": WEDGE_TOP, "thickness": top_radius * 2.0, "edge": 0.0}
    obj = temporary(ctx, name, prism)
    store_frame(obj, frame)
    remove(kerf)
    bound = f"{member.name}__bound"
    temporary(ctx, bound, socket)
    cut(ctx, name, bound, operation="intersect", keep=False)
    write_grain(obj)
    return obj, {"spreads_along": [round(v, 4) for v in spread], "source": JOINT_SOURCES["wedge"], "depth": round(depth, 4)}


@command(
    "wood_joint",
    "Cut a joint between two wood parts: bore or ream the socket in the host and fit the member's tenon (tapered, round, through or square), wedged if asked.",
    {
        "kind": string("tapered: reamed taper (Windsor legs); round: bored socket (stretchers, spindles); through: the host is bored to the member's own shape where they cross (spindles through an arm, a post with a wider cap seats on the cap); slot: the same as an open slot or bridle (a rocker in a slotted leg); square: mortise and tenon.",
                       list(KINDS), "round"),
        "host": ref(string("The part that gets the socket or mortise."), "object", EXISTS),
        "member": ref(string("The part whose end becomes the tenon."), "object", EXISTS),
        "end": string("Which end of the member goes into the host.", ["start", "end"], "end"),
        "diameter": number("Tenon diameter (or square tenon width) at the mouth; default the member's own size there, shoulderless.", LEAST_PART_SIZE, MAX_LENGTH),
        "thickness": number("Thickness of a square tenon, metres; default a third of its width, or the member's thickness if thinner.", LEAST_PART_SIZE, MAX_LENGTH),
        "taper": number("Included angle of a tapered tenon, degrees.", LEAST_TAPER, MOST_TAPER, 6.0),
        "depth": number("Socket depth of a blind tenon, metres; default three quarters of the host's thickness along the axis.", LEAST_PART_SIZE, MAX_LENGTH),
        "through": boolean("A tapered or round tenon goes right through the host and is cut flush.", False),
        "wedge": boolean("Split the through tenon's end and drive a wedge across the host's grain.", False),
        "wedge_species": string("Species of the wedge.", list(SPECIES), "oak"),
    },
    ["kind", "host", "member"],
    family="shapes",
    intents=("wedge a Windsor leg through the seat", "socket the stretchers into the legs", "fit the spindles into the seat and the bow", "mortise a slat into a post"),
    nearest=(("boolean", "for a cut that is not a joint"),),
)
def wood_joint(ctx, args):
    host, member = wood_part(args["host"]), wood_part(args["member"])
    if args["wedge"] and not args["through"]:
        raise bad_args("only a through tenon can be wedged; set through")
    try:
        axis, hits = axis_hits(host, member) if args["kind"] in ("through", "slot") else entry_and_exit(host, member, args["end"])
    except ValueError as error:
        raise bad_args(str(error)) from error
    mouth = hits[0][0]
    report = {"kind": args["kind"], "host": host.name, "member": member.name, "source": JOINT_SOURCES[args["kind"]]}
    if args["kind"] in ("through", "slot"):
        duplicate(ctx, member, f"{member.name}__copy")
        cut(ctx, host.name, f"{member.name}__copy", keep=False)
        report.update(joint_tail(host, member, mouth, args, report, radius_at(member, mouth, axis) or 0.0))
        return report
    radius = (args.get("diameter") or 0.0) / 2.0 or radius_at(member, mouth, axis)
    if radius is None:
        raise bad_args(f"{member.name} has no wood at the mouth of {host.name}; give diameter")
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
    start = mouth - axis * TENON_ROOT
    end_radius = taper_end_radius(radius, length, args["taper"]) if args["kind"] == "tapered" else radius
    pristine = f"{host.name}__pristine"
    depth = (exit_point - mouth).length * 0.5 if exit_point is not None else 0.0
    if args["through"]:
        duplicate(ctx, host, pristine)
        clear_through(ctx, pristine, member, exit_point, axis, radius, depth)
    else:
        scribe(ctx, host, member, (exit_point, hits[1][1]) if exit_point is not None else None, mouth, axis, radius)
    if args["kind"] == "square":
        _, side, normal = basis(axis, Vector((0.0, 0.0, 1.0)) if abs(axis.z) < 0.9 else Vector((1.0, 0.0, 0.0)))
        thick = args.get("thickness") or min(radius * 2.0 / 3.0, frame_of(member)["section"]["thickness"] * 0.8)
        tenon = box(start, axis, side, normal, length + TENON_ROOT, radius * 2.0, thick)
    else:
        tenon = cone(start, mouth + axis * length, radius * ROOT_SHARE, end_radius)
    add_tenon(ctx, host, member, tenon, (pristine, exit_point, axis, radius, depth) if args["through"] else None)
    if flat_host(host):
        chamfer_mouth(ctx, host, mouth, axis, radius, -axis)
    if args["through"]:
        if args["wedge"]:
            socket = cone(start, mouth + axis * length, radius * ROOT_SHARE, end_radius)
            wedge_obj, wedge_report = wedge(ctx, host, member, exit_point, axis, end_radius, length, args["wedge_species"], zlib.crc32(member.name.encode()) % 100000, socket)
            flush(ctx, pristine, wedge_obj, exit_point, axis, radius, depth)
            write_grain(wedge_obj)
            report["wedge"] = dict(wedge_report, name=wedge_obj.name)
            member[WEDGE_PROPERTY] = wedge_obj.name
        remove(pristine)
    report.update({"mouth": [round(v, 4) for v in mouth], "tenon_diameter": round(radius * 2.0, 4), "tenon_length": round(length, 4),
                   "end_diameter": round(end_radius * 2.0, 4)})
    report.update(joint_tail(host, member, mouth, args, report, radius))
    return report


def joint_tail(host, member, mouth, args, report, radius=0.0):
    write_grain(host)
    write_grain(member)
    record(host, member, {"kind": args["kind"], "mouth": list(mouth), "radius": radius})
    return {"fit": fit_of(host, member)}
