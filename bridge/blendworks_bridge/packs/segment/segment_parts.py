import re

import numpy

from .limits_segment import LEAST_PART_SCORE
from .segment_regions import box_of, holes, pieces

PART_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_\-]*$")


def part_reason(count, found_holes, score):
    if count == 0:
        return "the points select nothing"
    if count > 1:
        return f"the mask breaks into {count} pieces: the part likely shares its material and colour with its neighbours; give a box per part, negative points on the neighbours, or split it by geometry"
    if found_holes:
        return f"the mask has {len(found_holes)} holes: speckle on a shiny or same-coloured surface; add points, or split it by geometry"
    if score < LEAST_PART_SCORE:
        return f"the model's score {score:.3f} is below {LEAST_PART_SCORE}: the part does not stand out from its neighbour (same material); give a box or negative points"
    return None


def judged_part(part, mask, score, inside):
    labels, kept, areas = pieces(mask)
    clean = numpy.isin(labels, kept) if kept else numpy.zeros_like(mask)
    found_holes = holes(clean) if kept else []
    reason = part_reason(len(kept), found_holes, score)
    pixels = int(clean.sum())
    outside = float((clean & ~inside).sum() / pixels) if pixels else 0.0
    summary = {"name": part["name"], "accepted": reason is None, "score": round(score, 4), "pieces": len(kept), "holes": len(found_holes),
               "pixels": pixels, "box": box_of(clean), "outside_object_share": round(outside, 4)}
    if reason is not None:
        summary["reason"] = reason
    return summary, clean
