import os

import bpy
import numpy

BACKGROUND = (0.86, 0.85, 0.82)
WOOD = (0.42, 0.26, 0.12)
PATCHES = numpy.array([(0.18, 0.3, 0.45), (0.25, 0.4, 0.22), (0.85, 0.84, 0.8), (0.55, 0.55, 0.6), (0.12, 0.12, 0.14), (0.7, 0.62, 0.3)])


def canvas(width, height, colour=BACKGROUND):
    return numpy.ones((height, width, 3)) * numpy.asarray(colour)


def grid(pixels):
    height, width = pixels.shape[:2]
    ys, xs = numpy.mgrid[0:height, 0:width]
    return xs + 0.5, ys + 0.5


def paint(pixels, cover, colour):
    cover = numpy.clip(cover, 0.0, 1.0)[:, :, None]
    pixels[:] = pixels * (1.0 - cover) + numpy.asarray(colour) * cover


def turned_cover(pixels, start, end, radius_px):
    xs, ys = grid(pixels)
    start, end = numpy.asarray(start, dtype=float), numpy.asarray(end, dtype=float)
    length = numpy.hypot(*(end - start))
    along = (end - start) / length
    t = (xs - start[0]) * along[0] + (ys - start[1]) * along[1]
    s = numpy.abs(-(xs - start[0]) * along[1] + (ys - start[1]) * along[0])
    share = numpy.clip(t / length, 0.0, 1.0)
    inside_length = numpy.clip(numpy.minimum(t, length - t) + 0.5, 0.0, 1.0)
    return numpy.clip(radius_px(share) - s + 0.5, 0.0, 1.0) * inside_length


def tube_cover(pixels, points, radius):
    xs, ys = grid(pixels)
    nearest = numpy.full(xs.shape, numpy.inf)
    points = numpy.asarray(points, dtype=float)
    for a, b in zip(points, points[1:]):
        segment = b - a
        t = numpy.clip(((xs - a[0]) * segment[0] + (ys - a[1]) * segment[1]) / max(float(segment @ segment), 1e-9), 0.0, 1.0)
        nearest = numpy.minimum(nearest, numpy.hypot(xs - a[0] - t * segment[0], ys - a[1] - t * segment[1]))
    return numpy.clip(radius - nearest + 0.5, 0.0, 1.0)


def polygon_cover(pixels, polygon):
    xs, ys = grid(pixels)
    inside = numpy.zeros(xs.shape, dtype=bool)
    polygon = numpy.asarray(polygon, dtype=float)
    for (x0, y0), (x1, y1) in zip(polygon, numpy.roll(polygon, -1, axis=0)):
        crosses = (y0 > ys) != (y1 > ys)
        x_at = x0 + (ys - y0) * (x1 - x0) / numpy.where(y1 == y0, 1e-9, y1 - y0)
        inside ^= crosses & (xs < x_at)
    return inside.astype(float)


def busy(pixels, seed=3):
    rng = numpy.random.default_rng(seed)
    height, width = pixels.shape[:2]
    for _ in range(40):
        x0, y0 = rng.integers(0, width), rng.integers(0, height)
        w, h = rng.integers(10, width // 2), rng.integers(10, height // 3)
        pixels[y0:y0 + h, x0:x0 + w] = rng.choice(PATCHES)
    pixels += rng.normal(0.0, 0.015, pixels.shape)
    return numpy.clip(pixels, 0.0, 1.0)


def saved(workspace, name, pixels):
    height, width = pixels.shape[:2]
    image = bpy.data.images.new(f"synthetic_{name}", width, height, alpha=False)
    rgba = numpy.ones((height, width, 4), dtype=numpy.float32)
    rgba[:, :, :3] = numpy.clip(pixels[::-1], 0.0, 1.0)
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(rgba.ravel())
    path = os.path.join(workspace, "photos", f"{name}.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    scene = bpy.data.scenes.new("synthetic_photo")
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_management = "OVERRIDE"
    scene.render.image_settings.view_settings.view_transform = "Raw"
    image.save_render(path, scene=scene)
    bpy.data.scenes.remove(scene)
    bpy.data.images.remove(image)
    return f"photos/{name}.png"


def bead_and_cove(share):
    taper = 18.0 + 8.0 * share
    bead = 9.0 * numpy.exp(-((share - 0.3) / 0.018) ** 2)
    cove = -7.0 * numpy.exp(-((share - 0.62) / 0.03) ** 2)
    vase = 6.0 * numpy.exp(-((share - 0.82) / 0.07) ** 2)
    return taper + bead + cove + vase
