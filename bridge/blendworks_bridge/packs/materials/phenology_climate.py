"""Climate of a plant's year: daily temperature and vapour pressure deficit from monthly normals, and day length."""

import math

import numpy

DAYS = 365
WARMEST_DAY = 200
CLIMATE_NORMALS = {
    "temperate": {"january": 0.9, "july": 18.3, "diurnal_range": 8.0, "humidity": 0.78,
                  "source": "DWD Germany area mean 1991-2020; diurnal range and relative humidity, DWD station means"},
    "boreal": {"january": -7.9, "july": 16.6, "diurnal_range": 8.5, "humidity": 0.8,
               "source": "FMI climatological normals 1991-2020, Jyvaskyla airport"},
    "mediterranean": {"january": 8.2, "july": 24.9, "diurnal_range": 10.5, "humidity": 0.66,
                      "source": "Aeronautica Militare normals 1991-2020, Roma Ciampino"},
    "alpine": {"january": -4.6, "july": 12.6, "diurnal_range": 9.5, "humidity": 0.75,
               "source": "MeteoSwiss climate normals 1991-2020, Davos"},
    "arid": {"january": 12.0, "july": 29.0, "diurnal_range": 14.0, "humidity": 0.45,
             "source": "WMO climate normals 1991-2020, Marrakech-Menara"},
    "tropical": {"january": 26.4, "july": 27.2, "diurnal_range": 8.5, "humidity": 0.83,
                 "source": "INMET climate normals 1991-2020, Manaus"},
}
TEMPERATURE_LAG = {"warmest_day": WARMEST_DAY, "source": "mid-latitude air temperature lags insolation by about four weeks (Oke 1987, Boundary Layer Climates)"}
DAYLENGTH_MODEL = {"horizon": 0.8333, "source": "Forsythe et al. 1995, Ecological Modelling 80: CBM day length model, sunrise at the top of the disc with refraction"}
SATURATION = {"a": 610.94, "b": 17.625, "c": 243.04, "source": "Alduchov and Eskridge 1996, Magnus form of the saturation vapour pressure over water, Pa"}


def day_of_year(date):
    year, month, day = (int(part) for part in date.split("-"))
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    starts = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
    return starts[month - 1] + day + (1 if leap and month > 2 else 0) - (1 if leap and month == 12 and day == 31 else 0)


def days():
    return numpy.arange(1, DAYS + 1, dtype=float)


def daylength(latitude, day):
    theta = 0.2163108 + 2.0 * numpy.arctan(0.9671396 * numpy.tan(0.00860 * (numpy.asarray(day, dtype=float) - 186.0)))
    phi = numpy.arcsin(0.39795 * numpy.cos(theta))
    lat = math.radians(latitude)
    horizon = math.radians(DAYLENGTH_MODEL["horizon"])
    cosine = (math.sin(horizon) + math.sin(lat) * numpy.sin(phi)) / (math.cos(lat) * numpy.cos(phi))
    return 24.0 - 24.0 / math.pi * numpy.arccos(numpy.clip(cosine, -1.0, 1.0))


class Climate:
    def __init__(self, climate, latitude, temperatures=None):
        self.name = climate
        self.latitude = latitude
        self.normals = CLIMATE_NORMALS[climate]
        self.monthly = None if temperatures is None else numpy.asarray(temperatures, dtype=float)

    def mean(self, day):
        day = numpy.asarray(day, dtype=float)
        if self.monthly is not None:
            middles = numpy.array([15.5 + 30.42 * month for month in range(12)])
            wrapped = numpy.concatenate([middles - DAYS, middles, middles + DAYS])
            return numpy.interp(day, wrapped, numpy.tile(self.monthly, 3))
        january, july = self.normals["january"], self.normals["july"]
        if self.latitude < 0.0:
            january, july = july, january
        middle, amplitude = (january + july) / 2.0, (july - january) / 2.0
        return middle + amplitude * numpy.cos(2.0 * math.pi * (day - WARMEST_DAY) / DAYS)

    def minimum(self, day):
        return self.mean(day) - self.normals["diurnal_range"] / 2.0

    def maximum(self, day):
        return self.mean(day) + self.normals["diurnal_range"] / 2.0

    def vapour_deficit(self, day):
        actual = self.normals["humidity"] * saturation(self.mean(day))
        return numpy.maximum(saturation(self.maximum(day)) - actual, 0.0)

    def daylength(self, day):
        return daylength(self.latitude, day)


def saturation(celsius):
    return SATURATION["a"] * numpy.exp(SATURATION["b"] * celsius / (celsius + SATURATION["c"]))

