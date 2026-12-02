"""Reeds grown, not stamped: a culm with leaves and a plume, dead straw in winter, and per-plant form from the measured spread."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np

from harness import run

from blendworks_bridge.packs.cover import cover_form, riparian
from blendworks_bridge.packs.cover.cover_kinds import KIND_DEFAULTS
from blendworks_bridge.packs.cover.cover_reeds import culm_triangles, leaf_triangles, plume_triangles

REEDS = next(population for population in riparian.RIPARIAN if population["name"] == "reeds")
SPREAD_TOLERANCE = 0.15
SAMPLES = 400


def dry_starts(name):
    mesh = bpy.data.objects[name].data
    values = np.empty(len(mesh.vertices))
    mesh.attributes["gc_dry"].data.foreach_get("value", values)
    return values


def test_a_reed_is_a_culm_with_leaves_along_it_and_a_plume_only_when_flowering(bridge):
    params = {"blades": 3, "leaves": 8, "seed_heads": 1.0}
    flowering = bridge.ok("ground_element", kind="reed", params=params, name="Flowering", seed=1)
    assert flowering["plumes"] == 3 and flowering["leaves_per_shoot"] == 8
    assert flowering["triangles"] == 3 * (culm_triangles() + 8 * leaf_triangles() + plume_triangles())
    green = bridge.ok("ground_element", kind="reed", params=dict(params, seed_heads=0.0), name="Green", seed=1)
    assert green["plumes"] == 0 and green["triangles"] == 3 * (culm_triangles() + 8 * leaf_triangles())
    heights = np.array([vertex.co.z for vertex in bpy.data.objects["Flowering"].data.vertices])
    assert heights.max() > 1.0


def test_winter_reeds_are_dead_straw_culms_that_have_shed_their_leaves(bridge):
    winter = bridge.ok("ground_element", kind="reed", params={"blades": 3, "leaves": 8, "seed_heads": 1.0, "dead": 1.0, "shed": 1.0}, name="Winter", seed=1)
    assert winter["triangles"] == 3 * (culm_triangles() + plume_triangles())
    assert (dry_starts("Winter") <= 0.0).all()


def test_plant_form_varies_by_the_cited_spread_and_no_clump_repeats(_bridge):
    rng = np.random.default_rng(5)
    params = dict(KIND_DEFAULTS["reed"], **REEDS["params"])
    variants = [cover_form.varied_params(params, "reed", rng) for _ in range(SAMPLES)]
    middle, sigma = cover_form.height_spread(params)
    centres = np.array([np.mean(variant["height"]) for variant in variants])
    between = sigma * np.sqrt(cover_form.CLUMP_SHARE)
    assert abs(centres.mean() - middle) < 3.0 * between / np.sqrt(SAMPLES)
    assert abs(centres.std() / between - 1.0) < SPREAD_TOLERANCE, centres.std()
    widths = np.array([variant["width"] for variant in variants])
    assert abs(widths.std() / widths.mean() / cover_form.FORM_SPREAD["reed"]["width"] - 1.0) < SPREAD_TOLERANCE
    shoots = np.array([variant["blades"] for variant in variants])
    assert abs(shoots.std() / shoots.mean() / cover_form.FORM_SPREAD["reed"]["blades"] - 1.0) < 2.0 * SPREAD_TOLERANCE
    forms = {(variant["blades"], variant["width"], tuple(variant["height"]), variant["lean"], variant["curvature"]) for variant in variants}
    assert len(forms) == SAMPLES


run(globals())
