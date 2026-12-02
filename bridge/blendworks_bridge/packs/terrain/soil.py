"""Soil depth from soil production and hillslope transport, held to the depth a slope can keep."""

import math

import numpy

from .lithology_data import LITHOLOGIES
from .terrain_pow import ln

SOURCES = {
    "heimsath1997": "Heimsath, A. M. et al. (1997) The soil production function and landscape equilibrium. Nature 388:358-361, doi:10.1038/41056 (P = P0 exp(-h / h0), P0 = 0.077 mm/yr, h0 = 1 / 0.023 cm)",
    "roering1999": "Roering, J. J., Kirchner, J. W. and Dietrich, W. E. (1999) Evidence for nonlinear, diffusive sediment transport on hillslopes. Water Resources Research 35(3):853-870 (q = D S / (1 - (S / Sc)^2), D about 0.0036 m^2/yr, Sc = 1.25)",
    "dietrich1995": "Dietrich, W. E. et al. (1995) A process-based model for colluvial soil depth and shallow landsliding using digital elevation data. Hydrological Processes 9:383-400 (steady soil depth where production balances the divergence of transport; colluvial hollows fill to 1-2 m)",
    "selby1993": "Selby, M. J. (1993) Hillslope Materials and Processes, 2nd ed. Oxford University Press (infinite-slope stability; soil friction angles 30-36 degrees, unit weight 16-20 kN/m^3)",
    "schmidt2001": "Schmidt, K. M. et al. (2001) The variability of root cohesion as an influence on shallow landslide susceptibility in the Oregon Coast Range. Canadian Geotechnical Journal 38:995-1024 (root cohesion 2-13 kPa in forest soils)",
}

PRODUCTION = (7.7e-5, ("heimsath1997",))
PRODUCTION_DEPTH = (0.43, ("heimsath1997",))
DIFFUSIVITY = (0.0036, ("roering1999",))
CRITICAL_SLOPE = (1.25, ("roering1999",))
HOLLOW_DEPTH = (2.0, ("dietrich1995",))
FRICTION_ANGLE = (33.0, ("selby1993",))
UNIT_WEIGHT = (18e3, ("selby1993",))
ROOT_COHESION = (5e3, ("schmidt2001",))


def gradients(heights, spacing):
    rise_y, rise_x = numpy.gradient(heights, spacing[1], spacing[0])
    return rise_x, rise_y


def transport_divergence(heights, spacing, diffusivity, critical):
    rise_x, rise_y = gradients(heights, spacing)
    square = rise_x * rise_x + rise_y * rise_y
    ratio = numpy.minimum(square / (critical * critical), 0.99)
    factor = diffusivity / (1.0 - ratio)
    flux_x, flux_y = -factor * rise_x, -factor * rise_y
    return numpy.gradient(flux_x, spacing[0], axis=1) + numpy.gradient(flux_y, spacing[1], axis=0), numpy.sqrt(square)


def production_factor(lithology_codes):
    names = list(LITHOLOGIES)
    factors = numpy.array([LITHOLOGIES[name]["production"] for name in names] + [1.0])
    return factors[numpy.where(lithology_codes < 0, len(names), lithology_codes)]


def stable_depth(slope, critical=None):
    critical = CRITICAL_SLOPE[0] if critical is None else critical
    friction = math.tan(math.radians(FRICTION_ANGLE[0]))
    cosine_squared = 1.0 / (1.0 + slope * slope)
    excess = numpy.maximum(slope - friction, 1e-9)
    held = numpy.where(slope > friction, ROOT_COHESION[0] / (UNIT_WEIGHT[0] * cosine_squared * excess), numpy.inf)
    return numpy.where(slope >= critical, 0.0, held)


def soil_depth(heights, spacing, lithology_codes=None, production=None, decay=None, diffusivity=None, critical=None, hollow=None):
    production = PRODUCTION[0] if production is None else production
    decay = PRODUCTION_DEPTH[0] if decay is None else decay
    diffusivity = DIFFUSIVITY[0] if diffusivity is None else diffusivity
    critical = CRITICAL_SLOPE[0] if critical is None else critical
    hollow = HOLLOW_DEPTH[0] if hollow is None else hollow
    divergence, slope = transport_divergence(heights, spacing, diffusivity, critical)
    rate = production if lithology_codes is None else production * production_factor(lithology_codes)
    lowering = divergence
    floor = rate * float(math.exp(-hollow / decay))
    produced = decay * ln(rate / numpy.maximum(lowering, floor))
    depth = numpy.clip(produced, 0.0, hollow)
    return numpy.minimum(depth, stable_depth(slope, critical))
