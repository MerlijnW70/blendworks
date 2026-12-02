"""Tree phenology: leaf-out by thermal time, autumn colouring and leaf fall by photoperiod-triggered cold degree days, litter by decay."""

import numpy

from .phenology_climate import DAYS, Climate, days
from .phenology_grass import thermal_time

LEAF_OUT = {"expansion": 150.0, "young": 350.0, "fitted_to": "REFERENCE_SITE dates: F*, Y_crit and the leaf fall sum are the sums the model reaches there on the observed dates",
            "source": "budburst when growing degree days above 5 C from 1 January reach the species' sum F* (Cannell and Smith 1983; Hanninen 1990); "
                      "leaves expand over about 150 degree days and stay pale and soft for about 350"}
SENESCENCE = {"daylength_start": 13.5, "base": 20.0, "temperature_power": 1, "daylength_power": 1,
              "source": "Delpierre et al. 2009, Agricultural and Forest Meteorology 149: colouring is triggered once the day is shorter than P_start and "
                        "proceeds by the sum of (T_b - T)^x (P / P_start)^y; the 50 % colouring date is reached at Y_crit, the error up to 10.3 days "
                        "for Quercus and 13.0 days for Fagus; P_start and T_b within the fitted ranges of Archetti et al. 2013, x = y = 1"}
STATED_ERROR = {"colouring": 13.0, "leaf_out": 10.0, "fall": 13.0}
LITTER_DECAY = {"rate": 0.5, "source": "Olson 1963, Ecology 44: leaf litter decays exponentially, k about 0.5 per year for temperate deciduous litter (Berg and McClaugherty 2008)"}
REFERENCE_SITE = {"climate": "temperate", "latitude": 51.0,
                  "source": "DWD phenological network, Germany area means 1991-2020 (oak colouring 1981-2010); the climate is the DWD area mean the same period"}
TREE_SPECIES = {
    "oak": {"habit": "deciduous", "leaf_out_sum": 124.0, "colouring_sum": 273.0, "fall_sum": 437.0, "anthocyanin": 1.0, "browning": 0.6,
            "reference": {"leaf_out": "04-28", "colouring": "10-16", "fall": "11-04"}},
    "birch": {"habit": "deciduous", "leaf_out_sum": 47.0, "colouring_sum": 189.0, "fall_sum": 374.0, "anthocyanin": 0.0, "browning": 0.15,
              "reference": {"leaf_out": "04-12", "colouring": "10-05", "fall": "10-28"}},
    "maple": {"habit": "deciduous", "leaf_out_sum": 58.0, "colouring_sum": 241.0, "fall_sum": 392.0, "anthocyanin": 4.0, "browning": 0.2,
              "reference": {"leaf_out": "04-15", "colouring": "10-12", "fall": "10-30"}},
    "willow": {"habit": "deciduous", "leaf_out_sum": 40.0, "colouring_sum": 306.0, "fall_sum": 474.0, "anthocyanin": 0.0, "browning": 0.25,
               "reference": {"leaf_out": "04-10", "colouring": "10-20", "fall": "11-08"}},
    "hazel": {"habit": "deciduous", "leaf_out_sum": 25.0, "colouring_sum": 289.0, "fall_sum": 446.0, "anthocyanin": 0.0, "browning": 0.3,
              "reference": {"leaf_out": "04-05", "colouring": "10-18", "fall": "11-05"}},
    "hawthorn": {"habit": "deciduous", "leaf_out_sum": 33.0, "colouring_sum": 241.0, "fall_sum": 410.0, "anthocyanin": 5.0, "browning": 0.3,
                 "reference": {"leaf_out": "04-08", "colouring": "10-12", "fall": "11-01"}},
    "elder": {"habit": "deciduous", "leaf_out_sum": 8.0, "colouring_sum": 226.0, "fall_sum": 392.0, "anthocyanin": 3.0, "browning": 0.2,
              "reference": {"leaf_out": "03-28", "colouring": "10-10", "fall": "10-30"}},
    "sallow": {"habit": "deciduous", "leaf_out_sum": 47.0, "colouring_sum": 265.0, "fall_sum": 419.0, "anthocyanin": 0.0, "browning": 0.25,
               "reference": {"leaf_out": "04-12", "colouring": "10-15", "fall": "11-02"}},
    "pine": {"habit": "evergreen"},
    "olive": {"habit": "evergreen"},
}
REFERENCE_SOURCES = {"oak": "DWD: Quercus robur leaf unfolding, leaf colouring and leaf fall", "birch": "DWD: Betula pendula", "maple": "PEP725 central Europe: Acer platanoides",
                     "willow": "PEP725 central Europe: Salix alba", "hazel": "DWD: Corylus avellana leaf unfolding; PEP725 colouring and fall",
                     "hawthorn": "PEP725 central Europe: Crataegus monogyna", "elder": "DWD: Sambucus nigra leaf unfolding; PEP725 colouring and fall",
                     "sallow": "PEP725 central Europe: Salix caprea"}


def season_order(climate):
    start = 0 if climate.latitude >= 0.0 else 181
    return (numpy.arange(DAYS) + start) % DAYS


def senescence_sum(climate):
    rule = SENESCENCE
    year = days()
    light = climate.daylength(year)
    order = season_order(climate)
    longest = int(numpy.argmax(light[order]))
    counted = numpy.zeros(DAYS)
    for step, index in enumerate(order):
        if step <= longest or light[index] >= rule["daylength_start"]:
            continue
        cold = max(rule["base"] - float(climate.mean(index + 1)), 0.0) ** rule["temperature_power"]
        counted[index] = cold * (light[index] / rule["daylength_start"]) ** rule["daylength_power"]
    summed = numpy.empty(DAYS)
    summed[order] = numpy.cumsum(counted[order])
    return summed


def ramp(values, low, high):
    return numpy.clip((numpy.asarray(values, dtype=float) - low) / (high - low), 0.0, 1.0)


class TreeYear:
    def __init__(self, climate, species):
        self.species = species
        self.rule = TREE_SPECIES[species]
        self.climate = climate
        self.evergreen = self.rule["habit"] == "evergreen"
        if self.evergreen:
            return
        self.thermal = thermal_time(climate)
        self.cold = senescence_sum(climate)
        self.unfolded = ramp(self.thermal, self.rule["leaf_out_sum"], self.rule["leaf_out_sum"] + LEAF_OUT["expansion"])
        self.young = 1.0 - ramp(self.thermal, self.rule["leaf_out_sum"], self.rule["leaf_out_sum"] + LEAF_OUT["young"])
        colouring, fall = self.rule["colouring_sum"], self.rule["fall_sum"]
        self.coloured = ramp(self.cold, 0.0, 2.0 * colouring)
        self.fallen = ramp(self.cold, colouring, 2.0 * fall - colouring)
        self.carried = self.decayed_litter()

    def decayed_litter(self):
        order = season_order(self.climate)
        steps = numpy.arange(DAYS)
        fall_step = int(numpy.argmin(numpy.abs(self.fallen[order] - 0.5)))
        age = ((steps - fall_step) % DAYS) / DAYS + (steps >= fall_step)
        rate = LITTER_DECAY["rate"]
        carried = numpy.empty(DAYS)
        carried[order] = numpy.exp(-rate * age) / (1.0 - numpy.exp(-rate))
        return carried

    def state(self, day):
        if self.evergreen:
            return {"species": self.species, "evergreen": True, "leaves": 1.0, "colour": 0.0, "fallen": 0.0, "young": 0.0, "litter": 1.0}
        at = (day - 1) % DAYS
        unfolded = float(self.unfolded[at])
        before_leaf_out = unfolded <= 0.0
        fallen = 1.0 if before_leaf_out else float(self.fallen[at])
        return {
            "species": self.species, "evergreen": False,
            "leaves": round(unfolded * (1.0 - fallen), 4),
            "colour": round(0.0 if before_leaf_out else float(self.coloured[at]), 4),
            "fallen": round(fallen, 4),
            "young": round(float(self.young[at]) * unfolded, 4),
            "litter": round(self.litter(at), 4),
        }

    def litter(self, at):
        return float(self.fallen[at]) + float(self.carried[at])

    def dates(self):
        if self.evergreen:
            return {}
        order = season_order(self.climate)
        return {"leaf_out": crossing(self.thermal, order, self.rule["leaf_out_sum"]), "colouring": crossing(self.coloured, order, 0.5), "fall": crossing(self.fallen, order, 0.5),
                "bare": crossing(self.fallen, order, 1.0)}


def crossing(series, order, level):
    found = numpy.nonzero(series[order] >= level)[0]
    return int(order[found[0]]) + 1 if len(found) else None


def reference_climate():
    return Climate(REFERENCE_SITE["climate"], REFERENCE_SITE["latitude"])
