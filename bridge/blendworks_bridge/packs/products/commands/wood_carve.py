from ....core.errors import bad_args
from ..limits_wood import CARVE_DEPTH, LEAST_OUTLINE_POINTS
from ....core.limits import MAX_LENGTH, FRACTION, MAX_CURVE_POINTS, MAX_SEED
from ....core.registry import command
from ....core.schema import EXISTS, integer, number, points2, ref, string
from ..wood_build import part_report, set_mesh, wood_part
from ..wood_grain import frame_of, store_frame
from ..wood_dress import DISH_SOURCE
from ..wood_seat import SADDLE_SOURCE, TOOLS
from ..wood_sections import shaped


def board_part(name, kinds):
    obj = wood_part(name)
    frame = frame_of(obj)
    if frame["section"]["kind"] not in kinds or (len(frame["path"]) != 2 and not frame.get("straight")) or (frame["section"]["kind"] == "slab" and frame.get("straight")):
        raise bad_args(f"{name} is not a straight board ({', '.join(kinds)})")
    return obj, frame


@command(
    "wood_saw",
    "Saw a board's outline with a bow saw, drawn on its face: x along the grain, y across, from the centre, in metres; a slab keeps its live edge where the outline runs past it.",
    {
        "name": ref(string("Board to saw (from wood_stock)."), "object", EXISTS),
        "outline": points2("Closed outline on the board's face as [x, y] in metres: x along the grain from the middle of the blank (-length/2 to +length/2), y across it (-width/2 to +width/2); a bent board is sawn as if flat and keeps its bend.", LEAST_OUTLINE_POINTS, MAX_CURVE_POINTS),
        "edge": number("Edge rounding in metres.", 0.0, MAX_LENGTH, 0.002),
    },
    ["name", "outline"],
    family="shapes",
    intents=("saw a chair seat outline from a board", "cut a shaped back slat", "saw a curved arm"),
    nearest=(("extrude_outline", "for a flat plate that is not wood"),),
)
def wood_saw(ctx, args):
    obj, frame = board_part(args["name"], ("board", "sawn", "shaved", "slab"))
    xs = [point[0] for point in args["outline"]]
    ys = [point[1] for point in args["outline"]]
    flat = frame.get("straight", frame)["path"]
    length = sum((a - b) ** 2 for a, b in zip(flat[0], flat[-1])) ** 0.5
    wider = frame["section"]["kind"] != "slab" and max(ys) - min(ys) > frame["section"]["width"] + 1e-6
    if max(xs) - min(xs) > length + 1e-6 or wider:
        raise bad_args(f"the outline needs {max(xs) - min(xs):.3f} x {max(ys) - min(ys):.3f} m; the board is {length:.3f} x {frame['section']['width']:.3f} m")
    if frame["section"]["kind"] == "slab":
        frame["section"] = dict(frame["section"], outline=[list(point) for point in args["outline"]])
    else:
        frame["section"] = {"kind": "sawn", "outline": [list(point) for point in args["outline"]], "edge": args["edge"], "width": frame["section"]["width"],
                            "thickness": frame["section"]["thickness"]}
    store_frame(obj, frame)
    set_mesh(obj, shaped(frame))
    return part_report(obj)


@command(
    "wood_carve",
    "Hollow a sawn board's top into a saddle with adze and travisher, leaving the tool's facets, a pommel, a flat deck at the rim and a bevel underneath.",
    {
        "name": ref(string("Sawn board or slab to carve (after wood_saw, or a slab from wood_stock)."), "object", EXISTS),
        "shape": string("saddle: sit-bone hollows and a pommel (Windsor seats); dish: one round hollow with a flat rim (stools).", ["saddle", "dish"], "saddle"),
        "depth": number("Depth of the hollows at the sit bones, in metres.", 0.0, MAX_LENGTH, 0.022),
        "front": string("Which side of the board is the front: -y or +y in the board's face coordinates.", ["-y", "+y"], "-y"),
        "tool": string("Last tool over the hollow: travisher (fine scoops), adze (coarse) or scraper (smooth).", list(TOOLS), "travisher"),
        "deck": number("Share of the way in from the rim that stays flat for the spindles.", 0.0, FRACTION, 0.2),
        "front_drop": number("How far the front edge is rolled down for the thighs, in metres.", 0.0, CARVE_DEPTH, 0.006),
        "bevel": number("Width of the bevel under the edge, in metres.", 0.0, CARVE_DEPTH, 0.016),
        "back_bevel": number("Share of the bevel kept along the back, where the spindles need the full thickness.", 0.0, FRACTION, 0.35),
        "bevel_height": number("Share of the thickness the bevel rises.", 0.0, FRACTION, 0.55),
        "edge": number("Rounding of the top edge, in metres.", 0.0, MAX_LENGTH, 0.003),
        "seed": integer("Seed of the tool strokes.", 0, MAX_SEED, 0),
    },
    ["name"],
    family="shapes",
    intents=("carve a saddled Windsor seat", "hollow a seat with an adze and travisher", "dish a stool top"),
    nearest=(("boolean", "to cut a hollow with another mesh"),),
)
def wood_carve(ctx, args):
    obj, frame = board_part(args["name"], ("sawn", "carved", "slab"))
    carve = {key: args[key] for key in ("shape", "depth", "front", "tool", "deck", "front_drop", "bevel", "back_bevel", "bevel_height", "edge")}
    if args["depth"] > frame["thickness"] * 0.6:
        raise bad_args(f"a {args['depth'] * 1000:.0f} mm hollow leaves too little of a {frame['thickness'] * 1000:.0f} mm board")
    kind = "slab" if frame["section"]["kind"] == "slab" else "carved"
    frame["section"] = dict(frame["section"], kind=kind, carve=carve, seed=args["seed"])
    store_frame(obj, frame)
    set_mesh(obj, shaped(frame))
    report = part_report(obj)
    report["carve"] = {"shape": args["shape"], "tool": args["tool"], "tool_source": TOOLS[args["tool"]]["source"], "shape_source": SADDLE_SOURCE if args["shape"] == "saddle" else DISH_SOURCE}
    return report
