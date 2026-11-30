import math
from dataclasses import dataclass

import bpy
from mathutils import Matrix

from .mesh_kit import boolean, clip, new_object, prism, revolve, ring_points, shade, tube

ISO_HEX = {
    6: {"across_flats": 0.010, "head": 0.004, "washer": 0.012, "washer_thickness": 0.0016},
    8: {"across_flats": 0.013, "head": 0.0053, "washer": 0.016, "washer_thickness": 0.0016},
    10: {"across_flats": 0.016, "head": 0.0064, "washer": 0.020, "washer_thickness": 0.002},
    12: {"across_flats": 0.018, "head": 0.0075, "washer": 0.024, "washer_thickness": 0.0025},
}
HEX_SOURCE = "iso_4014"
WASHER_SOURCE = "iso_7089"
CHAMFER_TILT = 30.0


@dataclass(frozen=True)
class Placement:
    group: str
    size: int
    length: float
    matrix: Matrix
    mover: object = None
    bank: int = None
    washer: bool = True
    hosts: tuple = ()


def nearest_size(diameter):
    return min(ISO_HEX, key=lambda size: (size < diameter * 1000.0 - 0.5, abs(size - diameter * 1000.0)))


def hex_head(size, low):
    spec = ISO_HEX[size]
    corner = spec["across_flats"] / 2.0 / math.cos(math.pi / 6.0)
    top = low + spec["head"]
    bm = prism(ring_points(corner, 6), low, top)
    tilt = math.radians(CHAMFER_TILT)
    for k in range(6):
        angle = 2.0 * math.pi * k / 6.0
        direction = (math.cos(angle), math.sin(angle))
        reach = spec["across_flats"] / 2.0 * 1.04
        clip(bm, (direction[0] * reach, direction[1] * reach, top), (direction[0] * math.sin(tilt), direction[1] * math.sin(tilt), math.cos(tilt)))
    return bm


def shank(size, low, length):
    radius = size / 2000.0 - 0.00005
    tip = radius * 0.15
    return revolve([(0.0, low - length), (radius - tip, low - length), (radius, low - length + tip), (radius, low + 0.0002), (0.0, low + 0.0002)], 16)


def build_bolt(ctx, name, size, length, washer, parent):
    seat = ISO_HEX[size]["washer_thickness"] if washer else 0.0
    obj = new_object(ctx, name, hex_head(size, seat), parent)
    boolean(ctx, obj, [shank(size, seat, length + seat)], "UNION")
    shade(obj.data, 35.0)
    return obj


def washer_mesh(size):
    spec = ISO_HEX[size]
    return tube(size / 2000.0 + 0.0003, spec["washer"] / 2.0, 0.0, spec["washer_thickness"], 32)


def build_fasteners(ctx, engine, placements):
    templates = {}
    counts = {}
    for placement in placements:
        key = (placement.size, round(placement.length, 4), placement.washer)
        counts[placement.group] = counts.get(placement.group, 0) + 1
        number = counts[placement.group]
        name = f"{engine.name}_{placement.group}_{number}"
        if key not in templates:
            templates[key] = build_bolt(ctx, name, placement.size, placement.length, placement.washer, engine.root).data
        mover = placement.mover or placement.matrix
        bolt = linked(ctx, name, templates[key], engine.root)
        engine.add(f"{placement.group}_{number}", bolt, "bolt", mover, placement.bank)
        engine.hosts[f"{placement.group}_{number}"] = placement.hosts
        if placement.washer:
            washer_key = ("washer", placement.size)
            if washer_key not in templates:
                templates[washer_key] = new_object(ctx, f"{name}_washer", washer_mesh(placement.size), engine.root).data
            washer = linked(ctx, f"{name}_washer", templates[washer_key], engine.root)
            engine.add(f"{placement.group}_{number}_washer", washer, "washer", mover, placement.bank)
            engine.hosts[f"{placement.group}_{number}_washer"] = placement.hosts
    return counts


def linked(ctx, name, mesh, parent):
    existing = bpy.data.objects.get(name)
    if existing is not None and existing.data is mesh and existing.parent is parent:
        return existing
    obj = bpy.data.objects.new(name, mesh)
    ctx.scene.collection.objects.link(obj)
    obj.parent = parent
    return obj

