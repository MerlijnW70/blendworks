"""Gusts of the surface wind: frozen turbulence of the von Karman spectrum, carried downwind at the mean wind speed."""

import math

import numpy

from ...core import world as world_state
from . import cloud_forms

GUSTS = {
    "roughness_length": 0.03,
    "reference_height": 10.0,
    "length_scale": 150.0,
    "elongation": 3.0,
    "tile": 2048.0,
    "cells": 256,
    "sources": {
        "roughness_length": "Wieringa 1992: open grassland with few windbreaks, z0 = 0.03 m",
        "intensity": "ESDU 85020: turbulence intensity 1 / ln(z / z0) near the ground, 0.17 at 10 m over grassland",
        "length_scale": "ESDU 85020: longitudinal integral length scale of about 150 m at 10 m over open country",
        "elongation": "Kaimal and Finnigan 1994: gusts are about three times longer along the wind than across it",
        "spectrum": "von Karman 1948 spectrum; on a plane its density falls as (1 + (kL)^2)^(-4/3); Taylor's frozen turbulence",
    },
}
_fields = {}


def intensity(height=None):
    height = GUSTS["reference_height"] if height is None else height
    return 1.0 / math.log(height / GUSTS["roughness_length"])


def heading_vector(direction):
    heading = math.radians(direction)
    return numpy.array([math.sin(heading), math.cos(heading)])


def frozen_turbulence(seed, direction, cells=None, tile=None):
    cells = GUSTS["cells"] if cells is None else cells
    tile = GUSTS["tile"] if tile is None else tile
    wave = 2.0 * math.pi * numpy.fft.fftfreq(cells, tile / cells)
    kx, ky = numpy.meshgrid(wave, wave)
    along_axis = heading_vector(direction)
    along = kx * along_axis[0] + ky * along_axis[1]
    across = -kx * along_axis[1] + ky * along_axis[0]
    scale = GUSTS["length_scale"]
    stretched = (along * scale) ** 2 + (across * scale / GUSTS["elongation"]) ** 2
    amplitude = (1.0 + stretched) ** (-2.0 / 3.0)
    amplitude[0, 0] = 0.0
    rng = numpy.random.default_rng([int(seed), 0x6057])
    noise = rng.normal(size=(cells, cells)) + 1j * rng.normal(size=(cells, cells))
    field = numpy.real(numpy.fft.ifft2(noise * amplitude))
    return (field - field.mean()) / max(float(field.std()), 1e-12)


class GustField:
    def __init__(self, speed, direction, seed, time=0.0):
        self.speed, self.direction, self.seed, self.time = float(speed), float(direction), int(seed), float(time)
        self.cell = GUSTS["tile"] / GUSTS["cells"]
        self.intensity = intensity()
        key = (self.seed, round(self.direction, 6))
        if key not in _fields:
            _fields[key] = frozen_turbulence(self.seed, self.direction)
        self.pattern = _fields[key]

    def gust(self, xy):
        xy = numpy.asarray(xy, dtype=float)[:, :2] - heading_vector(self.direction) * self.speed * self.time
        cells = GUSTS["cells"]
        u = xy[:, 0] / self.cell
        v = xy[:, 1] / self.cell
        c0, r0 = numpy.floor(u).astype(int), numpy.floor(v).astype(int)
        fu, fv = u - c0, v - r0
        grid = self.pattern
        top = grid[r0 % cells, c0 % cells] * (1.0 - fu) + grid[r0 % cells, (c0 + 1) % cells] * fu
        bottom = grid[(r0 + 1) % cells, c0 % cells] * (1.0 - fu) + grid[(r0 + 1) % cells, (c0 + 1) % cells] * fu
        return top * (1.0 - fv) + bottom * fv

    def speed_at(self, xy, height=None):
        profile = math.log((GUSTS["reference_height"] if height is None else height) / GUSTS["roughness_length"]) / math.log(GUSTS["reference_height"] / GUSTS["roughness_length"])
        return numpy.maximum(self.speed * profile * (1.0 + self.intensity * self.gust(xy)), 0.0)

    def tile(self):
        return {"pattern": self.pattern, "size": GUSTS["tile"], "intensity": self.intensity, "speed": self.speed,
                "offset": heading_vector(self.direction) * self.speed * self.time}


def gust_field(scene):
    weather = world_state.weather(scene)
    clouds = cloud_forms.stored(scene)
    if weather is None or weather.wind_speed <= 0.0:
        return None
    seed = min((layer.get("seed", 0) for layer in clouds["layers"]), default=0) if clouds else 0
    render = scene.render
    time = scene.frame_current * render.fps_base / max(render.fps, 1)
    return GustField(weather.wind_speed, weather.wind_direction, seed, time)
