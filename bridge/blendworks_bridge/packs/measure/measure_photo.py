import os

import bpy
import numpy

from ...core.commands.images import write_image
from ...core.errors import bad_args, failed
from ...core.image_header import image_dimensions
from ...core.images import IMAGE_EXTENSIONS, check_size
from ...core.limits import MAX_IMAGE_FILE_BYTES
from .limits_measure import LEAST_CROP, MOST_CROP_PIXELS

PHOTO_EXTENSIONS = tuple(extension for extension in IMAGE_EXTENSIONS if extension != ".exr")
OVERLAY_EXTENSIONS = (".png",)


def read_photo(workspace, path):
    resolved = workspace.existing(path, PHOTO_EXTENSIONS)
    if os.path.getsize(resolved) > MAX_IMAGE_FILE_BYTES:
        raise bad_args(f"{path} is larger than {MAX_IMAGE_FILE_BYTES} bytes")
    width, height = image_dimensions(resolved)
    check_size(width, height, path)
    image = bpy.data.images.load(resolved, check_existing=False)
    try:
        image.colorspace_settings.name = "Non-Color"
        width, height = image.size
        if width == 0 or height == 0:
            raise failed(f"Blender could not read {path}")
        pixels = numpy.empty(width * height * 4, dtype=numpy.float32)
        image.pixels.foreach_get(pixels)
    finally:
        bpy.data.images.remove(image)
    return numpy.ascontiguousarray(pixels.reshape(height, width, 4)[::-1, :, :3], dtype=numpy.float64)


def checked_crop(crop, photo, path):
    height, width = photo.shape[:2]
    x0, y0, x1, y1 = (int(round(value)) for value in crop)
    x0, x1 = sorted((max(0, x0), min(width, x1)))
    y0, y1 = sorted((max(0, y0), min(height, y1)))
    if min(x1 - x0, y1 - y0) < LEAST_CROP:
        raise bad_args(f"the crop {list(crop)} leaves {x1 - x0}x{y1 - y0} px of the {width}x{height} px photograph {path}; give [x0, y0, x1, y1] in pixels from its top left, at least {LEAST_CROP} px each way")
    if (x1 - x0) * (y1 - y0) > MOST_CROP_PIXELS:
        raise bad_args(f"the crop holds {(x1 - x0) * (y1 - y0)} px; crop the part more tightly (at most {MOST_CROP_PIXELS} px)")
    return x0, y0, x1, y1


def save_overlay(workspace, path, pixels):
    resolved = workspace.output(path, OVERLAY_EXTENSIONS)
    height, width = pixels.shape[:2]
    image = bpy.data.images.new("measure_overlay", width, height, alpha=False, float_buffer=True)
    try:
        image.colorspace_settings.name = "Non-Color"
        rgba = numpy.ones((height, width, 4), dtype=numpy.float32)
        rgba[:, :, :3] = numpy.clip(pixels[::-1], 0.0, 1.0)
        image.pixels.foreach_set(rgba.ravel())
        write_image(image, resolved, "PNG", 8, 90, True)
    finally:
        bpy.data.images.remove(image)
    return workspace.relative(resolved)
