"""The camera device: the physical parameters a camera object carries, read and written in one place."""

import json
import math

PROPERTY = "blendworks_device"
DEFAULT_SHUTTER = 1.0 / 125.0
DEFAULT_ISO = 100.0
STORED = {"shutter": DEFAULT_SHUTTER, "iso": DEFAULT_ISO, "lens_profile": None, "vignetting": False, "distortion": False}


def stored(data):
    saved = data.get(PROPERTY)
    found = dict(STORED)
    if saved:
        found.update(json.loads(saved))
    return found


def store(data, **values):
    unknown = set(values) - set(STORED)
    if unknown:
        raise KeyError(f"not device fields: {sorted(unknown)}")
    found = stored(data)
    found.update(values)
    data[PROPERTY] = json.dumps(found, sort_keys=True)
    return found


def focus_distance(camera):
    dof = camera.data.dof
    if dof.focus_object is None:
        return float(dof.focus_distance)
    axis = camera.matrix_world.to_3x3().col[2]
    offset = dof.focus_object.matrix_world.translation - camera.matrix_world.translation
    return max(-offset.dot(axis.normalized()), 0.0)


def read(camera):
    data = camera.data
    dof = data.dof
    extra = stored(data)
    return {
        "type": data.type.lower(),
        "sensor_width": float(data.sensor_width),
        "sensor_height": float(data.sensor_height),
        "sensor_fit": data.sensor_fit.lower(),
        "focal_length": float(data.lens),
        "shift": [float(data.shift_x), float(data.shift_y)],
        "fstop": float(dof.aperture_fstop),
        "blades": int(dof.aperture_blades),
        "blade_rotation": math.degrees(dof.aperture_rotation),
        "depth_of_field": bool(dof.use_dof),
        "focus_distance": focus_distance(camera),
        "shutter": float(extra["shutter"]),
        "iso": float(extra["iso"]),
        "lens_profile": extra["lens_profile"],
        "vignetting": bool(extra["vignetting"]),
        "distortion": bool(extra["distortion"]),
    }


def sensor_width(camera, default):
    return float(camera.data.sensor_width) if camera is not None and camera.type == "CAMERA" else default
