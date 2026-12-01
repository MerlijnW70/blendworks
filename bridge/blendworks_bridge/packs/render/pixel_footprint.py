"""The size of one pixel at a distance from a camera, from its lens, sensor, sensor fit and the render resolution."""

import numpy

HORIZONTAL = "HORIZONTAL"
VERTICAL = "VERTICAL"


def frame_pixels(scene):
    render = scene.render
    scale = render.resolution_percentage / 100.0
    return render.resolution_x * scale, render.resolution_y * scale, render.pixel_aspect_x, render.pixel_aspect_y


def fitted_axis(data, scene):
    width, height, aspect_x, aspect_y = frame_pixels(scene)
    if data.sensor_fit != "AUTO":
        return data.sensor_fit
    return HORIZONTAL if aspect_x * width >= aspect_y * height else VERTICAL


def fitted_pixels(data, scene):
    width, height, aspect_x, aspect_y = frame_pixels(scene)
    return width if fitted_axis(data, scene) == HORIZONTAL else height * aspect_y / aspect_x


def sensor_size(data):
    return data.sensor_height if data.sensor_fit == VERTICAL else data.sensor_width


def footprint(camera, scene=None):
    scene = scene or _active_scene()
    data = camera.data
    pixels = max(fitted_pixels(data, scene), 1e-9)
    if data.type == "ORTHO":
        return 0.0, data.ortho_scale / pixels
    if data.type == "PANO":
        return panorama_angle(data) / pixels, 0.0
    return sensor_size(data) / data.lens / pixels, 0.0


def panorama_angle(data):
    if data.panorama_type == "EQUIRECTANGULAR":
        return abs(data.longitude_max - data.longitude_min)
    return data.fisheye_fov


def pixel_size(camera, distance, scene=None):
    per_depth, constant = footprint(camera, scene)
    return per_depth * distance + constant


def focal_pixels(camera, scene=None):
    per_depth, constant = footprint(camera, scene)
    if per_depth == 0.0:
        raise ValueError(f"{camera.name}: an orthographic camera has no focal length in pixels")
    return 1.0 / per_depth


def distance_for_pixels(camera, size, pixels, scene=None):
    per_depth, constant = footprint(camera, scene)
    if per_depth == 0.0:
        return float("inf") if size / constant >= pixels else 0.0
    return size / (pixels * per_depth)


def detail_ratio(footprint, reference, distances):
    per_depth, constant = footprint
    return (per_depth * reference + constant) / numpy.maximum(per_depth * numpy.asarray(distances, dtype=float) + constant, 1e-12)


def _active_scene():
    import bpy
    return bpy.context.scene
