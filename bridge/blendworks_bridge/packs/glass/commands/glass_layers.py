from ....core.errors import bad_args
from ....core.registry import command
from ....core.schema import EXISTS, number, ref, string
from ..glass_casing import SIDES, cased
from ..glass_colour import OPACIFIERS, OXIDES
from ..glass_piece import load, piece_object, rebuild, refusing_closed_bores
from ..limits_glass import LEAST_MASS, LEAST_OPACIFIER, LEAST_TEMPERATURE, MOST_MASS, MOST_OPACIFIER, MOST_OXIDE, MOST_TEMPERATURE


@command(
    "glass_case",
    "Case the gather in a layer of coloured, opal or clear glass that keeps its share of the wall through blowing.",
    {
        "name": ref(string("Glass piece to case."), "object", EXISTS),
        "side": string("outer: the colour layer covers the outside; inner: it lines the inside.", list(SIDES), "outer"),
        "mass": number("Mass of the casing glass in grams.", LEAST_MASS, MOST_MASS, 20.0),
        "temperature": number("Temperature of the casing glass in C.", LEAST_TEMPERATURE, MOST_TEMPERATURE, 1100.0),
        "oxide": string("Colouring oxide of the layer; none is clear.", ["none"] + list(OXIDES), "none"),
        "share": number("Oxide content of the layer in wt%.", 0.0, MOST_OXIDE, 0.1),
        "opacifier": string("Crystals that make the layer opal or opaque white; none keeps it clear.", ["none"] + list(OPACIFIERS), "none"),
        "volume_share": number("Volume share of the opacifying crystals.", LEAST_OPACIFIER, MOST_OPACIFIER, 0.02),
    },
    ["name"],
    family="glass",
    intents=("case the vase in cobalt blue", "cobalt over opal white", "cased colour layers", "opal white lining"),
    nearest=(("glass_cane", "for threads of colour instead of whole layers"),),
)
@refusing_closed_bores
def glass_case(ctx, args):
    obj = piece_object(args["name"])
    piece = load(obj)
    if args["oxide"] == "none" and args["opacifier"] == "none" and not piece.get("layers"):
        raise bad_args("a clear casing over a clear gather is one gather; case a colour or opal layer first")
    oxides = {} if args["oxide"] == "none" else {args["oxide"]: args["share"]}
    piece, case_report = cased(piece, args["side"], args["mass"], args["temperature"], oxides, args["opacifier"], args["volume_share"])
    _, report = rebuild(ctx, args["name"], piece)
    return dict(report, case=case_report)
