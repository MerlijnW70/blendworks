"""The cloth_drape and cloth_item commands: settle cloth over collision objects and build fabric items as meshes."""

import numpy

from .. import fabric_data
from ..cloth_hanging import CURTAIN_DROPS, RUG_TYPES, RUGS, THROWS, curtain, rug, throw
from ..cloth_items import CUSHIONS, ITEMS, TABLECLOTHS
from ..cloth_window import LENGTHS
from ..cloth_mesh import disc, rectangle
from ..cloth_run import make_object, placed, report, settle
from ..cloth_samples import SAMPLE_SPACING, drape_sample
from ....core.errors import bad_args
from ....core.limits import BASE_NAME_LENGTH, FRACTION, MAX_LENGTH, MAX_SEED, TURN
from ..limits_textiles import (CLOTH_TIME_LIMIT, COARSEST_CLOTH_SPACING, COARSEST_SAMPLE_SPACING, FINEST_CLOTH_SPACING, LARGEST_CLOTH,
                            LEAST_CLOTH_TIME, LEAST_FULLNESS, LEAST_PRESSURE, LONGEST_SETTLE, MOST_CLOTH_VERTICES, MOST_CURL,
                            LEAST_PROJECTION, MOST_DENT, MOST_FULLNESS, MOST_PRESSURE, MOST_PROJECTION, SHORTEST_SETTLE,
                            WIDEST_HEM)
from ...materials.procedural import chosen_preset
from ....core.registry import command
from ....core.schema import CREATES, boolean, EXISTS, described, integer, length, names, number, obj, point3, ref, string, vector3

FABRIC = string("Fabric: its measured weight, KES-F bending, shear and tension, thickness and friction drive the cloth.", list(fabric_data.NAMES), "cotton")
COMMON = {
    "fabric": FABRIC,
    "spacing": number("Distance between cloth vertices in metres; finer gives smaller folds and costs more.", FINEST_CLOTH_SPACING, MAX_LENGTH, 0.02),
    "seed": integer("Seed of the small start perturbation that breaks symmetry; the same seed gives the same mesh.", 0, MAX_SEED, 0),
    "age": number("0 new, 0.35 lived-in (default), 1 old: fold creases, dents, uneven gathers and placement.", 0.0, FRACTION, 0.35),
    "seconds": number("Cloth time allowed to settle, in seconds.", SHORTEST_SETTLE, LONGEST_SETTLE, 8.0),
    "time_limit": number("Wall time allowed in seconds: a settle that would take longer is refused before it starts.", LEAST_CLOTH_TIME, CLOTH_TIME_LIMIT, 300.0),
    "material": ref(string("Material to give the cloth."), "material", EXISTS),
}


def check_spacing(spacing, coarsest):
    if spacing > coarsest:
        raise bad_args(f"a spacing of {spacing:g} m is coarser than {coarsest:g} m, too coarse to form the folds; use a finer spacing")


def check_size(count):
    if count > MOST_CLOTH_VERTICES:
        raise bad_args(f"the cloth would have {count} vertices, over {MOST_CLOTH_VERTICES}; use a coarser spacing")


@command(
    "cloth_drape",
    "Drop a rectangle or disc of a measured fabric over collision objects, settle it until at rest and keep it as a hemmed mesh.",
    dict({
        "name": ref(string("Name of the cloth object.", default="Cloth", max_length=BASE_NAME_LENGTH), "object", CREATES),
        "shape": string("Flat shape of the cloth.", ["rectangle", "disc"], "rectangle"),
        "width": length("Rectangle width (along x before rotation, across the weft) in metres; the vertex limit caps the size.", 1.0),
        "length": length("Rectangle length (along y, the warp) in metres.", 1.0),
        "radius": length("Disc radius in metres.", 0.5),
        "location": point3("Centre of the flat cloth at the start, above what it falls on."),
        "rotation": vector3("Euler XYZ rotation of the flat cloth at the start, degrees.", [0.0, 0.0, 0.0]),
        "colliders": names("Objects the cloth rests on and wraps around.", min_items=0),
        "hem": number("Width of the double-folded hem along the free edges, metres.", 0.0, WIDEST_HEM, 0.02),
        "pin": string("Hold an edge where it starts: none, or the top (+y) edge, as for a hanging banner.", ["none", "top"], "none"),
    }, **COMMON),
    ["location"],
    family="cloth",
    slow=True,
    intents=("drape a cloth over a table or furniture", "simulate fabric falling over an object", "cloth simulation that settles"),
    nearest=(("cloth_item", "for a tablecloth, cushion, curtain, rug or throw with product sizes"),),
)
def cloth_drape(ctx, args):
    check_spacing(args["spacing"], COARSEST_CLOTH_SPACING)
    if args["shape"] == "disc":
        pattern = disc(args["radius"], args["spacing"])
    else:
        pattern = rectangle(args["width"], args["length"], args["spacing"], hem=args["hem"])
    check_size(pattern.count)
    points = placed(pattern.start, args["location"], args["rotation"])
    pins = None
    if args["pin"] == "top":
        top = numpy.nonzero(pattern.rest[:, 1] > pattern.rest[:, 1].max() - 1e-9)[0]
        pins = {int(index): points[index].copy() for index in top}
    mechanics = fabric_data.mechanics(args["fabric"])
    run, cloth, meshes = settle(ctx, pattern, mechanics, points, args, pins=pins, self_contact=True)
    item = make_object(ctx, args["name"], run, cloth, args.get("material"))
    return report(item, run, cloth, meshes, args["fabric"])


BUILDERS = dict(ITEMS, curtain=curtain, rug=rug, throw=throw)


def plan_cloth_item(args, state):
    """Plan hook: a curtain also makes its rod, name_rod, unless rod is false."""
    if "curtain" in args and args["curtain"].get("rod", True):
        state.add("object", f"{args['name']}_rod")


def make_rod(ctx, name, start, end, radius):
    """A round rod between two points, as a closed cylinder."""
    import bmesh
    import bpy
    from mathutils import Vector
    from ....core.util import link_object
    begin, finish = Vector(start), Vector(end)
    mesh = bpy.data.meshes.new(name)
    work = bmesh.new()
    bmesh.ops.create_cone(work, cap_ends=True, segments=24, radius1=radius, radius2=radius, depth=(finish - begin).length)
    work.to_mesh(mesh)
    work.free()
    rod = link_object(ctx, name, mesh)
    rod.location = (begin + finish) / 2.0
    rod.rotation_mode = "QUATERNION"
    rod.rotation_quaternion = Vector((0.0, 0.0, 1.0)).rotation_difference(finish - begin)
    return rod.name


ITEM_SCHEMAS = {
    "tablecloth": described(obj({
        "table": ref(string("Table object; the cloth is sized to its top and falls over it."), "object", EXISTS),
        "product": string("Product size in inches; default: the size whose drop comes nearest 25 cm.", list(TABLECLOTHS)),
        "colliders": names("Other objects the cloth may touch, such as chairs or the floor.", min_items=0),
        "creases": number("Depth of the storage fold lines, 0 to 1 (default: from age).", 0.0, FRACTION),
    }, ["table"]), "A rectangular tablecloth of a standard size over a table, with hems and the fold lines of storage."),
    "cushion": described(obj({
        "location": point3("Centre of the cushion."),
        "rotation": vector3("Euler XYZ rotation of the cushion, degrees; tilt it back to lean on a sofa back.", [0.0, 0.0, 0.0]),
        "size": string("Square size in centimetres.", list(CUSHIONS), "45"),
        "colliders": names("Seat, back and arms it rests against.", min_items=0),
        "dent": number("Depth of the dent where someone sat or leant, metres (default: from age).", 0.0, MOST_DENT),
        "pressure": number("Fill pressure in pascals; softer fill sags more.", LEAST_PRESSURE, MOST_PRESSURE, 150.0),
    }, ["location"]), "A sewn square cushion with piping, filled by its pressure, resting on a seat with a dent."),
    "curtain": described(obj({
        "start": point3("One end of the panel's stretch of rod, at the rod's centre line."),
        "end": point3("The other end."),
        "wall": ref(string("Wall the rod is fixed to: the rod then stands off it by its bracket projection, or further to clear the sill, frame or radiator under it, and the drop can be sill, apron or floor length."), "object", EXISTS),
        "drop": string("sill (1 cm above the sill), apron (10 cm below it) or floor (1 cm above the floor) with a wall; or a product drop in inches from the rings. Default: floor with a wall, else 96.", [*LENGTHS, *CURTAIN_DROPS]),
        "projection": number("Bracket projection of the rod from the wall in metres (8 to 15 cm usual); raised when a sill or frame stands further out.", LEAST_PROJECTION, MOST_PROJECTION, 0.1),
        "length": length("Drop in metres instead of a product drop.", None, LARGEST_CLOTH),
        "fullness": number("Flat panel width over its stretch of rod: 2 is standard, 2.5 full.", LEAST_FULLNESS, MOST_FULLNESS, 2.0),
        "rod": boolean("Also build the rod, 10 cm past each end.", True),
        "colliders": names("Everything near the curtain: floor, sill, window frame, radiator, furniture.", min_items=0),
    }, ["start", "end"]), "One curtain panel hanging from rings on a rod in ripple folds, with a weighted bottom hem and side hems."),
    "rug": described(obj({
        "location": point3("Centre of the rug on the floor."),
        "rotation": number("Turn about the vertical in degrees.", -TURN, TURN, 0.0),
        "size": string("Product size in centimetres.", list(RUGS), "160x230"),
        "type": string("Construction, which sets weight, stiffness and thickness: tufted (11 mm overall), low_pile (6.5 mm) or flatweave (4 mm).", list(RUG_TYPES), "tufted"),
        "curl": number("Corner lift the rug remembers from being rolled, metres (default: from age).", 0.0, MOST_CURL),
        "colliders": names("Floor and anything under the rug.", min_items=0),
    }, ["location"]), "A tufted rug with bound edges lying on the floor, its corners curling a little."),
    "throw": described(obj({
        "location": point3("Centre of the flat throw at the start, above the chair back or rail."),
        "heading": number("Turn of the throw's length about the vertical, degrees.", -TURN, TURN, 0.0),
        "size": string("Product: a throw (127 x 152 cm), blanket, bath or hand towel.", list(THROWS), "throw"),
        "folded": boolean("Fold in half lengthwise first; age then tosses it at a slant and off centre.", True),
        "colliders": names("Chair, rail or bench it hangs over.", min_items=1),
    }, ["location", "colliders"]), "A throw, blanket or towel hanging over a chair back or rail, folded or tossed."),
}


@command(
    "cloth_item",
    "Build a settled fabric item at a product size: tablecloth, cushion, curtain panel on a rod, rug or a throw over a chair.",
    dict({
        "name": ref(string("Name of the item object.", default="Textile", max_length=BASE_NAME_LENGTH), "object", CREATES),
        **ITEM_SCHEMAS,
    }, **COMMON),
    ["name"],
    family="cloth",
    slow=True,
    plan=plan_cloth_item,
    intents=("tablecloth over a dining table", "cushion on a sofa", "lived-in soft furnishings"),
    nearest=(("cloth_drape", "for a plain sheet of cloth over any objects"),),
)
def cloth_item(ctx, args):
    check_spacing(args["spacing"], COARSEST_CLOTH_SPACING)
    builder, spec = chosen_preset(BUILDERS, args)
    kind = next(key for key in BUILDERS if key in args)
    run, cloth, meshes, extra = builder(ctx, args, spec)
    item = make_object(ctx, args["name"], run, cloth, args.get("material"))
    if extra.get("rod"):
        extra["rod"] = make_rod(ctx, f"{args['name']}_rod", **extra["rod"])
    result = report(item, run, cloth, meshes, args["fabric"])
    result.update(kind=kind, **extra)
    return result


@command(
    "drape_test",
    "Measure a fabric's drape coefficient and fold count on a simulated drape tester (ISO 9073-9, BS 5058): 300 mm specimen, 180 mm disc.",
    {
        "fabric": FABRIC,
        "seed": COMMON["seed"],
        "spacing": number("Distance between specimen vertices in metres.", FINEST_CLOTH_SPACING, MAX_LENGTH, SAMPLE_SPACING),
        "time_limit": COMMON["time_limit"],
    },
    mutates=False,
    family="cloth",
    slow=True,
    intents=("how stiff or drapey is this fabric", "drape coefficient of a fabric"),
    nearest=(("cloth_drape", "to drape the fabric over objects in the scene"),),
)
def drape_test(ctx, args):
    check_spacing(args["spacing"], COARSEST_SAMPLE_SPACING)
    run, cloth, measured = drape_sample(args["fabric"], seed=args["seed"], spacing=args["spacing"], time_limit=args["time_limit"])
    low, high = fabric_data.FABRICS[args["fabric"]]["drape"]
    coefficient = measured["drape_coefficient"]
    return {
        "fabric": args["fabric"],
        "drape_coefficient": round(coefficient, 4),
        "measured_range": [low, high],
        "in_range": low <= coefficient <= high,
        "folds": measured["folds"],
        "bending_length_mm": round(fabric_data.bending_length(args["fabric"]) * 1000.0, 1),
        "energy": float(f"{run.energies[-1]:.4g}"),
        "energy_threshold": float(f"{run.threshold():.4g}"),
        "cloth_seconds": round(run.time, 3),
        "max_strain": round(cloth.distances.strain(run.points), 4),
    }
