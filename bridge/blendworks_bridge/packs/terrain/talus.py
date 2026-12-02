"""Rockfall from cliff faces and the talus aprons it builds at the angle of repose."""

import math
from dataclasses import dataclass

import numpy

from . import terrain_kernels as kernels
from .terrain_pow import pow as portable_pow
from .lithology_data import LITHOLOGIES, TALUS_REPOSE

SOURCES = {
    "rapp1960": "Rapp, A. (1960) Recent development of mountain slopes in Karkevagge and surroundings, northern Scandinavia. Geografiska Annaler 42:65-200 (rockwall retreat 0.04-0.15 mm/yr)",
    "andre1997": "Andre, M.-F. (1997) Holocene rockwall retreat in Svalbard: a triple-rate evolution. Earth Surface Processes and Landforms 22:423-440 (0.1-1.5 mm/yr after deglaciation)",
    "sass2007": "Sass, O. and Krautblatter, M. (2007) Debris flow-dominated and rockfall-dominated talus slopes: genetic models derived from GPR measurements. Geomorphology 86:176-192 (talus porosity about 0.3-0.4)",
    "carson1977": TALUS_REPOSE[2][0] + "; angles of shearing resistance of angular debris 40-45 degrees",
    "walker2009": "Walker, M. et al. (2009) Formal definition and dating of the GSSP for the base of the Holocene. Journal of Quaternary Science 24:3-17 (the Holocene began 11,700 years ago; most talus below cliffs built since then)",
    "kirkby1975": "Kirkby, M. J. and Statham, I. (1975) Surface stone movement and scree formation. Journal of Geology 83:349-362 (a falling stone keeps a small part of its fall energy at impact, then slides with a friction that falls as the stone grows against the scree clasts, so large stones run out further and screes coarsen downslope)",
    "evans1993": "Evans, S. G. and Hungr, O. (1993) The assessment of rockfall hazard at the base of talus slopes. Canadian Geotechnical Journal 30:620-636 (the energy line from the cliff stops rockfall; shadow angles of 27.5 degrees and more)",
    "dussauge2003": "Dussauge, C., Grasso, J.-R. and Helmstetter, A. (2003) Statistical analysis of rockfall volume distributions. Journal of Geophysical Research 108(B6):2286, doi:10.1029/2001JB000650 (cumulative volumes N(>V) ~ V^-b with b 0.4-0.7)",
}

SHADOW_ANGLE = (27.5, ("evans1993",))
SHEARING_ANGLE = (42.0, ("carson1977",))
IMPACT_KEPT = (0.15, ("kirkby1975",))
VOLUME_EXPONENT = (0.5, ("dussauge2003",))
GRAVITY = 9.81
MOST_STEPS = 4000
RETREAT_RATE = (4e-5, 1.5e-3, ("rapp1960", "andre1997"))
TALUS_AGE = (11700.0, ("walker2009",))
TALUS_POROSITY = (0.3, 0.4, ("sass2007",))
SHARE = 0.5
SETTLED = 1e-3
MOST_SWEEPS = 200000
CLOSED_EDGES = 0


@dataclass
class Talus:
    bedrock: numpy.ndarray
    surface: numpy.ndarray
    depth: numpy.ndarray
    released: numpy.ndarray
    foot: numpy.ndarray
    volume_released: float
    volume_deposited: float
    sweeps: int
    feet: numpy.ndarray


def neighbour_steps(spacing):
    diagonal = math.sqrt(spacing[0] * spacing[0] + spacing[1] * spacing[1])
    return [(-1, -1, diagonal), (-1, 0, spacing[1]), (-1, 1, diagonal), (0, -1, spacing[0]),
            (0, 1, spacing[0]), (1, -1, diagonal), (1, 0, spacing[1]), (1, 1, diagonal)]


def steepest_descent(heights, spacing):
    rows, columns = heights.shape
    padded = numpy.pad(heights, 1, mode="edge")
    index = numpy.arange(heights.size).reshape(heights.shape)
    padded_index = numpy.pad(index, 1, mode="edge")
    best = numpy.zeros(heights.shape)
    target = index.copy()
    drop = numpy.zeros(heights.shape)
    reach = numpy.ones(heights.shape)
    for row, column, distance in neighbour_steps(spacing):
        other = padded[1 + row:1 + row + rows, 1 + column:1 + column + columns]
        gradient = (heights - other) / distance
        better = gradient > best
        best = numpy.where(better, gradient, best)
        target = numpy.where(better, padded_index[1 + row:1 + row + rows, 1 + column:1 + column + columns], target)
        drop = numpy.where(better, heights - other, drop)
        reach = numpy.where(better, distance, reach)
    return best, target.ravel(), drop, reach


def feet_of(steep, target):
    foot = numpy.where(steep.ravel(), target, numpy.arange(steep.size))
    for _ in range(int(math.ceil(math.log2(max(steep.size, 2)))) + 1):
        foot = foot[foot]
    return foot


def rockfall(bedrock, cliff, spacing, retreat, channel=None, repose_angle=None, porosity=None, engine="auto"):
    repose_angle = repose_angle if repose_angle is not None else 0.5 * (TALUS_REPOSE[0] + TALUS_REPOSE[1])
    porosity = porosity if porosity is not None else 0.5 * (TALUS_POROSITY[0] + TALUS_POROSITY[1])
    tangent = math.tan(math.radians(repose_angle))
    gradient, target, _, _ = steepest_descent(bedrock, spacing)
    steep = gradient > tangent
    released = numpy.where(steep & cliff, retreat * gradient, 0.0)
    lowered = bedrock - released
    area = spacing[0] * spacing[1]
    feet = feet_of(steep, target)
    loose = numpy.bincount(feet, weights=released.ravel() / (1.0 - porosity), minlength=bedrock.size).reshape(bedrock.shape)
    kept = numpy.ones(bedrock.shape) if channel is None else numpy.where(channel, 0.0, 1.0)
    loose = loose * kept
    debris, sweeps = kernels.avalanche(lowered, loose, kept, tangent, SHARE, SETTLED, MOST_SWEEPS, spacing, CLOSED_EDGES, engine=engine)
    return Talus(lowered, lowered + debris, debris, released, loose, float(released.sum() * area), float(debris.sum() * area), sweeps, feet)


def cliff_of(lithology_codes, lithology_names, repose_angle=None):
    repose_angle = repose_angle if repose_angle is not None else 0.5 * (TALUS_REPOSE[0] + TALUS_REPOSE[1])
    strong = numpy.array([LITHOLOGIES[name]["cliff"][0] > repose_angle for name in lithology_names] + [False])
    return strong[numpy.where(lithology_codes < 0, len(lithology_names), lithology_codes)]



def source_lithology(surface, released, loose, feet, codes, spacing):
    count = int(codes.max(initial=0)) + 2
    shifted = numpy.where(codes.ravel() < 0, count - 1, codes.ravel())
    votes = numpy.zeros((count, surface.size))
    for code in range(count):
        votes[code] = numpy.bincount(feet, weights=numpy.where(shifted == code, released.ravel(), 0.0), minlength=surface.size)
    foot_code = numpy.argmax(votes, axis=0)
    foot_code = numpy.where(foot_code == count - 1, -1, foot_code)
    _, upward, _, _ = steepest_descent(-surface, spacing)
    is_foot = loose.ravel() > 0.0
    origin = numpy.where(is_foot, numpy.arange(surface.size), upward)
    for _ in range(int(math.ceil(math.log2(max(surface.size, 2)))) + 1):
        origin = origin[origin]
    return numpy.where(is_foot[origin], foot_code[origin], codes.ravel()).reshape(surface.shape)


@dataclass
class Block:
    x: float
    y: float
    z: float
    size: float
    lithology: int
    run: float


def block_sizes(rng, count, smallest, largest):
    exponent = 3.0 * VOLUME_EXPONENT[0]
    low, high = portable_pow(numpy.array([smallest, largest]), -exponent)
    cumulative = low + rng.random(count) * (high - low)
    return portable_pow(cumulative, -1.0 / exponent)


def sliding_friction(size, clast):
    shadow = math.tan(math.radians(SHADOW_ANGLE[0]))
    shearing = math.tan(math.radians(SHEARING_ANGLE[0]))
    return shadow + (shearing - shadow) * min(1.0, clast / size)


def rockfall_blocks(surface, released, codes, spacing, count, seed, smallest, largest, clast, repose_angle=None, engine="auto"):
    repose_angle = repose_angle if repose_angle is not None else 0.5 * (TALUS_REPOSE[0] + TALUS_REPOSE[1])
    weights = released.ravel()
    if count <= 0 or float(weights.sum()) <= 0.0:
        return []
    rng = numpy.random.default_rng(seed)
    cumulative = numpy.cumsum(weights) / float(weights.sum())
    starts = numpy.minimum(numpy.searchsorted(cumulative, rng.random(count), side="right"), weights.size - 1)
    sizes = block_sizes(rng, count, smallest, largest)
    jitter = rng.random((count, 2)) - 0.5
    gradient, target, _, _ = steepest_descent(surface, spacing)
    flat = surface.ravel()
    columns = surface.shape[1]
    steep = gradient > math.tan(math.radians(repose_angle))
    friction = numpy.array([sliding_friction(size, clast) for size in sizes.tolist()])
    stops, runs = kernels.run_blocks(surface, target, steep, starts, friction, GRAVITY, IMPACT_KEPT[0], MOST_STEPS, spacing, engine=engine)
    found = []
    for stop, travelled, size, (dx, dy), start in zip(stops.tolist(), runs.tolist(), sizes.tolist(), jitter.tolist(), starts.tolist()):
        row, column = divmod(stop, columns)
        found.append(Block(x=(column + dx) * spacing[0], y=(row + dy) * spacing[1], z=float(flat[stop]), size=size,
                           lithology=int(codes.ravel()[start]), run=travelled))
    return found
