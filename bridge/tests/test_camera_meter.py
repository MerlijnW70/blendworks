"""The reflected-light meter against analytic luminance: a dim sphere lit only through a hole, a sunlit ground at midday and a card against a bright sky."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy
import numpy as np

from final_helpers import EXACT
from harness import run

from blendworks_bridge.core.photometry import scene_unit
from blendworks_bridge.packs.render import camera_exposure, camera_meter, exr_read
from blendworks_bridge.packs.render.commands.render_final import METER_SAMPLES, METER_WIDTH

THIRD_STOP = 1.0 / 3.0
ALBEDO = 0.5
QUICK = dict(EXACT, width=64, height=36, samples=1, light_paths="full")
METER_HEIGHT = 90


def lambert(name, albedo):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    diffuse = nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = (albedo, albedo, albedo, 1.0)
    output = nodes.new("ShaderNodeOutputMaterial")
    material.node_tree.links.new(diffuse.outputs["BSDF"], output.inputs["Surface"])
    return material


def sky(radiance):
    world = bpy.data.worlds.new("Uniform")
    world.use_nodes = True
    background = world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    background.inputs["Strength"].default_value = radiance
    bpy.context.scene.world = world


def sun(bridge, strength, rotation):
    bridge.ok("add_light", type="sun", name="Sun", energy=strength, rotation=list(rotation))
    bpy.data.objects["Sun"].data.angle = math.radians(0.5)


def camera(bridge, location, rotation, lens=50.0):
    bridge.ok("add_camera", name="Cam", location=list(location), rotation=list(rotation), lens=lens)


def stops(found, target):
    return math.log2(found / target)


def metered_candela(bridge, mode):
    bridge.ok("camera_setup", name="Cam", metering=mode)
    return bridge.ok("render_final", path=f"metered_{mode}.png", **QUICK)["exposure"]


def old_meter_candela(bridge, mode):
    bridge.ok("camera_setup", name="Cam", exposure=0.0)
    bridge.ok("render_final", path="old.exr", **dict(QUICK, width=METER_WIDTH, height=METER_HEIGHT, samples=METER_SAMPLES))
    rgb = exr_read.read_exr(os.path.join(bridge.workspace, "old.exr")).stack("", "RGB")
    return camera_exposure.meter(rgb, mode) * scene_unit()


def check(bridge, name, targets):
    for mode, target in targets.items():
        exposure = metered_candela(bridge, mode)
        target = target(exposure["meter"]["zone_pixels"]) if callable(target) else target
        old = stops(old_meter_candela(bridge, mode), target * scene_unit())
        new = stops(exposure["key_luminance"], target * scene_unit())
        print(f"meter {name} {mode}: new {new:+.3f} stops (samples {exposure['meter']['samples']}), old {old:+.3f} stops")
        assert abs(new) <= THIRD_STOP, (name, mode, new, exposure)


def pixel_rays(cam, width, height):
    data = cam.data
    across = 0.5 * data.sensor_width / data.lens
    u = ((np.arange(width) + 0.5) / width * 2.0 - 1.0) * across
    v = ((np.arange(height) + 0.5) / height * 2.0 - 1.0) * across * height / width
    grid_u, grid_v = np.meshgrid(u, v[::-1])
    local = np.stack([grid_u, grid_v, -np.ones_like(grid_u)], axis=-1)
    rotation = np.array(cam.matrix_world.to_3x3())
    rays = local @ rotation.T
    return rays / np.linalg.norm(rays, axis=-1, keepdims=True), np.array(cam.matrix_world.translation)


def analytic_key(image, mode):
    luminance, weights = camera_meter.luminance_and_weights(np.repeat(image[..., None], 3, axis=-1), mode, None)
    return lambda zone: camera_meter.zone_key([luminance], weights, mode, zone)[0]


def sphere_with_hole(bridge, radius, cap):
    bridge.ok("add_primitive", type="sphere", name="Room", radius=radius, segments=96, rings=48)
    room = bpy.data.objects["Room"]
    mesh = bmesh.new()
    mesh.from_mesh(room.data)
    full = sum(face.calc_area() for face in mesh.faces)
    hole = [face for face in mesh.faces if face.calc_center_median().z > radius * math.cos(cap)]
    removed = sum(face.calc_area() for face in hole)
    opening = sum(face.calc_area() * abs(face.normal.z) for face in hole)
    bmesh.ops.delete(mesh, geom=hole, context="FACES")
    mesh.to_mesh(room.data)
    mesh.free()
    room.data.materials.append(lambert("Wall", ALBEDO))
    return full, removed, opening


def test_a_dim_interior_lit_only_through_a_hole_meters_its_wall_luminance(bridge):
    strength = 20.0
    full, removed, opening = sphere_with_hole(bridge, 3.0, math.radians(14.0))
    sky(0.0)
    sun(bridge, strength, (0.0, 0.0, 0.0))
    camera(bridge, (0.0, 0.0, 0.0), (90.0, 0.0, -90.0))
    reflected = ALBEDO * strength * opening / (1.0 - ALBEDO * (1.0 - removed / full))
    wall = ALBEDO * reflected / full / math.pi
    check(bridge, "interior", {mode: wall for mode in ("spot", "centre_weighted", "matrix")})


def test_a_sunlit_ground_at_midday_meters_its_luminance(bridge):
    strength, radiance, elevation = 4.0, 0.3, 60.0
    bridge.ok("add_primitive", type="plane", name="Ground", size=2000.0)
    bpy.data.objects["Ground"].data.materials.append(lambert("Ground", ALBEDO))
    sky(radiance)
    sun(bridge, strength, (90.0 - elevation, 0.0, 0.0))
    camera(bridge, (0.0, 0.0, 2.0), (30.0, 0.0, 0.0))
    ground = ALBEDO * (strength * math.sin(math.radians(elevation)) + math.pi * radiance) / math.pi
    check(bridge, "midday", {mode: ground for mode in ("spot", "centre_weighted", "matrix")})


def test_a_card_against_a_bright_sky_meters_the_backlit_frame(bridge):
    radiance, albedo = 1.0, 0.1
    bridge.ok("add_primitive", type="plane", name="Card", size=3.0, location=[0.0, 6.0, 0.0], rotation=[90.0, 0.0, 0.0])
    bpy.data.objects["Card"].data.materials.append(lambert("Card", albedo))
    sky(radiance)
    sun(bridge, 4.0, (-80.0, 0.0, 0.0))
    camera(bridge, (0.0, 0.0, 0.0), (90.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    cam = bpy.data.objects["Cam"]
    rays, eye = pixel_rays(cam, METER_WIDTH, METER_HEIGHT)
    reach = (6.0 - eye[1]) / np.maximum(rays[..., 1], 1e-9)
    spot = eye + rays * reach[..., None]
    on_card = (rays[..., 1] > 0.0) & (np.abs(spot[..., 0]) <= 1.5) & (np.abs(spot[..., 2]) <= 1.5)
    image = np.where(on_card, albedo * radiance, radiance)
    check(bridge, "backlit", {mode: analytic_key(image, mode) for mode in ("spot", "centre_weighted", "matrix")})


def test_the_metered_shutter_gives_back_the_metered_ev100(bridge):
    for ev, aperture, iso in ((15.0, 16.0, 100.0), (3.5, 2.0, 1600.0), (11.25, 5.6, 400.0)):
        shutter = camera_exposure.shutter_for(ev, aperture, iso)
        assert abs(camera_exposure.ev100(aperture, shutter, iso) - ev) < 1e-9, (ev, shutter)
        assert abs(camera_exposure.exposure_from_ev(ev) - (camera_exposure.REFERENCE_EV - ev)) < 1e-12


def test_frame_coverage_masks_dark_backgrounds_and_foreground_mode(bridge):
    assert "foreground" in camera_exposure.METERING_MODES
    fg_weights = camera_exposure.metering_weights(16, 24, "foreground")
    cw_weights = camera_exposure.metering_weights(16, 24, "centre_weighted")
    spot_weights = camera_exposure.metering_weights(16, 24, "spot")
    assert np.allclose(fg_weights, cw_weights)
    assert not np.allclose(fg_weights, spot_weights)

    rgba = np.zeros((4, 4, 4), dtype=np.float64)
    rgba[..., 3] = 1.0
    rgba[:2, :, :3] = 0.5
    rgba[0, 0, :3] = 0.0
    rgba[2, :2, :3] = 0.005
    rgba[2, 2:, :3] = 0.006
    rgba[3, :, :3] = 0.0
    depth = np.full((4, 4), camera_meter.FAR_DEPTH, dtype=np.float64)
    depth[:2, :] = 5.0

    for mode in ("centre_weighted", "matrix"):
        mask = camera_meter.frame_coverage(rgba, depth, False, mode)
        assert np.all(mask[:2, :] == 1.0), (mode, mask)
        assert np.all(mask[2, :2] == 0.0), (mode, mask)
        assert np.all(mask[2, 2:] == 1.0), (mode, mask)
        assert np.all(mask[3, :] == 0.0), (mode, mask)

    bright = np.ones((4, 4, 4), dtype=np.float64)
    bright[:2, :, :3] = 0.1
    assert np.all(camera_meter.frame_coverage(bright, depth, False, "centre_weighted") == 1.0)
    fg_mask = camera_meter.frame_coverage(bright, depth, False, "foreground")
    assert np.all(fg_mask[:2, :] == 1.0) and np.all(fg_mask[2:, :] == 0.0)

    all_bg = np.full((4, 4), camera_meter.FAR_DEPTH, dtype=np.float64)
    for mode in ("centre_weighted", "foreground"):
        fallback = camera_meter.frame_coverage(bright, all_bg, False, mode)
        assert np.all(fallback == 1.0)
        found, _, _, _ = camera_meter.key(bright[..., :3], mode, fallback)
        assert math.isfinite(found) and found > 0.0

    black = np.zeros((4, 4, 4), dtype=np.float64)
    black[..., 3] = 1.0
    assert np.all(camera_meter.frame_coverage(black, depth, False, "centre_weighted") == 1.0)

    dim = np.zeros((4, 4, 4), dtype=np.float64)
    dim[..., 3] = 1.0
    dim[:2, :, :3] = 1e-5
    dim[2, :, :3] = 5e-7
    dim[3, :, :3] = 2e-6
    dim_mask = camera_meter.frame_coverage(dim, depth, False, "centre_weighted")
    assert np.all(dim_mask[:2, :] == 1.0)
    assert np.all(dim_mask[2, :] == 0.0)
    assert np.all(dim_mask[3, :] == 1.0)

    alpha = bright.copy()
    alpha[:2, :2, 3] = 0.5
    alpha[:2, 2:, 3] = 1.5
    alpha[2:, :, 3] = 0.25
    t_cw = camera_meter.frame_coverage(alpha, depth, True, "centre_weighted")
    assert np.allclose(t_cw[:2, :2], 0.5) and np.allclose(t_cw[:2, 2:], 1.0) and np.allclose(t_cw[2:, :], 0.25)
    t_fg = camera_meter.frame_coverage(alpha, depth, True, "foreground")
    assert np.allclose(t_fg[:2, :2], 0.5) and np.allclose(t_fg[:2, 2:], 1.0) and np.all(t_fg[2:, :] == 0.0)
    t_none = camera_meter.frame_coverage(alpha, None, True, "centre_weighted")
    assert np.allclose(t_none[:2, :2], 0.5) and np.allclose(t_none[:2, 2:], 1.0) and np.allclose(t_none[2:, :], 0.25)
    assert np.all(camera_meter.frame_coverage(alpha, None, False, "centre_weighted") == 1.0)


def test_a_lit_card_against_a_black_world_meters_the_subject(bridge):
    strength = 4.0
    bridge.ok("add_primitive", type="plane", name="Card", size=3.0, location=[0.0, 6.0, 0.0], rotation=[90.0, 0.0, 0.0])
    bpy.data.objects["Card"].data.materials.append(lambert("Card", ALBEDO))
    sky(0.0)
    sun(bridge, strength, (90.0, 0.0, 0.0))
    camera(bridge, (0.0, 0.0, 0.0), (90.0, 0.0, 0.0))
    target = ALBEDO * strength / math.pi
    for mode in ("centre_weighted", "matrix"):
        exposure = metered_candela(bridge, mode)
        delta = stops(exposure["key_luminance"], target * scene_unit())
        print(f"meter black_world {mode}: {delta:+.3f} stops (samples {exposure['meter']['samples']})")
        assert abs(delta) <= THIRD_STOP, (mode, delta, exposure)
        assert exposure["meter"]["converged"], (mode, exposure)
        assert exposure["meter"]["samples"] < 2 * camera_meter.MOST_SAMPLES, (mode, exposure)


def test_foreground_mode_meters_a_dark_card_against_a_bright_sky(bridge):
    radiance, albedo = 1.0, 0.1
    bridge.ok("add_primitive", type="plane", name="Card", size=3.0, location=[0.0, 6.0, 0.0], rotation=[90.0, 0.0, 0.0])
    bpy.data.objects["Card"].data.materials.append(lambert("Card", albedo))
    sky(radiance)
    sun(bridge, 4.0, (-80.0, 0.0, 0.0))
    camera(bridge, (0.0, 0.0, 0.0), (90.0, 0.0, 0.0))
    target = albedo * radiance
    exposure = metered_candela(bridge, "foreground")
    delta = stops(exposure["key_luminance"], target * scene_unit())
    print(f"meter foreground backlit: {delta:+.3f} stops (samples {exposure['meter']['samples']})")
    assert abs(delta) <= THIRD_STOP, (delta, exposure)


run(globals())
