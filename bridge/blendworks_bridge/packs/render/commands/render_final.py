"""The render_final command: a final-quality render with passes written into the workspace."""

import os
import shutil
import tempfile

from .. import camera_device, camera_exposure, camera_meter, camera_reach, camera_truth, exr_read, final_outputs, light_paths, render_details, render_gate, render_outputs, render_view, scene_probes
from ....core import device
from .. import spectral, view_materials
from ....core.errors import bad_args
from ....core.limits import (FINAL_RESOLUTION, FINAL_SAMPLES, FRACTION, LEAST_BIT_DEPTH, MAX_BIT_DEPTH, MAX_FRAME, MAX_SEED,
                      PATH_LENGTH, RENDER_SECONDS, SHORTEST_RENDER_SECONDS, SHORTEST_SHUTTER_FRAMES, SHUTTER_FRAMES,
                      SMALLEST_RENDER_SIZE, THINNEST_WIRE, WIRE_WIDTH)
from ....core.registry import command
from ..rig import stamp_fields
from ....core.schema import array, boolean, integer, number, obj, ref, string
from ....core.util import get_object
from .camera_setup import camera_report

MAX_FINAL_RESOLUTION = FINAL_RESOLUTION
MAX_FINAL_SAMPLES = FINAL_SAMPLES
DEFAULT_FINAL_SAMPLES = 1024
DEFAULT_NOISE_THRESHOLD = 0.01
CALL_TIMEOUT = 900
CALL_MAX_TIMEOUT = 1800
OVERHEAD_SECONDS = 300
MAX_FINAL_SECONDS = RENDER_SECONDS
DEFAULT_FINAL_SECONDS = 300.0
MIN_FINAL_SECONDS = SHORTEST_RENDER_SECONDS
MOTION_POSITIONS = {"start": "START", "center": "CENTER", "end": "END"}
METER_WIDTH = 160
METER_SAMPLES = 16
METER_SECONDS = 60.0
VIEW_FIELDS = ("view_transform", "look", "exposure", "gamma", "use_white_balance", "white_balance_temperature", "white_balance_tint")
MOTION = obj(
    {
        "shutter": number("Shutter in frames: how long the shutter is open (0.5 is a 180 degree shutter).", SHORTEST_SHUTTER_FRAMES, SHUTTER_FRAMES, 0.5),
        "position": string("Where the open shutter sits around the frame.", list(MOTION_POSITIONS), "center"),
    }
)
MOTION["description"] = "Motion blur for animated scenes: objects, cameras and deforming meshes smear over the shutter."


@command(
    "render_final",
    "Final-quality render from a camera into the workspace: up to 4096 px, adaptive sampling, denoising, time budget, passes.",
    {
        "path": string("Output file inside the workspace: .png (with exposure and look) or .exr (scene-linear).", max_length=PATH_LENGTH),
        "camera": ref(string("Camera object to render from. Default: the scene's active camera."), "object"),
        "width": integer("Image width in pixels.", SMALLEST_RENDER_SIZE, MAX_FINAL_RESOLUTION, 1920),
        "height": integer("Image height in pixels.", SMALLEST_RENDER_SIZE, MAX_FINAL_RESOLUTION, 1080),
        "samples": integer("Most samples per pixel.", 1, MAX_FINAL_SAMPLES, DEFAULT_FINAL_SAMPLES),
        "noise_threshold": number("Adaptive sampling stops a pixel below this noise; 0 turns adaptive sampling off. Default: the scene kind's measured threshold (0.01 with light_paths scene).", 0.0, FRACTION),
        "min_samples": integer("Samples before adaptive sampling may stop a pixel; 0 is automatic. Default: the scene kind's minimum (automatic with light_paths scene).", 0, MAX_FINAL_SAMPLES),
        "denoise": boolean("Denoise with OpenImageDenoise, guided by albedo and normal passes.", True),
        "time_limit": number(
            f"Time budget in seconds for sampling; the render stops cleanly when it runs out. The call needs {OVERHEAD_SECONDS} s more "
            f"for scene sync, denoising, the extra pass render ({render_outputs.SURFACE_SECONDS:g} s at most) and writing, so its "
            f"timeout_seconds (default {CALL_TIMEOUT}, at most {CALL_MAX_TIMEOUT}) must stay at least time_limit + {OVERHEAD_SECONDS}.",
            MIN_FINAL_SECONDS,
            MAX_FINAL_SECONDS,
            DEFAULT_FINAL_SECONDS,
        ),
        "seed": integer("Noise seed; the same seed gives the same image on the same CPU.", 0, MAX_SEED, 0),
        "device": string("auto: GPU when usable, else CPU; gpu: fail without one; cpu. Default: BLENDWORKS_DEVICE or auto.", list(device.MODES)),
        "gpu_wait": device.GPU_WAIT,
        "frame": integer("Frame to render. Default: the current frame.", -MAX_FRAME, MAX_FRAME),
        "motion_blur": MOTION,
        "passes": array(
            {"type": "string", "enum": list(render_outputs.PASS_NAMES)},
            "Extra passes: a multilayer <name>.passes.exr with every pass, plus a PNG view of each.",
            1,
            len(render_outputs.PASS_NAMES),
        ),
        "exr": boolean("Also write a scene-linear .exr next to a .png.", False),
        "depth": integer("Bits per channel of the .png: 8 or 16.", LEAST_BIT_DEPTH, MAX_BIT_DEPTH, 8),
        "transparent": boolean("Transparent background (alpha) instead of the world.", False),
        "preview": boolean("Return a small JPEG of the result to look at.", True),
        "shading": string(
            "shaded: the scene's materials; clay: one matte grey material on every surface, lit by the scene's own light and sky; "
            "wireframe: clay with the mesh's real edges drawn as lines of constant pixel width; normals: world-space normals as colours. "
            "Only surface materials change, keeping their transparency: the camera, lights, world, sky, clouds, haze, depth of field, "
            "motion blur, passes and outputs stay. Wireframe and normals are not denoised.",
            list(render_view.VIEWS),
            "shaded",
        ),
        "wire_width": number("shading wireframe: line width in pixels, the same at every distance.", THINNEST_WIRE, WIRE_WIDTH, view_materials.DEFAULT_WIRE_WIDTH),
        "light_paths": string(
            "Bounce budget: auto picks it from the scene kind (interior when geometry closes in around the camera, landscape for "
            "open land, else product), each measured against a many-bounce reference; or name the kind; full allows 32 bounces of every kind, "
            "for references; scene keeps the scene's own bounces.",
            list(light_paths.CHOICES),
            light_paths.AUTO,
        ),
        "checks": string(
            "The check before the render: refuse stops on broken geometry, singular transforms, missing UVs or unsafe displacement; "
            "report renders and lists every finding; off skips it. Both report the triangle and memory budget with the 10 largest contributors.",
            list(render_gate.MODES),
            render_gate.REFUSE,
        ),
        "wire_triangles": boolean("shading wireframe: also draw the diagonals the renderer cuts each quad and n-gon into.", False),
        "dispersion": boolean("Render once per spectral band of the dispersive materials (glass with dispersion bands) and sum the bands, so refraction splits light into colour.", False),
        "compact": boolean("Return a compact response with key render metrics and file paths; full details remain in the .telemetry.json and .camera.json files.", False),
    },
    ["path"],
    mutates=False,
    renders=True,
    writes_files=True,
    destructive_when="an output file already exists",
    slow=True,
    timeout=CALL_TIMEOUT,
    max_timeout=CALL_MAX_TIMEOUT,
    family="photography",
    intents=(
        "final render at full resolution with denoising",
        "hero shot or beauty render into a file",
        "render depth, normal, albedo and object id passes",
        "render with motion blur",
        "clay render of a landscape or model without textures",
        "wireframe render, show the topology of a mesh of any size",
        "normals render, world-space normals as colours",
    ),
    nearest=(("render_preview", "for a quick look while working"), ("camera_setup", "for depth of field and exposure")),
)
def render_final(ctx, args):
    scene = ctx.scene
    camera = chosen_camera(scene, args)
    check_arguments(args)
    checked = render_gate.check(scene, ctx.view_layer, args["checks"])
    render_gate.print_report(checked)
    shading = args["shading"]
    if shading in render_view.UNDENOISED_VIEWS:
        args = dict(args, denoise=False)
    passes = list(dict.fromkeys(args.get("passes", [])))
    outputs = final_outputs.output_paths(ctx.workspace, args, passes)
    haze = scene_probes.atmosphere().stored(scene)
    depth_haze = haze is not None and haze["method"] == "depth"
    surface_passes = haze is not None and not depth_haze and bool(passes)
    choice = device.choose_device(device.requested_mode(args.get("device")))
    scope = render_outputs.SettingsScope()
    folder = tempfile.mkdtemp(prefix="blendworks-final-")
    camera_state = scene.get(camera_exposure.STATE_PROPERTY)
    try:
        configure(scope, scene, ctx.view_layer, camera, args)
        lens = camera_truth.prepare(scope, scene, camera, args["width"], args["height"])
        paths = light_paths.apply(scope, scene, camera, args["light_paths"], "noise_threshold" in args or "min_samples" in args)
        liquids = scene_probes.configure_liquids(scope, scene)
        photograph = camera_settings(scope, scene)
        needed = [] if surface_passes else passes + (["depth"] if depth_haze and "depth" not in passes else [])
        taken = [name for name in outputs.values() if os.path.exists(name)]

        counter = render_outputs.SampleCounter()
        dispersive = spectral.dispersive_materials() if args["dispersion"] and shading == "shaded" else []
        spectral_report = {"bands": 0}

        def layers(wanted):
            if not dispersive:
                return render_outputs.render_layers(scene, ctx.view_layer, folder, wanted, counting=True)
            path, spectral_report["bands"] = spectral.spectral_layers(
                lambda name: render_outputs.render_layers(scene, ctx.view_layer, folder, wanted, name, counting=True), folder, dispersive)
            return path

        def work():
            if photograph["auto"]:
                with scene_probes.atmosphere().hidden(scene, haze if depth_haze else None):
                    photograph["exposure"] = meter_frame(scene, ctx.view_layer, camera, folder, haze if depth_haze else None, args["transparent"])
            with scene_probes.atmosphere().hidden(scene, haze if depth_haze else None), counter:
                main = layers(needed)
            if not surface_passes:
                return main, main
            with scene_probes.atmosphere().hidden(scene, haze), render_outputs.SurfacePasses(scene, args["samples"]):
                return main, render_outputs.render_layers(scene, ctx.view_layer, folder, passes, "surface.exr")

        with render_view.RenderView(scene, ctx.view_layer, shading, camera, args["wire_width"], args["wire_triangles"]) as view:
            with scene_probes.clouds().final_form(scene) as cloud_form, camera_reach.ClipCovers(scene, ctx.view_layer, camera) as clip:
                with render_details.entered(scene, ctx.view_layer, camera, shading == "shaded") as details:
                    (layers_path, passes_path), choice = render_outputs.on_device(scene, choice, args.get("device"), work, args.get("gpu_wait"))
            result = final_outputs.write_outputs(ctx, scene, camera, args, outputs, passes, haze, (layers_path, passes_path), folder, counter.most, lens)
        result["shading"] = shading
        result["spectral_bands"] = spectral_report["bands"]
        result["light_paths"] = paths
        result["samples"]["noise_threshold"] = round(scene.cycles.adaptive_threshold, 4) if scene.cycles.use_adaptive_sampling else 0.0
        result["samples"]["min_samples"] = scene.cycles.adaptive_min_samples
        result.update(clip.report)
        result.update(view.report)
        for detail in details:
            result.update(detail.report)
        result["overwritten"] = [ctx.workspace.relative(name) for name in taken]
        result["device"] = choice.report()
        if result["denoise"] is not None:
            result["denoise"]["on"] = choice.device
        result["device_label"] = choice.label()
        result["view"] = camera_exposure.view_report(scene.view_settings)
        result["exposure"] = photograph["exposure"] or camera_exposure.manual_report(float(scene.view_settings.exposure))
        result["colour"] = photograph["colour"]
        result["white_balance"] = photograph["white_balance"]
    finally:
        frame = scene.frame_current
        scope.restore()
        restore_camera_state(scene, camera_state)
        if scene.frame_current != frame:
            scene.frame_set(scene.frame_current)
        shutil.rmtree(folder, ignore_errors=True)
    result["deterministic"], result["nondeterministic_because"] = final_outputs.determinism(choice, result["time_budget"])
    result["camera"] = camera_report(camera)
    truth_path = os.path.splitext(outputs["main"])[0] + ".camera.json"
    camera_truth.write(truth_path, camera_truth.truth(scene, camera, lens, args["width"], args["height"], result["exposure"]))
    result["camera_truth"] = ctx.workspace.relative(truth_path)
    result["checks"] = checked
    result["atmosphere"] = None if haze is None else {"method": haze["method"], "visibility": haze["visibility"]}
    result["clouds"] = scene_probes.clouds().report(scene)
    result["liquids"] = liquids
    if result["clouds"] is not None and cloud_form.active:
        result["clouds"]["rendered_as"] = cloud_form.report()
    if args["compact"]:
        return compact_result(result)
    return result


def compact_checks(checked):
    if checked is None:
        return None
    if "budget" in checked:
        return {"findings": checked["findings"], "triangles": checked["budget"]["triangles"], "memory_mb": checked["budget"]["memory_mb"]}
    return {"findings": checked["findings"]}


def compact_result(result):
    samples = result["samples"]
    per_pixel = samples.get("per_pixel") or {}
    compact = {
        "files": result["files"],
        "passes": result["passes"],
        "width": result["width"],
        "height": result["height"],
        "samples": {"cap": samples["cap"], "rendered": samples["rendered"], "mean": per_pixel.get("mean", samples["rendered"])},
        "sampling_seconds": result["time_budget"]["sampling_seconds"],
        "device_label": result["device_label"],
        "camera": result["camera"]["name"],
        "camera_truth": result["camera_truth"],
        "checks": compact_checks(result["checks"]),
        "overwritten": result["overwritten"],
        "compact": True,
    }
    if "preview" in result:
        compact["preview"] = result["preview"]
    return compact


def camera_settings(scope, scene):
    """The camera's colour, white balance and exposure mode for this render, restored afterwards."""
    scope.keep(scene.view_settings, *VIEW_FIELDS)
    auto = camera_exposure.exposure_is_auto(scene)
    colour = camera_exposure.apply_camera_colour(scene)
    white = camera_exposure.apply_white_balance(scene, scene_probes.illuminant(scene))
    return {"auto": auto, "exposure": None, "colour": colour, "white_balance": white}


def restore_camera_state(scene, saved):
    if saved is None:
        if camera_exposure.STATE_PROPERTY in scene:
            del scene[camera_exposure.STATE_PROPERTY]
    else:
        scene[camera_exposure.STATE_PROPERTY] = saved


def meter_frame(scene, view_layer, camera, folder, haze, transparent):
    """The camera's reflected meter: a small, quick render of the same frame, its weighted log-average luminance put at
    18 % grey. Persistent data lets the full render reuse the scene this one built."""
    mode, compensation = camera_exposure.auto_metering(scene)
    render = scene.render
    cycles = scene.cycles
    scope = render_outputs.SettingsScope()
    scope.keep(render, "resolution_x", "resolution_y")
    scope.keep(cycles, "samples", "use_adaptive_sampling", "use_denoising", "time_limit", "seed")

    seed = cycles.seed
    depth = None

    def pixels(samples, offset):
        nonlocal depth
        cycles.samples = samples
        cycles.seed = seed + offset
        path = render_outputs.render_layers(scene, view_layer, folder, ["depth"], "meter.exr")
        layers = exr_read.read_exr(path, render_outputs.beauty_channels(view_layer.name, True))
        depth = layers.channel(f"{view_layer.name}.Depth.Z")
        return render_outputs.beauty_pixels(scene, camera, layers, view_layer.name, haze)

    try:
        width, height = render.resolution_x * render.pixel_aspect_x, render.resolution_y * render.pixel_aspect_y
        render.resolution_x = METER_WIDTH
        render.resolution_y = max(1, round(METER_WIDTH * height / width))
        cycles.use_adaptive_sampling = False
        cycles.use_denoising = False
        cycles.time_limit = METER_SECONDS
        key, convergence = camera_meter.reading(
            pixels, mode, lambda rgba: camera_meter.frame_coverage(rgba, depth, transparent, mode), METER_SAMPLES
        )
    finally:
        scope.restore()
    report = camera_exposure.metered(key, mode, compensation, camera_device.read(camera))
    report["meter"] = dict(convergence, width=METER_WIDTH)
    scene.view_settings.exposure = report["exposure"]
    return report


def chosen_camera(scene, args):
    if "camera" in args:
        camera = get_object(args["camera"])
    else:
        camera = scene.camera
        if camera is None:
            raise bad_args("the scene has no active camera; give camera or add one with add_camera")
    if camera.type != "CAMERA":
        raise bad_args(f"{camera.name} is not a camera")
    return camera


def check_arguments(args):
    extension = os.path.splitext(args["path"])[1].lower()
    if extension not in final_outputs.OUTPUTS:
        raise bad_args("path must end in .png or .exr")
    if args["depth"] not in (8, 16):
        raise bad_args("depth must be 8 or 16")
    if extension == ".exr" and args["exr"]:
        raise bad_args("exr adds an .exr next to a .png; the path is already .exr")
    if args.get("min_samples", 0) > args["samples"]:
        raise bad_args("min_samples must not exceed samples")
    if "passes" in args and len(set(args["passes"])) != len(args["passes"]):
        raise bad_args("each pass may be given once")


def configure(scope, scene, view_layer, camera, args):
    render = scene.render
    cycles = scene.cycles
    scope.keep(scene, "camera", "frame_current")
    scope.keep(render, "engine", "resolution_x", "resolution_y", "resolution_percentage", "pixel_aspect_x", "pixel_aspect_y",
               "film_transparent", "use_border", "use_persistent_data", "use_compositing", "use_sequencer", "use_motion_blur", "motion_blur_shutter",
               "motion_blur_position", *stamp_fields(render))
    scope.keep(cycles, "samples", "seed", "use_animated_seed", "use_denoising", "denoiser", "denoising_input_passes",
               "denoising_prefilter", "use_adaptive_sampling", "adaptive_threshold", "adaptive_min_samples", "time_limit",
               "offscreen_dicing_scale")
    scope.keep(view_layer.cycles, "use_denoising")
    render.engine = "CYCLES"
    render.resolution_x = args["width"]
    render.resolution_y = args["height"]
    render.resolution_percentage = 100
    render.pixel_aspect_x = 1.0
    render.pixel_aspect_y = 1.0
    render.film_transparent = args["transparent"]
    render.use_border = False
    render.use_persistent_data = True
    render.use_compositing = False
    render.use_sequencer = False
    for name in stamp_fields(render):
        setattr(render, name, False)
    cycles.samples = args["samples"]
    cycles.seed = args["seed"]
    cycles.use_animated_seed = False
    threshold = args.get("noise_threshold", DEFAULT_NOISE_THRESHOLD)
    cycles.use_adaptive_sampling = threshold > 0
    if threshold > 0:
        cycles.adaptive_threshold = threshold
        cycles.adaptive_min_samples = args.get("min_samples", 0)
    cycles.use_denoising = args["denoise"]
    view_layer.cycles.use_denoising = True
    if args["denoise"]:
        cycles.denoiser = "OPENIMAGEDENOISE"
        cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        cycles.denoising_prefilter = "ACCURATE"
    cycles.time_limit = args["time_limit"]
    motion = args.get("motion_blur")
    render.use_motion_blur = motion is not None
    if motion is not None:
        render.motion_blur_shutter = motion["shutter"]
        render.motion_blur_position = MOTION_POSITIONS[motion["position"]]
    scene.camera = camera
    if "frame" in args:
        scene.frame_set(args["frame"])
