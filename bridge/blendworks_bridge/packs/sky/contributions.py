"""Sky contributions to the core: the weather of the world, the objects and wet materials of the weather, and the haze, clouds
and light that renders and cameras probe."""

from ...core import hooks, world as world_state
from . import atmosphere_haze, cloud_forms, sky_world, weather_objects, weather_wet, weather_wind, wind_gusts


def weather_owned(obj):
    return weather_objects.kind_of(obj) is not None


class Atmosphere:
    def stored(self, scene):
        return atmosphere_haze.stored(scene)

    def hidden(self, scene, settings):
        return atmosphere_haze.VolumeHidden(scene, settings)

    def depth(self, scene, camera, rgb, depth, settings):
        return atmosphere_haze.depth_haze(scene, camera, rgb, depth, settings)

    def domain(self, settings):
        return atmosphere_haze.domain_object(settings)


class CloudRendering:
    def final_form(self, scene):
        return cloud_forms.FinalForm(scene)

    def report(self, scene):
        return cloud_forms.cloud_report(scene)


world_state.register("weather", weather_wind.weather)
world_state.register("gusts", wind_gusts.gust_field)
hooks.EXPORT_SKIPS.add(10, atmosphere_haze.is_domain)
hooks.SKY_OBJECTS.add(10, weather_owned)
hooks.WET_MATERIALS.add(10, weather_wet.apply_shore)
hooks.WEATHER_REMOVAL.add(10, weather_objects.remove_all)
hooks.ATMOSPHERE.add(10, Atmosphere())
hooks.CLOUD_RENDERING.add(10, CloudRendering())
hooks.ILLUMINANT.add(10, sky_world.illuminant)
