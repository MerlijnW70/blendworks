"""Lens character from optics: thin-lens circles of confusion and blade-shaped bokeh, cos^4 vignetting, Brown-Conrady distortion and the ground-truth camera file."""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

from final_helpers import EXACT, emissive, split_card
from harness import run

from blendworks_bridge.packs.render import camera_lens, exr_read

WIDTH, HEIGHT = 256, 144
CIRCLE_TOLERANCE = 0.1
VIGNETTE_TOLERANCE = 0.02
SPOT_PIXELS = 1.0


def black_world():
    world = bpy.data.worlds.new("Black")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.0
    bpy.context.scene.world = world


def white_world():
    world = bpy.data.worlds.new("White")
    world.use_nodes = True
    background = world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    background.inputs["Strength"].default_value = 1.0
    bpy.context.scene.world = world


def point_light(bridge, location, radius=0.002):
    bridge.ok("add_primitive", type="sphere", name="Point", radius=radius, location=list(location), segments=12, rings=6)
    bridge.ok("assign_material", name="Point", material=emissive(bridge, "glow", 1000.0))


def rendered(bridge, name, **extra):
    bridge.ok("render_final", path=f"{name}.exr", **dict(EXACT, width=WIDTH, height=HEIGHT, samples=extra.pop("samples", 64), **extra))
    return exr_read.read_exr(os.path.join(bridge.workspace, f"{name}.exr")).stack("", "RGB").mean(axis=-1)


def disc_share(h):
    return (math.acos(h) - h * math.sqrt(1.0 - h * h)) / math.pi


def disc_rise():
    low, high = 0.0, 1.0
    for _ in range(60):
        middle = 0.5 * (low + high)
        low, high = (middle, high) if disc_share(middle) > 0.1 else (low, middle)
    return low


def rise_width(profile):
    levels = (profile - profile.min()) / (profile.max() - profile.min())
    columns = np.arange(len(profile), dtype=float)
    if levels[0] > levels[-1]:
        levels, columns = levels[::-1], columns[::-1]
    levels = np.maximum.accumulate(levels)
    return abs(float(np.interp(0.9, levels, columns) - np.interp(0.1, levels, columns)))


def test_the_circle_of_confusion_follows_the_thin_lens_formula(bridge):
    focal, fstop, focus, distance = 50.0, 1.4, 0.7, 4.0
    black_world()
    bridge.ok("add_camera", name="Cam", location=[0.0, 0.0, 0.0], rotation=[90.0, 0.0, 0.0], lens=focal)
    split_card(bridge, "Edge", distance, 6.0)
    bridge.ok("camera_setup", name="Cam", fstop=fstop, focus_distance=focus)
    image = rendered(bridge, "edge", samples=128)
    profile = image[HEIGHT // 2 - 8:HEIGHT // 2 + 8].mean(axis=0)
    circle = (focal / fstop) * abs(distance - focus) / distance * focal / (focus * 1000.0 - focal)
    expected = circle / (36.0 / WIDTH) * disc_rise()
    measured = abs(rise_width(profile))
    assert abs(measured / expected - 1.0) < CIRCLE_TOLERANCE, (measured, expected)


def test_natural_vignetting_follows_cos4_of_the_field_angle(bridge):
    white_world()
    bridge.ok("add_camera", name="Cam", location=[0.0, 0.0, 0.0], rotation=[90.0, 0.0, 0.0], lens=24.0)
    flat = rendered(bridge, "flat", samples=4)
    bridge.ok("camera_setup", name="Cam", natural_vignetting=True)
    shaded = rendered(bridge, "shaded", samples=4)
    pixel = 36.0 / WIDTH
    x = (np.arange(WIDTH) + 0.5 - WIDTH / 2.0) * pixel
    y = (np.arange(HEIGHT) + 0.5 - HEIGHT / 2.0) * pixel
    angle = np.arctan(np.hypot(x[None, :], y[:, None]) / 24.0)
    ratio = shaded / flat
    assert np.abs(ratio - np.cos(angle) ** 4).max() < VIGNETTE_TOLERANCE, float(np.abs(ratio - np.cos(angle) ** 4).max())
    assert ratio[0, 0] < 0.6 and abs(ratio[HEIGHT // 2, WIDTH // 2] - 1.0) < VIGNETTE_TOLERANCE


def spot_centre(image):
    weights = np.clip(image - 0.1 * image.max(), 0.0, None)
    rows, columns = np.indices(image.shape)
    return float((columns * weights).sum() / weights.sum()), float((rows * weights).sum() / weights.sum())


def test_distortion_moves_points_by_the_profile_coefficients(bridge):
    black_world()
    bridge.ok("add_camera", name="Cam", location=[0.0, 0.0, 0.0], rotation=[90.0, 0.0, 0.0], lens=6.0)
    bridge.ok("camera_setup", name="Cam", sensor_width=7.6, lens_profile="compact_zoom")
    bridge.ok("camera_setup", name="Cam", depth_of_field=False, natural_vignetting=False)
    half = 0.5 * HEIGHT
    xu, yu = 1.5, 0.8
    pixel_mm = 7.6 / WIDTH
    direction = Vector((xu * half * pixel_mm, 6.0, yu * half * pixel_mm)).normalized()
    point_light(bridge, tuple(direction * 10.0), radius=0.01)
    image = rendered(bridge, "distorted", samples=16)
    terms = camera_lens.coefficients(camera_lens.PROFILES["compact_zoom"]["distortion"], 6.0, 7.6)
    xd, yd = camera_lens.distort(xu, yu, terms)
    column, row = spot_centre(image)
    found_x = (column + 0.5 - WIDTH / 2.0) / half
    found_y = -(row + 0.5 - HEIGHT / 2.0) / half
    assert abs(found_x - xd) * half < SPOT_PIXELS and abs(found_y - yd) * half < SPOT_PIXELS, ((found_x, found_y), (xd, yd), (xu, yu))
    assert abs(xd - xu) * half > 3.0 * SPOT_PIXELS


def test_undistort_inverts_distort(bridge):
    terms = camera_lens.coefficients(camera_lens.PROFILES["compact_zoom"]["distortion"], 6.1 * 4.63, 36.0)
    x, y = np.meshgrid(np.linspace(-1.7, 1.7, 9), np.linspace(-1.0, 1.0, 5))
    xd, yd = camera_lens.distort(x, y, terms)
    back = camera_lens.undistort(xd, yd, terms)
    assert np.abs(back[0] - x).max() < 1e-9 and np.abs(back[1] - y).max() < 1e-9


def test_the_ground_truth_file_projects_like_the_camera(bridge):
    black_world()
    bridge.ok("add_camera", name="Cam", location=[1.0, -2.0, 0.5], rotation=[80.0, 0.0, 20.0], lens=35.0)
    bridge.ok("camera_setup", name="Cam", shift_x=0.05, shift_y=-0.02, physical={"shutter": 0.01, "iso": 400.0, "aperture": 4.0})
    result = bridge.ok("render_final", path="truth.png", **dict(EXACT, width=WIDTH, height=HEIGHT, samples=1))
    with open(os.path.join(bridge.workspace, result["camera_truth"]), encoding="utf-8") as handle:
        truth = json.load(handle)
    intrinsics, extrinsics = truth["intrinsics"], truth["extrinsics"]
    point = np.array([2.0, 6.0, 1.3])
    seen = np.array(extrinsics["rotation"]) @ point + np.array(extrinsics["translation"])
    u = intrinsics["fx"] * seen[0] / seen[2] + intrinsics["cx"]
    v = intrinsics["fy"] * seen[1] / seen[2] + intrinsics["cy"]
    blender = world_to_camera_view(bpy.context.scene, bpy.data.objects["Cam"], Vector(point))
    assert abs(u - blender.x * WIDTH) < 1e-3 and abs(v - (1.0 - blender.y) * HEIGHT) < 1e-3, ((u, v), tuple(blender))
    assert truth["exposure"]["shutter"] == 0.01 and truth["exposure"]["iso"] == 400.0 and truth["exposure"]["fstop"] == 4.0, truth["exposure"]
    assert abs(truth["exposure"]["ev100"] - math.log2(16.0 / 0.01 * 100.0 / 400.0)) < 1e-3, truth["exposure"]


run(globals())
