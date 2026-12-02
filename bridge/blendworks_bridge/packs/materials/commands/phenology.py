"""The phenology command: the date, latitude and climate plants grow in, kept in the world for every plant pack to read."""

import bpy

from ..phenology import CLIMATES, field
from ..phenology_climate import day_of_year
from ....core import world as world_state
from ....core.errors import bad_args
from ....core.limits import QUARTER_TURN
from ....core.limits_parts_more import DATE_LENGTH
from ..limits_phenology import HIGHEST_MONTHLY_MEAN, LOWEST_MONTHLY_MEAN, NORMAL_MONTHS
from ....core.registry import command
from ....core.schema import array, number, string


def checked_date(text):
    parts = text.split("-")
    if len(parts) != 3 or not all(part.isdigit() for part in parts) or len(parts[0]) != 4:
        raise bad_args(f"date {text} is not YYYY-MM-DD")
    month, day = int(parts[1]), int(parts[2])
    if not 1 <= month <= NORMAL_MONTHS or not 1 <= day <= (29 if month == 2 else 30 if month in (4, 6, 9, 11) else 31):
        raise bad_args(f"date {text} has no such day")
    day_of_year(text)
    return text


@command(
    "phenology",
    "Set the date, latitude and climate plants grow in; grass, reeds, trees and litter then follow the season, and the report gives each group's state.",
    {
        "date": string("Date YYYY-MM-DD.", max_length=DATE_LENGTH),
        "latitude": number("Latitude in degrees, north positive; it sets the day length and the hemisphere.", -QUARTER_TURN, QUARTER_TURN, 52.0),
        "climate": string("Climate whose monthly temperature normals drive the plants.", list(CLIMATES), "temperate"),
        "temperatures": array({"type": "number", "minimum": LOWEST_MONTHLY_MEAN, "maximum": HIGHEST_MONTHLY_MEAN}, "Measured monthly mean temperatures in C, January first, used instead of the climate's normals.", NORMAL_MONTHS, NORMAL_MONTHS),
    },
    ["date"],
    family="natural",
    intents=("autumn colours on the trees", "winter grass and bare trees", "vegetation for a date and place"),
    nearest=(("weather", "for the sky and the sun on that date"),),
)
def phenology(ctx, args):
    section = {"date": checked_date(args["date"]), "latitude": args["latitude"], "climate": args["climate"]}
    if "temperatures" in args:
        section["temperatures"] = list(args["temperatures"])
    scene = ctx.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    world_state.write(scene.world, phenology=section)
    return field(section).summary()
