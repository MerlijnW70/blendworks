import math

from .block_cavities import (YZ_TO_X, bank_matrix, bay_cutters, bolt_bosses, bolt_holes, bore_cutter, cap_pockets, cap_size, galleries, jacket_cutter,
                             liners)
from .crank_layout import block_length, main_bore, main_positions
from .engine_crank import cylinder_x
from mathutils import Matrix

MOUNT_SPREAD = 0.28
MOUNT_PAD_RATIO = 0.6

from .mesh_kit import box, boolean, loft, new_object, prism, revolve, shade, transformed


def deck_half_width(design):
    return design.bore / 2.0 + design.liner_wall + design.water_jacket + design.outer_wall


def crankcase_half_width(design):
    return max(design.swing_radius + design.outer_wall + 0.004, deck_half_width(design) if design.layout == "inline" else 0.0)


def tower(design, angle):
    half = deck_half_width(design)
    deck = design.deck_height
    low = deck * 0.25
    flare = math.tan(math.radians(design.draft)) * (deck - low)
    x0, x1 = block_length(design)
    outline = [(-half - flare, low), (half + flare, low), (half, deck), (-half, deck)]
    bm = transformed(prism(outline, x0, x1), YZ_TO_X)
    return transformed(bm, bank_matrix(angle))


def crankcase_top(design):
    return design.deck_height * 0.45 if design.layout == "inline" else design.deck_height * 0.3


def crankcase(design):
    half = crankcase_half_width(design)
    x0, x1 = block_length(design)
    top = crankcase_top(design)
    taper = math.tan(math.radians(design.draft)) * (top + design.skirt_depth)
    outline = [(-half, -design.skirt_depth), (half, -design.skirt_depth), (half - taper, top), (-half + taper, top)]
    return transformed(prism(outline, x0, x1), YZ_TO_X)


def ribs(design):
    half = crankcase_half_width(design)
    top = crankcase_top(design)
    bottom = -design.skirt_depth
    thick = design.rib_thickness
    parts = []
    for x in main_positions(design):
        for side in (-1.0, 1.0):
            inner = side * (half - 0.001)
            base = [(x - thick * 0.6, inner), (x + thick * 0.6, inner), (x + thick / 2.0, side * (half + design.rib_depth)), (x - thick / 2.0, side * (half + design.rib_depth))]
            tip = [(x - thick * 0.6, inner), (x + thick * 0.6, inner), (x + thick / 2.0, side * (half + 0.0015)), (x - thick / 2.0, side * (half + 0.0015))]
            parts.append(loft([[(px, py, bottom) for px, py in base], [(px, py, top - 0.004) for px, py in tip]]))
    return parts


def mount_spots(design):
    half = crankcase_half_width(design)
    length = block_length(design)
    centre = (length[0] + length[1]) / 2.0
    span = (length[1] - length[0]) * MOUNT_SPREAD
    low, high = -design.skirt_depth * 0.6, crankcase_top(design) * 0.7
    face = half + design.rib_depth * 1.3
    return [(centre + shift * span, side, face, low, high) for shift in (-1.0, 1.0) for side in (-1.0, 1.0)]


def mount_points(design):
    return [(x, side * face, (low + high) / 2.0, 0.0, side, 0.0) for x, side, face, low, high in mount_spots(design)]


def mount_bosses(design):
    half = crankcase_half_width(design)
    pad = design.bore * MOUNT_PAD_RATIO
    parts = []
    for x, side, face, low, high in mount_spots(design):
        inner, outer = side * (half - 0.001), side * face
        parts.append(box((x - pad / 2.0, min(inner, outer), low), (x + pad / 2.0, max(inner, outer), high)))
    return parts


def mount_holes(design):
    pad = design.bore * MOUNT_PAD_RATIO
    holes = []
    for x, side, face, low, high in mount_spots(design):
        for dx, dz in ((-0.3, 0.25), (0.3, 0.25), (0.0, 0.75)):
            point = (x + dx * pad, side * face, low + dz * (high - low))
            bm = revolve([(0.0, -0.02), (0.005, -0.02), (0.005, 0.002), (0.0, 0.002)], 16)
            holes.append(transformed(bm, Matrix.Translation(point) @ Matrix.Rotation(math.radians(-90.0 * side), 4, "X")))
    return holes


def build_block(ctx, name, design, parent):
    length = block_length(design)
    obj = new_object(ctx, name, crankcase(design), parent)
    boolean(ctx, obj, [tower(design, angle) for angle in design.bank_angles()] + ribs(design) + mount_bosses(design), "UNION")
    jackets = [jacket_cutter(design, bank) for bank in range(design.banks)]
    boolean(ctx, obj, jackets + bay_cutters(design, length) + cap_pockets(design), "DIFFERENCE")
    boolean(ctx, obj, liners(design) + bolt_bosses(design), "UNION")
    cuts = [bore_cutter(design, cylinder) for cylinder in design.layout_of] + bolt_holes(design) + mount_holes(design) + galleries(design, length, crankcase_half_width(design))
    boolean(ctx, obj, cuts + [cylinder_x(main_bore(design), length[0] - 0.01, length[1] + 0.01)], "DIFFERENCE")
    shade(obj.data, 35.0)
    return obj


def build_main_cap(ctx, name, design, x, parent):
    half_width, depth = cap_size(design)
    half = design.main_width / 2.0
    body = box((x - half, -half_width, -depth), (x + half, half_width, 0.0))
    obj = new_object(ctx, name, body, parent)
    boolean(ctx, obj, [cylinder_x(main_bore(design), x - half - 0.01, x + half + 0.01)], "DIFFERENCE")
    shade(obj.data, 35.0)
    return obj
