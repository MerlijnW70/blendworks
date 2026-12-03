from ....core.errors import bad_args
from ....core.registry import command
from ....core.schema import EXISTS, boolean, integer, number, ref, string
from ..glass_filigrana import KINDS, LAYERS, picked_up, twisted
from ..glass_colour import OXIDES
from ..glass_applied import APPLIED_KINDS, applied
from ..glass_parts import balustered, footed, knopped, pulled, winged
from ..glass_piece import load, piece_object, rebuild, refusing_closed_bores
from ....core.limits import FRACTION, TURN
from ..limits_glass import LEAST_CANES, LEAST_MASS, LEAST_SECONDS, LEAST_SIZE, LEAST_TEMPERATURE, LEAST_THREADS, MOST_APPLIED, MOST_CANES, MOST_CANE_PITCH, MOST_FLATNESS, MOST_MASS, MOST_OXIDE, MOST_SECONDS, MOST_SIZE, MOST_TEMPERATURE, MOST_THREADS, MOST_TURNS, MOST_WING_CRESTS, MOST_WING_LOOPS

ATTACHMENTS = ("foot", "knop", "merese", "baluster", "wing", "prunt", "raspberry", "trail")


@command(
    "glass_pull",
    "Add a gob at the base of the piece and draw it into a stem with tweezers: the hot middle draws thinnest, the cooler ends stay thick.",
    {
        "name": ref(string("Glass piece to pull a stem from."), "object", EXISTS),
        "mass": number("Mass of the gob in grams.", LEAST_MASS, MOST_MASS, 25.0),
        "length": number("Stem length in metres.", LEAST_SIZE, MOST_SIZE, 0.05),
        "hot": number("Temperature of the hottest middle in C.", LEAST_TEMPERATURE, MOST_TEMPERATURE, 950.0),
        "cold": number("Temperature of the held ends in C.", LEAST_TEMPERATURE, MOST_TEMPERATURE, 820.0),
        "seconds": number("Seconds the draw takes.", LEAST_SECONDS, MOST_SECONDS, 6.0),
    },
    ["name"],
    family="glass",
    intents=("pull a stem on a wine glass", "draw a glass stem", "drawn stem goblet"),
    nearest=(("glass_attach", "to apply a foot, knop or wings"),),
)
@refusing_closed_bores
def glass_pull(ctx, args):
    obj = piece_object(args["name"])
    try:
        piece, pull_report = pulled(load(obj), args["mass"], args["length"], args["hot"], args["cold"], args["seconds"])
    except ValueError as error:
        raise bad_args(str(error)) from error
    _, report = rebuild(ctx, args["name"], piece)
    return dict(report, pull=pull_report)


@command(
    "glass_attach",
    "Apply hot glass: a foot, a knop, merese or baluster on the stem, wings of pincered cane, or prunts, raspberry prunts and wound trails fused onto the wall.",
    {
        "name": ref(string("Glass piece to attach to."), "object", EXISTS),
        "kind": string("What to apply.", list(ATTACHMENTS)),
        "mass": number("Mass of the applied gob in grams.", LEAST_MASS, MOST_MASS, 20.0),
        "diameter": number("foot: diameter in metres after spinning open.", LEAST_SIZE, MOST_SIZE, 0.075),
        "rise": number("foot: how far the centre rises above the edge (a conical foot), in metres.", 0.0, MOST_SIZE, 0.006),
        "fold": number("foot: width of the edge folded under, in metres; 0 is a plain foot.", 0.0, MOST_SIZE, 0.004),
        "at": number("knop, merese: place along the stem from its top (0) to its foot (1); prunt, raspberry: height on the wall as a share of the side's height.", 0.0, FRACTION, 0.3),
        "flatness": number("knop 0.0-0.4 round, merese about 0.8: how much the jacks flatten the gob.", 0.0, MOST_FLATNESS, 0.2),
        "length": number("baluster, wing: length along the stem in metres.", LEAST_SIZE, MOST_SIZE, 0.03),
        "inverted": boolean("baluster: wide end up (an inverted baluster).", True),
        "reach": number("wing: how far the wing reaches out from the stem, in metres.", LEAST_SIZE, MOST_SIZE, 0.02),
        "loops": integer("wing: loops the cane is wound into (2 makes a figure of eight).", 1, MOST_WING_LOOPS, 2),
        "cane_diameter": number("wing: diameter of the wound cane in metres.", LEAST_SIZE, MOST_SIZE, 0.003),
        "crests": integer("wing: pincered crests along the wing.", 0, MOST_WING_CRESTS, 14),
        "count": integer("wing: wings round the stem; prunt, raspberry: blobs in a ring round the wall.", 1, MOST_APPLIED, 2),
        "oxide": string("wing, prunt, raspberry, trail: colouring oxide of the applied glass; none is the body glass.", ["none"] + list(OXIDES), "none"),
        "share": number("wing, prunt, raspberry, trail: oxide content in wt%.", 0.0, MOST_OXIDE, 0.05),
        "angle": number("prunt, raspberry, trail: turn round the piece of the first one, in degrees.", -TURN, TURN, 0.0),
        "size": number("prunt, raspberry: width of the blob; trail: thickness of the thread, in metres.", LEAST_SIZE, MOST_SIZE, 0.01),
        "height": number("prunt, raspberry: how far the blob stands out from the wall, in metres.", LEAST_SIZE, MOST_SIZE, 0.003),
        "from": number("trail: where the thread starts, as a share of the side's height.", 0.0, FRACTION, 0.8),
        "to": number("trail: where it ends.", 0.0, FRACTION, 0.9),
        "turns": number("trail: turns wound round the piece.", 0.0, MOST_TURNS, 3.0),
    },
    ["name", "kind"],
    family="glass",
    intents=("attach a foot to a goblet", "folded foot", "add a knop or merese to the stem", "blue prunts on the wall", "raspberry prunt", "wind a trail of thread round the rim"),
    nearest=(("glass_pull", "to draw a stem"),),
)
@refusing_closed_bores
def glass_attach(ctx, args):
    obj = piece_object(args["name"])
    piece = load(obj)
    try:
        if args["kind"] == "foot":
            piece, attach_report = footed(piece, args["mass"], args["diameter"], args["rise"], args["fold"])
        elif args["kind"] == "baluster":
            piece, attach_report = balustered(piece, args["mass"], args["at"], args["length"], args["diameter"], args["inverted"])
        elif args["kind"] in APPLIED_KINDS:
            item = {key: args[key] for key in ("kind", "at", "angle", "count", "size", "height", "from", "to", "turns", "oxide", "share")}
            piece, attach_report = applied(piece, item)
        elif args["kind"] == "wing":
            oxide = None if args["oxide"] == "none" else args["oxide"]
            piece, attach_report = winged(piece, args["at"], args["length"], args["reach"], args["loops"], args["cane_diameter"], args["crests"],
                                          args["count"], oxide, args["share"])
        else:
            flatness = args["flatness"] if args["kind"] == "knop" else max(args["flatness"], 0.75)
            piece, attach_report = knopped(piece, args["mass"], args["at"], flatness)
    except ValueError as error:
        raise bad_args(str(error)) from error
    _, report = rebuild(ctx, args["name"], piece)
    return dict(report, attach=attach_report)


@command(
    "glass_cane",
    "Pick up white-thread canes on the gather: a_fili (one thread) or a_retorti (threads twisted in each cane); two layers of opposite twist make reticello and trap air.",
    {
        "name": ref(string("Glass piece (a gather still on the pipe)."), "object", EXISTS),
        "kind": string("Cane type.", list(KINDS), "a_retorti"),
        "count": integer("Canes laid side by side round the gather.", LEAST_CANES, MOST_CANES, 24),
        "cane_diameter": number("Cane diameter in metres.", LEAST_SIZE, MOST_SIZE, 0.003),
        "threads": integer("a_retorti: white threads in each cane.", LEAST_THREADS, MOST_THREADS, 6),
        "thread_diameter": number("White thread diameter in metres at pickup.", LEAST_SIZE, MOST_SIZE, 0.0006),
        "pitch": number("a_retorti: turns of the threads per metre of cane, from twisting the cane as it was pulled.", 0.0, MOST_CANE_PITCH, 150.0),
        "twist": number("Turns this layer of canes was twisted on its own before being joined to the piece; opposite signs in two layers make reticello.", -MOST_TURNS, MOST_TURNS, 0.0),
        "layer": string("outer sits under the skin, inner inside the canes already there.", list(LAYERS), "outer"),
        "phase": number("Angle in degrees of the first cane.", -TURN, TURN, 0.0),
    },
    ["name"],
    family="glass",
    intents=("latticino filigrana canes in a goblet", "reticello net glass", "white twisted canes in clear glass"),
    nearest=(("glass_case", "for whole colour layers"),),
)
@refusing_closed_bores
def glass_cane(ctx, args):
    import math
    obj = piece_object(args["name"])
    piece = load(obj)
    if piece["open"]:
        raise bad_args("canes are picked up on a gather still on the pipe; use glass_cane before glass_open")
    try:
        piece, cane_report = picked_up(piece, args["kind"], args["count"], args["cane_diameter"], args["threads"], args["thread_diameter"],
                                       args["pitch"], args["twist"], args["layer"], math.radians(args["phase"]))
    except ValueError as error:
        raise bad_args(str(error)) from error
    _, report = rebuild(ctx, args["name"], piece)
    return dict(report, cane=cane_report)


@command(
    "glass_twist",
    "Twist the hot piece: the far end is turned against the pipe, the hottest parts twist most, and canes and ribs in the wall become spirals.",
    {
        "name": ref(string("Glass piece to twist."), "object", EXISTS),
        "turns": number("Turns of the far end against the pipe; negative twists the other way.", -MOST_TURNS, MOST_TURNS, 1.0),
    },
    ["name"],
    family="glass",
    intents=("twist the canes into a spiral", "twisted ribs", "spiral optic"),
    nearest=(("glass_cane", "to pick up canes first"),),
)
@refusing_closed_bores
def glass_twist(ctx, args):
    obj = piece_object(args["name"])
    piece, twist_report = twisted(load(obj), args["turns"])
    _, report = rebuild(ctx, args["name"], piece)
    return dict(report, twist=twist_report)
