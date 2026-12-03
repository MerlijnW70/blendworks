import numpy

from . import glass_elementary as elementary

from .glass_data import glass_type

STEFAN_BOLTZMANN = 5.670374e-8
KELVIN = 273.15
HEAT_SOURCES = {
    "emissivity": "estimate: hot soda-lime glass radiates as a near-grey body, total hemispherical emissivity about 0.9 for walls thicker than 1 mm",
    "specific_heat": "estimate: glass melt specific heat about 1.2 kJ/(kg K) above the transformation range, against 0.83 kJ/(kg K) at room temperature (Schott Borofloat 33 data sheet)",
    "convection": "estimate: free convection from a hand-held piece in still shop air about 10 W/(m2 K)",
    "shop_air": "estimate: hot-shop air near the bench about 40 C",
    "phonon_conductivity": "Liu, Kitamura, Xia and Pilon, Conductive and radiative properties of soda-lime silicate glassmelts with different iron contents from 1100 C to 1500 C, J. Am. Ceram. Soc. 99 [4] 1271-1279 (2016), doi 10.1111/jace.14095: true (phonon) conductivity k_c(T) = 1.31 + 5.90e-4 T W/(m K), T in C, independent of iron content; extrapolated below 1100 C",
    "radiation_escapes_thin_walls": "same paper: band absorption 17 m-1 (0-2.8 um, low iron) and 460 m-1 (2.8-5 um), photon mean free paths 6 cm and 2 mm; a blown wall 1-5 mm thick is optically thin, so radiation leaves through its faces (counted in the surface cooling) instead of diffusing along the wall, and only the phonon part conducts heat between neighbouring bands",
    "solid_viscosity": "definition (ASTM C336/C598 fixed points): strain point 10^13.5 Pa s, where stress relaxes in hours; the viscosity is held at 10^15 Pa s below it, a wall that no longer flows during a blow of seconds",
    "tool_contact": "estimate: contact conductance between hot glass and a steel marver or wet wooden block about 800 W/(m2 K), the tool near 150 C",
}
EMISSIVITY = 0.9
SPECIFIC_HEAT = 1200.0
CONVECTION = 10.0
SHOP_AIR = 40.0
TOOL_CONDUCTANCE = 800.0
PHONON_CONDUCTIVITY = (1.31, 5.90e-4)
TOOL_TEMPERATURE = 150.0
SOLID_LOG_VISCOSITY = 15.0


def vft_constants(name):
    return tuple(glass_type(name)["vft"])


def log_viscosity(name, temperature):
    a, b, t0 = vft_constants(name)
    gap = numpy.asarray(temperature, dtype=float) - t0
    flowing = gap > b / (SOLID_LOG_VISCOSITY - a)
    return numpy.where(flowing, a + b / numpy.where(flowing, gap, 1.0), SOLID_LOG_VISCOSITY)


def viscosity(name, temperature):
    return elementary.power(10.0, log_viscosity(name, temperature))


def phonon_conductivity(temperature):
    base, slope = PHONON_CONDUCTIVITY
    return base + slope * numpy.asarray(temperature, dtype=float)


def thermal_diffusivity(name, temperature):
    return phonon_conductivity(temperature) / (glass_type(name)["density"] * SPECIFIC_HEAT)


def radiant_flux(temperature, surroundings):
    hot = numpy.asarray(temperature, dtype=float) + KELVIN
    return EMISSIVITY * STEFAN_BOLTZMANN * (elementary.power(surroundings + KELVIN, 4.0) - elementary.power(hot, 4.0))


def cooled(name, temperature, thickness, seconds, surroundings=SHOP_AIR):
    density = glass_type(name)["density"]
    temperature = numpy.asarray(temperature, dtype=float).copy()
    thickness = numpy.maximum(numpy.asarray(thickness, dtype=float), 1e-4)
    steps = max(1, int(numpy.ceil(seconds / 0.25)))
    step = seconds / steps
    for _ in range(steps):
        flux = radiant_flux(temperature, surroundings) + CONVECTION * (surroundings - temperature)
        temperature = temperature + flux * step / (density * SPECIFIC_HEAT * thickness)
    return temperature


def reheated(name, temperature, thickness, seconds, furnace, share):
    density = glass_type(name)["density"]
    temperature = numpy.asarray(temperature, dtype=float).copy()
    thickness = numpy.maximum(numpy.asarray(thickness, dtype=float), 1e-4)
    share = numpy.asarray(share, dtype=float)
    steps = max(1, int(numpy.ceil(seconds / 0.25)))
    step = seconds / steps
    for _ in range(steps):
        inside = radiant_flux(temperature, furnace)
        outside = radiant_flux(temperature, SHOP_AIR) + CONVECTION * (SHOP_AIR - temperature)
        flux = share * inside + (1.0 - share) * outside
        temperature = temperature + flux * step / (density * SPECIFIC_HEAT * thickness)
    return numpy.minimum(temperature, furnace)


def chilled(name, temperature, thickness, seconds, share, conductance=TOOL_CONDUCTANCE, tool=TOOL_TEMPERATURE):
    density = glass_type(name)["density"]
    temperature = numpy.asarray(temperature, dtype=float).copy()
    thickness = numpy.maximum(numpy.asarray(thickness, dtype=float), 1e-4)
    share = numpy.asarray(share, dtype=float)
    steps = max(1, int(numpy.ceil(seconds / 0.25)))
    step = seconds / steps
    for _ in range(steps):
        flux = radiant_flux(temperature, SHOP_AIR) + share * conductance * (tool - temperature)
        temperature = temperature + flux * step / (density * SPECIFIC_HEAT * thickness)
    return temperature
