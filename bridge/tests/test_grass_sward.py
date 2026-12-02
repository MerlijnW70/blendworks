import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy

from harness import run

from meadow_helpers import fields_of, grid_mesh, paths_of
from blendworks_bridge.packs.cover import cover_presets, cover_season, cover_sward
from blendworks_bridge.packs.cover.cover_blades import blade_clump
from blendworks_bridge.packs.cover.cover_flowers import CENTRE_SLOT, flower_geometry
from blendworks_bridge.packs.cover.cover_grass_species import GRASS_SPECIES, species_params
from blendworks_bridge.packs.cover.cover_kinds import element_budget, element_params, material_names
from blendworks_bridge.packs.cover.cover_panicles import HEAD_SLOT, head_triangles
from blendworks_bridge.packs.cover.cover_patches import CLONE_PATCHES, clone_variants
from blendworks_bridge.packs.cover.meadow_drifts import head_cover
from blendworks_bridge.packs.cover.meadow_rules import SiteFields
from blendworks_bridge.packs.materials import phenology
from blendworks_bridge.packs.materials.phenology_grass import LEAF_TURNOVER


def meadow(name):
    return next(population for population in cover_presets.MEADOW_LAND if population["name"] == name)


def test_meadow_grass_density_is_the_cited_tillers_times_live_leaves_over_the_clump(_bridge):
    leaves = cover_sward.TILLERS["per_m2"] * LEAF_TURNOVER["live_leaves"]
    short, tall = meadow("short_grass"), meadow("tall_grass")
    ungrazed_short = short["density"] * cover_presets.UNGRAZED_SHORT_GRASS * short["params"]["blades"]
    tall_leaves = tall["density"] * tall["params"]["blades"]
    assert abs(ungrazed_short - leaves * cover_sward.HAY_MEADOW_GRASSES["fine"]) < 1.0
    assert abs(tall_leaves - leaves * cover_sward.HAY_MEADOW_GRASSES["broad"]) < 1.0
    assert abs(cover_sward.HAY_MEADOW_GRASSES["fine"] + cover_sward.HAY_MEADOW_GRASSES["broad"] - 1.0) < 1e-9
    low, high = cover_sward.TILLERS["range"]
    assert low <= cover_sward.TILLERS["per_m2"] <= high
    assert "Matthew" in cover_sward.TILLERS["source"] and "Rodwell" in cover_sward.HAY_MEADOW_GRASSES["source"]


def test_every_grass_species_record_is_cited_and_inside_the_flora_ranges(_bridge):
    for name, record in GRASS_SPECIES.items():
        assert "Hubbard" in record["source"], name
        assert 0.0005 <= record["leaf_width"] <= 0.012, name
        assert record["culm"][0] < record["culm"][1] and record["head_length"][0] < record["head_length"][1], name
        assert 0.002 <= record["spikelet"] <= 0.012, name
        assert record["head"] in ("panicle", "spike", "clusters"), name
    assert GRASS_SPECIES["festuca_rubra"]["leaf_width"] < GRASS_SPECIES["arrhenatherum_elatius"]["leaf_width"]
    fine, broad = meadow("short_grass")["params"]["species"], meadow("tall_grass")["params"]["species"]
    assert max(GRASS_SPECIES[name]["leaf_width"] for name in fine) < min(GRASS_SPECIES[name]["leaf_width"] for name in broad)


def test_a_flowering_clump_carries_its_species_heads_within_its_budget(_bridge):
    params = species_params(dict(element_params("grass", {"species": ["holcus_lanatus"]}), seed_heads=0.25), "holcus_lanatus")
    budget = element_budget("grass", "geometry", None, params)
    mesh, report = blade_clump(params, numpy.random.default_rng(3), budget)
    assert report["seed_heads"] >= 1
    assert mesh.triangles <= budget
    heads = sum(len(face) - 2 for face, slot in zip(mesh.faces, mesh.slots) if slot == HEAD_SLOT)
    assert heads >= report["seed_heads"] * (head_triangles("holcus_lanatus") - 4) // 2
    tallest = mesh.coordinates()[:, 2].max()
    assert GRASS_SPECIES["holcus_lanatus"]["culm"][0] * 0.6 < tallest < GRASS_SPECIES["holcus_lanatus"]["culm"][1] + GRASS_SPECIES["holcus_lanatus"]["head_length"][1]
    assert len(material_names("x", "grass", "geometry")) == 2 and len(material_names("x", "grass", "cards")) == 1


def test_clone_patches_hold_one_species_over_decimetres_and_repeat_exactly(_bridge):
    rng = numpy.random.default_rng(1)
    points = rng.uniform(0.0, 4.0, (4000, 3))
    first = clone_variants(points, 4, 7, numpy.random.default_rng(2))
    again = clone_variants(points, 4, 7, numpy.random.default_rng(2))
    assert (first == again).all()
    near = numpy.linalg.norm(points[:, None, :2] - points[None, :400, :2], axis=2) < 0.05
    same_near = (first[:, None] == first[None, :400])[near].mean()
    assert same_near > 1.0 - CLONE_PATCHES["intermingled"]
    assert abs(numpy.bincount(first, minlength=4) / len(first) - 0.25).max() < 0.15


def test_the_soil_water_deficit_dries_the_sward_by_season_not_all_year(_bridge):
    def drought(date):
        return phenology.field({"date": date, "latitude": 52.0, "climate": "temperate"}).drought()
    assert drought("2026-04-15") == 0.0 and drought("2026-05-15") == 0.0
    assert 0.0 < drought("2026-06-12") < drought("2026-07-10") < 1.0
    assert drought("2026-08-20") < drought("2026-07-10") and drought("2026-10-27") < 0.1
    population = {"season": {"standing_dead": 0.2}}
    assert abs(float(cover_season.straw_share(numpy.array([0.5]), population)[0]) - 0.6) < 1e-9


def test_flowers_open_only_inside_their_window(_bridge):
    window = cover_presets.FLOWERING["red_clover"]
    assert cover_season.bloom(window[0] - 5.0, window) == 0.0
    assert cover_season.bloom(window[1] + 5.0, window) == 0.0
    assert cover_season.bloom(0.5 * (window[0] + window[1]), window) == 1.0
    assert head_cover({"density": 20.0, "params": {"centre_radius": 0.008, "petal_length": 0.012}}) < 0.03


def test_a_plot_without_a_gate_spacing_of_border_has_no_worn_path(bridge):
    grid_mesh(bridge, "Plot", 40.0, 41, lambda x, y: 0.02 * x)
    bridge.ok("meadow_fields", targets=["Plot"], seed=3)
    assert paths_of("Plot") == []


def test_a_hay_meadow_has_no_grazing_trampling_or_paths(bridge):
    grid_mesh(bridge, "Hay", 200.0, 81, lambda x, y: 0.03 * x)
    result = bridge.ok("meadow_fields", targets=["Hay"], seed=3, use="hay")
    assert result["paths"] == 0
    fields = fields_of("Hay")
    assert float(fields["grazing"].max()) == 0.0
    assert float(fields["disturbance"].max()) == 0.0


def test_the_far_probe_grows_under_the_site_fields(_bridge):
    site = SiteFields({"moisture": 0.3, "soil": 0.5, "grazing": 0.0, "disturbance": 0.0, "shade": 0.0}, 3, {"daisies": 0.2})
    short = meadow("short_grass")
    bound = site.triangle_bound(short)
    assert bound.shape == (3,) and abs(float(bound[0]) - cover_presets.UNGRAZED_SHORT_GRASS) < 0.2
    assert float(site.mask("daisies", numpy.zeros((5, 3)))[0]) == 0.2
    assert float(site.at(numpy.zeros((4, 3)))["moisture"][2]) == 0.3



def test_every_flower_head_sits_on_its_stem_top(_bridge):
    for name in ("daisies", "yarrow", "red_clover", "ribwort_plantain"):
        params = element_params("flower", meadow(name)["params"])
        for seed in range(6):
            mesh, _ = flower_geometry(params, numpy.random.default_rng(seed), 300)
            points = mesh.coordinates()
            corners = lambda slot: numpy.array([points[index] for face, used in zip(mesh.faces, mesh.slots) if used == slot for index in face])
            stem, centre = corners(0), corners(CENTRE_SLOT)
            top = stem[numpy.argmax(stem[:, 2])]
            assert numpy.linalg.norm(centre.mean(axis=0) - top) < params["centre_radius"] + 0.01, (name, seed)
            assert centre[:, 2].mean() > 0.8 * params["height"][0] * 0.9, (name, seed)


run(globals())
