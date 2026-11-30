import math

from mathutils import Matrix

from .engine_crank import cylinder_x
from .crank_layout import pin_bore, wrist_bore
from .fasteners import nearest_size
from .mesh_kit import box, merged, prism, revolve, solid, transformed, tube

PISTON_SEGMENTS = 64
ROD_BOLT_RATIO = 0.11
ROD_BOLT_OFFSET = 1.42
BOSS_ROOM = 0.0008
RING_SEGMENTS = 64


def ring_layout(design):
    ring = design.ring_height
    land = design.bore * 0.045
    oil = ring * 2.2
    top = design.compression_height - design.top_land
    first = (top - ring, top)
    second = (first[0] - land - ring, first[0] - land)
    third = (second[0] - land - oil, second[0] - land)
    return [first, second, third]


def ring_depth(design):
    return design.bore / 22.0


def piston_profile(design):
    radius = design.bore / 2.0 - design.piston_clearance / 2.0
    crown = design.compression_height
    bottom = crown - design.piston_length
    depth = ring_depth(design) + 0.0002
    dome = design.dome_height
    dome_radius = design.dome_radius
    outer = [(0.0, crown + max(dome, 0.0))]
    if dome > 0.0:
        outer += [(dome_radius, crown + dome), (dome_radius + dome, crown)]
    elif dome < 0.0:
        outer = [(0.0, crown + dome), (dome_radius, crown + dome), (dome_radius - dome, crown)]
    outer += [(radius - 0.0006, crown), (radius, crown - 0.0006)]
    for low, high in ring_layout(design):
        outer += [(radius, high), (radius - depth, high), (radius - depth, low), (radius, low)]
    wall = design.bore * 0.04
    inner_top = crown - design.bore * 0.1 - max(-dome, 0.0)
    outer += [(radius, bottom), (radius - wall, bottom), (radius - wall * 1.4, inner_top - design.bore * 0.06), (radius - wall * 2.5, inner_top), (0.0, inner_top)]
    return outer


def build_piston(ctx, name, design, parent):
    radius = design.bore / 2.0
    pin_r = design.wrist_pin / 2.0
    body = revolve(piston_profile(design), PISTON_SEGMENTS)
    floor = radius - ring_depth(design) - 0.0002 - BOSS_ROOM
    inner = math.sqrt(max(floor ** 2 - (pin_r * 1.75) ** 2, 0.0))
    boss = cylinder_x(pin_r * 1.75, -inner, inner)
    boss_web = box((-inner, -pin_r * 1.2, 0.0), (inner, pin_r * 1.2, design.compression_height - design.bore * 0.1))
    hole = cylinder_x(wrist_bore(design), -radius * 1.2, radius * 1.2)
    bottom = design.compression_height - design.piston_length
    reliefs = [box((side * radius * 0.72, -radius * 1.1, bottom - 0.01), (side * radius * 1.3, radius * 1.1, -pin_r * 2.0)) for side in (-1.0, 1.0)]
    slot_half = (design.pin_width - 0.0004) * 0.35 + 0.0008
    slot = box((-slot_half, -radius, bottom - 0.01), (slot_half, radius, design.compression_height - design.bore * 0.1 - 0.0005))
    return solid(ctx, name, body, unions=[boss, boss_web], cuts=[hole, slot] + reliefs, parent=parent)


def build_rings(ctx, name, design, parent):
    radius = design.bore / 2.0 - 0.00003
    depth = ring_depth(design)
    parts = []
    for low, high in ring_layout(design):
        parts.append(tube(radius - depth, radius, low + 0.00003, high - 0.00003, RING_SEGMENTS))
    return solid(ctx, name, merged(parts), parent=parent)


def build_wrist_pin(ctx, name, design, parent):
    half = design.bore / 2.0 - design.bore * 0.065
    pin_r = design.wrist_pin / 2.0
    return solid(ctx, name, transformed(tube(pin_r * 0.55, pin_r, -half, half, 32), Matrix.Rotation(math.radians(90.0), 4, "Y")), parent=parent)


def rod_outline(design):
    big = design.pin_journal / 2.0 * 1.5
    small = design.wrist_pin / 2.0 * 1.55
    length = design.rod_length
    return [(-big * 0.62, big * 0.6), (-small * 0.75, length - small * 0.5), (small * 0.75, length - small * 0.5), (big * 0.62, big * 0.6)]


def rod_pocket(design, x0, x1):
    big = design.pin_journal / 2.0
    small = design.wrist_pin / 2.0
    low, high = big * 1.75, design.rod_length - small * 2.3
    outline = [(-big * 0.42, low), (-small * 0.5, high), (small * 0.5, high), (big * 0.42, low)]
    swap = Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    return transformed(prism(outline, min(x0, x1), max(x0, x1)), swap)


def rod_bolt_hole(design, side):
    big = design.pin_journal / 2.0
    radius = nearest_size(ROD_BOLT_RATIO * design.bore) / 2000.0 + 0.0003
    bm = revolve([(0.0, -big), (radius, -big), (radius, big * 0.62), (0.0, big * 0.62)], 16)
    return transformed(bm, Matrix.Translation((0.0, side * big * ROD_BOLT_OFFSET, 0.0)))


def build_rod(ctx, name, design, parent):
    big_r = design.pin_journal / 2.0
    small_r = design.wrist_pin / 2.0
    big_w = design.pin_width - 0.0004
    small_w = big_w * 0.7
    length = design.rod_length
    beam = transformed(prism(rod_outline(design), -small_w / 2.0, small_w / 2.0), Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1))))
    big_end = cylinder_x(big_r * 1.45, -big_w / 2.0, big_w / 2.0)
    bolt_bosses = [box((-big_w / 2.0, side * big_r * ROD_BOLT_OFFSET - big_r * 0.28, -big_r * 0.5), (big_w / 2.0, side * big_r * ROD_BOLT_OFFSET + big_r * 0.28, big_r * 0.55)) for side in (-1.0, 1.0)]
    small_end = cylinder_x(small_r * 1.55, -small_w / 2.0, small_w / 2.0, 0.0, length)
    pockets = [rod_pocket(design, side * small_w * 0.2, side * small_w * 0.8) for side in (-1.0, 1.0)]
    holes = [cylinder_x(pin_bore(design), -big_w, big_w), cylinder_x(wrist_bore(design), -small_w, small_w, 0.0, length)]
    holes += [rod_bolt_hole(design, side) for side in (-1.0, 1.0)]
    return solid(ctx, name, merged([beam]), unions=[big_end, small_end] + bolt_bosses, cuts=holes + pockets, parent=parent)
