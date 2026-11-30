"""The stairs command: a straight or quarter-turn stair from the rise and going rules, with handrail and balusters."""

from .. import building_standards, interior_age, interior_materials, joinery_materials, stair_build, stair_rules
from ..floor_materials import WOODS, age_floor
from ....core.limits import FRACTION, HALF_TURN, MAX_SEED
from ..limits_interior import (HIGHEST_HANDLE, HIGHEST_STAIR, LOWEST_HANDLE, LOWEST_STAIR, NARROWEST_STAIR, THICKEST_PROFILE, THINNEST_PROFILE, WIDEST_STAIR)
from ....core.registry import command
from ....core.errors import bad_args
from ....core.schema import CREATES, integer, length, number, ref, string, vector3

RULE_KEYS = ("stair_rise", "stair_going", "stair_step_rule", "stair_pitch", "handrail_height", "nosing", "stair_width")


@command(
    "stairs",
    "A straight or quarter-turn stair whose rise and going keep 2R + G, rise, going and pitch in the cited ranges, with handrail and balusters.",
    {
        "name": ref(string("Object name.", default="Stairs"), "object", CREATES),
        "rise": number("Total rise floor to floor in metres.", LOWEST_STAIR, HIGHEST_STAIR, 2.8),
        "shape": string("straight, or quarter_turn with a square landing halfway.", ["straight", "quarter_turn"], "straight"),
        "turn": string("quarter_turn: the side the upper flight turns to.", ["left", "right"], "left"),
        "width": length(f"Clear width of the flight in metres, {NARROWEST_STAIR.plain()} to {WIDEST_STAIR.plain()}.", building_standards.value("stair_width")),
        "riser": number("Wanted rise of one step in metres; the nearest that divides the total rise is used (Approved Document K: 150 to 220 mm).",
                        THINNEST_PROFILE, THICKEST_PROFILE),
        "going": number("Going of one step in metres. Default: 630 mm minus twice the rise (DIN 18065).",
                        THINNEST_PROFILE, THICKEST_PROFILE),
        "nosing": number("Nosing projection in metres.", 0.0, THINNEST_PROFILE, building_standards.value("nosing")),
        "handrail_height": number("Handrail height above the pitch line in metres (Approved Document K: 0.9 to 1.0 m).",
                                  LOWEST_HANDLE, HIGHEST_HANDLE,
                                  building_standards.value("handrail_height")),
        "rail_side": string("Side of the handrail seen going up.", ["left", "right"], "right"),
        "location": vector3("Foot of the first riser, at the left edge seen going up, in metres.", [0.0, 0.0, 0.0]),
        "heading": number("Direction the stair climbs, degrees from the x axis.", -HALF_TURN, HALF_TURN, 0.0),
        "age": number("Age from 0, new, to 1, worn: treads worn on the walking line.", 0.0, FRACTION, interior_age.LIVED_IN),
        "seed": integer("Seed of the wear.", 0, MAX_SEED, 0),
    },
    family="interior",
    intents=("staircase between floors", "quarter turn stair with landing", "stairs with handrail and balusters"),
    nearest=(("room", "for the rooms the stair joins"),),
    plan=lambda args, state: state.unknown(("object", "material")),
)
def stairs(ctx, args):
    if not NARROWEST_STAIR <= args["width"] <= WIDEST_STAIR:
        raise bad_args(f"width {args['width']} m is outside {NARROWEST_STAIR.plain()} to {WIDEST_STAIR.plain()} m (limits {NARROWEST_STAIR.key}, {WIDEST_STAIR.key})")
    rule = stair_rules.solve(args["rise"], args.get("riser"), args.get("going"), args["nosing"], args["handrail_height"])
    counts = stair_rules.flights(rule["risers"], args["shape"])
    name = args["name"]
    age = args["age"]
    tread = interior_materials.preset(ctx, f"{name}_tread", {"wood": dict(WOODS["oak"], ring_density=120.0, roughness=0.42, grain="x")})
    materials = {"tread": tread, "paint": joinery_materials.paint(ctx, f"{name}_paint", age),
                 "rail": interior_materials.preset(ctx, f"{name}_rail", {"wood": dict(WOODS["walnut"], ring_density=140.0, roughness=0.35)})}
    obj, info = stair_build.build(ctx, name, args, rule, counts, materials)
    age_floor(tread, WOODS["oak"], age, [info["walking_line"]], [], args["seed"])
    joinery_materials.finger_marks(materials["rail"], [], age)
    joinery_materials.up_facing_dust(materials["paint"], age, 0.5)
    return {"name": obj.name, "risers": rule["risers"], "treads": rule["treads"], "rise": round(rule["rise"], 4), "going": round(rule["going"], 4),
            "step_rule": round(rule["step_rule"], 4), "pitch": round(rule["pitch"], 2), **info,
            "standards": building_standards.describe(RULE_KEYS)}
