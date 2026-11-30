"""Stool and shelf plans: legs through-tenoned and wedged into a round seat, and a carcass of boards on dowels or housings."""

import math

import numpy
from mathutils import Matrix, Vector

from .prop_build import Joint, Part, Plan
from .prop_joinery import ROUND_SEGMENTS, dowel, near_floor, near_plane, rod, smoothstep
from .prop_shapes import aligned, board, circle, fillet, rounded_rect, turned

STOOL_SEGMENTS = 64
WEDGE = 0.003
DOWEL = (0.008, 0.035)


def stool_leg_profile(length, radius, tenon, seat_bottom_at, edge, shape):
    """A leg along +z from its foot: a taper, a conical shoulder across the seat's underside, then a through tenon past the seat top."""
    foot = radius * (0.72 + 0.1 * shape)
    shoulder = seat_bottom_at
    cone = 0.012
    points = [(0.0, 0.0), (foot, 0.0), (radius * 0.92, shoulder * 0.55), (radius, shoulder * 0.86), (radius, shoulder - cone), (tenon, shoulder + cone),
              (tenon, length), (0.0, length)]
    radii = [0.0, edge, 0.08, 0.1, 0.02, 0.004, 0.0, 0.0]
    return fillet(points, radii, closed=False)


def stool(variant):
    height, diameter, thick = variant["seat_height"], variant["seat_diameter"], variant["seat_thickness"]
    legd, splay, edge = variant["leg_diameter"], math.radians(variant["splay"]), variant["edge_radius"]
    count = int(variant.style("legs"))
    bottom_z = height - thick
    parts, joints = [], []
    seat = board(circle(diameter / 2.0, STOOL_SEGMENTS), thick, edge)
    parts.append(Part("seat", seat.transform(Matrix.Translation((0.0, 0.0, bottom_z))), "seat:edges", lambda points: numpy.ones(len(points))))
    top_radius = diameter * variant.uniform(0.3, 0.34)
    foot_radius = top_radius + bottom_z * math.tan(splay)
    turn = variant.uniform(0.0, math.tau / count)
    tenon = legd * 0.3
    axes = []
    shape = variant.uniform(0.0, 1.0)
    for index in range(count):
        angle = turn + math.tau * index / count
        direction = Vector((math.cos(angle), math.sin(angle), 0.0))
        foot = direction * foot_radius
        under = direction * top_radius + Vector((0.0, 0.0, bottom_z))
        axis = (under - foot).normalized()
        shoulder = (under - foot).length
        length = shoulder + (thick + 0.01) / axis.z
        top = foot + axis * length
        name = f"leg_{index}"
        profile = stool_leg_profile(length, legd / 2.0, tenon, shoulder, edge, shape)
        parts.append(Part(name, aligned(turned(profile, ROUND_SEGMENTS), foot, top), "frame:scuff", near_floor(), trim_top=height))
        joints.append(Joint("wedged through tenon", "seat", name))
        wedge_top = foot + axis * (shoulder + thick / axis.z)
        wedge_data = board(rounded_rect(WEDGE, tenon * 1.7, WEDGE * 0.4), 0.02, 0.0)
        wedge_matrix = Matrix.Translation(wedge_top - axis * 0.018) @ Vector((0.0, 0.0, 1.0)).rotation_difference(axis).to_matrix().to_4x4() @ Matrix.Rotation(angle + math.pi / 2.0, 4, "Z")
        wedge = f"wedge_{index}"
        parts.append(Part(wedge, wedge_data.transform(wedge_matrix), "dowel", trim_top=height))
        joints.append(Joint("wedge", name, wedge))
        axes.append((foot, axis))
    rung_d = legd * 0.68
    low = height - 0.45 if height > 0.55 else 0.17
    step = rung_d * 1.4
    for index in range(count):
        z = low + step * (index % 2 if count % 2 == 0 else index)
        (foot_a, axis_a), (foot_b, axis_b) = axes[index], axes[(index + 1) % count]
        start = foot_a + axis_a * (z / axis_a.z)
        end = foot_b + axis_b * (z / axis_b.z)
        name = f"rung_{index}"
        parts.append(Part(name, rod(start, end, rung_d / 2.0), "frame:scuff", lambda points, z=z, r=rung_d / 2.0: 0.45 * smoothstep(z - 0.2 * r, z + 0.7 * r, points[:, 2])))
        joints.extend([Joint("round tenon", f"leg_{index}", name), Joint("round tenon", f"leg_{(index + 1) % count}", name)])
    reach = foot_radius + legd / 2.0
    across = 2.0 * reach if count == 4 else reach * (1.0 + math.cos(math.pi / count))
    span = max(diameter, across * 0.9)
    return Plan(parts, joints, {"z": (height * 0.995, height * 1.005), "x": (diameter * 0.98, span * 1.12), "y": (diameter * 0.98, span * 1.12)})


def panel(size_u, size_v, thickness, edge, axis, corner, radius=None, outline=None):
    """A board standing with its thickness along axis; the outline's u runs along the next axis and v along the one after."""
    shape = outline or rounded_rect(size_u, size_v, radius if radius is not None else edge * 2.5, (size_u / 2.0, size_v / 2.0))
    data = board(shape, thickness, edge)
    order = {"x": ((0, 1, 0), (0, 0, 1), (1, 0, 0)), "y": ((1, 0, 0), (0, 0, 1), (0, 1, 0)), "z": ((1, 0, 0), (0, 1, 0), (0, 0, 1))}[axis]
    columns = [Vector(order[0]), Vector(order[1]), Vector(order[2])]
    rotation = Matrix((columns[0], columns[1], columns[2])).transposed().to_4x4()
    return data.transform(Matrix.Translation(corner) @ rotation)


def side_outline(depth, height, feet, radius):
    if not feet:
        return rounded_rect(depth, height, radius, (depth / 2.0, height / 2.0))
    toe = min(0.06, depth * 0.22)
    arch = 0.05
    points = [(0.0, 0.0), (toe, 0.0), (toe + 0.02, arch), (depth - toe - 0.02, arch), (depth - toe, 0.0), (depth, 0.0), (depth, height), (0.0, height)]
    return fillet(points, [radius, radius, 0.03, 0.03, radius, radius, radius, radius])


def shelf(variant):
    height, width, depth = variant["height"], variant["width"], variant["depth"]
    thick, plinth_h, back_t, edge = variant["board_thickness"], variant["plinth_height"], variant["back_thickness"], variant["edge_radius"]
    housing = variant.style("joint") == "housing"
    plinth = variant.style("plinth") == "yes"
    back = variant.style("back") == "panel"
    parts, joints = [], []
    inner = width - 2.0 * thick
    groove = thick / 3.0 if housing else 0.0
    side_wear = near_floor(0.04)
    for name, x in (("side_left", -width / 2.0), ("side_right", width / 2.0 - thick)):
        data = panel(depth, height, thick, edge, "x", Vector((x, -depth / 2.0, 0.0)), None, side_outline(depth, height, not plinth, edge * 2.5))
        parts.append(Part(name, data, "board:scuff", side_wear))
    bottom_z = plinth_h if plinth else 0.07
    shelf_depth = depth - (back_t if back else 0.0)
    levels = [bottom_z]
    top_z = height - thick
    count = max(1, int(round((top_z - bottom_z) / 0.32)))
    levels += [bottom_z + (top_z - bottom_z) * k / count for k in range(1, count)] + [top_z]
    front = -depth / 2.0
    for index, z in enumerate(levels):
        name = "bottom" if index == 0 else "top" if index == len(levels) - 1 else f"shelf_{index}"
        data = panel(inner + 2.0 * groove, shelf_depth, thick, edge, "z", Vector((-inner / 2.0 - groove, front, z)), None)
        wear = near_plane(1, front, 0.12)
        parts.append(Part(name, data, "board:edges", wear))
        for side, sign in (("side_left", -1.0), ("side_right", 1.0)):
            if housing:
                joints.append(Joint("housing", side, name))
                continue
            for k, y in enumerate((front + 0.05, front + shelf_depth - 0.05)):
                pin = f"dowel_{name}_{side[5:]}_{k}"
                centre = Vector((sign * inner / 2.0, y, z + thick / 2.0))
                parts.append(Part(pin, dowel(centre, (1.0, 0.0, 0.0), DOWEL[0], DOWEL[1] * 0.8), "dowel"))
                joints.extend([Joint("dowel", side, pin), Joint("dowel", name, pin)])
    if plinth:
        kick = panel(inner + 2.0 * groove, plinth_h, thick, edge, "y", Vector((-inner / 2.0 - groove, front + 0.02, 0.0)), None)
        parts.append(Part("plinth", kick, "board:scuff", near_floor(0.04)))
        joints.extend([Joint("housing" if housing else "butt", side, "plinth", cut=housing) for side in ("side_left", "side_right")])
        joints.append(Joint("rests on", "bottom", "plinth", cut=False))
    if back:
        rebate = thick * 0.5
        data = panel(width - 2.0 * (thick - rebate), height - bottom_z, back_t, min(edge, back_t * 0.4), "y",
                     Vector((-width / 2.0 + thick - rebate, depth / 2.0 - back_t, bottom_z)), None)
        parts.append(Part("back", data, "panel"))
        joints.extend(Joint("rebate", host, "back") for host in ("side_left", "side_right"))
        joints.extend(Joint("rests on", "back", name, cut=False) for name in ("bottom", "top"))
    return Plan(parts, joints, {"x": (width * 0.995, width * 1.005), "y": (depth * 0.995, depth * 1.005), "z": (height * 0.995, height * 1.005)})

