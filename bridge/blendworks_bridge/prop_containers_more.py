"""Crate and bucket plans: slats nailed to solid ends, and a galvanised pail with riveted ears, a wire bail and a grip."""

import math

import numpy
from mathutils import Matrix, Vector

from .prop_build import Joint, Part, Plan
from .prop_joinery import near_floor
from .prop_shapes import aligned, bar, board, circle, fillet, merged, rounded_rect, turned
from .prop_furniture_more import panel

FOOTPRINTS = {"600x400": (0.6, 0.4), "400x300": (0.4, 0.3)}
NAIL_HEAD = (0.0048, 0.0008)
NAIL_SEGMENTS = 12


def nail(head_centre, direction, diameter, length):
    """A wire nail whose head lies flush at head_centre, its shank running along direction."""
    head_r, head_t = NAIL_HEAD[0] / 2.0, NAIL_HEAD[1]
    r = diameter / 2.0
    profile = [(0.0, 0.0), (head_r, 0.0), (head_r, head_t * 0.5), (r, head_t), (r, length - 0.003), (0.0, length)]
    shape = turned(fillet(profile, [0.0, 0.0003, 0.0003, 0.0, 0.0, 0.0], closed=False), NAIL_SEGMENTS, step=0.01)
    return aligned(shape, Vector(head_centre), Vector(head_centre) + Vector(direction).normalized() * length)


def crate(variant):
    length, width = FOOTPRINTS[variant.style("footprint")]
    height, slat_t, slat_w = variant["height"], variant["slat_thickness"], variant["slat_width"]
    end_t, edge = variant["end_thickness"], variant["edge_radius"]
    nail_d, nail_l = variant["nail_diameter"], variant["nail_length"]
    parts, joints, nails = [], [], []
    end_h = height - slat_t
    end_w = width - 2.0 * slat_t
    for name, x in (("end_left", -length / 2.0), ("end_right", length / 2.0 - end_t)):
        holes = []
        if variant.style("hand_hole") == "yes":
            hole_w, hole_h = min(0.11, end_w * 0.4), 0.032
            holes = [list(reversed(rounded_rect(hole_w, hole_h, hole_h * 0.49, (end_w / 2.0, end_h - 0.045))))]
        outline = rounded_rect(end_w, end_h, edge * 2.5, (end_w / 2.0, end_h / 2.0))
        data = board(outline, end_t, edge, holes)
        rotation = Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
        data.transform(Matrix.Translation((x, -end_w / 2.0, slat_t)) @ rotation)
        parts.append(Part(name, data, "crate_end:scuff", near_floor(0.05)))
    gap = 0.012
    count = max(2, int((end_h + gap) // (slat_w + gap)))
    pitch = (end_h - slat_w) / max(count - 1, 1) if count > 1 else 0.0
    ends_x = (-length / 2.0 + end_t / 2.0, length / 2.0 - end_t / 2.0)
    for side, sign in (("left", -1.0), ("right", 1.0)):
        y = sign * (width / 2.0 - slat_t / 2.0)
        for index in range(count):
            z0 = height - slat_w - pitch * index
            name = f"slat_{side}_{index}"
            data = panel(length, slat_w, slat_t, edge, "y", Vector((-length / 2.0, y - slat_t / 2.0, z0)), None)
            parts.append(Part(name, data, "slat:scuff", near_floor(0.05)))
            joints.extend(Joint("rests on", end, name, cut=False) for end in ("end_left", "end_right"))
            for x in ends_x:
                for dz in ((slat_w * 0.3, slat_w * 0.7) if slat_w >= 0.06 else (slat_w * 0.5,)):
                    head = Vector((x, sign * width / 2.0, z0 + dz))
                    nails.append((name, nail(head - Vector((0.0, sign * NAIL_HEAD[1], 0.0)), (0.0, -sign, 0.0), nail_d, nail_l)))
    bottom_count = max(2, int((width + gap) // (slat_w + gap)))
    spacing = (width - slat_w) / (bottom_count - 1)
    for index in range(bottom_count):
        y0 = -width / 2.0 + spacing * index
        name = f"bottom_{index}"
        data = panel(length, slat_w, slat_t, edge, "z", Vector((-length / 2.0, y0, 0.0)), None)
        parts.append(Part(name, data, "slat:scuff", near_floor(0.02)))
        for x in ends_x:
            for dy in (slat_w * 0.3, slat_w * 0.7):
                head = Vector((x, y0 + dy, NAIL_HEAD[1]))
                nails.append((name, nail(head - Vector((0.0, 0.0, NAIL_HEAD[1])), (0.0, 0.0, 1.0), nail_d, nail_l)))
    parts.append(Part("nails", merged(*[data for _, data in nails]), "nail"))
    for host in sorted({name for name, _ in nails}) + ["end_left", "end_right"]:
        joints.append(Joint("nailed", host, "nails"))
    return Plan(parts, joints, {"x": (length * 0.995, length * 1.005), "y": (width * 0.995, width * 1.005), "z": (height * 0.99, height * 1.01)},
                {"nails": len(nails)})


def pail_profile(top_r, bottom_r, height, sheet, wire, ribs):
    """The closed wall profile of a pressed pail: a recessed bottom in a seamed chime, a tapered wall with stiffening ribs, and the
    rim rolled outward over a wire."""
    bead = wire + sheet
    z_bead = height - bead
    slope = (top_r - bottom_r) / height

    def wall(z):
        return bottom_r + slope * z

    recess = 0.006
    outer = [(0.0, recess), (bottom_r - 0.007, recess), (bottom_r - 0.004, 0.0), (bottom_r + 0.0015, 0.0), (bottom_r + 0.0015, 0.006), (wall(0.012), 0.012)]
    radii = [0.0, 0.003, 0.0012, 0.0012, 0.0012, 0.002]
    for fraction in ribs:
        z = height * fraction
        outer += [(wall(z - 0.006), z - 0.006), (wall(z) + 0.0016, z - 0.002), (wall(z) + 0.0016, z + 0.002), (wall(z + 0.006), z + 0.006)]
        radii += [0.004, 0.0015, 0.0015, 0.004]
    centre = wall(z_bead) + wire
    start = -math.pi + math.acos(wire / bead)
    lower = z_bead + bead * math.sin(start)
    outer.append((wall(lower), lower))
    radii.append(0.0)
    for step in range(1, 25):
        angle = start + (math.pi - start) * step / 24.0
        outer.append((centre + bead * math.cos(angle), z_bead + bead * math.sin(angle)))
        radii.append(0.0)
    inner = []
    inner_radii = []
    for fraction in reversed(ribs):
        z = height * fraction
        inner += [(wall(z + 0.006) - sheet, z + 0.006), (wall(z) + 0.0016 - sheet, z + 0.002), (wall(z) + 0.0016 - sheet, z - 0.002), (wall(z - 0.006) - sheet, z - 0.006)]
        inner_radii += [0.004, 0.0012, 0.0012, 0.004]
    inner += [(wall(0.012) - sheet, 0.012 + sheet), (bottom_r - 0.007 - sheet * 0.5, recess + sheet), (0.0, recess + sheet)]
    inner_radii += [0.003, 0.003, 0.0]
    return fillet(outer + inner, radii + inner_radii, closed=False)


def cone_frame(side, radius, z, slope):
    """Tangent frame on the pail's cone at angle 0 or 180 degrees: x across, y up the wall, z out of it."""
    normal = Vector((side * math.cos(slope), 0.0, -math.sin(slope)))
    up = Vector((side * math.sin(slope), 0.0, math.cos(slope)))
    across = up.cross(normal)
    rotation = Matrix((across, up, normal)).transposed().to_4x4()
    return Matrix.Translation((side * radius, 0.0, z)) @ rotation, normal


def ear(frame, plate_t, boss_len):
    outline = fillet([(-0.014, -0.022), (0.014, -0.022), (0.012, 0.016), (-0.012, 0.016)], [0.006] * 4)
    plate = board(outline, plate_t, 0.0004).transform(frame.copy())
    boss = turned(fillet([(0.0, 0.0), (0.0055, 0.0), (0.0055, boss_len), (0.0, boss_len)], [0.0, 0.0, 0.0012, 0.0], closed=False), 32)
    boss.transform(frame @ Matrix.Translation((0.0, 0.004, plate_t - 0.0005)))
    return plate, boss


def rivet_data(frame, local, sheet, plate, radius):
    """A round-head rivet through the ear plate and the wall, its tail peened flat against the inside."""
    shank, head = 0.0016, 0.0028
    gap = local[0] ** 2 / (2.0 * radius)
    bottom = -(sheet + gap)
    profile = [(0.0, bottom - 0.0006), (head * 0.8, bottom - 0.0006), (head * 0.8, bottom), (shank, bottom), (shank, plate), (head, plate),
               (head * 0.6, plate + 0.0016), (0.0, plate + 0.0019)]
    data = turned(fillet(profile, [0.0, 0.0003, 0.0003, 0.0, 0.0, 0.0006, 0.001, 0.0], closed=False), 20, step=0.01)
    return data.transform(frame @ Matrix.Translation((local[0], local[1], 0.0)))


def bucket(variant):
    volume = variant["volume"] / 1000.0
    flare, sheet = variant["flare"], variant["sheet"]
    wire, grip_d, grip_l = variant["bail_diameter"], variant["grip_diameter"], variant["grip_length"]
    ratio = 0.88
    top_d = (12.0 * volume / (math.pi * ratio * (1.0 + flare + flare * flare))) ** (1.0 / 3.0)
    height = ratio * top_d
    top_r, bottom_r = top_d / 2.0, flare * top_d / 2.0
    ribs = (0.3, 0.62) if variant.uniform(0.0, 1.0) > 0.3 else (0.45,)
    parts = [Part("pail", turned(pail_profile(top_r, bottom_r, height, sheet, 0.003, ribs), 128, step=0.01), "zinc")]
    joints = []
    ear_z = height - 0.05
    slope = math.atan2(top_r - bottom_r, height)
    wall_r = bottom_r + (top_r - bottom_r) * ear_z / height
    plate_t, boss_len = 0.0015, 0.012
    sockets = {}
    for name, side in (("ear_left", -1.0), ("ear_right", 1.0)):
        frame, normal = cone_frame(side, wall_r, ear_z, slope)
        plate, boss = ear(frame, plate_t, boss_len)
        parts.append(Part(name, plate, "zinc", union=boss))
        joints.append(Joint("riveted", "pail", name, cut=False))
        for k, local in enumerate(((-0.008, -0.012), (0.008, -0.012))):
            rivet = f"rivet_{name[4:]}_{k}"
            parts.append(Part(rivet, rivet_data(frame, local, sheet, plate_t, wall_r / math.cos(slope)), "zinc"))
            joints.extend([Joint("riveted", name, rivet), Joint("riveted", "pail", rivet)])
        face = frame @ Vector((0.0, 0.004, plate_t + boss_len - 0.0005))
        sockets[side] = (face, normal)
    lift = height + 0.15
    half = grip_l / 2.0 + 0.04
    path = []
    for side in (1.0, -1.0):
        face, normal = sockets[side]
        inside, out = face - normal * 0.008, face + normal * 0.008
        reach = Vector((side * (top_r + 0.02), 0.0, height + 0.05))
        top = Vector((side * half, 0.0, lift))
        path.append([inside, out, reach, top])
    points = path[0] + list(reversed(path[1]))
    flat = fillet([(point.x, point.z) for point in points], [0.0, 0.007, 0.04, 0.05, 0.05, 0.04, 0.007, 0.0], closed=False)
    route = [Vector((x, 0.0, z)) for x, z in flat]
    parts.append(Part("bail", bar(route, circle(wire / 2.0, 16), (0.0, 1.0, 0.0)), "steel"))
    joints.extend(Joint("hooked into the ear", name, "bail") for name in ("ear_left", "ear_right"))
    grip_r = grip_d / 2.0
    grip_profile = fillet([(0.0, 0.0), (grip_r * 0.82, 0.0), (grip_r, grip_l * 0.5), (grip_r * 0.82, grip_l), (0.0, grip_l)], [0.0, 0.004, 0.2, 0.004, 0.0], closed=False)
    grip = aligned(turned(grip_profile, 32), Vector((grip_l / 2.0, 0.0, lift)), Vector((-grip_l / 2.0, 0.0, lift)))
    grip_wear = lambda points: numpy.ones(len(points))
    parts.append(Part("grip", grip, "grip:handled", grip_wear))
    joints.append(Joint("threaded on the bail", "grip", "bail"))
    rim = top_r + 0.003 * 2.0 + sheet
    return Plan(parts, joints, {"z": (lift + grip_r - 0.002, lift + grip_r + 0.002), "y": (rim * 2.0 * 0.99, rim * 2.0 * 1.01)},
                {"top_diameter": round(top_d, 4), "height": round(height, 4), "capacity_l": round(math.pi * height / 12.0 * (top_d ** 2 + top_d * flare * top_d + (flare * top_d) ** 2) * 1000.0, 3)})

