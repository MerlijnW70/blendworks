import math

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

THICKNESS = 0.025
STOCK = {"species": "beech", "cut": "flat_sawn", "width": 0.2, "thickness": THICKNESS, "up": [0, 0, 1]}
KNIFE = 65.0
ELEMENTS = [
    {"kind": "border", "motif": "teeth", "start": [-0.13, 0.085], "end": [0.13, 0.085], "width": 0.012, "pitch": 0.012},
    {"kind": "border", "motif": "diamonds", "start": [-0.13, -0.085], "end": [0.13, -0.085], "width": 0.012, "pitch": 0.012},
    {"kind": "border", "motif": "stars", "start": [-0.136, -0.065], "end": [-0.136, 0.065], "width": 0.012, "pitch": 0.012},
    {"kind": "rosette", "style": "star", "centre": [-0.083, 0.0], "radius": 0.04, "points": 16},
    {"kind": "rosette", "style": "compass", "centre": [0.0, 0.0], "radius": 0.04, "points": 24, "rings": 2},
    {"kind": "rosette", "style": "swirl", "centre": [0.083, 0.0], "radius": 0.04, "points": 12},
    {"kind": "chip", "corners": [[0.128, -0.008], [0.14186, 0.0], [0.128, 0.008]]},
]
CHIP_COUNTS = [2 * 21 - 1, 2 * 21 + 2 * 20, 4 * 10 + 2 * 9, 3 * 16, 2 * 2 * 24, 12, 1]
LUMINANCE = np.array([0.2126, 0.7152, 0.0722])


def board(bridge, name, y=0.0, length=0.3, seed=1, finish="oil"):
    bridge.ok("wood_stock", name=name, start=[-length / 2.0, y, THICKNESS / 2.0], end=[length / 2.0, y, THICKNESS / 2.0], seed=seed, **STOCK)
    if finish:
        bridge.ok("wood_finish", names=[name], finish=finish)
    return bpy.data.objects[name]


def carve(bridge, name, elements=None, **args):
    return bridge.ok("wood_chip_carve", name=name, elements=elements or ELEMENTS, hand=args.pop("hand", 0.0), **args)


def points(name):
    obj = bpy.data.objects[name]
    return np.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def faces(name):
    obj = bpy.data.objects[name]
    co = points(name)
    turn = obj.matrix_world.to_3x3()
    found = []
    for polygon in obj.data.polygons:
        normal = np.array(tuple((turn @ polygon.normal).normalized()))
        found.append({"index": polygon.index, "verts": list(polygon.vertices), "normal": normal, "centre": co[list(polygon.vertices)].mean(axis=0),
                      "area": polygon.area})
    return found, co


def walls(name, within=(0.145, 0.093)):
    found, co = faces(name)
    chosen = [face for face in found if abs(face["centre"][0]) < within[0] and abs(face["centre"][1]) < within[1] and 0.1 < face["normal"][2] < 0.95]
    return chosen, co


def top_faces(name):
    found, co = faces(name)
    return [face for face in found if face["normal"][2] > 0.9999], co


def polar(normal):
    return math.degrees(math.acos(max(-1.0, min(1.0, normal[2]))))


def by_apex(chosen, co):
    groups = {}
    for face in chosen:
        lowest = min(face["verts"], key=lambda index: co[index, 2])
        groups.setdefault(lowest, []).append(face)
    return groups


def components(chosen):
    owner = {}
    groups = []
    for face in chosen:
        linked = {owner[vert] for vert in face["verts"] if vert in owner}
        merged = [face] + [entry for index in linked for entry in groups[index]]
        for index in linked:
            groups[index] = []
        groups.append(merged)
        for entry in merged:
            for vert in entry["verts"]:
                owner[vert] = len(groups) - 1
    return [group for group in groups if group]


def near(face, centre, radius):
    return math.dist(face["centre"][:2], centre) < radius


def angle_between(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))))))


def two_sides(group):
    normals = np.array([face["normal"][:2] for face in group])
    axis = normals[np.argmax(np.linalg.norm(normals[:, None, :] - normals[None, :, :], axis=2).max(axis=1))]
    side = normals @ axis > 0.0
    return [face for face, keep in zip(group, side) if keep], [face for face, keep in zip(group, side) if not keep]


def mean_normal(group):
    total = sum(face["normal"] * face["area"] for face in group)
    return total / np.linalg.norm(total)


def projected(camera, point):
    view = world_to_camera_view(bpy.context.scene, camera, Vector(point))
    return view.x, 1.0 - view.y


def png_pixels(path):
    image = bpy.data.images.load(path, check_existing=False)
    width, height = image.size
    values = np.array(image.pixels[:], dtype=float).reshape(height, width, 4)[::-1, :, :3]
    bpy.data.images.remove(image)
    return values


def luminance_at(pixels, camera, point):
    u, v = projected(camera, point)
    row, column = int(v * pixels.shape[0]), int(u * pixels.shape[1])
    return float(pixels[row - 1:row + 2, column - 1:column + 2].reshape(-1, 3).mean(axis=0) @ LUMINANCE)


def facing_luminance(pixels, camera, group, co):
    seen = {}
    for face in group:
        quadrant = int(((math.degrees(math.atan2(face["normal"][1], face["normal"][0])) + 45.0) % 360.0) // 90.0)
        inset = co[face["verts"]].mean(axis=0)
        seen.setdefault(quadrant, []).append(luminance_at(pixels, camera, inset))
    return {quadrant: float(np.mean(values)) for quadrant, values in seen.items()}
