"""The kind of scene a camera looks at: an interior when geometry closes in around the camera, a landscape when the scene spans open land, else a product."""

import math

import numpy
from mathutils import Vector

INTERIOR = "interior"
LANDSCAPE = "landscape"
PRODUCT = "product"
KINDS = (INTERIOR, LANDSCAPE, PRODUCT)
ROOM_REACH = 30.0
ENCLOSED_SHARE = 0.75
LANDSCAPE_EXTENT = 100.0
GEOMETRY = ("MESH", "CURVE", "SURFACE", "META", "FONT", "CURVES", "POINTCLOUD", "VOLUME")


def directions():
    found = [Vector(axis) for axis in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
    found += [Vector((x, y, z)).normalized() for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    return found


def enclosed_share(scene, depsgraph, origin):
    rays = directions()
    hits = sum(1 for ray in rays if scene.ray_cast(depsgraph, origin, ray, distance=ROOM_REACH)[0])
    return hits / len(rays)


def horizontal_extent(scene):
    lows, highs = [], []
    for obj in scene.objects:
        if obj.type not in GEOMETRY or obj.hide_render:
            continue
        corners = numpy.array([obj.matrix_world @ Vector(corner) for corner in obj.bound_box])
        if not numpy.isfinite(corners).all():
            continue
        lows.append(corners.min(axis=0))
        highs.append(corners.max(axis=0))
    if not lows:
        return 0.0
    span = numpy.max(highs, axis=0) - numpy.min(lows, axis=0)
    return float(math.hypot(span[0], span[1]))


def scene_kind(scene, depsgraph, camera):
    if enclosed_share(scene, depsgraph, camera.matrix_world.translation) >= ENCLOSED_SHARE:
        return INTERIOR
    return LANDSCAPE if horizontal_extent(scene) > LANDSCAPE_EXTENT else PRODUCT
