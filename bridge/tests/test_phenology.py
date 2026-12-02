"""The phenology field: cited model dates at the reference site, grass and reed states by month, the world contract and determinism."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np

from harness import run

from blendworks_bridge.core import world as world_state
from blendworks_bridge.packs.cover import cover_season
from blendworks_bridge.packs.materials import leaf_pigments, phenology, phenology_grass, phenology_trees
from blendworks_bridge.packs.materials.phenology_climate import Climate, day_of_year

YEAR = "2026"
MONTHS = {"january": "01-20", "april": "04-20", "may": "05-15", "june": "06-15", "july": "07-10", "august": "08-25", "october": "10-15", "november": "11-20"}


def field(month, latitude=52.0, climate="temperate"):
    return phenology.field({"date": f"{YEAR}-{MONTHS[month]}", "latitude": latitude, "climate": climate})


def days_apart(day, reference):
    return abs(day - day_of_year(f"{YEAR}-{reference}"))


def test_tree_dates_match_the_reference_site_within_the_models_stated_error(_bridge):
    climate = phenology_trees.reference_climate()
    for species, rule in phenology_trees.TREE_SPECIES.items():
        if rule["habit"] != "deciduous":
            continue
        dates = phenology_trees.TreeYear(climate, species).dates()
        for phase in ("leaf_out", "colouring", "fall"):
            assert days_apart(dates[phase], rule["reference"][phase]) <= phenology_trees.STATED_ERROR[phase], (species, phase, dates)
        assert dates["leaf_out"] < dates["colouring"] < dates["fall"] < dates["bare"], (species, dates)


def test_the_growing_season_follows_temperature_and_day_length(_bridge):
    temperate = phenology_grass.GrassYear(Climate("temperate", 52.0), "meadow_grass").dates()
    boreal = phenology_grass.GrassYear(Climate("boreal", 62.0), "meadow_grass").dates()
    assert 60 <= temperate["green_up"] <= 110 and 270 <= temperate["senescence_end"] <= 320, temperate
    assert boreal["green_up"] > temperate["green_up"] + 14 and boreal["senescence_end"] < temperate["senescence_end"], (boreal, temperate)


def test_dry_summers_brown_upland_grass_but_not_the_reeds_in_the_water(_bridge):
    july = field("july", 41.0, "mediterranean")
    assert july.grass("tall_grass")["standing_dead"] > field("july").grass("tall_grass")["standing_dead"] + 0.1
    assert july.grass("reed")["green"] > 0.9


def test_grass_dries_and_lodges_through_autumn_and_winter(_bridge):
    dead = {month: field(month).grass("tall_grass")["standing_dead"] for month in ("may", "july", "october", "january")}
    assert dead["may"] < dead["july"] < dead["october"] < dead["january"], dead
    assert field("january").grass("reed")["standing_dead"] == 1.0 and field("january").grass("reed")["green"] == 0.0
    assert field("january").grass("tall_grass")["lodged"] > 0.3 and field("july").grass("tall_grass")["lodged"] == 0.0
    assert field("january").grass("reed")["shed"] > 0.5 and field("october").grass("reed")["shed"] == 0.0
    assert field("july").grass("moss")["green"] == 1.0 == field("january").grass("moss")["green"]


def test_plumes_and_seed_heads_appear_only_in_their_months(_bridge):
    reed = {month: field(month).grass("reed")["seed_heads"] for month in MONTHS}
    assert reed["june"] < 0.05 and reed["july"] < 0.05, reed
    assert reed["august"] > 0.3 and reed["october"] > 0.5 and reed["january"] > 0.3, reed
    sedge = {month: field(month).grass("sedge")["seed_heads"] for month in MONTHS}
    assert sedge["january"] < 0.05 and sedge["may"] > 0.1, sedge
    grass = {month: field(month).grass("tall_grass")["seed_heads"] for month in MONTHS}
    assert grass["april"] < 0.05 and grass["may"] < 0.05 and grass["july"] > 0.2, grass


def test_dry_ground_browns_earlier_and_more_as_the_season_ages(_bridge):
    wet, dry = np.array([0.0]), np.array([0.4])
    summer = {"season": field("may").grass("tall_grass")}
    autumn = {"season": field("october").grass("tall_grass")}
    assert cover_season.straw_share(dry, autumn)[0] > cover_season.straw_share(dry, summer)[0] > cover_season.straw_share(wet, autumn)[0]


def test_grass_params_follow_the_field_and_replace_the_hand_set_shares(_bridge):
    population = {"name": "tall", "element": "grass", "phenology": "tall_grass", "params": {"lean": 20.0, "curvature": 0.5, "dry_length": [0.1, 0.4], "dry_tips": 0.2, "seed_heads": 0.0}}
    for month in ("may", "october", "january"):
        state = field(month).grass("tall_grass")
        changed = cover_season.seasonal(population, field(month))["params"]
        assert changed["dry_tips"] == state["dry_tips"] and changed["seed_heads"] == state["seed_heads"]
    assert cover_season.seasonal(population, field("january"))["params"]["lean"] > cover_season.seasonal(population, field("july"))["params"]["lean"]


def test_leaf_colours_follow_the_measured_pigment_leaves(_bridge):
    for leaf in leaf_pigments.MEASURED_LEAVES.values():
        assert np.allclose(leaf_pigments.reflectance(leaf["pigments"]), leaf["reflectance"], atol=1e-6)
    green = [0.045, 0.12, 0.022]
    yellow = leaf_pigments.species_colour(green, 1.0, 0.0, 0.2)
    red = leaf_pigments.species_colour(green, 1.0, 5.0, 0.2)
    assert yellow[0] > green[0] * 3 and yellow[1] > green[1] and red[1] < yellow[1] and red[0] > red[1]


def test_leaf_colour_and_fall_follow_the_field_per_species(_bridge):
    for species in ("oak", "birch", "maple"):
        states = {month: field(month).tree(species) for month in ("july", "october", "november", "january")}
        assert states["july"]["colour"] == 0.0 and states["july"]["leaves"] == 1.0
        assert states["october"]["colour"] > 0.2 and states["november"]["fallen"] > states["october"]["fallen"]
        assert states["january"]["leaves"] == 0.0
    assert field("october").tree("birch")["colour"] > field("october").tree("oak")["colour"]
    assert field("january").tree("pine")["leaves"] == 1.0


def test_litter_under_crowns_follows_the_fall(_bridge):
    species = ("oak", "birch")
    shares = {month: cover_season.litter_share(field(month), species) for month in ("july", "october", "november", "january", "may")}
    assert shares["july"] == 1.0 and shares["november"] > shares["october"] >= shares["july"] * 0.9
    assert shares["november"] > shares["january"] > shares["may"] > 0.0, shares
    fallen = np.mean([field("november").tree(name)["fallen"] for name in species])
    assert fallen > 0.5


def test_the_southern_hemisphere_runs_half_a_year_apart(_bridge):
    north = phenology_grass.GrassYear(Climate("temperate", 45.0), "tall_grass").dates()
    south = phenology_grass.GrassYear(Climate("temperate", -45.0), "tall_grass").dates()
    assert abs((south["green_up"] - north["green_up"]) % 365 - 182) <= 10, (north, south)


def test_the_world_keeps_the_phenology_and_every_pack_reads_it(bridge):
    bridge.ok("new_scene")
    report = bridge.ok("phenology", date="2026-10-15", latitude=48.0)
    assert report["given"] and report["trees"]["birch"]["colour"] > 0.0
    section = world_state.read(bpy.context.scene.world).phenology
    assert section == {"date": "2026-10-15", "latitude": 48.0, "climate": "temperate"}
    assert phenology.of_scene(bpy.context.scene).date == "2026-10-15"
    assert bridge.ok("phenology", date="2026-10-15", latitude=48.0) == report
    bridge.refuse("phenology", "bad_args", date="2026-02-30")
    bridge.refuse("phenology", "bad_args", date="15-10-2026")
    bridge.ok("new_scene")
    default = phenology.of_scene(bpy.context.scene)
    assert not default.given and default.date == phenology.DEFAULT["date"]


run(globals())
