import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run
from liquid_helpers import dimple

from blendworks_bridge.core import world as world_state
from blendworks_bridge.packs.interiors import interior_daylight
from blendworks_bridge.packs.liquids import liquid_world
from blendworks_bridge.packs.render import world_background

SKY = {"elevation": 35.0, "azimuth": 120.0, "sun_rgb": [3.0, 2.8, 2.5], "sky_irradiance": [0.4, 0.5, 0.7], "sky_mean": [0.2, 0.3, 0.5]}
CLOUDS = {"form": "sheet", "cover": 0.4, "layers": [{"genus": "cumulus", "base": 1200.0, "coverage": 0.4, "wind_direction": 250.0}]}


def fresh_world():
    world = bpy.data.worlds.new("Contract")
    bpy.context.scene.world = world
    return world


def test_the_world_round_trips_under_one_versioned_key(bridge):
    world = fresh_world()
    world_state.write(world, sky=SKY, clouds=CLOUDS, air={"rain": 0.0})
    stored = json.loads(world[world_state.KEY])
    assert stored["version"] == world_state.VERSION and set(stored) == {"version", "sky", "clouds", "air"}
    state = world_state.read(world)
    assert (state.sky, state.clouds, state.air) == (SKY, CLOUDS, {"rain": 0.0})
    assert state.sun == world_state.Sun(35.0, 120.0, (3.0, 2.8, 2.5), (0.4, 0.5, 0.7))
    world_state.write(world, clouds=None)
    assert world_state.read(world).clouds is None and world_state.read(world).sky == SKY


def test_old_scattered_keys_are_read_and_the_first_write_moves_them_under_the_one_key(bridge):
    world = fresh_world()
    world["blendworks_sky"] = json.dumps(SKY, sort_keys=True)
    world["blendworks_clouds"] = json.dumps(CLOUDS, sort_keys=True)
    state = world_state.read(world)
    assert state.sky == SKY and state.clouds == CLOUDS and state.air is None
    assert world_background.describe(world)["kind"] == "sky_clouds"
    world_state.write(world, air={"rain": 0.2})
    assert "blendworks_sky" not in world and "blendworks_clouds" not in world
    assert world_state.read(world) == world_state.World(SKY, CLOUDS, {"rain": 0.2})


def test_a_world_of_another_version_an_unknown_section_or_a_missing_provider_fails_clearly(bridge):
    world = fresh_world()
    world[world_state.KEY] = json.dumps({"version": 99})
    for attempt in (lambda: world_state.read(world), lambda: world_state.write(world, sky=SKY)):
        try:
            attempt()
        except world_state.WorldError as error:
            assert "version 99" in str(error), error
        else:
            raise AssertionError("a world of another version was read")
    try:
        world_state.write(fresh_world(), season="spring")
    except world_state.WorldError as error:
        assert "no section season" in str(error)
    else:
        raise AssertionError("an unknown section was written")
    saved = world_state.PROVIDERS.pop("liquids")
    try:
        assert world_state.liquid_bodies(bpy.context.scene) == []
        world_state.liquids()
    except world_state.WorldError as error:
        assert "no pack provides the world's liquids" in str(error)
    else:
        raise AssertionError("liquids were provided by no pack")
    finally:
        world_state.PROVIDERS["liquids"] = saved


def test_sky_writes_the_world_that_interiors_and_liquids_read(bridge):
    bridge.ok("sky", sun={"elevation": 40.0, "azimuth": 150.0})
    world = bpy.context.scene.world
    assert world_state.KEY in world and "blendworks_sky" not in world
    state = world_state.read(world)
    assert state.sun.elevation == 40.0 and state.sun.azimuth == 150.0
    assert interior_daylight.sky_settings(world) == state.sky
    assert liquid_world.scene_wind(bpy.context.scene)["source"] == "still air (no weather)"
    bridge.ok("weather", preset="hazy", form="sheet", haze=False)
    weather = world_state.weather(bpy.context.scene)
    assert isinstance(weather, world_state.Weather) and weather.source.startswith("weather: storm")
    wind = liquid_world.scene_wind(bpy.context.scene)
    assert (wind["speed"], wind["source"]) == (float(weather.wind_speed), weather.source)
    assert wind["direction"] == float(weather.wind_direction) % 360.0


def test_liquids_register_the_bodies_and_water_that_terrain_vegetation_and_cameras_read(bridge):
    dimple("Land", 6.0, 120, 1.0, 2.0)
    bridge.ok("liquid_body", kind="pond", ground=["Land"], point=[0.0, 0.0, 0.0], name="Pond")
    bodies = world_state.liquid_bodies(bpy.context.scene)
    assert [body.name for body in bodies] == [body.name for body in liquid_world.liquid_objects(bpy.context.scene)] == ["Pond"]
    water = world_state.liquids().water(bodies)
    direct = liquid_world.Water(bodies)
    points = bpy.data.objects["Land"].data.vertices
    sample = numpy.array([tuple(bpy.data.objects["Land"].matrix_world @ vertex.co) for vertex in points])
    assert (water.signed_depth(sample, 5.0) == direct.signed_depth(sample, 5.0)).all()


run(globals())
