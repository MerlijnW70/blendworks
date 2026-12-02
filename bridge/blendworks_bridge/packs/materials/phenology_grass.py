"""Grass, sedge and reed phenology: green share from the growing season index, flowering and seed set by thermal time, winter lodging."""

import numpy

from .phenology_climate import DAYS, days

GROWING_SEASON_INDEX = {
    "minimum_temperature": (-2.0, 5.0), "daylength": (10.0, 11.0), "vapour_deficit": (900.0, 4100.0), "window": 21, "threshold": 0.5,
    "source": "Jolly, Nemani and Running 2005, Global Change Biology 11: a generalized, bioclimatic index to predict foliar phenology",
}
THERMAL_TIME = {"base": 5.0, "source": "growing degree days above 5 C from the start of the year (Cannell and Smith 1983, Journal of Applied Ecology 20)"}
LEAF_TURNOVER = {"live_leaves": 3.0, "source": "Lemaire and Chapman 1996, Tissue flows in grazed plant communities: a grass tiller keeps about three live leaves, the oldest senescing as a new one appears"}
LODGING = {"source": "dead culms and leaves collapse, and reed blades break off the dead culms within weeks of the first frosts, under frost, snow and wind through the winter (Haslam 1972, Journal of Ecology 60, Phragmites; Grime, Hodgson and Hunt 2007, Comparative Plant Ecology)"}
GRASS_GROUPS = {
    "meadow_grass": {"stalks_die_after_seed": True, "winter_green": 0.55, "lodging_frost_days": 45.0, "leaf_shed_frost_days": 45.0, "wetland": False, "heading": 350.0, "ripe": 700.0, "flowering_share": 0.1,
                     "source": "short perennial swards (Lolium, Festuca, Poa) stay half green through a temperate winter and head from late May (Grime, Hodgson and Hunt 2007)"},
    "tall_grass": {"stalks_die_after_seed": True, "winter_green": 0.2, "lodging_frost_days": 45.0, "leaf_shed_frost_days": 45.0, "wetland": False, "heading": 450.0, "ripe": 850.0, "flowering_share": 0.3,
                   "source": "unmown hay meadow grasses (Arrhenatherum, Dactylis, Alopecurus) head in early June and their flowering tillers die after seed set (Grime, Hodgson and Hunt 2007)"},
    "steppe_grass": {"stalks_die_after_seed": True, "winter_green": 0.1, "lodging_frost_days": 45.0, "leaf_shed_frost_days": 45.0, "wetland": False, "heading": 300.0, "ripe": 650.0, "flowering_share": 0.2,
                     "source": "bunch grasses of dry steppe set seed early and dry out in the summer drought (Jolly et al. 2005, vapour deficit limit)"},
    "wet_grass": {"stalks_die_after_seed": False, "winter_green": 0.15, "lodging_frost_days": 45.0, "leaf_shed_frost_days": 45.0, "wetland": True, "heading": 450.0, "ripe": 850.0, "flowering_share": 0.3,
                  "source": "Phalaris arundinacea and other tall grasses of wet banks keep their flowering culms green until the autumn frosts, as water never limits them (Lavergne and Molofsky 2004, Critical Reviews in Plant Sciences 23; Grime, Hodgson and Hunt 2007)"},
    "sedge": {"stalks_die_after_seed": True, "winter_green": 0.35, "lodging_frost_days": 25.0, "leaf_shed_frost_days": 25.0, "wetland": True, "heading": 150.0, "ripe": 450.0, "flowering_share": 0.15,
              "source": "Carex acuta and C. elata flower April to June and keep part of their leaves green over winter while the rest lies flattened by the first frosts (Jermy et al. 2007, Sedges of the British Isles)"},
    "reed": {"stalks_die_after_seed": False, "remnants_until": 250.0, "winter_green": 0.0, "lodging_frost_days": 150.0, "leaf_shed_frost_days": 30.0, "wetland": True, "heading": 1150.0, "ripe": 1450.0, "flowering_share": 0.6,
             "source": "Phragmites australis: aerial shoots die each autumn, panicles emerge in late July and August and stand through the winter on dead culms until spring gales break them as the new shoots grow (Haslam 1972)"},
    "moss": {"stalks_die_after_seed": False, "winter_green": 1.0, "lodging_frost_days": 45.0, "leaf_shed_frost_days": 45.0, "wetland": False, "heading": None, "ripe": None, "flowering_share": 0.0,
             "source": "mosses keep their green shoots all year and only pale when dry (Proctor 2000, Bryologist 103)"},
    "dead": {"stalks_die_after_seed": False, "winter_green": 0.0, "lodging_frost_days": 45.0, "leaf_shed_frost_days": 45.0, "wetland": False, "heading": None, "ripe": None, "flowering_share": 0.0, "always_dead": True,
             "source": "thatch and drift: dead plant matter whatever the date"},
}
KIND_GROUPS = {"culm": "meadow_grass", "grass": "meadow_grass", "tuft": "meadow_grass", "sedge": "sedge", "reed": "reed"}


def ramp(values, low, high):
    return numpy.clip((numpy.asarray(values, dtype=float) - low) / (high - low), 0.0, 1.0)


def circular_mean(values, window):
    padded = numpy.concatenate([values[-window:], values, values[:window]])
    kernel = numpy.ones(window) / window
    smoothed = numpy.convolve(padded, kernel, mode="same")
    return smoothed[window:window + len(values)]


def growing_season_index(climate, wetland=False):
    rule = GROWING_SEASON_INDEX
    year = days()
    temperature = ramp(climate.minimum(year), *rule["minimum_temperature"])
    light = ramp(climate.daylength(year), *rule["daylength"])
    dryness = 1.0 if wetland else 1.0 - ramp(climate.vapour_deficit(year), *rule["vapour_deficit"])
    return circular_mean(temperature * light * dryness, rule["window"])


def thermal_time(climate):
    year = days()
    start = 1 if climate.latitude >= 0.0 else 182
    order = (numpy.arange(DAYS) + start - 1) % DAYS
    daily = numpy.maximum(climate.mean(year[order]) - THERMAL_TIME["base"], 0.0)
    summed = numpy.empty(DAYS)
    summed[order] = numpy.cumsum(daily)
    return summed


def frost_days_since(climate, start_day):
    frost = (climate.minimum(days()) < 0.0).astype(float)
    order = (numpy.arange(DAYS) + start_day) % DAYS
    counted = numpy.empty(DAYS)
    counted[order] = numpy.cumsum(frost[order])
    return counted


def crossings(series, threshold):
    above = series >= threshold
    rising = numpy.nonzero(above & ~numpy.roll(above, 1))[0]
    falling = numpy.nonzero(~above & numpy.roll(above, 1))[0]
    return (int(rising[0]) + 1 if len(rising) else None), (int(falling[0]) + 1 if len(falling) else None)


class GrassYear:
    def __init__(self, climate, group):
        self.group = group
        self.rule = GRASS_GROUPS[group]
        self.index = growing_season_index(climate, self.rule["wetland"])
        self.thermal = thermal_time(climate)
        winter = self.rule["winter_green"]
        self.green = numpy.zeros(DAYS) if self.rule.get("always_dead") else winter + (1.0 - winter) * self.index
        self.greenup, self.senescence_end = crossings(self.index, GROWING_SEASON_INDEX["threshold"])
        self.peak = int(numpy.argmax(self.index)) + 1
        self.onset = self.senescence_onset()
        self.flowering = self.flowering_curve()
        self.lodging = self.lodging_curve(climate)
        self.shedding = self.lodging_curve(climate, "leaf_shed_frost_days")

    def senescence_onset(self):
        after = numpy.roll(self.index, -self.peak)
        below = numpy.nonzero(after < 0.9 * self.index.max())[0]
        return None if not len(below) else int((self.peak + below[0]) % DAYS) + 1

    def flowering_curve(self):
        if self.rule["heading"] is None or self.thermal[-1] < self.rule["heading"]:
            return numpy.zeros(DAYS)
        return ramp(self.thermal, self.rule["heading"], self.rule["heading"] + 0.25 * (self.rule["ripe"] - self.rule["heading"]))

    def ripeness_curve(self):
        if self.rule["ripe"] is None or self.thermal[-1] < self.rule["ripe"]:
            return numpy.zeros(DAYS)
        return ramp(self.thermal, self.rule["heading"] + 0.5 * (self.rule["ripe"] - self.rule["heading"]), self.rule["ripe"])

    def lodging_curve(self, climate, key="lodging_frost_days"):
        end = self.senescence_end if self.senescence_end is not None else self.peak
        return 1.0 - numpy.exp(-frost_days_since(climate, end - 1) / self.rule[key])

    def state(self, day):
        at = (day - 1) % DAYS
        dead = 1.0 - float(self.green[at])
        share = self.rule["flowering_share"]
        growing = self.index[at] >= GROWING_SEASON_INDEX["threshold"]
        lodged = 0.0 if growing else float(self.lodging[at])
        heads, ripe, stalks_dead = 0.0, 0.0, 0.0
        if self.rule["heading"] is not None:
            heads = float(self.flowering[at])
            ripe = float(self.ripeness_curve()[at])
            stalks_dead = share * ripe if self.rule["stalks_die_after_seed"] else 0.0
            if heads <= 0.0:
                heads = (1.0 - float(self.lodging[at])) * (1.0 - float(ramp(self.thermal[at], 0.0, self.rule.get("remnants_until", self.rule["heading"]))))
                ripe = 1.0
                stalks_dead = share * heads
        standing_dead = min(1.0, max(0.0, stalks_dead + (1.0 - stalks_dead) * dead))
        turnover = 1.0 / (LEAF_TURNOVER["live_leaves"] + 1.0)
        return {
            "group": self.group,
            "green": round(1.0 - standing_dead, 4),
            "standing_dead": round(standing_dead, 4),
            "dry_tips": round(min(1.0, turnover + (1.0 - turnover) * standing_dead), 4),
            "seed_heads": round(share * heads, 4),
            "ripe": round(ripe, 4),
            "lodged": round(lodged * standing_dead, 4),
            "shed": round(0.0 if growing else float(self.shedding[at]), 4),
        }

    def dates(self):
        return {"green_up": self.greenup, "peak": self.peak, "senescence_onset": self.onset, "senescence_end": self.senescence_end,
                "heading": first_day(self.flowering > 0.0), "seed_set": first_day(self.ripeness_curve() >= 1.0)}


def first_day(mask):
    found = numpy.nonzero(mask)[0]
    return int(found[0]) + 1 if len(found) else None
