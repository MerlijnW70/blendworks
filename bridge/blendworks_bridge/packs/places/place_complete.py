"""Completes a place plan from rules: every missing field gets a value and the rule that chose it, and every gap is reported."""

import difflib
import re

from . import place_rules as rules
from .place_elements import resolve

WEATHER_NEAREST = {"snow": "overcast", "snowfall": "overcast", "sleet": "light_rain", "fog": "hazy", "mist": "hazy", "drizzle": "light_rain",
                   "rain": "light_rain", "storm": "thunderstorm", "sunny": "clear", "cloudy": "overcast", "showers": "light_rain"}
YEAR = 2026
CLOCK_TIME = re.compile(r"^\d{1,2}:\d{2}(:\d{2})?$")


class Completion:
    def __init__(self, plan, catalog):
        self.plan = plan
        self.elements = catalog["elements"]
        self.rules = {}
        self.gaps = []

    def decide(self, field, value, rule):
        self.rules[field] = rule
        return value

    def place(self):
        asked = self.plan["place"].strip().lower().replace(" ", "_")
        if asked in rules.PLACE_TYPES:
            return self.decide("place", asked, "plan")
        known, note = rules.PLACE_NEAREST.get(asked) or (next(iter(difflib.get_close_matches(asked, rules.PLACE_TYPES, 1, 0.8)), None), "a near spelling")
        self.gaps.append({"kind": "place", "asked": self.plan["place"], "reason": "no place type composes it", "nearest": known or "no alternative",
                          "note": note if known else "no place type shares its nature"})
        if known is None:
            return self.decide("place", None, f"nothing composes a {self.plan['place']}")
        return self.decide("place", known, f"nearest supported place type to {self.plan['place']}: {note}")

    def location(self):
        given = dict(self.plan.get("location", {}))
        if "climate" in given:
            climate = self.decide("location.climate", given["climate"], "plan")
        elif "latitude" in given:
            climate = self.decide("location.climate", rules.climate_at(given["latitude"]), "climate band of the latitude")
        else:
            climate = self.decide("location.climate", "temperate", "default climate")
        latitude = given.get("latitude", rules.CLIMATE_RULES[climate]["latitude"])
        self.decide("location.latitude", latitude, "plan" if "latitude" in given else f"typical latitude of the {climate} zone")
        longitude = given.get("longitude", 0.0)
        self.decide("location.longitude", longitude, "plan" if "longitude" in given else "prime meridian, clock time is solar time")
        return {"latitude": latitude, "longitude": longitude, "climate": climate}

    def season(self, latitude):
        if "season" in self.plan:
            return self.decide("season", self.plan["season"], "plan")
        if "date" in self.plan:
            month = int(self.plan["date"][5:7])
            northern = ("winter", "winter", "spring", "spring", "spring", "summer", "summer", "summer", "autumn", "autumn", "autumn", "winter")[month - 1]
            found = northern if latitude >= 0 else rules.SOUTHERN_SEASON[northern]
            return self.decide("season", found, "month of the date")
        return self.decide("season", "summer", "default season")

    def date(self, season, latitude):
        if "date" in self.plan:
            return self.decide("date", self.plan["date"], "plan")
        named = season if latitude >= 0 else rules.SOUTHERN_SEASON[season]
        return self.decide("date", f"{YEAR}-{rules.SEASON_RULES[named]['date']}", f"middle of {season} in the {'northern' if latitude >= 0 else 'southern'} hemisphere")

    def time(self, kind):
        if "time" in self.plan:
            value = self.plan["time"].strip().lower().replace(" ", "_")
            if value in rules.CLOCK or CLOCK_TIME.match(value):
                return self.decide("time", value, "plan")
            self.gaps.append({"kind": "time", "asked": self.plan["time"], "reason": "neither a named time nor HH:MM", "nearest": rules.DEFAULT_TIME[kind]})
        return self.decide("time", rules.DEFAULT_TIME[kind], f"default time of a {kind}")

    def sun(self, kind, time, location, date):
        if kind == "studio":
            return self.decide("sun", None, "a studio is lit by its own lamps")
        if "sun" in self.plan:
            return self.decide("sun", dict(self.plan["sun"]), "plan")
        calendar = CLOCK_TIME.match(time or "") or "date" in self.plan or "latitude" in self.plan.get("location", {})
        if not calendar and time in rules.CLOCK:
            return self.decide("sun", {"time_of_day": time}, f"typical mid-latitude sun at {time}")
        clock = rules.CLOCK.get(time, time)
        return self.decide("sun", {"date": date, "time": clock, "latitude": location["latitude"], "longitude": location["longitude"]},
                           "solar position at the date, clock time and location")

    def weather(self, kind):
        if kind == "studio":
            return self.decide("weather", None, "a studio has no weather")
        if "weather" not in self.plan:
            return self.decide("weather", rules.DEFAULT_WEATHER[kind], f"default weather of a {kind}")
        asked = self.plan["weather"].strip().lower().replace(" ", "_")
        if asked in rules.WEATHER_NAMES:
            return self.decide("weather", asked, "plan")
        known = WEATHER_NEAREST.get(asked) or next(iter(difflib.get_close_matches(asked, rules.WEATHER_NAMES, 1, 0.6)), None) or "overcast"
        self.gaps.append({"kind": "weather", "asked": self.plan["weather"], "reason": "the sky pack has no such weather", "nearest": known})
        return self.decide("weather", known, f"nearest weather to {self.plan['weather']}")

    def foliage(self, season):
        state = rules.SEASON_RULES[season]["foliage"]
        if state not in rules.FOLIAGE_BUILT:
            self.gaps.append({"kind": "season", "asked": f"{state} foliage in {season}", "reason": "the tree packs grow summer foliage only", "nearest": "full foliage"})
        return self.decide("foliage", state, f"foliage of {season}")

    def camera(self, place, kind):
        given = dict(self.plan.get("camera", {}))
        views = given.get("views") or self.type_rule(place, kind)["views"]
        self.decide("camera.views", views, "plan" if "views" in given else f"views of a {place}")
        mood = self.decide("camera.mood", given.get("mood", "wide"), "plan" if "mood" in given else "default mood")
        camera = {"views": list(views), "mood": mood}
        if "eye_height" in given:
            camera["eye_height"] = given["eye_height"]
        return camera

    def type_rule(self, place, kind):
        if kind == "landscape":
            return rules.LANDSCAPE_RULES[place]
        if kind == "interior":
            return dict(rules.ROOM_RULES[place], views=["room"])
        return rules.STUDIO_RULES[place]

    def element_list(self, place, kind):
        rule = self.type_rule(place, kind)
        wants = [{"what": what} for what in rule.get("wants", [])]
        if wants:
            self.decide("wants", rule["wants"], f"fittings every {place} has")
        if "elements" in self.plan:
            self.decide("elements", None, "plan")
            return list(self.plan["elements"]) + wants
        defaults = rule.get("elements") or rule.get("furniture") or []
        self.decide("elements", None, f"elements of a {place}")
        return [{"what": what} for what in defaults] + wants

    def resolved(self, entries, place, kind):
        found = []
        for entry in entries:
            parts, gaps = resolve(entry, self.elements, place, kind)
            found.extend(parts)
            self.gaps.extend(gaps)
        return found

    def species(self, climate, found):
        named = [item["args"]["species"] for item in found if "species" in item["args"]]
        trees = named or rules.CLIMATE_RULES[climate]["trees"]
        self.decide("species", trees, "trees the plan names" if named else f"trees of the {climate} zone")
        return {"near": trees, "far": named or rules.CLIMATE_RULES[climate]["far_trees"]}

    def run(self):
        place = self.place()
        if place is None:
            return {"place": None, "kind": None, "elements": [], "rules": self.rules}, self.gaps
        kind = rules.kind_of(place)
        location = self.location()
        season = self.season(location["latitude"])
        date = self.date(season, location["latitude"])
        time = self.time(kind) if kind != "studio" else self.decide("time", None, "a studio has no time of day")
        quality = self.decide("quality", self.plan.get("quality", "preview"), "plan" if "quality" in self.plan else "default quality")
        seed = self.decide("seed", self.plan.get("seed", rules.DEFAULT_SEED), "plan" if "seed" in self.plan else "default seed")
        found = self.resolved(self.element_list(place, kind), place, kind)
        completed = {"place": place, "kind": kind, "location": location, "season": season, "date": date, "time": time,
                     "sun": self.sun(kind, time, location, date), "weather": self.weather(kind), "foliage": self.foliage(season),
                     "camera": self.camera(place, kind), "quality": quality, "seed": seed, "elements": found,
                     "species": self.species(location["climate"], found), "cover": rules.CLIMATE_RULES[location["climate"]]["cover"]}
        if kind == "landscape":
            completed["extent"] = self.decide("extent", self.plan.get("extent", rules.LANDSCAPE_RULES[place]["extent"]),
                                              "plan" if "extent" in self.plan else f"extent of a {place}")
        completed["rules"] = self.rules
        return completed, self.gaps


def complete(plan, catalog):
    return Completion(plan, catalog).run()
