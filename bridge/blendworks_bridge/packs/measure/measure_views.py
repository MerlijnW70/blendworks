import numpy

from .measure_bent import measured_tube
from .measure_draw import BLUE, GREEN, MAGENTA, ORANGE, RED, Canvas
from .measure_frame import turned_up, upright
from .measure_hint import crop_from_point
from .measure_outline import outline_view
from .measure_perspective import estimated
from .measure_photo import checked_crop, read_photo
from .measure_sawn import sawn_output
from .measure_segment import segment
from .measure_turned import kind_at, measured_profile

GRID = 400
ONE_SIDED_WEIGHT = 0.3
WIDE_ANGLE = 0.6


def perspective(photo, crop, tilt):
    height, width = photo.shape[:2]
    centre = numpy.array([(crop[0] + crop[2]) / 2.0, (crop[1] + crop[3]) / 2.0])
    off = float(numpy.hypot(*(centre - [width / 2.0, height / 2.0])) / numpy.hypot(width / 2.0, height / 2.0))
    note = ("The part sits near the photograph's edge, where a wide lens stretches sizes across the frame; prefer a view with the part near the middle."
            if off > WIDE_ANGLE else "Sizes assume the part lies square to the camera; a part leaning towards or away from the lens looks shorter along its axis, so its diameters read large by 1/cos of that unseen lean.")
    return {"model": "orthographic at the part", "axis_tilt_in_photo_deg": tilt, "off_centre": round(off, 3), "note": note}


def scale_of(known, length_px, radius_px):
    if known["dimension"] in ("length", "height", "width"):
        return known["metres"] / max(length_px, 1e-9)
    return known["metres"] / max(2.0 * radius_px, 1e-9)


def given_mask(workspace, view, photo):
    mask = read_photo(workspace, view["mask"]).mean(axis=2) > 0.5
    if mask.shape != photo.shape[:2]:
        raise ValueError(f"the mask {view['mask']} is {mask.shape[1]}x{mask.shape[0]} px but the photograph {view['image']} is {photo.shape[1]}x{photo.shape[0]} px")
    if "crop" in view:
        crop = checked_crop(view["crop"], photo, view["image"])
        inside = numpy.zeros_like(mask)
        inside[crop[1]:crop[3], crop[0]:crop[2]] = True
        mask &= inside
    rows, columns = numpy.nonzero(mask)
    if len(rows) < 50:
        raise ValueError(f"the mask {view['mask']} holds no object; white marks the object, black the background")
    crop = view.get("crop") or [int(columns.min()), int(rows.min()), int(columns.max()) + 1, int(rows.max()) + 1]
    crop = checked_crop(crop, photo, view["image"])
    return photo, crop, mask, {"method": "mask", "mask": view["mask"], "pixels": int(mask.sum())}


def segmented(workspace, view, method, guide=None):
    photo = read_photo(workspace, view["image"])
    if "mask" in view:
        return given_mask(workspace, view, photo)
    if "crop" not in view and "point" not in view:
        raise ValueError(f"give a crop box or a point on the object for {view['image']}")
    found = view.get("crop") or crop_from_point(photo, view["point"], method)
    crop = checked_crop(found, photo, view["image"])
    mask, report = segment(photo, crop, method, guide, view.get("point"))
    if "crop" not in view:
        report["crop_found"] = [int(round(value)) for value in crop]
    if report["pixels"] < 50:
        raise ValueError(f"no part was found in the crop of {view['image']}; check the crop box")
    return photo, crop, mask, report


def turned_view(workspace, view, known, ends, spans, method):
    photo, crop, mask, seg = segmented(workspace, view, method, view.get("axis"))
    axis = view.get("axis")
    if not axis or len(axis) != 2:
        raise ValueError("a turned part needs axis: two [x, y] pixel points on its centre line, [start, end], for example [[212, 1810], [393, 1190]] from the foot up")
    profile = measured_profile(mask, axis[0], axis[1], ends)
    if known["dimension"] in ("width", "height"):
        raise ValueError("a turned part is scaled by its length along the axis or its largest diameter")
    scale = scale_of(known, profile["length_px"], float(profile["radius"].max()))
    grid = numpy.linspace(0.0, 1.0, GRID)
    unsure = profile["one_sided"] | profile["held"] | profile["notched"]
    weight = numpy.where(profile["valid"] & ~profile["crossed"], numpy.where(unsure, ONE_SIDED_WEIGHT, 1.0), 0.0)
    guessed = profile["held"] | profile["crossed"] | profile["notched"]
    canvas = Canvas(photo, crop)
    canvas.tint(mask)
    canvas.box(crop)
    centres = profile["start"][None, :] + profile["along"][None, :] * (profile["t"] * profile["length_px"])[:, None]
    edge_colour = [BLUE if kind_at(spans, t) != "round" else RED for t in profile["t"]]
    for side in (-1.0, 1.0):
        edge = centres + side * profile["normal"][None, :] * profile["radius"][:, None]
        for colour in (RED, BLUE, ORANGE):
            chosen = numpy.array([c == colour for c in edge_colour]) if colour != ORANGE else guessed
            if colour != ORANGE:
                chosen &= ~guessed
            if chosen.any():
                canvas.stamp(edge[chosen], colour, 1.0)
    canvas.line([profile["start"], profile["end"]], MAGENTA, 0.5)
    return {
        "radius_m": numpy.interp(grid, profile["t"], profile["radius"] * scale), "weight": numpy.interp(grid, profile["t"], weight),
        "length_m": profile["length_px"] * scale, "scale": scale, "confidence": profile["confidence"], "ends": profile["ends"],
        "segmentation": seg, "canvas": canvas, "profile": profile, "centres": centres, "crossings": spans_of_rows(profile["t"], profile["crossed"] | profile["notched"]),
        "perspective": perspective(photo, crop, profile["confidence"]["axis_tilt_deg"]),
    }


def spans_of_rows(shares, flags):
    edges = numpy.diff(numpy.concatenate([[0], flags.astype(int), [0]]))
    return [[round(float(shares[low]), 3), round(float(shares[high - 1]), 3)] for low, high in zip(numpy.flatnonzero(edges == 1), numpy.flatnonzero(edges == -1))]


def bent_view(workspace, view, known, method):
    path = view.get("guide")
    if not path or len(path) < 2:
        raise ValueError("a bent part needs guide: [x, y] pixel points on its centre line, its start, one in each bend and its end, for example [[410, 690], [345, 300], [600, 125], [890, 300], [805, 690]]")
    photo, crop, mask, seg = segmented(workspace, view, method, path)
    tube = measured_tube(mask, path)
    extent = tube["centres"].max(axis=0) - tube["centres"].min(axis=0)
    spans = {"length": tube["length_px"], "width": float(extent[0]), "height": float(extent[1]), "diameter": 2.0 * tube["typical_radius"]}
    scale = known["metres"] / max(spans[known["dimension"]], 1e-9)
    canvas = Canvas(photo, crop)
    canvas.tint(mask)
    canvas.box(crop)
    canvas.line(tube["centres"], RED, 1.0)
    if tube["fused"].any():
        canvas.stamp(tube["centres"][tube["fused"]], ORANGE, 1.5)
    for point in path:
        canvas.dot(point, GREEN, 3.0)
    return {"tube": tube, "scale": scale, "confidence": tube["confidence"], "segmentation": seg, "canvas": canvas,
            "section_m": 2.0 * tube["typical_radius"] * scale, "length_m": tube["length_px"] * scale,
            "perspective": perspective(photo, crop, tube["confidence"]["axis_tilt_deg"])}


def sawn_view(workspace, view, known, method, most):
    photo, crop, mask, seg = segmented(workspace, view, method)
    local, outline, boundary, tolerance = sawn_output(mask, view.get("axis"), most)
    extent = local.max(axis=0) - local.min(axis=0)
    if known["dimension"] not in ("width", "height", "length"):
        raise ValueError("a sawn part is scaled by its length or width (along and across its axis) or its height in the photograph")
    rows = numpy.nonzero(mask.any(axis=1))[0]
    span = {"length": extent[0], "width": extent[1], "height": float(rows.max() - rows.min() + 1)}[known["dimension"]]
    scale = known["metres"] / max(float(span), 1e-9)
    canvas = Canvas(photo, crop)
    canvas.tint(mask)
    canvas.box(crop)
    canvas.line(outline, RED, 1.0, closed=True)
    canvas.stamp(outline, GREEN, 2.0)
    filled = float(mask.sum())
    rough = 1.0 - filled / max(polygon_area(outline), 1.0)
    confidence = {"axis_tilt_deg": 0.0, "asymmetry": 0.0, "occluded_share": 0.0, "edge_noise": round(abs(rough), 4), "coverage": 1.0}
    return {"outline_m": local * scale, "scale": scale, "confidence": confidence, "segmentation": seg, "canvas": canvas,
            "boundary_px": boundary, "tolerance_px": tolerance, "size_m": extent * scale,
            "perspective": perspective(photo, crop, 0.0)}


def outline_photo(workspace, view, known, method, most, mode):
    photo, crop, mask, seg = segmented(workspace, view, method)
    base = turned_up(view.get("axis"))
    straight = upright(mask, photo, base)
    correction, report = estimated(straight["mask"], mode)
    matrix = correction @ straight["matrix"] if report["corrected"] else base
    measured = outline_view(photo, crop, mask, view, known, most, matrix)
    measured.update(segmentation=seg, perspective={**perspective(photo, crop, 0.0), **report})
    return measured


def polygon_area(points):
    x, y = points[:, 0], points[:, 1]
    return 0.5 * abs(float(numpy.dot(x, numpy.roll(y, -1)) - numpy.dot(y, numpy.roll(x, -1))))


def averaged(profiles):
    radii = numpy.stack([p["radius_m"] for p in profiles])
    weights = numpy.stack([p["weight"] for p in profiles])
    total = weights.sum(axis=0)
    mean = numpy.where(total > 0, (radii * weights).sum(axis=0) / numpy.maximum(total, 1e-12), radii.mean(axis=0))
    if len(profiles) == 1:
        return mean, None
    spread = numpy.std(radii, axis=0) / numpy.maximum(mean, 1e-9)
    lengths = [p["length_m"] for p in profiles]
    return mean, {"views": len(profiles), "radius_spread_median": round(float(numpy.median(spread)), 4),
                  "radius_spread_most": round(float(spread.max()), 4), "length_m": [round(value, 4) for value in lengths],
                  "largest_diameter_m": [round(2.0 * float(p["radius_m"].max()), 4) for p in profiles]}

