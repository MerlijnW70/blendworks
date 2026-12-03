"""The floor_finish command: planks, herringbone, chevron or tiles laid over a room's floor, aged by use."""

import bpy

from .. import (building_standards, floor_build, floor_materials, floor_patterns, interior_age, interior_daylight, interior_materials,
                interior_mesh, room_build, room_plan)
from ....core.errors import bad_args
from ..joinery_frame import shell_of
from ....core.limits import FRACTION, HALF_TURN, LEAST_PATH_POINTS, MAX_SEED
from ..limits_interior import (LARGEST_FINISH_ELEMENT, MOST_FINISH_ELEMENTS, MOST_PATH_POINTS, MOST_WEAR_PATHS, SMALLEST_FINISH_ELEMENT, WIDEST_JOINT)
from ....core.registry import command
from ....core.schema import EXISTS, array, integer, length, names, number, points2, ref, string

STEP_IN = 0.5
THICKNESS = {"planks": 0.015, "herringbone": 0.015, "chevron": 0.015, "tiles": 0.012}
GRIMED_GROOVES = 0.05
UNEVEN_GAPS = 1.0
NAIL_IRON = {"worn_metal": {"color": [0.07, 0.062, 0.055], "roughness": 0.55, "wear": 0.7}}
UNEVEN_GAPS_SOURCE = ("boards of one floor shrink unevenly: flat-sawn boards move about twice as much across their width as quarter-sawn ones, so an old "
                      "floor's gaps range from closed to twice the mean (USDA Wood Handbook FPL-GTR-190, ch. 13 shrinkage)")


BOARD_SETTLE = 0.0008


def board_settle(age):
    return BOARD_SETTLE * interior_age.amount("board_gap", age)


def board_shrinkage(age, width=None):
    wider = 1.0 if width is None else width / building_standards.value("plank_width")
    return UNEVEN_GAPS * interior_age.amount("board_gap", age) * interior_age.BOARD_GAP_GROWTH * wider


def board_features(ctx, name, material):
    if material not in floor_materials.OLD_FEATURES:
        return [], None
    nail = interior_materials.preset(ctx, f"{name}_nail", NAIL_IRON)
    return [nail], dict(floor_materials.OLD_FEATURES[material], nail_slot=2)


def old_boards(params, material, args):
    if material not in floor_materials.OLD_BOARDS:
        return params
    sizes = {key: value for key, value in floor_materials.OLD_BOARDS[material].items() if key not in args and not (key.startswith("length") and "length" in args)}
    return dict(params, **sizes)


def pattern_params(args):
    standard = building_standards.value
    defaults = {
        "planks": {"width": standard("plank_width"), "length_min": 0.6 * standard("plank_length"), "length_max": standard("plank_length")},
        "herringbone": {"width": standard("herringbone_width"), "length": standard("herringbone_length")},
        "chevron": {"width": standard("herringbone_width") * 1.3, "length": standard("herringbone_length") * 1.2},
        "tiles": {"size": standard("floor_tile"), "offset": 0.0},
    }[args["pattern"]]
    if "width" in args:
        defaults["width"] = args["width"]
    if "length" in args:
        defaults["length"] = args["length"]
        defaults["length_max"] = args["length"]
        defaults["length_min"] = min(defaults.get("length_min", args["length"]), args["length"])
    if "size" in args:
        defaults["size"] = args["size"]
    if "offset" in args:
        defaults["offset"] = args["offset"]
    joint = args.get("joint", standard("floor_grout") if args["pattern"] == "tiles" else 0.0006)
    return dict(defaults, angle=args["angle"], joint=joint, stagger=args["stagger"], seed=args["seed"], start=[0.0, 0.0])


def walking_lines(record, room, furniture):
    """Lines people walk: from every doorway into the room to its middle, to the front of each window and to each piece of
    furniture named."""
    clear = record["rooms"][room]["clear"]
    middle = tuple(sum(point[index] for point in clear) / len(clear) for index in range(2))
    doors, targets = [], [middle]
    for opening in record["openings"].values():
        if room not in (opening["room"], opening["neighbour"]):
            continue
        sign = 1.0 if opening["room"] == room else -1.0
        inside = (opening["centre"][0] + sign * opening["inward"][0] * (opening["thickness"] / 2.0 + STEP_IN),
                  opening["centre"][1] + sign * opening["inward"][1] * (opening["thickness"] / 2.0 + STEP_IN))
        (doors if opening["kind"] != "window" else targets).append(inside)
    for name in furniture:
        obj = bpy.data.objects.get(name)
        if obj is None:
            raise bad_args(f"no object named {name}")
        centre = obj.matrix_world.translation
        targets.append((centre.x, centre.y))
    return [[door, target] for door in doors for target in targets]


@command(
    "floor_finish",
    "Lay a floor finish over a room: staggered planks, herringbone or chevron parquet, or tiles with grout, worn along walking lines.",
    {
        "walls": ref(string("Walls object made by the room command."), "object", EXISTS),
        "room": string("Room whose floor is finished."),
        "pattern": string("planks, herringbone, chevron or tiles.", list(floor_patterns.PATTERNS), "planks"),
        "material": string("Wood species for wooden floors, tile colour for tiles.", list(floor_materials.WOODS) + list(floor_materials.TILE_COLORS)),
        "angle": number("Direction of the boards or rows in degrees from the plan x axis.", -HALF_TURN, HALF_TURN, 0.0),
        "width": length(f"Board width in metres (EN 13489 planks 0.12 to 0.24 m, EN 13226 blocks 50 to 90 mm), {SMALLEST_FINISH_ELEMENT.plain()} to {LARGEST_FINISH_ELEMENT.plain()}."),
        "length": number("Board length in metres; planks vary between 0.6 and 1 times it.", SMALLEST_FINISH_ELEMENT, LARGEST_FINISH_ELEMENT),
        "size": number("Tile size in metres.", SMALLEST_FINISH_ELEMENT, LARGEST_FINISH_ELEMENT),
        "offset": number("Tiles: share of a tile each other row shifts by (0.5 is running bond).", 0.0, FRACTION),
        "joint": number("Joint width in metres (BS 5385: at least 3 mm for floor tiles).", 0.0, WIDEST_JOINT),
        "stagger": number("Least distance between end joints of neighbouring plank rows (NWFA: 152 mm).", 0.0, LARGEST_FINISH_ELEMENT, building_standards.value("plank_stagger")),
        "furniture": names("Furniture walked to: worn lines run from the doors to them.", 0),
        "paths": array(points2("Walking line.", LEAST_PATH_POINTS, MOST_PATH_POINTS), "Walking lines [x, y] instead of those from doors and furniture.", 0, MOST_WEAR_PATHS),
        "age": number("Age from 0, new, to 1, old and neglected. Default: the room's age.", 0.0, FRACTION),
        "seed": integer("Seed of the lengths, tones and wear.", 0, MAX_SEED, 0),
    },
    ["walls", "room"],
    family="interior",
    intents=("wooden plank floor", "herringbone or chevron parquet floor", "tiled floor with grout", "worn floor along walking paths"),
    nearest=(("room", "to build the room first"), ("wall_finish", "for walls")),
    plan=lambda args, state: state.unknown(("object", "material")),
)
def floor_finish(ctx, args):
    walls, record = shell_of(ctx.scene, args["walls"])
    if args["room"] not in record["rooms"]:
        raise bad_args(f"{walls.name} has no room named {args['room']}")
    room = record["rooms"][args["room"]]
    age = interior_age.of(record, args)
    pattern = args["pattern"]
    tiled = pattern == "tiles"
    material_name = args.get("material", "cream" if tiled else "oak")
    if tiled != (material_name in floor_materials.TILE_COLORS):
        raise bad_args(f"{material_name} is not a {'tile colour' if tiled else 'wood'}")
    if "width" in args and not SMALLEST_FINISH_ELEMENT <= args["width"] <= LARGEST_FINISH_ELEMENT:
        raise bad_args(f"width {args['width']} m is outside {SMALLEST_FINISH_ELEMENT.plain()} to {LARGEST_FINISH_ELEMENT.plain()} m (limits {SMALLEST_FINISH_ELEMENT.key}, {LARGEST_FINISH_ELEMENT.key})")
    params = pattern_params(args) if tiled else old_boards(pattern_params(args), material_name, args)
    if not tiled:
        params["joint"] += interior_age.amount("board_gap", age) * interior_age.BOARD_GAP_GROWTH
    elements = floor_patterns.lay([tuple(point) for point in room["clear"]], pattern, params)
    if len(elements) > MOST_FINISH_ELEMENTS:
        raise bad_args(f"{len(elements)} elements is more than {MOST_FINISH_ELEMENTS.plain()}; use larger elements")
    name = f"{args['room']}_{pattern}"
    if name in bpy.data.objects:
        old = bpy.data.objects[name]
        bpy.data.objects.remove(old)
    finish_name = f"{args['room']}_floor_finish"
    seed = args["seed"]
    surface = floor_materials.tiles(ctx, finish_name, material_name, age, seed) if tiled else floor_materials.wood(ctx, finish_name, material_name, age, seed)
    lines = args.get("paths") or walking_lines(record, args["room"], args.get("furniture", []))
    light = interior_daylight.outdoor(ctx.scene)
    windows = [o for o in record["openings"].values() if o["kind"] == "window" and args["room"] in (o["room"], o["neighbour"])]
    quads = floor_materials.sun_quads(windows, tuple(light["sun"]) if light else None)
    edges = [[tuple(point) for point in room["clear"]] + [tuple(room["clear"][0])]]
    if not tiled:
        floor_materials.age_floor(surface, floor_materials.WOODS[material_name], age, lines, quads, seed, edges)
    lift = 0.0 if tiled else interior_age.amount("board_lift", age) * interior_age.BOARD_LIFT
    joint = interior_materials.preset(ctx, f"{args['room']}_floor_joint", {"concrete": {"color": [0.5, 0.48, 0.44], "variation": 0.2, "pores": 0.1,
                                                                                      "roughness": 0.9}} if tiled else floor_materials.FILLED_JOINT)
    groove = 1 if not tiled and interior_age.amount("grime", age) > GRIMED_GROOVES else 0
    nails, features = board_features(ctx, name, material_name)
    obj, lifts = floor_build.build(ctx, name, elements, 0.0, THICKNESS[pattern], 0.12, lift, seed, [surface, joint] + nails, groove,
                                    0.0 if tiled else board_shrinkage(age, params.get("width")), features=features)
    floor = ctx.scene.objects.get(room["floor"])
    if floor is not None:
        if tiled:
            floor_materials.tile_wear(surface, joint, age, lines, seed, edges)
        interior_materials.only(floor, joint)
    record["rooms"][args["room"]]["finish"] = {"object": obj.name, "pattern": pattern, "top": THICKNESS[pattern]}
    interior_mesh.store(walls, room_build.SHELL_PROPERTY, record)
    return report(obj, elements, pattern, params, lines, quads, lifts, age)


def report(obj, elements, pattern, params, lines, quads, lifts, age):
    rows = {}
    for element in elements:
        rows.setdefault(element["row"], 0)
        rows[element["row"]] += 1
    covered = sum(room_plan.signed_area(element["polygon"]) for element in elements)
    return {"name": obj.name, "pattern": pattern, "elements": len(elements), "rows": len(rows), "covered_area": round(covered, 4),
            "joint": round(params["joint"], 5), "walking_lines": lines, "sun_patches": len(quads), "lifted": sum(1 for value in lifts if value > 0.0),
            "age": interior_age.report(age), "material": obj.data.materials[0].name,
            "standards": building_standards.describe(("plank_width", "plank_length", "plank_stagger", "herringbone_width", "floor_tile", "floor_grout"))}
