"""The place plan schema: what an agent states about a place; every field but the place type is optional."""

from . import place_rules
from .limits_places import MAX_ELEMENT_COUNT, MAX_PLACE_ELEMENTS, MAX_PLACE_EXTENT, MAX_PLACE_VIEWS, PHRASE_LENGTH, LEAST_PLACE_EXTENT
from ...core.limits import HALF_TURN, LEAST_EYE_HEIGHT, MAX_EYE_HEIGHT, MAX_SEED, QUARTER_TURN, TURN
from ...core.limits_parts_more import DATE_LENGTH, TIME_LENGTH, TWILIGHT_DEPTH
from ...core.schema import array, integer, length, number, obj, string


ELEMENT = obj(
    {
        "what": string("What must be in the place, as a short phrase: 'oak', 'boulders along the shore', 'a table with a tablecloth'.", max_length=PHRASE_LENGTH),
        "where": string("Where it stands, as a relation: 'along the shore', 'on the table', 'under the oak', 'at the forest edge'. Default: read from what.",
                        max_length=PHRASE_LENGTH),
        "count": integer("How many, for counted elements such as chairs or boulders.", 1, MAX_ELEMENT_COUNT),
        "with": {"type": "object", "description": "Parameters of the element's command, as the catalog lists them.", "properties": {}, "required": [],
                 "additionalProperties": True},
        "turn": number("Turn about the vertical in degrees, for a subject seen from a side.", -HALF_TURN, HALF_TURN),
    },
    ["what"],
)
LOCATION = obj(
    {
        "latitude": number("Latitude in degrees, north positive.", -QUARTER_TURN, QUARTER_TURN),
        "longitude": number("Longitude in degrees, east positive.", -HALF_TURN, HALF_TURN),
        "climate": string("Climate zone; it gives the tree species and the ground cover.", place_rules.CLIMATES),
    }
)
SUN = obj(
    {
        "elevation": number("Sun height above the horizon in degrees.", -TWILIGHT_DEPTH, QUARTER_TURN),
        "azimuth": number("Compass direction of the sun, clockwise from north.", 0.0, TURN),
    },
    ["elevation", "azimuth"],
)
CAMERA = obj(
    {
        "views": array({"type": "string", "minLength": 1, "maxLength": PHRASE_LENGTH}, "Views to stand cameras for; the place type names its own.", 1,
                       MAX_PLACE_VIEWS),
        "eye_height": number("Eye height in metres for the main view.", LEAST_EYE_HEIGHT, MAX_EYE_HEIGHT),
        "mood": string("wide shows the whole place, close-up its subject, detail a part of it.", place_rules.MOODS),
    }
)
PLAN = obj(
    {
        "place": string(f"Place type: {', '.join(place_rules.PLACE_TYPES)}; another is reported as a gap with its nearest type.", max_length=PHRASE_LENGTH),
        "location": LOCATION,
        "season": string("Season; it gives the date when the plan has none.", place_rules.SEASONS),
        "date": string("Date YYYY-MM-DD.", max_length=DATE_LENGTH),
        "time": string(f"Time of day: a name ({', '.join(place_rules.CLOCK)}) or a clock time HH:MM.", max_length=TIME_LENGTH),
        "sun": SUN,
        "weather": string(f"Weather: {', '.join(place_rules.WEATHER_NAMES)}; another is reported as a gap with its nearest weather.", max_length=PHRASE_LENGTH),
        "extent": length("Size of the near land in metres (landscapes).", maximum=MAX_PLACE_EXTENT),
        "camera": CAMERA,
        "elements": array(ELEMENT, "What must be in the place.", 0, MAX_PLACE_ELEMENTS),
        "seed": integer("Seed of every stage.", 0, MAX_SEED),
        "quality": string("Quality profile: test is small and fast, final the full scene.", place_rules.QUALITIES),
    },
    ["place"],
)
PLAN["description"] = "A place plan: the place type and what the agent wants of it; the composer completes every missing field from rules."


def extent_problems(plan):
    extent = plan.get("extent")
    if extent is not None and extent < LEAST_PLACE_EXTENT:
        return [{"argument": "args.plan.extent", "value": extent, "message": f"args.plan.extent must be at least {float(LEAST_PLACE_EXTENT)} m"}]
    return []
