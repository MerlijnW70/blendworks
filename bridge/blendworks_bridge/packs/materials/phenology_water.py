import math

import numpy

from .phenology_climate import DAYS, days
from .phenology_grass import LEAF_TURNOVER

PRECIPITATION = {
    "temperate": [62.0, 50.0, 54.0, 40.0, 62.0, 70.0, 78.0, 72.0, 58.0, 62.0, 58.0, 66.0],
    "boreal": [47.0, 35.0, 33.0, 32.0, 46.0, 67.0, 82.0, 74.0, 56.0, 64.0, 52.0, 49.0],
    "mediterranean": [77.0, 76.0, 62.0, 72.0, 45.0, 33.0, 21.0, 31.0, 77.0, 109.0, 111.0, 83.0],
    "alpine": [62.0, 53.0, 59.0, 51.0, 87.0, 125.0, 140.0, 141.0, 92.0, 69.0, 74.0, 72.0],
    "arid": [32.0, 38.0, 38.0, 37.0, 15.0, 5.0, 2.0, 3.0, 7.0, 24.0, 37.0, 29.0],
    "tropical": [260.0, 290.0, 330.0, 300.0, 260.0, 115.0, 88.0, 60.0, 85.0, 125.0, 180.0, 225.0],
}
PRECIPITATION_SOURCE = "monthly precipitation normals 1991-2020 of the stations the climate temperatures come from (DWD area mean, FMI Jyvaskyla, Aeronautica Militare Roma Ciampino, MeteoSwiss Davos, WMO Marrakech, INMET Manaus), mm per month; values approximate"
REFERENCE_ET = {"wind": 2.0, "radiation_coefficient": 0.16, "pressure": 101.3, "albedo": 0.23, "solar_constant": 0.082, "stefan_boltzmann": 4.903e-9,
                "source": "Allen, Pereira, Raes and Smith 1998, FAO Irrigation and Drainage Paper 56: Penman-Monteith grass reference evapotranspiration (eq. 6) from daily mean, maximum and minimum temperature and relative humidity (eq. 19), solar radiation from the temperature range (eq. 50, kRs 0.16 inland), net radiation (eqs. 38-40) and extraterrestrial radiation (eqs. 21-25); wind 2 m/s where no wind record exists (FAO-56 ch. 3); sea-level pressure"}
GRASS_CROP = {"kc": 1.0, "depletion": 0.5,
              "source": "FAO-56 tables 12 and 22: a grass sward is the reference crop (Kc 1.0 at mid season for hay and extensive pasture); grasses lose transpiration once half the available water is used (p 0.5); the stress coefficient Ks = (TAW - Dr) / ((1 - p) TAW) (eq. 84)"}
SOIL_WATER = {"available": 0.16, "rooting": (0.15, 1.0),
              "source": "FAO-56 table 19: loam and silt loam hold 0.13-0.19 m3 of available water per m3, taken at their middle between field capacity and wilting point; table 22: grass roots reach 0.5-1.0 m where the soil is deep; thin soils on crests and steep ground (soil field 0) hold roots to about 0.15 m (Heimsath et al. 1997, soil production)"}
GROUNDWATER = {"reach": (0.5, 1.5),
               "source": "a water table within about 0.5 m of the root zone meets a grass sward's evapotranspiration by capillary rise, and the supply fades out by about 1.5 m in loam soils (Hillel 1998, Environmental Soil Physics, capillary rise from a water table; Feddes et al. 1988); values approximate"}
WATER_TABLE = {"deepest": 3.0, "source": "the wetness index places the water table: waterlogged ground (moisture 1) has it at the surface and it falls linearly with the index (TOPMODEL, Beven and Kirkby 1979, local saturation deficit linear in the topographic index) to about 3 m on the driest crests"}
SHADE = {"source": "shade takes the radiative term of the Penman-Monteith reference evapotranspiration by its share of the sun; the aerodynamic term stays (FAO-56 eq. 6 split into its two terms)"}
WEATHER_DAY = {"hours": 24.0, "source": "the world's weather stands for the day the scene shows: its rain rate falls through that day"}
MONTH_MIDDLES = numpy.array([15.5 + 30.42 * month for month in range(12)])
SPINUP_YEARS = 2
LEAF_LIFE = {"phyllochron": 110.0, "base": 0.0, "longest": 120,
             "source": "a grass leaf appears every 100-120 degree-days above 0 C (Lemaire and Agnusdei 2000, Leaf tissue turnover and efficiency of herbage utilization) and a tiller keeps about three live leaves, so a leaf lives about 330 degree-days; the dry share of a sward is the water stress its live leaves met over that life"}


def extraterrestrial(latitude, day):
    lat = math.radians(latitude)
    inverse_distance = 1.0 + 0.033 * numpy.cos(2.0 * math.pi * day / DAYS)
    declination = 0.409 * numpy.sin(2.0 * math.pi * day / DAYS - 1.39)
    sunset = numpy.arccos(numpy.clip(-math.tan(lat) * numpy.tan(declination), -1.0, 1.0))
    return 24.0 * 60.0 / math.pi * REFERENCE_ET["solar_constant"] * inverse_distance * (
        sunset * math.sin(lat) * numpy.sin(declination) + math.cos(lat) * numpy.cos(declination) * numpy.sin(sunset))


def saturation_kpa(celsius):
    return 0.6108 * numpy.exp(17.27 * celsius / (celsius + 237.3))


def net_radiation(climate, day, actual):
    high, low = climate.maximum(day), climate.minimum(day)
    above = extraterrestrial(climate.latitude, day)
    solar = REFERENCE_ET["radiation_coefficient"] * numpy.sqrt(numpy.maximum(high - low, 0.0)) * above
    clear = 0.75 * above
    shortwave = (1.0 - REFERENCE_ET["albedo"]) * solar
    longwave = REFERENCE_ET["stefan_boltzmann"] * 0.5 * ((high + 273.16) ** 4 + (low + 273.16) ** 4) * (0.34 - 0.14 * numpy.sqrt(actual)) * (
        1.35 * numpy.minimum(solar / numpy.maximum(clear, 1e-9), 1.0) - 0.35)
    return shortwave - longwave


def reference_et(climate, day):
    radiative, aerodynamic = reference_et_parts(climate, day)
    return radiative + aerodynamic


def reference_et_parts(climate, day):
    mean, high, low = climate.mean(day), climate.maximum(day), climate.minimum(day)
    saturated = 0.5 * (saturation_kpa(high) + saturation_kpa(low))
    actual = climate.normals["humidity"] * saturated
    slope = 4098.0 * saturation_kpa(mean) / (mean + 237.3) ** 2
    gamma = 0.665e-3 * REFERENCE_ET["pressure"]
    wind = REFERENCE_ET["wind"]
    radiation = net_radiation(climate, day, actual)
    lower = slope + gamma * (1.0 + 0.34 * wind)
    radiative = numpy.maximum(0.0, 0.408 * slope * radiation / lower)
    aerodynamic = numpy.maximum(0.0, gamma * 900.0 / (mean + 273.0) * wind * (saturated - actual) / lower)
    return radiative, aerodynamic


def precipitation(climate, day):
    monthly = numpy.asarray(PRECIPITATION[climate.name], dtype=float)
    if climate.latitude < 0.0:
        monthly = numpy.roll(monthly, 6)
    wrapped = numpy.concatenate([MONTH_MIDDLES - DAYS, MONTH_MIDDLES, MONTH_MIDDLES + DAYS])
    return numpy.interp(day, wrapped, numpy.tile(monthly / 30.42, 3))


def available_water(soil):
    low, high = SOIL_WATER["rooting"]
    return 1000.0 * SOIL_WATER["available"] * (low + (high - low) * numpy.asarray(soil, dtype=float))


def capillary_supply(metres_above_water):
    low, high = GROUNDWATER["reach"]
    return 1.0 - numpy.clip((numpy.asarray(metres_above_water, dtype=float) - low) / (high - low), 0.0, 1.0)


def leaf_lifespan(climate, day):
    warmth = max(float(climate.mean(numpy.array([float(day)]))[0]) - LEAF_LIFE["base"], 1.0)
    return int(round(min(LEAF_LIFE["longest"], LEAF_TURNOVER["live_leaves"] * LEAF_LIFE["phyllochron"] / warmth)))


def water_table(metres_above_water, moisture):
    return numpy.minimum(numpy.asarray(metres_above_water, dtype=float), WATER_TABLE["deepest"] * (1.0 - numpy.asarray(moisture, dtype=float)))


def stress(climate, day, soil, metres_above_water, rain_rate=0.0, moisture=0.0, shade=0.0):
    total = available_water(soil)
    readily = GRASS_CROP["depletion"] * total
    supply = capillary_supply(water_table(metres_above_water, moisture))
    year = days()
    radiative, aerodynamic = reference_et_parts(climate, year)
    sunlit = 1.0 - numpy.asarray(shade, dtype=float)
    demand = GRASS_CROP["kc"] * (numpy.multiply.outer(radiative, sunlit) + aerodynamic.reshape((-1,) + (1,) * sunlit.ndim))
    rain = precipitation(climate, year)
    rain[int(day) - 1] += rain_rate * WEATHER_DAY["hours"]
    depletion = numpy.zeros(numpy.broadcast(total, supply, sunlit).shape)
    for _ in range(SPINUP_YEARS - 1):
        depletion, _ = run(depletion, demand, rain, total, readily, supply, 0, len(year))
    span = leaf_lifespan(climate, day)
    first = max(0, int(day) - span)
    depletion, _ = run(depletion, demand, rain, total, readily, supply, 0, first)
    _, stressed = run(depletion, demand, rain, total, readily, supply, first, int(day))
    return stressed / max(int(day) - first, 1)


def coefficient(depletion, total, readily):
    return numpy.clip((total - depletion) / numpy.maximum(total - readily, 1e-9), 0.0, 1.0)


def run(depletion, demand, rain, total, readily, supply, first, last):
    stressed = numpy.zeros_like(depletion)
    for index in range(first, last):
        depletion = numpy.clip(depletion - rain[index], 0.0, total)
        held = coefficient(depletion, total, readily)
        depletion = numpy.clip(depletion + demand[index] * held * (1.0 - supply), 0.0, total)
        stressed = stressed + (1.0 - held) * (1.0 - supply)
    return depletion, stressed
