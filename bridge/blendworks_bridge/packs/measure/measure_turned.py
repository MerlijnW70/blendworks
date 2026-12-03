import math

import numpy

from .measure_crossings import sided_radius
from .measure_walk import gaussian, median_filter, refined_axis, walk

END_ZONE = 0.12
BASE_ZONE = 0.1
COVERED = 1.6
BLUR_NOISE = 3.0
BLUR_ZONE = 0.05
LEAST_BLUR_PX = 1.0
HOLD_MARGIN = 6
TREND_ROWS = 40
EXTRAPOLATED = (0.7, 1.3)
END_KINDS = ("auto", "clean", "blurred", "hidden")
SECTION_KINDS = ("round", "square", "octagonal")


def widened(rows, which, count):
    if which == "end":
        return numpy.arange(max(rows.min() - HOLD_MARGIN, 0), count)
    return numpy.arange(0, min(rows.max() + HOLD_MARGIN + 1, count))


def end_rows(count, which, share):
    size = max(2, int(round(count * share)))
    return numpy.arange(count - size, count) if which == "end" else numpy.arange(0, size)


def base_radius(radius, count, which):
    zone = end_rows(count, which, END_ZONE + BASE_ZONE)
    inner = zone[: len(zone) - len(end_rows(count, which, END_ZONE))] if which == "end" else zone[len(end_rows(count, which, END_ZONE)):]
    return float(numpy.median(radius[inner])) if len(inner) else float(numpy.median(radius))


def held(radius, rows, which):
    out = radius.copy()
    if not len(rows):
        return out
    count = len(radius)
    trend = numpy.arange(rows.min() - TREND_ROWS, rows.min()) if which == "end" else numpy.arange(rows.max() + 1, rows.max() + 1 + TREND_ROWS)
    trend = trend[(trend >= 0) & (trend < count)]
    if len(trend) < 3:
        return out
    slope, intercept = numpy.polyfit(trend.astype(float), radius[trend], 1)
    edge = radius[trend[-1] if which == "end" else trend[0]]
    out[rows] = numpy.clip(slope * rows + intercept, EXTRAPOLATED[0] * edge, EXTRAPOLATED[1] * edge)
    return out


def covered_rows(left, right, count, which, base):
    rows = end_rows(count, which, END_ZONE)
    both_wide = (left[rows] > COVERED * base) & (right[rows] > COVERED * base)
    ordered = rows[::-1] if which == "end" else rows
    flags = both_wide[::-1] if which == "end" else both_wide
    run = 0
    while run < len(flags) and flags[run]:
        run += 1
    return numpy.sort(ordered[:run])


def blurred_rows(raw, smooth, count, which, noise):
    rows = end_rows(count, which, BLUR_ZONE)
    local = float(numpy.median(numpy.abs(raw[rows] - smooth[rows])))
    if local > max(BLUR_NOISE * noise, LEAST_BLUR_PX):
        return rows
    return numpy.zeros(0, dtype=int)


def apply_ends(profile, ends, noise):
    count = len(profile["radius"])
    report = {}
    radius = profile["radius"]
    for which, kind in zip(("start", "end"), ends):
        base = base_radius(radius, count, which)
        rows = numpy.zeros(0, dtype=int)
        found = "clean"
        if kind in ("auto", "hidden"):
            rows = covered_rows(profile["left"], profile["right"], count, which, base)
            found = "covered" if len(rows) else "hidden" if kind == "hidden" else "clean"
        if not len(rows) and kind in ("auto", "blurred"):
            rows = blurred_rows(profile["raw"], radius, count, which, noise)
            if kind == "blurred" and not len(rows):
                rows = end_rows(count, which, BLUR_ZONE)
            found = "blurred" if len(rows) else found
        if len(rows):
            rows = widened(rows, which, count)
        radius = held(radius, rows, which)
        profile["held"][rows] = True
        report[which] = {"kind": found, "held_share": round(len(rows) / count, 3)}
    profile["radius"] = radius
    return report


def interior_gaps(valid):
    gaps = ~valid
    found = numpy.flatnonzero(valid)
    if len(found):
        gaps[:found[0]] = False
        gaps[found[-1] + 1:] = False
    return gaps


def tilt_of(direction):
    degrees = math.degrees(math.atan2(direction[0], -direction[1]))
    return round((degrees + 90.0) % 180.0 - 90.0, 2)


def measured_profile(mask, start, end, ends=("auto", "auto")):
    start, end, agreement, shift = refined_axis(mask, start, end)
    walked = walk(mask, start, end)
    valid = walked["valid"]
    left, right = walked["left"], walked["right"]
    raw, one_sided, notches, crossed, disagree = sided_radius(left, right)
    raw = numpy.where(valid, raw, numpy.nan)
    crossed = crossed | interior_gaps(valid)
    known = valid & ~crossed
    filled = numpy.interp(walked["t"], walked["t"][known], raw[known]) if known.any() else numpy.zeros_like(raw)
    smooth = gaussian(median_filter(filled, 7), 1.5)
    noise = float(numpy.median(numpy.abs(filled - smooth)[known])) if known.any() else 0.0
    profile = {"t": walked["t"] / walked["length"], "radius": smooth, "raw": filled, "left": left, "right": right, "valid": valid,
               "one_sided": one_sided & valid, "held": numpy.zeros(len(smooth), dtype=bool), "start": start, "end": end,
               "length_px": walked["length"], "along": walked["along"], "normal": walked["normal"], "notched": notches & valid, "crossed": crossed}
    profile["ends"] = apply_ends(profile, ends, noise)
    clean = valid & ~one_sided & ~profile["held"] & ~notches & ~crossed
    largest = float(profile["radius"].max()) if len(smooth) else 0.0
    profile["confidence"] = {
        "axis_tilt_deg": tilt_of(walked["along"]),
        "axis_agreement": round(agreement, 3),
        "axis_shift": round(shift, 3),
        "asymmetry": round(float(numpy.median(disagree[clean])) if clean.any() else 1.0, 3),
        "occluded_share": round(float(numpy.mean(profile["one_sided"] | profile["held"] | profile["notched"] | profile["crossed"] | ~valid)), 3),
        "crossed_share": round(float(numpy.mean(profile["crossed"] | profile["notched"])), 3),
        "edge_noise": round(noise / largest, 4) if largest > 0 else 1.0,
        "coverage": round(float(valid.mean()), 3),
    }
    return profile


def spans_of(spans):
    out = []
    for span in spans or []:
        low, high = sorted((float(span["from"]), float(span["to"])))
        if span.get("kind", "round") not in SECTION_KINDS:
            raise ValueError(f"a span kind is one of {', '.join(SECTION_KINDS)}")
        out.append((max(0.0, low), min(1.0, high), span.get("kind", "round")))
    return sorted(out)


def kind_at(spans, t):
    for low, high, kind in spans:
        if low <= t <= high:
            return kind
    return "round"
