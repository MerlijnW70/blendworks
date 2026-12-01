"""Lens character from optics: cos^4 natural vignetting of the real field angle and Brown-Conrady distortion as a projection."""

import json
import math
from pathlib import Path

import numpy

from ...core.errors import bad_args

PROFILES = json.loads((Path(__file__).with_name("lens_profiles.json")).read_text(encoding="utf-8"))
FULL_FRAME_WIDTH = 36.0
NEWTON_STEPS = 12
MOST_OVERSCAN = 2.0


def profile(name):
    if name is None:
        return PROFILES["ideal"]
    if name not in PROFILES:
        raise bad_args(f"unknown lens profile {name}; choose one of {', '.join(PROFILES)}")
    return PROFILES[name]


def coefficients(distortion, focal_length, sensor_width):
    equivalent = focal_length * FULL_FRAME_WIDTH / sensor_width
    focal = min(max(equivalent / distortion["crop_factor"], distortion["focal"][0]), distortion["focal"][-1])
    radial = [float(numpy.interp(focal, distortion["focal"], distortion[key])) for key in ("k1", "k2", "k3")]
    return radial + [float(distortion["p1"]), float(distortion["p2"])]


def distort(x, y, terms):
    k1, k2, k3, p1, p2 = terms
    r2 = x * x + y * y
    radial = 1.0 + k1 * r2 + k2 * r2 * r2 + k3 * r2 * r2 * r2
    return (x * radial + 2.0 * p1 * x * y + p2 * (r2 + 2.0 * x * x),
            y * radial + p1 * (r2 + 2.0 * y * y) + 2.0 * p2 * x * y)


def undistort(xd, yd, terms):
    x, y = numpy.array(xd, dtype=float), numpy.array(yd, dtype=float)
    for _ in range(NEWTON_STEPS):
        fx, fy = distort(x, y, terms)
        step = 1e-6
        ax, ay = distort(x + step, y, terms)
        bx, by = distort(x, y + step, terms)
        j11, j21, j12, j22 = (ax - fx) / step, (ay - fy) / step, (bx - fx) / step, (by - fy) / step
        det = j11 * j22 - j12 * j21
        ex, ey = fx - xd, fy - yd
        x = x - (j22 * ex - j12 * ey) / det
        y = y - (j11 * ey - j21 * ex) / det
    return x, y


class Lens:
    def __init__(self, device, width, height):
        self.width, self.height = width, height
        chosen = profile(device["lens_profile"])
        self.vignetting = device["vignetting"]
        self.terms = coefficients(chosen["distortion"], device["focal_length"], device["sensor_width"]) if device["distortion"] and chosen["distortion"] else None
        fit = device["sensor_fit"]
        if fit == "vertical":
            self.pixel_mm = device["sensor_height"] / height
        else:
            self.pixel_mm = device["sensor_width"] / (width if fit == "horizontal" else max(width, height))
        self.focal = device["focal_length"]
        self.half = 0.5 * min(width, height)
        self.overscan = self.needed_overscan()

    @property
    def active(self):
        return self.vignetting or self.terms is not None

    def needed_overscan(self):
        if self.terms is None:
            return 1.0
        corners = numpy.array([[1.0, 1.0], [1.0, 0.0], [0.0, 1.0]]) * numpy.array([0.5 * self.width, 0.5 * self.height]) / self.half
        x, y = undistort(corners[:, 0], corners[:, 1], self.terms)
        ratio = max(float(numpy.max(numpy.abs(x) / numpy.maximum(corners[:, 0], 1e-9) * (corners[:, 0] > 0))),
                    float(numpy.max(numpy.abs(y) / numpy.maximum(corners[:, 1], 1e-9) * (corners[:, 1] > 0))))
        return min(max(1.0, ratio + 2.0 / self.half), MOST_OVERSCAN)

    def rendered_size(self):
        return int(math.ceil(self.width * self.overscan)), int(math.ceil(self.height * self.overscan))

    def falloff(self, rows, columns):
        x = (numpy.arange(columns) + 0.5 - 0.5 * columns) * self.pixel_mm
        y = (numpy.arange(rows) + 0.5 - 0.5 * rows) * self.pixel_mm
        radius2 = x[None, :] ** 2 + y[:, None] ** 2
        return (self.focal * self.focal / (self.focal * self.focal + radius2)) ** 2

    def apply(self, pixels):
        image = numpy.asarray(pixels, dtype=numpy.float64)
        rows, columns = image.shape[:2]
        if self.vignetting:
            image = image.copy()
            image[..., :3] *= self.falloff(rows, columns)[..., None]
        if self.terms is None:
            return image.astype(numpy.float32)
        return self.remap(image, rows, columns).astype(numpy.float32)

    def remap(self, image, rows, columns):
        xd = (numpy.arange(self.width) + 0.5 - 0.5 * self.width) / self.half
        yd = (numpy.arange(self.height) + 0.5 - 0.5 * self.height) / self.half
        grid_x, grid_y = numpy.meshgrid(xd, yd)
        xu, yu = undistort(grid_x, grid_y, self.terms)
        sx = numpy.clip(0.5 * columns + xu * self.half - 0.5, 0.0, columns - 1.0)
        sy = numpy.clip(0.5 * rows + yu * self.half - 0.5, 0.0, rows - 1.0)
        x0, y0 = numpy.minimum(sx.astype(int), columns - 2), numpy.minimum(sy.astype(int), rows - 2)
        fx, fy = (sx - x0)[..., None], (sy - y0)[..., None]
        return (image[y0, x0] * (1 - fx) * (1 - fy) + image[y0, x0 + 1] * fx * (1 - fy)
                + image[y0 + 1, x0] * (1 - fx) * fy + image[y0 + 1, x0 + 1] * fx * fy)
