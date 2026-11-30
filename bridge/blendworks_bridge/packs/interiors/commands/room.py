"""The room command: rooms from floor plan polygons with solid walls, shared partitions, cut openings, floors and ceilings."""

from .. import building_standards, interior_age, interior_materials, interior_mesh, room_build, room_plan
from ....core.limits import FRACTION
from ..limits_interior import (FEWEST_PLAN_POINTS, HIGHEST_CEILING, LOWEST_CEILING, LOWEST_OPENING, MOST_OPENINGS, MOST_PLAN_POINTS, MOST_ROOMS, NARROWEST_OPENING, THICKEST_SLAB, THICKEST_WALL, THINNEST_SLAB, THINNEST_WALL, WIDEST_OPENING)
from ....core.registry import command
from ....core.schema import array, length, number, obj, point2, points2, string

STANDARD_KEYS = ("ceiling_height", "exterior_wall", "partition_wall", "door_width", "door_height", "window_width", "window_height", "window_sill")
ROOM = obj({
    "name": string("Room name; its floor is <name>_floor, its ceiling <name>_ceiling, its wall finish <name>_wall."),
    "plan": points2("Corners [x, y] of the wall centre lines in metres, in order around the room.", FEWEST_PLAN_POINTS, MOST_PLAN_POINTS),
}, ["name", "plan"])
OPENING = obj({
    "name": string("Opening name, used by the window and door commands."),
    "kind": string("window: a sill above the floor; door: down to the floor; opening: a doorway with no door.", list(room_build.OPENING_KINDS), "window"),
    "at": point2("Centre of the opening on the wall centre line, [x, y] in metres; the nearest wall is cut."),
    "room": string("Room whose wall is meant, when the point is near walls of several rooms. Default: the nearest wall of any room."),
    "width": length(f"Width in metres, {NARROWEST_OPENING.plain()} to {WIDEST_OPENING.plain()}. Default: a door 0.885 m (DIN 18101), a window 1.2 m."),
    "height": number("Height in metres. Default: a door 2.01 m (DIN 18101), a window 1.35 m.", LOWEST_OPENING, HIGHEST_CEILING),
    "sill": number("Height of the bottom above the floor in metres. Default: a window 0.9 m (Approved Document K guards below 0.8 m), a door 0.", 0.0, HIGHEST_CEILING),
}, ["name", "at"])


@command(
    "room",
    "Rooms from floor plans: solid walls meeting at corners, shared partitions, window and door openings, floors and ceilings.",
    {
        "name": string("Name of the walls object, <name>_walls, which records the rooms and openings for the other interior commands.", default="House"),
        "rooms": array(ROOM, "Rooms; plans that share an edge share that wall, as a partition.", 1, MOST_ROOMS),
        "openings": array(OPENING, "Windows, doors and doorways cut through the walls.", 0, MOST_OPENINGS, []),
        "height": number("Floor to ceiling height in metres (Bouwbesluit 2012: at least 2.6 m).", LOWEST_CEILING, HIGHEST_CEILING, building_standards.value("ceiling_height")),
        "wall_thickness": number("Outside wall thickness in metres.", THINNEST_WALL, THICKEST_WALL, building_standards.value("exterior_wall")),
        "partition_thickness": number("Thickness of walls between rooms in metres.", THINNEST_WALL, THICKEST_WALL, building_standards.value("partition_wall")),
        "slab_thickness": number("Thickness of the floor and ceiling slabs in metres.", THINNEST_SLAB, THICKEST_SLAB, 0.2),
        "age": number("Age of the interior from 0, just finished, through 0.35, lived in, to 1, old and neglected; the finish, joinery and trim commands wear by it.", 0.0, FRACTION, interior_age.LIVED_IN),
        "origin": point2("Offset [x, y] added to every plan point and opening, in metres."),
    },
    ["rooms"],
    family="interior",
    intents=("build a room with walls, floor and ceiling", "floor plan with several rooms and doorways", "cut a window opening in a wall",
             "interior architecture shell for a scene"),
    nearest=(("window", "for the window joinery in an opening"), ("door", "for a door in an opening"), ("floor_finish", "for planks or tiles")),
    plan=lambda args, state: state.unknown(("object", "material")),
)
def room(ctx, args):
    rooms = [dict(entry, plan=moved(entry["plan"], args)) for entry in args["rooms"]]
    specs = [dict(entry, at=moved([entry["at"]], args)[0]) for entry in args["openings"]]
    room_build.check_names(rooms, specs)
    layout = room_plan.room_layout(rooms, args["wall_thickness"], args["partition_thickness"])
    height = args["height"]
    openings = [room_build.place_opening(layout, spec, height) for spec in specs]
    walls_name = f"{args['name']}_walls"
    materials = [interior_materials.default(ctx, f"{name}_wall", "wall") for name in layout]
    materials.append(interior_materials.default(ctx, f"{args['name']}_facade", "facade"))
    walls = room_build.wall_solid(ctx, walls_name, layout, height, materials)
    cutters = [room_build.opening_cutter(ctx, f"{walls_name}_cut_{opening['name']}", opening) for opening in openings]
    interior_mesh.cut(ctx, walls, cutters)
    interior_mesh.weld(walls)
    walls.data.materials.clear()
    for material in materials:
        walls.data.materials.append(material)
    room_build.assign_slots(walls, layout, openings)
    objects = {}
    slab = args["slab_thickness"]
    for name, entry in layout.items():
        floor = room_build.slab(ctx, f"{name}_floor", entry["plan"], -slab, 0.0, interior_materials.default(ctx, f"{name}_floor", "floor"))
        ceiling = room_build.slab(ctx, f"{name}_ceiling", entry["plan"], height, height + slab, interior_materials.default(ctx, f"{name}_ceiling", "ceiling"))
        objects[name] = {"floor": floor.name, "ceiling": ceiling.name, "wall_material": f"{name}_wall"}
    record = room_build.shell_record(layout, openings, height, args, objects)
    record["age"] = args["age"]
    interior_mesh.store(walls, room_build.SHELL_PROPERTY, record)
    for name in layout:
        for part in ("floor", "ceiling"):
            interior_mesh.store(ctx.scene.objects[objects[name][part]], room_build.SHELL_PROPERTY, {"walls": walls.name, "room": name, "part": part})
    return report(walls, layout, openings, objects)


def moved(points, args):
    dx, dy = args.get("origin", [0.0, 0.0])
    return [[x + dx, y + dy] for x, y in points]


def report(walls, layout, openings, objects):
    rooms = {}
    for name, entry in layout.items():
        rooms[name] = {
            "floor": objects[name]["floor"], "ceiling": objects[name]["ceiling"], "wall_material": objects[name]["wall_material"],
            "clear_area": round(room_plan.signed_area(entry["clear_outline"]), 4),
            "walls": [{"kind": "partition" if other else "outside", "neighbour": other, "thickness": thickness}
                      for other, thickness in zip(entry["neighbours"], entry["thickness"])],
        }
    return {
        "walls": walls.name,
        "manifold": interior_mesh.closed(walls.data),
        "rooms": rooms,
        "openings": {opening["name"]: {key: opening[key] for key in ("kind", "room", "neighbour", "width", "height", "sill", "centre")} for opening in openings},
        "standards": building_standards.describe(STANDARD_KEYS),
    }

