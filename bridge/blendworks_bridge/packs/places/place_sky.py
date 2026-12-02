"""The place's weather and sun: one weather call sets the sky, the air and the wind; when it wets, it is set again last so the rain wets every material."""

from . import place_rules
from ..sky import sky_sun, weather_continuum


def sun_args(plan):
    sun = plan["sun"]
    if sun is None:
        return {}
    if "time_of_day" in sun:
        return {"time_of_day": sun["time_of_day"]}
    if "elevation" in sun:
        return {"sun": {"elevation": sun["elevation"], "azimuth": sun["azimuth"]}}
    return {"sun": {key: sun[key] for key in ("date", "time", "latitude", "longitude")}}


def weather_args(site, form):
    return {"preset": site.plan["weather"], **sun_args(site.plan), "form": form, "seed": site.seed("weather"), "haze": False}


def weather(site, form):
    site.call.working_on("weather")
    site.weather_args = weather_args(site, form)
    made = site.call("weather", **site.weather_args)
    site.wet = made["wet"]["wetness"] > 0.0
    site.sun_elevation = float(made["sun"]["elevation"])
    return {key: made[key] for key in ("preset", "storm", "sun", "cover", "visibility", "rain", "wet")}


def wet_everything(site):
    if not getattr(site, "wet", False):
        return None
    site.call.working_on("weather")
    made = site.call("weather", **site.weather_args)
    return {"wet": made["wet"]}


def sun_angles(plan):
    sun = plan["sun"]
    if "elevation" in sun:
        return {"elevation": sun["elevation"], "azimuth": sun["azimuth"]}
    if "time_of_day" in sun:
        return dict(weather_continuum.TIMES[sun["time_of_day"]])
    found = sky_sun.solar_position(sun["date"], sun["time"], sun["latitude"], sun["longitude"], round(sun["longitude"] / 15.0))
    return {"elevation": round(found["elevation"], 4), "azimuth": round(found["azimuth"], 4)}


def twilight(site):
    rule = place_rules.TWILIGHT
    if getattr(site, "sun_elevation", 0.0) >= rule["sun_below"]:
        return None
    site.call.working_on("camera")
    for shot in site.shots:
        site.call("camera_setup", name=shot["camera"], exposure_compensation=rule["compensation"])
    return {"compensation": rule["compensation"], "basis": rule["basis"]}
