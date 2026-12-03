from mathutils import Vector

from ..limits_wood import LEAST_PART_SIZE, LEAST_STATIONS, LONGEST_PART, STATIONS
from ....core.errors import bad_args
from ....core.limits import MAX_LENGTH, MAX_SEED
from ....core.registry import command
from ....core.schema import CREATES, EXISTS, array, boolean, integer, number, point2, ref, string, vector3
from ....core.util import require_free_name
from ...materials.timber import LATHE_ATTRIBUTE, LATHE_PITCH, LATHE_SOURCE
from ...materials.timber_species import SPECIES
from ..wood_build import new_part, part_report, set_mesh, wood_part
from ..wood_bark import BARK_SOURCE, BARK_STATES, bark_of
from ..wood_grain import CUTS, LOG_CUTS, frame_of, new_frame, store_frame
from ..wood_log import OVALITY_SOURCE, log_spec
from ..wood_sections import shaped
from ..wood_rebuild import rebuilt_by_recipe
from ..wood_turnings import TURNINGS, stations_of
from .wood_recipe import replay

EDGE = 0.0015


def axis_of(start, end):
    a, b = Vector(start), Vector(end)
    if (b - a).length < 1e-4:
        raise bad_args("start and end must be at least 0.1 mm apart")
    if (b - a).length > LONGEST_PART:
        raise bad_args(f"a part longer than {LONGEST_PART} m is not a chair part")
    return a, b


def default_up(a, b):
    direction = (b - a).normalized()
    return Vector((0.0, 0.0, 1.0)) if abs(direction.z) < 0.9 else Vector((0.0, 1.0, 0.0))


@command(
    "wood_stock",
    "Cut a blank from a log between two points: riven, flat-, quarter- or rift-sawn, a slab keeping the live edge and bark, or a whole round; sets the grain for the wood_ tools.",
    {
        "name": ref(string("Name of the new part."), "object", CREATES),
        "species": string("Species of the log.", list(SPECIES), "oak"),
        "cut": string("How the blank comes out of the log: riven (split along the grain), flat_sawn, quarter_sawn, rift_sawn, slab (sawn parallel to the log's axis, keeping its round edge and bark where the board reaches it) or round (the whole log or branch).", list(CUTS), "riven"),
        "start": vector3("One end of the blank's grain axis, in metres."),
        "end": vector3("The other end of the blank's grain axis, in metres."),
        "width": number("Size across the grain, in metres.", LEAST_PART_SIZE, MAX_LENGTH, 0.04),
        "thickness": number("Size across the grain along up, in metres.", LEAST_PART_SIZE, MAX_LENGTH, 0.04),
        "up": vector3("Direction of the thickness; default world up, or +Y for an upright blank."),
        "seed": integer("Which log and board: pith position and board colour.", 0, MAX_SEED, 0),
        "log_diameter": number("slab and round: diameter of the log or branch under the bark, in metres; default just wider than the board.", LEAST_PART_SIZE, MAX_LENGTH),
        "bark": string("slab and round: bark on the log's surface: kept tight, loose (dried and lifting) or none (bare live edge).", list(BARK_STATES), "kept"),
        "from_pith": number("slab: distance from the pith to the middle of the board along up, in metres; default the pith just below the board.", 0.0, MAX_LENGTH),
    },
    ["name", "start", "end"],
    family="shapes",
    intents=("cut a wooden blank from a log for a chair leg", "a riven billet of ash or oak", "a flat-sawn elm board for a seat"),
    nearest=(("add_primitive", "for a plain box"),),
)
def wood_stock(ctx, args):
    require_free_name(args["name"])
    a, b = axis_of(args["start"], args["end"])
    up = Vector(args["up"]) if args.get("up") else default_up(a, b)
    width, thickness = args["width"], args["thickness"]
    frame = new_frame([a, b], up, args["species"], args["cut"], width, thickness, args["seed"])
    if args["cut"] in LOG_CUTS:
        log_frame(frame, args, width, thickness)
    else:
        frame["section"] = {"kind": "board", "shape": "rect", "width": width, "thickness": thickness, "edge": EDGE, "seed": args["seed"]}
    report = part_report(new_part(ctx, args["name"], shaped(frame), frame))
    if args["cut"] in LOG_CUTS:
        report["log"] = {"diameter": round(frame["log"]["radius"] * 2.0, 4), "bark": frame["log"]["bark"], "bark_thickness": round(frame["log"]["bark_thickness"], 4),
                         "from_pith": round(-frame["pith"][1], 4), "sources": [OVALITY_SOURCE, BARK_SOURCE]}
    return report


def log_frame(frame, args, width, thickness):
    if args["cut"] == "round":
        diameter = args.get("log_diameter") or max(width, thickness)
        from_pith = 0.0
        width = thickness = diameter * 1.3
    else:
        diameter = args.get("log_diameter") or width * 1.08
        from_pith = args["from_pith"] if args.get("from_pith") is not None else thickness / 2.0 + 0.005
    if from_pith > diameter * 0.45:
        raise bad_args(f"a board {from_pith:.3f} m from the pith of a {diameter:.3f} m log is outside the log")
    frame["log"] = log_spec(diameter, args["bark"], bark_of(args["species"])["share"], args["seed"])
    frame["pith"] = [0.0, -from_pith]
    frame["width"], frame["thickness"] = min(width, diameter), min(thickness, diameter)
    frame["section"] = {"kind": "slab", "width": width, "thickness": thickness, "seed": args["seed"]}


def faceted_spans(args):
    spans = [(low, high, 4) for low, high in args.get("squares") or []] + [(low, high, 8) for low, high in args.get("octagons") or []]
    for low, high, _ in spans:
        if not 0.0 <= low < high <= 1.0:
            raise bad_args(f"a square or octagonal span runs from a fraction of the length to a larger one, within 0 to 1; got [{low}, {high}]")
    return sorted(spans)


@command(
    "wood_turn",
    "Turn a wood part on the lathe along its grain axis to a named or given profile, slightly irregular as by hand.",
    {
        "name": ref(string("Wood part to turn (from wood_stock)."), "object", EXISTS),
        "profile": string("Named turning, scaled to the part's length and diameter.", list(TURNINGS), "cylinder"),
        "stations": array(point2("[fraction of length from start, radius as a fraction of the largest]"), "Own profile instead of the named one.", LEAST_STATIONS, STATIONS),
        "diameter": number("Largest diameter in metres; default the blank's smaller size.", LEAST_PART_SIZE, MAX_LENGTH),
        "seed": integer("Seed of the turner's small errors.", 0, MAX_SEED, 0),
        "sanded": boolean("Sand the turning after the tool: the feed ridges of the skew and gouge are taken off.", False),
        "squares": array(point2("[from, to] as fractions of the length"), "Spans the lathe leaves square, as a table leg's pommels and blocks; their station size is half the side.", 0, STATIONS),
        "octagons": array(point2("[from, to] as fractions of the length"), "Spans planed octagonal; their station size is half the width across flats.", 0, STATIONS),
    },
    ["name"],
    family="shapes",
    intents=("turn a chair leg with a vase and ring on the lathe", "turn a spindle or stretcher", "a bamboo-turned leg"),
    nearest=(("lathe", "for a turned shape that is not wood"),),
)
def wood_turn(ctx, args):
    try:
        wanted = stations_of(args["profile"], args.get("stations"))
    except ValueError as error:
        raise bad_args(str(error)) from error
    rebuilt = rebuilt_by_recipe(ctx, args["name"], "stations", wanted, replay)
    if rebuilt is not None:
        return rebuilt
    obj = wood_part(args["name"])
    frame = frame_of(obj)
    diameter = args.get("diameter") or min(frame["width"], frame["thickness"])
    if diameter > min(frame["width"], frame["thickness"]) + 1e-6:
        raise bad_args(f"the blank is only {min(frame['width'], frame['thickness']):.4f} m across; cut a larger blank to turn {diameter:.4f} m")
    if len(frame["path"]) != 2:
        raise bad_args(f"{args['name']} is bent; turn a part while it is straight")
    try:
        stations = stations_of(args["profile"], args.get("stations"))
    except ValueError as error:
        raise bad_args(str(error)) from error
    frame["section"] = {"kind": "turned", "diameter": diameter, "stations": stations, "seed": args["seed"], "width": diameter, "thickness": diameter,
                        "faceted": faceted_spans(args)}
    store_frame(obj, frame)
    obj[LATHE_ATTRIBUTE] = 0.0 if args["sanded"] else LATHE_PITCH
    set_mesh(obj, shaped(frame))
    report = part_report(obj)
    report["lathe_ridges"] = {"pitch": 0.0 if args["sanded"] else LATHE_PITCH, "source": LATHE_SOURCE}
    report["profile"] = args["profile"] if not args.get("stations") else "custom"
    report["diameter"] = diameter
    report["profile_source"] = TURNINGS.get(args["profile"], {}).get("source") if not args.get("stations") else None
    return report
