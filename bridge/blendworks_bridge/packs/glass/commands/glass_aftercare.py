from ....core.errors import bad_args
from ....core.registry import command
from ....core.schema import EXISTS, number, ref, string
from ..glass_aftercare import FINISHES, SETTINGS, aged, annealed, annealing_point, finished
from ..glass_piece import load, piece_object, rebuild
from ....core.limits import FRACTION
from ..limits_glass import LEAST_BURIAL_STRENGTH, LEAST_SOAK_HOURS, LEAST_TEMPERATURE, MOST_BURIAL_STRENGTH, MOST_SOAK_HOURS, MOST_TEMPERATURE, MOST_YEARS


def rebuilt_with(ctx, name, change):
    try:
        piece, step_report = change(load(piece_object(name)))
    except ValueError as error:
        raise bad_args(str(error)) from error
    _, report = rebuild(ctx, name, piece)
    return report, step_report


@command(
    "glass_anneal",
    "Soak the finished piece in the lehr so its frozen-in stress relaxes; an unannealed piece cracks on the cutting wheel.",
    {
        "name": ref(string("Glass piece to anneal."), "object", EXISTS),
        "temperature": number("Soak temperature in C. Default: the glass type's annealing point (10^12 Pa s).", LEAST_TEMPERATURE, MOST_TEMPERATURE),
        "hours": number("Hours at the soak temperature.", LEAST_SOAK_HOURS, MOST_SOAK_HOURS, 2.0),
    },
    ["name"],
    family="glass",
    intents=("anneal the glass", "lehr soak", "relieve stress before cutting"),
    nearest=(("glass_cut", "to cut the annealed piece"),),
)
def glass_anneal(ctx, args):
    soak = args.get("temperature")
    report, step = rebuilt_with(ctx, args["name"], lambda piece: annealed(piece, soak if soak is not None else annealing_point(piece["glass"]), args["hours"]))
    return dict(report, anneal=step)


@command(
    "glass_finish",
    "Finish the surface: fire-polish the rim, acid-polish the cuts, or frost a band of the outside by acid etching or sandblasting.",
    {
        "name": ref(string("Glass piece to finish."), "object", EXISTS),
        "process": string("fire_polish, acid_polish, acid_etch (satin frost) or sandblast (coarse frost).", list(FINISHES)),
        "from": number("acid_etch, sandblast: lowest point of the band as a share of the height.", 0.0, FRACTION, 0.0),
        "to": number("acid_etch, sandblast: highest point of the band as a share of the height.", 0.0, FRACTION, 1.0),
    },
    ["name", "process"],
    family="glass",
    intents=("frost the glass", "satin acid etch", "sandblast a band", "acid polish the cut crystal", "fire polish the rim"),
    nearest=(("glass_cut", "for wheel cuts"),),
)
def glass_finish(ctx, args):
    if args["from"] >= args["to"]:
        raise bad_args("from must be below to")
    report, step = rebuilt_with(ctx, args["name"], lambda piece: finished(piece, args["process"], args["from"], args["to"]))
    return dict(report, finish=step)


@command(
    "glass_age",
    "Age the piece by its life: years on a table wear its foot ring, years on display gather dust on upward faces, years buried weather it iridescent.",
    {
        "name": ref(string("Glass piece to age."), "object", EXISTS),
        "years": number("Years of that life.", 0.0, MOST_YEARS, 10.0),
        "setting": string("table: used daily; display: on a shelf, uncleaned; burial: in damp soil.", list(SETTINGS), "table"),
        "strength": number("burial: how aggressive the soil water is, times the reference leaching rate; the film grows as its square root.", LEAST_BURIAL_STRENGTH, MOST_BURIAL_STRENGTH, 1.0),
        "coverage": number("burial: share of the surface the seeping water reaches; the rest stays unweathered.", 0.0, FRACTION, 0.7),
    },
    ["name"],
    family="glass",
    intents=("age the glass", "worn foot ring", "dusty old glass", "iridescent weathering of excavated glass", "Roman glass patina"),
    nearest=(("glass_finish", "for a deliberate frost or polish"),),
)
def glass_age(ctx, args):
    report, step = rebuilt_with(ctx, args["name"], lambda piece: aged(piece, args["years"], args["setting"], args["strength"], args["coverage"]))
    return dict(report, age=step)
