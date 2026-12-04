import numpy

from .limits_segment import BAND_STEPS, CROPPED_CONFIDENCE, LOW_AGREEMENT, SOFT_BAND, SOFT_EDGE_PIXELS
from .segment_regions import dilated, holes, iou, touching_sides


def outline_length(points):
    return float(numpy.linalg.norm(numpy.roll(points, -1, axis=0) - points, axis=1).sum())


def grown(mask, steps):
    for _ in range(steps):
        mask = dilated(mask)
    return mask


def soft_edge_width(matte, mask, points):
    band = grown(mask, BAND_STEPS) & grown(~mask, BAND_STEPS)
    soft = band & (matte > SOFT_BAND[0]) & (matte < SOFT_BAND[1])
    return float(soft.sum() / max(1.0, outline_length(points)))


def quality(matte, mask, prompted, everything, fragments, points, refinement):
    agreement = iou(everything, prompted)
    sides = touching_sides(mask)
    width = soft_edge_width(matte, mask, points)
    found_holes = holes(mask)
    fragment_share = float(sum(item["pixels"] for item in fragments) / max(1, everything.sum()))
    factors = {"agreement": round(agreement, 4), "kept_share": round(1.0 - fragment_share, 4), "snapped_share": refinement["snapped_share"],
               "frame": CROPPED_CONFIDENCE if sides else 1.0}
    flags = []
    if sides:
        flags.append("cropped")
    if agreement < LOW_AGREEMENT:
        flags.append("low_agreement")
    if fragments:
        flags.append("fragments")
    if found_holes:
        flags.append("holes")
    if width > SOFT_EDGE_PIXELS:
        flags.append("soft_edges")
    report = {"agreement_iou": factors["agreement"], "edge_width_px": round(width, 3), "edge_refinement": refinement, "holes": found_holes,
              "touches_frame": sides, "fragments": fragments, "fragment_share": round(fragment_share, 4), "flags": flags,
              "confidence_factors": factors}
    return round(float(numpy.prod(list(factors.values()))), 4), report
