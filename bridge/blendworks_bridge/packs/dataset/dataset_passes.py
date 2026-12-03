import json
import os

import numpy as np

from ..render import exr_read
from ..render.render_outputs import SettingsScope, hash_bits, render_layers

LABEL_PASSES = ("depth", "normal", "object_id")
LABEL_FILE = "labels.exr"
NARROWEST_FILTER = 0.01
FAR = 1e9
CRYPTO_LAYER = "CryptoObject"
RANKS = 2
ALPHA_THRESHOLD = 0.5


def exact_settings(scope, scene, view_layer, camera):
    cycles = scene.cycles
    scope.keep(cycles, "samples", "use_adaptive_sampling", "use_denoising", "time_limit", "filter_width", "seed", "use_animated_seed", "sample_offset")
    scope.keep(scene.render, "use_motion_blur")
    scope.keep(view_layer, "pass_cryptomatte_depth", "pass_alpha_threshold")
    cycles.samples = 1
    cycles.use_adaptive_sampling = False
    cycles.use_denoising = False
    cycles.time_limit = 0.0
    cycles.filter_width = NARROWEST_FILTER
    cycles.seed = 0
    cycles.use_animated_seed = False
    cycles.sample_offset = 0
    scene.render.use_motion_blur = False
    view_layer.pass_cryptomatte_depth = RANKS
    view_layer.pass_alpha_threshold = ALPHA_THRESHOLD
    if camera.data.dof is not None:
        scope.keep(camera.data.dof, "use_dof")
        camera.data.dof.use_dof = False


def manifest(metadata, layer):
    wanted = f"{layer}.{CRYPTO_LAYER}"
    for key, value in metadata.items():
        if key.startswith("cryptomatte/") and key.endswith("/name") and value == wanted:
            return json.loads(metadata.get(key[: -len("name")] + "manifest", "{}"))
    return {}


def named_ids(layers, layer, table, rank_channel):
    ids = layers.channel(f"{layer}.{CRYPTO_LAYER}00.{rank_channel}").view(np.uint32)
    out = np.zeros(ids.shape, dtype=np.int32)
    for bits, index in table.items():
        out[ids == bits] = index
    return out


def wanted(layer):
    prefixes = tuple(f"{layer}.{name}" for name in ("Depth.", "Normal.", f"{CRYPTO_LAYER}00."))
    return lambda name: name.startswith(prefixes)


class LabelPixels:
    def __init__(self, depth, normal, objects, second, object_names):
        self.depth = depth
        self.normal = normal
        self.objects = objects
        self.second = second
        self.object_names = object_names

    @property
    def shape(self):
        return self.depth.shape


def read_labels(path, layer):
    layers = exr_read.read_exr(path, wanted(layer))
    depth = layers.channel(f"{layer}.Depth.Z").astype(np.float64)
    normal = layers.stack(f"{layer}.Normal", "XYZ").astype(np.float32)
    hashes = manifest(layers.metadata, layer)
    names = sorted(hashes)
    table = {np.uint32(hash_bits(hashes[name])): index + 1 for index, name in enumerate(names)}
    objects = named_ids(layers, layer, table, "r")
    second = named_ids(layers, layer, table, "b")
    hit = (objects > 0) & (depth < FAR)
    return LabelPixels(np.where(hit, depth, np.inf), normal, np.where(hit, objects, 0), np.where(hit, second, 0), [None] + names)


def render_labels(scene, view_layer, camera, folder):
    scope = SettingsScope()
    try:
        exact_settings(scope, scene, view_layer, camera)
        path = render_layers(scene, view_layer, folder, LABEL_PASSES, LABEL_FILE)
    finally:
        scope.restore()
    labels = read_labels(path, view_layer.name)
    os.remove(path)
    return labels
