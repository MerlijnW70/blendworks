"""Hammer plans: a forged steel head sized to its mass, hung on an oval wooden handle through its eye and wedged."""

import math

from mathutils import Matrix, Vector

from .prop_build import Joint, Part, Plan
from .prop_joinery import along
from .prop_shapes import aligned, bar, board, fillet, lofted, placed, rounded_rect, superellipse, turned, volume
from .prop_standards import STEEL_DENSITY

HEAD_SEGMENTS = 48
HANDLE_SEGMENTS = 40
OVAL = 2.4
EYE = (0.013, 0.0058)
EYE_FLARE = 1.06
PROTRUDE = 0.002
WEDGE_PROUD = 0.0002
BUTT = 0.004
END = 0.0012
GRIP = (0.03, 0.4)
LYING = Matrix.Rotation(math.radians(90.0), 4, "X")

ROOT_FLARE = 1.05
PRONG = (0.0006, 0.0095)
BLOCKS = {"claw": (0.038, 0.025, 0.038), "ball_peen": (0.034, 0.024, 0.036), "club": (0.04, 0.036, 0.042)}


def poll(length, neck, face, crown, edge):
    """A turned striking end along +z from the block: a neck swelling to a crowned, chamfered face."""
    points = [(0.0, 0.0), (neck * ROOT_FLARE, 0.0), (neck, length * 0.18), (neck, length * 0.42), (face, length * 0.85), (face, length - edge * 2.5),
              (face - edge * 2.5, length), (face * 0.5, length + crown * 0.75), (0.0, length + crown)]
    radii = [0.0, 0.002, 0.004, 0.012, 0.004, 0.0015, 0.0015, 0.0, 0.0]
    return turned(fillet(points, radii, closed=False), HEAD_SEGMENTS, step=0.004)


def ball(length, neck, radius):
    """A turned ball peen along +z: a neck running into a ball of the given radius that ends the head."""
    centre = length - radius
    widest = math.pi - math.asin(min(1.0, neck / radius))
    points = [(0.0, 0.0), (neck * ROOT_FLARE, 0.0), (neck, length * 0.2)]
    for step in range(13):
        angle = widest * (1.0 - step / 12.0)
        points.append((radius * math.sin(angle), centre + radius * math.cos(angle)))
    points[-1] = (0.0, length)
    radii = [0.0, 0.002, 0.004] + [0.006] + [0.0] * 12
    return turned(fillet(points, radii, closed=False), HEAD_SEGMENTS, step=0.004)


def claw(half_gap, width, height, reach, drop, edge):
    """Two curved, tapering prongs from the block's back face whose split opens into the V of a nail claw."""
    prongs = []
    for side in (-1.0, 1.0):
        y = side * (half_gap + width / 2.0)
        path = [Vector((0.0, y, height * 0.25)), Vector((-reach * 0.3, y, height * 0.2)), Vector((-reach * 0.62, y, -drop * 0.25)), Vector((-reach, y, -drop))]
        profile = rounded_rect(width, height, min(width, height) * 0.3)
        prongs.append(bar(path, profile, (0.0, 0.0, 1.0), end=edge, scale_end=0.32))
    return prongs


def head_pieces(style, edge):
    """The head of the design size, eye centre at the origin and striking face towards +x: the block, the pieces fused
    into it (each sunk past the block's rounded corners) and the volume they share with the block."""
    length, width, height = BLOCKS[style]
    necks = {"club": (width * 0.36, width * 0.36), "ball_peen": (0.0092, 0.0085), "claw": (0.0092, 0.0)}[style]
    widest = max(necks[0] * ROOT_FLARE, necks[1] * ROOT_FLARE, PRONG[0] + PRONG[1] if style == "claw" else 0.0)
    corner = max(2.5 * edge, width / 2.0 - widest - 0.0008)
    block = placed(board(rounded_rect(length, width, corner), height, edge), (0.0, 0.0, -height / 2.0))
    sink = corner + 0.001
    root = length / 2.0 - sink
    if style == "club":
        ends = [poll(0.03 + sink, necks[0], width * 0.42, 0.0006, edge), poll(0.03 + sink, necks[0], width * 0.42, 0.0006, edge)]
    elif style == "ball_peen":
        ends = [poll(0.04 + sink, necks[0], 0.0135, 0.0008, edge), ball(0.042 + sink, necks[1], 0.0125)]
    else:
        ends = [poll(0.045 + sink, necks[0], 0.0145, 0.0008, edge)]
    overlap = sum(math.pi * (neck * ROOT_FLARE) ** 2 * sink for neck in necks) + (2.0 * PRONG[1] * 0.02 * 0.92 * sink if style == "claw" else 0.0)
    pieces = [aligned(ends[0], (root, 0.0, 0.0), (root + 1.0, 0.0, 0.0))]
    if len(ends) > 1:
        pieces.append(aligned(ends[1], (-root, 0.0, 0.0), (-root - 1.0, 0.0, 0.0)))
    else:
        pieces += [prong.transform(Matrix.Translation((-root, 0.0, 0.0))) for prong in claw(PRONG[0], PRONG[1], 0.02, 0.07 + sink, 0.03, edge)]
    return block, pieces, (length, width, height), overlap


def head_scale(style, mass, edge):
    """The uniform scale of the design head that gives the stated mass of steel once the eye is cut."""
    block, fused, size, overlap = head_pieces(style, edge)
    eye = math.pi * EYE[0] * EYE[1] * size[2] * (1.0 + EYE_FLARE) / 2.0
    steel = volume(block) + sum(volume(piece) for piece in fused) - overlap - eye
    return (mass / STEEL_DENSITY / steel) ** (1.0 / 3.0)


def handle_sections(length, grip, eye_bottom, eye_top, scale):
    a, b = EYE[0] * scale, EYE[1] * scale
    stations = [
        (BUTT, grip * 0.6, grip * 0.44), (0.025, grip * 0.62, grip * 0.45), (0.11, grip * 0.56, grip * 0.4), (length * 0.45, grip * 0.5, grip * 0.36),
        (eye_bottom - 0.05, max(a, grip * 0.4), max(b, grip * 0.27)), (eye_bottom - 0.012, a * 1.02, b * 1.04), (eye_bottom, a, b),
        (eye_top - END, a * EYE_FLARE, b * EYE_FLARE),
    ]
    return [superellipse(u, v, OVAL, HANDLE_SEGMENTS, (0.0, 0.0, z)) for z, u, v in stations]


def wedge(top, a, scale, edge):
    """A steel wedge driven into the handle's end along the eye's long axis, standing a little proud of it."""
    depth, thickness = 0.016 * scale, 0.0022 * scale
    outline = fillet([(-a * 0.82, 0.0), (-a * 0.7, depth), (a * 0.7, depth), (a * 0.82, 0.0)], [edge * 2.0] * 4)
    upright = Matrix(((1.0, 0.0, 0.0, 0.0), (0.0, 0.0, 1.0, -thickness / 2.0), (0.0, -1.0, 0.0, top), (0.0, 0.0, 0.0, 1.0)))
    return board(outline, thickness, edge).transform(upright)


def hammer(variant):
    style, mass, length, grip = variant.style("style"), variant["head_mass"], variant["length"], variant["grip_width"]
    edge = 0.0006
    scale = head_scale(style, mass, edge)
    block, fused, size, _ = head_pieces(style, edge)
    head_height = size[2] * scale
    centre_z = length - head_height / 2.0 - PROTRUDE
    move = Matrix.Translation((0.0, 0.0, centre_z)) @ Matrix.Scale(scale, 4)
    block.transform(move)
    for piece in fused:
        piece.transform(move)
    eye_bottom, eye_top = centre_z - head_height / 2.0, length
    handle = lofted(handle_sections(length, grip, eye_bottom, eye_top, scale), start=BUTT, end=END, step=0.015)
    parts = [Part("head", block, "steel", union=fused),
             Part("handle", handle, "handle:handled", along((0.0, 0.0, 0.0), (0.0, 0.0, length), GRIP[0] / length, GRIP[1], 0.06)),
             Part("wedge", wedge(length + WEDGE_PROUD, EYE[0] * scale * EYE_FLARE * 0.92, scale, 0.0003), "steel")]
    joints = [Joint("hung through the eye", "head", "handle"), Joint("wedged", "handle", "wedge")]
    notes = {"head_scale": round(scale, 4), "head_mass_kg": round(mass, 4), "steel_density": STEEL_DENSITY}
    return Plan(parts, joints, {"x": (length * 0.98, length * 1.01)}, notes, frame=LYING @ Matrix.Rotation(math.radians(-90.0), 4, "Y"))
