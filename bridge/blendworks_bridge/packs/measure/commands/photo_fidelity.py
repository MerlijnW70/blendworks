import time

import numpy

from ....core.errors import bad_args
from ....core.limits import FRACTION, PATH_LENGTH
from ....core.registry import command
from ....core.schema import array, boolean, obj, ref, string, number
from ..limits_measure import MOST_REGIONS
from ..measure_align import aligned, placed
from ..measure_fidelity import THIRDS, difference_image, photo_rows, scores, thinnest
from ..measure_photo import save_overlay
from ..measure_record import ROLES, read_record, record_view
from ..measure_silhouette import object_triangles, projected, rasterized

CANVAS_MARGIN = 0.3
REGION = obj({
    "name": string("Name of the region in the report."),
    "from": number("Bottom of the band as a share of the photographed object's height, 0 at its bottom.", 0.0, FRACTION),
    "to": number("Top of the band as a share of the height, 1 at its top.", 0.0, FRACTION),
    "part": string("Instead of a band: a child object of the model; its rows in the view become the region."),
}, ["name"])


AXES = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0), "-X": (-1.0, 0.0, 0.0), "-Y": (0.0, -1.0, 0.0)}
PLANES = {"XZ": ("X", "Z"), "XY": ("X", "Y"), "YZ": ("Y", "Z"), "-YZ": ("-Y", "Z"), "-XZ": ("-X", "Z")}


def view_axes(view, plane):
    if plane:
        right, up = PLANES[plane]
        return AXES[right], AXES[up]
    if view["role"] == "front":
        return (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
    return ((0.0, 1.0, 0.0) if view.get("facing", "left") == "left" else (0.0, -1.0, 0.0)), (0.0, 0.0, 1.0)


def checked_regions(regions, parts):
    out = []
    for region in regions:
        if "part" in region:
            if region["part"] not in parts:
                raise bad_args(f"region {region['name']!r} names part {region['part']!r}, which is not a mesh under the object; parts: {', '.join(sorted(parts)[:12])}")
            out.append(region)
        elif "from" in region and "to" in region and region["from"] < region["to"]:
            out.append(region)
        else:
            raise bad_args(f"region {region['name']!r} needs from < to (shares of the height) or a part")
    return out


def padded(mask, grey):
    margin = int(round(CANVAS_MARGIN * max(mask.shape)))
    return numpy.pad(mask, margin), numpy.pad(grey, margin, constant_values=1.0), margin


def in_pixels(parts, axes, view, margin):
    flat = {name: projected(triangles, axes) for name, triangles in parts.items()}
    every = numpy.concatenate([value.reshape(-1, 2) for value in flat.values()])
    centre = (every[:, 0].min() + every[:, 0].max()) / 2.0
    bottom = every[:, 1].min()
    scale = view["scale_m_per_px"]
    column, row = view["origin_px"]
    out = {}
    for name, value in flat.items():
        out[name] = numpy.stack([column + margin + (value[..., 0] - centre) / scale, row + margin - (value[..., 1] - bottom) / scale], axis=-1)
    return out, float(every[:, 1].max() - bottom)


@command(
    "photo_fidelity",
    "Score an object against a photograph: silhouette at the measured scale, best aligned; IoU overall and per region or part, outline distance in mm, difference image.",
    {
        "name": ref(string("Object to score; its child meshes count too (a CAD build's root)."), "object"),
        "record": string("The record measure_part returned for the photograph (kind outline).", max_length=PATH_LENGTH),
        "view": string("Score only this photograph of the record; default every one it holds (front, and side when measured with one).", list(ROLES)),
        "plane": string("Object axes that run right and up in the front photograph; default XZ for the front view and YZ (or -YZ when the front faces right) for the side. XY: an object lying on its back photographed from above.", list(PLANES)),
        "regions": array(REGION, "Regions to score on their own: bands of the height, or parts. Default: bottom, middle and top thirds.", 0, MOST_REGIONS),
        "exclude": array(string("Object name pattern with * and ?."), "Child objects left out of the silhouette, such as a stand or a base the photograph does not show.", 0, MOST_REGIONS),
        "rotate": boolean("Also search a small rotation in the photograph's plane (up to about 5 degrees).", True),
        "image": string("Difference image to write (png): red where the object is too wide, blue where too narrow. Default under measure/.", max_length=PATH_LENGTH),
    },
    ["name", "record"],
    mutates=False,
    writes_files=True,
    destructive_when="the difference image already exists",
    family="inspect",
    intents=("how close is my model to the photo", "compare the model with the photograph", "score the build against the reference photo",
             "fidelity of the object to its photo", "which parts are too wide compared with the photo"),
    nearest=(("measure_part", "to measure the photograph first"), ("render_preview", "to look at the model")),
)
def photo_fidelity(ctx, args):
    began = time.perf_counter()
    record = read_record(ctx.workspace, args["record"])
    parts = object_triangles(args["name"], args.get("exclude") or ())
    regions = checked_regions(args.get("regions") or list(THIRDS), parts)
    roles = [args["view"]] if args.get("view") else [view["role"] for view in record["views"]] or ["front"]
    scored = {role: scored_view(ctx, args, record, role, parts, regions) for role in roles}
    first = scored[roles[0]]
    result = {"name": args["name"], **first, "checked": checked_dimensions(record, scored)}
    for role in roles[1:]:
        result[role] = scored[role]
    result["seconds"] = round(time.perf_counter() - began, 2)
    return result


def checked_dimensions(record, scored):
    roles = {view["role"] for view in record["views"]}
    out = {}
    for dimension, role in (("width", "front"), ("height", "front"), ("depth", "side")):
        if role in scored:
            out[dimension] = f"checked against the {role} photograph"
        elif role in roles:
            out[dimension] = f"not checked: the {role} view was not scored"
        else:
            out[dimension] = f"not checked: no {role} photograph"
    return out


def scored_view(ctx, args, record, role, parts, regions):
    view, mask, grey = record_view(ctx.workspace, record, role, args["record"])
    if not mask.any():
        raise bad_args(f"the {role} mask of {args['record']} is empty; measure the photograph again")
    photo, grey, margin = padded(mask, grey)
    pixels, model_height = in_pixels(parts, view_axes(view, args.get("plane") if role == "front" else None), view, margin)
    every = numpy.concatenate(list(pixels.values()))
    alignment = aligned(photo, every, args["rotate"])
    model = rasterized(placed(every, alignment), photo.shape)
    part_masks = {region["part"]: rasterized(placed(pixels[region["part"]], alignment), photo.shape) for region in regions if "part" in region}
    scale = view["scale_m_per_px"]
    overall, scored = scores(photo, model, regions, part_masks, scale)
    path = args.get("image") if args.get("image") and role == "front" else args["record"].rsplit(".", 1)[0] + f"_{args['name']}_{role}_fidelity.png"
    image = save_overlay(ctx.workspace, path, difference_image(grey, photo, model, scored))
    top, bottom = photo_rows(photo)
    return {
        "view": role, "iou": overall["iou"], "mean_mm": overall["mean_mm"], "largest_mm": overall["largest_mm"],
        "too_wide_cm2": overall["too_wide_cm2"], "too_narrow_cm2": overall["too_narrow_cm2"], "regions": scored, "thinnest_region": thinnest(scored),
        "height_mm": {"model": round(model_height * 1000.0, 1), "photo": round((bottom - top) * scale * 1000.0, 1)},
        "alignment": {"rotation_deg": alignment["degrees"], "shift_mm": [round(alignment["shift"][1] * scale * 1000.0, 1), round(-alignment["shift"][0] * scale * 1000.0, 1)]},
        "image": image, "legend": "red: the object is wider than the photograph; blue: narrower; green: both; yellow dashes: region bounds",
    }
