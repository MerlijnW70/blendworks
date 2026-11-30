import math


def relative_angle(cylinder, crank_angle):
    return math.radians(cylinder.pin_angle - crank_angle - cylinder.bank_angle)


def piston_distance(radius, rod, angle):
    return radius * math.cos(angle) + math.sqrt(rod ** 2 - (radius * math.sin(angle)) ** 2)


def piston_travel(design, cylinder, crank_angle):
    return piston_distance(design.crank_radius, design.rod_length, relative_angle(cylinder, crank_angle))
