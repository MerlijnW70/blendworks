"""Blades bent downwind by the gust over them: the deflection grows with the wind's dynamic pressure."""

import math

import numpy

BENDING = {
    "reference_speed": 10.0,
    "reference_angle": 30.0,
    "most": 50.0,
    "blade_height": 0.5,
    "sources": {
        "law": "de Langre 2008 Effects of wind on plants: stem deflection grows with the Cauchy number, the dynamic pressure 0.5 rho U^2",
        "reference_angle": "Py, de Langre and Moulia 2006: crop canopies bend about 30 degrees in 10 m/s gusts, the honami waves",
    },
}


def bend_angles(speeds):
    ratio = numpy.asarray(speeds, dtype=float) / BENDING["reference_speed"]
    return numpy.radians(numpy.minimum(BENDING["reference_angle"] * ratio * ratio, BENDING["most"]))


def lean_in_wind(rotations, points, gusts, rotation_about):
    heading = math.radians(gusts.direction)
    toward = numpy.array([math.sin(heading), math.cos(heading), 0.0])
    axis = numpy.cross(numpy.array([0.0, 0.0, 1.0]), toward)
    angles = bend_angles(gusts.speed_at(points, BENDING["blade_height"]))
    bent = rotations.copy()
    for row, angle in enumerate(angles.tolist()):
        bent[row] = rotation_about(axis, angle) @ rotations[row]
    return bent, angles
