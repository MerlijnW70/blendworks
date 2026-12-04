import numpy

from .measure_native import distance_field

THIRDS = ({"name": "bottom", "from": 0.0, "to": 1.0 / 3.0}, {"name": "middle", "from": 1.0 / 3.0, "to": 2.0 / 3.0}, {"name": "top", "from": 2.0 / 3.0, "to": 1.0})
TOO_WIDE = numpy.array([0.95, 0.15, 0.1])
TOO_NARROW = numpy.array([0.1, 0.35, 1.0])
SHARED = numpy.array([0.55, 0.85, 0.55])
BAND_LINE = numpy.array([1.0, 0.8, 0.0])
MARGIN = 12


def boundary(mask):
    inner = mask.copy()
    inner[1:, :] &= mask[:-1, :]
    inner[:-1, :] &= mask[1:, :]
    inner[:, 1:] &= mask[:, :-1]
    inner[:, :-1] &= mask[:, 1:]
    return mask & ~inner


def distance_to(edge):
    if not edge.any():
        return numpy.full(edge.shape, numpy.inf)
    return distance_field(~edge)


def photo_rows(photo):
    rows = numpy.flatnonzero(photo.any(axis=1))
    return int(rows.min()), int(rows.max()) + 1


def band_rows(photo, region):
    top, bottom = photo_rows(photo)
    height = bottom - top
    return int(round(bottom - region["to"] * height)), int(round(bottom - region["from"] * height))


def part_rows(mask):
    rows = numpy.flatnonzero(mask.any(axis=1))
    if not len(rows):
        return None
    return int(rows.min()), int(rows.max()) + 1


def scored_band(photo, model, low, high, fields, scale):
    p, m = photo[low:high], model[low:high]
    shared = int((p & m).sum())
    union = int((p | m).sum())
    to_photo, to_model = fields
    edges = numpy.concatenate([to_photo[low:high][boundary(model)[low:high]], to_model[low:high][boundary(photo)[low:high]]])
    edges = edges[numpy.isfinite(edges)]
    millimetres = scale * 1000.0
    widths = p.sum(axis=1)
    widths = widths[widths > 0]
    return {"iou": round(shared / union, 4) if union else None,
            "mean_mm": round(float(edges.mean()) * millimetres, 2) if len(edges) else None,
            "largest_mm": round(float(edges.max()) * millimetres, 2) if len(edges) else None,
            "too_wide_cm2": round(float((m & ~p).sum()) * scale * scale * 1e4, 2),
            "too_narrow_cm2": round(float((p & ~m).sum()) * scale * scale * 1e4, 2),
            "photo_width_mm": round(float(numpy.median(widths)) * millimetres, 1) if len(widths) else None,
            "rows": [low, high]}


def scores(photo, model, regions, part_masks, scale):
    fields = (distance_to(boundary(photo)), distance_to(boundary(model)))
    rows, columns = photo.shape
    overall = scored_band(photo, model, 0, rows, fields, scale)
    out = []
    for region in regions:
        if "part" in region:
            span = part_rows(part_masks[region["part"]])
            if span is None:
                out.append({"name": region["name"], "part": region["part"], "iou": None, "note": "the part covers no pixel in this view"})
                continue
            low, high = span
        else:
            low, high = band_rows(photo, region)
        scored = scored_band(photo, model, max(0, low), min(rows, high), fields, scale)
        out.append({"name": region["name"], **({"part": region["part"]} if "part" in region else {"from": region["from"], "to": region["to"]}), **scored})
    return overall, out


def thinnest(regions):
    sized = [region for region in regions if region.get("photo_width_mm")]
    return min(sized, key=lambda region: region["photo_width_mm"])["name"] if sized else None


def difference_image(grey, photo, model, regions):
    pixels = numpy.repeat((0.2 + 0.55 * grey)[:, :, None], 3, axis=2)
    pixels[photo & model] = pixels[photo & model] * 0.5 + SHARED * 0.5
    pixels[model & ~photo] = TOO_WIDE
    pixels[photo & ~model] = TOO_NARROW
    for region in regions:
        for row in region.get("rows", []):
            if 0 <= row < pixels.shape[0]:
                pixels[row, ::3] = BAND_LINE
    rows, columns = numpy.nonzero(photo | model)
    y0, y1 = max(0, rows.min() - MARGIN), min(pixels.shape[0], rows.max() + MARGIN)
    x0, x1 = max(0, columns.min() - MARGIN), min(pixels.shape[1], columns.max() + MARGIN)
    return pixels[y0:y1, x0:x1]
