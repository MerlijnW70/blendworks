from ....core.errors import bad_args
from ....core.registry import command
from ....core.schema import EXISTS, integer, number, ref, string
from ..glass_aftercare import stress_free
from ..glass_cutting import PATTERNS, PROFILES, recorded
from ..glass_piece import load, piece_object, rebuild
from ....core.limits import FRACTION, MAX_LENGTH, TURN
from ..limits_glass import LEAST_DEPTH, LEAST_MITRE, LEAST_SLOPE, LEAST_WHEEL_EDGE, LEAST_WHEEL_RADIUS, MOST_CUTS, MOST_MITRE, MOST_SLOPE, MOST_WHEEL_RADIUS

POLISHES = ("none", "wheel", "acid")


@command(
    "glass_cut",
    "Cut the cold piece on the wheel: mitre flutes, crossing diamonds, a star on the base or flats; then leave the cuts ground or polish them.",
    {
        "name": ref(string("Glass piece to cut."), "object", EXISTS),
        "pattern": string("flutes: upright grooves; diamonds: two crossing families of grooves; star: grooves through the base centre; flats: flat facets.", list(PATTERNS)),
        "count": integer("Cuts in the pattern (per family for diamonds, lines through the centre for a star).", 1, MOST_CUTS, 16),
        "from": number("Lowest point of the cuts as a share of the side's height (star: unused).", 0.0, FRACTION, 0.1),
        "to": number("Highest point as a share of the side's height (star: reach as a share of the base radius).", 0.0, FRACTION, 0.6),
        "depth": number("Depth of the cut below the surface in metres.", LEAST_DEPTH, MAX_LENGTH, 0.002),
        "profile": string("mitre: a V-edged wheel; flat: a flat-edged wheel.", list(PROFILES), "mitre"),
        "angle": number("mitre: included angle of the V edge in degrees.", LEAST_MITRE, MOST_MITRE, 90.0),
        "width": number("Thickness of the wheel edge in metres (the facet width for flats).", LEAST_WHEEL_EDGE, MAX_LENGTH, 0.006),
        "wheel_radius": number("Radius of the wheel in metres; the cut's ends run out on it.", LEAST_WHEEL_RADIUS, MOST_WHEEL_RADIUS, 0.08),
        "slope": number("diamonds: how many cut spacings each groove turns round the piece from bottom to top.", LEAST_SLOPE, MOST_SLOPE, 1.0),
        "phase": number("Turn of the first cut round the piece in degrees.", -TURN, TURN, 0.0),
        "polish": string("none leaves the cut ground grey; wheel polishes it on cork and felt; acid polishes it in an acid bath.", list(POLISHES), "wheel"),
    },
    ["name", "pattern"],
    family="glass",
    intents=("cut crystal facets", "diamond cut a crystal bowl", "wheel cut flutes on a decanter", "star cut on the base", "polish the cuts"),
    nearest=(("boolean", "for cuts that are not wheel cuts"),),
)
def glass_cut(ctx, args):
    obj = piece_object(args["name"])
    piece = load(obj)
    if not piece.get("open") and args["pattern"] != "star":
        raise bad_args("cut the piece cold after it is opened and annealed; a piece still on the pipe cannot go to the wheel")
    if not stress_free(piece):
        raise bad_args("the piece is not annealed: its frozen-in stress would crack it on the wheel; glass_anneal it first")
    if args["from"] >= args["to"] and args["pattern"] != "star":
        raise bad_args("from must be below to")
    cut = {key: args[key] for key in ("pattern", "count", "from", "to", "depth", "profile", "angle", "width", "wheel_radius", "slope", "phase", "polish")}
    try:
        _, report = rebuild(ctx, args["name"], recorded(piece, cut))
    except ValueError as error:
        raise bad_args(str(error)) from error
    return report
