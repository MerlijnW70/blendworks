"""Haze maths: extinction, layered density, optical depth and transmittance."""

import json
import math

import bpy
import numpy as np

from ...core import world as world_state
from .atmosphere_haze_helpers import (
    ADD_NODE as ADD_NODE,
    KOSCHMIEDER as KOSCHMIEDER,
    MATERIAL_NAME as MATERIAL_NAME,
    VOLUME_NODE as VOLUME_NODE,
    add_world_volume as add_world_volume,
    box_mesh as box_mesh,
    density_socket as density_socket,
    exponential as exponential,
    extinction as extinction,
    layers_of as layers_of,
    math_node as math_node,
    remove_world_volume as remove_world_volume,
    scatter_node as scatter_node,
    volume_material as volume_material,
)

SCENE_PROPERTY = "blendworks_atmosphere"
DOMAIN_NAME = "Atmosphere"
DOMAIN_FLAG = "blendworks_atmosphere_domain"
SKY_ROWS = 32
FLAT_RISE = 1e-6


def layer_density(sigma, base, scale, top, z):
    if scale is None:
        return sigma
    if top is None:
        return sigma * math.exp(-(z - base) / scale)
    return sigma * min(1.0, math.exp(-(z - top) / scale))


def density_at(settings, z):
    return sum(layer_density(*layer, z) for layer in layers_of(settings))


def capped_integral(z, top, scale):
    """Antiderivative of min(1, exp(-(z - top) / scale)) in z, continuous at the top."""
    above = -scale * np.exp(-np.maximum(z - top, 0.0) / scale)
    return np.where(z <= top, z - top - scale, above)


def optical_depth(settings, start_z, end_z, distance):
    start_z = np.asarray(start_z, dtype=np.float64)
    end_z = np.asarray(end_z, dtype=np.float64)
    distance = np.asarray(distance, dtype=np.float64)
    total = np.zeros(np.broadcast(start_z, end_z, distance).shape)
    rise = end_z - start_z
    flat = np.abs(rise) < FLAT_RISE
    safe_rise = np.where(flat, 1.0, rise)
    for sigma, base, scale, top in layers_of(settings):
        if scale is None:
            total = total + sigma * distance
            continue
        if top is not None:
            level = np.minimum(1.0, np.exp(-(start_z - top) / scale))
            sloped = sigma * distance * (capped_integral(end_z, top, scale) - capped_integral(start_z, top, scale)) / safe_rise
            total = total + np.where(flat, sigma * distance * level, sloped)
            continue
        start = np.exp(-(start_z - base) / scale)
        end = np.exp(-(end_z - base) / scale)
        sloped = sigma * distance * scale * (start - end) / safe_rise
        total = total + np.where(flat, sigma * distance * start, sloped)
    return total


def transmittance(settings, start_z, end_z, distance):
    tint = np.asarray(settings["tint"], dtype=np.float64)
    depth = optical_depth(settings, start_z, end_z, distance)
    return np.exp(-depth[..., None] * tint)


def box_span(origin, directions, low, high):
    """Distances along each ray where it enters and leaves the box; a ray that misses gets entry = exit = 0."""
    low = np.asarray(low, dtype=np.float64)
    high = np.asarray(high, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        inverse = 1.0 / directions
        first = (low - origin) * inverse
        second = (high - origin) * inverse
    parallel = directions == 0.0
    inside_slab = (origin >= low) & (origin <= high)
    near = np.where(parallel, np.where(inside_slab, -np.inf, np.inf), np.minimum(first, second))
    far = np.where(parallel, np.where(inside_slab, np.inf, -np.inf), np.maximum(first, second))
    enter = np.maximum(np.max(near, axis=-1), 0.0)
    leave = np.min(far, axis=-1)
    hit = leave > enter
    return np.where(hit, enter, 0.0), np.where(hit, leave, 0.0)


def pixel_rays(scene, camera, width, height):
    frame = camera.data.view_frame(scene=scene)
    xs = [corner.x for corner in frame]
    ys = [corner.y for corner in frame]
    plane = frame[0].z
    left, right, bottom, top = min(xs), max(xs), min(ys), max(ys)
    columns = left + (np.arange(width) + 0.5) / width * (right - left)
    rows = top - (np.arange(height) + 0.5) / height * (top - bottom)
    grid_x, grid_y = np.meshgrid(columns, rows)
    local = np.stack([grid_x, grid_y, np.full_like(grid_x, plane)], axis=-1) / -plane
    rotation = np.array(camera.matrix_world.to_3x3().normalized())
    return local @ rotation.T


def depth_haze(scene, camera, rgb, depth, settings):
    height, width = depth.shape
    origin = np.array(camera.matrix_world.translation)
    rays = pixel_rays(scene, camera, width, height)
    lengths = np.linalg.norm(rays, axis=-1)
    directions = rays / lengths[..., None]
    distance = depth * lengths
    from . import mist_depth
    from . import sky_world
    airlight = sky_world.directional_airlight(scene.world, settings, directions)
    rgb = mist_depth.apply(rgb, origin, directions, distance, airlight, scene, box_span)
    start = np.zeros_like(distance)
    if settings["domain"] == "box":
        low, high = settings["bounds"]
        enter, leave = box_span(origin, directions, low, high)
        start = np.minimum(enter, distance)
        distance = np.minimum(distance, leave)
    start_z = origin[2] + directions[..., 2] * start
    end_z = origin[2] + directions[..., 2] * distance
    through = transmittance(settings, start_z, end_z, distance - start).astype(np.float32)
    return rgb * through + airlight * (1.0 - through)


def world_background(world):
    if world is None or world.node_tree is None:
        return None
    output = next((node for node in world.node_tree.nodes if node.type == "OUTPUT_WORLD" and node.is_active_output), None)
    if output is None or not output.inputs["Surface"].is_linked:
        return None
    node = output.inputs["Surface"].links[0].from_node
    return node if node.type == "BACKGROUND" else None


def sky_radiance(image):
    """Cosine-weighted mean radiance of the upper hemisphere, read from evenly spaced rows only (no copy of the image)."""
    width, height = image.size
    half = height // 2
    count = min(half, SKY_ROWS * 4)
    if count == 0:
        return np.array(image.pixels[:3] if len(image.pixels) >= 3 else (0.0, 0.0, 0.0), dtype=np.float64)
    channels = image.channels
    total = np.zeros(3)
    weights = 0.0
    for step in range(count):
        fraction = (step + 0.5) / count
        row = min(height - 1, half + int(fraction * half))
        values = np.asarray(image.pixels[row * width * channels : (row + 1) * width * channels], dtype=np.float64)
        total += math.cos(fraction * math.pi / 2.0) * values.reshape(width, channels)[:, :3].mean(axis=0)
        weights += math.cos(fraction * math.pi / 2.0)
    return total / weights


def sky_airlight(world):
    """Mean radiance of the procedural sky, greyed by its cloud cover, as the sky and clouds commands store it."""
    state = world_state.read(world)
    colour = np.asarray(state.sky["sky_mean"], dtype=np.float64)
    if state.clouds is not None:
        from . import sky_world
        colour = sky_world.clouded(colour, float(state.clouds.get("cover", 0.0)))
    return [round(float(value), 6) for value in colour]


def estimated_airlight(world):
    if world_state.read(world).sky is not None:
        return sky_airlight(world)
    background = world_background(world)
    if background is None:
        colour = list(world.color) if world is not None else [0.05, 0.05, 0.05]
        return [round(float(value), 6) for value in colour[:3]]
    strength = float(background.inputs["Strength"].default_value)
    colour_input = background.inputs["Color"]
    source = colour_input.links[0].from_node if colour_input.is_linked else None
    if source is not None and source.type == "TEX_ENVIRONMENT" and source.image is not None and source.image.size[0] > 0:
        colour = sky_radiance(source.image)
    else:
        colour = np.array(colour_input.default_value[:3])
    return [round(float(value) * strength, 6) for value in colour]


def stored(scene):
    text = scene.get(SCENE_PROPERTY)
    if not isinstance(text, str):
        return None
    settings = json.loads(text)
    present = domain_object(settings) is not None if settings["domain"] == "box" else world_volume_node(scene) is not None
    return settings if present else None


def store(scene, settings):
    scene[SCENE_PROPERTY] = json.dumps(settings, sort_keys=True)


def forget(scene):
    if SCENE_PROPERTY in scene:
        del scene[SCENE_PROPERTY]


def is_domain(obj):
    return bool(obj.get(DOMAIN_FLAG, False))


def domain_object(settings):
    name = settings.get("object")
    return bpy.data.objects.get(name) if name else None


def world_volume_node(scene):
    world = scene.world
    if world is None or world.node_tree is None:
        return None
    return world.node_tree.nodes.get(VOLUME_NODE)


class VolumeHidden:
    def __init__(self, scene, settings):
        self.scene = scene
        self.settings = settings
        self.saved = []

    def __enter__(self):
        if self.settings is None:
            return self
        target = domain_object(self.settings)
        if target is not None:
            self.saved.append((target, "hide_render", target.hide_render))
            target.hide_render = True
        node = world_volume_node(self.scene)
        if node is not None:
            self.saved.append((node, "mute", node.mute))
            node.mute = True
        from . import mist_depth
        for mist in mist_depth.mist_objects(self.scene):
            self.saved.append((mist, "hide_render", mist.hide_render))
            mist.hide_render = True
        return self

    def __exit__(self, kind, error, trace):
        for owner, name, value in reversed(self.saved):
            setattr(owner, name, value)
        return False
