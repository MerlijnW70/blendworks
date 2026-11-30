import math
from dataclasses import dataclass

import bmesh
import numpy
from mathutils import Matrix, Vector

MOUNT_PROPERTY = "mount_points"
MASS_PROPERTY = "mass"
REST_PROPERTY = "rest_on"
LETTER_SHARE = 0.55
PLAQUE_HEIGHT_SHARE = 0.75
TRIM_HEIGHT_SHARE = 0.68
STAND_RULES = {
    "margin_share": {"value": 0.07, "basis": "plate overhang around the footprint, share of the longer footprint side"},
    "least_margin": {"value": 0.035, "basis": "smallest plate overhang, metres"},
    "base_height": {"value": 0.04, "basis": "base height of an empty plinth, metres"},
    "height_per_kg": {"value": 0.0001, "basis": "added base height per kilogram so heavier pieces sit on deeper plinths, metres"},
    "highest_base": {"value": 0.12, "basis": "tallest base, metres"},
    "plate": {"value": 0.006, "basis": "top plate thickness, metres"},
    "plate_per_kg": {"value": 0.00001, "basis": "added plate thickness per kilogram, metres"},
    "post_per_kg": {"value": 0.00004, "basis": "added bracket thickness per kilogram, metres"},
    "post": {"value": 0.01, "basis": "bracket plate thickness of a light piece, metres"},
    "clearance": {"value": 0.035, "basis": "gap between the plate and the underside of the part the piece rests over (its rest_on part, else its lowest point), metres"},
    "relief": {"value": 0.012, "basis": "clearance around parts that hang below the plate, cut as a relief pocket into the plinth, metres"},
    "foot_share": {"value": 0.45, "basis": "reach of the bracket's filleted foot as a share of its height"},
    "neck": {"value": 0.022, "basis": "width of the bracket neck under the saddle, metres"},
    "saddle": {"value": 0.035, "basis": "height of the padded saddle at the mount, metres"},
    "pad": {"value": 0.004, "basis": "thickness of the rubber saddle pad, metres"},
    "trim": {"value": 0.005, "basis": "height of the inset metal trim band, metres"},
    "mixed_density": {"value": 4200.0, "basis": "mean density of an assembly of aluminium and steel parts without a stated mass, kg per cubic metre"},
    "legible_letter": {"value": 0.025, "basis": "plaque letter height as a share of the object's size: 2.5% of the frame height when the object fills 62% of a 16:9 frame, read at an angle"},
    "step": {"value": 0.008, "basis": "height of the stepped plinth foot, metres"},
}


def rule(name):
    return STAND_RULES[name]["value"]


@dataclass
class Footprint:
    low: Vector
    high: Vector
    mass: float
    mounts: list
    frame: Matrix
    rest: float
    parts: list


def descendants(obj):
    found = [obj]
    for child in obj.children:
        found += descendants(child)
    return found


def mesh_volume(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    volume = abs(bm.calc_volume(signed=True))
    bm.free()
    scale = obj.matrix_world.to_scale()
    return volume * scale.x * scale.y * scale.z


def footprint(target):
    frame = Matrix.Rotation(target.matrix_world.to_euler("XYZ").z, 4, "Z")
    frame.translation = target.matrix_world.translation
    inverse = frame.inverted()
    points = []
    meshes = [obj for obj in descendants(target) if obj.type == "MESH"]
    for obj in meshes:
        matrix = inverse @ obj.matrix_world
        points += [matrix @ Vector(corner) for corner in obj.bound_box]
    if not points:
        raise ValueError(f"{target.name} has no mesh to stand")
    array = numpy.array([tuple(point) for point in points])
    mass = float(target.get(MASS_PROPERTY, 0.0)) or sum(mesh_volume(obj) for obj in meshes) * rule("mixed_density")
    stored = target.get(MOUNT_PROPERTY)
    mounts = [(inverse @ target.matrix_world @ Vector(entry[:3]), (frame.inverted().to_3x3() @ target.matrix_world.to_3x3() @ Vector(entry[3:])).normalized())
              for entry in (stored or [])]
    boxes = []
    for obj in meshes:
        matrix = inverse @ obj.matrix_world
        corners = numpy.array([tuple(matrix @ Vector(corner)) for corner in obj.bound_box])
        boxes.append((obj.name, Vector(corners.min(axis=0)), Vector(corners.max(axis=0))))
    rest_name = target.get(REST_PROPERTY)
    rest = min((low.z for name, low, high in boxes if name == rest_name), default=float(array.min(axis=0)[2]))
    return Footprint(Vector(array.min(axis=0)), Vector(array.max(axis=0)), mass, mounts, frame, rest, boxes)


def hanging(found, plate_top):
    return [(low, high) for name, low, high in found.parts if low.z < plate_top]


def default_mounts(found):
    low, high = found.low, found.high
    mounts = []
    for share in (0.25, 0.75):
        x = low.x + share * (high.x - low.x)
        for side in (-1.0, 1.0):
            y = high.y if side > 0 else low.y
            mounts.append((Vector((x, y, low.z)), Vector((0.0, side, 0.0))))
    return mounts


def sizes(found):
    span = max(found.high.x - found.low.x, found.high.y - found.low.y)
    margin = max(rule("least_margin"), rule("margin_share") * span)
    size = max(span, found.high.z - found.low.z)
    letter = rule("legible_letter") * size
    carry = letter / (LETTER_SHARE * PLAQUE_HEIGHT_SHARE * TRIM_HEIGHT_SHARE)
    base = max(min(rule("highest_base"), rule("base_height") + rule("height_per_kg") * found.mass), carry)
    plate = rule("plate") + rule("plate_per_kg") * found.mass
    post = rule("post") + rule("post_per_kg") * found.mass
    return {"margin": margin, "base": base, "plate": plate, "post": post, "letter": letter}


def plinth_extent(found, size):
    return (found.low.x - size["margin"], found.low.y - size["margin"]), (found.high.x + size["margin"], found.high.y + size["margin"])


def bracket_outline(height, foot, neck, pad, saddle, steps=12):
    top = height - saddle / 2.0
    outline = [(pad, 0.0), (foot, 0.0)]
    for step in range(1, steps + 1):
        angle = 0.5 * math.pi * step / steps
        outline.append((neck + (foot - neck) * (1.0 - math.sin(angle)), top * (1.0 - math.cos(angle))))
    outline += [(neck, height + saddle / 2.0), (pad, height + saddle / 2.0)]
    return outline


def outward_of(normal):
    outward = Vector((normal.x, normal.y, 0.0))
    return outward.normalized() if outward.length > 1e-6 else Vector((0.0, -1.0, 0.0))
