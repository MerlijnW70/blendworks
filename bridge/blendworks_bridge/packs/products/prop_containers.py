"""Bottle and jar plans: hollow glass turned from wall profiles sized to their capacity, threaded neck finishes and screw closures."""

import math

from ...core.errors import bad_args
from .prop_build import Joint, Part, Plan
from .prop_shapes import fillet, turned
from .prop_standards import NECK_FINISHES
from .prop_threads import CLEARANCE, THREAD_DEPTH, finish_sizes, helix_thread

HEADSPACE = 1.05
GLASS_SEGMENTS = 96
RIB_PERIOD = 0.0016
RIB_DEPTH = 0.00012


def frustum_volume(points):
    total = 0.0
    for (r1, z1), (r2, z2) in zip(points, points[1:]):
        total += math.pi / 3.0 * (r1 * r1 + r1 * r2 + r2 * r2) * (z2 - z1)
    return total


def shoulder_curve(style, radius, neck, z, height, steps=10):
    points = []
    for step in range(1, steps + 1):
        t = step / steps
        if style == "long_neck":
            blend = t * t * (3.0 - 2.0 * t)
            points.append((radius - (radius - neck) * blend, z + height * t))
        else:
            angle = math.pi / 2.0 * t
            points.append((neck + (radius - neck) * math.cos(angle), z + height * math.sin(angle)))
    return points


def vessel(spec, body):
    """The closed wall profile [(r, z)] of a hollow vessel from the axis under its base to the axis inside it."""
    radius, wall, finish = spec["radius"], spec["wall"], spec["finish"]
    push, heel, base = spec["push"], spec["heel"], wall * 1.8
    root = finish["E"] / 2.0
    bore = root - spec["neck_wall"]
    z_shoulder = heel + body
    shoulder = shoulder_curve(spec["style"], radius, spec["neck"], z_shoulder, spec["shoulder"])
    z_neck_top = shoulder[-1][1] + spec["neck_length"]
    outer = [(0.0, push), (radius * 0.55, push * 0.45), (radius - heel, 0.0), (radius, heel), (radius, z_shoulder)] + shoulder
    radii = [0.0, radius * 0.4, heel * 0.6, heel * 0.6, 0.04] + [0.0] * (len(shoulder) - 1) + [0.004]
    outer.append((spec["neck"], z_neck_top))
    radii.append(0.003)
    z = z_neck_top
    if spec["bead"]:
        bead = finish["T"] / 2.0 + 0.001
        outer += [(bead, z + 0.0005), (bead, z + 0.0025), (root, z + 0.003)]
        radii += [0.0008, 0.0008, 0.0006]
        z += 0.003
    top = z + finish["H"]
    lip = min(0.001, (root - bore) / 2.4)
    outer += [(root, top), (bore, top)]
    radii += [lip, lip]
    inner_shoulder = [(r - wall, zz - wall * 0.6) for r, zz in reversed(shoulder) if r - wall > bore + 0.002]
    inner = [(bore, inner_shoulder[0][1] if inner_shoulder else z_shoulder)] + inner_shoulder
    inner += [(radius - wall, z_shoulder - wall * 0.6), (radius - wall, heel + base * 0.5), (radius - heel, base), (radius * 0.5, push + base), (0.0, push + base)]
    inner_radii = [0.003] + [0.0] * len(inner_shoulder) + [0.02, heel * 0.5, heel * 0.5, radius * 0.4, 0.0]
    points = outer + inner
    profile = fillet(points, radii + inner_radii, closed=False)
    return profile, top, bore


def cavity(profile, bore, top):
    """Brimful volume: the inside of the wall profile, from the axis on the base up to the lip, closed at the lip's height."""
    lip_end = max(index for index, (r, z) in enumerate(profile) if z >= top - 0.0012 and r <= bore + 0.0012)
    rising = list(reversed(profile[lip_end:]))
    return frustum_volume(rising + [(rising[-1][0], top)])


def sized_vessel(spec, capacity):
    """Solves the straight body height whose brimful capacity is HEADSPACE times the nominal fill."""
    trial = 0.05
    profile, top, bore = vessel(spec, trial)
    empty = cavity(profile, bore, top) - math.pi * (spec["radius"] - spec["wall"]) ** 2 * trial
    body = (capacity * HEADSPACE - empty) / (math.pi * (spec["radius"] - spec["wall"]) ** 2)
    if body < spec["radius"] * 0.3:
        raise bad_args("the vessel is too wide for its capacity; raise slenderness or volume")
    profile, top, bore = vessel(spec, body)
    return profile, top, bore, body


def closure(finish, top, wall, top_thickness, inside_top, ribs):
    """A screw closure seated on the lip: skirt, top panel and an internal thread between the neck thread's turns."""
    inner = finish["T"] / 2.0 + CLEARANCE
    outer = inner + wall
    bottom = top - finish["H"] + 0.001
    lid_top = top + top_thickness
    points = [(0.0, lid_top), (outer, lid_top), (outer, bottom), (inner, bottom), (inner, inside_top), (0.0, inside_top)]
    radii = [0.0, min(0.0015, top_thickness * 0.8), wall * 0.45, wall * 0.45, 0.0006, 0.0]
    profile = fillet(points, radii, closed=False)
    segments = GLASS_SEGMENTS
    if ribs:
        count = int(round(math.tau * outer / RIB_PERIOD))
        segments = count * 6
    data = turned(profile, segments, step=0.002)
    if ribs:
        fluted(data, outer, bottom + 0.0015, lid_top - 0.0025, count)
    return data, bottom, lid_top


def fluted(data, radius, low, high, count):
    """Gentle vertical grip ribs pressed into a turned skirt between low and high."""
    for index, co in enumerate(data.verts):
        r = math.hypot(co.x, co.y)
        if r < radius - 1e-6 or not low - 0.001 <= co.z <= high + 0.001:
            continue
        fade = min(1.0, (co.z - low + 0.001) / 0.001, (high + 0.001 - co.z) / 0.001)
        angle = math.atan2(co.y, co.x)
        scale = (r - RIB_DEPTH * (1.0 - math.cos(count * angle)) * 0.5 * max(fade, 0.0)) / r
        data.verts[index] = co.__class__((co.x * scale, co.y * scale, co.z))


def threaded(finish, top, z_thread):
    pitch = finish["pitch"]
    neck = helix_thread(finish["E"] / 2.0, pitch, 1.1, z_thread, THREAD_DEPTH)
    inside = helix_thread(finish["T"] / 2.0 + CLEARANCE, pitch, 1.0, z_thread + pitch * 0.5 + pitch * 0.05, THREAD_DEPTH, inward=True)
    return neck, inside


def container(variant, kind):
    finish = finish_sizes(*NECK_FINISHES[variant.style("finish")])
    volume = variant["volume"] / 1000.0
    wall = variant["wall"]
    slender = variant["slenderness"]
    radius = (volume * HEADSPACE / (math.pi * 2.0 * slender * 0.75)) ** (1.0 / 3.0)
    if kind == "jar":
        radius = max(radius, finish["T"] / 2.0 + 0.004 + wall)
        style = variant.style("shape")
        neck = finish["E"] / 2.0
        spec = {"style": "round", "shoulder": max(0.004, (radius - neck) * (1.2 if style == "shouldered" else 0.5)), "neck_length": 0.003,
                "neck_wall": 0.0022, "bead": False, "push": radius * 0.04}
    else:
        style = variant.style("shape")
        neck = finish["E"] / 2.0 + 0.0005
        shoulder = {"round": 0.85, "flask": 0.45, "long_neck": 1.6}[style] * radius
        neck_length = {"round": 0.25, "flask": 0.9, "long_neck": 0.55}[style] * radius * variant.uniform(0.8, 1.2)
        spec = {"style": style, "shoulder": shoulder, "neck_length": neck_length, "neck_wall": 0.0024 if finish["T"] < 0.035 else 0.003, "bead": True,
                "push": radius * 0.12}
    spec.update({"radius": radius, "wall": wall, "finish": finish, "neck": neck, "heel": radius * 0.16})
    profile, top, bore, body = sized_vessel(spec, volume)
    z_thread = top - finish["H"] + 0.0022
    neck_thread, cap_thread = threaded(finish, top, z_thread)
    glass = turned(profile, GLASS_SEGMENTS, step=0.004)
    parts = [Part(kind, glass, "glass", union=neck_thread)]
    if kind == "jar":
        lid, low, high = closure(finish, top, 0.0008, 0.0006, top, ribs=False)
        parts.append(Part("lid", lid, "lid", union=cap_thread))
        closer = "lid"
    else:
        lid, low, high = closure(finish, top, 0.0012, 0.0016, top, ribs=True)
        parts.append(Part("cap", lid, "cap", union=cap_thread))
        closer = "cap"
    joints = [Joint("screw thread on the neck finish", kind, closer, cut=False)]
    capacity = cavity(profile, bore, top)
    outer = max(radius, finish["T"] / 2.0 + CLEARANCE + 0.0012)
    notes = {"capacity_brimful_l": round(capacity * 1000.0, 4), "nominal_l": variant["volume"], "body_height": round(body, 4),
             "finish": {key: round(value, 5) for key, value in finish.items()}, "closure_seated_on_lip": round(top, 5)}
    return Plan(parts, joints, {"x": (2 * outer * 0.99, 2 * outer * 1.01), "y": (2 * outer * 0.99, 2 * outer * 1.01), "z": (high * 0.99, high * 1.01)}, notes)


def bottle(variant):
    return container(variant, "bottle")


def jar(variant):
    return container(variant, "jar")
