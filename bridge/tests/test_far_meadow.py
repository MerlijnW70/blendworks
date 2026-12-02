import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

import bpy
import numpy

from cover_helpers import attribute_of
from meadow_helpers import fields_of, uv_grid_mesh
from natural_stats import baked_pixels
from blendworks_bridge.packs.cover import cover_ground, riparian
from blendworks_bridge.packs.cover.cover_far_shading import FAR_GAIN_MODE
from blendworks_bridge.packs.materials import phenology_climate, phenology_water

PIXELS = 96
DRY_SUMMER = {"date": "2026-07-20", "latitude": 41.8, "climate": "mediterranean"}
COUNT = 61
SIZE = 300.0
GRASS = {"name": "grass", "element": "grass", "density": 30.0, "variants": 1, "form": "cards"}
CITED_ET = {"temperate_july": (3.0, 3.8), "temperate_year": (550.0, 650.0), "mediterranean_july": (4.0, 7.0), "winter_most": 1.0, "mediterranean_summer_stress": 0.6,
            "source": "grass reference evapotranspiration (FAO Penman-Monteith): Germany about 600 mm a year and 3-3.5 mm per day in July (DWD agrometeorological normals 1991-2020); sub-humid Mediterranean summer 4-7 mm per day, winter under 1 mm in temperate climates (FAO-56 table 2); Mediterranean grassland dries through the rainless summer and greens with the autumn rains (Joffre and Rambal 1993, Ecology 74)"}


def straw_ratio(rgb):
    return rgb[..., 0] / numpy.maximum(rgb[..., 1], 1e-6)


def climate(name, latitude):
    return phenology_climate.Climate(name, latitude)


def test_one_water_balance_dries_thin_upland_most_deep_soil_less_and_a_lakeside_never(_bridge):
    july = climate("temperate", 52.0)
    thin, deep, lakeside = (float(phenology_water.stress(july, 191, soil, above)) for soil, above in ((0.0, 5.0), (1.0, 5.0), (0.5, 0.3)))
    assert thin > deep and thin > 0.0 and lakeside == 0.0, (thin, deep, lakeside)
    waterlogged = float(phenology_water.stress(july, 191, 0.0, 5.0, 0.0, 0.95))
    shaded = float(phenology_water.stress(july, 191, 0.0, 5.0, 0.0, 0.0, 0.8))
    assert waterlogged == 0.0 and shaded < thin, (waterlogged, shaded, thin)
    assert "FAO" in phenology_water.GRASS_CROP["source"] and "Hillel" in phenology_water.GROUNDWATER["source"]


def test_reference_evapotranspiration_is_the_cited_summer_demand(_bridge):
    temperate = float(phenology_water.reference_et(climate("temperate", 52.0), numpy.array([191.0]))[0])
    mediterranean = float(phenology_water.reference_et(climate("mediterranean", 41.8), numpy.array([191.0]))[0])
    winter = float(phenology_water.reference_et(climate("temperate", 52.0), numpy.array([15.0]))[0])
    assert CITED_ET["temperate_july"][0] <= temperate <= CITED_ET["temperate_july"][1], temperate
    assert CITED_ET["mediterranean_july"][0] <= mediterranean <= CITED_ET["mediterranean_july"][1], mediterranean
    assert winter < CITED_ET["winter_most"], winter
    year = float(phenology_water.reference_et(climate("temperate", 52.0), numpy.arange(1.0, 366.0)).sum())
    assert CITED_ET["temperate_year"][0] <= year <= CITED_ET["temperate_year"][1], year


def test_a_wet_season_keeps_the_sward_green_and_a_dry_season_dries_it(_bridge):
    rome = climate("mediterranean", 41.8)
    assert float(phenology_water.stress(rome, 15, 0.5, 5.0)) == 0.0
    assert float(phenology_water.stress(rome, 200, 0.5, 5.0)) > CITED_ET["mediterranean_summer_stress"]
    davos = climate("alpine", 46.8)
    assert float(phenology_water.stress(davos, 200, 0.5, 5.0)) == 0.0
    assert float(phenology_water.stress(climate("temperate", 52.0), 105, 0.5, 5.0)) == 0.0


def test_a_day_of_rain_refills_the_soil_and_the_dry_share_falls(_bridge):
    july = climate("temperate", 52.0)
    assert float(phenology_water.stress(july, 191, 0.5, 5.0, 2.0)) < float(phenology_water.stress(july, 191, 0.5, 5.0))


def test_the_meadow_ground_reference_is_green_by_the_water_and_straw_on_dry_upland(bridge):
    by_water = cover_ground.reference_colour({"moisture": 0.3, "soil": 0.2, "water_height": riparian.height(0.2)})
    upland = cover_ground.reference_colour({"moisture": 0.3, "soil": 0.2, "water_height": riparian.height(2.0)})
    assert by_water[1] > by_water[0] and straw_ratio(upland) > 1.3 * straw_ratio(by_water)


def bowl(x, y):
    return 0.0015 * (x * x + y * y) - 4.0 + 1.5 * numpy.sin(x / 37.0)


def lake_meadow(bridge):
    bridge.ok("phenology", **DRY_SUMMER)
    uv_grid_mesh(bridge, "Ground", SIZE, COUNT, bowl)
    bridge.ok("liquid_body", kind="lake", name="Lake", ground=["Ground"], point=[0.0, 0.0, 0.0], level=-2.5, seed=1)
    bridge.ok("material_procedural", name="ground", grass_ground={"density": 0.75, "dryness": 0.2})
    bridge.ok("assign_material", name="Ground", material="ground")
    bridge.ok("meadow_fields", targets=["Ground"], seed=2)


def baked(bridge):
    bridge.ok("bake", names=["Ground"], channels=["base_color"], size=PIXELS, device="cpu", overwrite=True, samples={"base_color": 1}, time_limit=600.0)
    return baked_pixels("Ground_base_color", PIXELS)


def at_pixels(values):
    pixel = (numpy.arange(PIXELS) + 0.5) / PIXELS * (COUNT - 1)
    nearest = numpy.clip(numpy.round(pixel).astype(int), 0, COUNT - 1)
    return values.reshape(COUNT, COUNT)[nearest[:, None], nearest[None, :]]


def test_the_far_ground_keeps_the_field_variation_and_leaves_the_lake_bed_bare(bridge):
    lake_meadow(bridge)
    before = baked(bridge)
    far = bridge.ok("ground_cover", target="Ground", populations=[GRASS], point=[0.0, -SIZE, 3.0], near=2.0, budget=20_000, seed=1)["far"]
    after = baked(bridge)
    assert bpy.data.materials["ground"].node_tree.nodes[FAR_GAIN_MODE].outputs[0].default_value == 1.0, far
    height = at_pixels(attribute_of("Ground", "meadow_water_height").astype(float))
    moisture = at_pixels(fields_of("Ground")["moisture"])
    under = height < riparian.height(-0.9)
    near = at_pixels(attribute_of("Ground", "cover_near").astype(float))
    assert numpy.abs(after[under] - before[under]).max() < 1e-3, (numpy.abs(after[under] - before[under]).max(), under.sum(), near[under].min(), far)
    land = ~under & (moisture < 0.99)
    spread = lambda rgb: float(straw_ratio(rgb)[land].std())
    assert spread(after) > 0.5 * spread(before), (spread(after), spread(before))
    lakeside = land & (height < riparian.height(0.6))
    upland = land & (height >= riparian.height(2.0))
    assert lakeside.sum() > 20 and upland.sum() > 20
    assert float(straw_ratio(after)[lakeside].mean()) < float(straw_ratio(after)[upland].mean()), far


def test_the_world_weather_reaches_ground_and_blades_in_any_build_order(bridge):
    lake_meadow(bridge)
    grown = bridge.ok("ground_cover", target="Ground", populations=[dict(GRASS, responses=[{"field": "moisture", "affects": "dryness", "range": [0.1, 0.45], "values": [0.7, 0.0]}])],
              point=[0.0, -0.4 * SIZE, float(bowl(0.0, -0.4 * SIZE)) + 3.0], near=40.0, budget=20_000, seed=1)
    assert grown["count"] > 0, grown["populations"]
    before_ground = attribute_of("Ground", "meadow_drought").astype(float)
    before_blades = attribute_of(grown["objects"][0], "gc_straw").astype(float)
    bridge.ok("weather", preset="light_rain", seed=1)
    after_ground = attribute_of("Ground", "meadow_drought").astype(float)
    after_blades = attribute_of(grown["objects"][0], "gc_straw").astype(float)
    dry = before_ground > 0.0
    assert dry.any() and numpy.all(after_ground[dry] < before_ground[dry])
    assert after_blades.sum() < before_blades.sum()


run(globals())
