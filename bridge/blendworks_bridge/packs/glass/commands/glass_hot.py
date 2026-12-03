from ....core.errors import bad_args
from ....core.registry import command
from ....core.schema import CREATES, EXISTS, integer, number, ref, string, vector3
from ....core.util import require_free_name
from ..glass_colour import OXIDES
from ..glass_data import GLASS_TYPES
from ..glass_hot import gathered, new_piece, opened, blown, reheat
from ..glass_piece import load, piece_object, rebuild, refusing_closed_bores
from ....core.limits import FRACTION, MAX_SEED
from ..limits_glass import LEAST_CRACK_OFF, LEAST_MASS, LEAST_PRESSURE, LEAST_SECONDS, LEAST_SIZE, LEAST_TEMPERATURE, LEAST_VOLUME, MOST_FLARE_START, MOST_MASS, MOST_OXIDE, MOST_PRESSURE, MOST_SECONDS, MOST_SIZE, MOST_SWING, MOST_TEMPERATURE, MOST_VOLUME

FINISHES = ("fire_polished", "cracked_off")


def reheat_fields():
    return {
        "reheat_seconds": number("Seconds in the glory hole before this step; 0 works the glass as it is.", 0.0, MOST_SECONDS, 0.0),
        "reheat_depth": number("How far into the glory hole the piece goes, as a share of its length from the far end; 1 heats it all.", 0.0, FRACTION, 1.0),
    }


@command(
    "glass_gather",
    "Gather molten glass on a blowpipe and give it the first puff: a thick parison of the chosen glass type at furnace heat, chilled on the marver.",
    {
        "name": ref(string("Name of the new glass piece."), "object", CREATES),
        "glass": string("Glass type; sets refractive index, dispersion, density, viscosity and natural tint from data (roman_natron is iron blue-green, roman_colourless decoloured).", list(GLASS_TYPES), "cristallo"),
        "mass": number("Mass of the gather in grams.", LEAST_MASS, MOST_MASS, 120.0),
        "temperature": number("Gather temperature in C.", LEAST_TEMPERATURE, MOST_TEMPERATURE, 1100.0),
        "marver_seconds": number("Seconds rolled on the marver: chills and stiffens the gather.", 0.0, MOST_SECONDS, 8.0),
        "location": vector3("Where the finished piece stands, in metres.", [0.0, 0.0, 0.0]),
        "seed": integer("Seed of the piece's small irregularities.", 0, MAX_SEED, 0),
        "oxide": string("Colouring oxide melted into the whole gather; none keeps the glass type's own tint.", ["none"] + list(OXIDES), "none"),
        "share": number("Oxide content in wt%; the result reports the colour seen through 3 mm.", 0.0, MOST_OXIDE, 0.1),
    },
    ["name"],
    family="glass",
    intents=("gather glass on a blowpipe", "start a blown glass piece", "a gob of molten glass"),
    nearest=(("lathe", "to turn a glass shape from a profile without the process"),),
)
@refusing_closed_bores
def glass_gather(ctx, args):
    require_free_name(args["name"])
    values = gathered(args["glass"], args["mass"], args["temperature"], args["marver_seconds"])
    piece = new_piece(args["glass"], values, args["location"], args["seed"])
    if args["oxide"] != "none":
        piece["oxides"] = {args["oxide"]: args["share"]}
    _, report = rebuild(ctx, args["name"], piece)
    return report


@command(
    "glass_blow",
    "Blow into the piece: the wall inflates as a viscous membrane, thinning fastest where the glass is hottest, up to a diameter or volume.",
    {
        "name": ref(string("Glass piece to blow."), "object", EXISTS),
        "pressure": number("Breath pressure in pascals; 2000-6000 is a working puff.", LEAST_PRESSURE, MOST_PRESSURE, 4000.0),
        "diameter": number("Blow until the outside is this wide, in metres.", LEAST_SIZE, MOST_SIZE),
        "volume": number("Or blow until the inside holds this many millilitres.", LEAST_VOLUME, MOST_VOLUME),
        "length": number("Or blow (with swing, to lengthen) until the piece is this long, in metres.", LEAST_SIZE, MOST_SIZE),
        "seconds": number("Most seconds of blowing; the glass cools meanwhile.", LEAST_SECONDS, MOST_SECONDS, 20.0),
        "swing": number("Pull along the piece while blowing, in g: 0 spun level, 1 hanging from the pipe, 3-8 swung in the pit to lengthen it.", 0.0, MOST_SWING, 0.0),
        **reheat_fields(),
    },
    ["name"],
    family="glass",
    intents=("blow a glass bubble", "inflate the parison", "blow the glass bigger"),
    nearest=(("glass_mould", "to blow into a mould"),),
)
@refusing_closed_bores
def glass_blow(ctx, args):
    obj = piece_object(args["name"])
    piece = reheat(load(obj), args["reheat_seconds"], args["reheat_depth"])
    until = {key: args[key] / 1e6 if key == "volume" else args[key] for key in ("diameter", "volume", "length") if key in args}
    if not until:
        raise bad_args("give diameter, volume or length to blow to")
    try:
        piece, blow_report = blown(piece, args["pressure"], until, args["seconds"], args["swing"])
    except ValueError as error:
        raise bad_args(str(error)) from error
    _, report = rebuild(ctx, args["name"], piece)
    return dict(report, blow=blow_report)


@command(
    "glass_open",
    "Crack the piece off the pipe onto the punty and open the rim with jacks while spinning; the hottest glass spreads most and thins as it opens.",
    {
        "name": ref(string("Glass piece to open."), "object", EXISTS),
        "crack_off": number("Share of the wall from the far end that stays; the rest by the pipe is the moil, cracked away.", LEAST_CRACK_OFF, FRACTION, 0.8),
        "rim_diameter": number("Rim diameter after opening, in metres.", LEAST_SIZE, MOST_SIZE),
        "start": number("Share of the wall from the far end where the opening starts to flare.", 0.0, MOST_FLARE_START, 0.4),
        "finish": string("fire_polished rounds the rim in the glory hole; cracked_off leaves it flat as broken.", list(FINISHES), "fire_polished"),
        **reheat_fields(),
    },
    ["name", "rim_diameter"],
    family="glass",
    intents=("open the rim of a glass bowl", "flare the mouth", "crack off from the blowpipe"),
    nearest=(("glass_shape", "to shape with a block, jacks or paddle"),),
)
@refusing_closed_bores
def glass_open(ctx, args):
    obj = piece_object(args["name"])
    piece = reheat(load(obj), args["reheat_seconds"], args["reheat_depth"])
    piece, open_report = opened(piece, args["crack_off"], args["rim_diameter"], args["start"], args["finish"])
    _, report = rebuild(ctx, args["name"], piece)
    return dict(report, open=open_report)
