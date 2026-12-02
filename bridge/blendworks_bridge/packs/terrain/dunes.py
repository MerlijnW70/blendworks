"""Dune fields from wind and sand supply: slabs of sand saltate downwind, settle in the lee and avalanche to the angle of repose."""

import math
from dataclasses import dataclass, field

import numpy

from . import terrain_kernels as kernels

SOURCES = {
    "werner1995": "Werner, B. T. (1995) Eolian dunes: computer simulations and attractor interpretation. Geology 23:1107-1110 (slabs hop a fixed length downwind; a cell avalanches past a two-slab step, so a slab is half the rise of the repose slope over a cell; settle with probability 0.6 on sand and 0.4 on bare ground, always in the 15-degree shadow zone, slopes avalanche at 30 degrees; low supply gives barchans, high supply transverse dunes, two winds linear dunes)",
    "bagnold1941": "Bagnold, R. A. (1941) The Physics of Blown Sand and Desert Dunes. Methuen (a dune advances at its crest flux over its height, c = q / H; slip faces stand at 32-34 degrees)",
    "kawamura1951": "Kawamura, R. (1951) Study of sand movement by wind. Reports of the Institute of Science and Technology, University of Tokyo 5:95-112 (q = C rho / g (u* - u*t)(u* + u*t)^2, C = 2.78)",
    "rubin1987": "Rubin, D. M. and Hunter, R. E. (1987) Bedform alignment in directionally varying flows. Science 237:276-278 (dunes align for the most gross transport normal to their crest; two winds more than 90 degrees apart build linear dunes)",
    "duran2006": "Duran, O. and Herrmann, H. J. (2006) Vegetation against dune mobility. Physical Review Letters 97:188001 (plant cover grows towards full cover at a rate V and dies where sand is laid down or blown away faster than it tolerates; vegetated sand traps saltating grains)",
    "maun1998": "Maun, M. A. (1998) Adaptations of plants to burial in coastal sand dunes. Canadian Journal of Botany 76:713-738 (dune grasses survive burial of up to about 1 m per year)",
    "fryberger1979": "Fryberger, S. G. and Dean, G. (1979) Dune forms and wind regime. USGS Professional Paper 1052:137-169 (sand-moving winds blow for a small share of the year, mostly 5-20 %, which sets the drift potential)",
    "pye2009": "Pye, K. and Tsoar, H. (2009) Aeolian Sand and Sand Dunes, 2nd ed. Springer (shear velocities of sand-moving winds 0.3-0.6 m/s; threshold 0.2-0.25 m/s for 0.25 mm sand)",
}

SETTLE_ON_SAND = (0.6, ("werner1995",))
SETTLE_ON_BARE = (0.4, ("werner1995",))
SHADOW_ANGLE = (15.0, ("werner1995",))
SAND_REPOSE = (33.0, ("bagnold1941",))
KAWAMURA = (2.78, ("kawamura1951",))
AIR_DENSITY = 1.225
GRAVITY = 9.81
SHEAR_VELOCITY = (0.45, ("pye2009",))
THRESHOLD_SHEAR = (0.22, ("pye2009",))
PLANT_GROWTH = (0.5, ("duran2006",))
BURIAL_TOLERANCE = (1.0, ("maun1998",))
HELD_COVER = 0.5
BURIAL_WINDOW = 1.0
MOVING_SHARE = (0.1, ("fryberger1979",))
HOP_CELLS = 5
MOST_HOPS = 100
PLANT_CHUNKS = 200
SAND_DENSITY = 1600.0
SHADOW_REACH = 40


@dataclass
class Wind:
    direction: float
    share: float = 1.0


@dataclass
class DuneRun:
    sand: numpy.ndarray
    ground: numpy.ndarray
    plants: numpy.ndarray
    years: float
    moved: int
    crest_flux: list = field(default_factory=list)


def sand_flux(shear=None, threshold=None):
    shear = SHEAR_VELOCITY[0] if shear is None else shear
    threshold = THRESHOLD_SHEAR[0] if threshold is None else threshold
    if shear <= threshold:
        return 0.0
    mass = KAWAMURA[0] * AIR_DENSITY / GRAVITY * (shear - threshold) * (shear + threshold) * (shear + threshold)
    return mass / SAND_DENSITY * 365.25 * 86400.0 * MOVING_SHARE[0]


def hop_vector(direction):
    radians = math.radians(direction)
    return int(round(HOP_CELLS * math.cos(radians))), int(round(HOP_CELLS * math.sin(radians)))


def grow_plants(plants, recent, years, habitable):
    rate = recent / BURIAL_WINDOW
    grown = plants + years * PLANT_GROWTH[0] * (1.0 - plants)
    killed = numpy.clip(1.0 - rate / BURIAL_TOLERANCE[0], 0.0, 1.0)
    grown = numpy.clip(grown * killed, 0.0, 1.0)
    return grown if habitable is None else numpy.where(habitable, grown, 0.0)


def dune_field(ground, sand, cell, winds, years, seed, slab=None, flux=None, plants=None, habitable=None, source=None, engine="auto"):
    ground = numpy.asarray(ground, dtype=numpy.float64)
    sand = numpy.array(sand, dtype=numpy.float64)
    slab = math.tan(math.radians(SAND_REPOSE[0])) * cell / 2.0 if slab is None else slab
    flux = sand_flux() if flux is None else flux
    saltation = HOP_CELLS * cell / SETTLE_ON_SAND[0]
    year_per_pick = slab * saltation / max(flux, 1e-300) / sand.size
    total = int(math.ceil(years / year_per_pick)) if flux > 0.0 else 0
    chunks = max(1, min(PLANT_CHUNKS if plants is not None else 1, total))
    shares = [wind.share for wind in winds]
    law = {"hops": [value for wind in winds for value in hop_vector(wind.direction)], "shares": [share / sum(shares) for share in shares],
           "slab": slab, "shadow_tangent": math.tan(math.radians(SHADOW_ANGLE[0])), "repose_tangent": math.tan(math.radians(SAND_REPOSE[0])),
           "settle_sand": SETTLE_ON_SAND[0], "settle_bare": SETTLE_ON_BARE[0], "held_cover": HELD_COVER, "reach": SHADOW_REACH, "most_hops": MOST_HOPS}
    sand = numpy.floor(sand / slab + 0.5) * slab
    cover = numpy.zeros_like(sand) if plants is None else numpy.array(plants, dtype=numpy.float64)
    recent = numpy.zeros_like(sand)
    moved, done = 0, 0
    for chunk in range(chunks):
        picks = (total * (chunk + 1)) // chunks - done
        before = sand
        sand, count = kernels.dune_field(ground, sand, cover, dict(law, picks=picks, seed=seed * 1_000_003 + chunk), (cell, cell), engine)
        if source is not None:
            sand = numpy.maximum(sand, source)
        moved, done = moved + count, done + picks
        if plants is not None:
            span = picks * year_per_pick
            recent = recent * math.exp(-span / BURIAL_WINDOW) + numpy.abs(sand - before)
            cover = grow_plants(cover, recent, span, habitable)
    return DuneRun(sand=sand, ground=ground, plants=cover, years=done * year_per_pick, moved=moved)
