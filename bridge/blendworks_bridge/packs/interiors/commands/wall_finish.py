"""The wall_finish command: plaster, paint, wallpaper or tiles on a room's walls, aged by use."""

import bpy

from .. import building_standards, interior_age, interior_materials, wall_materials, wall_tiles, wall_wear
from ....core.errors import bad_args
from ..joinery_frame import shell_of
from ....core.limits import FRACTION, MAX_SEED
from ..limits_interior import HIGHEST_CEILING, LARGEST_FINISH_ELEMENT, SMALLEST_FINISH_ELEMENT, WIDEST_JOINT
from ....core.registry import command
from ....core.schema import EXISTS, color, integer, names, number, ref, string

KINDS = ("plaster", "paint", "wallpaper", "tiles")
DEFAULT_COLOUR = [0.75, 0.73, 0.68]


@command(
    "wall_finish",
    "Finish a room's walls: plaster, matt paint with roller texture, patterned wallpaper or tiles, with cracks, grime and age.",
    {
        "walls": ref(string("Walls object made by the room command."), "object", EXISTS),
        "room": string("Room whose walls are finished."),
        "kind": string("plaster, paint, wallpaper or tiles (tiles to tile_height, paint above).", list(KINDS), "paint"),
        "color": color("Paint, plaster or paper colour, linear RGB.", DEFAULT_COLOUR, False),
        "ink": color("Wallpaper: colour of the printed figure, linear RGB.", [0.45, 0.5, 0.42], False),
        "pattern": string("Wallpaper figure.", list(wall_materials.PATTERNS), "stripes"),
        "repeat": number("Wallpaper pattern repeat in metres (EN 233: 0.27 to 0.64 m).", SMALLEST_FINISH_ELEMENT, LARGEST_FINISH_ELEMENT, building_standards.value("wallpaper_repeat")),
        "roll": number("Wallpaper roll width in metres; seams show between drops (EN 233: 0.53 m).", SMALLEST_FINISH_ELEMENT, LARGEST_FINISH_ELEMENT, building_standards.value("wallpaper_width")),
        "tile_size": number("Tiles: square tile size in metres.", SMALLEST_FINISH_ELEMENT, LARGEST_FINISH_ELEMENT, 0.15),
        "joint": number("Tiles: joint width in metres (BS 5385-1: at least 2 mm on walls).", 0.0, WIDEST_JOINT, building_standards.value("wall_grout")),
        "tile_height": number("Tiles: height the tiling reaches in metres.", SMALLEST_FINISH_ELEMENT, HIGHEST_CEILING, 1.2),
        "tile_color": color("Tiles: glaze colour, linear RGB.", [0.78, 0.8, 0.8], False),
        "furniture": names("Furniture standing against the walls: chair backs and table edges scuff the paint behind them.", 0),
        "age": number("Age from 0, new, to 1, old and neglected. Default: the room's age.", 0.0, FRACTION),
        "seed": integer("Seed of the cracks, ghosts and patches.", 0, MAX_SEED, 0),
    },
    ["walls", "room"],
    family="interior",
    intents=("paint or plaster the walls of a room", "wallpaper with a pattern on the walls", "tiled bathroom or kitchen wall",
             "aged walls with cracks and grime"),
    nearest=(("floor_finish", "for the floor"), ("trim", "for skirting and cornices")),
    plan=lambda args, state: state.unknown(("object", "material")),
)
def wall_finish(ctx, args):
    walls, record = shell_of(ctx.scene, args["walls"])
    name = args["room"]
    if name not in record["rooms"]:
        raise bad_args(f"{walls.name} has no room named {name}")
    room = record["rooms"][name]
    age = interior_age.of(record, args)
    material_name = room["wall_material"]
    colour = wall_wear.discoloured(args["color"], age)
    kind = args["kind"]
    if kind == "plaster":
        material = wall_materials.plaster(ctx, material_name, colour)
    elif kind == "wallpaper":
        material = wall_materials.wallpaper(ctx, material_name, colour, args["ink"], args["pattern"], args["repeat"], args["roll"])
    else:
        material = wall_materials.paint(ctx, material_name, colour)
    furniture = []
    for item in args.get("furniture", []):
        obj = bpy.data.objects.get(item)
        if obj is None:
            raise bad_args(f"no object named {item}")
        furniture.append((obj.matrix_world.translation.x, obj.matrix_world.translation.y))
    wear = wall_wear.age_walls(material, room, record, name, age, args["seed"], colour, furniture)
    result = {"material": material.name, "kind": kind, "age": interior_age.report(age), **wear}
    tiles_name = f"{name}_wall_tiles"
    if tiles_name in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects[tiles_name])
    if kind == "tiles":
        if args["tile_height"] > record["height"]:
            raise bad_args(f"tile_height {args['tile_height']} m is above the {record['height']} m ceiling")
        glaze = interior_materials.preset(ctx, f"{name}_wall_tile", {"ceramic": {"body_color": args["tile_color"], "glaze": "glossy",
                                                                                "wear": round(0.4 * interior_age.amount("grime", age), 4)}})
        grout = interior_materials.preset(ctx, f"{name}_wall_grout", {"concrete": {"color": [0.7, 0.69, 0.65], "variation": 0.3, "pores": 0.1}})
        openings = [o for o in record["openings"].values() if name in (o["room"], o["neighbour"])]
        obj, count = wall_tiles.build(ctx, tiles_name, [tuple(point) for point in room["clear"]], openings, args["tile_size"], args["joint"],
                                      args["tile_height"], [glaze, grout])
        result.update({"tiles": obj.name, "tile_count": count})
    result["standards"] = building_standards.describe(("wallpaper_width", "wallpaper_repeat", "wall_grout"))
    return result
