import math

from mathutils import Matrix

from .block_cavities import YZ_TO_X, bank_matrix, head_bolt_points
from .crank_layout import block_length
from .engine_block import crankcase_half_width, deck_half_width
from .engine_head import head_outline, head_top, journal_radius
from .mesh_kit import along_x, boolean, hull, loft, new_object, prism, revolve, rounded_rectangle, shade, transformed, tube
from .front_stack import COVER_CLEARANCE, COVER_WALL
from .valve_layout import plug_point, plug_radius

PAN_WALL = 0.002
PAN_CLEARANCE = 0.03
FLANGE = 0.008
RING_MODULE = 0.0025
RING_TEETH_PER_BORE = 3.3
STAND_CLEARANCE = 0.005
COVER_RAIL = 0.006
RAIL_LEDGE = 0.014
END_LEDGE = 0.001
CORNER = 0.008
CAM_PASSAGE = 0.0015
CROWN_RADIUS = 0.022
CROWN_STEPS = 5


def ring_teeth(design):
    return 2 * round(RING_TEETH_PER_BORE * design.bore / RING_MODULE / 2.0)


def flywheel_radius(design):
    return RING_MODULE * (ring_teeth(design) / 2.0 + 1.0)


def pan_depth(design):
    return design.swing_radius + PAN_CLEARANCE


def crank_height(design):
    return max(pan_depth(design), flywheel_radius(design)) + STAND_CLEARANCE


def cover_height(sides):
    return max(side.lobe.base_radius + side.lobe.lift for side in sides.values()) + COVER_CLEARANCE + CROWN_RADIUS


def head_top_span(design, sides):
    outline = head_outline(design, sides)
    us = [u for u, w in outline]
    return min(us), max(us)


def cover_frame(design, sides):
    low_u, high_u = head_top_span(design, sides)
    x0, x1 = block_length(design)
    return (x0 + x1) / 2.0, (low_u + high_u) / 2.0, x1 - x0, high_u - low_u


def rail_outline(design, sides, inset=0.0):
    centre_x, centre_u, length, width = cover_frame(design, sides)
    return [(centre_x + x, centre_u + y) for x, y in rounded_rectangle(length - 2.0 * inset, width - 2.0 * inset, max(0.02 - inset, 0.004), 6)]


def formed(design, sides, low, height, inset, end_inset):
    centre_x, centre_u, length, width = cover_frame(design, sides)
    sections = []
    straight = height - CROWN_RADIUS
    for step in range(CROWN_STEPS + 1):
        angle = 0.5 * math.pi * step / CROWN_STEPS
        shrink_by = CROWN_RADIUS * (1.0 - math.cos(angle))
        draft = math.tan(math.radians(design.draft)) * straight
        level = low + straight + CROWN_RADIUS * math.sin(angle)
        end_shrink = shrink_by if step == CROWN_STEPS else 0.0
        outline = rounded_rectangle(length - 2.0 * (end_inset + end_shrink), width - 2.0 * (inset + shrink_by + draft), max(CORNER - shrink_by, 0.004), 6)
        sections.append([(centre_x + x, centre_u + y, level) for x, y in outline])
    base = rounded_rectangle(length - 2.0 * end_inset, width - 2.0 * inset, CORNER, 6)
    sections.insert(0, [(centre_x + x, centre_u + y, low) for x, y in base])
    return loft(sections)


def build_cam_cover(ctx, name, design, bank, sides, parent):
    top = head_top(design, sides)
    height = cover_height(sides)
    obj = new_object(ctx, name, prism(rail_outline(design, sides), top, top + COVER_RAIL), parent)
    boolean(ctx, obj, [formed(design, sides, top + COVER_RAIL - 0.0005, height - COVER_RAIL, RAIL_LEDGE, END_LEDGE)], "UNION")
    hollow = formed(design, sides, top - 0.001, height - COVER_WALL + 0.001, RAIL_LEDGE + COVER_WALL, END_LEDGE + COVER_WALL)
    holes = [well(design, cylinder, top - 0.001, top + height + 0.01, 0.0, plug_radius(design) * 1.7) for cylinder in design.bank_cylinders(bank)]
    boolean(ctx, obj, [hollow] + holes + cam_passages(design, sides), "DIFFERENCE")
    tubes = [well(design, cylinder, top + 0.0005, top + height - 0.0005, plug_radius(design) * 1.7, plug_radius(design) * 1.7 + COVER_WALL)
             for cylinder in design.bank_cylinders(bank)]
    boolean(ctx, obj, tubes, "UNION")
    shade(obj.data, 35.0)
    obj.matrix_basis = bank_matrix(design.bank_angles()[bank])
    return obj


def cam_passages(design, sides):
    x0 = block_length(design)[0]
    found = []
    for side in sides.values():
        u, w = side.cam_axis(design)
        radius = journal_radius(side) * 0.75 + CAM_PASSAGE
        bm = revolve([(0.0, x0 - 0.01), (radius, x0 - 0.01), (radius, x0 + END_LEDGE + COVER_WALL + 0.002), (0.0, x0 + END_LEDGE + COVER_WALL + 0.002)], 32)
        found.append(transformed(bm, Matrix.Translation((0.0, u, w)) @ along_x()))
    return found


def well(design, cylinder, low, high, inner, outer):
    x, u = plug_point(design)
    bm = tube(inner, outer, low, high, 32) if inner > 0.0 else revolve([(0.0, low), (outer, low), (outer, high), (0.0, high)], 32)
    return transformed(bm, Matrix.Translation((cylinder.x + x, u, 0.0)))


def build_head_gasket(ctx, name, design, bank, parent):
    x0, x1 = block_length(design)
    half = deck_half_width(design)
    deck = design.deck_height
    outline = [((x0 + x1) / 2.0 + x, y) for x, y in rounded_rectangle(x1 - x0, 2.0 * half, 0.004, 3)]
    obj = new_object(ctx, name, prism(outline, deck, deck + design.gasket), parent)
    holes = []
    for cylinder in design.bank_cylinders(bank):
        radius = design.bore / 2.0 + 0.0005
        holes.append(transformed(revolve([(0.0, deck - 0.001), (radius, deck - 0.001), (radius, deck + 0.002), (0.0, deck + 0.002)], 64),
                                 Matrix.Translation((cylinder.x, 0.0, 0.0))))
    for x, u in head_bolt_points(design, bank):
        radius = design.head_bolt / 2.0 + 0.0005
        holes.append(transformed(revolve([(0.0, deck - 0.001), (radius, deck - 0.001), (radius, deck + 0.002), (0.0, deck + 0.002)], 16),
                                 Matrix.Translation((x, u, 0.0))))
    boolean(ctx, obj, holes, "DIFFERENCE")
    obj.matrix_basis = bank_matrix(design.bank_angles()[bank])
    return obj


def pan_outline(design, grow=0.0):
    x0, x1 = block_length(design)
    half = crankcase_half_width(design)
    return [((x0 + x1) / 2.0 + x, y) for x, y in rounded_rectangle(x1 - x0 + 2.0 * grow, 2.0 * (half + grow), 0.012 + grow, 6)]


def build_oil_pan(ctx, name, design, parent):
    top = -design.skirt_depth - design.gasket
    bottom = -pan_depth(design)
    x0, x1 = block_length(design)
    half = crankcase_half_width(design)
    flange = prism(pan_outline(design), top - 0.004, top)
    sump_half = half - 0.012
    outline = [((x0 + x1) / 2.0 + x, y) for x, y in rounded_rectangle(x1 - x0 - 0.02, 2.0 * sump_half, 0.03, 8)]
    taper = math.tan(math.radians(design.draft + 4.0)) * (top - bottom)
    inner_outline = [((x0 + x1) / 2.0 + x, y) for x, y in rounded_rectangle(x1 - x0 - 0.02 - 2.0 * taper, 2.0 * (sump_half - taper), 0.03, 8)]
    body = loft_between(outline, top - 0.004, inner_outline, bottom)
    obj = new_object(ctx, name, flange, parent)
    boolean(ctx, obj, [body], "UNION")
    hollow = loft_between(shrink(outline, PAN_WALL), top + 0.001, shrink(inner_outline, PAN_WALL), bottom + PAN_WALL)
    boolean(ctx, obj, [hollow], "DIFFERENCE")
    shade(obj.data, 35.0)
    return obj


def shrink(outline, amount):
    cx = sum(x for x, y in outline) / len(outline)
    cy = sum(y for x, y in outline) / len(outline)
    out = []
    for x, y in outline:
        dx, dy = x - cx, y - cy
        out.append((x - math.copysign(amount, dx), y - math.copysign(amount, dy)))
    return out


def loft_between(top_outline, top, bottom_outline, bottom):
    return loft([[(x, y, bottom) for x, y in bottom_outline], [(x, y, top) for x, y in top_outline]])


def build_pan_gasket(ctx, name, design, parent):
    top = -design.skirt_depth
    obj = new_object(ctx, name, prism(pan_outline(design), top - design.gasket, top), parent)
    inner = shrink(pan_outline(design), 0.008)
    boolean(ctx, obj, [prism(inner, top - 0.01, top + 0.01)], "DIFFERENCE")
    return obj


def timing_outline(paths, grow):
    points = [(point.y, point.z) for path in paths for point in path]
    rim = []
    for y, z in points:
        for k in range(8):
            angle = 2.0 * math.pi * k / 8
            rim.append((y + grow * math.cos(angle), z + grow * math.sin(angle)))
    return hull(rim)


def build_timing_cover(ctx, name, design, paths, front_x, parent):
    x0 = block_length(design)[0]
    outer = timing_outline(paths, COVER_CLEARANCE + COVER_WALL)
    inner = timing_outline(paths, COVER_CLEARANCE)
    obj = new_object(ctx, name, transformed(prism(outer, front_x - COVER_WALL, x0), YZ_TO_X), parent)
    snout = design.main_journal / 2.0 * 0.72 + 0.0015
    cuts = [transformed(prism(inner, front_x, x0 + 0.001), YZ_TO_X),
            transformed(revolve([(0.0, front_x - 0.01), (snout, front_x - 0.01), (snout, x0), (0.0, x0)], 48), along_x())]
    boolean(ctx, obj, cuts, "DIFFERENCE")
    shade(obj.data, 35.0)
    return obj

