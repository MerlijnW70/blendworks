import math

from mathutils import Matrix, Vector

from .block_cavities import bank_matrix, cap_size, head_bolt_points
from .crank_layout import block_length, flange_end, flange_start, main_positions
from .engine_covers import COVER_RAIL, RAIL_LEDGE, pan_outline, rail_outline
from .engine_drive import FLYWHEEL_BOLT_SIZE, pulleys, FLYWHEEL_THICKNESS, flywheel_bolt_points, flywheel_x
from .engine_head import bolt_floor, head_top, journal_radius
from .engine_manifolds import port_frame, runner_radius
from .engine_piston import ROD_BOLT_OFFSET, ROD_BOLT_RATIO
from .engine_pose import crank_mover, rod_mover
from .fasteners import ISO_HEX, Placement, nearest_size
from .front_stack import COVER_WALL

ENGAGEMENT = 1.5
DAMPER_CLEARANCE = 0.015
COVER_THREAD = 0.009
TIMING_INSET = 0.0045
COVER_BOLT_SIZE = 6
CAM_CAP_BOLT_SIZE = 6
MANIFOLD_BOLT_SIZE = 8
MAIN_BOLT_RATIO = 0.12


def seat(point, axis):
    rotation = Vector((0.0, 0.0, 1.0)).rotation_difference(Vector(axis).normalized()).to_matrix().to_4x4()
    return Matrix.Translation(point) @ rotation


def head_bolts(design, sides_of):
    size = nearest_size(design.head_bolt)
    placements = []
    for bank, sides in sides_of.items():
        matrix = bank_matrix(design.bank_angles()[bank])
        floor = bolt_floor(design, sides)
        bottom = design.deck_height - design.jacket_depth - design.deck_thickness
        for x, u in head_bolt_points(design, bank):
            placements.append(Placement("head_bolt", size, floor - bottom - 0.003, matrix @ seat((x, u, floor), (0.0, 0.0, 1.0)), bank=bank,
                                        hosts=(f"head_{bank + 1}", "block")))
    return placements


def main_cap_bolts(design):
    size = nearest_size(MAIN_BOLT_RATIO * design.bore)
    half_width, depth = cap_size(design)
    offset = (design.main_journal / 2.0 + half_width) / 2.0
    return [Placement("main_cap_bolt", size, depth + ENGAGEMENT * size / 1000.0, seat((x, side * offset, -depth), (0.0, 0.0, -1.0)),
                      hosts=(f"main_cap_{index + 1}", "block")) for index, x in enumerate(main_positions(design)) for side in (-1.0, 1.0)]


def cam_cap_bolts(design, sides_of):
    placements = []
    for bank, sides in sides_of.items():
        matrix = bank_matrix(design.bank_angles()[bank])
        xs = [x for x, _ in head_bolt_points(design, bank)[::2]]
        for side in sides.values():
            u, w = side.cam_axis(design)
            journal = journal_radius(side)
            top = w + journal + 0.007
            for index, x in enumerate(xs):
                for offset in (-1.0, 1.0):
                    point = (x, u + offset * (journal + 0.0045), top)
                    placements.append(Placement("cam_cap_bolt", CAM_CAP_BOLT_SIZE, journal + 0.007 + 0.012, matrix @ seat(point, (0.0, 0.0, 1.0)), bank=bank,
                                                hosts=(f"cam_cap_{bank + 1}_{side.name}_{index + 1}", f"head_{bank + 1}")))
    return placements


def perimeter(points, spacing, inset):
    count = len(points)
    total = sum(math.dist(points[k], points[(k + 1) % count]) for k in range(count))
    number = max(4, round(total / spacing))
    found = []
    cx = sum(p[0] for p in points) / count
    cy = sum(p[1] for p in points) / count
    for index in range(number):
        target = total * index / number
        walked = 0.0
        for k in range(count):
            a, b = points[k], points[(k + 1) % count]
            length = math.dist(a, b)
            if walked + length >= target:
                t = (target - walked) / length
                x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                scale = inset / max(math.hypot(x - cx, y - cy), 1e-9)
                found.append((x - (x - cx) * scale, y - (y - cy) * scale))
                break
            walked += length
    return found


def pan_bolts(design):
    spacing = design.rules["cover_bolt_spacing"]["value"]
    top = -design.skirt_depth - design.gasket - 0.004
    return [Placement("oil_pan_bolt", COVER_BOLT_SIZE, 0.004 + design.gasket + COVER_THREAD, seat((x, y, top), (0.0, 0.0, -1.0)), hosts=("oil_pan", "block"))
            for x, y in perimeter(pan_outline(design), spacing, 0.005)]


def cam_cover_bolts(design, sides_of):
    spacing = design.rules["cover_bolt_spacing"]["value"]
    placements = []
    for bank, sides in sides_of.items():
        matrix = bank_matrix(design.bank_angles()[bank])
        rail = head_top(design, sides) + COVER_RAIL
        reach = [(side.cam_axis(design)[0], side.lobe.base_radius + side.lobe.lift + ISO_HEX[COVER_BOLT_SIZE]["washer"]) for side in sides.values()]
        for x, u in perimeter(rail_outline(design, sides), spacing, RAIL_LEDGE / 2.0):
            if any(abs(u - cam_u) < clear for cam_u, clear in reach):
                continue
            placements.append(Placement("cam_cover_bolt", COVER_BOLT_SIZE, COVER_RAIL + 0.012, matrix @ seat((x, u, rail), (0.0, 0.0, 1.0)), bank=bank,
                                        hosts=(f"cam_cover_{bank + 1}", f"head_{bank + 1}")))
    return placements


def timing_cover_bolts(design, outline, front_x):
    spacing = design.rules["cover_bolt_spacing"]["value"]
    depth = block_length(design)[0] - front_x + COVER_WALL
    return [Placement("timing_cover_bolt", COVER_BOLT_SIZE, depth + 0.012, seat((front_x - COVER_WALL, y, z), (-1.0, 0.0, 0.0)), hosts=("timing_cover",))
            for y, z in perimeter(outline, spacing, TIMING_INSET) if clear_of_pulleys(design, outline, y, z)]


def clear_of_pulleys(design, outline, y, z):
    return all(math.hypot(y - wheel["centre"][1], z - wheel["centre"][2]) > wheel["radius"] + DAMPER_CLEARANCE for wheel in pulleys(design, outline))


def flywheel_bolts(design):
    x = flywheel_x(design) + FLYWHEEL_THICKNESS
    mover = crank_mover()
    placements = []
    for y, z in flywheel_bolt_points(design):
        local = seat((x, y, z), (1.0, 0.0, 0.0))
        placements.append(Placement("flywheel_bolt", FLYWHEEL_BOLT_SIZE, FLYWHEEL_THICKNESS + flange_end(design) - flange_start(design) - 0.002, local, mover=offset_mover(mover, local), washer=False,
                                     hosts=("flywheel", "crankshaft")))
    return placements


def rod_bolts(design):
    size = nearest_size(ROD_BOLT_RATIO * design.bore)
    big = design.pin_journal / 2.0
    placements = []
    for cylinder in design.layout_of:
        mover = rod_mover(design, cylinder)
        for side in (-1.0, 1.0):
            local = seat((0.0, side * big * ROD_BOLT_OFFSET, -big * 0.5), (0.0, 0.0, -1.0))
            placements.append(Placement("rod_bolt", size, big * 1.0, local, mover=offset_mover(mover, local), washer=False,
                                         hosts=(f"rod_{cylinder.number}",)))
    return placements


def manifold_bolts(design, sides_of):
    placements = []
    for bank, sides in sides_of.items():
        for name in ("intake", "exhaust"):
            side = sides[name]
            radius = runner_radius(side)
            for cylinder in design.bank_cylinders(bank):
                point, normal = port_frame(design, bank, side, cylinder)
                for offset in (-1.0, 1.0):
                    spot = point + Vector((offset * (radius + 0.004), 0.0, 0.0)) + normal * 0.008
                    placements.append(Placement(f"{name}_manifold_bolt", MANIFOLD_BOLT_SIZE, 0.008 + 0.014, seat(spot, normal), bank=bank,
                                                  hosts=(manifold_key(name, bank), f"head_{bank + 1}")))
    return placements


def manifold_key(name, bank):
    return "intake_manifold" if name == "intake" else f"exhaust_manifold_{bank + 1}"


def offset_mover(mover, local):
    return lambda angle: mover(angle) @ local


def all_bolts(design, sides_of, timing_outline, front_x):
    return (head_bolts(design, sides_of) + main_cap_bolts(design) + cam_cap_bolts(design, sides_of) + pan_bolts(design) +
            cam_cover_bolts(design, sides_of) + timing_cover_bolts(design, timing_outline, front_x) + flywheel_bolts(design) + rod_bolts(design) +
            manifold_bolts(design, sides_of))

