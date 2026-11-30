"""Fabric items built on the cloth solver: a tablecloth over a table and a filled cushion, at common product sizes."""

import numpy
from mathutils import Vector

from . import fabric_data
from .cloth_contact import Sphere
from .cloth_mesh import pillow, rectangle
from .cloth_run import collider_objects, placed, settle
from ...core.errors import bad_args
from ...core.util import get_object

INCH = 0.0254
TABLECLOTHS = {
    "52x52": (52, 52), "52x70": (52, 70), "60x84": (60, 84), "60x102": (60, 102), "60x120": (60, 120),
    "70x70": (70, 70), "70x90": (70, 90), "90x132": (90, 132),
}
IDEAL_DROP = 0.25
LEAST_DROP = 0.12
TABLECLOTH_HEM = 0.025
CUSHIONS = {"40": 0.4, "45": 0.45, "50": 0.5, "60": 0.6}
CUSHION_LOFT = 0.32
CUSHION_PRESSURE = 150.0
PIPING_RADIUS = 0.004
PRESSURE_STEP = 1.0 / 1500.0
PRESSER_RADIUS = 0.13
CREASE_WIDTH = 0.008
CREASE_DEPTH = 0.025
LIFT = 0.02


def table_top(obj):
    """The table's world bounds over all its meshes (a single mesh, or the parts of a prop under an empty): the top is
    the highest point and the footprint the widest extent."""
    corners = numpy.array([part.matrix_world @ Vector(corner) for part in collider_objects([obj.name]) for corner in part.bound_box])
    return corners.min(axis=0), corners.max(axis=0)


def tablecloth_product(width, depth, product=None):
    """The product size that hangs nearest the ideal drop on the shortest side, or the one asked for."""
    if product is not None:
        short, long = sorted(value * INCH for value in TABLECLOTHS[product])
        return product, short, long
    best = None
    for key, sizes in TABLECLOTHS.items():
        short, long = sorted(value * INCH for value in sizes)
        drops = ((short - min(width, depth)) / 2.0, (long - max(width, depth)) / 2.0)
        if min(drops) < LEAST_DROP:
            continue
        score = abs(min(drops) - IDEAL_DROP) + abs(max(drops) - IDEAL_DROP)
        if best is None or score < best[0]:
            best = (score, key, short, long)
    if best is None:
        raise bad_args(f"no tablecloth size drops {LEAST_DROP} m over a {width:.2f} x {depth:.2f} m table; name a product")
    return best[1], best[2], best[3]


def storage_creases(rest, width, length, depth):
    """Fold lines a tablecloth keeps from being stored folded in half lengthwise and then in quarters, as alternate
    mountain and valley ridges of the given depth: the rest shape the bending remembers."""
    lines = [(0, 0.0, 1.0), (1, 0.0, -1.0), (1, -length / 4.0, 1.0), (1, length / 4.0, 1.0)]
    height = numpy.zeros(len(rest))
    for axis, offset, sign in lines:
        distance = rest[:, axis] - offset
        height += sign * depth * numpy.exp(-(distance / CREASE_WIDTH) ** 2)
    return height


def tablecloth(ctx, args, spec):
    table = get_object(spec["table"])
    low, high = table_top(table)
    width, depth = high[0] - low[0], high[1] - low[1]
    product, short, long = tablecloth_product(width, depth, spec.get("product"))
    cloth_width, cloth_length = (long, short) if width >= depth else (short, long)
    spacing = args["spacing"]
    pattern = rectangle(cloth_width, cloth_length, spacing, hem=TABLECLOTH_HEM)
    mechanics = fabric_data.mechanics(args["fabric"])
    rng = numpy.random.default_rng(args["seed"])
    age = args["age"]
    shift = rng.normal(0.0, 0.01 + 0.03 * age, 2)
    turn = rng.normal(0.0, 0.5 + 2.0 * age)
    centre = [(low[0] + high[0]) / 2.0 + shift[0], (low[1] + high[1]) / 2.0 + shift[1], high[2] + LIFT]
    points = placed(pattern.start, centre, [0.0, 0.0, turn])
    crease = storage_creases(pattern.rest, cloth_width, cloth_length, CREASE_DEPTH * args.get("creases", age))
    curved = placed(numpy.column_stack([pattern.rest, crease]), centre, [0.0, 0.0, turn])
    colliders = [table.name, *spec.get("colliders", [])]
    run, cloth, meshes = settle(ctx, pattern, mechanics, points, dict(args, colliders=colliders), curved=curved)
    return run, cloth, meshes, {"product": product, "size": [round(cloth_width, 4), round(cloth_length, 4)]}


def cushion(ctx, args, spec):
    size = CUSHIONS[spec.get("size", "45")]
    loft = CUSHION_LOFT * size
    pattern = pillow(size, size, args["spacing"], loft)
    mechanics = fabric_data.mechanics(args["fabric"])
    location, rotation = spec["location"], spec.get("rotation", [0.0, 0.0, 0.0])
    points = placed(pattern.start, location, rotation)
    dent = spec.get("dent", 0.012 + 0.035 * args["age"])
    extra = []
    if dent > 0.0:
        rng = numpy.random.default_rng(args["seed"] + 1)
        offset = numpy.append(rng.normal(0.0, 0.04 * size, 2), 0.5 * loft + PRESSER_RADIUS - dent)
        centre = placed(offset[None, :], location, rotation)[0]
        extra.append(Sphere(centre, PRESSER_RADIUS))
    run, cloth, meshes = settle(ctx, pattern, mechanics, points, dict(args, colliders=spec.get("colliders", [])),
                                extra=extra, closed=True, pressure=spec.get("pressure", CUSHION_PRESSURE), step=PRESSURE_STEP)
    cloth.cord = PIPING_RADIUS
    return run, cloth, meshes, {"size": size, "dent": round(dent, 4)}


ITEMS = {"tablecloth": tablecloth, "cushion": cushion}
