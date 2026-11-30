import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

import bpy
import numpy as np

from blendworks_bridge.core import ground
from blendworks_bridge.packs.cover import land_cover
from blendworks_bridge.packs.cover.commands import land_cover as land_cover_command
from blendworks_bridge.packs.forest import land_trees
from blendworks_bridge.packs.liquids import liquid_world
from blendworks_bridge.packs.terrain import relief_fields
from blendworks_bridge.packs.render import exr_read
from final_helpers import EXACT
from land_helpers import region

CODE = land_cover.CODE


def fields(count, **given):
    base = {"slope": np.full(count, 2.0), "aspect": np.full(count, 90.0), "wetness": np.full(count, 5.5), "soil_depth": np.full(count, 1.0),
            "water_distance": np.full(count, 500.0)}
    base.update({key: np.asarray(value, dtype=float) for key, value in given.items()})
    return base


def far_from_hedges(count):
    side = land_cover.HEDGES["field_side"]
    xy = np.column_stack([np.linspace(0.0, 50 * side, count), np.zeros(count)])
    gap, hedged = land_cover.boundary_distance(xy, 0)
    return xy[~(hedged & (gap <= land_cover.HEDGES["half_width"]))]


def test_land_cover_class_follows_its_field_thresholds(bridge):
    limits = land_cover.THRESHOLDS
    xy = far_from_hedges(400)[:8]
    ranks = np.zeros(8)
    wet = land_cover.classify(fields(8, wetness=np.full(8, limits["wet_moisture"] + 0.2)), xy, ranks)
    assert np.all(wet == CODE["wet_meadow"]), wet
    dry = land_cover.classify(fields(8, wetness=np.full(8, limits["dry_moisture"] - 0.2)), xy, ranks)
    assert np.all(dry == CODE["dry_grass"]), dry
    mesic = land_cover.classify(fields(8), xy, ranks)
    assert np.all(mesic == CODE["meadow"]), mesic
    claims = land_cover.claims()
    poor = land_cover.classify(fields(8), xy, np.full(8, claims["forest"] - 0.01))
    assert np.all(poor == CODE["forest"]), poor
    scrub = land_cover.classify(fields(8), xy, np.full(8, 0.5 * (claims["forest"] + claims["shrub"])))
    assert np.all(scrub == CODE["shrub"]), scrub
    riverside = land_cover.classify(fields(8, water_distance=np.full(8, limits["riparian_width"] - 1.0)), xy, np.full(8, claims["forest"] - 1.0))
    assert np.all(riverside == CODE["wet_meadow"]), riverside
    scree = land_cover.classify(fields(8, slope=np.full(8, limits["bare_slope"] + 1.0)), xy, ranks)
    assert np.all(scree == CODE["bare"]), scree
    sunny = land_cover.effective_moisture(np.full(2, 5.0), np.full(2, 20.0), np.array([225.0, 45.0]))
    assert sunny[0] < sunny[1] - 0.5, sunny
    line = np.column_stack([np.linspace(0.0, 20 * land_cover.HEDGES["field_side"], 4000), np.full(4000, 37.0)])
    hedged = land_cover.classify(fields(4000), line, np.zeros(4000)) == CODE["hedgerow"]
    assert 0.002 < hedged.mean() < 0.1, hedged.mean()


def test_land_cover_on_a_valley_puts_woods_on_the_steep_sides(bridge):
    bridge.ok("heightfield", name="valley", size=[1600.0, 1600.0], resolution=161, height=1.0, scale=400.0, octaves=1, hurst=0.5, form="none")
    bridge.ok("transform", name="valley", location=[-800.0, -800.0, 0.0])
    mesh = bpy.data.objects["valley"].data
    points = np.array([vertex.co[:] for vertex in mesh.vertices]) - np.array([800.0, 800.0, 0.0])
    depth = 80.0 * np.exp(-(points[:, 0] / 250.0) ** 2)
    for vertex, z in zip(mesh.vertices, 0.02 * points[:, 1] - depth):
        vertex.co.z = z
    mesh.update()
    bridge.ok("add_camera", name="Cam", location=[0.0, -700.0, 40.0], target=[0.0, 400.0, 0.0])
    report = bridge.ok("land_cover", targets=["valley"], camera="Cam", materials=False)
    shares = report["targets"]["valley"]["shares"]
    assert abs(sum(shares.values()) - 1.0) < 1e-3
    codes = np.zeros(len(mesh.vertices))
    mesh.attributes["land_cover"].data.foreach_get("value", codes)
    side = (np.abs(points[:, 0]) > 120.0) & (np.abs(points[:, 0]) < 300.0)
    flat = np.abs(points[:, 0]) > 600.0
    woods = np.isin(codes, [CODE["forest"], CODE["shrub"]])
    assert woods[side].mean() > woods[flat].mean() + 0.2, (woods[side].mean(), woods[flat].mean())
    assert mesh.color_attributes.get("land_cover_colour") is not None
    assert bpy.data.objects["valley"].get(ground.LAND_COVER_RECORD) is not None
    bridge.refuse("land_cover", "bad_args", targets=["Cam"])


def test_land_cover_is_a_ground_field_other_packs_read(bridge):
    region(bridge, size=400.0, resolution=81, height=20.0)
    bridge.ok("add_camera", name="Cam", location=[0.0, -150.0, 30.0], target=[0.0, 200.0, 0.0])
    site = land_trees.ground_site(bpy.context.scene, bpy.context.evaluated_depsgraph_get(), ["land"], "Cam", 0)
    xy = np.column_stack([np.linspace(-150.0, 150.0, 50), np.linspace(-120.0, 120.0, 50)])
    codes, water = land_trees.cover_at(site, xy)
    assert codes.dtype.kind == "i" and set(codes.tolist()) <= set(range(len(land_cover.CLASSES)))
    assert np.all(np.isinf(water))
    order = [provider.field for provider in ground.resolution(["land_cover"])]
    assert order.index("land_cover") > max(order.index(name) for name in ("slope", "aspect", "wetness", "soil_depth", "water_distance"))
    assert ground.provider("land_cover").pack == "cover" and ground.provider("wetness").pack == "terrain"


def test_water_distance_equals_brute_force(bridge):
    bridge.ok("heightfield", name="basin", size=[200.0, 200.0], resolution=41, height=6.0, seed=2, scale=80.0, octaves=3, hurst=0.6, form="none")
    lowest = min(bpy.data.objects["basin"].data.vertices, key=lambda vertex: vertex.co.z).co
    bridge.ok("liquid_body", kind="pond", name="pond", ground=["basin"], point=[lowest.x, lowest.y, lowest.z])
    shore = liquid_world.Shoreline(liquid_world.liquid_objects(bpy.context.scene))
    xy = np.random.default_rng(5).uniform(-400.0, 600.0, (3000, 2))
    found = ground.sample(np.column_stack([xy, np.zeros(len(xy))]), ["water_distance"], ground.Site(scene=bpy.context.scene))["water_distance"]
    gaps = xy[:, None, :] - shore.centres[None, :, :]
    brute = np.sqrt((gaps * gaps).sum(axis=2).min(axis=1))
    assert np.allclose(found, brute, rtol=1e-5, atol=1e-3), float(np.abs(found - brute).max())


def test_wetness_rises_downslope_and_soil_thins_on_crests(bridge):
    ring = relief_fields.ring_half_size(0)
    xs = np.linspace(-ring, ring, 200)

    def ridge(points):
        return 30.0 * np.exp(-(points[:, 0] / 200.0) ** 2)

    relief = relief_fields.Relief(np.array([-ring, -ring]), np.array([ring, ring]), ridge)
    line = np.column_stack([xs, np.zeros_like(xs)])
    wet = relief.wetness(line)
    soil = relief.soil_depth(line)
    crest, foot = np.abs(xs) < 30.0, np.abs(xs) > 420.0
    assert wet[foot].mean() > wet[crest].mean() + 1.0, (wet[foot].mean(), wet[crest].mean())
    assert soil[crest].mean() < soil[foot].mean(), (soil[crest].mean(), soil[foot].mean())
    slope = relief.slope(line)
    assert slope[np.abs(xs - 140.0) < 20.0].mean() > 4.0 and slope[crest].mean() < 2.0


def test_every_class_shows_an_albedo_in_its_cited_range(bridge):
    weights = np.array([0.2126, 0.7152, 0.0722])
    for name in land_cover.CLASSES:
        low, high = land_cover.VISIBLE_ALBEDO[name]
        albedo = float(np.dot(land_cover.class_colour(name), weights))
        assert low <= albedo <= high, (name, albedo, (low, high))
    colours = np.array([land_cover.class_colour(name) for name in land_cover.CLASSES])
    assert colours[CODE["wet_meadow"], 1] > colours[CODE["wet_meadow"], 0] * 1.5
    assert colours[CODE["bare"], 0] - colours[CODE["bare"], 2] < 0.1
    count = len(land_cover.CLASSES)
    half = count / 2.0
    vertices = [[index - half + dx, dy, 0.0] for index in range(count) for dx, dy in ((0.0, -half), (1.0, -half), (1.0, half), (0.0, half))]
    faces = [[4 * index, 4 * index + 1, 4 * index + 2, 4 * index + 3] for index in range(count)]
    bridge.ok("mesh_from_data", name="strips", vertices=vertices, faces=faces)
    bridge.ok("add_material", name="soil", base_color=[0.5, 0.5, 0.5], roughness=1.0)
    bridge.ok("assign_material", name="strips", material="soil")
    obj = bpy.data.objects["strips"]
    codes = np.repeat(np.arange(count), 4)
    land_cover_command.write_colour(obj.data, land_cover.colours(codes))
    land_cover_command.write_point_attribute(obj.data, "land_cover_known", np.ones(len(codes)))
    bridge.ok("add_primitive", type="plane", name="plain", size=float(count), location=[0.0, float(count), 0.0])
    bridge.ok("assign_material", name="plain", material="soil")
    land_cover_command.cover_layers([obj])
    bridge.ok("set_world", color=[1.0, 1.0, 1.0], strength=1.0)
    bridge.ok("add_camera", name="Top", location=[0.0, 0.0, 5.0], rotation=[0.0, 0.0, 0.0], orthographic_scale=float(count))
    bridge.ok("render_final", path="strips.exr", camera="Top", width=16 * count, height=16 * count, samples=32, **EXACT)
    image = exr_read.read_exr(os.path.join(bridge.workspace, "strips.exr")).stack("", "RGB") @ weights
    bridge.ok("add_camera", name="Beside", location=[0.0, float(count), 5.0], rotation=[0.0, 0.0, 0.0], orthographic_scale=float(count))
    bridge.ok("render_final", path="plain.exr", camera="Beside", width=32, height=32, samples=16, **EXACT)
    plain = exr_read.read_exr(os.path.join(bridge.workspace, "plain.exr")).stack("", "RGB") @ weights
    meadow = float(np.dot(colours[CODE["meadow"]], weights))
    assert abs(plain[8:24, 8:24].mean() / meadow - 1.0) < 0.15, (float(plain[8:24, 8:24].mean()), meadow)
    for index, name in enumerate(land_cover.CLASSES):
        strip = image[4 * count:12 * count, index * 16 + 5:index * 16 + 11]
        expected = float(np.dot(colours[index], weights))
        assert abs(strip.mean() / expected - 1.0) < 0.15, (name, float(strip.mean()), expected)


def test_tree_density_stays_in_the_cited_range(bridge):
    low, high = land_trees.STEMS_PER_HECTARE["forest"]
    for crown in (1.0, 3.0, 6.4, 9.0, 20.0):
        spacing = land_trees.forest_spacing(crown)
        density = 10_000.0 / spacing ** 2
        assert low - 1e-6 <= density <= high + 1e-6, (crown, density)
    spacing = land_trees.forest_spacing(6.4)
    cell = spacing * spacing / 10_000.0
    for role in ("shrub", "open", "riparian"):
        chance = land_trees.chances(np.array([role]), spacing)[0]
        lowest, highest = land_trees.STEMS_PER_HECTARE[role]
        assert lowest <= chance / cell <= highest, (role, chance / cell)
    xy = np.random.default_rng(4).uniform(0.0, 20_000.0, (200_000, 2))
    grouped = land_trees.group_nearness(xy, 3) <= land_trees.GROUPS["radius"]
    groups_per_km2 = grouped.mean() / (np.pi * land_trees.GROUPS["radius"] ** 2 / 1e6)
    assert 2.0 < groups_per_km2 < 6.0, groups_per_km2


run(globals())
