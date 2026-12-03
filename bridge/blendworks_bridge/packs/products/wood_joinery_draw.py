import bpy
from mathutils import Vector

from ..modelling.refusals import GEOMETRY, refusal
from .wood_build import new_part
from .wood_grain import new_frame
from .wood_joinery import world_bvh
from .wood_joinery_records import record
from .wood_joinery_shapes import clean_cut, grain_of, make, solid
from .wood_sections import shaped

DRAWBORE_SOURCE = ("a drawbore: the tenon's peg hole is bored 1/16-1/8 in (1.5-3 mm) nearer the shoulder than the holes in the mortise cheeks, so the "
                   "driven peg bends through and pulls the shoulder tight (Alexander, Make a Chair from a Tree, 1978; Schwarz, Fine Woodworking)")
TUSK_SOURCE = ("a tusk tenon passes through and stands proud; a tapered key, about 1:8, is driven through a hole in the tenon whose inner wall lies a little inside "
               "the post's face, so the key bears on the face and draws the joint tight; at least one and a half key widths of tenon are left beyond the hole "
               "(Joyce, The Technique of Furniture Making, 1970)")
OFFSET = 0.002
PEG = 0.0095
PEG_SHARE = 1.0 / 3.0
PEG_FROM_SHOULDER = 0.4
BEND = 0.003
KEY_TAPER = 8.0
KEY_THICKNESS_SHARE = 1.0 / 3.0
KEY_WIDTH_SHARE = 0.6
KEY_OVERHANG = 1.5
END_ROOM = 1.5
DRAW = 0.0015
ROOM = 0.01
REACH = 1.0


def round_part(ctx, name, path, up, species_name, diameter, seed):
    frame = new_frame([Vector(point) for point in path], Vector(up), species_name, "riven", diameter, diameter, seed)
    frame["section"] = {"kind": "shaved", "shape": "round", "width": diameter, "thickness": diameter, "stations": [[0.0, 1.0, 1.0], [1.0, 1.0, 1.0]],
                        "facets": 9, "wander": 0.0, "edge": 0.0, "seed": seed, "rough": 0.0, "squareness": []}
    return new_part(ctx, name, shaped(frame), frame)


def peg_name(member, host, word):
    for name in (f"{member.name}_{word}", f"{member.name}_{host.name}_{word}"):
        if name not in bpy.data.objects:
            return name
    raise refusal(GEOMETRY, f"{member.name} already has a {word} in {host.name}", at="member", got=None, required=f"one {word} per joint",
                  hint=f"delete the old {word} first")


def drawbore(ctx, host, member, mouth, axis, side, up, sizes, length, args):
    offset = args.get("offset") if args.get("offset") is not None else OFFSET
    grain = grain_of(host)
    up, along_peg, along_tenon = (up, "across_thickness", "across_width") if abs(up.dot(grain)) <= abs(side.dot(grain)) else (side, "across_width", "across_thickness")
    diameter = min(PEG, sizes[along_tenon] * PEG_SHARE)
    centre = mouth + axis * max(length * PEG_FROM_SHOULDER, diameter)
    hits = cheeks(host, centre, up)
    if hits is None:
        raise refusal(GEOMETRY, f"a peg across the tenon does not pass through {host.name}'s cheeks", at="drawbore", got=None,
                      required="a mortise with cheeks on both faces of the tenon", hint="drawbore a tenon that is inside the host")
    half = sizes[along_peg] / 2.0
    bend = min(BEND, half / 2.0)
    shifted = centre - axis * offset
    path = [hits[0], centre - up * (half + bend), shifted - up * (half - bend), shifted + up * (half - bend), centre + up * (half + bend), hits[1]]
    name = peg_name(member, host, "peg")
    pin = round_part(ctx, name, path, axis, args.get("wedge_species", "oak"), diameter, len(name))
    for part in (host, member):
        clean_cut(ctx, part.name, pin.name, keep=True)
        record(part, pin, {"kind": "peg", "mouth": list(centre), "radius": diameter / 2.0})
    return {"name": pin.name, "diameter": round(diameter, 4), "offset": round(offset, 4), "from_shoulder": round((centre - mouth).dot(axis), 4), "source": DRAWBORE_SOURCE}


def key_axes(side, up):
    vertical = Vector((0.0, 0.0, 1.0))
    if abs(side.dot(vertical)) >= abs(up.dot(vertical)):
        return side, up, "across_width", "across_thickness"
    return up, side, "across_thickness", "across_width"


def tusk_sizes(sizes, side, up):
    _, _, along_key, across_key = key_axes(side, up)
    width = max(sizes[across_key] * KEY_WIDTH_SHARE, sizes[along_key] / (KEY_TAPER - 2.0 * KEY_OVERHANG))
    span = sizes[along_key] + 2.0 * KEY_OVERHANG * width
    widest = width + span / (2.0 * KEY_TAPER)
    return width, widest + END_ROOM * width + DRAW


def tusk(ctx, host, member, exit_point, axis, side, up, sizes, args):
    key_dir, other, along_key, across_key = key_axes(side, up)
    width, projection = tusk_sizes(sizes, side, up)
    thickness = sizes[across_key] * KEY_THICKNESS_SHARE
    half = sizes[along_key] / 2.0 + KEY_OVERHANG * width
    if key_dir.z < 0.0:
        key_dir = -key_dir
    hole = solid([(-DRAW, -half - ROOM), (taper(width, -half - ROOM), -half - ROOM), (taper(width, half + ROOM), half + ROOM), (-DRAW, half + ROOM)], exit_point, axis, key_dir, other,
                 -thickness / 2.0, thickness / 2.0)
    make(ctx, f"{member.name}__keyhole", hole)
    clean_cut(ctx, member.name, f"{member.name}__keyhole", keep=False)
    outline = [(0.0, -half), (taper(width, -half), -half), (taper(width, half), half), (0.0, half)]
    name = peg_name(member, host, "key")
    frame = new_frame([exit_point - key_dir * half, exit_point + key_dir * half], axis, args.get("wedge_species", "oak"), "riven", width, thickness, len(name))
    frame["section"] = {"kind": "board", "shape": "rect", "width": width, "thickness": thickness, "edge": 0.0003}
    key = new_part(ctx, name, solid(outline, exit_point, axis, key_dir, other, -thickness / 2.0, thickness / 2.0), frame)
    for part in (host, member):
        record(part, key, {"kind": "key", "mouth": list(exit_point), "radius": 0.0})
    return {"name": key.name, "taper": f"1:{KEY_TAPER:g}", "width": round(width, 4), "thickness": round(thickness, 4), "projection": round(projection, 4),
            "draw": DRAW, "source": TUSK_SOURCE}


def taper(width, along):
    return width + along / KEY_TAPER


def cheeks(host, centre, direction):
    tree = world_bvh(host)
    near, _, _, _ = tree.ray_cast(centre - direction * REACH, direction, REACH)
    far, _, _, _ = tree.ray_cast(centre + direction * REACH, -direction, REACH)
    if near is None or far is None:
        return None
    return near, far
