import time

import numpy

from .limits_segment import (INK_BINS, LEAST_FILL_SHARE, LEAST_INK_CONTRAST, LEAST_THIN_SHARE, LINE_CLOSING_STEPS, MOST_INK_SHARE, THICK_STROKE_STEPS)
from .segment_native import label_regions
from .segment_regions import dilated, iou

LINE_MODE = "line_drawing"
PHOTO_MODE = "photo"


def grown(mask, steps):
    for _ in range(steps):
        mask = dilated(mask)
    return mask


def shrunk(mask, steps):
    return ~grown(~mask, steps)


def frame_of(shape, box):
    height, width = shape
    if not box:
        return 0, 0, width, height
    x0, y0, x1, y1 = box
    return max(0, int(x0)), max(0, int(y0)), min(width, int(numpy.ceil(x1))), min(height, int(numpy.ceil(y1)))


def inside_frame(shape, frame):
    x0, y0, x1, y1 = frame
    inside = numpy.zeros(shape, dtype=bool)
    inside[y0:y1, x0:x1] = True
    return inside


def paper_colour(rgb, frame):
    x0, y0, x1, y1 = frame
    ring = numpy.concatenate([rgb[y0, x0:x1], rgb[y1 - 1, x0:x1], rgb[y0:y1, x0], rgb[y0:y1, x1 - 1]])
    return numpy.median(ring, axis=0)


def split_level(values):
    counts, edges = numpy.histogram(values, bins=INK_BINS, range=(0.0, float(values.max()) + 1e-6))
    centres = (edges[:-1] + edges[1:]) / 2.0
    below = numpy.cumsum(counts)
    above = below[-1] - below
    weighted = numpy.cumsum(counts * centres)
    mean_below = weighted / numpy.maximum(below, 1)
    mean_above = (weighted[-1] - weighted) / numpy.maximum(above, 1)
    return float(centres[int(numpy.argmax(below * above * (mean_below - mean_above) ** 2))])


def ink_of(rgb, frame, inside):
    distance = numpy.linalg.norm(rgb[:, :, :3] - paper_colour(rgb[:, :, :3], frame), axis=2)
    level = max(LEAST_INK_CONTRAST, split_level(distance[inside]))
    return (distance > level) & inside


def filled_from_border(ink, inside, steps):
    free = ~grown(ink, steps) | ~inside
    labels, _ = label_regions(free, diagonal=False)
    border = numpy.unique(numpy.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    background = numpy.isin(labels, border[border > 0])
    return shrunk(~background, steps) & inside, labels, background


def measures(ink, inside, closed):
    ink_pixels = max(int(ink.sum()), 1)
    thin = 1.0 - float(shrunk(ink, THICK_STROKE_STEPS).sum()) / ink_pixels
    fill = 1.0 - float((ink & closed).sum()) / max(int(closed.sum()), 1)
    return {"ink_share": round(float(ink.sum()) / max(int(inside.sum()), 1), 4), "edge_density": round(thin, 4), "fill_share": round(fill, 4)}


def is_line_drawing(found):
    return found["ink_share"] <= MOST_INK_SHARE and found["edge_density"] >= LEAST_THIN_SHARE and found["fill_share"] >= LEAST_FILL_SHARE


def point_mask(shape, points):
    mask = numpy.zeros(shape, dtype=bool)
    for x, y in points:
        mask[min(max(int(y), 0), shape[0] - 1), min(max(int(x), 0), shape[1] - 1)] = True
    return mask


def cells_at(labels, background, points):
    picked = numpy.unique(labels[point_mask(labels.shape, points)])
    picked = picked[picked > 0]
    return numpy.isin(labels, picked) & ~background


def components_at(closed, points):
    labels, _ = label_regions(closed, diagonal=True)
    picked = numpy.unique(labels[point_mask(closed.shape, points)])
    return numpy.isin(labels, picked[picked > 0])


def prompted_of(closed, hint):
    prompted = components_at(closed, hint["points"]) if hint.get("points") else closed
    return prompted & ~components_at(closed, hint["negative"]) if hint.get("negative") else prompted


def part_mask(closed, labels, background, part):
    cells = cells_at(labels, background, part["points"])
    if part["negative"]:
        cells &= ~cells_at(labels, background, part["negative"])
    return grown(cells, LINE_CLOSING_STEPS) & closed


def line_segmentation(rgb, hint, parts):
    began = time.perf_counter()
    frame = frame_of(rgb.shape[:2], hint.get("box"))
    inside = inside_frame(rgb.shape[:2], frame)
    ink = ink_of(rgb, frame, inside)
    closed, labels, background = filled_from_border(ink, inside, LINE_CLOSING_STEPS)
    found = measures(ink, inside, closed)
    if not is_line_drawing(found):
        return None, {"mode": PHOTO_MODE, **found}
    wider, _, _ = filled_from_border(ink, inside, 2 * LINE_CLOSING_STEPS)
    agreement = iou(closed, wider)
    part_masks = [part_mask(closed, labels, background, part) for part in parts]
    result = {"provider": "line fill: outline closed and background filled from the border", "object_score": agreement, "object_prompt": hint,
              "part_scores": [1.0 if mask.any() else 0.0 for mask in part_masks], "seconds": round(time.perf_counter() - began, 3), "isolation": "no model runs"}
    report = {"mode": LINE_MODE, **found, "closing_px": LINE_CLOSING_STEPS, "agreement_with_wider_closing": round(agreement, 4)}
    return (result, closed.astype(numpy.float32), prompted_of(closed, hint), part_masks, agreement), report
