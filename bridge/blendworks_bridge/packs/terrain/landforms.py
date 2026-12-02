"""Landforms from their processes: each kind runs uplift, rivers, ice, rockfall, waves or wind on a stated geology and returns the ground as named layers."""

import math

import numpy

from . import coast, dunes, fluvial_model, fluvial_presets, fluvial_run, fluvial_spinup, geology, glacial, soil, talus
from .fluvial_fields import cell_centres
from .ground_layers import GroundLayers
from .landform_presets import PRESETS

KINDS = tuple(PRESETS)


def holocene_retreat():
    return math.sqrt(talus.RETREAT_RATE[0] * talus.RETREAT_RATE[1]) * talus.TALUS_AGE[0]


def strata_of(preset, top):
    given = preset["geology"]
    return geology.Strata.of(given["layers"], given.get("dip", 0.0), given.get("dip_direction", 0.0), top)


def weathered(bedrock, strata, spacing, channel=None, extra=None):
    codes = strata.lithology(bedrock, spacing)
    fall = talus.rockfall(bedrock, talus.cliff_of(codes, list(talus.LITHOLOGIES)), spacing, holocene_retreat(), channel=channel)
    rock = fall.bedrock
    surface = fall.surface
    sources = talus.source_lithology(surface, fall.released, fall.foot, fall.feet, codes, spacing)
    cover = numpy.where(fall.depth > 0.0, 0.0, soil.soil_depth(surface, spacing, strata.lithology(rock, spacing)))
    layers = GroundLayers(bedrock=rock - cover, soil=cover, talus=fall.depth, extra=dict(extra or {}))
    layers.extra["talus_source"] = sources.astype(numpy.float64)
    return layers, fall


def plateau_start(side, cell, top, tilt, seed):
    rng = numpy.random.default_rng(seed)
    _, y = cell_centres((side, side), (cell, cell))
    return top - tilt * (float(y.max()) - y) + rng.random((side, side))


def escarpment(preset, side, cell, seed):
    top = preset["plateau"]
    settings = dict(preset["fluvial"], seed=seed, start=plateau_start(side, cell, top, preset["tilt"], seed),
                    geology={"layers": preset["geology"]["layers"], "top": top}, initial_relief=0.0, initial_slope=0.0, initial_waves=0.0)
    schedule = fluvial_spinup.Schedule(levels=[side], steps=[preset["steps"]], courant=[preset["courant"]])
    run = fluvial_run.run(settings, side, cell, schedule)
    strata = strata_of(preset, top)
    layers, _ = weathered(run["grids"]["height"], strata, (cell, cell), run["grids"]["channel"], {"drainage_area": run["grids"]["drainage_area"]})
    layers.flow_area = run["grids"]["drainage_area"]
    return layers, strata, {"years": run["summary"]["years"]}


def mountains(preset, side, cell, seed):
    settings = fluvial_presets.preset(preset["range"])
    settings.update(preset.get("fluvial", {}), seed=seed, base_level=preset["base_level"])
    run = fluvial_run.run(settings, side, cell)
    return run["grids"], run["summary"]


def mountain_valley(preset, side, cell, seed):
    grids, summary = mountains(preset, side, cell, seed)
    strata = strata_of(preset, float(grids["height"].max()))
    layers, _ = weathered(grids["height"], strata, (cell, cell), grids["channel"])
    layers.flow_area = grids["drainage_area"]
    return layers, strata, {"years": summary["years"]}


def glacial_valley(preset, side, cell, seed):
    grids, summary = mountains(preset, side, cell, seed)
    heights = grids["height"]
    low, high = float(heights.min()), float(heights.max())
    lines = [low + share * (high - low) for share in preset["equilibrium_shares"]]
    strata = strata_of(preset, high)
    tangent = strata.tangent(heights, (cell, cell), seed)
    edges = fluvial_model.edge_mask(preset["base_level"])
    ice = glacial.glaciate(heights, (cell, cell), lines, preset["stage_years"], tangent, edges)
    layers, _ = weathered(ice.bed - ice.moraine, strata, (cell, cell), extra={"glacial_erosion": ice.eroded})
    layers.sediment = ice.moraine
    return layers, strata, {"years": summary["years"] + preset["stage_years"] * len(lines), "ice_extent": ice.extents}


def cliff_coast(preset, side, cell, seed):
    x, y = cell_centres((side, side), (cell, cell))
    top = preset["plateau"]
    settings = dict(preset["fluvial"], seed=seed, start=plateau_start(side, cell, top, preset["tilt"], seed),
                    geology={"layers": preset["geology"]["layers"], "top": top}, initial_relief=0.0, initial_slope=0.0, initial_waves=0.0,
                    base_level=["south"])
    schedule = fluvial_spinup.Schedule(levels=[side], steps=[preset["steps"]], courant=[preset["courant"]])
    land = fluvial_run.run(settings, side, cell, schedule)["grids"]["height"]
    land = land - float(numpy.percentile(land, preset["drowned_percent"]))
    strata = strata_of(preset, top)
    names = list(talus.LITHOLOGIES)
    codes = strata.lithology(land, (cell, cell))
    strength = numpy.ones_like(land)
    for code in numpy.unique(codes).tolist():
        joints = coast.joint_strength(x, y, names[code], preset["joint_angles"], seed)
        strength = numpy.where(codes == code, joints, strength)
    waves = preset["waves"]
    cut, exposure = coast.wave_cut(land, strength, 0.0, waves["height"], waves["direction"], preset["wave_years"], cell, strata.tangent(land, (cell, cell), seed))
    sand_surface, sand = coast.beach(cut, 0.0, preset["sand_volume"], preset["grain_mm"], waves["height"], cell, exposure < preset["sheltered_below"])
    layers, _ = weathered(cut, strata, (cell, cell))
    layers.sediment = numpy.where(sand > 0.0, sand_surface - layers.height(), 0.0).clip(0.0)
    return layers, strata, {"exposure_mean": float(exposure.mean())}


def dune_field(preset, side, cell, seed):
    rng = numpy.random.default_rng(seed)
    supply = preset["sand_supply"]
    sand = supply * (1.0 + preset["supply_spread"] * (rng.random((side, side)) - 0.5))
    ground = numpy.zeros((side, side))
    winds = [dunes.Wind(direction, share) for direction, share in preset["winds"]]
    run = dunes.dune_field(ground, sand, cell, winds, preset["years"], seed)
    strata = strata_of(preset, 0.0)
    layers = GroundLayers(bedrock=ground, sediment=run.sand)
    return layers, strata, {"years": run.years}


BUILDERS = {"escarpment": escarpment, "mountain_valley": mountain_valley, "glacial_valley": glacial_valley,
            "cliff_coast": cliff_coast, "dunes": dune_field}


def build(kind, side, cell, seed, overrides=None):
    preset = dict(PRESETS[kind])
    preset.update(overrides or {})
    return BUILDERS[preset["builder"]](preset, side, cell, seed)
