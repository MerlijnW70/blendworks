"""Screw threads of neck finishes and closures: right-hand helical ridges sunk in the wall with rounded ends."""

import math

from mathutils import Vector

from .prop_shapes import fillet, skinned

THREAD_DEPTH = 0.00137
EMBED = 0.0006
CLEARANCE = 0.0003
END_ROUND = 0.0005


def finish_sizes(nominal, threads_per_inch):
    """GPI/SPI 400-series sizes: thread diameter T, root diameter E, pitch and finish height H, in metres."""
    t_diameter = nominal - 0.0005
    pitch = 0.0254 / threads_per_inch
    return {"T": t_diameter, "E": t_diameter - 2.0 * THREAD_DEPTH, "pitch": pitch, "H": 0.0106 if nominal < 0.055 else 0.0127}


def thread_profile(pitch, depth, crest):
    """An axial section of a thread: a trapezoid whose base sinks EMBED into the wall, crest rounded by crest."""
    base, top = 0.42 * pitch, 0.2 * pitch
    points = [(-EMBED, -base / 2.0), (depth, -top / 2.0), (depth, top / 2.0), (-EMBED, base / 2.0)]
    return fillet(points, [0.0, crest, crest, 0.0])


def helix_thread(radius, pitch, turns, z_start, depth, inward=False, crest=0.0004, steps_per_turn=96):
    """A thread ridge on a wall of the given radius, rising one pitch per turn counter-clockwise from z_start; both ends
    are rounded off like a moulded thread's, and its base stays sunk in the wall right to the tip."""
    profile = thread_profile(pitch, depth, crest)
    total = turns * math.tau
    count = max(8, int(math.ceil(turns * steps_per_turn)))
    sign = -1.0 if inward else 1.0
    rings = []
    for step in range(count + 1):
        angle = total * step / count
        radial = Vector((math.cos(angle), math.sin(angle), 0.0))
        centre = radial * radius + Vector((0.0, 0.0, z_start + pitch * angle / math.tau))
        rings.append([centre + radial * (sign * u) + Vector((0.0, 0.0, v)) for u, v in profile])
    start = sum(rings[0], Vector()) / len(rings[0]) - sum(rings[1], Vector()) / len(rings[1])
    end = sum(rings[-1], Vector()) / len(rings[-1]) - sum(rings[-2], Vector()) / len(rings[-2])
    return skinned(rings, END_ROUND, END_ROUND, start, end)
