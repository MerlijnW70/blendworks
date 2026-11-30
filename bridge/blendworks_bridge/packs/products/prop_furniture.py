"""Chair and table plans: legs, rails tenoned into the legs, seats and tops dowelled to the rails."""

import math

import numpy
from mathutils import Vector

from .prop_build import Joint, Part, Plan
from .prop_joinery import (dowel, leg_line, near_floor, near_plane, raked_post, rail, rod, smoothstep, square_leg, tapered_leg, tenon_depth,
                           turned_leg)
from .prop_shapes import bar, board, edge_profile, fillet, placed, profiled_slab, rounded_rect

SETBACK = 0.003
RAIL_DROP = 0.0003
DOWEL = (0.008, 0.035)


def leg(variant, kind, bottom, top, width, edge, pommel):
    """A leg and the block fused onto it, if any: a turning under a square pommel, or a square leg tapered to the foot."""
    if kind == "turned":
        return turned_leg(bottom, top, width / 2.0, edge, variant.uniform(0.0, 1.0), pommel)
    return square_leg(bottom, top, width, variant.uniform(0.7, 0.85), edge), None


def rail_dowels(prefix, start, end, top_z, count, host, seat, parts, joints):
    a, b = Vector(start), Vector(end)
    for index in range(count):
        t = (index + 1.0) / (count + 1.0)
        centre = a.lerp(b, t)
        centre.z = top_z + DOWEL[1] * 0.1
        name = f"{prefix}_{index}"
        parts.append(Part(name, dowel(centre, (0.0, 0.0, 1.0), DOWEL[0], DOWEL[1] * 0.8), "dowel"))
        joints.append(Joint("dowel", host, name))
        joints.append(Joint("dowel", seat, name))


def frame_rails(spec, parts, joints):
    """Rails between four legs whose tops sit at top_z: front and back rails, then side rails notched around their tenons.
    The rails stand a hair below the leg tops, so no rail face lies in a leg's top face."""
    top_z, height, thickness, edge = spec["top_z"], spec["height"], spec["thickness"], spec["edge"]
    z = top_z - height / 2.0 - RAIL_DROP
    legs = spec["legs"]
    width = spec["leg_width"]
    depth = tenon_depth(width, thickness)
    centres = {name: leg_line(bottom, top, z) for name, (bottom, top) in legs.items()}
    fl, fr, bl, br = centres["leg_fl"], centres["leg_fr"], centres["leg_bl"], centres["leg_br"]
    setbacks = spec.get("setbacks", {})
    across = [
        ("rail_front", fl, fr, -1.0, ("leg_fl", "leg_fr")),
        ("rail_back", bl, br, 1.0, ("leg_bl", "leg_br")),
    ]
    for name, left, right, side, hosts in across:
        y = left.y + side * (width / 2.0 - setbacks.get(name, SETBACK) - thickness / 2.0)
        start = Vector((left.x + width / 2.0 - depth, y, z))
        end = Vector((right.x - width / 2.0 + depth, y, z))
        parts.append(Part(name, rail(start, end, thickness, height, edge), spec["role"]))
        joints.extend(Joint("mortise and tenon", host, name) for host in hosts)
    for name, front, back, side, hosts in (("rail_left", fl, bl, -1.0, ("leg_fl", "leg_bl")), ("rail_right", fr, br, 1.0, ("leg_fr", "leg_br"))):
        inset = width / 2.0 - setbacks.get(name, SETBACK) - thickness / 2.0
        start = Vector((front.x + side * inset, front.y + width / 2.0 - depth, z))
        end = Vector((back.x + side * inset, back.y - width / 2.0 + depth, z))
        parts.append(Part(name, rail(start, end, thickness, height, edge), spec["role"]))
        joints.extend(Joint("mortise and tenon", host, name) for host in hosts)
        joints.extend(Joint("notched tenon", name, other) for other in ("rail_front", "rail_back"))


def chair(variant):
    width, depth, height = variant["seat_width"], variant["seat_depth"], variant["seat_height"]
    thick, total, legw, edge = variant["seat_thickness"], variant["back_height"], variant["leg_width"], variant["edge_radius"]
    rake = math.radians(variant["back_rake"])
    bottom_z = height - thick
    overhang = 0.012
    x = width / 2.0 - overhang - legw / 2.0
    y_front = -depth / 2.0 + overhang + legw / 2.0
    y_rear = depth / 2.0 - legw * 0.25
    kick = variant.uniform(0.015, 0.04)
    parts, joints = [], []
    front_kind = variant.style("front_leg")
    legs = {}
    for name, sx in (("leg_fl", -1.0), ("leg_fr", 1.0)):
        bottom, top = Vector((sx * x, y_front, 0.0)), Vector((sx * x, y_front, bottom_z))
        legs[name] = (bottom, top)
        data, pommel = leg(variant, front_kind, bottom, top, legw, edge, variant["rail_height"] + 0.03)
        parts.append(Part(name, data, "frame:scuff", near_floor(), union=pommel))
    post_top_y = y_rear + (total - bottom_z) * math.tan(rake)
    posts = {}
    for name, sx in (("leg_bl", -1.0), ("leg_br", 1.0)):
        foot, seat, top = Vector((sx * x, y_rear + kick, 0.0)), Vector((sx * x, y_rear, bottom_z)), Vector((sx * x, post_top_y, total))
        legs[name] = (foot, seat)
        posts[name] = (seat, top)
        parts.append(Part(name, raked_post(foot, seat, top, legw, edge, 0.85), "frame:scuff", near_floor()))
    rail_h, rail_t = variant["rail_height"], variant["rail_thickness"]
    frame_rails({"top_z": bottom_z, "height": rail_h, "thickness": rail_t, "edge": edge, "legs": legs, "leg_width": legw, "role": "frame",
                 "setbacks": {"rail_back": legw * 0.25 + SETBACK + edge}}, parts, joints)
    front_r = variant.uniform(0.02, 0.04)
    outline = fillet([(width / 2.0, depth / 2.0), (-width / 2.0, depth / 2.0), (-width / 2.0, -depth / 2.0), (width / 2.0, -depth / 2.0)], [0.015, 0.015, front_r, front_r])
    seat_wear = near_plane(1, -depth / 2.0, depth * 0.6)
    parts.append(Part("seat", placed(board(outline, thick, edge), (0.0, 0.0, bottom_z)), "seat:edges", seat_wear))
    joints.extend(Joint("notch", "seat", name) for name in ("leg_bl", "leg_br"))
    joints.extend(Joint("rests on", "seat", name, cut=False) for name in ("rail_front", "rail_left", "rail_right"))
    for name in ("rail_front", "rail_back"):
        piece = next(part for part in parts if part.name == name).data
        xs = [co.x for co in piece.verts]
        y = sum(co.y for co in piece.verts) / len(piece.verts)
        rail_dowels(f"dowel_{name[5:]}", (min(xs), y, 0.0), (max(xs), y, 0.0), bottom_z, 2, name, "seat", parts, joints)
    if variant.style("stretchers") == "side":
        z = variant.uniform(0.14, 0.2)
        for name, sx, front, back in (("stretcher_left", -1.0, "leg_fl", "leg_bl"), ("stretcher_right", 1.0, "leg_fr", "leg_br")):
            start = leg_line(*legs[front], z)
            end = leg_line(*legs[back], z)
            parts.append(Part(name, rod(start, end, legw * 0.3), "frame:scuff", near_floor(0.25)))
            joints.extend([Joint("round tenon", front, name), Joint("round tenon", back, name)])
    back_parts(variant, posts, legw, edge, height, total, parts, joints)
    return Plan(parts, joints, {"x": (width * 0.98, width * 1.02), "y": (depth, depth + 0.3), "z": (total * 0.98, total * 1.02)})


def back_parts(variant, posts, legw, edge, seat_height, total, parts, joints):
    seat, top = posts["leg_bl"]
    seat_r, top_r = posts["leg_br"]
    up = (top - seat).normalized()
    span_left, span_right = seat, seat_r

    def across(z):
        return leg_line(span_left, top, z), leg_line(span_right, top_r, z)

    def curved_slat(name, z, slat_h, slat_t, bow):
        left, right = across(z)
        points = []
        for step in range(9):
            t = step / 8.0
            point = left.lerp(right, t)
            point.y += bow * (1.0 - (2.0 * t - 1.0) ** 2)
            points.append(point)
        profile = rounded_rect(slat_t, slat_h, min(edge, slat_t * 0.45))
        return Part(name, bar(points, profile, tuple(up)), "back")

    bow = variant.uniform(0.008, 0.025)
    crest_z = total - 0.035 - variant.uniform(0.0, 0.03)
    crest_h = variant.uniform(0.05, 0.075)
    if variant.style("back") == "slats":
        count = 2 if variant.uniform(0.0, 1.0) < 0.5 else 3
        low = seat_height + 0.14
        for index in range(count):
            z = low + (crest_z - low) * index / max(count - 1, 1)
            slat_h = crest_h if index == count - 1 else crest_h * 0.7
            name = "crest_rail" if index == count - 1 else f"slat_{index}"
            parts.append(curved_slat(name, z, slat_h, 0.016, bow))
            joints.extend([Joint("mortise and tenon", "leg_bl", name), Joint("mortise and tenon", "leg_br", name)])
    else:
        low_z = seat_height + 0.1
        parts.append(curved_slat("back_rail", low_z, 0.04, 0.02, bow))
        parts.append(curved_slat("crest_rail", crest_z, crest_h, 0.022, bow))
        for name in ("back_rail", "crest_rail"):
            joints.extend([Joint("mortise and tenon", "leg_bl", name), Joint("mortise and tenon", "leg_br", name)])
        count = 3 + int(variant.uniform(0.0, 2.999))
        low_left, low_right = across(low_z)
        high_left, high_right = across(crest_z)
        for index in range(count):
            t = (index + 1.0) / (count + 1.0)
            bottom = low_left.lerp(low_right, t)
            bottom.y += bow * (1.0 - (2.0 * t - 1.0) ** 2)
            upper = high_left.lerp(high_right, t)
            upper.y += bow * (1.0 - (2.0 * t - 1.0) ** 2)
            name = f"spindle_{index}"
            parts.append(Part(name, rod(bottom, upper, 0.0085), "back"))
            joints.extend([Joint("round tenon", "back_rail", name), Joint("round tenon", "crest_rail", name)])
    crest = next(part for part in parts if part.name == "crest_rail")
    crest.role = "back:handled"
    crest.wear = lambda points, z=crest_z + crest_h * 0.5: smoothstep(z - 0.03, z - 0.005, points[:, 2])


def table_top(variant, length, width, thick, edge, bottom_z):
    """The top: one solid slab with the chosen edge moulding, or planks edge-glued side by side along the length."""
    radius = variant["corner_radius"]
    half_l, half_w = length / 2.0, width / 2.0
    if variant.style("top") == "solid":
        levels = edge_profile(variant.style("edge"), thick, edge, min(0.022, variant["overhang"] * 0.7))
        corners = [(half_l, half_w), (-half_l, half_w), (-half_l, -half_w), (half_l, -half_w)]
        return [("top", placed(profiled_slab(corners, [radius] * 4, levels, edge * 1.2), (0.0, 0.0, bottom_z)))]
    count = max(3, int(round(width / variant.uniform(0.13, 0.2))))
    levels = edge_profile("eased", thick, edge, 0.0)
    planks = []
    for index in range(count):
        low, high = -half_w + width * index / count, -half_w + width * (index + 1) / count
        corners = [(half_l, high), (-half_l, high), (-half_l, low), (half_l, low)]
        outer = [radius if index == count - 1 else edge, radius if index == count - 1 else edge, radius if index == 0 else edge, radius if index == 0 else edge]
        planks.append((f"plank_{index}", placed(profiled_slab(corners, outer, levels, edge * 1.2), (0.0, 0.0, bottom_z))))
    return planks


def table(variant):
    length, width, height = variant["length"], variant["width"], variant["height"]
    thick, overhang, legw, edge = variant["top_thickness"], variant["overhang"], variant["leg_width"], variant["edge_radius"]
    bottom_z = height - thick
    x = length / 2.0 - overhang - legw / 2.0
    y = width / 2.0 - overhang - legw / 2.0
    parts, joints, legs = [], [], {}
    kind = variant.style("leg")
    block = bottom_z - variant["rail_height"] - 0.02
    for name, sx, sy in (("leg_fl", -1.0, -1.0), ("leg_fr", 1.0, -1.0), ("leg_bl", -1.0, 1.0), ("leg_br", 1.0, 1.0)):
        bottom, top = Vector((sx * x, sy * y, 0.0)), Vector((sx * x, sy * y, bottom_z))
        legs[name] = (bottom, top)
        if kind == "turned":
            data, pommel = leg(variant, kind, bottom, top, legw, edge, variant["rail_height"] + 0.03)
        else:
            data, pommel = tapered_leg(bottom, top, legw, variant["leg_taper"], edge, (sx, sy, 0.0), block), None
        parts.append(Part(name, data, "frame:scuff", near_floor(), union=pommel))
    frame_rails({"top_z": bottom_z, "height": variant["rail_height"], "thickness": variant["rail_thickness"], "edge": edge, "legs": legs,
                 "leg_width": legw, "role": "frame"}, parts, joints)
    boards = table_top(variant, length, width, thick, edge, bottom_z)
    for name, data in boards:
        parts.append(Part(name, data, "top:edges", lambda points: numpy.ones(len(points))))
    names = [name for name, _ in boards]
    joints.extend(Joint("edge glued", first, second, cut=False) for first, second in zip(names, names[1:]))
    for rail_name in ("rail_front", "rail_back", "rail_left", "rail_right"):
        piece = next(part for part in parts if part.name == rail_name).data
        ys = [co.y for co in piece.verts]
        joints.extend(Joint("rests on", name, rail_name, cut=False) for name, data in boards if overlaps(data, min(ys), max(ys)))
    for name in ("rail_front", "rail_back"):
        piece = next(part for part in parts if part.name == name).data
        xs = [co.x for co in piece.verts]
        y_mid = sum(co.y for co in piece.verts) / len(piece.verts)
        host = next(board_name for board_name, data in boards if overlaps(data, y_mid - DOWEL[0], y_mid + DOWEL[0]))
        rail_dowels(f"dowel_{name[5:]}", (min(xs), y_mid, 0.0), (max(xs), y_mid, 0.0), bottom_z, 2, name, host, parts, joints)
    return Plan(parts, joints, {"x": (length * 0.99, length * 1.01), "y": (width * 0.99, width * 1.01), "z": (height * 0.99, height * 1.01)})


def overlaps(data, low, high):
    """Whether a board covers the band of y from low to high."""
    ys = [co.y for co in data.verts]
    return min(ys) < high and max(ys) > low
