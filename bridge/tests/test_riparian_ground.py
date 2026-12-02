"""A waterside as full as a real one: zonation by height above the water, dense cover near the camera, sediment sorted by
the flow, a drift line at the high-water mark, stones sunk into the ground, and the dry meadow as it was."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np
from mathutils import Vector

from final_helpers import EXACT
from harness import run

from blendworks_bridge.packs.sky import atmosphere_haze
from blendworks_bridge.packs.cover import cover_presets, meadow_rules, riparian
from blendworks_bridge.packs.render import exr_read
from blendworks_bridge.packs.terrain.grain_scale import SEDIMENT_CLASSES, grain_of_field
from blendworks_bridge.packs.terrain import ground_form, sediment
from blendworks_bridge.packs.modelling import stone_contact
from blendworks_bridge.packs.render import render_outputs

DRY_MEADOW = {"short_grass": 10823, "tall_grass": 404, "sedges": 23, "daisies": 14, "buttercups": 207, "knapweed": 17, "ragged_robin": 18,
              "thatch": 3186, "pebbles": 68, "moss": 0, "molehills": 1}
DRY_TOLERANCE = 0.02
BARE_LIMIT = 0.2
NEAR_CAMERA = 10.0
RING_SHARE = 0.6
OPEN_CENTRELINE = 0.8
REED_REACH = 0.4
HIGH_WATER_MARK = (0.25, 0.6)


def density_at(name, metres):
    population = next(item for item in cover_presets.MEADOW if item["name"] == name)
    fields = {field: np.array([0.5]) for field in meadow_rules.FIELDS}
    fields["water_height"] = np.array([riparian.height(metres)])
    fields["water_reach"] = np.array([0.0])
    fields["grain"] = np.array([0.0])
    fields["moisture"] = np.array([0.6])
    fields["current"] = np.array([0.0])
    fields["stream_depth"] = np.array([0.0])
    return float(meadow_rules.effect(population, fields, "density")[0])


def test_zonation_runs_from_reeds_to_meadow_with_height_above_the_water(bridge):
    heights = np.linspace(-1.0, 2.0, 301)
    order = []
    for name in ("reeds", "edge_sedges", "wet_grasses", "short_grass"):
        densities = np.array([density_at(name, value) for value in heights])
        assert densities.max() > 0.3, name
        order.append(float(heights[np.argmax(densities > 0.5 * densities.max())]))
    assert order == sorted(order) and len(set(order)) == len(order), order
    assert density_at("reeds", 1.0) == 0.0 and density_at("short_grass", -0.2) == 0.0


def test_sediment_grain_falls_with_slower_flow(bridge):
    speeds = np.array([2.0, 1.0, 0.5, 0.2, 0.05])
    grains = sediment.mobile_grain(speeds)
    assert np.all(np.diff(grains) < 0.0), grains
    assert sediment.class_of(float(sediment.mobile_grain(1.5))) == "gravel"
    assert sediment.class_of(float(sediment.mobile_grain(0.4))) == "sand"
    assert sediment.class_of(float(sediment.mobile_grain(0.05))) == "mud"
    river_scene(bridge)
    flow = sediment.Flow(bpy.context.scene)
    water = bpy.data.objects["River"]
    depth = np.zeros(len(water.data.vertices))
    water.data.attributes["lq_depth"].data.foreach_get("value", depth)
    points = np.array([list(water.matrix_world @ vertex.co) for vertex in water.data.vertices])
    deep, shallow = points[depth > 0.8 * depth.max()], points[(depth > 0.05) & (depth < 0.3 * depth.max())]
    assert len(deep) and len(shallow)
    coarse = flow.grain(deep, -depth[depth > 0.8 * depth.max()])
    fine = flow.grain(shallow, -depth[(depth > 0.05) & (depth < 0.3 * depth.max())])
    assert np.median(coarse) > np.median(fine), (np.median(coarse), np.median(fine))
    bank = flow.grain(shallow[:10], np.full(10, 0.5))
    assert np.all(bank < fine[:10]), (bank, fine[:10])
    bridge.ok("meadow_fields", targets=["Land"], seed=1)
    land = bpy.data.objects["Land"].data
    relief = attribute_values(land, ground_form.RELIEF_ATTRIBUTE)
    grain = grain_of_field(attribute_values(land, "meadow_grain"))
    under = attribute_values(land, "meadow_water_height") < riparian.height(-0.1)
    assert under.sum() > 20
    expected = np.where(grain < SEDIMENT_CLASSES["sand"][0], ground_form.ROUGHNESS["mud"],
                        np.where(grain < SEDIMENT_CLASSES["gravel"][0], ground_form.ROUGHNESS["soil"], ground_form.ROUGHNESS["gravel"]))
    assert np.allclose(relief[under], expected[under], atol=1e-4), (relief[under][:5], expected[under][:5])


def attribute_values(mesh, name):
    values = np.zeros(len(mesh.vertices), dtype=np.float32)
    mesh.attributes[name].data.foreach_get("value", values)
    return values.astype(float)


def river_scene(bridge):
    bridge.ok("heightfield", name="Land", size=[40.0, 40.0], resolution=161, height=1.2, scale=18.0, octaves=4, hurst=0.75, seed=11)
    path = [[x, y, 0.0] for x, y in [(1.0, 16.0), (12.0, 19.0), (22.0, 21.5), (30.0, 19.0), (39.0, 21.0)]]
    bridge.ok("material_procedural", name="Bank", soil={"moisture": 0.45})
    bridge.ok("assign_material", name="Land", material="Bank")
    return bridge.ok("liquid_body", kind="river", name="River", ground=["Land"], path=path, width=4.0, depth=0.7, seed=5)


def lake_shore(bridge):
    """A bowl holding a still lake: the ground rises from 1 m under the water at the middle to the shore 7 m out and on."""
    count = 201
    xs = np.linspace(-10.0, 10.0, count)
    grid_x, grid_y = np.meshgrid(xs, xs)
    z = 0.02 * (grid_x ** 2 + grid_y ** 2) - 1.0 + 0.01 * np.sin(grid_x * 1.3)
    vertices = np.column_stack([grid_x.ravel(), grid_y.ravel(), z.ravel()]).tolist()
    faces = [[row * count + column, row * count + column + 1, (row + 1) * count + column + 1, (row + 1) * count + column]
             for row in range(count - 1) for column in range(count - 1)]
    bridge.ok("mesh_from_data", name="Shore", vertices=vertices, faces=faces)
    bridge.ok("liquid_body", kind="lake", name="Lake", ground=["Shore"], point=[0.0, 0.0, 0.0], level=0.0, seed=1)
    bridge.ok("add_camera", name="Cam", location=[0.0, 9.5, 2.5], target=[0.0, 0.0, 0.0])


def instance_points(prefix):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    found = []
    for instance in depsgraph.object_instances:
        if instance.is_instance and instance.parent is not None and instance.parent.name.startswith(prefix):
            found.append(list(instance.matrix_world.translation))
    return np.array(found).reshape(-1, 3)


def test_the_drift_line_lies_at_the_high_water_mark(bridge):
    lake_shore(bridge)
    drift = [population for population in cover_presets.MEADOW if population["name"] == "drift_leaves"]
    bridge.ok("ground_cover", target="Shore", camera="Cam", near=30.0, seed=3, populations=[dict(population) for population in drift])
    points = instance_points("GroundCover_drift_leaves")
    assert len(points) > 50, len(points)
    low, high = HIGH_WATER_MARK
    assert points[:, 2].min() >= low - riparian.SOFT - 0.03 and points[:, 2].max() <= high + riparian.SOFT + 0.03, (points[:, 2].min(), points[:, 2].max())
    assert np.mean((points[:, 2] >= low) & (points[:, 2] <= high)) > 0.6


def test_stones_sit_in_the_ground_with_cover_up_against_them(bridge):
    lake_shore(bridge)
    shore = bpy.data.objects["Shore"]
    before = np.array([list(shore.matrix_world @ vertex.co) for vertex in shore.data.vertices])
    stones = bridge.ok("shore_stones", target="Shore", name="Rocks", shore_width=3.0, shore_depth=0.4, cluster_density=0.2, per_cluster=4.0,
                       size_range=[0.3, 0.6], seed=2, max_count=40)
    after = np.array([list(shore.matrix_world @ vertex.co) for vertex in shore.data.vertices])
    assert stones["embedded"]["ground_vertices_moved"] > 0
    objects = [bpy.data.objects[name] for name in stones["objects"]]
    assert all(stone_contact.is_stone(obj) for obj in objects)
    land = [stone for stone in stones["stones"] if stone["position"][2] > 0.05]
    assert land, stones["stones"][:3]
    raised, ringed = 0, 0
    for stone in land:
        radius = 0.5 * 0.85 * stone["size"]
        centre = np.array(stone["position"][:2])
        ring = np.hypot(before[:, 0] - centre[0], before[:, 1] - centre[1])
        near = (ring > radius) & (ring < radius * (1.0 + stone_contact.COLLAR_REACH))
        if near.any():
            ringed += 1
            raised += int(np.all(after[near, 2] >= before[near, 2] - 1e-6) and np.any(after[near, 2] > before[near, 2] + 1e-4))
    assert ringed and raised >= 0.8 * ringed, (raised, ringed)
    tree = stone_tree(objects)
    gaps = 0
    for stone in land:
        radius = 0.5 * 0.85 * stone["size"]
        for angle in np.linspace(0.0, 2.0 * math.pi, 12, endpoint=False):
            x = stone["position"][0] + 1.02 * radius * math.cos(angle)
            y = stone["position"][1] + 1.02 * radius * math.sin(angle)
            hit = tree.ray_cast(Vector((x, y, 10.0)), Vector((0.0, 0.0, -1.0)))[0]
            ground = ground_height(shore, x, y)
            gaps += int(hit is None and ground is None)
    assert gaps == 0
    material = bpy.data.materials[next(iter(slot.material.name for slot in objects[0].material_slots))]
    assert material.node_tree.nodes.get(stone_contact.STAIN_NODE) is not None
    grass = [{"name": "lawn", "element": "grass", "density": 300.0, "avoid": 0.12, "params": {"blades": 6, "height": [0.08, 0.2]}}]
    bridge.ok("ground_cover", target="Shore", camera="Cam", near=30.0, seed=4, obstacles=stones["objects"], populations=grass)
    points = instance_points("GroundCover_lawn")
    close, far = 0, 0
    close_area, far_area = 0.0, 0.0
    for stone in land:
        radius = 0.5 * 0.85 * stone["size"]
        distance = np.hypot(points[:, 0] - stone["position"][0], points[:, 1] - stone["position"][1])
        close += int(((distance > radius) & (distance < radius + 0.15)).sum())
        far += int(((distance > radius + 0.5) & (distance < radius + 1.0)).sum())
        close_area += math.pi * ((radius + 0.15) ** 2 - radius ** 2)
        far_area += math.pi * ((radius + 1.0) ** 2 - (radius + 0.5) ** 2)
    assert far > 0 and close / close_area >= RING_SHARE * far / far_area, (close / close_area, far / far_area)
    biggest = max(land, key=lambda stone: stone["size"])
    radius = 0.5 * 0.85 * biggest["size"]
    x, y, z = biggest["position"]
    half = radius + 1.1
    bridge.ok("add_camera", name="Top", location=[x, y, z + 3.0], rotation=[0.0, 0.0, 0.0])
    top = bpy.data.objects["Top"].data
    top.type, top.ortho_scale = "ORTHO", 2.0 * half
    bridge.ok("render_final", path="stone.exr", camera="Top", **dict(EXACT, width=96, height=96, samples=4, passes=["object_id"]))
    layers = exr_read.read_exr(os.path.join(bridge.workspace, "stone.passes.exr"))
    bare = object_mask(layers, "Shore")
    rows, columns = np.mgrid[0:96, 0:96]
    distance = np.hypot((columns + 0.5) / 96 * 2.0 * half - half, half - (rows + 0.5) / 96 * 2.0 * half)
    stone = np.zeros(bare.shape, dtype=bool)
    for name in stones["objects"]:
        stone |= object_mask(layers, name)
    contact = (distance > radius) & (distance < radius + 0.15) & ~stone
    open_ground = (distance > radius + 0.5) & (distance < radius + 1.0) & ~stone
    assert open_ground.any() and bare[contact].mean() <= bare[open_ground].mean() + 0.15, (bare[contact].mean(), bare[open_ground].mean())


def stone_tree(objects):
    from mathutils.bvhtree import BVHTree

    corners, faces = [], []
    for obj in objects:
        offset = len(corners)
        corners.extend([obj.matrix_world @ vertex.co for vertex in obj.data.vertices])
        faces.extend([[offset + index for index in polygon.vertices] for polygon in obj.data.polygons])
    return BVHTree.FromPolygons(corners, faces)


def ground_height(obj, x, y):
    from mathutils.bvhtree import BVHTree

    tree = BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get())
    hit = tree.ray_cast(Vector((x, y, 10.0)), Vector((0.0, 0.0, -1.0)))[0]
    return None if hit is None else hit.z


def test_the_riverside_is_full_near_the_camera(bridge):
    """Of the ground above the water within 10 m of the camera, the share where bare land shows (no plant, stone or litter)."""
    river_scene(bridge)
    water = bpy.data.objects["River"]
    points = np.array([list(water.matrix_world @ vertex.co) for vertex in water.data.vertices])
    edge = points[np.argmin(np.abs(points[:, 0] - 20.0) + 10.0 * (points[:, 1] > np.median(points[:, 1])))]
    camera = [float(edge[0]), float(edge[1]) - 2.0, float(edge[2]) + 1.2]
    bridge.ok("add_camera", name="Eye", location=camera, target=[float(edge[0]) + 6.0, float(edge[1]) - 1.0, float(edge[2])], lens=24.0)
    stones = bridge.ok("shore_stones", target="Land", name="Rocks", shore_width=1.8, shore_depth=0.4, cluster_density=0.3, per_cluster=8.0, seed=4, max_count=200)
    bridge.ok("sky", sun={"elevation": 40.0, "azimuth": 150.0})
    bridge.ok("ground_cover", target="Land", preset="meadow", camera="Eye", near=8.0, view_only=True, budget=1_500_000, obstacles=stones["objects"], seed=5)
    bridge.ok("render_final", path="side.exr", **dict(EXACT, width=96, height=64, samples=4, passes=["depth", "object_id"]))
    layers = exr_read.read_exr(os.path.join(bridge.workspace, "side.passes.exr"))
    depth = layers.channel("ViewLayer.Depth.Z")
    rays = atmosphere_haze.pixel_rays(bpy.context.scene, bpy.data.objects["Eye"], depth.shape[1], depth.shape[0])
    height = camera[2] + rays[..., 2] * depth
    near = (depth < NEAR_CAMERA) & (height > float(edge[2]) + 0.02)
    bare = near & object_mask(layers, "Land")
    assert near.sum() > 100, near.sum()
    share = float(bare.sum() / near.sum())
    assert share < BARE_LIMIT, share


def object_mask(layers, name):
    """Pixels whose front object (Cryptomatte, first rank) is the named one."""
    manifest = render_outputs.manifest_of(layers.metadata, "ViewLayer")
    ids = layers.channel("ViewLayer.CryptoObject00.r").view(np.uint32)
    coverage = layers.channel("ViewLayer.CryptoObject00.g")
    return (ids == np.uint32(render_outputs.hash_bits(manifest[name]))) & (coverage >= render_outputs.MIN_COVERAGE)


def reeds_only():
    return [dict(population) for population in cover_presets.MEADOW if population["name"] == "reeds"]


def test_a_flowing_river_keeps_its_channel_open_and_a_lake_its_reed_belt(bridge):
    """In a stream reeds fringe the shallow, slack margins and leave the thalweg open; in still water they follow depth."""
    river = river_scene(bridge)
    bridge.ok("add_camera", name="Eye", location=[20.0, 10.0, 6.0], target=[20.0, 20.0, 0.0])
    bridge.ok("ground_cover", target="Land", camera="Eye", near=60.0, seed=5, populations=reeds_only())
    reeds = instance_points("GroundCover_reeds")
    path = np.array(river["path"])
    lengths = np.hypot(*np.diff(path[:, :2], axis=0).T)
    samples = []
    for start, end, length in zip(path[:-1], path[1:], lengths):
        for share in np.arange(0.0, 1.0, 0.25 / max(length, 1e-6)):
            samples.append(start[:2] + share * (end[:2] - start[:2]))
    samples = np.array(samples)
    assert len(reeds), "no reeds along the river"
    nearest = np.min(np.hypot(samples[:, None, 0] - reeds[None, :, 0], samples[:, None, 1] - reeds[None, :, 1]), axis=1)
    open_share = float(np.mean(nearest > REED_REACH))
    assert open_share >= OPEN_CENTRELINE, open_share
    bridge.ok("new_scene")
    lake_shore(bridge)
    bridge.ok("ground_cover", target="Shore", camera="Cam", near=30.0, seed=5, populations=reeds_only())
    belt = instance_points("GroundCover_reeds")
    assert len(belt) and float(belt[:, 2].min()) < -0.5, (len(belt), belt[:, 2].min() if len(belt) else None)


def test_scattered_rocks_sit_in_the_ground(bridge):
    lake_shore(bridge)
    bridge.ok("add_primitive", type="ico_sphere", name="Rock", radius=0.3, location=[0.0, 0.0, -20.0])
    shore = bpy.data.objects["Shore"]
    before = np.array([list(shore.matrix_world @ vertex.co) for vertex in shore.data.vertices])
    result = bridge.ok("scatter", target="Shore", sources=[{"name": "Rock"}], min_distance=1.5, max_count=12, embed=0.4, seed=3, name="Rocks", realize=True)
    after = np.array([list(shore.matrix_world @ vertex.co) for vertex in shore.data.vertices])
    assert result["embedded"]["ground_vertices_moved"] > 0 and np.any(after[:, 2] > before[:, 2] + 1e-4)
    placed = [bpy.data.objects[result["name"]]]
    assert all(stone_contact.is_stone(obj) for obj in placed)
    assert all(obj.data.attributes.get(stone_contact.CONTACT_ATTRIBUTE) is not None for obj in placed)


def test_the_dry_meadow_keeps_its_density(bridge):
    bridge.ok("heightfield", name="Hill", size=[12.0, 12.0], resolution=61, height=1.0, scale=8.0, octaves=3, hurst=0.6, seed=2)
    bridge.ok("add_camera", name="Cam", location=[0.0, -10.0, 2.0], target=[6.0, 6.0, 0.0])
    bridge.ok("sky", sun={"elevation": 40.0, "azimuth": 160.0})
    result = bridge.ok("ground_cover", target="Hill", preset="meadow", point=[6.0, 6.0, 0.0], near=30.0, seed=7, budget=400000)
    counts = {population["name"]: population["count"] for population in result["populations"]}
    for name, expected in DRY_MEADOW.items():
        assert abs(counts[name] - expected) <= DRY_TOLERANCE * max(expected, 50), (name, counts[name], expected)
    assert all(counts[population["name"]] == 0 for population in riparian.RIPARIAN), counts


run(globals())
