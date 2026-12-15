import math

import bmesh
import bpy
import numpy

from blendworks_bridge.core.topology import manifold_report

THICKNESS = 0.035
STILE = 0.11
RAIL = 0.11
LOCK = 0.2
BOTTOM = 0.22
PANEL = 0.016
TENON = 0.06
CASING = 0.09
CASING_THICKNESS = 0.022
BLOCK = 0.11
REVEAL = 0.005
SPECIES = ("oak", "beech", "walnut", "ash", "cherry")
CUTS = ("flat_sawn", "quarter_sawn", "rift_sawn")


def door_plan(rng, reach=10.0):
    turn, rise, spread = rng.uniform(0.0, math.tau), rng.uniform(-0.25, 0.25), rng.uniform(0.0, reach - 2.5)
    return {"centre": [spread * math.cos(turn), spread * math.sin(turn), rise * spread], "up": rng.choice((-1.0, 1.0)), "width": rng.uniform(0.7, 0.95),
            "height": rng.uniform(1.9, 2.2), "species": rng.choice(SPECIES), "cut": rng.choice(CUTS), "seed": rng.randint(0, 1000)}


def front_face(plan):
    return "top" if plan["up"] < 0.0 else "bottom"


def stock(bridge, name, plan, start, end, width, thickness, offset=0.0):
    x, y, z = plan["centre"]
    bridge.ok("wood_stock", name=name, species=plan["species"], cut=plan["cut"], seed=plan["seed"] + len(bpy.data.objects), width=width, thickness=thickness,
              start=[x + start[0], y + offset, z + start[1]], end=[x + end[0], y + offset, z + end[1]], up=[0.0, plan["up"], 0.0])
    return name


def rails_of(plan):
    height = plan["height"]
    return {"top": (height - RAIL / 2.0, RAIL), "lock": (height * 0.45, LOCK), "bottom": (BOTTOM / 2.0, BOTTOM)}


def panels_of(plan):
    rails = rails_of(plan)
    lock, top, bottom = rails["lock"], rails["top"], rails["bottom"]
    return {"upper": (lock[0] + lock[1] / 2.0, top[0] - top[1] / 2.0), "lower": (bottom[0] + bottom[1] / 2.0, lock[0] - lock[1] / 2.0)}


def build_door(bridge, plan, prefix="door"):
    half, height = plan["width"] / 2.0, plan["height"]
    inner = half - STILE
    parts = {"stiles": [], "rails": {}, "panels": {}}
    for side, x in (("left", -half + STILE / 2.0), ("right", half - STILE / 2.0)):
        parts["stiles"].append(stock(bridge, f"{prefix}_stile_{side}", plan, (x, 0.0), (x, height), STILE, THICKNESS))
    for name, (z, width) in rails_of(plan).items():
        rail = stock(bridge, f"{prefix}_rail_{name}", plan, (-inner, z), (inner, z), width, THICKNESS)
        parts["rails"][name] = rail
        for stile, end in zip(parts["stiles"], ("start", "end")):
            bridge.ok("wood_joint", kind="square", host=stile, member=rail, end=end, depth=TENON, fit=True)
    for name, (low, high) in panels_of(plan).items():
        panel = stock(bridge, f"{prefix}_panel_{name}", plan, (0.0, low + 0.001), (0.0, high - 0.001), 2.0 * inner - 0.002, PANEL)
        parts["panels"][name] = panel
        for stile in parts["stiles"]:
            bridge.ok("wood_joint", kind="groove", host=stile, member=panel)
    return parts


def build_casing(bridge, plan, prefix="casing"):
    half, height = plan["width"] / 2.0, plan["height"]
    offset = -(THICKNESS / 2.0 + CASING_THICKNESS / 2.0 + 0.002)
    parts = {"sides": [], "head": None, "blocks": []}
    for side, x in (("left", -half - REVEAL - CASING / 2.0), ("right", half + REVEAL + CASING / 2.0)):
        parts["sides"].append(stock(bridge, f"{prefix}_{side}", plan, (x, 0.0), (x, height + REVEAL), CASING, CASING_THICKNESS, offset))
    top = height + REVEAL + BLOCK / 2.0
    corner = half + REVEAL + CASING / 2.0
    parts["head"] = stock(bridge, f"{prefix}_head", plan, (-corner + BLOCK / 2.0, top), (corner - BLOCK / 2.0, top), CASING, CASING_THICKNESS, offset)
    for side, x in (("left", -corner), ("right", corner)):
        parts["blocks"].append(stock(bridge, f"{prefix}_block_{side}", plan, (x - BLOCK / 2.0, top), (x + BLOCK / 2.0, top), BLOCK, CASING_THICKNESS + 0.004, offset))
    return parts


def manifold(name):
    bm = bmesh.new()
    try:
        bm.from_mesh(bpy.data.objects[name].data)
        return manifold_report(bm)
    finally:
        bm.free()


def local_points(name):
    mesh = bpy.data.objects[name].data
    points = numpy.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", points)
    return points.reshape(-1, 3)


def border(start, end, width, motif="teeth"):
    return {"kind": "border", "motif": motif, "start": list(start), "end": list(end), "width": width, "pitch": width}


def frame_border(half_x, half_y, width=0.008):
    inset = width / 2.0
    return [border((-half_x + inset, half_y - inset), (half_x - inset, half_y - inset), width), border((-half_x + inset, -half_y + inset), (half_x - inset, -half_y + inset), width),
            border((-half_x + inset, -half_y + 3 * inset), (-half_x + inset, half_y - 3 * inset), width, motif="diamonds"),
            border((half_x - inset, -half_y + 3 * inset), (half_x - inset, half_y - 3 * inset), width, motif="diamonds")]
