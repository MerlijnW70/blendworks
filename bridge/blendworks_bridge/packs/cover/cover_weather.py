import bpy
import numpy

from ...core.mesh_points import write_point_attribute
from ..modelling.instance_nodes import STRAW, write_attribute
from .cover_water import WATER_INPUTS, site_drought
from .meadow_fields import PREFIX, PRESENCE, WATER_HEIGHT_SPAN, read_attribute

DEAD_PROPERTY = "gc_standing_dead"
WATER_PREFIX = "gc_water_"
WORLD_COMMANDS = ("weather", "sky", "phenology")


def stored(mesh, prefix):
    count = len(mesh.vertices)
    found = {name: read_attribute(mesh, prefix + name, count) for name in WATER_INPUTS}
    return None if any(value is None for value in found.values()) else found


def refresh_ground(obj, scene):
    values = stored(obj.data, PREFIX)
    if values is None or obj.data.attributes.get(PRESENCE) is None:
        return
    write_point_attribute(obj.data, PREFIX + "drought", site_drought(scene, values, WATER_HEIGHT_SPAN))
    obj.data.update()


def refresh_cover(obj, scene):
    values = stored(obj.data, WATER_PREFIX)
    rest = read_attribute(obj.data, WATER_PREFIX + "rest", len(obj.data.vertices))
    if values is None or rest is None or DEAD_PROPERTY not in obj:
        return
    dryness = numpy.clip(rest + site_drought(scene, values, WATER_HEIGHT_SPAN), 0.0, 1.0)
    straw = numpy.clip(dryness * (1.0 + obj[DEAD_PROPERTY]), 0.0, 1.0)
    obj.data.attributes[STRAW].data.foreach_set("value", straw.astype(numpy.float32))
    obj.data.update()


def keep_water(obj, placed, dead):
    if placed.water is None or len(obj.data.vertices) != len(placed):
        return
    for field, values in placed.water.items():
        write_attribute(obj.data, WATER_PREFIX + field, "FLOAT", numpy.asarray(values, dtype=numpy.float32))
    obj[DEAD_PROPERTY] = float(dead)
    obj.data.update()


def refresh_water(command, result, context):
    if command.name not in WORLD_COMMANDS:
        return
    scene = bpy.context.scene
    for obj in scene.objects:
        if obj.type == "MESH":
            refresh_ground(obj, scene)
            refresh_cover(obj, scene)
