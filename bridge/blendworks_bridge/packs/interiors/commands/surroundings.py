"""The surroundings command: the world a house's windows look out on, built from the engine's own tools: weather and
sky, distant land, a lawn of ground cover, a hedge of shrubs, garden trees and the house across the street."""

from .. import interior_exterior, interior_materials, interior_mesh
from ....core.errors import bad_args
from ..joinery_frame import shell_of
from ....core.limits import FRACTION, MAX_LENGTH, MAX_SEED, QUARTER_TURN, TURN
from ..limits_interior import MOST_GARDEN_TREES, MOST_LAWN_ELEMENTS
from ....core.registry import command
from ....core.schema import EXISTS, boolean, described, integer, number, obj, ref, string

BRICK = {"stone": {"color": [0.33, 0.14, 0.08], "secondary_color": [0.22, 0.1, 0.06], "cell_scale": 14.0, "hard_cells": True, "crack_width": 0.08}}
ROOF_TILE = {"stone": {"color": [0.2, 0.09, 0.06], "secondary_color": [0.12, 0.06, 0.04], "cell_scale": 9.0, "hard_cells": True}}
LAWN = {"dirt": {"color": [0.06, 0.1, 0.03], "amount": 0.2, "roughness": 0.9}}
GROUND_SIZE = 60.0


def call(ctx, name, args):
    return interior_materials.call(ctx, name, args)


def grown(ctx, name, preset, seed, location, height, detail):
    call(ctx, "grow_tree", {"name": name, "preset": preset, "seed": seed, "location": [location[0], location[1], -0.05], "height": height, "limit": 0})
    call(ctx, "tree_mesh", {"name": name})
    call(ctx, "tree_leaves", {"name": f"{name}_bark", "leaves_name": f"{name}_leaves", "seed": seed, "detail": detail})
    return f"{name}_bark"


@command(
    "surroundings",
    "The world outside a room's windows from the engine's tools: weather, distant land, a lawn, a hedge, garden trees and the house across the street.",
    {
        "walls": ref(string("Walls object made by the room command."), "object", EXISTS),
        "weather": string("Weather preset of the weather command for the sky and clouds.", default="fair_cumulus"),
        "sun": described(obj({"elevation": number("Sun height above the horizon in degrees.", -QUARTER_TURN, QUARTER_TURN),
                    "azimuth": number("Compass direction of the sun in degrees, clockwise from north (+Y).", 0.0, TURN)},
                   ["elevation", "azimuth"]), "Where the sun stands, passed to the weather command."),
        "hedge": number("Distance of the hedge from the facade in metres; 0 leaves it out.", 0.0, MAX_LENGTH, 6.0),
        "trees": integer("Garden trees between the hedge and the street.", 0, MOST_GARDEN_TREES, 2),
        "street": number("Distance to the facade of the house across the street in metres; 0 leaves it out.", 0.0, MAX_LENGTH, 18.0),
        "lawn": boolean("Grow a lawn of ground cover.", True),
        "budget": integer("Lawn ground cover budget in elements.", 1, MOST_LAWN_ELEMENTS, 400_000),
        "detail": string("Leaf detail of the hedge and trees.", ["low", "full"], "full"),
        "seed": integer("Seed of the plants and the land.", 0, MAX_SEED, 0),
        "age": number("Age of the house across the street, 0 to 1.", 0.0, FRACTION, 0.5),
    },
    ["walls"],
    slow=True,
    family="interior",
    intents=("garden and street outside the windows", "view out of a window with trees and a neighbouring house"),
    nearest=(("weather", "for the sky alone"), ("ground_cover", "for a lawn alone")),
    plan=lambda args, state: state.unknown(("object", "material")),
)
def surroundings(ctx, args):
    walls, record = shell_of(ctx.scene, args["walls"])
    direction, corners = interior_exterior.outlook(record)
    if direction is None:
        raise bad_args(f"{walls.name} has no window in an outside wall to look out of")
    origin, along, width = interior_exterior.frame(direction, corners)
    weather = {"preset": args["weather"], "seed": args["seed"], "form": "sheet"}
    if "sun" in args:
        weather["sun"] = args["sun"]
    call(ctx, "weather", weather)
    ground = f"{walls.name}_ground"
    builder = interior_mesh.Builder()
    for x0, y0, x1, y1 in interior_exterior.ground_around(corners, origin, GROUND_SIZE / 2.0, record["exterior_wall"]):
        builder.face([(x0, y0, -0.02), (x1, y0, -0.02), (x1, y1, -0.02), (x0, y1, -0.02)])
    obj = builder.to_object(ctx, ground, [interior_materials.preset(ctx, f"{ground}_lawn", LAWN)])
    interior_mesh.face_up(obj.data)
    interior_mesh.metre_uvs(obj.data)
    call(ctx, "distant_land", {"name": f"{walls.name}_land", "terrain": [ground], "style": "rolling", "seed": args["seed"]})
    report = {"ground": ground, "facing": [round(value, 4) for value in direction]}
    plants = []
    if args["hedge"] > 0.0:
        spots = interior_exterior.hedge(origin, direction, along, width, args["hedge"])
        plants += [grown(ctx, f"{walls.name}_hedge_{index}", "hazel", args["seed"] + index, spot, 2.2, args["detail"]) for index, spot in enumerate(spots)]
        report["hedge"] = len(spots)
    for index, spot in enumerate(interior_exterior.trees(origin, direction, along, width, max(args["hedge"], 8.0) * 1.6, args["trees"])):
        plants.append(grown(ctx, f"{walls.name}_tree_{index}", "birch", args["seed"] + 20 + index, spot, 9.0 + 2.5 * index, args["detail"]))
    report["trees"] = args["trees"]
    if args["street"] > 0.0:
        report["neighbour"] = neighbour(ctx, walls.name, origin, direction, along, width, args)
    if args["lawn"]:
        cover = {"target": ground, "preset": "lawn", "budget": args["budget"], "seed": args["seed"], "obstacles": plants}
        call(ctx, "ground_cover", cover)
        report["lawn"] = True
    return report


def neighbour(ctx, walls, origin, direction, along, width, args):
    """The house across the street: a room shell two storeys high, windows in the facade that faces ours, a pitched roof."""
    plan, half = interior_exterior.neighbour_plan(origin, direction, along, width, args["street"])
    height = interior_exterior.NEIGHBOUR_STOREYS * interior_exterior.STOREY
    name = f"{walls}_across"
    spots = interior_exterior.neighbour_windows(origin, direction, along, half, args["street"])
    openings = [{"name": f"{name}_w{index}_{storey}", "at": list(spot), "sill": 0.9 + storey * interior_exterior.STOREY, "width": 1.1, "height": 1.4}
                for storey in range(interior_exterior.NEIGHBOUR_STOREYS) for index, spot in enumerate(spots)]
    call(ctx, "room", {"name": name, "rooms": [{"name": f"{name}_house", "plan": [list(point) for point in plan]}], "openings": openings,
                       "height": height, "age": args["age"]})
    interior_materials.preset(ctx, f"{name}_facade", BRICK)
    for opening in openings:
        call(ctx, "window", {"walls": f"{name}_walls", "opening": opening["name"], "bars": [1, 0], "seed": args["seed"]})
    eave, ridge = interior_exterior.roof(plan, height + 0.2, direction)
    builder = interior_mesh.Builder()
    for face in ((eave[0], eave[1], ridge[1], ridge[0]), (eave[2], eave[3], ridge[3], ridge[2]), (eave[1], eave[2], ridge[2]),
                 (eave[3], eave[0], ridge[0]), (eave[3], eave[2], eave[1], eave[0])):
        builder.face(list(face))
    roof = builder.to_object(ctx, f"{name}_roof", [interior_materials.preset(ctx, f"{name}_roof", ROOF_TILE)])
    interior_mesh.metre_uvs(roof.data)
    return {"walls": f"{name}_walls", "windows": len(openings), "roof": roof.name}
