import json
import os

import bpy
import numpy

from ...core.commands.images import write_image
from ...core.errors import bad_args, failed
from ...core.image_header import image_dimensions
from ...core.images import IMAGE_EXTENSIONS, check_size
from ...core.limits import MAX_IMAGE_FILE_BYTES

PHOTO_EXTENSIONS = tuple(extension for extension in IMAGE_EXTENSIONS if extension != ".exr")
LUMINANCE = numpy.array([0.2126, 0.7152, 0.0722])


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
    rgba = pixels.reshape(height, width, 4)[::-1]
    alpha = rgba[:, :, 3:4]
    return numpy.clip(rgba[:, :, :3] * alpha + (1.0 - alpha), 0.0, 1.0)


def as_bytes(rgb):
    return numpy.ascontiguousarray(numpy.round(rgb * 255.0), dtype=numpy.uint8)


def linear_luminance(rgb):
    encoded = rgb.astype(numpy.float64)
    linear = numpy.where(encoded <= 0.04045, encoded / 12.92, ((encoded + 0.055) / 1.055) ** 2.4)
    return linear @ LUMINANCE


def write_png(workspace, path, rgba):
    resolved = workspace.output(path, (".png",))
    os.makedirs(os.path.dirname(resolved), exist_ok=True)
    height, width = rgba.shape[:2]
    image = bpy.data.images.new("segment_output", width, height, alpha=True, float_buffer=True)
    try:
        image.colorspace_settings.name = "Non-Color"
        image.pixels.foreach_set(numpy.ascontiguousarray(rgba[::-1], dtype=numpy.float32).ravel())
        write_image(image, resolved, "PNG", 8, 90, True)
    finally:
        bpy.data.images.remove(image)
    return workspace.relative(resolved)


def mask_rgba(mask):
    rgba = numpy.ones(mask.shape + (4,), dtype=numpy.float32)
    rgba[:, :, :3] = mask[:, :, None]
    return rgba


def cutout_rgba(rgb, alpha):
    return numpy.concatenate([rgb.astype(numpy.float32), alpha[:, :, None].astype(numpy.float32)], axis=2)


def write_json(workspace, path, data):
    resolved = workspace.output(path, (".json",))
    os.makedirs(os.path.dirname(resolved), exist_ok=True)
    with open(resolved, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle)
    return workspace.relative(resolved)
