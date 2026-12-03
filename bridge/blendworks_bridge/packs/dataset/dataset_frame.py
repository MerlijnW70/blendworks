import os
import shutil
import tempfile

import bpy
import numpy as np

from ...core.registry import COMMANDS
from ...core.schema import validate
from ..render import camera_reach, render_details
from ..render.render_outputs import SettingsScope
from .dataset_cameras import View
from .dataset_files import folder, write_png
from .dataset_labels import FrameLabels, SurfaceSamples, members_of
from .dataset_light import LightVariation
from .dataset_passes import render_labels
from .dataset_resolve import resolve
from .dataset_scene import gather
from .dataset_shapes import displaced

BEAUTY_KEYS = ("samples", "time_limit", "seed", "device", "gpu_wait", "light_paths")


def render_beauty(ctx, args, camera, path):
    entry = COMMANDS["render_final"]
    options = {key: args[key] for key in BEAUTY_KEYS if key in args}
    options.update(path=path, camera=camera.name, width=args["width"], height=args["height"], preview=False, checks="off")
    return entry.run(ctx, validate(entry.schema, options))


def label_settings(scope, scene, camera, width, height):
    render = scene.render
    scope.keep(scene, "camera")
    scope.keep(render, "engine", "resolution_x", "resolution_y", "resolution_percentage", "pixel_aspect_x", "pixel_aspect_y", "use_border", "film_transparent")
    render.engine = "CYCLES"
    render.resolution_x, render.resolution_y, render.resolution_percentage = width, height, 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1.0
    render.use_border = False
    render.film_transparent = False
    scene.camera = camera


def label_pass(ctx, camera, width, height, names):
    scene, view_layer = ctx.scene, ctx.view_layer
    scope = SettingsScope()
    work = tempfile.mkdtemp(prefix="blendworks-dataset-")
    try:
        label_settings(scope, scene, camera, width, height)
        view_layer.update()
        catalog = gather(scene, bpy.context.evaluated_depsgraph_get(), names)
        with render_details.entered(scene, view_layer, camera, True), camera_reach.ClipCovers(scene, view_layer, camera):
            catalog.mark_displaced({material.name for material in bpy.data.materials if displaced(material)})
            labels = render_labels(scene, view_layer, camera, work)
            view = View(camera, width, height)
            resolved = resolve(labels, catalog, view)
    finally:
        scope.restore()
        shutil.rmtree(work, ignore_errors=True)
    return catalog, labels, view, resolved


class Outputs:
    def __init__(self, root):
        self.root = root
        self.images = folder(root, "images")
        self.depth = folder(root, "depth")
        self.normals = folder(root, "normals")
        self.masks = folder(root, "masks")

    def paths(self, stem):
        return {"image": os.path.join(self.images, f"{stem}.png"), "depth": os.path.join(self.depth, f"{stem}.npy"),
                "normal": os.path.join(self.normals, f"{stem}.npy"), "instances": os.path.join(self.masks, f"{stem}_instances.png"),
                "classes": os.path.join(self.masks, f"{stem}_classes.png"), "parts": os.path.join(self.masks, f"{stem}_parts.png")}


def render_frame(ctx, args, camera, registry, outputs, stem, light_seed):
    paths = outputs.paths(stem)
    with LightVariation(ctx.scene, args.get("lighting"), args["seed"], light_seed) as light:
        beauty = render_beauty(ctx, args, camera, paths["image"])
        catalog, labels, view, resolved = label_pass(ctx, camera, args["width"], args["height"], args.get("objects"))
    frame = FrameLabels(registry, catalog, resolved, view)
    depth = np.where(np.isfinite(labels.depth), labels.depth, np.inf).astype(np.float32)
    np.save(paths["depth"], depth)
    np.save(paths["normal"], labels.normal)
    write_png(paths["instances"], frame.object_mask)
    write_png(paths["classes"], frame.class_mask)
    write_png(paths["parts"], frame.part_mask)
    samples = SurfaceSamples()
    record = {"stem": stem, "files": {key: ctx.workspace.relative(path) for key, path in paths.items()}, "camera": view.report(), "lighting": light.report,
              "objects": frame.objects(samples, members_of(catalog)), "parts": frame.parts(samples),
              "unlabelled": {"pixels": int(sum(resolved.unknown.values())), "objects": sorted(resolved.unknown)},
              "far_pixels": resolved.loose, "far_examples": resolved.far_examples, "worst_surface_distance": round(resolved.worst, 6),
              "worst_surface_part": int(frame.part_mask[resolved.worst_at]) if resolved.worst_at is not None else None,
              "beauty": {"files": beauty.get("files"), "deterministic": beauty.get("deterministic"), "nondeterministic_because": beauty.get("nondeterministic_because"), "samples": beauty.get("samples"), "device": beauty.get("device_label"), "time_budget": beauty.get("time_budget")}}
    return record
