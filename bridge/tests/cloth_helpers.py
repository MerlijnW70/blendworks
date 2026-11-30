"""Shared helpers of the cloth tests: points of a cloth, face centres, signed distances, a box table, a drape."""
import bpy
import numpy

from blendworks_bridge.packs.textiles import cloth_parts


def points_of(name):
    obj = bpy.data.objects[name]
    local = numpy.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", local)
    matrix = numpy.array(obj.matrix_world)
    return local.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]


def face_centres(name):
    obj = bpy.data.objects[name]
    points = points_of(name)
    return numpy.array([points[list(polygon.vertices)].mean(axis=0) for polygon in obj.data.polygons])


def signed_distances(collider, points):
    """Signed distance of every point from a collider (negative inside), inside decided by ray crossings."""
    parts = cloth_parts.Parts(cloth_parts.world_parts([bpy.data.objects[collider]], bpy.context.evaluated_depsgraph_get()))
    return numpy.array([parts.nearest(point)[2] for point in points.tolist()])


def table(bridge, name="Table"):
    bridge.ok("add_primitive", type="cube", name=name, size=1.0, location=[0.0, 0.0, 0.5])
    bridge.ok("transform", name=name, scale=[0.5, 0.4, 1.0])
    bridge.ok("apply_transform", name=name, scale=True)


def drape(bridge, name, **extra):
    args = dict(name=name, shape="rectangle", width=0.9, length=0.8, location=[0.0, 0.0, 1.06], colliders=["Table"],
                fabric="cotton", spacing=0.03, seconds=6.0)
    args.update(extra)
    return bridge.ok("cloth_drape", **args)
