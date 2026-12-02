"""The world contract: sky, clouds, air and phenology kept under one key of the scene's world, and what packs provide from them."""

import json
from dataclasses import dataclass

KEY = "blendworks_world"
VERSION = 1
SECTIONS = ("sky", "clouds", "air", "phenology")
OLD_KEYS = {"sky": "blendworks_sky", "clouds": "blendworks_clouds", "air": "blendworks_weather_air"}
PROVIDERS = {}


class WorldError(ValueError):
    pass


@dataclass(frozen=True)
class Sun:
    elevation: float
    azimuth: float
    sun_rgb: tuple
    sky_irradiance: tuple


@dataclass(frozen=True)
class Weather:
    storm: float
    wind_speed: float
    wind_direction: float
    source: str


@dataclass(frozen=True)
class World:
    sky: dict | None = None
    clouds: dict | None = None
    air: dict | None = None
    phenology: dict | None = None

    @property
    def sun(self):
        if self.sky is None:
            return None
        return Sun(self.sky["elevation"], self.sky["azimuth"], tuple(self.sky["sun_rgb"]), tuple(self.sky["sky_irradiance"]))


def parsed(text):
    try:
        state = json.loads(text)
    except (TypeError, ValueError) as error:
        raise WorldError(f"{KEY} is not JSON: {error}") from error
    if not isinstance(state, dict) or state.get("version") != VERSION:
        raise WorldError(f"{KEY} has version {state.get('version') if isinstance(state, dict) else None}, this core reads version {VERSION}")
    unknown = sorted(set(state) - set(SECTIONS) - {"version"})
    if unknown:
        raise WorldError(f"{KEY} has unknown sections {', '.join(unknown)}")
    return World(**{name: state.get(name) for name in SECTIONS})


def old_section(block, name):
    text = block.get(OLD_KEYS[name]) if name in OLD_KEYS else None
    return json.loads(text) if isinstance(text, str) else None


def read(block):
    if block is None:
        return World()
    if KEY in block:
        return parsed(block[KEY])
    return World(**{name: old_section(block, name) for name in SECTIONS})


def write(block, **sections):
    unknown = sorted(set(sections) - set(SECTIONS))
    if unknown:
        raise WorldError(f"the world has no section {', '.join(unknown)}")
    state = {name: getattr(read(block), name) for name in SECTIONS}
    state.update(sections)
    block[KEY] = json.dumps({"version": VERSION, **{name: value for name, value in state.items() if value is not None}}, sort_keys=True)
    for name in OLD_KEYS:
        if OLD_KEYS[name] in block:
            del block[OLD_KEYS[name]]


def register(name, provider):
    PROVIDERS[name] = provider
    return provider


def provider(name):
    found = PROVIDERS.get(name)
    if found is None:
        raise WorldError(f"no pack provides the world's {name}; the pack that keeps them is not loaded")
    return found


def weather(scene):
    found = PROVIDERS.get("weather")
    return None if found is None else found(scene)


def liquid_bodies(scene):
    found = PROVIDERS.get("liquids")
    return [] if found is None else found.bodies(scene)


def liquids():
    return provider("liquids")
