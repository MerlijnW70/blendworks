import math

from mathutils import Matrix

from .block_cavities import bank_matrix, head_bolt_points
from .engine_head import THROAT_SHARE, axis_matrix, cam_bore, journal_radius
from .mesh_kit import box, boolean, merged, new_object, pipe, prism, revolve, shade, transformed
from .valve_layout import BUCKET_CROWN, RETAINER_FLANGE

SPRING_TURNS = 6.5
SPRING_WIRE_RATIO = 0.085
DEAD_TURNS = 0.75
CAM_REAR_ROOM = 0.01
VALVE_SEGMENTS = 40


def valve_profile(side):
    radius = side.diameter / 2.0
    stem = side.stem / 2.0
    margin = 0.05 * side.diameter
    throat = THROAT_SHARE * radius - 0.0004
    neck = margin + (radius - throat)
    groove = side.retainer() + 0.002
    return [(0.0, 0.0), (radius, 0.0), (radius, margin), (throat, neck), (stem * 1.6, 0.45 * side.diameter), (stem, 0.6 * side.diameter),
            (stem, groove - 0.0015), (stem * 0.82, groove - 0.001), (stem * 0.82, groove), (stem, groove + 0.0005), (stem, side.length - 0.0003),
            (stem * 0.85, side.length), (0.0, side.length)]


def build_valve(ctx, name, side, parent):
    return new_object(ctx, name, revolve(valve_profile(side), VALVE_SEGMENTS), parent)


def build_bucket(ctx, name, side, parent):
    radius = side.bucket / 2.0
    top = side.length + BUCKET_CROWN
    low = top - side.bucket_height
    wall = 0.0012
    profile = [(0.0, top), (radius - 0.0005, top), (radius, top - 0.0005), (radius, low), (radius - wall, low), (radius - wall, side.length + 0.0006),
               (side.stem, side.length + 0.0006), (side.stem, side.length), (0.0, side.length)]
    return new_object(ctx, name, revolve(profile, 48), parent)


def retainer_profile(side):
    stem = side.stem / 2.0
    spring = spring_radius(side)
    top = side.retainer()
    return [(stem * 1.0005 + 0.00005, top - 0.006), (stem * 1.9, top - 0.006), (spring - SPRING_WIRE_RATIO * side.bucket / 2.0 - 0.0005, top - RETAINER_FLANGE),
            (spring + 0.0012, top - RETAINER_FLANGE), (spring + 0.0012, top), (stem * 1.0005 + 0.00005, top)]


def build_retainer(ctx, name, side, parent):
    profile = retainer_profile(side)
    bm = revolve([(0.0, profile[0][1])] + profile[1:-1] + [(0.0, profile[-1][1])], 32)
    obj = new_object(ctx, name, bm, parent)
    hole = revolve([(0.0, side.retainer() - 0.007), (side.stem / 2.0 + 0.00005, side.retainer() - 0.007), (side.stem / 2.0 + 0.00005, side.retainer() + 0.001),
                    (0.0, side.retainer() + 0.001)], 32)
    boolean(ctx, obj, [hole], "DIFFERENCE")
    return obj


def spring_radius(side):
    return 0.36 * side.bucket


def spring_points(side, height, steps_per_turn=24):
    radius = spring_radius(side)
    wire = SPRING_WIRE_RATIO * side.bucket / 2.0
    points = []
    total = int(SPRING_TURNS * steps_per_turn)
    for step in range(total + 1):
        turn = step / steps_per_turn
        angle = 2.0 * math.pi * turn
        active = min(max((turn - DEAD_TURNS) / (SPRING_TURNS - 2.0 * DEAD_TURNS), 0.0), 1.0)
        points.append((radius * math.cos(angle), radius * math.sin(angle), wire + (height - 2.0 * wire) * active))
    return points, wire


def build_spring(ctx, name, side, parent):
    points, wire = spring_points(side, side.spring_height)
    return new_object(ctx, name, pipe(points, wire, 10), parent)


def valve_matrix(design, bank, side, x, lift):
    return bank_matrix(design.bank_angles()[bank]) @ axis_matrix(design, side, x) @ Matrix.Translation((0.0, 0.0, -lift))


def spring_matrix(design, bank, side, x, lift):
    scale = (side.spring_height - lift) / side.spring_height
    return bank_matrix(design.bank_angles()[bank]) @ axis_matrix(design, side, x) @ Matrix.Translation((0.0, 0.0, side.spring_seat())) @ \
        Matrix.Diagonal((1.0, 1.0, scale, 1.0))


def lobe_section(side, peak_angle, x0, x1):
    outline = side.lobe.contour(120)
    c, s = math.cos(peak_angle), math.sin(peak_angle)
    points = [(px * s + py * c, px * c - py * s) for px, py in outline]
    swap = Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    return transformed(prism(points, x0, x1), swap)


def tappet_angle(design, side):
    du, dw = side.axis(design)
    return math.atan2(-du, -dw)


def camshaft_pieces(design, bank, side, length, front):
    journal = journal_radius(side)
    core = journal * 0.75
    rear = length[1] - CAM_REAR_ROOM
    pieces = [revolve([(0.0, front), (core, front), (core, rear), (0.0, rear)], 32)]
    for x, _ in head_bolt_points(design, bank)[::2]:
        pieces.append(revolve([(0.0, x - design.bore * 0.09), (journal, x - design.bore * 0.09), (journal, x + design.bore * 0.09), (0.0, x + design.bore * 0.09)], 48))
    pieces = [transformed(piece, Matrix.Rotation(math.radians(90.0), 4, "Y")) for piece in pieces]
    width = side.bucket * 0.55
    for cylinder in design.bank_cylinders(bank):
        peak = tappet_angle(design, side) + math.radians((cylinder.fires_at + side.centre) / 2.0)
        for offset in side.offsets_x:
            x = cylinder.x + offset
            pieces.append(lobe_section(side, peak, x - width / 2.0, x + width / 2.0))
    return pieces


def cam_matrix(design, bank, side, crank_angle):
    u, w = side.cam_axis(design)
    return bank_matrix(design.bank_angles()[bank]) @ Matrix.Translation((0.0, u, w)) @ Matrix.Rotation(math.radians(crank_angle / 2.0), 4, "X")


def build_camshaft(ctx, name, design, bank, side, length, front, parent):
    pieces = camshaft_pieces(design, bank, side, length, front)
    obj = new_object(ctx, name, merged(pieces[:1]), parent)
    boolean(ctx, obj, pieces[1:], "UNION")
    shade(obj.data, 35.0)
    return obj


def build_cam_cap(ctx, name, design, side, x, parent):
    u, w = side.cam_axis(design)
    journal = cam_bore(side)
    half = design.bore * 0.09
    reach = journal + 0.009
    body = box((x - half, u - reach, w), (x + half, u + reach, w + journal + 0.007))
    obj = new_object(ctx, name, body, parent)
    hole = transformed(revolve([(0.0, x - half - 0.01), (journal, x - half - 0.01), (journal, x + half + 0.01), (0.0, x + half + 0.01)], 48),
                       Matrix.Translation((0.0, u, w)) @ Matrix.Rotation(math.radians(90.0), 4, "Y"))
    boolean(ctx, obj, [hole], "DIFFERENCE")
    return obj
