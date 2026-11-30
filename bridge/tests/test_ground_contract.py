import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np
from mathutils import Vector

from harness import run
from liquid_helpers import dimple

from blendworks_bridge.core import ground
from blendworks_bridge.core.errors import BAD_ARGS, FAILED, BridgeError
from blendworks_bridge.packs.liquids import liquid_world
from blendworks_bridge.packs.modelling.ground_surface import DOWN
from blendworks_bridge.packs.modelling.scatter_surface import read_surface
from blendworks_bridge.packs.terrain import grain_scale, land_material, sediment

RIVER_PATH = [[x, y, 0.0] for x, y in [(1.0, 8.0), (6.0, 9.5), (11.0, 10.5), (15.0, 9.5), (19.0, 10.5)]]


class Recorder:
    def __init__(self, compute):
        self.compute = compute
        self.asked = []

    def __call__(self, points, site, values):
        self.asked.append(site.target.name if site.target is not None else len(points))
        return self.compute(points, site, values)


class Swapped:
    def __init__(self, providers, fields=None):
        self.providers = providers
        self.fields = fields or {}

    def __enter__(self):
        self.kept_providers, self.kept_fields = dict(ground.PROVIDERS), dict(ground.FIELDS)
        ground.FIELDS.update(self.fields)
        for name, (compute, needs) in self.providers.items():
            if compute is None:
                ground.PROVIDERS.pop(name, None)
            else:
                ground.provide(name, "probe", compute, needs)
        return self

    def __exit__(self, *_):
        ground.PROVIDERS.clear()
        ground.PROVIDERS.update(self.kept_providers)
        ground.FIELDS.clear()
        ground.FIELDS.update(self.kept_fields)


def refused(call, code):
    try:
        call()
    except BridgeError as error:
        assert error.code == code, error.message
        return error
    raise AssertionError("the call was not refused")


def pond_scene(bridge):
    dimple("Ground", 6.0, 90, 1.0, 2.0)
    bridge.ok("liquid_body", kind="pond", ground=["Ground"], point=[0.0, 0.0, 0.0], name="Pond")
    bridge.ok("add_primitive", type="ico_sphere", name="Rock", radius=0.05, subdivisions=1)
    return bpy.data.objects["Ground"]


def river_scene(bridge):
    bridge.ok("heightfield", name="Land", size=[20.0, 20.0], resolution=81, height=0.8, scale=12.0, octaves=3, hurst=0.75, seed=4)
    bridge.ok("liquid_body", kind="river", name="River", ground=["Land"], path=RIVER_PATH, width=3.0, depth=0.6, seed=2)
    return bpy.data.objects["Land"]


def test_terrain_and_liquids_provide_the_ground_fields_they_own(bridge):
    assert {name: ground.provider(name).pack for name in ground.FIELDS} == ground.FIELDS
    assert ground.provider("sediment_grain").needs == ("water_depth",) and ground.provider("current").needs == ("water_depth",)
    assert ground.provider("height").needs == () and ground.provider("water_depth").needs == ()
    assert land_material.FOREST_ATTRIBUTE == ground.GROUND_MATERIAL.forest_attribute and land_material.SURFACE_NODE == ground.GROUND_MATERIAL.surface_node


def test_a_field_without_a_provider_fails_naming_the_pack_that_provides_it(bridge):
    for name, pack in dict(ground.FIELDS).items():
        with Swapped({name: (None, ())}):
            error = refused(lambda: ground.sample(np.zeros((1, 3)), [name], ground.Site()), FAILED)
            assert isinstance(error, ground.MissingField) and error.field == name
            assert error.message == f"no pack provides the ground field {name}; the {pack} pack provides it when it loads"


def test_a_name_outside_the_fields_is_refused(bridge):
    error = refused(lambda: ground.sample(np.zeros((1, 3)), ["rainfall"], ground.Site()), BAD_ARGS)
    assert "rainfall is no ground field" in error.message and "water_depth" in error.message
    refused(lambda: ground.provide("rainfall", "probe", lambda points, site, values: None), BAD_ARGS)
    assert "rainfall" not in ground.PROVIDERS


def test_fields_resolve_after_the_fields_they_need_and_given_values_stand(bridge):
    points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    computed = []

    def maker(name, value):
        def compute(points, site, values):
            computed.append(name)
            return value(values)
        return compute

    fields = {"slope_test": "probe", "wet_test": "probe"}
    providers = {"slope_test": (maker("slope_test", lambda values: np.array([0.1, 0.2])), ()),
                 "wet_test": (maker("wet_test", lambda values: values["slope_test"] + values["water_depth"]), ("slope_test", "water_depth")),
                 "water_depth": (maker("water_depth", lambda values: np.array([1.0, 2.0])), ())}
    with Swapped(providers, fields):
        assert [found.field for found in ground.resolution(["wet_test"])] == ["slope_test", "water_depth", "wet_test"]
        values = ground.sample(points, ["wet_test", "slope_test"], ground.Site())
        assert np.array_equal(values["wet_test"], [1.1, 2.2]) and computed == ["slope_test", "water_depth", "wet_test"]
        computed.clear()
        given = ground.sample(points, ["wet_test"], ground.Site(), {"water_depth": np.array([5.0, 6.0])})
        assert np.array_equal(given["wet_test"], [5.1, 6.2]) and computed == ["slope_test", "wet_test"]


def test_fields_that_need_each_other_in_a_cycle_fail_naming_the_cycle(bridge):
    fields = {"first_test": "probe", "second_test": "probe"}
    with Swapped({}, fields):
        ground.provide("first_test", "probe", lambda points, site, values: None, ("second_test",))
        ground.provide("second_test", "probe", lambda points, site, values: None, ("first_test",))
        error = refused(lambda: ground.sample(np.zeros((1, 3)), ["first_test"], ground.Site()), FAILED)
        assert isinstance(error, ground.FieldCycle) and error.chain == ("first_test", "second_test", "first_test")
        assert "first_test -> second_test -> first_test" in error.message


def test_the_water_depth_field_matches_the_liquid_measure_to_the_bit(bridge):
    land = river_scene(bridge)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    liquid_world.target_depth(land, depsgraph, 3.0)
    direct = liquid_world.target_depth(land, depsgraph, 3.0)
    sampled = ground.sample(None, ["water_depth"], ground.Site(depsgraph=depsgraph, target=land, reach=3.0))["water_depth"]
    assert sampled.dtype == direct.dtype and np.array_equal(sampled, direct)
    assert (direct > 0.0).any() and (direct < 0.0).any()
    surface = read_surface(land, depsgraph)
    corners = ground.corner_depth(land, surface, depsgraph, 1.0)
    assert np.array_equal(corners, liquid_world.target_depth(land, depsgraph, 1.0 + 2.0 * ground.WATERLINE_EDGE + 1.0)[surface.vertex_ids])
    points = liquid_world.vertex_points(land, depsgraph)[::7]
    at_points = ground.sample(points, ["water_depth"], ground.Site(scene=bpy.context.scene, reach=3.0))["water_depth"]
    water = liquid_world.Water(liquid_world.liquid_objects(bpy.context.scene))
    assert np.array_equal(at_points, water.signed_depth(points, 3.0))


def test_the_sediment_fields_match_the_flow_to_the_bit(bridge):
    river_scene(bridge)
    water = bpy.data.objects["River"]
    points = np.array([list(water.matrix_world @ vertex.co) for vertex in water.data.vertices])
    elevation = np.linspace(-0.6, 0.8, len(points))
    direct = sediment.Flow(bpy.context.scene)
    site = ground.Site(scene=bpy.context.scene)
    values = ground.sample(points, ["sediment_grain", "current"], site, {"water_depth": -elevation})
    assert np.array_equal(values["sediment_grain"], direct.grain(points, elevation))
    assert np.array_equal(values["current"], direct.local_speed(points, elevation))
    assert np.unique(np.round(values["sediment_grain"], 6)).size > 3
    flow = site.memo["flow"]
    ground.sample(points[:5], ["current"], site, {"water_depth": -elevation[:5]})
    assert site.memo["flow"] is flow


def test_the_height_field_matches_single_ray_casts_to_the_bit(bridge):
    land = river_scene(bridge)
    site = ground.Site(depsgraph=bpy.context.evaluated_depsgraph_get(), surfaces=(land,))
    rng = np.random.default_rng(3)
    points = np.column_stack([rng.uniform(-12.0, 12.0, 400), rng.uniform(-12.0, 12.0, 400), np.zeros(400)])
    height = ground.sample(points, ["height"], site)["height"]
    surface = site.memo["ground"]
    assert np.isnan(height).any() and not np.isnan(height).all()
    top = surface.high[2] + 1.0
    for index, (x, y, _) in enumerate(points.tolist()):
        hit = surface.tree.ray_cast(Vector((x, y, top)), DOWN)[0]
        if hit is None:
            assert np.isnan(height[index]) and np.isnan(surface.height_at(x, y))
        else:
            assert height[index] == hit.z == surface.height_at(x, y)


def test_the_water_masks_keep_their_shape(bridge):
    dry = np.array([-0.3, -0.05, 0.0, 0.05, 0.1, 0.5, 1.0, 2.0])
    assert np.array_equal(ground.band(dry, "ignore", 1.0), np.ones(8))
    assert np.array_equal(ground.band(dry, "avoid", 1.0), np.clip(dry / 0.15, 0.0, 1.0))
    expected = np.clip((dry + 0.1) / 0.15, 0.0, 1.0) * np.clip((1.0 - dry) / 0.15, 0.0, 1.0)
    assert np.array_equal(ground.band(dry, "shore", 1.0, depth=0.1), expected)
    assert np.array_equal(ground.band(dry, "shore", 0.2), np.clip(dry / 0.05, 0.0, 1.0) * np.clip((0.2 - dry) / 0.15, 0.0, 1.0))
    assert np.array_equal(ground.mask(None, None, np.zeros(5, dtype=int), None, "avoid", 1.0), np.ones(5))
    assert ground.MASK_MODES == ("avoid", "shore", "ignore")


def test_the_sediment_classes_and_grain_field_round_trip(bridge):
    edges = np.array([low for low, _ in grain_scale.SEDIMENT_CLASSES.values()] + [grain_scale.COARSEST_GRAIN])
    field = grain_scale.grain_field(edges)
    assert 0.0 < field[0] < 0.01 and field[-1] == 1.0 and np.all(np.diff(field) > 0.0)
    assert np.allclose(grain_scale.grain_of_field(field), edges, rtol=1e-12)
    assert [sediment.class_of(float(value) * 1.01) for value in edges[:-1]] == list(grain_scale.SEDIMENT_CLASSES)


def test_scatter_samples_the_provided_water_depth(bridge):
    pond_scene(bridge)
    recorder = Recorder(ground.provider("water_depth").compute)
    with Swapped({"water_depth": (recorder, ())}):
        placed = bridge.ok("scatter", target="Ground", source="Rock", min_distance=0.15, density_mask=["liquid"], name="Rocks", realize=True)
    assert recorder.asked == ["Ground"] and placed["count"] > 50


def test_ground_cover_samples_the_provided_water_depth(bridge):
    pond_scene(bridge)
    recorder = Recorder(ground.provider("water_depth").compute)
    with Swapped({"water_depth": (recorder, ())}):
        bridge.ok("ground_cover", target="Ground", populations=[{"name": "reeds", "element": "sedge", "density": 30.0, "liquid": "shore", "shore": 0.4}], seed=2)
    assert "Ground" in recorder.asked


def test_a_provider_registered_by_another_pack_answers_in_place_of_the_liquids(bridge):
    pond_scene(bridge)
    flooded = Recorder(lambda points, site, values: np.full(len(site.target.data.vertices), 5.0))
    with Swapped({"water_depth": (flooded, ())}):
        bridge.refuse("scatter", "bad_args", target="Ground", source="Rock", min_distance=0.15, density_mask=["liquid"], name="Drowned")
    assert flooded.asked == ["Ground"]


def test_liquid_bodies_rest_on_the_provided_height_field(bridge):
    dimple("Bowl", 6.0, 60, 1.0, 2.0)
    recorder = Recorder(ground.provider("height").compute)
    with Swapped({"height": (recorder, ())}):
        bridge.ok("liquid_body", kind="pond", ground=["Bowl"], point=[0.0, 0.0, 0.0], name="Pool")
    assert recorder.asked and sum(recorder.asked) > 100


run(globals())
