import math

from mathutils import Matrix

from .crank_slider import piston_travel
from .valve_layout import valve_lift
from .valvetrain_parts import cam_matrix, spring_matrix, valve_matrix


def pin_point(design, cylinder, crank_angle):
    angle = math.radians(cylinder.pin_angle - crank_angle)
    return design.crank_radius * math.sin(angle), design.crank_radius * math.cos(angle)


def piston_point(design, cylinder, crank_angle):
    travel = piston_travel(design, cylinder, crank_angle)
    angle = math.radians(cylinder.bank_angle)
    return travel * math.sin(angle), travel * math.cos(angle)


def rod_angle(design, cylinder, crank_angle):
    pin_y, pin_z = pin_point(design, cylinder, crank_angle)
    top_y, top_z = piston_point(design, cylinder, crank_angle)
    return math.atan2(-(top_y - pin_y), top_z - pin_z)


def placed(location, angle):
    return Matrix.Translation(location) @ Matrix.Rotation(angle, 4, "X")


def piston_matrix(design, cylinder, crank_angle):
    y, z = piston_point(design, cylinder, crank_angle)
    return placed((cylinder.x, y, z), -math.radians(cylinder.bank_angle))


def rod_matrix(design, cylinder, crank_angle):
    y, z = pin_point(design, cylinder, crank_angle)
    return placed((cylinder.x, y, z), rod_angle(design, cylinder, crank_angle))


def crank_matrix(crank_angle):
    return Matrix.Rotation(math.radians(crank_angle), 4, "X")


def piston_mover(design, cylinder):
    return lambda angle: piston_matrix(design, cylinder, angle)


def rod_mover(design, cylinder):
    return lambda angle: rod_matrix(design, cylinder, angle)


def crank_mover(ratio=1.0, origin=(0.0, 0.0, 0.0)):
    return lambda angle: Matrix.Translation(origin) @ crank_matrix(angle * ratio)


def valve_mover(design, bank, side, cylinder, x):
    return lambda angle: valve_matrix(design, bank, side, x, valve_lift(side, cylinder, angle, design.valve_lash))


def spring_mover(design, bank, side, cylinder, x):
    return lambda angle: spring_matrix(design, bank, side, x, valve_lift(side, cylinder, angle, design.valve_lash))


def cam_mover(design, bank, side):
    return lambda angle: cam_matrix(design, bank, side, angle)


def pose_engine(movers, crank_angle):
    for obj, mover in movers:
        obj.matrix_basis = mover(crank_angle)
