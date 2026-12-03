from ....core.errors import bad_args
from ....core.registry import command
from ....core.schema import EXISTS, integer, number, points2, ref, string
from ..glass_hot import reheat
from ..glass_moulding import mould_blown
from ..glass_piece import load, piece_object, rebuild, refusing_closed_bores
from ..glass_ribs import moulded
from ..glass_tools import blocked, jacked, paddled
from .glass_hot import reheat_fields
from ....core.limits import FRACTION, MAX_LENGTH
from ..limits_glass import LEAST_BLOCK_SIZE, LEAST_JAW_WIDTH, LEAST_MOULD_POINTS, LEAST_PRESSURE, LEAST_REACH, LEAST_RIBS, LEAST_SECONDS, LEAST_SIZE, MOST_BLOCK_SIZE, MOST_JAW_WIDTH, MOST_MOULD_POINTS, MOST_PRESSURE, MOST_RIBS, MOST_SECONDS, MOST_SIZE

TOOLS = ("block", "jacks", "paddle", "optic")
FORMS = ("cone", "round")


@command(
    "glass_shape",
    "Shape the hot piece: a wet block (cone or round cup), jacks that neck it, a paddle that flattens the base, or an optic mould that ribs the gather.",
    {
        "name": ref(string("Glass piece to shape."), "object", EXISTS),
        "tool": string("Tool to use.", list(TOOLS)),
        "form": string("block: cup form.", list(FORMS), "cone"),
        "size": number("block: half angle of the cone in degrees, or radius of the round cup in metres.", LEAST_BLOCK_SIZE, MOST_BLOCK_SIZE, 25.0),
        "reach": number("block: share of the wall from the base the block covers; optic: share of the gather pressed into the mould.", LEAST_REACH, FRACTION, 1.0),
        "at": number("jacks: place along the wall from the base (0) to the rim (1).", 0.0, FRACTION, 0.9),
        "diameter": number("jacks: diameter the jacks squeeze to; paddle: diameter of the flat base, in metres.", LEAST_SIZE, MOST_SIZE),
        "width": number("jacks: width of the jaws as a share of the wall length.", LEAST_JAW_WIDTH, MOST_JAW_WIDTH, 0.06),
        "ribs": integer("optic: number of ribs in the mould.", LEAST_RIBS, MOST_RIBS, 12),
        "depth": number("optic: rib depth in metres.", 0.0, MAX_LENGTH, 0.002),
    },
    ["name", "tool"],
    family="glass",
    intents=("shape a conical bowl with a block", "neck the glass with jacks", "flatten the base with a paddle", "optic mould ribs"),
    nearest=(("glass_mould", "to blow into a full mould"),),
)
@refusing_closed_bores
def glass_shape(ctx, args):
    obj = piece_object(args["name"])
    piece = load(obj)
    tool = args["tool"]
    if tool == "block":
        size = args["size"] if args["form"] == "cone" else min(args["size"], 1.0)
        piece, shape_report = blocked(piece, args["form"], size, args["reach"])
    elif tool == "paddle":
        if "diameter" not in args:
            raise bad_args("the paddle needs the diameter of the flat base")
        try:
            piece, shape_report = paddled(piece, args["diameter"])
        except ValueError as error:
            raise bad_args(str(error)) from error
    elif tool == "jacks":
        if "diameter" not in args:
            raise bad_args("jacks need the diameter to squeeze to")
        piece, shape_report = jacked(piece, args["at"], args["diameter"], args["width"])
    else:
        piece, shape_report = moulded(piece, args["ribs"], args["depth"], args["reach"])
    _, report = rebuild(ctx, args["name"], piece)
    return dict(report, shape=shape_report)


@command(
    "glass_mould",
    "Lower the parison into an open mould, its rim at the pipe, and blow it full: glass touching the mould chills and stops, the rest stretches on.",
    {
        "name": ref(string("Glass piece to blow into the mould."), "object", EXISTS),
        "profile": points2("Inside of the mould as [radius, height] points in metres, from its bottom up; it is turned around the piece's axis.", LEAST_MOULD_POINTS, MOST_MOULD_POINTS),
        "pressure": number("Breath pressure in pascals.", LEAST_PRESSURE, MOST_PRESSURE, 4000.0),
        "seconds": number("Most seconds of blowing in the mould.", LEAST_SECONDS, MOST_SECONDS, 20.0),
        **reheat_fields(),
    },
    ["name", "profile"],
    family="glass",
    intents=("blow the vase into a mould", "mould-blown glass", "blow into a teardrop mould"),
    nearest=(("glass_blow", "to blow free"),),
)
@refusing_closed_bores
def glass_mould(ctx, args):
    obj = piece_object(args["name"])
    piece = reheat(load(obj), args["reheat_seconds"], args["reheat_depth"])
    if any(radius <= 0.0 for radius, _ in args["profile"]):
        raise bad_args("every mould radius must be positive; start a flat bottom at the axis with a small radius such as 0.001 m")
    try:
        piece, mould_report = mould_blown(piece, args["profile"], args["pressure"], args["seconds"])
    except ValueError as error:
        raise bad_args(str(error)) from error
    _, report = rebuild(ctx, args["name"], piece)
    return dict(report, mould=mould_report)
