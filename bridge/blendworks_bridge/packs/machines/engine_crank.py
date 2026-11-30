import math

from mathutils import Matrix

from .crank_layout import flange_end, flange_start, main_positions, throws
from .front_stack import snout_end
from .mesh_kit import along_x, hull, merged, prism, revolve, ring_points, solid, transformed

JOURNAL_SEGMENTS = 48
WEB_SEGMENTS = 24
OVERLAP = 0.0005
THRUST_GAP = 0.00015


def cylinder_x(radius, x0, x1, y=0.0, z=0.0, segments=JOURNAL_SEGMENTS):
    bm = revolve([(0.0, x0), (radius, x0), (radius, x1), (0.0, x1)], segments)
    transformed(bm, Matrix.Translation((0.0, y, z)) @ along_x())
    return bm


def pin_centre(design, cylinder):
    angle = math.radians(cylinder.pin_angle)
    return design.crank_radius * math.sin(angle), design.crank_radius * math.cos(angle)


def web_outline(design, pin_angle):
    a = design.crank_radius
    angle = math.radians(pin_angle)
    pin_y, pin_z = a * math.sin(angle), a * math.cos(angle)
    points = [(pin_z + z, pin_y + y) for y, z in ring_points(design.pin_journal / 2.0 * 1.3, WEB_SEGMENTS)]
    points += [(z, y) for y, z in ring_points(design.main_journal / 2.0 * 1.15, WEB_SEGMENTS)]
    reach = design.counterweight_radius
    for k in range(13):
        sweep = math.radians(180.0 - 65.0 + 130.0 * k / 12.0) + angle
        points.append((reach * math.cos(sweep), reach * math.sin(sweep)))
    return [(y, z) for z, y in hull(points)]


def web(design, pin_angle, x0, x1):
    outline = web_outline(design, pin_angle)
    bm = prism([(y, z) for y, z in outline], x0, x1)
    swap = Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    return transformed(bm, swap)


def crank_pieces(design):
    mains = main_positions(design)
    half_main = design.main_width / 2.0
    pieces = [cylinder_x(design.main_journal / 2.0, x - half_main - THRUST_GAP - OVERLAP, x + half_main + THRUST_GAP + OVERLAP) for x in mains]
    for index, centre in enumerate(throws(design)):
        group = [cylinder for cylinder in design.layout_of if cylinder.throw == index]
        start = mains[index] + half_main
        end = mains[index + 1] - half_main
        first, last = group[0], group[-1]
        pieces.append(web(design, first.pin_angle, start + THRUST_GAP, start + design.web + OVERLAP))
        pieces.append(web(design, last.pin_angle, end - design.web - OVERLAP, end - THRUST_GAP))
        for cylinder in group:
            y, z = pin_centre(design, cylinder)
            low, high = pin_span(design, cylinder)
            pieces.append(cylinder_x(design.pin_journal / 2.0, low - OVERLAP, high + OVERLAP, y, z))
    front, rear = mains[0] - half_main, mains[-1] + half_main
    snout = design.main_journal / 2.0 * 0.72
    pieces.append(cylinder_x(snout, front - snout_length(design), front + OVERLAP))
    pieces.append(cylinder_x(design.main_journal / 2.0, rear - OVERLAP, flange_start(design) + OVERLAP))
    pieces.append(cylinder_x(flange_radius(design), flange_start(design), flange_end(design)))
    return pieces


def snout_length(design):
    return main_positions(design)[0] - design.main_width / 2.0 - snout_end(design)


def flange_radius(design):
    return design.main_journal / 2.0 * 1.25


def pin_span(design, cylinder):
    centre = throws(design)[cylinder.throw]
    width = design.pin_width
    if design.layout == "v":
        offset = -width / 2.0 if cylinder.bank == 0 else width / 2.0
        return centre + offset - width / 2.0, centre + offset + width / 2.0
    return centre - width / 2.0, centre + width / 2.0


def flange_bolt_points(design, count):
    radius = flange_radius(design) * 0.75
    return [(radius * math.cos(2.0 * math.pi * k / count + math.pi / count), radius * math.sin(2.0 * math.pi * k / count + math.pi / count)) for k in range(count)]


def flange_holes(design, count, size):
    radius = size / 2000.0 + 0.0003
    return [cylinder_x(radius, flange_start(design) + 0.001, flange_end(design) + 0.001, y, z, 16) for y, z in flange_bolt_points(design, count)]


def build_crank(ctx, name, design, parent, flange_bolts=(6, 10)):
    pieces = crank_pieces(design)
    return solid(ctx, name, merged(pieces[:1]), unions=pieces[1:], cuts=flange_holes(design, *flange_bolts), parent=parent)
