from ....core.errors import bad_args
from ....core.registry import command
from ....core.schema import names, number
from ....core.util import get_object
from ...textiles.commands.cloth import COMMON, check_spacing
from ....core.limits import MAX_LENGTH
from ...textiles.limits_textiles import COARSEST_CLOTH_SPACING, FINEST_CLOTH_SPACING, LEAST_PRESSURE, MOST_PRESSURE
from ..cad_soft import DEFAULT_PRESSURE, build_of, soften
from ..cad_vocabulary import SOFT


@command(
    "cad_soften",
    "Sew soft CAD parts (fabric, foam panels of one cover) into one cloth cover that settles under gravity and its contents over the solids around it.",
    {
        "names": names("Soft parts of one cover of a cad_build (a bag's panels, or one cushion); they become one cloth object under the first name, keeping its material and connections."),
        "fabric": COMMON["fabric"],
        "spacing": number("Distance between cloth vertices in metres; finer gives smaller folds and costs more.", FINEST_CLOTH_SPACING, MAX_LENGTH, 0.015),
        "pressure": number("Pressure of the contents in pascals: low lets the cover slump, high fills it out.", LEAST_PRESSURE, MOST_PRESSURE, DEFAULT_PRESSURE),
        "seed": COMMON["seed"],
        "age": COMMON["age"],
        "seconds": COMMON["seconds"],
        "time_limit": COMMON["time_limit"],
    },
    ["names"],
    slow=True,
    timeout=600,
    max_timeout=1800,
    family="cloth",
    intents=("make the bag soft", "the backpack is a box, make it fabric", "drape the fabric parts of a CAD model", "soft goods from CAD parts"),
    nearest=(("cloth_drape", "to drop a flat cloth over objects"), ("cloth_item", "for a cushion or tablecloth of product size")),
)
def cad_soften(ctx, args):
    check_spacing(args["spacing"], COARSEST_CLOTH_SPACING)
    parts = [get_object(name) for name in args["names"]]
    for part in parts:
        if build_of(part) is None:
            raise bad_args(f"{part.name} is not a part of a cad_build")
        if part.get("cad_material") not in SOFT:
            raise bad_args(f"{part.name} is {part.get('cad_material')}, not a soft material ({', '.join(sorted(SOFT))})")
    if len({build_of(part).name for part in parts}) > 1:
        raise bad_args("the parts of one cover belong to one cad_build")
    return soften(ctx, parts, args)
