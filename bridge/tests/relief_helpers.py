import math
import os

import bmesh
import bpy
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from blendworks_bridge.core.topology import manifold_report
from timber_look_helpers import png_pixels, projected

TOP = 0.03
DEPTH = 0.008
CIRCLE = {"shape": "circle", "centre": [0.0, 0.0], "radius": 0.1}
BAND = {"shape": "rect", "corners": [[-0.11, -0.045], [0.11, 0.045]]}
LUMINANCE = numpy.array([0.2126, 0.7152, 0.0722])
WINDOW = 0.004


def panel(bridge, name="panel", y=0.0, finish=True, seed=1):
    bridge.ok("wood_stock", name=name, species="beech", cut="flat_sawn", start=[-0.125, y, 0.015], end=[0.125, y, 0.015], width=0.25, thickness=0.03,
              up=[0, 0, 1], seed=seed)
    if finish:
        bridge.ok("wood_finish", names=[name], finish="oil")
    return name


def field_for(motif):
    return BAND if motif == "frieze" else CIRCLE


def inside(motif, points, margin=0.0):
    points = numpy.asarray(points)
    if motif == "frieze":
        return (numpy.abs(points[:, 0]) < 0.11 - margin) & (numpy.abs(points[:, 1]) < 0.045 - margin)
    return numpy.hypot(points[:, 0], points[:, 1]) < 0.1 - margin


def local_points(name):
    mesh = bpy.data.objects[name].data
    points = numpy.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", points)
    return points.reshape(-1, 3)


def world_points(name):
    obj = bpy.data.objects[name]
    points = local_points(name)
    matrix = numpy.array(obj.matrix_world)
    return points @ matrix[:3, :3].T + matrix[:3, 3]


def face_kinds(name):
    mesh = bpy.data.objects[name].data
    kinds = numpy.zeros(len(mesh.polygons), dtype=numpy.int32)
    if "relief_panel" in mesh.attributes:
        mesh.attributes["relief_panel"].data.foreach_get("value", kinds)
    return kinds


def face_normals(name):
    mesh = bpy.data.objects[name].data
    normals = numpy.empty(len(mesh.polygons) * 3)
    mesh.polygons.foreach_get("normal", normals)
    return normals.reshape(-1, 3)


def soundness(name):
    bm = bmesh.new()
    try:
        bm.from_mesh(bpy.data.objects[name].data)
        report = manifold_report(bm)
        degenerate = sum(1 for face in bm.faces if face.calc_area() < 1e-12)
        return report["manifold"], degenerate
    finally:
        bm.free()


def tree(name):
    obj = bpy.data.objects[name]
    return BVHTree.FromPolygons([obj.matrix_world @ vertex.co for vertex in obj.data.vertices], [tuple(polygon.vertices) for polygon in obj.data.polygons])


def top(name):
    return float(world_points(name)[:, 2].max())


def heights(name, points):
    found = tree(name)
    level = top(name)
    out = []
    for x, y in points:
        location, _, _, _ = found.ray_cast(Vector((x, y, level + 0.05)), Vector((0.0, 0.0, -1.0)), 1.0)
        out.append(location.z - level if location is not None else math.nan)
    return numpy.array(out)


def grid(motif, step=0.002, margin=0.001):
    xs, ys = numpy.meshgrid(numpy.arange(-0.12, 0.12, step), numpy.arange(-0.12, 0.12, step))
    points = numpy.column_stack([xs.ravel(), ys.ravel()])
    return points[inside(motif, points, margin)]


def levels(values, depth=DEPTH):
    ground = numpy.abs(values + depth) < 0.0004
    lower = (values >= -depth + 0.0004) & (values < -depth * 0.5)
    upper = values >= -depth * 0.5
    return [float(share.mean()) for share in (ground, lower, upper)]


def luminance_variances(bridge, name, motif, path):
    bridge.ok("photo_studio", names=[name], view="front", elevation=50.0, fill=0.9, ratio=8.0)
    bridge.ok("render_final", path=path, camera="studio_camera", width=400, height=400, samples=16, device="cpu", preview=False, checks="off")
    pixels = png_pixels(os.path.join(bridge.workspace, path)) @ LUMINANCE
    camera = bpy.data.objects["studio_camera"]
    bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y = pixels.shape[1], pixels.shape[0]
    reach = max(1, int(round(WINDOW / 2.0 * pixels.shape[1] * abs(projected(camera, (0.1, 0.0, TOP))[0] - projected(camera, (-0.1, 0.0, TOP))[0]) / 0.2)))
    summed = numpy.pad(pixels, 1)[:-1, :-1].cumsum(0).cumsum(1)
    xs, ys = numpy.meshgrid(numpy.linspace(-0.115, 0.115, 120), numpy.linspace(-0.115, 0.115, 120))
    points = numpy.column_stack([xs.ravel(), ys.ravel()])
    carved = inside(motif, points, 0.004)
    around = ~inside(motif, points, -0.006)
    samples = []
    for chosen in (carved, around):
        values = []
        for x, y in points[chosen]:
            u, v = projected(camera, (x, y, TOP))
            row, column = min(int(v * pixels.shape[0]), pixels.shape[0] - 1), min(int(u * pixels.shape[1]), pixels.shape[1] - 1)
            top_, bottom = max(row - reach, 0), min(row + reach + 1, pixels.shape[0])
            left, right = max(column - reach, 0), min(column + reach + 1, pixels.shape[1])
            values.append((summed[bottom, right] - summed[top_, right] - summed[bottom, left] + summed[top_, left]) / ((bottom - top_) * (right - left)))
        spread = numpy.column_stack([points[chosen], numpy.ones(int(chosen.sum()))])
        trend = spread @ numpy.linalg.lstsq(spread, numpy.array(values), rcond=None)[0]
        samples.append(float(numpy.var(numpy.array(values) - trend)))
    return samples
