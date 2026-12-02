"""Valley glaciers from balance ice flux over a perfectly plastic ice surface, eroding their beds in proportion to sliding speed and dropping their load as moraines."""

import math
from dataclasses import dataclass, field

import numpy

from . import terrain_kernels as kernels
from .fluvial_fields import resample
from .terrain_pow import pow as portable_pow
from .terrain_grid import EDGE_ALL, OUTLET, TerrainGrid

SOURCES = {
    "budd1996": "Budd, W. F. and Warner, R. C. (1996) A computer scheme for rapid calculations of balance-flux distributions. Annals of Glaciology 23:21-27 (steady ice flux is the integral of the mass balance upstream along the flow of the ice surface)",
    "lemeur2004": "Le Meur, E. et al. (2004) Glacier flow modelling: a comparison of the Shallow Ice Approximation and the full-Stokes solution. Comptes Rendus Physique 5:709-722 (the shallow-ice approximation holds over horizontal scales of several ice thicknesses, not below)",
    "mcclung2006": "McClung, D. and Schaerer, P. (2006) The Avalanche Handbook, 3rd ed. (snow releases in avalanches from slopes of 30-45 degrees and does not build up on steeper ones)",
    "glen1955": "Glen, J. W. (1955) The creep of polycrystalline ice. Proceedings of the Royal Society A 228:519-538 (flow law exponent n = 3)",
    "cuffey2010": "Cuffey, K. M. and Paterson, W. S. B. (2010) The Physics of Glaciers, 4th ed. (shallow-ice flux q = 2A / (n + 2) (rho g S)^n H^(n + 2) for deformation; A = 2.4e-24 Pa^-3 s^-1 for temperate ice; ice density 917 kg/m^3, response times of valley glaciers of decades to a few centuries)",
    "humphrey1994": "Humphrey, N. F. and Raymond, C. F. (1994) Hydrology, erosion and sediment production in a surging glacier: Variegated Glacier, Alaska. Journal of Glaciology 40:539-552 (erosion rate = 1e-4 x sliding speed)",
    "hallet1979": "Hallet, B. (1979) A theoretical model of glacial abrasion. Journal of Glaciology 23:39-50 (abrasion grows in proportion to sliding speed)",
    "oerlemans2001": "Oerlemans, J. (2001) Glaciers and Climate Change. Balkema (mass balance gradients of 0.005-0.01 m ice/yr per m of elevation; accumulation of mid-latitude glaciers up to 2-4 m/yr)",
    "macgregor2000": "MacGregor, K. R. et al. (2000) Numerical simulations of glacial-valley longitudinal profile evolution. Geology 28:1031-1034 (sliding is most of the motion of temperate valley glaciers; erosion peaks near the equilibrium line)",
    "benn2010": "Benn, D. I. and Evans, D. J. A. (2010) Glaciers and Glaciation, 2nd ed. (moraine slopes stand at 30-37 degrees after deposition)",
}

RATE_FACTOR = (2.4e-24 * 365.25 * 86400.0, ("cuffey2010",))
GLEN_EXPONENT = (3.0, ("glen1955",))
ICE_DENSITY = (917.0, ("cuffey2010",))
GRAVITY = 9.81
BALANCE_GRADIENT = (0.007, ("oerlemans2001",))
MOST_ACCUMULATION = (2.0, ("oerlemans2001",))
EROSION_FACTOR = (1e-4, ("humphrey1994", "hallet1979"))
SLIDING_SHARE = (0.8, ("macgregor2000",))
MORAINE_REPOSE = (34.0, ("benn2010",))
FLOW_EXPONENT = 1.1
LEAST_ICE = 1.0
COURANT = 0.2
ICE_CELL = (500.0, ("cuffey2010", "lemeur2004"))
LONGEST_STEP = 2.0
LEAST_ICE_SIDE = 17
STEP_LOWERING = (20.0, ("macgregor2000",))
MOST_SUBSTEPS = 3
STEP_PERCENTILE = 99.5
SUBSTEP_RESPONSE = 150.0
MOST_ICE_STEPS = 5_000_000
ICE_MODEL = "balance"
BALANCE_ITERATIONS = 4
LEAST_SLOPE = 0.01
LEAST_FLUX = 1.0
AVALANCHE_ANGLE = (40.0, ("mcclung2006",))
ICE_RESPONSE = (600.0, ("cuffey2010",))


@dataclass
class Ice:
    thickness: numpy.ndarray
    flux: numpy.ndarray
    sliding: numpy.ndarray
    surface: numpy.ndarray


@dataclass
class Glaciation:
    bed: numpy.ndarray
    eroded: numpy.ndarray
    moraine: numpy.ndarray
    ice: Ice
    extents: list = field(default_factory=list)
    years: float = 0.0


def mass_balance(surface, equilibrium_line, gradient=None, most=None):
    gradient = BALANCE_GRADIENT[0] if gradient is None else gradient
    most = MOST_ACCUMULATION[0] if most is None else most
    return numpy.minimum(gradient * (surface - equilibrium_line), most)


def routing(surface, spacing, edges):
    filled, _ = kernels.priority_flood(surface, True, edges, "kernels")
    table, shares, _ = kernels.mfd(filled, FLOW_EXPONENT, spacing, edges, engine="kernels")
    ordering = kernels.order(table, surface.shape, 8, engine="kernels")
    return filled, table.reshape(-1, 8).astype(numpy.int64), shares.reshape(-1, 8), ordering


def carry_load(table, shares, ordering, load, icy):
    count = load.size
    arriving = numpy.zeros(count)
    dropped = numpy.zeros(count)
    for index in range(ordering.levels - 1, -1, -1):
        cells = ordering.level(index)
        targets = table[cells]
        valid = targets >= 0
        moving = arriving[cells] + load[cells]
        stops = ~icy[cells] & valid.any(axis=1)
        dropped[cells] = numpy.where(stops, moving, 0.0)
        moving = numpy.where(stops, 0.0, moving)
        numpy.add.at(arriving, targets[valid], (moving[:, None] * shares[cells] * valid)[valid])
    return dropped


def stiffness(sliding_share):
    n = GLEN_EXPONENT[0]
    weight = ICE_DENSITY[0] * GRAVITY
    return 2.0 * RATE_FACTOR[0] * weight * weight * weight / ((n + 2.0) * (1.0 - sliding_share))


def outlets_of(bed, spacing, edges):
    grid = TerrainGrid.of(bed, spacing, edges)
    return (grid.status(bed) == OUTLET).reshape(bed.shape).astype(numpy.float64)


def smoothed(values, radius):
    padded = numpy.pad(values, radius, mode="edge")
    total = numpy.pad(numpy.cumsum(numpy.cumsum(padded, axis=0), axis=1), ((1, 0), (1, 0)))
    size = 2 * radius + 1
    rows, columns = values.shape
    window = total[size:size + rows, size:size + columns] - total[:rows, size:size + columns] - total[size:size + rows, :columns] + total[:rows, :columns]
    return window / (size * size)


def ice_grid(shape, spacing):
    extent = (shape[1] - 1) * spacing[0]
    side = max(LEAST_ICE_SIDE, int(round(extent / ICE_CELL[0])) + 1)
    return (side, side), (extent / (side - 1), extent / (side - 1))


def balance_flux(table, shares, ordering, sources):
    incoming = numpy.zeros(sources.size)
    flux = numpy.zeros(sources.size)
    for index in range(ordering.levels - 1, -1, -1):
        cells = ordering.level(index)
        out = numpy.maximum(incoming[cells] + sources[cells], 0.0)
        flux[cells] = out
        targets = table[cells]
        valid = targets >= 0
        numpy.add.at(incoming, targets[valid], (out[:, None] * shares[cells] * valid)[valid])
    return flux


def surface_slope(surface, spacing):
    rise_y, rise_x = numpy.gradient(surface, spacing[1], spacing[0])
    return numpy.sqrt(rise_x * rise_x + rise_y * rise_y)


def shallow_ice_thickness(unit_flux, slope, sliding_share):
    n = GLEN_EXPONENT[0]
    driving = ICE_DENSITY[0] * GRAVITY * slope
    deformation = 2.0 * RATE_FACTOR[0] / (n + 2.0) * driving * driving * driving
    return portable_pow(unit_flux * (1.0 - sliding_share) / deformation, 1.0 / (n + 2.0))


def balanced_ice(low, coarse, equilibrium_line, edges, sliding_share):
    area = coarse[0] * coarse[1]
    thickness = numpy.zeros_like(low)
    flux = numpy.zeros_like(low)
    for _ in range(BALANCE_ITERATIONS):
        surface = low + thickness
        filled, table, shares, ordering = routing(surface, coarse, edges)
        flux = balance_flux(table, shares, ordering, (mass_balance(filled, equilibrium_line) * area).ravel()).reshape(low.shape)
        slope = numpy.maximum(smoothed(surface_slope(filled, coarse), 1), LEAST_SLOPE)
        thickness = numpy.where(flux > LEAST_FLUX, shallow_ice_thickness(flux / coarse[0], slope, sliding_share), 0.0)
    return thickness, flux / coarse[0]


def ice_state(bed, spacing, equilibrium_line, edges, previous=None, sliding_share=None, years=None):
    sliding_share = SLIDING_SHARE[0] if sliding_share is None else sliding_share
    shape, coarse = ice_grid(bed.shape, spacing)
    if shape[0] >= bed.shape[0]:
        shape, coarse = bed.shape, spacing
    low = resample(bed, shape)
    if ICE_MODEL == "shallow_ice":
        years = ICE_RESPONSE[0] if years is None else years
        start = numpy.zeros(shape) if previous is None else resample(previous, shape)
        thickness, flux, _ = kernels.shallow_ice(low, start, outlets_of(low, coarse, edges), stiffness(sliding_share), equilibrium_line,
                                                 BALANCE_GRADIENT[0], MOST_ACCUMULATION[0], years, COURANT, LONGEST_STEP, MOST_ICE_STEPS, coarse, engine="kernels")
    else:
        thickness, flux = balanced_ice(low, coarse, equilibrium_line, edges, sliding_share)
    speed = numpy.where(thickness > LEAST_ICE, flux / numpy.maximum(thickness, LEAST_ICE), 0.0)
    radius = max(1, int(round(coarse[0] / spacing[0])))
    fine = numpy.maximum(smoothed(resample(low + thickness, bed.shape), radius) - bed, 0.0)
    fine = numpy.where(smoothed(resample(thickness, bed.shape), radius) > LEAST_ICE, fine, 0.0)
    fine = numpy.where(surface_slope(bed, spacing) > math.tan(math.radians(AVALANCHE_ANGLE[0])), 0.0, fine)
    sliding = numpy.where(fine > 0.0, sliding_share * smoothed(resample(speed, bed.shape), radius), 0.0)
    return Ice(thickness=fine, flux=resample(flux, bed.shape), sliding=sliding, surface=bed + fine), thickness


def settle_moraine(bed, deposit, spacing):
    tangent = math.tan(math.radians(MORAINE_REPOSE[0]))
    settled, _ = kernels.avalanche(bed, deposit, numpy.ones_like(bed), tangent, 0.5, 1e-3, 200000, spacing, 0, engine="kernels")
    return settled


def erode_step(bed, ice, spacing, edges, rate, years, tangent):
    area = spacing[0] * spacing[1]
    rise_y, rise_x = numpy.gradient(bed, spacing[1], spacing[0])
    lowering = rate * years * numpy.sqrt(1.0 + rise_x * rise_x + rise_y * rise_y)
    bed = bed - lowering
    _, table, shares, ordering = routing(ice.surface, spacing, edges)
    dropped = carry_load(table, shares, ordering, (lowering * area).ravel(), (ice.thickness > LEAST_ICE).ravel())
    settled = settle_moraine(bed, dropped.reshape(bed.shape) / area, spacing)
    bed = bed + settled
    cut, _ = kernels.threshold(bed, tangent, spacing, edges, "kernels")
    return numpy.where(ice.thickness <= 0.0, cut, bed), lowering, settled


def glaciate(bed, spacing, equilibrium_lines, years, tangent, edges=EDGE_ALL, erosion_factor=None):
    erosion_factor = EROSION_FACTOR[0] if erosion_factor is None else erosion_factor
    bed = numpy.array(bed, dtype=numpy.float64)
    eroded = numpy.zeros_like(bed)
    moraine = numpy.zeros_like(bed)
    ice, coarse_ice, extents, glaciated = None, None, [], 0.0
    for equilibrium_line in equilibrium_lines:
        ice, coarse_ice = ice_state(bed, spacing, equilibrium_line, edges, coarse_ice)
        left = years
        for _ in range(MOST_SUBSTEPS):
            rate = erosion_factor * ice.sliding
            icy = rate[ice.thickness > LEAST_ICE]
            typical = float(numpy.percentile(icy, STEP_PERCENTILE)) if icy.size else 0.0
            step = min(left, STEP_LOWERING[0] / max(typical, 1e-12))
            bed, lowering, settled = erode_step(bed, ice, spacing, edges, rate, step, tangent)
            eroded += lowering
            moraine += settled
            left -= step
            glaciated += step
            if left <= 0.0:
                break
            ice, coarse_ice = ice_state(bed, spacing, equilibrium_line, edges, coarse_ice, years=SUBSTEP_RESPONSE)
        extents.append(float((ice.thickness > 0.0).mean()))
    return Glaciation(bed=bed, eroded=eroded, moraine=moraine, ice=ice, extents=extents, years=glaciated)
