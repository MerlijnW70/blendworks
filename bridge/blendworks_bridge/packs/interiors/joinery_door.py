"""Door joinery in an opening: lining with stops, architraves on the room faces, a panelled leaf on three hinges that
may stand open, and a lever handle with rose and escutcheon on both faces."""

import math

from . import building_standards
from .joinery_frame import Parts

ROLES = ("paint", "metal")
LINING = 0.03
STOP = 0.012
STOP_DEPTH = 0.04
GAP = 0.003
UNDERCUT = 0.01
ARCHITRAVE = 0.07
ARCHITRAVE_THICKNESS = 0.016
ARCHITRAVE_STEP = 0.028
STILE = 0.11
BEAD = 0.012
BACKSET = 0.055
HINGE_LENGTH = 0.1
HINGE_RADIUS = 0.007
HINGES_FROM_TOP = (0.18, None, 0.25)
ROSE = 0.025
LEVER = 0.13


def leaf_box(width, height, thickness, depth_face, swing):
    a0, a1 = -width / 2.0 + LINING + GAP, width / 2.0 - LINING - GAP
    u0, u1 = UNDERCUT, height - LINING - GAP
    d1 = depth_face
    d0 = d1 - swing * thickness
    return (a0, u0, min(d0, d1)), (a1, u1, max(d0, d1))


def turn_about(pivot, angle):
    a0, d0 = pivot
    turn = math.radians(angle)

    def transform(point):
        a, u, d = point
        x, z = a - a0, d - d0
        return (a0 + x * math.cos(turn) - z * math.sin(turn), u, d0 + x * math.sin(turn) + z * math.cos(turn))

    return transform


def lining(parts, width, height, thickness, stop_depth, swing):
    half = thickness / 2.0
    parts.box((-width / 2.0, 0.0, -half), (-width / 2.0 + LINING, height, half), "paint")
    parts.box((width / 2.0 - LINING, 0.0, -half), (width / 2.0, height, half), "paint")
    parts.box((-width / 2.0 + LINING, height - LINING, -half), (width / 2.0 - LINING, height, half), "paint")
    d0, d1 = sorted((stop_depth, stop_depth - swing * STOP_DEPTH))
    parts.box((-width / 2.0 + LINING, 0.0, d0), (-width / 2.0 + LINING + STOP, height - LINING, d1), "paint")
    parts.box((width / 2.0 - LINING - STOP, 0.0, d0), (width / 2.0 - LINING, height - LINING, d1), "paint")
    parts.box((-width / 2.0 + LINING, height - LINING - STOP, d0), (width / 2.0 - LINING, height - LINING, d1), "paint")


def architrave(parts, width, height, face, outward):
    w, h = width / 2.0, height
    for band, thick in ((ARCHITRAVE, ARCHITRAVE_THICKNESS), (ARCHITRAVE_STEP, ARCHITRAVE_THICKNESS + 0.006)):
        loop = [(-w - band, 0.0), (-w, 0.0), (-w, h), (w, h), (w, 0.0), (w + band, 0.0), (w + band, h + band), (-w - band, h + band)]
        parts.slab(loop, sorted((face, face + outward * thick)), "paint")


def panels(parts, low, high, rows):
    (a0, u0, d0), (a1, u1, d1) = low, high
    if rows <= 0:
        return
    top, bottom = u1 - STILE, u0 + STILE * 1.6
    span = (top - bottom - STILE * (rows - 1)) / rows
    for row in range(rows):
        p0 = bottom + row * (span + STILE)
        rect = (a0 + STILE, p0, a1 - STILE, p0 + span)
        for depth, sign in ((d0, -1.0), (d1, 1.0)):
            inner = (rect[0] + BEAD, rect[1] + BEAD, rect[2] - BEAD, rect[3] - BEAD)
            parts.frame_ring(rect, inner, sorted((depth, depth + sign * BEAD * 0.8)), "paint")


def hinges(parts, pivot, low, high):
    a, d = pivot
    u0, u1 = low[1], high[1]
    places = [u1 - HINGES_FROM_TOP[0] - HINGE_LENGTH, (u0 + u1) / 2.0 - HINGE_LENGTH / 2.0, u0 + HINGES_FROM_TOP[2]]
    for u in places:
        parts.cylinder((a, u, d), 1, HINGE_RADIUS, HINGE_LENGTH, "metal")
    return places


def lever(parts, lock_a, toward_hinge, height, face, outward):
    parts.cylinder((lock_a, height, face), 2, ROSE, outward * 0.008, "metal", 24)
    parts.cylinder((lock_a, height, face), 2, 0.008, outward * 0.06, "metal")
    start = lock_a if toward_hinge > 0 else lock_a - LEVER
    parts.cylinder((start, height, face + outward * 0.055), 0, 0.009, LEVER, "metal")
    parts.cylinder((lock_a, height - 0.085, face), 2, 0.018, outward * 0.006, "metal", 20)
    return (lock_a + toward_hinge * LEVER * 0.4, height, face + outward * 0.05)


def build(frame, args):
    width, height, thickness = frame.width, frame.height, frame.thickness
    swing = 1.0 if args["swing"] == "in" else -1.0
    hinge_left = args["hinge"] == "left"
    leaf_face = swing * (thickness / 2.0 - 0.005)
    low, high = leaf_box(width, height, args["leaf_thickness"], leaf_face, swing)
    pivot = (low[0] if hinge_left else high[0], leaf_face)
    angle = args["open"] * (1.0 if hinge_left else -1.0) * swing
    parts = Parts(frame, ROLES)
    lining(parts, width, height, thickness, leaf_face - swing * args["leaf_thickness"], swing)
    for outward in (1.0, -1.0):
        if outward > 0 or not frame.opening["exterior"]:
            architrave(parts, width, height, outward * thickness / 2.0, outward)
    leaf = Parts(frame, ROLES, turn_about(pivot, angle), parts.builder)
    leaf.box(low, high, "paint")
    panels(leaf, low, high, args["panels"])
    hinge_heights = hinges(leaf, pivot, low, high)
    lock_a = (high[0] - BACKSET) if hinge_left else (low[0] + BACKSET)
    toward = -1.0 if hinge_left else 1.0
    touches = []
    handle_height = args["handle_height"] - frame.opening["sill"]
    for face, outward in ((low[2], -1.0), (high[2], 1.0)):
        touch = lever(leaf, lock_a, toward, handle_height, face, outward)
        touches.append(frame.world(leaf.transform(touch)))
    edge = frame.world(leaf.transform((high[0] if hinge_left else low[0], handle_height, (low[2] + high[2]) / 2.0)))
    leaf_corner = frame.world(leaf.transform((lock_a, handle_height, high[2])))
    return parts, touches, {"leaf": [round(high[0] - low[0], 4), round(high[1] - low[1], 4), args["leaf_thickness"]],
                            "hinges": [round(value, 4) for value in hinge_heights], "open": args["open"],
                            "lock_edge": [round(value, 4) for value in edge], "handle": [round(value, 4) for value in leaf_corner]}


def defaults():
    return {"leaf_thickness": building_standards.value("door_leaf_thickness"), "handle_height": building_standards.value("door_handle_height")}
