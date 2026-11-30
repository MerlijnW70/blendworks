"""The window and door commands: joinery built into an opening of a room's walls, aged with the room."""

from .. import building_standards, interior_age, interior_mesh, joinery_door, joinery_materials, joinery_window, room_build
from ..joinery_frame import OpeningFrame, opening_of
from ....core.limits import FRACTION, HALF_TURN, MAX_SEED, QUARTER_TURN
from ..limits_interior import (HIGHEST_HANDLE, LOWEST_HANDLE, MOST_GLAZING_BARS, MOST_PANELS, MOST_SASHES, NARROWEST_CAVITY, THICKEST_LEAF, THICKEST_PANE, THICKEST_PROFILE, THINNEST_PANE, THINNEST_PROFILE, WIDEST_CAVITY)
from ....core.registry import command
from ....core.schema import CREATES, EXISTS, array, integer, number, ref, string

WINDOW_DEFAULTS = joinery_window.defaults()
DOOR_DEFAULTS = joinery_door.defaults()
COMMON = {
    "walls": ref(string("Walls object made by the room command."), "object", EXISTS),
    "opening": string("Name of the opening in those walls."),
    "name": ref(string("Object name. Default: the opening's name with _window or _door."), "object", CREATES),
    "age": number("Age from 0, new, to 1, old and neglected. Default: the room's age.", 0.0, FRACTION),
    "seed": integer("Seed of the small irregularities: drips, sealant and dirt.", 0, MAX_SEED, 0),
}


def sash_count(width):
    return 1 if width < 0.9 else 2 if width < 1.8 else 3


def joinery_object(ctx, parts, name, roles, materials):
    obj = parts.builder.to_object(ctx, name, [materials[role] for role in roles])
    interior_mesh.metre_uvs_keep(obj.data)
    return obj


def remember(walls, record, opening_name, entry):
    record["openings"][opening_name]["joinery"] = entry
    interior_mesh.store(walls, room_build.SHELL_PROPERTY, record)


@command(
    "window",
    "Window joinery in a room opening: frame, sashes that may stand ajar, glazing bars, double glazing, sills and sealant, aged with the room.",
    dict(COMMON, **{
        "sashes": integer("Sashes side by side. Default: 1 under 0.9 m wide, 2 under 1.8 m, else 3.", 1, MOST_SASHES),
        "bars": array({"type": "integer", "minimum": 0, "maximum": MOST_GLAZING_BARS}, "Glazing bars per sash: [horizontal, vertical].", 2, 2, [0, 0]),
        "open": number("How far one sash stands open into the room, in degrees.", 0.0, QUARTER_TURN, 0.0),
        "open_sash": integer("Which sash stands open, counted from the left seen from the room.", 0, MOST_SASHES, 0),
        "frame_section": number("Frame and sash depth in metres (DIN 68121 IV68: 0.068).", THINNEST_PROFILE, THICKEST_PROFILE, WINDOW_DEFAULTS["section"]),
        "pane": number("Glass pane thickness in metres (EN 1279: 4 mm).", THINNEST_PANE, THICKEST_PANE, WINDOW_DEFAULTS["pane"]),
        "cavity": number("Gap between the two panes in metres (EN 1279: 16 mm).", NARROWEST_CAVITY, WIDEST_CAVITY, WINDOW_DEFAULTS["cavity"]),
        "setback": number("Distance of the frame from the outer wall face in metres.", 0.0, THICKEST_PROFILE, 0.1),
    }),
    ["walls", "opening"],
    family="interior",
    intents=("window with frame and double glazing in a wall", "georgian window with glazing bars", "open casement window"),
    nearest=(("room", "to cut the opening first"), ("daylight", "to light the room through its windows")),
    plan=lambda args, state: state.unknown(("object", "material")),
)
def window(ctx, args):
    walls, record, opening = opening_of(ctx.scene, args["walls"], args["opening"], ("window",))
    age = interior_age.of(record, args)
    frame = OpeningFrame(opening)
    args = dict(args, sashes=args.get("sashes") or sash_count(opening["width"]))
    if args["open_sash"] >= args["sashes"]:
        args["open_sash"] = args["sashes"] - 1
    parts, touches, info = joinery_window.build(frame, args, age)
    name = args.get("name") or f"{opening['name']}_window"
    materials = joinery_materials.window_set(ctx, name, age, touches)
    obj = joinery_object(ctx, parts, name, joinery_window.ROLES, materials)
    remember(walls, record, opening["name"], {"kind": "window", "object": obj.name, "touches": [list(point) for point in touches], **info})
    return {"name": obj.name, "opening": opening["name"], "age": age, **info, "glass": materials["glass"].name,
            "standards": building_standards.describe(("frame_section", "glass_pane", "glass_cavity", "window_sill"))}


@command(
    "door",
    "Door in a room opening: lining, architraves, a panelled leaf on hinges that may stand open, lever handles, aged with the room.",
    dict(COMMON, **{
        "open": number("How far the leaf stands open, in degrees.", 0.0, HALF_TURN, 0.0),
        "hinge": string("Hinge side seen from the side the door opens to.", ["left", "right"], "left"),
        "swing": string("in: the leaf opens into the opening's room; out: into the other side.", ["in", "out"], "in"),
        "panels": integer("Raised panels one above the other on each face; 0 is a flush door.", 0, MOST_PANELS, 2),
        "leaf_thickness": number("Leaf thickness in metres (DIN 18101: about 40 mm).", THINNEST_PROFILE, THICKEST_LEAF, DOOR_DEFAULTS["leaf_thickness"]),
        "handle_height": number("Handle height above the floor in metres (DIN 18101: 1.05 m).", LOWEST_HANDLE, HIGHEST_HANDLE, DOOR_DEFAULTS["handle_height"]),
    }),
    ["walls", "opening"],
    family="interior",
    intents=("door with frame, hinges and handle", "open door in a doorway", "panelled interior door"),
    nearest=(("room", "to cut the doorway first"), ("window", "for a window")),
    plan=lambda args, state: state.unknown(("object", "material")),
)
def door(ctx, args):
    walls, record, opening = opening_of(ctx.scene, args["walls"], args["opening"], ("door",))
    age = interior_age.of(record, args)
    frame = OpeningFrame(opening)
    parts, touches, info = joinery_door.build(frame, args)
    name = args.get("name") or f"{opening['name']}_door"
    materials = joinery_materials.door_set(ctx, name, age, touches)
    obj = joinery_object(ctx, parts, name, joinery_door.ROLES, materials)
    remember(walls, record, opening["name"], {"kind": "door", "object": obj.name, "touches": [list(point) for point in touches], **info})
    return {"name": obj.name, "opening": opening["name"], "age": age, **info,
            "standards": building_standards.describe(("door_width", "door_height", "door_leaf_thickness", "door_handle_height"))}
