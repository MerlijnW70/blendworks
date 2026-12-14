from ....core.errors import bad_args, failed
from ....core.limits import MAX_LENGTH
from ....core.registry import command
from ....core.schema import EXISTS, array, integer, number, obj, point2, points2, ref, string
from ..limits_wood import LEAST_OUTLINE_POINTS
from ..tracery.limits import LEAST_BAR, LEAST_FOILS, MOST_CUSP, MOST_EDGE, MOST_FOILS, MOST_OPENINGS, MOST_OUTLINE_POINTS
from ..tracery.piercing import PATTERNS, pierce

OPENING = obj({
    "kind": string("outline: a closed polygon sawn straight through; tracery: a pattern struck inside a circle.", ["outline", "tracery"]),
    "points": points2("outline: the closed polygon as [x, y] on the face, x along the grain from the middle, y across, in metres.", LEAST_OUTLINE_POINTS, MOST_OUTLINE_POINTS),
    "centre": point2("tracery: centre of the circle on the face, [x, y] in metres."),
    "radius": number("tracery: radius of the circle in metres.", None, MAX_LENGTH, exclusive_minimum=0.0),
    "pattern": string("tracery: trefoil, quatrefoil or cinquefoil (one foiled opening), wheel (a ring of mouchettes turning one way round a foiled centre) or rose "
                      "(a foiled centre, a ring of trefoil-headed lights and mouchettes in the spandrels).", list(PATTERNS)),
    "foils": integer("tracery wheel and rose: mouchettes or lights in the ring, and foils of the centre.", LEAST_FOILS, MOST_FOILS, 8),
    "bar": number("Width of wood left between this opening and its neighbours or the board's edge, in metres; default 6% of the radius, at least 3 mm.", LEAST_BAR, MAX_LENGTH),
    "cusp": number("tracery: radius of the tips where foil arcs meet, in metres; 0 leaves them sharp.", 0.0, MOST_CUSP, 0.0015),
}, ["kind"])


@command(
    "wood_pierce",
    "Saw openings right through a straight board, outlines or Gothic tracery (foils, wheels of mouchettes, roses), and finish their edges square, chamfered or moulded.",
    {
        "name": ref(string("Straight board to pierce (from wood_stock, optionally wood_saw)."), "object", EXISTS),
        "openings": array(OPENING, "Openings on the board's face, x along the grain from the middle, y across, in metres.", 1, MOST_OPENINGS),
        "edge": string("How every opening is finished: square (saw cut), chamfer (both arrises at 45 degrees) or moulded (front hollow chamfer below a raised fillet).",
                       ["square", "chamfer", "moulded"], "square"),
        "size": number("chamfer and moulded: width of the chamfer or hollow in metres.", None, MOST_EDGE, 0.002, exclusive_minimum=0.0),
    },
    ["name", "openings"],
    family="shapes",
    intents=("pierce Gothic tracery through an oak panel", "saw a quatrefoil opening in a board", "fretwork openings in a chair back splat"),
    nearest=(("boolean", "to cut any mesh with another"), ("wood_saw", "to saw a board's outer outline")),
)
def wood_pierce(ctx, args):
    try:
        return pierce(ctx, args)
    except ValueError as error:
        raise bad_args(str(error)) from error
    except RuntimeError as error:
        raise failed(str(error)) from error
