import math
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

import bpy
import numpy as np

from blendworks_bridge.packs.cover import cover_plan, cover_wind
from blendworks_bridge.packs.liquids import liquid_ripples
from blendworks_bridge.packs.render import exr_read
from blendworks_bridge.packs.sky import atmosphere_haze, weather_objects, wind_gusts
from final_helpers import EXACT

LUMINANCE = np.array([0.2126, 0.7152, 0.0722])


def picture(bridge, path, camera, width, height, samples=16):
    bridge.ok("render_final", path=path, camera=camera, width=width, height=height, samples=samples, **EXACT)
    return exr_read.read_exr(os.path.join(bridge.workspace, path)).stack("", "RGB") @ LUMINANCE


def sun_vector():
    suns = [obj for obj in bpy.context.scene.objects if obj.type == "LIGHT" and obj.data.type == "SUN"]
    strongest = max(suns, key=lambda obj: obj.data.energy)
    return np.array(strongest.matrix_world.to_3x3().col[2])


def correlation(first, second):
    first, second = first - first.mean(), second - second.mean()
    return float((first * second).sum() / math.sqrt(max((first * first).sum() * (second * second).sum(), 1e-24)))


def test_cloud_shadows_line_up_with_the_clouds(bridge):
    bridge.ok("add_primitive", type="plane", name="field", size=30_000.0)
    bridge.ok("weather", preset="fair_cumulus", time_of_day="afternoon", form="sheet", haze=False, seed=4)
    heights = [max((plane.matrix_world @ vertex.co).z for vertex in plane.data.vertices) for plane in weather_objects.objects(bpy.context.scene, ("cloud_shadow",))]
    height = min(heights)
    sun = sun_vector()
    flat = math.hypot(sun[0], sun[1])
    raised = math.radians(math.degrees(math.atan2(sun[2], flat)) + 25.0)
    aim = np.array([sun[0] / flat * math.cos(raised), sun[1] / flat * math.cos(raised), math.sin(raised)])
    bridge.ok("add_camera", name="Up", location=[0.0, 0.0, 1.0], target=list(aim * 1000.0 + np.array([0.0, 0.0, 1.0])), lens=50.0, active=False)
    sky = picture(bridge, "sky.exr", "Up", 48, 48)
    sky = np.minimum(sky, np.percentile(sky, 98.0))
    bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y = 48, 48
    rays = atmosphere_haze.pixel_rays(bpy.context.scene, bpy.data.objects["Up"], 48, 48)
    layer = rays[..., :2] * ((height - 1.0) / rays[..., 2])[..., None]
    ground = layer - sun[:2] * (height / sun[2])
    centre = ground.reshape(-1, 2).mean(axis=0)
    span = float(np.ptp(ground.reshape(-1, 2), axis=0).max()) * 1.3
    bridge.ok("add_camera", name="Down", location=[float(centre[0]), float(centre[1]), 300.0], rotation=[0.0, 0.0, 0.0], orthographic_scale=span, active=False)
    floor = picture(bridge, "floor.exr", "Down", 96, 96)

    def shadow_at(points):
        column = np.clip(((points[..., 0] - centre[0]) / span + 0.5) * 96, 0, 95).astype(int)
        row = np.clip((0.5 - (points[..., 1] - centre[1]) / span) * 96, 0, 95).astype(int)
        return floor[row, column]

    darkness = -shadow_at(ground)
    lined_up = correlation(sky.ravel(), darkness.ravel())
    shifted = correlation(sky.ravel(), -shadow_at(ground + np.array([0.35 * span, 0.0])).ravel())
    assert sky.std() > 0.02 and floor.std() > 0.01, (sky.std(), floor.std())
    assert lined_up > 0.5, (lined_up, shifted)
    assert lined_up > shifted + 0.3, (lined_up, shifted)


def test_distance_layers_lose_contrast_by_the_extinction(bridge):
    bridge.ok("sky", sun={"elevation": 40.0, "azimuth": 180.0})
    bridge.ok("add_material", name="light", base_color=[0.8, 0.8, 0.8], roughness=1.0)
    bridge.ok("add_material", name="dark", base_color=[0.04, 0.04, 0.04], roughness=1.0)
    layers = {}
    for distance, angle in ((800.0, -6.0), (3000.0, 0.0), (6000.0, 6.0)):
        side = 0.025 * distance
        centre = math.tan(math.radians(angle)) * distance
        for offset, shade in ((-0.5, "light"), (0.5, "dark")):
            name = f"board_{int(distance)}_{shade}"
            bridge.ok("add_primitive", type="plane", name=name, size=side, location=[centre + offset * side, distance, 0.01 * distance + 0.5 * side], rotation=[90.0, 0.0, 0.0])
            bridge.ok("assign_material", name=name, material=shade)
        layers[distance] = (centre, side)
    bridge.ok("add_camera", name="Cam", location=[0.0, 0.0, 0.0], target=[0.0, 1000.0, 15.0], lens=100.0)
    clear = picture(bridge, "clear.exr", "Cam", 160, 90, 8)
    result = bridge.ok("atmosphere", visibility=8000.0, method="depth", tint=[1.0, 1.0, 1.0])
    hazed = picture(bridge, "hazed.exr", "Cam", 160, 90, 8)
    sigma = 3.912 / result["visibility"]
    rays = atmosphere_haze.pixel_rays(bpy.context.scene, bpy.data.objects["Cam"], 160, 90)
    for distance, (centre, side) in layers.items():
        reach = distance / np.maximum(rays[..., 1], 1e-6)
        across = rays[..., 0] * reach - centre
        height = rays[..., 2] * reach - 0.01 * distance
        inside = (height > 0.2 * side) & (height < 0.8 * side)
        light = inside & (across > -0.8 * side) & (across < -0.2 * side)
        dark = inside & (across > 0.2 * side) & (across < 0.8 * side)
        assert light.sum() > 2 and dark.sum() > 2, (distance, light.sum(), dark.sum())
        before = clear[light].mean() - clear[dark].mean()
        after = hazed[light].mean() - hazed[dark].mean()
        expected = math.exp(-sigma * distance)
        assert abs(after / before - expected) < 0.05 + 0.1 * expected, (distance, after / before, expected)


def test_gusts_have_the_cited_intensity_and_run_along_the_wind(bridge):
    field = wind_gusts.GustField(6.0, 90.0, 7)
    xy = np.random.default_rng(2).uniform(0.0, 2048.0, (20_000, 2))
    speeds = field.speed_at(xy)
    assert abs(speeds.std() / speeds.mean() - wind_gusts.intensity()) < 0.03, (speeds.std() / speeds.mean(), wind_gusts.intensity())
    step = 60.0
    along = correlation(field.gust(xy), field.gust(xy + np.array([step, 0.0])))
    across = correlation(field.gust(xy), field.gust(xy + np.array([0.0, step])))
    assert along > across + 0.15, (along, across)
    later = wind_gusts.GustField(6.0, 90.0, 7, time=10.0)
    assert np.allclose(later.gust(xy + np.array([60.0, 0.0])), field.gust(xy), atol=1e-9)


def test_cats_paws_follow_the_gusts_on_the_water(bridge):
    tile = {"pattern": np.array([[-2.0, 0.0], [1.0, 3.0]]), "size": 100.0, "intensity": 0.2, "offset": [0.0, 0.0]}
    made = liquid_ripples.gust_roughness("paws", tile, 5.0)
    pixels = np.empty(16, dtype=np.float32)
    made["image"].pixels.foreach_get(pixels)
    gain = pixels.reshape(2, 2, 4)[..., 0]
    local = 5.0 * (1.0 + 0.2 * tile["pattern"])
    expected = np.sqrt(liquid_ripples.slope_variance(local) / liquid_ripples.slope_variance(5.0))
    assert np.allclose(gain, expected, atol=1e-5)
    assert gain[1, 1] > 1.0 > gain[0, 0]
    bridge.ok("heightfield", name="basin", size=[200.0, 200.0], resolution=41, height=6.0, seed=2, scale=80.0, octaves=3, hurst=0.6, form="none")
    bridge.ok("weather", preset="fair_cumulus", form="sheet", haze=False)
    low = min(vertex.co.z for vertex in bpy.data.objects["basin"].data.vertices)
    lowest = min(bpy.data.objects["basin"].data.vertices, key=lambda vertex: vertex.co.z).co
    result = bridge.ok("liquid_body", kind="pond", name="pond", ground=["basin"], point=[lowest.x, lowest.y, low])
    assert "gusts" in result["waves"], result["waves"]
    assert bpy.data.materials["pond"].node_tree.nodes.get("lq_gusts") is not None


def test_grass_bends_with_the_gust_over_it(bridge):
    assert math.isclose(math.degrees(cover_wind.bend_angles(np.array([cover_wind.BENDING["reference_speed"]]))[0]), cover_wind.BENDING["reference_angle"])
    assert np.all(np.diff(cover_wind.bend_angles(np.linspace(0.0, 30.0, 50))) >= 0.0)
    gusts = SimpleNamespace(direction=90.0, speed_at=lambda points, height: np.array([2.0, 12.0]))
    upright = np.stack([np.eye(3), np.eye(3)])
    bent, angles = cover_wind.lean_in_wind(upright, np.zeros((2, 3)), gusts, cover_plan.rotation_about)
    tops = bent[:, :, 2]
    assert tops[1, 0] > tops[0, 0] > 0.0, tops
    assert abs(tops[0, 1]) < 1e-9 and abs(tops[1, 1]) < 1e-9
    assert math.isclose(math.acos(tops[1, 2]), angles[1], rel_tol=1e-6)
    assert cover_plan.gusts_over(bpy.context.scene) is None
    bridge.ok("weather", preset="fair_cumulus", form="sheet", haze=False)
    assert cover_plan.gusts_over(bpy.context.scene) is not None


run(globals())
