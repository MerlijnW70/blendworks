"""What renders and cameras ask of the scene's haze, clouds, light, liquids and ground cover, through the hooks the packs fill; a scene without the pack has none of it."""

import contextlib

from ...core import hooks
from ...core.errors import bad_args


class NoAtmosphere:
    def stored(self, scene):
        return None

    def hidden(self, scene, settings):
        return contextlib.nullcontext()


class NoCloudForm:
    active = False

    def __enter__(self):
        return self

    def __exit__(self, *failure):
        return False


class NoClouds:
    def final_form(self, scene):
        return NoCloudForm()

    def report(self, scene):
        return None


def first(hook, default):
    found = hook.contributions()
    return found[0] if found else default


def atmosphere():
    return first(hooks.ATMOSPHERE, NoAtmosphere())


def clouds():
    return first(hooks.CLOUD_RENDERING, NoClouds())


def illuminant(scene):
    found = first(hooks.ILLUMINANT, None)
    return None if found is None else found(scene)


def configure_liquids(scope, scene):
    found = first(hooks.LIQUID_RENDERING, None)
    return None if found is None else found(scope, scene)


def remove_weather(scene):
    found = first(hooks.WEATHER_REMOVAL, None)
    return [] if found is None else found(scene)


def occluders(target, spec, depsgraph, scene):
    found = first(hooks.OCCLUDERS, None)
    if found is None:
        raise bad_args("predicting how ground cover dims the view needs the pack that grows ground cover")
    return found(target, spec, depsgraph, scene)
