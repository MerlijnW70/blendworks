from ....core.errors import bad_args
from ....core.limits import MAX_LENGTH, MAX_SEED
from ....core.registry import command
from ....core.schema import EXISTS, described, integer, length, number, obj, point2, points2, ref, string
from ..relief_carving.face import FACES
from ..relief_carving.limits import (DEFAULT_TRIANGLES, FIELD_POINTS, LEAST_DRAFT, LEAST_FLOWER_RINGS, LEAST_GOUGE, LEAST_LEAVES, LEAST_LOBES, LEAST_PETALS,
                                     LEAST_RINGS, LEAST_SWEEP, LEAST_TRIANGLES, MOST_DRAFT, MOST_FLOWER_RINGS, MOST_GOUGE, MOST_LEAVES, MOST_LOBES,
                                     MOST_PETALS, MOST_RINGS, MOST_SWEEP, MOST_TRIANGLES)
from ..relief_carving.panel import carve_panel

MOTIFS = ("rosette", "tudor_rose", "acanthus", "frieze")


@command(
    "wood_relief",
    "Carve a relief panel into one flat face of a wood part: set-in walls, a gouged or punched ground, rosette, Tudor rose, acanthus or frieze, with tool facets.",
    {
        "name": ref(string("Wood part to carve (from wood_stock, sawn or jointed)."), "object", EXISTS),
        "face": string("Face of the part in its grain frame: top along its up, bottom, front (the side facing -Y), back, start or end.", list(FACES), "top"),
        "field": described(obj({
            "shape": string("rect: corners; circle: centre and radius.", ["rect", "circle"]),
            "corners": points2("Rect: two opposite corners [x, y] on the face in metres, x along the grain from the middle, y across, as wood_saw draws.", FIELD_POINTS, FIELD_POINTS),
            "centre": point2("Circle: centre [x, y] on the face in metres."),
            "radius": length("Circle: radius in metres."),
        }, ["shape"]), "The sunk ground on the face: a rect or a circle in the face's coordinates."),
        "depth": length("Depth of the ground below the face, in metres.", 0.006),
        "motif": string("rosette: rings of petals round a centre; tudor_rose: two rings of five heart petals with sepals; acanthus: lobed leaves round a flower; frieze: a running band of leaves.",
                        list(MOTIFS), "rosette"),
        "scale": length("Motif size in metres: the diameter of a rosette, rose or acanthus, the band height of a frieze. Default: fills the field."),
        "seed": integer("Seed of the hand variation in petals and lobes.", 0, MAX_SEED, 0),
        "rings": integer("Rosette: rings of petals.", LEAST_RINGS, MOST_RINGS, 2),
        "petals": integer("Rosette: petals a ring; acanthus: petals of the flower.", LEAST_PETALS, MOST_PETALS, 12),
        "centre": string("Centre of a rosette, rose or acanthus flower: dome, seeds (a hexagonal pattern of raised seeds) or button.", ["dome", "seeds", "button"], "seeds"),
        "leaves": integer("Acanthus: leaves round the flower.", LEAST_LEAVES, MOST_LEAVES, 6),
        "lobes": integer("Acanthus and frieze: lobes a side of each leaf.", LEAST_LOBES, MOST_LOBES, 5),
        "flower_rings": integer("Acanthus: rings of petals of the centre flower.", LEAST_FLOWER_RINGS, MOST_FLOWER_RINGS, 1),
        "draft": number("Lean of the set-in walls off vertical, degrees.", LEAST_DRAFT, MOST_DRAFT, 5.0),
        "gouge": described(obj({
            "sweep": integer("Sheffield sweep number of the gouge.", LEAST_SWEEP, MOST_SWEEP),
            "width": number("Gouge width in metres.", LEAST_GOUGE, MAX_LENGTH),
        }), "Gouge that grounds and models the panel; default a no. 3 sweep 12 mm wide."),
        "ground": string("gouged: scallops from the gouge; punched: stippled with a 1.5 mm background punch; smooth.", ["gouged", "punched", "smooth"], "gouged"),
        "triangles": integer("Most triangles the panel may spend.", LEAST_TRIANGLES, MOST_TRIANGLES, DEFAULT_TRIANGLES),
    },
    ["name", "field"],
    family="shapes",
    slow=True,
    intents=("carve a rosette into a drawer front", "relief carve acanthus leaves on a panel", "carve a Tudor rose on a chest", "carve a running leaf frieze on a rail"),
    nearest=(("wood_carve", "to hollow a seat"), ("engrave", "for cut lines and letters")),
)
def wood_relief(ctx, args):
    width = args.get("gouge", {}).get("width")
    if width is not None and width > MOST_GOUGE:
        raise bad_args(f"a {width * 1000:.1f} mm gouge is wider than the {MOST_GOUGE * 1000:.0f} mm relief carving limit; use at most {MOST_GOUGE * 1000:.0f} mm")
    return carve_panel(ctx, args)
