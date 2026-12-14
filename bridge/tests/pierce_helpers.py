import json
import math
import os

import bpy
import numpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

SIDE = 0.30
THICK = 0.02


def panel(bridge, name, x=0.0, z=0.2, seed=3, cut="flat_sawn", up=(0.0, -1.0, 0.0), thickness=THICK):
    bridge.ok("wood_stock", name=name, species="oak", cut=cut, start=[x - SIDE / 2.0, 0.0, z], end=[x + SIDE / 2.0, 0.0, z], width=SIDE, thickness=thickness, up=list(up), seed=seed)
    return bpy.data.objects[name]


def face_basis(obj):
    frame = json.loads(obj["wood_frame"])
    start, end = (obj.matrix_world @ Vector(point) for point in (frame["path"][0], frame["path"][-1]))
    tangent = (end - start).normalized()
    up = obj.matrix_world.to_3x3() @ Vector(frame["up"])
    normal = (up - tangent * up.dot(tangent)).normalized()
    side = normal.cross(tangent)
    return (start + end) / 2.0, tangent, side, normal


def face_points(obj):
    centre, tangent, side, normal = face_basis(obj)
    world = numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices]) - numpy.array(centre)
    return numpy.stack([world @ numpy.array(tangent), world @ numpy.array(side), world @ numpy.array(normal)], axis=1)


def face_normals(obj):
    _, tangent, side, normal = face_basis(obj)
    rotation = obj.matrix_world.to_3x3()
    normals = numpy.array([tuple((rotation @ polygon.normal).normalized()) for polygon in obj.data.polygons])
    return numpy.stack([normals @ numpy.array(tangent), normals @ numpy.array(side), normals @ numpy.array(normal)], axis=1)


def section_area(obj, level):
    points = face_points(obj)
    normals = face_normals(obj)
    total = 0.0
    for polygon, normal in zip(obj.data.polygons, normals):
        corners = points[list(polygon.vertices)]
        cut = []
        for a, b in zip(corners, numpy.roll(corners, -1, axis=0)):
            if (a[2] >= level) != (b[2] >= level):
                cut.append(a[:2] + (b[:2] - a[:2]) * (level - a[2]) / (b[2] - a[2]))
        if len(cut) != 2:
            continue
        p, q = cut
        travel = q - p
        if travel[1] * normal[0] - travel[0] * normal[1] < 0.0:
            p, q = q, p
        total += 0.5 * (p[0] * q[1] - q[0] * p[1])
    return total


def opening_area(pierced, twin, level=0.0):
    return section_area(twin, level) - section_area(pierced, level)


def outline_distance(points, polygon):
    starts, ends = polygon, numpy.roll(polygon, -1, axis=0)
    span = ends - starts
    share = numpy.clip(((points[:, None, :] - starts[None]) * span[None]).sum(axis=2) / (span * span).sum(axis=1)[None], 0.0, 1.0)
    feet = starts[None] + share[:, :, None] * span[None]
    return numpy.linalg.norm(points[:, None, :] - feet, axis=2).min(axis=1)


def attribute(name, key):
    data = bpy.data.objects[name].data.attributes[key].data
    if hasattr(data[0], "vector"):
        return numpy.array([tuple(item.vector) for item in data])
    return numpy.array([item.value for item in data])


def png(path):
    image = bpy.data.images.load(path, check_existing=False)
    width, height = image.size
    values = numpy.array(image.pixels[:], dtype=float).reshape(height, width, 4)[::-1, :, :3]
    bpy.data.images.remove(image)
    return values


def colour(hex_text):
    display = numpy.array([int(hex_text[k:k + 2], 16) / 255.0 for k in (1, 3, 5)])
    return numpy.where(display <= 0.04045, display / 12.92, ((display + 0.055) / 1.055) ** 2.4)


def pixel_box(camera, obj, inset, size):
    centre, tangent, side, _ = face_basis(obj)
    corners = []
    scene = bpy.context.scene
    for a in (-1.0, 1.0):
        for b in (-1.0, 1.0):
            view = world_to_camera_view(scene, camera, centre + tangent * (a * SIDE / 2.0 * inset) + side * (b * SIDE / 2.0 * inset))
            corners.append((view.x * size[0], (1.0 - view.y) * size[1]))
    corners = numpy.array(corners)
    span = corners.max(axis=0) - corners.min(axis=0)
    return corners.min(axis=0), corners.max(axis=0), (span[0] / (SIDE * inset)) * (span[1] / (SIDE * inset))


def see_through(bridge, result, camera, panels, size):
    legend = result["passes"]["object_id"]["objects"]
    pixels = png(os.path.join(bridge.workspace, result["passes"]["object_id"]["path"]))
    backdrop = [colour(entry["color"]) for name, entry in legend.items() if name not in panels]
    behind = numpy.zeros(pixels.shape[:2], dtype=bool)
    for tint in backdrop:
        behind |= numpy.abs(pixels - tint).max(axis=2) < 0.02
    found = {}
    for name in panels:
        low, high, per_square_metre = pixel_box(camera, bpy.data.objects[name], 0.97, size)
        rows = slice(int(math.ceil(low[1])), int(math.floor(high[1])))
        columns = slice(int(math.ceil(low[0])), int(math.floor(high[0])))
        found[name] = float(behind[rows, columns].sum()) / per_square_metre
    return found
