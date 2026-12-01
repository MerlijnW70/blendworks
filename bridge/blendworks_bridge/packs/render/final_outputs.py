"""The files of a final render: the output paths it may write, the beauty, passes and the result it reports."""

import os
import shutil

import bpy

from . import exr_read, render_outputs
from ...core.errors import bad_args

OUTPUTS = {".png": "PNG", ".exr": "OPEN_EXR"}


def output_paths(workspace, args, passes):
    """Every file the render may write, each resolved through the workspace check so no symlink leads out of it."""
    main = workspace.output(args["path"], tuple(OUTPUTS))
    stem = os.path.splitext(main)[0]
    outputs = {"main": main}

    def add(name, path, extensions):
        outputs[name] = workspace.output(path, extensions)

    if main.lower().endswith(".png") and args["exr"]:
        add("exr", stem + ".exr", (".exr",))
    if passes:
        add("passes", stem + ".passes.exr", (".exr",))
        for name in passes:
            add(name, f"{stem}.{render_outputs.PASS_FILES[name]}.png", (".png",))
    if len(set(os.path.normcase(path) for path in outputs.values())) != len(outputs):
        raise bad_args("two outputs would write the same file; choose another path")
    return outputs


def write_outputs(ctx, scene, camera, args, outputs, passes, haze, rendered_paths, folder, counted, lens=None):
    layer = ctx.view_layer.name
    layers_path, passes_path = rendered_paths
    path = outputs["main"]
    metadata = exr_read.read_metadata(layers_path)
    depth_haze = haze is not None and haze["method"] == "depth"
    shaped = lens is not None and lens.active
    from_file = depth_haze or passes_path != layers_path or shaped
    sampled = exr_read.read_exr(layers_path, render_outputs.beauty_channels(layer, depth_haze))
    counts = render_outputs.sample_statistics(sampled, layer, args["samples"])
    if from_file:
        pixels = render_outputs.beauty_pixels(scene, camera, sampled, layer, haze if depth_haze else None)
        beauty = render_outputs.float_image("blendworks_final", lens.apply(pixels) if shaped else pixels)
    else:
        beauty = bpy.data.images["Render Result"]
    del sampled
    files = {}
    try:
        alpha = args["transparent"]
        if path.lower().endswith(".png"):
            render_outputs.save_beauty(scene, beauty, path, "PNG", args["depth"], alpha)
            files["png"] = ctx.workspace.relative(path)
            preview_source = path
        else:
            preview_source = os.path.join(folder, "preview.png")
            render_outputs.save_beauty(scene, beauty, preview_source, "PNG", 8, alpha)
        if "exr" in outputs or path.lower().endswith(".exr"):
            exr_path = outputs.get("exr", path)
            render_outputs.save_beauty(scene, beauty, exr_path, "OPEN_EXR", 16, True)
            files["exr"] = ctx.workspace.relative(exr_path)
        preview = render_outputs.preview_image(preview_source, folder) if args["preview"] else None
    finally:
        if from_file:
            bpy.data.images.remove(beauty)
    written = {}
    if passes:
        surfaces = exr_read.read_exr(passes_path, render_outputs.pass_channels(layer, passes))
        written = render_outputs.write_passes(surfaces, layer, passes, outputs, ctx.workspace)
        del surfaces
        shutil.move(passes_path, outputs["passes"])
        files["passes"] = ctx.workspace.relative(outputs["passes"])
    rendered = render_outputs.rendered_samples(counted, metadata, layer)
    seconds = render_outputs.seconds_of(metadata.get(f"cycles.{layer}.render_time"))
    adaptive = args.get("noise_threshold", 1.0) > 0
    budget = render_outputs.budget_report(args["time_limit"], args["samples"], rendered, seconds, adaptive)
    result = {
        "files": files,
        "passes": written,
        "width": args["width"],
        "height": args["height"],
        "engine": "cycles",
        "samples": {"cap": args["samples"], "rendered": rendered, "per_pixel": counts, "adaptive": adaptive},
        "denoise": {"denoiser": "openimagedenoise", "guides": ["albedo", "normal"]} if args["denoise"] else None,
        "time_budget": budget,
        "seed": args["seed"],
        "frame": scene.frame_current,
        "motion_blur": args.get("motion_blur"),
    }
    if preview is not None:
        result["preview"] = preview
    return result


def determinism(choice, budget):
    reasons = []
    if budget["stopped"]:
        reasons.append("the time budget stopped it: how many samples fit depends on the machine and its load")
    if choice.device == "gpu":
        reasons.append("the GPU: results may differ in the last bits between runs and drivers")
    return not reasons, reasons
