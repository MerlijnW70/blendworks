"""Rocky coasts and beaches: waves cut cliffs back by their force over the rock's strength, joints open inlets and leave stacks, and sand builds a Dean profile with a berm."""

import math
from dataclasses import dataclass

import numpy

from . import terrain_kernels as kernels
from .terrain_pow import ln, pow as portable_pow
from ...core.grid_steps import FOUR

SOURCES = {
    "sunamura1992": "Sunamura, T. (1992) Geomorphology of Rocky Coasts. Wiley (cliff toe erosion dx/dt = k ln(rho g H / (A S_c)), the wave force over the rock's resistance, a small share A of its compressive strength; k of centimetres per year per log unit; measured retreat of about 2 cm/yr in sandstone, 5 cm/yr in shale, millimetres in limestone and none in sound granite under 3 m breakers sets A; no erosion where the force is below the resistance)",
    "trenhaile2000": "Trenhaile, A. S. (2000) Modeling the development of wave-cut shore platforms. Marine Geology 166:163-178 (wave erosion decays with depth below the water surface on a scale of the breaker height; platforms form near the tidal range)",
    "dean1991": "Dean, R. G. (1991) Equilibrium beach profiles: characteristics and applications. Journal of Coastal Research 7:53-84 (h = A y^(2/3); A = 0.21 D50^0.48 with D50 in mm and A in m^(1/3))",
    "holman1986": "Holman, R. A. (1986) Extreme value statistics for wave run-up on a natural beach. Coastal Engineering 9:527-544 (berms build to the run-up, about 0.5-1 of the breaker height above the still water level)",
    "goodman1989": "Goodman, R. E. (1989) Introduction to Rock Mechanics, 2nd ed. Wiley (uniaxial compressive strengths: shale 10-100 MPa, sandstone 20-170 MPa, limestone 30-250 MPa, granite 100-250 MPa, basalt 100-300 MPa)",
    "priest1993": "Priest, S. D. (1993) Discontinuity Analysis for Rock Engineering. Chapman and Hall (joint spacings follow a negative exponential distribution; sets of 0.2-3 m in sandstone and limestone, 1-10 m in granite)",
}

COMPRESSIVE_STRENGTH = {"shale": 3e7, "siltstone": 4e7, "sandstone": 6e7, "limestone": 8e7, "granite": 1.5e8, "basalt": 1.8e8}
JOINT_SPACING = {"shale": 0.5, "siltstone": 1.0, "sandstone": 2.0, "limestone": 2.5, "granite": 6.0, "basalt": 3.0}
JOINT_STRENGTH_SHARE = 0.1
WATER_WEIGHT = 1025.0 * 9.81
EROSION_PER_LOG = (0.05, ("sunamura1992",))
RESISTANCE_SHARE = (3.3e-4, ("sunamura1992",))
RUNUP_SHARE = (0.8, ("holman1986",))
SHELTER_REACH = 200
LEAST_WAVE_SHARE = 0.05


@dataclass
class Coast:
    heights: numpy.ndarray
    sand: numpy.ndarray
    wave_share: numpy.ndarray
    cut: numpy.ndarray


def dean_scale(grain_mm):
    return 0.21 * float(portable_pow(numpy.array([grain_mm]), 0.48)[0])


def dean_depth(distance, scale):
    return scale * portable_pow(numpy.maximum(distance, 0.0), 2.0 / 3.0)


def joint_strength(x, y, lithology, angles, seed, spacing_scale=1.0):
    spacing = JOINT_SPACING[lithology] * spacing_scale
    rng = numpy.random.default_rng(seed)
    weak = numpy.zeros(x.shape, dtype=bool)
    for angle in angles:
        along = x * math.cos(math.radians(angle)) + y * math.sin(math.radians(angle))
        count = int(math.ceil((float(along.max()) - float(along.min())) / spacing)) + 2
        gaps = rng.exponential(spacing, count)
        planes = float(along.min()) + numpy.cumsum(gaps)
        index = numpy.clip(numpy.searchsorted(planes, along), 1, planes.size - 1)
        nearest = numpy.minimum(numpy.abs(along - planes[index - 1]), numpy.abs(planes[index] - along))
        weak |= nearest < 0.5 * cell_of(x)
    return numpy.where(weak, JOINT_STRENGTH_SHARE, 1.0) * COMPRESSIVE_STRENGTH[lithology]


def cell_of(x):
    return float(x[0, 1] - x[0, 0]) if x.shape[1] > 1 else 1.0


def wave_exposure(water, direction):
    rows, columns = water.shape
    dx, dy = math.cos(math.radians(direction)), math.sin(math.radians(direction))
    share = numpy.ones(water.shape)
    for reach in range(1, SHELTER_REACH + 1):
        sx, sy = int(round(-dx * reach)), int(round(-dy * reach))
        rows_from = numpy.clip(numpy.arange(rows) + sy, 0, rows - 1)
        columns_from = numpy.clip(numpy.arange(columns) + sx, 0, columns - 1)
        upwind = water[rows_from][:, columns_from]
        share = numpy.where(upwind, share, numpy.minimum(share, LEAST_WAVE_SHARE + (1.0 - LEAST_WAVE_SHARE) * (reach / SHELTER_REACH)))
    return share


def wave_cut(heights, strength, sea_level, wave_height, wave_direction, years, cell, cliff_tangent, most_steps=400):
    heights = numpy.array(heights, dtype=numpy.float64)
    force = WATER_WEIGHT * wave_height
    runup = sea_level + RUNUP_SHARE[0] * wave_height
    platform = sea_level - wave_height
    cut = numpy.zeros_like(heights)
    exposure = None
    fastest = EROSION_PER_LOG[0] * max(float(numpy.max(ln(numpy.maximum(force / (RESISTANCE_SHARE[0] * strength), 1e-12)))), 0.0)
    steps = int(min(most_steps, max(1, math.ceil(years * fastest / cell))))
    dt = years / steps
    for _ in range(steps):
        water = heights < sea_level
        exposure = wave_exposure(water, wave_direction)
        near_water = numpy.zeros_like(water)
        for shift_row, shift_column in FOUR:
            near_water |= numpy.roll(numpy.roll(water, shift_row, axis=0), shift_column, axis=1)
        reached = near_water & ~water & (heights > platform)
        ratio = numpy.maximum(force / (RESISTANCE_SHARE[0] * strength), 1e-12)
        rate = EROSION_PER_LOG[0] * numpy.maximum(ln(ratio), 0.0) * exposure
        cut = cut + numpy.where(reached, rate * dt, 0.0)
        through = cut >= cell
        heights = numpy.where(through & (heights > platform), numpy.minimum(heights, platform), heights)
        cut = numpy.where(through, 0.0, cut)
        lowered, _ = kernels.threshold(heights, cliff_tangent, (cell, cell), 0, "kernels")
        heights = numpy.where(heights > runup, lowered, heights)
    return heights, exposure


def beach(heights, sea_level, sand_volume, grain_mm, wave_height, cell, sheltered):
    scale = dean_scale(grain_mm)
    berm = sea_level + RUNUP_SHARE[0] * wave_height
    water = heights < sea_level
    distance = shore_distance(~water, cell)

    def built(width):
        offshore = numpy.maximum(distance - width, 0.0)
        surface = numpy.where(distance <= width, berm, sea_level - dean_depth(offshore, scale))
        surface = numpy.where(sheltered, surface, -numpy.inf)
        return numpy.maximum(heights, surface)

    low, high = 0.0, cell
    while float(((built(high) - heights) * cell * cell).sum()) < sand_volume and high < 1e5:
        high *= 2.0
    for _ in range(40):
        middle = 0.5 * (low + high)
        if float(((built(middle) - heights) * cell * cell).sum()) < sand_volume:
            low = middle
        else:
            high = middle
    surface = built(high)
    return surface, surface - heights


def shore_distance(land, cell):
    start = numpy.where(land, 0.0, 1e9)
    distance, _ = kernels.threshold(start, numpy.ones(land.shape), (cell, cell), 0, "kernels")
    return distance
