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
RAY_STEP_EPS = 1e-3
MAX_RAY_STEPS = 16
GEOMETRY = ("MESH", "CURVE", "SURFACE", "META", "FONT", "CURVES", "POINTCLOUD", "VOLUME")


def directions():
    found = [Vector(axis) for axis in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
    found += [Vector((x, y, z)).normalized() for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    return found


def _material_is_volume_only(material):
    if not material.use_nodes or material.node_tree is None:
        return False
    outputs = [node for node in material.node_tree.nodes if node.bl_idname == "ShaderNodeOutputMaterial"]
    return bool(outputs) and all(
        node.inputs["Volume"].is_linked and not node.inputs["Surface"].is_linked
        for node in outputs
    )


def is_volume_only(obj):
    if obj.type == "VOLUME":
        return True
    if obj.type != "MESH":
        return False
    materials = [slot.material for slot in obj.material_slots if slot.material is not None]
    return bool(materials) and all(_material_is_volume_only(material) for material in materials)


def _ray_hits_surface(scene, depsgraph, origin, ray):
    start = origin
    remaining = ROOM_REACH
    for _ in range(MAX_RAY_STEPS):
        hit, location, _normal, _index, obj, _matrix = scene.ray_cast(depsgraph, start, ray, distance=remaining)
        if not hit:
            return False
        if not is_volume_only(obj):
            return True
        start = location + ray * RAY_STEP_EPS
        remaining = ROOM_REACH - (start - origin).length
        if remaining <= 0.0:
            return False
    return False


def enclosed_share(scene, depsgraph, origin):
    rays = directions()
    hits = sum(1 for ray in rays if _ray_hits_surface(scene, depsgraph, origin, ray))
    return hits / len(rays)


def horizontal_extent(scene):
    lows, highs = [], []
    for obj in scene.objects:
        if obj.type not in GEOMETRY or obj.hide_render or is_volume_only(obj):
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
