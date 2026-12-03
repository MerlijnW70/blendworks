import json
import math
import random

import bpy
import numpy
from mathutils import Vector

from ...core.meshdata import MeshData
from ..materials.uvlayout import pack_islands
from .wood_grain import FRAME_PROPERTY, board_tone, grain_basis, write_grain
from .wood_bark_shader import LOOK_PROPERTY, bark_scan, bark_shader, relief_attribute
from .wood_log import clamp_to_bound

BARK_PROPERTY = "wood_bark"
WEDGE_PROPERTY = "wood_wedge"
HARDWARE_PROPERTY = "wood_hardware"
COMPANIONS = (BARK_PROPERTY, WEDGE_PROPERTY, HARDWARE_PROPERTY)
BARK_STATES = ("kept", "loose", "none")
LOOSE_GAP = 0.0012
FISSURE_SHARE = 0.35
FISSURE_SOURCE = "the dead outer bark cannot stretch as the stem grows, so it splits into fissures along the grain about as far apart as the species' plates are wide (estimate)"
LOOSE_SOURCE = "bark on a felled log dries and shrinks away from the wood, leaving a gap and lifting at the edges within a year or two (estimate, chairmakers' reports of bark-edge stools)"
BARK = {
    "elm": {"share": 0.1, "spacing": 0.018, "depth": 0.8, "color": [0.15, 0.12, 0.095], "lenticels": 0.0},
    "ash": {"share": 0.07, "spacing": 0.012, "depth": 0.6, "color": [0.19, 0.175, 0.15], "lenticels": 0.0},
    "oak": {"share": 0.11, "spacing": 0.02, "depth": 0.85, "color": [0.17, 0.145, 0.12], "lenticels": 0.0},
    "white_oak": {"share": 0.1, "spacing": 0.025, "depth": 0.6, "color": [0.2, 0.19, 0.17], "lenticels": 0.0},
    "beech": {"share": 0.03, "spacing": 0.06, "depth": 0.05, "color": [0.3, 0.3, 0.28], "lenticels": 0.0},
    "maple": {"share": 0.05, "spacing": 0.015, "depth": 0.45, "color": [0.18, 0.16, 0.14], "lenticels": 0.0},
    "hickory": {"share": 0.08, "spacing": 0.03, "depth": 0.7, "color": [0.18, 0.17, 0.15], "lenticels": 0.0},
    "walnut": {"share": 0.09, "spacing": 0.014, "depth": 0.75, "color": [0.08, 0.065, 0.055], "lenticels": 0.0},
    "pine": {"share": 0.08, "spacing": 0.035, "depth": 0.7, "color": [0.17, 0.1, 0.065], "lenticels": 0.0},
    "spruce": {"share": 0.04, "spacing": 0.03, "depth": 0.3, "color": [0.16, 0.1, 0.07], "lenticels": 0.0},
    "poplar": {"share": 0.07, "spacing": 0.02, "depth": 0.6, "color": [0.22, 0.21, 0.18], "lenticels": 0.2},
    "cherry": {"share": 0.04, "spacing": 0.03, "depth": 0.25, "color": [0.1, 0.065, 0.055], "lenticels": 0.8},
    "birch": {"share": 0.03, "spacing": 0.05, "depth": 0.15, "color": [0.7, 0.68, 0.63], "lenticels": 1.0},
    "mahogany": {"share": 0.06, "spacing": 0.03, "depth": 0.4, "color": [0.15, 0.1, 0.08], "lenticels": 0.0},
}
BARK_SOURCE = ("bark thickness as a share of the stem radius and the bark's look per species are estimates after field descriptions: deep furrows on oak, elm and walnut, "
               "diamond ridges on ash, smooth grey beech, white birch and dark cherry with lenticels (Husch, Beers and Kershaw, Forest Mensuration, 2003, for bark factors; "
               "species descriptions in standard dendrology keys)")


def bark_of(species_name):
    return BARK.get(species_name, BARK["oak"])


def fissure_relief(verts, frame, spacing, depth, seed):
    coords, _, _, _ = grain_basis(numpy.array([tuple(v) for v in verts], dtype=float), frame)
    along, u, v = coords[:, 0], coords[:, 1], coords[:, 2]
    radius = max(frame["log"]["radius"], 1e-3)
    arc = numpy.arctan2(v, u) * radius
    rng = random.Random(f"fissures:{seed}")
    count = max(3, int(math.tau * radius / spacing))
    relief = numpy.ones(len(verts))
    for k in range(count):
        centre = (k + rng.uniform(-0.3, 0.3)) * math.tau * radius / count - math.pi * radius
        drift = rng.uniform(0.2, 0.6) * spacing * numpy.sin(along * rng.uniform(4.0, 12.0) + rng.uniform(0.0, math.tau))
        width = spacing * rng.uniform(0.12, 0.25)
        offset = numpy.mod(arc - centre - drift + math.pi * radius, math.tau * radius) - math.pi * radius
        relief = numpy.minimum(relief, 1.0 - depth * FISSURE_SHARE * numpy.exp(-(offset / width) ** 2))
    return relief


def shell(verts, faces, live, outward, thickness, gap, relief=None):
    region = [face for face in faces if all(live[index] for index in face)]
    data = MeshData()
    data.relief = []
    if not region:
        return data
    used = sorted({index for face in region for index in face})
    inner, outer = {}, {}
    for index in used:
        base = numpy.asarray(verts[index], dtype=float) + outward[index] * gap
        inner[index] = data.vertex(base)
        data.relief.append(0.0)
        height = 1.0 if relief is None else float(relief[index])
        outer[index] = data.vertex(base + outward[index] * thickness * height)
        data.relief.append(height)
    edges = {}
    for face in region:
        data.face([outer[index] for index in face], island=0)
        data.face([inner[index] for index in reversed(face)], island=1)
        for a, b in zip(face, face[1:] + face[:1]):
            edges[(a, b)] = edges.get((a, b), 0) + 1
    for (a, b) in edges:
        if (b, a) not in edges:
            data.face([inner[a], inner[b], outer[b], outer[a]], island=2)
    return data


def bark_material(species_name, axis, root=None):
    scan = bark_scan(root, species_name)
    name = f"bark_{species_name}_{axis}" + (f"_{scan['id']}" if scan else "")
    if name not in bpy.data.materials:
        bark_shader(bpy.data.materials.new(name), bark_of(species_name), axis, scan)
    return bpy.data.materials[name]


def made_bark(material):
    return material is not None and LOOK_PROPERTY in material


def grain_axis(frame):
    path = numpy.asarray(frame["path"], dtype=float)
    direction = numpy.abs(path[-1] - path[0])
    return "xyz"[int(numpy.argmax(direction))]


def remove_bark(obj):
    name = obj.get(BARK_PROPERTY)
    if name and name in bpy.data.objects:
        mesh = bpy.data.objects[name].data
        bpy.data.objects.remove(bpy.data.objects[name], do_unlink=True)
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)
    if BARK_PROPERTY in obj:
        del obj[BARK_PROPERTY]


def sync_bark(obj, data, frame):
    remove_bark(obj)
    log = frame.get("log")
    live = getattr(data, "live", None)
    if not log or log["bark"] == "none" or live is None or not numpy.any(live):
        return None
    gap = LOOSE_GAP if log["bark"] == "loose" else 0.0
    look = bark_of(frame["species"])
    relief = fissure_relief(data.verts, frame, look["spacing"], look["depth"], frame["section"].get("seed", 0))
    bark = shell(data.verts, [list(face) for face in data.faces], live, data.outward, log["bark_thickness"], gap, relief)
    if not bark.faces:
        return None
    bark.verts = [Vector(point) for point in clamp_to_bound([tuple(v) for v in bark.verts], frame)]
    pack_islands(bark)
    mesh = bpy.data.meshes.new(f"{obj.name}_bark")
    bark.to_mesh(mesh)
    part = bpy.data.objects.new(f"{obj.name}_bark", mesh)
    for collection in obj.users_collection:
        collection.objects.link(part)
    part.matrix_world = obj.matrix_world.copy()
    own = dict(frame, bark_of=obj.name)
    own.pop("log", None)
    part[FRAME_PROPERTY] = json.dumps(own)
    part["wood_piece"] = frame["piece"]
    part["wood_tone"] = board_tone(frame)
    write_grain(part)
    relief_attribute(mesh, bark.relief)
    mesh.shade_smooth()
    mesh.materials.append(bark_material(frame["species"], grain_axis(frame)))
    obj[BARK_PROPERTY] = part.name
    return part


def with_bark(objects):
    out, seen = [], set()
    for obj in objects:
        names = [name for key in COMPANIONS for name in str(obj.get(key, "")).split(";") if name]
        for part in [obj] + [bpy.data.objects[name] for name in names if name in bpy.data.objects]:
            if part.name not in seen:
                seen.add(part.name)
                out.append(part)
    return out
