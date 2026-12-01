"""Per-frame camera ground truth next to a render, and the lens stage a render goes through: overscan and the lens."""

import json

import numpy

from . import camera_device
from .camera_lens import Lens

OPENCV_FROM_BLENDER = numpy.diag([1.0, -1.0, -1.0])


def prepare(scope, scene, camera, width, height):
    lens = Lens(camera_device.read(camera), width, height)
    if lens.overscan > 1.0:
        rendered_width, rendered_height = lens.rendered_size()
        scale = rendered_width / width
        data = camera.data
        scope.keep(data, "sensor_width", "sensor_height", "shift_x", "shift_y")
        data.sensor_width *= scale
        data.sensor_height *= scale
        data.shift_x /= scale
        data.shift_y /= scale
        scene.render.resolution_x, scene.render.resolution_y = rendered_width, rendered_height
    return lens


def intrinsics(device, lens, width, height):
    longest = max(width, height)
    focal_pixels = device["focal_length"] / lens.pixel_mm
    report = {
        "fx": focal_pixels,
        "fy": focal_pixels,
        "cx": 0.5 * width - device["shift"][0] * longest,
        "cy": 0.5 * height + device["shift"][1] * longest,
        "focal_length_mm": device["focal_length"],
        "sensor_width_mm": device["sensor_width"],
        "sensor_height_mm": device["sensor_height"],
        "sensor_fit": device["sensor_fit"],
        "pixel_size_mm": lens.pixel_mm,
        "vignetting": "cos4" if lens.vignetting else None,
        "distortion": None,
    }
    if lens.terms is not None:
        k1, k2, k3, p1, p2 = lens.terms
        report["distortion"] = {"model": "brown_conrady", "k1": k1, "k2": k2, "k3": k3, "p1": p1, "p2": p2, "radius_unit_pixels": lens.half,
                                "profile": device["lens_profile"]}
    return report


def extrinsics(camera):
    matrix = numpy.array(camera.matrix_world)
    rotation = matrix[:3, :3] / numpy.linalg.norm(matrix[:3, :3], axis=0)
    world_to_camera = OPENCV_FROM_BLENDER @ rotation.T
    return {
        "camera_to_world": matrix.tolist(),
        "convention": "camera_to_world: Blender camera axes (x right, y up, looking down -z); rotation and translation: OpenCV world to camera (x right, y down, z forward)",
        "rotation": world_to_camera.tolist(),
        "translation": (-world_to_camera @ matrix[:3, 3]).tolist(),
    }


def truth(scene, camera, lens, width, height, exposure):
    device = camera_device.read(camera)
    return {
        "frame": scene.frame_current,
        "width": width,
        "height": height,
        "intrinsics": intrinsics(device, lens, width, height),
        "extrinsics": extrinsics(camera),
        "exposure": {"ev100": exposure.get("ev100"), "exposure": exposure.get("exposure"), "mode": exposure.get("mode"),
                     "fstop": device["fstop"], "shutter": exposure.get("shutter", device["shutter"]), "iso": exposure.get("iso", device["iso"])},
        "depth_of_field": {"use": device["depth_of_field"], "fstop": device["fstop"], "focus_distance": device["focus_distance"],
                           "blades": device["blades"], "blade_rotation": device["blade_rotation"]},
        "clip": [float(camera.data.clip_start), float(camera.data.clip_end)],
    }


def write(path, report):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=1, sort_keys=True)
