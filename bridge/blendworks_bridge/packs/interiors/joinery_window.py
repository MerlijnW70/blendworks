"""Window joinery in an opening: frame, mullions, sashes that may stand ajar, glazing bars, double glazing with spacers,
inner and outer sills, the sealant bead and the paint drips of an aged window."""

import math
import random

from . import building_standards, interior_age
from .joinery_frame import Parts

ROLES = ("paint", "glass", "spacer", "inner_sill", "outer_sill", "caulk", "metal")
SASH_FACE = 0.056
SASH_OVERLAP = 0.012
BAR_WIDTH = 0.024
BEAD_WIDTH = 0.014
BEAD_HEIGHT = 0.01
PUTTY = 0.008
HINGE_RADIUS = 0.006
DRIP = 0.008
BEAD = 0.008
SPACER = 0.01
BOARD_THICKNESS = 0.025
BOARD_PROJECTION = 0.03
BOARD_HORNS = 0.04
OUTER_SILL_DROP = 0.02
OUTER_SILL_THICKNESS = 0.04
OUTER_OVERHANG = 0.04
CAULK = 0.006
CAULK_STEP = 0.1
HANDLE_HEIGHT_SHARE = 0.5


def frame_depths(frame, section, setback):
    outside = -frame.thickness / 2.0
    room = frame.thickness / 2.0
    start = outside + min(setback, max(frame.thickness - section, 0.0) / 2.0) if frame.opening["exterior"] else -section / 2.0
    return outside, start, start + section, room


def sash_cells(width, height, face, sashes):
    inner = (-width / 2.0 + face, face, width / 2.0 - face, height - face)
    span = (inner[2] - inner[0] - face * (sashes - 1)) / sashes
    cells = []
    for index in range(sashes):
        left = inner[0] + index * (span + face)
        cells.append((left, inner[1], left + span, inner[3]))
    return inner, cells


def hinged(cell, angle, depth, hinge_left=True):
    """Map points of a sash so it turns about its hinge edge, into the room, by angle degrees."""
    pivot = cell[0] if hinge_left else cell[2]
    turn = math.radians(angle) * (1.0 if hinge_left else -1.0)

    def transform(point):
        a, u, d = point
        x, z = a - pivot, d - depth
        return (pivot + x * math.cos(turn) - z * math.sin(turn), u, depth + x * math.sin(turn) + z * math.cos(turn))

    return transform


def sash(frame, cell, depths, bars, glazing, transform, age, seed, builder):
    parts = Parts(frame, ROLES, transform, builder)
    outer = (cell[0] - SASH_OVERLAP, cell[1] - SASH_OVERLAP, cell[2] + SASH_OVERLAP, cell[3] + SASH_OVERLAP)
    inner = (outer[0] + SASH_FACE, outer[1] + SASH_FACE, outer[2] - SASH_FACE, outer[3] - SASH_FACE)
    parts.frame_ring(outer, inner, depths, "paint")
    centre = (depths[0] + depths[1]) / 2.0
    pane, cavity = glazing
    glass = (inner[0] - BEAD, inner[1] - BEAD, inner[2] + BEAD, inner[3] + BEAD)
    for side in (-1.0, 1.0):
        parts.pane(glass, centre + side * (cavity + pane) / 2.0, "glass")
    edge = (glass[0] + SPACER, glass[1] + SPACER, glass[2] - SPACER, glass[3] - SPACER)
    parts.frame_ring(glass, edge, (centre - cavity / 2.0, centre + cavity / 2.0), "spacer")
    beads(parts, inner, depths)
    rows, columns = bars
    for index in range(1, rows + 1):
        u = inner[1] + (inner[3] - inner[1]) * index / (rows + 1)
        parts.box((inner[0], u - BAR_WIDTH / 2.0, depths[0]), (inner[2], u + BAR_WIDTH / 2.0, depths[1]), "paint")
    for index in range(1, columns + 1):
        a = inner[0] + (inner[2] - inner[0]) * index / (columns + 1)
        parts.box((a - BAR_WIDTH / 2.0, inner[1], depths[0]), (a + BAR_WIDTH / 2.0, inner[3], depths[1]), "paint")
    drips(parts, outer, depths[1], age, seed)
    return parts, outer


def beads(parts, opening, depths):
    """The moulded glazing bead on the room side and the putty fillet outside, where the sash meets the glass: a stepped
    profile that catches the light along every pane."""
    a0, u0, a1, u1 = opening
    for depth, height, width in ((depths[1], BEAD_HEIGHT, BEAD_WIDTH), (depths[0], -PUTTY, PUTTY)):
        inner = (a0 + width, u0 + width, a1 - width, u1 - width)
        parts.frame_ring(opening, inner, sorted((depth, depth + height)), "paint")
        step = (inner[0] - width * 0.5, inner[1] - width * 0.5, inner[2] + width * 0.5, inner[3] + width * 0.5)
        if height > 0:
            parts.frame_ring(step, inner, sorted((depth + height, depth + height * 1.6)), "paint")


def sash_hinges(parts, cell, depth, hinge_left):
    a = cell[0] - SASH_OVERLAP if hinge_left else cell[2] + SASH_OVERLAP
    for u in (cell[1] + 0.08, cell[3] - 0.12):
        parts.cylinder((a, u, depth), 1, HINGE_RADIUS, 0.04, "metal")


def keeper(parts, left, right, inner, frame_in):
    """The keeper on the mullion that the handle's cam locks into, at handle height."""
    u = inner[1] + (inner[3] - inner[1]) * HANDLE_HEIGHT_SHARE
    parts.box((left + 0.008, u - 0.035, frame_in), (right - 0.008, u + 0.035, frame_in + 0.006), "metal")


def handle(parts, cell, depth, hinge_left):
    a = cell[2] - SASH_FACE / 2.0 if hinge_left else cell[0] + SASH_FACE / 2.0
    u = cell[1] + (cell[3] - cell[1]) * HANDLE_HEIGHT_SHARE
    parts.box((a - 0.016, u - 0.04, depth), (a + 0.016, u + 0.04, depth + 0.012), "metal")
    parts.box((a - 0.009, u - 0.13, depth + 0.012), (a + 0.009, u, depth + 0.03), "metal")
    return (a, u - 0.06, depth + 0.02)


def drips(parts, outer, depth, age, seed):
    """Runs of paint below the top rail where a brush was overloaded: more and longer on joinery painted over often."""
    generator = random.Random(seed)
    count = int(round(interior_age.amount("drips", age) * 4 * (0.5 + generator.random())))
    for _ in range(count):
        a = generator.uniform(outer[0] + 0.02, outer[2] - 0.02)
        top = outer[3] - SASH_FACE - generator.uniform(0.0, 0.01)
        run = generator.uniform(0.006, 0.02)
        parts.box((a - 0.0012, top - run, depth), (a + 0.0012, top, depth + 0.0008), "paint")


def sills(parts, frame, width, depths, exterior):
    outside, frame_out, frame_in, room = depths
    parts.box((-width / 2.0 - BOARD_HORNS, -BOARD_THICKNESS, frame_in - 0.02), (width / 2.0 + BOARD_HORNS, 0.0, room + BOARD_PROJECTION), "inner_sill")
    if not exterior:
        return
    a0, a1 = -width / 2.0 - 0.03, width / 2.0 + 0.03
    d0, d1 = outside - OUTER_OVERHANG, frame_out + 0.01
    top_out, top_in = -OUTER_SILL_DROP, 0.0
    bottom = -OUTER_SILL_THICKNESS - OUTER_SILL_DROP
    corners = [(a0, bottom, d0), (a1, bottom, d0), (a1, top_out, d0), (a0, top_out, d0),
               (a0, bottom, d1), (a1, bottom, d1), (a1, top_in, d1), (a0, top_in, d1)]
    parts.solid(corners, "outer_sill")
    parts.box((a0, bottom - DRIP, d0), (a1, bottom, d0 + DRIP), "outer_sill")


def caulk(parts, width, height, depth, age, seed):
    """The sealant bead between frame and reveal on the room side, its width wandering as a hand gun lays it."""
    generator = random.Random(seed + 11)
    wander = 0.25 + 0.5 * interior_age.amount("drips", age)
    runs = [((-width / 2.0, 0.0), (-width / 2.0, height)), ((-width / 2.0, height), (width / 2.0, height)), ((width / 2.0, height), (width / 2.0, 0.0))]
    for (a0, u0), (a1, u1) in runs:
        steps = max(1, int(math.dist((a0, u0), (a1, u1)) / CAULK_STEP))
        for index in range(steps):
            size = CAULK * (1.0 + wander * (generator.random() - 0.5))
            s0, s1 = index / steps, (index + 1) / steps
            pa = (a0 + (a1 - a0) * s0, u0 + (u1 - u0) * s0)
            pb = (a0 + (a1 - a0) * s1, u0 + (u1 - u0) * s1)
            low = (min(pa[0], pb[0]) - size / 2.0, min(pa[1], pb[1]) - size / 2.0, depth)
            high = (max(pa[0], pb[0]) + size / 2.0, max(pa[1], pb[1]) + size / 2.0, depth + size * 0.6)
            parts.box(low, high, "caulk")


def build(frame, args, age):
    width, height = frame.width, frame.height
    section = args["frame_section"]
    depths = frame_depths(frame, section, args["setback"])
    outside, frame_out, frame_in, room = depths
    parts = Parts(frame, ROLES)
    inner, cells = sash_cells(width, height, section, args["sashes"])
    parts.frame_ring((-width / 2.0, 0.0, width / 2.0, height), inner, (frame_out, frame_in), "paint")
    for index in range(1, args["sashes"]):
        left = cells[index - 1][2]
        parts.box((left, inner[1], frame_out), (cells[index][0], inner[3], frame_in), "paint")
        keeper(parts, left, cells[index][0], inner, frame_in)
    sash_depths = (frame_out + section * 0.3, frame_in + SASH_OVERLAP)
    glazing = (args["pane"], args["cavity"])
    touches = []
    for index, cell in enumerate(cells):
        hinge_left = index % 2 == 0
        angle = args["open"] if index == args["open_sash"] else 0.0
        transform = hinged(cell, angle, sash_depths[1], hinge_left)
        piece, _ = sash(frame, cell, sash_depths, (args["bars"][0], args["bars"][1]), glazing, transform, age, args["seed"] + index, parts.builder)
        touches.append(frame.world(transform(handle(piece, cell, sash_depths[1], hinge_left))))
        sash_hinges(Parts(frame, ROLES, None, parts.builder), cell, sash_depths[1], hinge_left)
    sills(parts, frame, width, depths, frame.opening["exterior"])
    caulk(parts, width, height, frame_in, age, args["seed"])
    return parts, touches, {"frame": [round(frame_out, 4), round(frame_in, 4)], "sashes": len(cells), "panes": 2 * len(cells)}


def defaults():
    return {"section": building_standards.value("frame_section"), "pane": building_standards.value("glass_pane"),
            "cavity": building_standards.value("glass_cavity")}
