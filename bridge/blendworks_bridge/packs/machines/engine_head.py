import math

from mathutils import Matrix

from .block_cavities import YZ_TO_X, bank_matrix, head_bolt_points, liner_radius
from .crank_layout import block_length
from .engine_block import deck_half_width
from .mesh_kit import boolean, clip, new_object, pipe, prism, revolve, shade, smooth_path, transformed
from .valve_layout import plug_point, plug_radius

WALL = 0.006
RAIL = 0.014
CAM_CLEARANCE = 0.0015
CAM_RUNNING = 0.0001
SEAT_CLEARANCE = 0.0003
THROAT_SHARE = 0.85
HEAD_SKIRT_SHARE = 0.12
PORT_RISE = 1.3
PORT_SHARE = 0.94


def journal_radius(side):
    return side.lobe.base_radius * 0.7


def cam_bore(side):
    return journal_radius(side) / math.cos(math.pi / 48) + CAM_RUNNING / 2.0


def head_top(design, sides):
    return min(side.cam_axis(design)[1] for side in sides.values())


def side_half_width(design, side):
    u, w = side.cam_axis(design)
    return abs(u) + side.lobe.base_radius + side.lobe.lift + WALL + RAIL


def head_outline(design, sides):
    floor = design.deck_height + design.gasket
    top = head_top(design, sides)
    bottom = deck_half_width(design)
    plus = next(side for side in sides.values() if side.sign > 0)
    minus = next(side for side in sides.values() if side.sign < 0)
    middle = floor + HEAD_SKIRT_SHARE * (top - floor)
    return [(-bottom, floor), (bottom, floor), (side_half_width(design, plus), middle), (side_half_width(design, plus), top),
            (-side_half_width(design, minus), top), (-side_half_width(design, minus), middle)]


def axis_matrix(design, side, x):
    du, dw = side.axis(design)
    u, w = side.along(design, 0.0)
    rotation = Matrix.Rotation(math.atan2(-du, dw), 4, "X")
    return Matrix.Translation((x, u, w)) @ rotation


def along_axis(profile, design, side, x, segments=32):
    return transformed(revolve(profile, segments), axis_matrix(design, side, x))


def chamber(design, cylinder):
    radius = design.bore / 2.0
    floor = design.deck_height + design.gasket
    bm = revolve([(0.0, floor - 0.001), (radius, floor - 0.001), (radius, floor + design.roof_height + 0.002), (0.0, floor + design.roof_height + 0.002)], 64)
    angle = math.radians(design.valve_angle)
    for sign in (-1.0, 1.0):
        clip(bm, (0.0, 0.0, floor + design.roof_height), (0.0, sign * math.sin(angle), math.cos(angle)))
    return transformed(bm, Matrix.Translation((cylinder.x, 0.0, 0.0)))


def seat_cutter(design, side, x):
    outer = side.diameter / 2.0 + SEAT_CLEARANCE
    throat = THROAT_SHARE * side.diameter / 2.0
    margin = 0.06 * side.diameter
    profile = [(0.0, -0.002), (outer, -0.002), (outer, margin), (throat, margin + outer - throat), (throat, 0.7 * side.diameter), (0.0, 0.7 * side.diameter)]
    return along_axis(profile, design, side, x)


def port_exit(design, side, exit_x):
    bend = side.along(design, PORT_RISE * side.diameter)
    return exit_x, side.sign * side_half_width(design, side), bend[1] - 0.15 * side.diameter


def port_radius(side):
    return PORT_SHARE * THROAT_SHARE * side.diameter / 2.0


def port_cutter(design, side, x, exit_x):
    _, face, exit_w = port_exit(design, side, exit_x)
    points = [(x, *side.along(design, 0.25 * side.diameter)), (x, *side.along(design, PORT_RISE * side.diameter)), (exit_x, face + side.sign * 0.01, exit_w)]
    return pipe(smooth_path(points, 8), port_radius(side), 20)


def stem_cutter(design, side, x):
    radius = side.stem / 2.0 + 0.0001
    return along_axis([(0.0, 0.0), (radius, 0.0), (radius, side.spring_seat() + 0.001), (0.0, side.spring_seat() + 0.001)], design, side, x, 16)


def bucket_cutter(design, side, x):
    radius = side.bucket / 2.0 + 0.00005
    top = side.cam_distance(design) + side.lobe.base_radius
    return along_axis([(0.0, side.spring_seat()), (radius, side.spring_seat()), (radius, top), (0.0, top)], design, side, x, 48)


def cam_cutters(design, side, length):
    u, w = side.cam_axis(design)
    radius = cam_bore(side)
    saddle = transformed(revolve([(0.0, length[0] - 0.01), (radius, length[0] - 0.01), (radius, length[1] + 0.01), (0.0, length[1] + 0.01)], 48),
                         Matrix.Translation((0.0, u, w)) @ Matrix.Rotation(math.radians(90.0), 4, "Y"))
    return [saddle]


def lobe_pocket(design, side, x, width):
    u, w = side.cam_axis(design)
    radius = side.lobe.base_radius + side.lobe.lift + CAM_CLEARANCE
    return transformed(revolve([(0.0, x - width), (radius, x - width), (radius, x + width), (0.0, x + width)], 48),
                       Matrix.Translation((0.0, u, w)) @ Matrix.Rotation(math.radians(90.0), 4, "Y"))


def plug_cutter(design, cylinder, top):
    x, u = plug_point(design)
    floor = design.deck_height + design.gasket
    radius = plug_radius(design)
    well = floor + design.roof_height + design.bore * 0.22
    bm = revolve([(0.0, floor), (radius, floor), (radius, well), (radius * 1.7, well), (radius * 1.7, top + 0.01), (0.0, top + 0.01)], 32)
    return transformed(bm, Matrix.Translation((cylinder.x + x, u, 0.0)))


def bolt_cutters(design, bank, floor_w, top):
    parts = []
    radius = design.head_bolt / 2.0 + 0.0004
    counter = design.head_bolt * 1.15
    for x, u in head_bolt_points(design, bank):
        bm = revolve([(0.0, design.deck_height - 0.001), (radius, design.deck_height - 0.001), (radius, floor_w), (counter, floor_w), (counter, top + 0.01), (0.0, top + 0.01)], 24)
        parts.append(transformed(bm, Matrix.Translation((x, u, 0.0))))
    return parts


def bolt_floor(design, sides):
    floor = design.deck_height + design.gasket
    return floor + 0.5 * (head_top(design, sides) - floor)


def build_head(ctx, name, design, bank, sides, parent):
    length = block_length(design)
    top = head_top(design, sides)
    body = transformed(prism(head_outline(design, sides), length[0], length[1]), YZ_TO_X)
    obj = new_object(ctx, name, body, parent)
    cuts = []
    for cylinder in design.bank_cylinders(bank):
        cuts.append(chamber(design, cylinder))
        cuts.append(plug_cutter(design, cylinder, top))
        for side in sides.values():
            for offset in side.offsets_x:
                x = cylinder.x + offset
                cuts += [seat_cutter(design, side, x), stem_cutter(design, side, x), bucket_cutter(design, side, x),
                         port_cutter(design, side, x, cylinder.x), lobe_pocket(design, side, x, side.bucket * 0.35)]
    for side in sides.values():
        cuts += cam_cutters(design, side, length)
    cuts += bolt_cutters(design, bank, bolt_floor(design, sides), top)
    boolean(ctx, obj, cuts, "DIFFERENCE")
    shade(obj.data, 35.0)
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.matrix_basis = bank_matrix(design.bank_angles()[bank])
    return obj

