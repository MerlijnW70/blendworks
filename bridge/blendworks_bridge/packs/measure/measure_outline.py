import numpy

from .measure_draw import GREEN, RED, Canvas
from .measure_frame import applied, row_extents, upright
from .measure_sawn import closed_outline, traced_boundary

FACINGS = ("left", "right")
LEAST_ROWS = 8
SIDE_HEIGHT_SPREAD = 0.05


def spans_of(rows, left, right):
    height = float(rows.max() - rows.min() + 1)
    across = float(right.max() - left.min())
    return {"height": (height, "the outline's height, bottom to top"), "width": (float((right - left).max()), "the widest row of the outline"),
            "length": (max(height, across), "the outline's overall extent along its long axis, " + ("bottom to top" if height >= across else "leftmost to rightmost point"))}


def outline_scale(known, rows, left, right):
    dimension = "width" if known["dimension"] == "diameter" else known["dimension"]
    pixels, measured_as = spans_of(rows, left, right)[dimension]
    return known["metres"] / pixels, {"dimension": known["dimension"], "measured_as": measured_as, "pixels": round(pixels, 1)}


def framed(view_mask, scale):
    rows, left, right = row_extents(view_mask)
    if len(rows) < LEAST_ROWS:
        raise ValueError("the segmented object is fewer than 8 rows tall; crop it more tightly or use a larger photograph")
    bottom = float(rows.max() + 1)
    centre = float((left.min() + right.max()) / 2.0)
    return {"rows": rows, "left": left, "right": right, "bottom": bottom, "centre": centre, "scale": scale}


def to_metres(frame, points):
    points = numpy.asarray(points, dtype=float)
    return numpy.stack([(points[:, 0] - frame["centre"]) * frame["scale"], (frame["bottom"] - points[:, 1]) * frame["scale"]], axis=1)


def outline_view(photo, crop, mask, view, known, most, matrix):
    straight = upright(mask, photo, matrix)
    rows, left, right = row_extents(straight["mask"])
    if len(rows) < LEAST_ROWS:
        raise ValueError(f"no object was found in the crop of {view['image']}; check the crop box")
    scale, scaled_by = outline_scale(known, rows, left, right)
    frame = framed(straight["mask"], scale)
    boundary = traced_boundary(straight["mask"])
    outline_px, tolerance = closed_outline(boundary, most)
    canvas = Canvas(photo, crop)
    canvas.tint(mask)
    canvas.box(crop)
    inverse = numpy.linalg.inv(straight["matrix"])
    canvas.line(applied(inverse, outline_px), RED, 1.0, closed=True)
    canvas.stamp(applied(inverse, outline_px), GREEN, 2.0)
    widths = (frame["right"] - frame["left"])
    halves = (frame["centre"] - frame["left"], frame["right"] - frame["centre"])
    asymmetry = float(numpy.median(numpy.abs(halves[0] - halves[1]) / numpy.maximum(widths, 1.0)))
    confidence = {"axis_tilt_deg": 0.0, "asymmetry": round(asymmetry, 4), "occluded_share": 0.0, "edge_noise": round(float(edge_noise(widths)), 4), "coverage": 1.0}
    return {"frame": frame, "straight": straight, "outline_m": to_metres(frame, outline_px), "tolerance_px": tolerance, "canvas": canvas,
            "confidence": confidence, "scale": scale, "height_m": (frame["rows"].max() - frame["rows"].min() + 1) * scale,
            "width_m": float(widths.max()) * scale, "length_m": spans_of(frame["rows"], frame["left"], frame["right"])["length"][0] * scale, "scaled_by": scaled_by}


def edge_noise(widths):
    if len(widths) < 5:
        return 0.0
    second = numpy.abs(widths[2:] - 2.0 * widths[1:-1] + widths[:-2])
    return float(numpy.median(second) / max(float(numpy.median(widths)), 1.0))


def extents_at(frame, shares):
    rows, left, right = frame["rows"], frame["left"], frame["right"]
    top, bottom = float(rows.min()), frame["bottom"]
    centres = bottom - shares * (bottom - top) - 0.5
    lows = numpy.interp(centres, rows, left)
    highs = numpy.interp(centres, rows, right)
    return (lows - frame["centre"]) * frame["scale"], (highs - frame["centre"]) * frame["scale"]


def station_shares(count):
    return numpy.linspace(0.0, 1.0, count)


def outline_stations(front, side, count, facing):
    shares = station_shares(count)
    height = front["height_m"]
    x_left, x_right = extents_at(front["frame"], shares)
    z = shares * height
    if side is None:
        return [[round(float(a), 5), round(float(b), 5), round(float(c), 5)] for a, b, c in zip(z, x_left, x_right)], None
    near, far = extents_at(side["frame"], shares)
    y_front, y_back = (near, far) if facing == "left" else (-far, -near)
    stations = [[round(float(v), 5) for v in row] for row in zip(z, x_left, x_right, y_front, y_back)]
    sections = [{"z": row[0], "centre": [round((row[1] + row[2]) / 2.0, 5), round((row[3] + row[4]) / 2.0, 5)],
                 "width": round(row[2] - row[1], 5), "depth": round(row[4] - row[3], 5)} for row in stations]
    return stations, sections


def revolve_profile(stations):
    radii = [max(0.0, (row[2] - row[1]) / 2.0) for row in stations]
    return [[0.0, 0.0]] + [[round(r, 5), row[0]] for r, row in zip(radii, stations)] + [[0.0, stations[-1][0]]]


def side_agreement(front, side):
    if side is None:
        return None
    spread = abs(front["height_m"] - side["height_m"]) / max(front["height_m"], 1e-9)
    note = "the two views agree on the height" if spread <= SIDE_HEIGHT_SPREAD else "the front and side views disagree on the height by more than 5 %: check both known sizes and that both photographs show the whole object"
    return {"front_height_m": round(front["height_m"], 4), "side_height_m": round(side["height_m"], 4), "height_spread": round(spread, 4), "note": note}


def outline_result(measured, stations_count, facing):
    front = measured[0]
    side = measured[1] if len(measured) > 1 else None
    outline = [[round(float(x), 5), round(float(z), 5)] for x, z in front["outline_m"]]
    stations, sections = outline_stations(front, side, stations_count, facing)
    result = {"outline": outline, "extrude_outline": {"outline": outline, "plane": "x right, z up, origin at the bottom centre of the object"},
              "stations": stations, "lathe": {"profile": revolve_profile(stations)},
              "height_m": round(front["height_m"], 4), "width_m": round(front["width_m"], 4), "length_m": round(front["length_m"], 4), "scaled_by": front["scaled_by"], "points": len(outline),
              "simplified_within_px": round(front["tolerance_px"], 2), "views": side_agreement(front, side)}
    if side is not None:
        result["sections"] = sections
        result["depth_m"] = round(max(s["depth"] for s in sections), 4)
    return result
