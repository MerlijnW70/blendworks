import math

from mathutils import Matrix

from ..modelling.gears import gear_outline
from .block_cavities import YZ_TO_X
from .crank_layout import flange_end, flange_start
from .engine_block import crankcase_half_width
from .engine_covers import RING_MODULE, flywheel_radius, ring_teeth
from .engine_crank import flange_bolt_points
from .front_stack import RIB_PITCH, RIBS, belt_width, belt_x
from .mesh_kit import along_x, boolean, hull, loft, new_object, prism, revolve, shade, transformed

RIB_DEPTH = 0.002
BELT_BACK = 0.0016
DAMPER_RATIO = 0.85
ALTERNATOR_RADIUS = 0.064
ALTERNATOR_LENGTH = 0.12
ALTERNATOR_PULLEY = 0.028
PUMP_PULLEY = 0.05
IDLER_PULLEY = 0.034
FLYWHEEL_THICKNESS = 0.022
RING_WIDTH = 0.012
BELT_SAMPLES = 48
FLYWHEEL_BOLT_SIZE = 10
HUB_RADIUS = 0.009
ALTERNATOR_MARGIN = 0.012
BRACKET_INSET = 0.03
ALTERNATOR_GAP = 0.008


def clear_of(outline, low, high):
    reach = 0.0
    count = len(outline)
    for index in range(count):
        (y0, z0), (y1, z1) = outline[index], outline[(index + 1) % count]
        for t in [0.0, 1.0] + [(bound - z0) / (z1 - z0) for bound in (low, high) if z1 != z0]:
            if 0.0 <= t <= 1.0 and low <= z0 + (z1 - z0) * t <= high:
                reach = max(reach, y0 + (y1 - y0) * t)
    return reach


def pulleys(design, outline=()):
    x = belt_x(design)
    margin = ALTERNATOR_RADIUS + ALTERNATOR_MARGIN
    side = max(crankcase_half_width(design), clear_of(outline, -margin, margin)) + margin
    damper = DAMPER_RATIO * design.bore
    pump_z = design.deck_height * 0.62
    return [
        {"key": "crank_pulley", "centre": (x, 0.0, 0.0), "radius": damper, "role": "pulley"},
        {"key": "alternator_pulley", "centre": (x, side, 0.0), "radius": ALTERNATOR_PULLEY, "role": "pulley"},
        {"key": "water_pump_pulley", "centre": (x, 0.0, pump_z), "radius": PUMP_PULLEY, "role": "pulley"},
        {"key": "idler_pulley", "centre": (x, -side * 0.85, pump_z * 0.45), "radius": IDLER_PULLEY, "role": "pulley"},
    ]


def pulley_mesh(radius, x, hub_to=None):
    half = belt_width() / 2.0 + 0.002
    back = (hub_to - x) if hub_to is not None else half + 0.003
    profile = [(0.0, -half - 0.003), (radius + 0.0015, -half - 0.003), (radius + 0.0015, -half)]
    for rib in range(RIBS):
        start = -belt_width() / 2.0 + rib * RIB_PITCH
        profile += [(radius - RIB_DEPTH, start + RIB_PITCH / 2.0), (radius, start + RIB_PITCH)]
    profile += [(radius + 0.0015, half), (radius + 0.0015, half + 0.003), (HUB_RADIUS, half + 0.003), (HUB_RADIUS, back), (0.0, back)]
    bm = revolve(profile, 72)
    return transformed(bm, Matrix.Translation((x, 0.0, 0.0)) @ along_x())


def belt_path(wheels, steps=24):
    rim = []
    for wheel in wheels:
        x, y, z = wheel["centre"]
        for k in range(steps * 4):
            angle = 2.0 * math.pi * k / (steps * 4)
            rim.append((y + wheel["radius"] * math.cos(angle), z + wheel["radius"] * math.sin(angle)))
    return hull(rim)


def belt_section():
    half = belt_width() / 2.0
    points = [(-half, BELT_BACK), (half, BELT_BACK), (half, 0.0)]
    for rib in reversed(range(RIBS)):
        start = -half + rib * RIB_PITCH
        points += [(start + RIB_PITCH / 2.0, -RIB_DEPTH + 0.0003), (start, 0.0)]
    return points


def build_belt(ctx, name, wheels, parent):
    x = wheels[0]["centre"][0]
    path = belt_path(wheels)
    count = len(path)
    centre_y = sum(y for y, z in path) / count
    centre_z = sum(z for y, z in path) / count
    sections = []
    for index, (y, z) in enumerate(path):
        before, after = path[index - 1], path[(index + 1) % count]
        ty, tz = after[0] - before[0], after[1] - before[1]
        length = math.hypot(ty, tz)
        ny, nz = tz / length, -ty / length
        if (y - centre_y) * ny + (z - centre_z) * nz < 0.0:
            ny, nz = -ny, -nz
        sections.append([(x + a, y + ny * b, z + nz * b) for a, b in belt_section()])
    bm = loft(sections, closed=True)
    return new_object(ctx, name, bm, parent)


def pulley_mover(wheel, crank_radius):
    ratio = crank_radius / wheel["radius"]
    x, y, z = wheel["centre"]
    return lambda angle: Matrix.Translation((0.0, y, z)) @ Matrix.Rotation(math.radians(angle) * ratio, 4, "X")


def build_pulley(ctx, name, design, wheel, parent):
    x = wheel["centre"][0]
    hub_to = x + belt_width() / 2.0 + ALTERNATOR_GAP - 0.0003 if wheel["key"] == "alternator_pulley" else None
    obj = new_object(ctx, name, pulley_mesh(wheel["radius"], x, hub_to), parent)
    if wheel["key"] == "crank_pulley":
        snout = design.main_journal / 2.0 * 0.72 + 0.00005
        boolean(ctx, obj, [transformed(revolve([(0.0, x - 0.03), (snout, x - 0.03), (snout, x + 0.03), (0.0, x + 0.03)], 48), along_x())], "DIFFERENCE")
    shade(obj.data, 35.0)
    return obj


def build_alternator(ctx, name, wheel, parent):
    x, y, z = wheel["centre"]
    start = x + belt_width() / 2.0 + ALTERNATOR_GAP
    radius = ALTERNATOR_RADIUS
    body = revolve([(0.0, start), (radius * 0.6, start), (radius, start + 0.01), (radius, start + ALTERNATOR_LENGTH - 0.012),
                    (radius * 0.7, start + ALTERNATOR_LENGTH), (0.0, start + ALTERNATOR_LENGTH)], 48)
    obj = new_object(ctx, name, transformed(body, Matrix.Translation((0.0, y, z)) @ along_x()), parent)
    vents = []
    for k in range(12):
        angle = 2.0 * math.pi * k / 12
        vy, vz = math.cos(angle) * radius, math.sin(angle) * radius
        slot = transformed(prism([(-0.004, -0.002), (0.004, -0.002), (0.004, 0.002), (-0.004, 0.002)], start + 0.02, start + 0.05), YZ_TO_X)
        vents.append(transformed(slot, Matrix.Translation((0.0, y + vy, z + vz)) @ Matrix.Rotation(angle, 4, "X")))
    boolean(ctx, obj, vents, "DIFFERENCE")
    shade(obj.data, 35.0)
    return obj


def bracket_outline(design, wheel):
    x, y, z = wheel["centre"]
    edge = crankcase_half_width(design)
    return [(edge - 0.001, z - 0.02), (y, z - 0.03), (y, z + 0.03), (edge - 0.001, z + 0.02)]


def build_alternator_bracket(ctx, name, design, wheel, parent):
    x = wheel["centre"][0] + belt_width() / 2.0 + ALTERNATOR_GAP + ALTERNATOR_LENGTH - BRACKET_INSET
    bm = transformed(prism(bracket_outline(design, wheel), x, x + 0.01), YZ_TO_X)
    return new_object(ctx, name, bm, parent)


def flywheel_x(design):
    return flange_end(design)


def flywheel_bolt_count(design):
    return 8 if design.cylinders > 4 else 6


def flywheel_bolt_points(design):
    return flange_bolt_points(design, flywheel_bolt_count(design))


def build_flywheel(ctx, name, design, parent):
    x = flywheel_x(design)
    teeth = ring_teeth(design)
    outline, sizes = gear_outline(teeth, RING_MODULE, 20.0, "involute", 3)
    ring = transformed(prism([(px, py) for px, py in outline], x + FLYWHEEL_THICKNESS - RING_WIDTH, x + FLYWHEEL_THICKNESS), YZ_TO_X)
    disc_radius = sizes["root_radius"] - 0.001
    disc = transformed(revolve([(0.0, x), (disc_radius * 0.55, x), (disc_radius * 0.6, x + 0.006), (disc_radius, x + 0.008), (disc_radius, x + FLYWHEEL_THICKNESS),
                                (0.0, x + FLYWHEEL_THICKNESS)], 96), along_x())
    obj = new_object(ctx, name, disc, parent)
    boolean(ctx, obj, [ring], "UNION")
    holes = [transformed(revolve([(0.0, x - 0.01), (FLYWHEEL_BOLT_SIZE / 2000.0 + 0.0005, x - 0.01), (FLYWHEEL_BOLT_SIZE / 2000.0 + 0.0005, x + 0.04), (0.0, x + 0.04)], 16), Matrix.Translation((0.0, py, pz)) @ along_x())
             for py, pz in flywheel_bolt_points(design)]
    boolean(ctx, obj, holes, "DIFFERENCE")
    shade(obj.data, 35.0)
    return obj
