import math

from mathutils import Matrix

from .crank_layout import main_bore, main_positions, throws
from .engine_crank import cylinder_x
from .mesh_kit import box, prism, revolve, rounded_rectangle, transformed, tube

BORE_SEGMENTS = 64
BAY_OVERLAP = 0.002
YZ_TO_X = Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))


def bank_matrix(angle, x=0.0):
    return Matrix.Translation((x, 0.0, 0.0)) @ Matrix.Rotation(math.radians(-angle), 4, "X")


def liner_radius(design):
    return design.bore / 2.0 + design.liner_wall


def bank_span(design, bank):
    xs = [cylinder.x for cylinder in design.bank_cylinders(bank)]
    return min(xs), max(xs)


def head_bolt_points(design, bank):
    first, last = bank_span(design, bank)
    spacing = design.bore_spacing
    count = len(design.bank_cylinders(bank))
    u = liner_radius(design) + design.water_jacket / 2.0
    xs = [first - spacing / 2.0 + spacing * index for index in range(count + 1)]
    return [(x, side * u) for x in xs for side in (-1.0, 1.0)]


def bank_box(design, bank, low_w, high_w, grow):
    first, last = bank_span(design, bank)
    half = liner_radius(design) + grow
    length = last - first + 2.0 * half
    outline = [((first + last) / 2.0 + x, y) for x, y in rounded_rectangle(length, 2.0 * half, half, 10)]
    return transformed(prism(outline, low_w, high_w), bank_matrix(design.bank_angles()[bank]))


def jacket_cutter(design, bank):
    top = design.deck_height - design.deck_thickness
    return bank_box(design, bank, top - design.jacket_depth, top, design.water_jacket)


def liners(design):
    parts = []
    for cylinder in design.layout_of:
        bm = tube(design.bore / 2.0 - 0.0005, liner_radius(design), design.liner_bottom, design.deck_height - 0.0005, BORE_SEGMENTS)
        parts.append(transformed(bm, bank_matrix(cylinder.bank_angle, cylinder.x)))
    return parts


def bolt_bosses(design):
    parts = []
    radius = design.head_bolt * 1.1
    for bank, angle in enumerate(design.bank_angles()):
        top = design.deck_height - 0.0005
        low = top - design.jacket_depth - design.deck_thickness - 0.002
        for x, u in head_bolt_points(design, bank):
            bm = revolve([(0.0, low), (radius, low), (radius, top), (0.0, top)], 24)
            parts.append(transformed(bm, bank_matrix(angle) @ Matrix.Translation((x, u, 0.0))))
    return parts


def bolt_holes(design):
    parts = []
    radius = design.head_bolt / 2.0
    depth = design.jacket_depth + design.deck_thickness
    for bank, angle in enumerate(design.bank_angles()):
        top = design.deck_height + 0.002
        for x, u in head_bolt_points(design, bank):
            bm = revolve([(0.0, top - depth), (radius, top - depth), (radius, top), (0.0, top)], 16)
            parts.append(transformed(bm, bank_matrix(angle) @ Matrix.Translation((x, u, 0.0))))
    return parts


def bore_cutter(design, cylinder):
    low = min(design.liner_bottom, 0.0) - 0.002
    bm = revolve([(0.0, low), (design.bore / 2.0, low), (design.bore / 2.0, design.deck_height + 0.002), (0.0, design.deck_height + 0.002)], BORE_SEGMENTS)
    return transformed(bm, bank_matrix(cylinder.bank_angle, cylinder.x))


def bay_cutters(design, block_length):
    mains = main_positions(design)
    half = design.main_width / 2.0
    radius = design.swing_radius
    cutters = []
    for index in range(len(throws(design))):
        x0, x1 = mains[index] + half, mains[index + 1] - half
        cutters.append(cylinder_x(radius, x0, x1, segments=48))
        cutters.append(box((x0, -radius, -design.skirt_depth - 0.01), (x1, radius, BAY_OVERLAP)))
    x0, x1 = block_length
    cutters.append(cylinder_x(main_bore(design), x0 - 0.01, x1 + 0.01))
    return cutters


def gallery_point(design, half_width):
    return half_width - design.outer_wall * 2.0 - design.oil_gallery / 2.0, design.main_journal * 0.55


def galleries(design, block_length, half_width):
    y, z = gallery_point(design, half_width)
    x0, x1 = block_length
    parts = [cylinder_x(design.oil_gallery / 2.0, x0 - 0.001, x1 - design.main_width * 0.1, y, z, 16)]
    feed = design.oil_gallery * 0.35
    for x in main_positions(design):
        length = math.hypot(y, z)
        bm = revolve([(0.0, 0.0), (feed, 0.0), (feed, length), (0.0, length)], 12)
        rotation = Matrix.Rotation(math.atan2(-y, z), 4, "X")
        parts.append(transformed(bm, Matrix.Translation((x, 0.0, 0.0)) @ rotation))
    return parts


def cap_size(design):
    return design.main_journal / 2.0 * 1.9, design.skirt_depth - 0.002


def cap_pockets(design):
    half_width, depth = cap_size(design)
    half = design.main_width / 2.0
    return [box((x - half - 0.0003, -half_width - 0.0003, -design.skirt_depth - 0.01), (x + half + 0.0003, half_width + 0.0003, 0.0)) for x in main_positions(design)]
