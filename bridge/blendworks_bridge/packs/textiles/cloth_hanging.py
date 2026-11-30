"""Fabric items that hang or lie: curtains gathered on a rod, a rug with curling corners, a throw over a chair back or rail."""

import math

import bpy
import numpy

from . import fabric_data
from .cloth_mesh import rectangle
from .cloth_run import placed, settle
from .cloth_window import hang
from ...core.errors import bad_args
from ...core.util import get_object

INCH = 0.0254
CURTAIN_DROPS = {"84": 84 * INCH, "90": 90 * INCH, "96": 96 * INCH, "108": 108 * INCH}
FULLNESS = 2.0
HOOK_SPACING = 0.15
RING_DROP = 0.04
HEADING = 0.07
BOTTOM_HEM = 0.08
SIDE_HEM = 0.025
ROD_RADIUS = 0.0125
RUGS = {"120x170": (1.2, 1.7), "160x230": (1.6, 2.3), "200x300": (2.0, 3.0), "240x340": (2.4, 3.4)}
RUG_SOURCE = "iso2424"
RUG_BENDING_SOURCE = "rug_bending"
SIZE_SOURCE = "retail_sizes"
RUG_TYPES = {
    "tufted": {"density": 2.2, "bending_warp": 0.1, "bending_weft": 0.08, "shear": 400.0, "tension": 3.0e4,
               "thickness": 0.011, "friction": 0.6, "hem_layers": 0.75},
    "low_pile": {"density": 1.6, "bending_warp": 0.02, "bending_weft": 0.016, "shear": 300.0, "tension": 3.0e4,
                 "thickness": 0.0065, "friction": 0.6, "hem_layers": 0.8},
    "flatweave": {"density": 1.2, "bending_warp": 3.0e-3, "bending_weft": 2.5e-3, "shear": 200.0, "tension": 4.0e4,
                  "thickness": 0.004, "friction": 0.55, "hem_layers": 1.0},
}
RUG_BINDING = 0.03
CORNER_REACH = 0.2
CORNER_CURL = 0.02
AGED_CURL = 0.06
THROWS = {"throw": (1.27, 1.52), "blanket": (1.5, 2.0), "bath_towel": (0.7, 1.4), "hand_towel": (0.5, 0.9)}
THROW_HEM = 0.015
TOSS_AGE = 0.6
BUNCH = 0.3
BUNCH_WAVE = 0.18


def band(rest, low_u, high_u, low_v, high_v, sides):
    """Vertices within the given widths of each edge: (left, right, bottom, top)."""
    left, right, bottom, top = sides
    u, v = rest[:, 0], rest[:, 1]
    return numpy.nonzero((u < low_u + left) | (u > high_u - right) | (v < low_v + bottom) | (v > high_v - top))[0]


def curtain(ctx, args, spec):
    """One curtain panel hung from rings on a rod between start and end: the flat panel is fullness times as wide as
    its stretch of rod, hooks every HOOK_SPACING of flat heading, alternately in front of and behind the rod line so
    the cloth falls in ripple folds. Age makes the gathers uneven."""
    start, end = numpy.asarray(spec["start"], float), numpy.asarray(spec["end"], float)
    run_vector = end - start
    span = float(numpy.linalg.norm(run_vector[:2]))
    if span < 0.1:
        raise bad_args("a curtain needs at least 10 cm of rod between start and end")
    fullness = spec.get("fullness", FULLNESS)
    standoff = None
    if "wall" in spec:
        objects = {name: get_object(name) for name in [spec["wall"], *spec.get("colliders", [])]}
        ripple = 0.5 * HOOK_SPACING * math.sqrt(max(0.0, 1.0 - 1.0 / fullness ** 2))
        start, end, fall, standoff = hang(spec, bpy.context.evaluated_depsgraph_get(), objects, ripple)
        drop = fall - RING_DROP if fall is not None else CURTAIN_DROPS[spec["drop"]]
    else:
        drop = CURTAIN_DROPS[spec.get("drop", "96")] if "length" not in spec else spec["length"]
    if "length" in spec:
        drop = spec["length"]
    if drop < 2.0 * HEADING:
        raise bad_args(f"the curtain would be {drop:.2f} m long; the rod is too close to the sill or floor")
    width = span * fullness
    pattern = rectangle(width, drop, args["spacing"])
    rest = pattern.rest
    pattern.groups["hem"] = band(rest, -width / 2, width / 2, -drop / 2, drop / 2, (SIDE_HEM, SIDE_HEM, BOTTOM_HEM, HEADING))
    heading = math.degrees(math.atan2(run_vector[1], run_vector[0]))
    middle = (start + end) / 2.0
    top = rest[:, 1] > drop / 2.0 - 1e-9
    rng = numpy.random.default_rng(args["seed"])
    age = args["age"]
    hooks = max(2, int(round(width / HOOK_SPACING)) + 1)
    flat = numpy.linspace(-width / 2.0, width / 2.0, hooks)
    along = numpy.linspace(-span / 2.0, span / 2.0, hooks) + rng.normal(0.0, 0.12 * age * span / hooks, hooks) * (numpy.arange(hooks) % (hooks - 1) != 0)
    depth = 0.5 * HOOK_SPACING * math.sqrt(max(0.0, 1.0 - 1.0 / fullness ** 2)) * (1.0 + rng.normal(0.0, 0.3 * age, hooks))
    pins = {}
    ripple = -numpy.mean(depth) * numpy.cos(math.pi * (rest[:, 0] - flat[0]) / (flat[1] - flat[0]))
    flat_points = numpy.column_stack([rest[:, 0] / fullness, ripple, rest[:, 1] - drop / 2.0 - RING_DROP])
    for index in numpy.nonzero(top)[0].tolist():
        nearest = int(numpy.argmin(numpy.abs(flat - rest[index, 0])))
        if abs(flat[nearest] - rest[index, 0]) <= 0.5 * args["spacing"] + 1e-9:
            sign = 1.0 if nearest % 2 else -1.0
            local = numpy.array([along[nearest], sign * depth[nearest], -RING_DROP])
            pins[index] = placed(local[None, :], middle, [0.0, 0.0, heading])[0]
    points = placed(flat_points, middle, [0.0, 0.0, heading])
    mechanics = dict(fabric_data.mechanics(args["fabric"]), weighted_hem=True)
    colliders = [*spec.get("colliders", []), *([spec["wall"]] if "wall" in spec else [])]
    run, cloth, meshes = settle(ctx, pattern, mechanics, points, dict(args, colliders=colliders), pins=pins)
    rod = None
    if spec.get("rod", True):
        rod = {"start": (start - run_vector / span * 0.1).tolist(), "end": (end + run_vector / span * 0.1).tolist(), "radius": ROD_RADIUS}
    return run, cloth, meshes, {"flat_width": round(width, 4), "drop": round(drop, 4), "hooks": hooks, "rod": rod,
                                "projection": None if standoff is None else round(standoff, 4)}


def roll_radius(amount):
    """The radius whose roll over CORNER_REACH of flap lifts the corner by amount: R (1 - cos(reach / R)) = amount."""
    low, high = CORNER_REACH / math.pi, 1e4
    for _ in range(80):
        middle = math.sqrt(low * high)
        if middle * (1.0 - math.cos(CORNER_REACH / middle)) > amount:
            low = middle
        else:
            high = middle
    return math.sqrt(low * high)


def corner_curl(rest, width, length, amount):
    """The rest shape a rug's backing keeps from being rolled: each corner flap, past a fold line CORNER_REACH back
    along the diagonal, rolls up around that line on a cylinder (lengths kept, so the stretch constraints do not undo
    it) until the corner stands amount high. Returns (x, y, z) of the flat pattern so curled."""
    shape = numpy.column_stack([rest, numpy.zeros(len(rest))])
    if amount <= 0.0:
        return shape
    radius = roll_radius(amount)
    for cu in (-width / 2.0, width / 2.0):
        for cv in (-length / 2.0, length / 2.0):
            corner = numpy.array([cu, cv])
            towards = corner / numpy.linalg.norm(corner)
            past = (rest - corner) @ towards + CORNER_REACH
            flap = past > 0.0
            angle = past[flap] / radius
            shape[flap, :2] += towards * (radius * numpy.sin(angle) - past[flap])[:, None]
            shape[flap, 2] = radius * (1.0 - numpy.cos(angle))
    return shape


def rug(ctx, args, spec):
    width, length = RUGS[spec.get("size", "160x230")]
    pattern = rectangle(width, length, args["spacing"], hem=RUG_BINDING)
    rng = numpy.random.default_rng(args["seed"])
    location = numpy.asarray(spec["location"], float)
    turn = spec.get("rotation", 0.0) + rng.normal(0.0, 2.0 * args["age"])
    curl = spec.get("curl", CORNER_CURL + AGED_CURL * args["age"])
    rolled = corner_curl(pattern.rest, width, length, curl * max(0.0, 1.0 + rng.normal(0.0, 0.4) * args["age"]))
    curved = placed(rolled, location, [0.0, 0.0, turn])
    points = placed(rolled + [0.0, 0.0, 0.01], location, [0.0, 0.0, turn])
    mechanics = dict(fabric_data.mechanics(args["fabric"]), **RUG_TYPES[spec.get("type", "tufted")])
    run, cloth, meshes = settle(ctx, pattern, mechanics, points, dict(args, colliders=spec.get("colliders", [])), curved=curved)
    return run, cloth, meshes, {"size": [width, length], "curl": round(curl, 4), "type": spec.get("type", "tufted"),
                                "thickness": mechanics["thickness"]}


def bunched(rest, toss, rng):
    """The throw as it leaves a hand: gathered across its width into loose waves, more the more it is tossed, so it
    lands in soft folds instead of hanging flat."""
    phase = rng.uniform(0.0, 2.0 * math.pi, 2)
    squeeze = 1.0 - BUNCH * toss
    wave = BUNCH_WAVE * toss * numpy.sin(2.0 * math.pi * rest[:, 0] / BUNCH_WAVE + phase[0] + numpy.sin(rest[:, 1] * 6.0 + phase[1]))
    return numpy.column_stack([rest[:, 0] * squeeze, rest[:, 1], 0.25 * wave])


def throw(ctx, args, spec):
    """A throw, blanket or towel over a chair back or rail, folded in half lengthwise: laid square when new, tossed
    bunched, at a slant and off centre as it is used (fully tossed from age TOSS_AGE)."""
    width, length = THROWS[spec.get("size", "throw")]
    mechanics = dict(fabric_data.mechanics(args["fabric"]))
    age = args["age"]
    folded = spec.get("folded", True)
    if folded:
        width /= 2.0
        for key in ("density", "bending_warp", "bending_weft", "shear", "tension"):
            mechanics[key] *= 2.0
        mechanics["thickness"] *= 2.0
    pattern = rectangle(width, length, args["spacing"], hem=THROW_HEM)
    rng = numpy.random.default_rng(args["seed"])
    toss = min(1.0, age / TOSS_AGE)
    heading = spec.get("heading", 0.0) + rng.normal(0.0, 4.0 + 18.0 * toss * age)
    shift = numpy.append(rng.normal(0.0, 0.02 + 0.12 * toss * age, 2), 0.0)
    tilt = rng.normal(0.0, 8.0 * toss)
    location = numpy.asarray(spec["location"], float) + shift
    start = bunched(pattern.rest, toss, rng)
    points = placed(start, location, [tilt, 0.0, heading])
    run, cloth, meshes = settle(ctx, pattern, mechanics, points, dict(args, colliders=spec["colliders"]), self_contact=True)
    return run, cloth, meshes, {"size": [round(width, 4), length], "folded": bool(folded)}
