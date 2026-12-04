import os
import tempfile
import time

import numpy

from ....core.errors import bad_args
from ....core.limits import PATH_LENGTH
from ....core.registry import command
from ....core.schema import array, number, obj, point2, string
from ..limits_segment import (DEFAULT_RUN_SECONDS, LEAST_RUN_SECONDS, MATTE_LEVEL, MOST_PART_POINTS, MOST_PARTS, MOST_RUN_SECONDS, NAME_CHARACTERS)
from ..segment_errors import segment_error
from ..segment_outline import hole_outline, matte_outline, refined_outline
from ..segment_raster import filled
from ..segment_parts import PART_NAME, judged_part
from ..segment_photo import as_bytes, cutout_rgba, linear_luminance, mask_rgba, read_photo, write_json, write_png
from ..segment_process import run_models
from ..segment_quality import grown, quality
from ..segment_lines import line_segmentation
from ..segment_regions import box_of, hole_masks, iou, pieces

DEVICES = ("auto", "gpu", "cpu")
PIXEL = point2("Point [x, y] in pixels from the photograph's top left corner, x to the right, y down.")
POINTS = array(PIXEL, "Points on the object, in pixels.", 1, MOST_PART_POINTS)
NEGATIVE = array(PIXEL, "Points on neighbours that do not belong to it, in pixels.", 0, MOST_PART_POINTS)
PART = obj({"name": string("Name of the part, used for its mask file.", max_length=NAME_CHARACTERS), "points": POINTS, "negative": NEGATIVE}, ["name", "points"])


def hint_of(args):
    hint = {key: args[key] for key in ("box", "points", "negative") if args.get(key)}
    if "negative" in hint and not ("points" in hint or "box" in hint):
        raise bad_args("negative points need points or a box on the object")
    return hint


def checked_parts(args):
    parts = args.get("parts", [])
    names = [part["name"] for part in parts]
    for name in names:
        if not PART_NAME.match(name):
            raise bad_args(f"part name {name!r} must start with a letter and hold only letters, digits, _ and -")
    if len(set(names)) != len(names):
        raise bad_args("part names must be unique")
    return [{"name": part["name"], "points": part["points"], "negative": part.get("negative", [])} for part in parts]


def chosen_object(matte, prompted, hint):
    everything = matte > MATTE_LEVEL
    labels, kept, areas = pieces(everything)
    if not kept:
        raise segment_error("segment_empty", "the matte holds no object")
    if hint:
        chosen = [label for label in kept if (prompted & (labels == label)).sum() > 0.5 * areas[label - 1]]
        if not chosen:
            raise segment_error("segment_hint", "no object of the matte lies mostly inside the region the hint selects")
    else:
        chosen = kept[:1]
    fragments = [{"pixels": int(areas[label - 1]), "box": box_of(labels == label)} for label in kept if label not in chosen]
    return labels == chosen[0], numpy.isin(labels, chosen), everything, fragments


def output_folder(args):
    if args.get("out"):
        return args["out"].rstrip("/")
    return "segment/" + os.path.splitext(os.path.basename(args["image"]))[0]


def traced_mask(shape, outer, holes):
    mask = filled(outer, shape)
    for hole in holes:
        mask &= ~filled(hole, shape)
    return mask


def rounded(points):
    return numpy.round(points, 3).tolist()


def written(ctx, folder, rgb, matte, mask, matte_rings, refined_rings, parts):
    workspace = ctx.workspace
    alpha = numpy.where(grown(mask, 2), matte, 0.0)
    files = {"mask": write_png(workspace, f"{folder}/mask.png", mask_rgba(mask)),
             "cutout": write_png(workspace, f"{folder}/cutout.png", cutout_rgba(rgb, alpha))}
    height, width = mask.shape
    files["outline"] = write_json(workspace, f"{folder}/outline.json", {
        "image_size": [width, height], "units": "pixels from the top left corner, x right, y down", "closed": True,
        "points": rounded(refined_rings[0]), "holes": [rounded(ring) for ring in refined_rings[1]],
        "matte_points": rounded(matte_rings[0]), "matte_holes": [rounded(ring) for ring in matte_rings[1]]})
    files["parts"] = {name: write_png(workspace, f"{folder}/parts/{name}.png", mask_rgba(part_mask)) for name, part_mask in parts}
    return files


@command(
    "segment",
    "Cut an object out of a photograph, or a line drawing by closing its outline and filling from the border: mask, cut-out, sub-pixel outline, part masks, quality and the mode used.",
    {
        "image": string("Photograph in the workspace (png, jpg or webp).", max_length=PATH_LENGTH),
        "box": array(number("Pixels from the photograph's top left."), "Box [x0, y0, x1, y1] around the object to pick among several; not needed for one object.", 4, 4),
        "points": array(PIXEL, "Points on the object to pick among several; not needed for one object.", 1, MOST_PART_POINTS),
        "negative": NEGATIVE,
        "parts": array(PART, "Named parts, each with one or more points on it; each gets a mask, or a reason why it cannot be separated.", 0, MOST_PARTS),
        "out": string("Folder in the workspace for the mask, cut-out, outline, parts and report; default segment/<photograph name>.", max_length=PATH_LENGTH),
        "device": string("auto uses the GPU when the runtime has one, else the CPU.", list(DEVICES), "auto"),
        "time_limit": number("Seconds the models may run.", LEAST_RUN_SECONDS, MOST_RUN_SECONDS, DEFAULT_RUN_SECONDS),
    },
    ["image"],
    mutates=False,
    writes_files=True,
    slow=True,
    timeout=600,
    max_timeout=1800,
    destructive_when="the output folder already holds a mask, cut-out, outline or report",
    family="shapes",
    intents=("cut out this photo", "mask the object in this photograph", "segment this photo", "isolate a product from the background of its photo",
             "outline of an object in a picture", "separate the handle from the body in a photo", "mask for measuring a photographed object"),
    nearest=(("measure_part", "to measure a turned, bent or sawn part from a photograph"),),
)
def segment(ctx, args):
    began = time.perf_counter()
    rgb = read_photo(ctx.workspace, args["image"])
    hint, parts = hint_of(args), checked_parts(args)
    drawn, kind = line_segmentation(rgb, hint, parts)
    if drawn is None:
        with tempfile.TemporaryDirectory(prefix="blendworks-segment-") as scratch:
            result, matte, prompted, part_masks = run_models(scratch, as_bytes(rgb), hint, parts, args["device"], float(args["time_limit"]))
    else:
        result, matte, prompted, part_masks, _ = drawn
    main, selected, everything, fragments = chosen_object(matte, prompted, hint)
    agreement = iou(everything, prompted) if drawn is None else drawn[4]
    outline = matte_outline(matte, main)
    hole_rings = [hole_outline(matte, hole) for hole in hole_masks(main)]
    refined, refined_holes, refinement = refined_outline(linear_luminance(rgb), outline, hole_rings)
    selected = traced_mask(main.shape, refined, refined_holes) | (selected & ~main)
    confidence, report = quality(matte, selected, agreement, everything, fragments, refined, refinement, kind)
    judged = [judged_part(part, mask, score, selected) for part, mask, score in zip(parts, part_masks, result["part_scores"])]
    folder = output_folder(args)
    files = written(ctx, folder, rgb, matte, selected, (outline, hole_rings), (refined, refined_holes), [(part["name"], clean) for part, (_, clean) in zip(parts, judged)])
    height, width = main.shape
    summary = {"image": args["image"], "image_size": [width, height], "object_box": box_of(selected), "object_pixels": int(selected.sum()),
               "mode": kind["mode"], "outline_points": int(len(refined)), "hole_outlines": len(refined_holes), "confidence": confidence, "quality": report, "parts": [entry for entry, _ in judged],
               "models": {"provider": result["provider"], "object_score": round(result["object_score"], 4), "prompt": result["object_prompt"],
                          "seconds": result["seconds"], "isolation": result["isolation"]},
               "files": files}
    files["report"] = write_json(ctx.workspace, f"{folder}/report.json", summary)
    summary["seconds"] = round(time.perf_counter() - began, 3)
    return summary
