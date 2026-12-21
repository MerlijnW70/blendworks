import bmesh
from mathutils.bvhtree import BVHTree

from ....core.errors import bad_args
from ....core.limits import MAX_LENGTH, MAX_SEED, TURN
from ....core.registry import command
from ....core.schema import EXISTS, array, integer, number, obj, point2, points2, ref, string
from ..carving_common.openings import PLAN_FACES
from ..chip_carving.carve import carve_mesh
from ..chip_carving.checks import check_depth, check_joints, check_openings, check_outline, check_overlaps, check_sockets
from ..chip_carving.face import FACES, face_axes, flat_faces
from ..chip_carving.layout import degenerate, label, laid_out, layout_rules, summary
from ..chip_carving.motifs import MOTIFS
from ..chip_carving.rosettes import STYLES
from ..chip_carving.sources import BORDER, KNIFE, ROSETTE, cited
from ..limits_wood import CHIP_ANGLE, CHIP_DEPTH_SHARE, CHIP_ELEMENTS, CHIP_HAND, CHIP_LEAST_ANGLE, CHIP_LEAST_POINTS, CHIP_POINTS, CHIP_RINGS
from ..wood_build import part_report, wood_part
from ..wood_grain import frame_of, write_grain

ELEMENT = obj({
    "kind": string("border: a straight band of repeated chips; rosette: chips round a circle; chip: one three-corner chip from its corners.", ["border", "rosette", "chip"]),
    "start": point2("border: where the band starts, [x, y] on the face in metres."),
    "end": point2("border: where the band ends, [x, y] on the face in metres."),
    "width": number("border: width of the band in metres.", None, MAX_LENGTH, BORDER["width"], exclusive_minimum=0),
    "pitch": number("border: length of one repeat of the motif in metres; the whole repeats that fit are centred on the band.", None, MAX_LENGTH, BORDER["pitch"], exclusive_minimum=0),
    "motif": string("border: teeth (a row of chips, apex alternating), diamonds (two chips meeting at a ridge) or stars (four chips round a point).", list(MOTIFS), "teeth"),
    "centre": point2("rosette: centre of the circle, [x, y] on the face in metres."),
    "radius": number("rosette: radius of the circle in metres.", None, MAX_LENGTH, exclusive_minimum=0),
    "points": integer("rosette: points round the circle.", CHIP_LEAST_POINTS, CHIP_POINTS, ROSETTE["points"]),
    "style": string("rosette: star (each point two chips meeting at a radial ridge), compass (radial chips between two rings) or swirl (curved chips all turning one way).",
                    list(STYLES), "star"),
    "rings": integer("rosette: rings of the figure, each a smaller copy nested inside the last.", 1, CHIP_RINGS, 1),
    "turn": number("rosette: rotation of the first point from the face's x axis, in degrees.", -TURN, TURN, 0.0),
    "corners": points2("chip: the three corners of one chip, [x, y] on the face in metres.", 3, 3),
}, ["kind"])


@command(
    "wood_chip_carve",
    "Chip carve a flat face of a wood part with a knife: borders of teeth, diamonds and stars, star, compass and swirl rosettes, single chips.",
    {
        "name": ref(string("Wood part to carve (from wood_stock, after wood_saw, wood_joint or wood_finish as you like)."), "object", EXISTS),
        "face": string("Face to carve, in the part's grain frame: top (along its up), bottom, front (the long side facing -Y most), back, start or end (the end grain).",
                       list(FACES), "top"),
        "elements": array(ELEMENT, "Ornaments laid out on the face: x along the grain from the middle of the part, y across it, in metres, as wood_saw uses them; "
                                   "on front and back y runs along the part's up, on start and end x runs across and y along up.", 1, CHIP_ELEMENTS),
        "angle": number("Knife angle to the face in degrees: every wall is stabbed in at it, so it sets how deep each chip goes.", CHIP_LEAST_ANGLE, CHIP_ANGLE, KNIFE["angle"]),
        "hand": number("How far the angle strays from chip to chip, in degrees, as a carver holding the knife by feel.", 0.0, CHIP_HAND, KNIFE["hand"]),
        "seed": integer("Seed of the hand's strays.", 0, MAX_SEED, 0),
    },
    ["name", "elements"],
    family="shapes",
    intents=("chip carve a border of triangles on a box lid", "carve a star rosette into a breadboard", "chip carve a swirl rosette", "knife-cut diamond border on a shelf edge"),
    nearest=(("engrave", "for lettering and lines cut into a surface"), ("wood_carve", "to hollow a seat")),
    rules=layout_rules,
)
def wood_chip_carve(ctx, args):
    part = wood_part(args["name"])
    face = face_axes(part, frame_of(part), args["face"])
    bm = bmesh.new()
    try:
        bm.from_mesh(part.data)
        bm.verts.index_update()
        flat_faces(bm, face, part.name)
        made, _ = laid_out(args, face)
        broken = degenerate(made, args["elements"])
        if broken is not None:
            raise bad_args(f"{broken} has a chip with no area")
        labels = [label(entry["element"], args["elements"][entry["element"]]) for entry in made]
        if args["face"] in PLAN_FACES:
            check_openings(made, labels, part, face)
        for entry, name in zip(made, labels):
            check_outline(entry, face, name, part.name)
        check_overlaps(made, [element["kind"] for element in args["elements"]])
        check_joints(made, labels, face, part)
        tree = BVHTree.FromBMesh(bm)
        for entry, name in zip(made, labels):
            check_depth(entry, face, tree, CHIP_DEPTH_SHARE, name, part.name)
        check_sockets(made, labels, face, bm, part.name)
        carve_mesh(part, bm, face, made)
    finally:
        bm.free()
    write_grain(part)
    report = part_report(part)
    report["carving"] = {"face": args["face"], "elements": summary(made, args["elements"])}
    report["source"] = cited()
    return report
