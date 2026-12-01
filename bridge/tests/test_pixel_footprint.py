import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

from harness import close, run

from blendworks_bridge.packs.render import pixel_footprint


def camera(lens=50.0, sensor=36.0, fit="AUTO", width=1920, height=1080, percentage=100, kind="PERSP", ortho_scale=6.0):
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = width, height, percentage
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1.0
    data = bpy.data.cameras.new("Lens")
    data.type, data.lens, data.sensor_width, data.sensor_height, data.sensor_fit, data.ortho_scale = kind, lens, sensor, 24.0, fit, ortho_scale
    obj = bpy.data.objects.new("Lens", data)
    scene.collection.objects.link(obj)
    scene.camera = obj
    bpy.context.view_layer.update()
    return obj


def projected_pixel(obj, distance):
    scene = bpy.context.scene
    size = pixel_footprint.pixel_size(obj, distance, scene)
    width = scene.render.resolution_x * scene.render.resolution_percentage / 100.0
    at = world_to_camera_view(scene, obj, Vector((0.0, 0.0, -distance)))
    beside = world_to_camera_view(scene, obj, Vector((size, 0.0, -distance)))
    return (beside.x - at.x) * width


def test_a_pixel_at_ten_metres_through_a_fifty_millimetre_lens(bridge):
    obj = camera()
    close(pixel_footprint.pixel_size(obj, 10.0), 10.0 * 36.0 / 50.0 / 1920.0, 1e-12)
    close(pixel_footprint.focal_pixels(obj), 50.0 / 36.0 * 1920.0, 1e-9)
    close(pixel_footprint.distance_for_pixels(obj, 0.375, 100.0), 10.0, 1e-9)


def test_the_size_follows_the_sensor_fit_and_the_resolution_scale(bridge):
    close(pixel_footprint.pixel_size(camera(fit="VERTICAL"), 4.0), 4.0 * 24.0 / 50.0 / 1080.0, 1e-12)
    close(pixel_footprint.pixel_size(camera(width=1080, height=1920), 4.0), 4.0 * 36.0 / 50.0 / 1920.0, 1e-12)
    close(pixel_footprint.pixel_size(camera(percentage=50), 4.0), 4.0 * 36.0 / 50.0 / 960.0, 1e-12)
    close(pixel_footprint.pixel_size(camera(kind="ORTHO"), 4.0), 6.0 / 1920.0, 1e-12)
    close(pixel_footprint.pixel_size(camera(kind="ORTHO"), 400.0), 6.0 / 1920.0, 1e-12)


def test_one_pixel_size_projects_to_one_pixel_in_blender(bridge):
    for setup in ({}, {"fit": "VERTICAL"}, {"width": 600, "height": 900}, {"percentage": 25}, {"kind": "ORTHO"}, {"lens": 18.0, "width": 320, "height": 180}):
        obj = camera(**setup)
        obj.location = (0.0, 0.0, 0.0)
        bpy.context.view_layer.update()
        for distance in (0.5, 7.0, 300.0):
            close(projected_pixel(obj, distance), 1.0, 1e-4)


run(globals())
