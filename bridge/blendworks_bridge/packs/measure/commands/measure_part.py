import os
import time

import numpy

from ....core.errors import bad_args
from ....core.limits import FRACTION, PATH_LENGTH
from ....core.schema import array, described, integer, number, obj, point2, string
from ....core.registry import command
from ..limits_measure import LEAST_KNOWN, LEAST_STATIONS, MOST_KNOWN, MOST_OUTLINE_POINTS, MOST_PATH_POINTS, MORE_VIEWS, MOST_SPANS, MOST_STATIONS, LEAST_PATH_POINTS
from ..measure_bent import bent_output
from ..measure_photo import save_overlay
from ..measure_segment import METHODS
from ..measure_stations import lathe_profile, turned_output
from ..measure_turned import END_KINDS, SECTION_KINDS, spans_of
from ..measure_verdict import verdict
from ..measure_outline import FACINGS, outline_result
from ..measure_perspective import MODES
from ..measure_record import dimension_sources, write_record
from ..measure_views import GRID, averaged, bent_view, outline_photo, sawn_view, turned_view

KINDS = ("turned", "bent", "sawn", "outline")
DIMENSIONS = ("length", "diameter", "width", "height")
PIXEL = point2("Point [x, y] in pixels from the photograph's top left corner, x to the right, y down.")
CROP = array(number("Pixels from the photograph's top left corner."), "Box around the part: [x0, y0, x1, y1] in pixels from the photograph's top left; keep neighbouring parts out where you can.", 4, 4)
AXIS = array(PIXEL, "In pixels. turned: two points on the part's centre line, [start, end]; start becomes t 0 of the stations (a leg's foot), end t 1. sawn: optional grain direction, [from, to]. outline: optional upright direction, [bottom, top]; default the photograph's vertical.", 2, 2)
GUIDE = array(PIXEL, "bent, in pixels: points along the member's centre line in order, its start, a point in every bend and its end; where members fuse or cross, the points pick the branch.", LEAST_PATH_POINTS, MOST_PATH_POINTS)
MASK = string("Instead of segmenting: a mask image in the workspace, the photograph's size, white on the object and black elsewhere (from a segmentation tool).", max_length=PATH_LENGTH)
POINT = point2("Instead of crop: a pixel [x, y] on the object; the object around it is found and cropped automatically.")
VIEW = obj({"image": string("Another photograph of the same part, in the workspace.", max_length=PATH_LENGTH), "crop": CROP, "point": POINT, "mask": MASK, "axis": AXIS, "guide": GUIDE}, ["image"])
SPAN = obj({"from": number("Start of the span as a share of the axis.", 0.0, FRACTION), "to": number("End of the span as a share of the axis.", 0.0, FRACTION),
            "kind": string("Section of the span: square blocks (pommels), octagonal, or round.", list(SECTION_KINDS), "round")}, ["from", "to"])
KNOWN = obj({
    "dimension": string("length: along the axis between its two points (turned), along the centre line (bent), along the axis of a sawn outline, or an object outline's overall extent along its long axis (a lying rifle butt to muzzle); diameter: the largest turned diameter or the bent section; width: across a sawn outline, or a bent centre line's span across the photograph; height: the outline's or centre line's height in the photograph; an outline's width is its widest row, and its result's scaled_by names the span used.", list(DIMENSIONS)),
    "metres": number("The real size in metres.", LEAST_KNOWN, MOST_KNOWN),
    "source": string("Where the size comes from: a catalogue entry, a cited standard, a museum record or an estimate and its reason.", max_length=PATH_LENGTH),
}, ["dimension", "metres", "source"])
SIDE = obj({"image": string("Photograph of the same object from its side, in the workspace.", max_length=PATH_LENGTH), "crop": CROP,
             "known": described(KNOWN, "A real size in the side photograph; default: the side view is scaled to the front view's height."),
             "point": POINT, "mask": MASK, "facing": string("Where the object's front points in the side photograph.", list(FACINGS), "left")}, ["image"])


def overlay_path(image, kind, index):
    stem = os.path.splitext(os.path.basename(image))[0]
    return f"measure/{stem}_{kind}{'' if index == 0 else f'_view{index + 1}'}_overlay.png"


def views_of(args):
    first = {key: args[key] for key in ("image", "crop", "point", "mask", "axis", "guide") if key in args}
    return [first] + list(args.get("views") or [])


def worst(confidences):
    keys = confidences[0].keys()
    larger_is_worse = ("asymmetry", "occluded_share", "crossed_share", "edge_noise", "axis_shift")
    return {key: (max if key in larger_is_worse else min)(c[key] for c in confidences) if key != "axis_tilt_deg" else confidences[0][key] for key in keys}


def prismatic(grid, radius, spans):
    out = radius.copy()
    for low, high, kind in spans:
        inside = (grid >= low) & (grid <= high)
        if kind != "round" and inside.any():
            out[inside] = float(numpy.median(radius[inside]))
    return out


def turned_result(args, measured):
    spans = spans_of(args.get("spans"))
    radius, spread = averaged(measured)
    grid = numpy.linspace(0.0, 1.0, GRID)
    radius = prismatic(grid, radius, spans)
    length = float(numpy.mean([view["length_m"] for view in measured]))
    stations, squares, octagons, error = turned_output(grid, radius, spans, args["stations"])
    diameter = 2.0 * float(radius.max())
    wood_turn = {"stations": stations, "diameter": round(diameter, 5)}
    if squares:
        wood_turn["squares"] = squares
    if octagons:
        wood_turn["octagons"] = octagons
    main = measured[0]
    for t, _ in stations:
        point = main["centres"][int(numpy.argmin(numpy.abs(main["profile"]["t"] - t)))]
        offset = main["profile"]["normal"] * numpy.interp(t, main["profile"]["t"], main["profile"]["radius"])
        main["canvas"].dot(point + offset, (0.1, 1.0, 0.2), 2.5)
    return {
        "wood_turn": wood_turn,
        "wood_stock": {"length_m": round(length, 4), "width": round(diameter + 0.004, 4), "thickness": round(diameter + 0.004, 4)},
        "largest_diameter_to_length": round(diameter / length, 4) if length > 0 else None,
        "crossings": main["crossings"],
        "lathe": {"profile": lathe_profile(stations, length, diameter)},
        "length_m": round(length, 4), "largest_diameter_m": round(diameter, 4),
        "diameters_m": [[round(float(t), 3), round(2.0 * float(r), 5)] for t, r in zip(grid[::20], radius[::20])],
        "station_error_m": round(error, 5), "ends": main["ends"], "spans": [{"from": low, "to": high, "kind": kind} for low, high, kind in spans],
        "spread": spread,
    }


def bent_result(args, measured):
    main = measured[0]
    form, widths, _ = bent_output(main["tube"], main["scale"])
    sections = [view["section_m"] for view in measured]
    spread = None if len(measured) == 1 else {"views": len(measured), "section_m": [round(value, 4) for value in sections],
                                               "section_spread": round(float(numpy.std(sections) / numpy.mean(sections)), 4),
                                               "length_m": [round(view["length_m"], 4) for view in measured]}
    section = float(numpy.mean(sections))
    return {
        "wood_bend": {"form": form}, "sweep": {"waypoints": form, "preset": "circle", "radius": round(section / 2.0, 5)},
        "section_diameter_m": round(section, 5), "length_m": round(main["length_m"], 4), "widths_m": widths[::4],
        "plane": "x right and z up in the photograph, from the path's start; turn and place it with the part", "spread": spread,
    }


def sawn_result(args, measured):
    main = measured[0]
    outline = [[round(float(x), 5), round(float(-y), 5)] for x, y in main["outline_m"]]
    sizes = [view["size_m"] for view in measured]
    spread = None if len(measured) == 1 else {"views": len(measured), "size_m": [[round(float(v), 4) for v in size] for size in sizes]}
    return {"wood_saw": {"outline": outline}, "extrude_outline": {"outline": outline}, "size_m": [round(float(v), 4) for v in main["size_m"]],
            "points": len(outline), "simplified_within_px": round(main["tolerance_px"], 2), "spread": spread}


def measured_views(ctx, args):
    out = []
    for view in views_of(args):
        if args["kind"] == "turned":
            out.append(turned_view(ctx.workspace, view, args["known"], tuple(args["ends"]), spans_of(args.get("spans")), args["segmentation"]))
        elif args["kind"] == "bent":
            out.append(bent_view(ctx.workspace, view, args["known"], args["segmentation"]))
        elif args["kind"] == "outline":
            out.append(outline_photo(ctx.workspace, view, args["known"], args["segmentation"], MOST_OUTLINE_POINTS, args["perspective"]))
        else:
            out.append(sawn_view(ctx.workspace, view, args["known"], args["segmentation"], MOST_OUTLINE_POINTS))
    if args["kind"] == "outline" and args.get("side"):
        side = args["side"]
        known = side.get("known") or {"dimension": "height", "metres": out[0]["height_m"], "source": "scaled to the front view's height"}
        out.append(outline_photo(ctx.workspace, side, known, args["segmentation"], MOST_OUTLINE_POINTS, args["perspective"]))
    return out


@command(
    "measure_part",
    "Measure a part or object from a photograph: turned profile, bent path, sawn outline, or object outline with width and depth per height; overlay, verdict and record.",
    {
        "image": string("Photograph in the workspace (png, jpg or webp).", max_length=PATH_LENGTH),
        "kind": string("turned: a lathe part, measured as a profile along its axis; bent: a steam-bent or swept member, a centre line and section; sawn: a flat part, its outline; outline: a whole object upright in the photograph, its silhouette in metres (x right, z up from its bottom centre) with width per height, and depth with a side photograph.", list(KINDS)),
        "crop": CROP,
        "point": POINT,
        "mask": MASK,
        "axis": AXIS,
        "guide": GUIDE,
        "known": described(KNOWN, "One real size that scales the photograph, with its source."),
        "spans": array(SPAN, "turned: sections that are not round, as shares of the axis (square pommels of a table leg).", 0, MOST_SPANS),
        "ends": array(string("auto finds a covered or blurred end; clean keeps the end as seen; blurred holds the radius where the foot blurs into the floor or its shadow; hidden: the part runs on out of sight (a tenon in a seat).", list(END_KINDS)),
                      "turned: how the start and end of the axis look, [start, end].", 2, 2, ["auto", "auto"]),
        "stations": integer("turned: stations to return; beads and coves are kept first. outline: heights evenly spaced from bottom to top.", LEAST_STATIONS, MOST_STATIONS, 48),
        "segmentation": string("auto: a threshold on plain backgrounds, else a colour model and graph cut from the crop; cut forces the graph cut; dark or light: the part is darker or lighter than its background.", list(METHODS), "auto"),
        "perspective": string("outline: none measures the photograph as it is and reports converging side edges; vertical_edges makes the object's straight side edges parallel first (a camera looking up or down at a box, bottle or cabinet).", list(MODES), "none"),
        "side": described(SIDE, "outline: a photograph of the object from its side, for its depth per height; the result then holds sections for a loft."),
        "views": array(VIEW, "More photographs of the same part, averaged with the first; the spread between them is reported.", 0, MORE_VIEWS),
        "overlay": string("Overlay image to write (png); default under measure/ in the workspace.", max_length=PATH_LENGTH),
        "record": string("Record to write (json) for cad_build and photo_fidelity; default measure/<photo>_<kind>.json, so name it when measuring several parts of one photograph.", max_length=PATH_LENGTH),
        "source_url": string("Where the photograph comes from, kept with the measurement.", max_length=PATH_LENGTH),
        "licence": string("The photograph's licence, kept with the measurement.", max_length=PATH_LENGTH),
    },
    ["image", "kind", "known"],
    mutates=False,
    writes_files=True,
    destructive_when="the overlay or the record under measure/ already exists",
    family="shapes",
    intents=("make it like this photo", "measure the outline of an object in a photograph", "width and depth of an object from a front and a side photo", "measure a chair leg from a photograph", "copy the turned profile of a table leg in a picture",
             "trace a bentwood loop from a photo", "take the outline of a sawn part from a photograph"),
    nearest=(("wood_turn", "to turn a part once its stations are known"), ("lathe", "to revolve a measured profile that is not wood")),
)
def measure_part(ctx, args):
    began = time.perf_counter()
    try:
        measured = measured_views(ctx, args)
    except ValueError as error:
        raise bad_args(str(error)) from error
    if args["kind"] == "turned":
        result = turned_result(args, measured)
    elif args["kind"] == "bent":
        result = bent_result(args, measured)
    elif args["kind"] == "outline":
        result = outline_result(measured, args["stations"], (args.get("side") or {}).get("facing", "left"))
    else:
        result = sawn_result(args, measured)
    confidence = worst([view["confidence"] for view in measured])
    state, advice = verdict(confidence, args["kind"])
    overlays = []
    for index, (view, item) in enumerate(zip(views_of(args) + ([args["side"]] if args.get("side") else []), measured)):
        path = args.get("overlay") if index == 0 and args.get("overlay") else overlay_path(view["image"], args["kind"], index)
        overlays.append(save_overlay(ctx.workspace, path, item["canvas"].pixels))
    result.update({
        "kind": args["kind"], "verdict": state, "advice": advice, "confidence": confidence, "overlay": overlays[0], "overlays": overlays[1:] or None,
        "segmentation": [view["segmentation"] for view in measured], "perspective": measured[0]["perspective"],
        "scale_m_per_px": round(measured[0]["scale"], 7),
        "provenance": {"image": args["image"], "source_url": args.get("source_url"), "licence": args.get("licence"), "known": args["known"]},
    })
    result["dimensions"] = dimension_sources(args["kind"], args["known"], args["image"], args.get("side"))
    result["record"] = write_record(ctx.workspace, args["image"], args["kind"], result, measured, (args.get("side") or {}).get("facing", "left"), args.get("record"))
    result["seconds"] = round(time.perf_counter() - began, 2)
    return result
