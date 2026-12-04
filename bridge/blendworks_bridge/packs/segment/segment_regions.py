import numpy

from .limits_segment import LEAST_REGION_PIXELS, LEAST_REGION_SHARE
from .segment_native import label_regions


def least_area(total):
    return max(LEAST_REGION_PIXELS, LEAST_REGION_SHARE * total)


def areas_of(labels, count):
    return numpy.bincount(labels.ravel(), minlength=count + 1)[1:]


def components(mask):
    labels, count = label_regions(mask, diagonal=True)
    return labels, areas_of(labels, count)


def box_of(mask):
    rows = numpy.flatnonzero(mask.any(axis=1))
    columns = numpy.flatnonzero(mask.any(axis=0))
    if rows.size == 0:
        return None
    return [int(columns[0]), int(rows[0]), int(columns[-1] + 1), int(rows[-1] + 1)]


def hole_masks(mask):
    labels, count = label_regions(~mask, diagonal=False)
    areas = areas_of(labels, count)
    border = set(numpy.unique(numpy.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])).tolist())
    least = least_area(int(mask.sum()))
    return [labels == label for label in range(1, count + 1) if label not in border and areas[label - 1] >= least]


def holes(mask):
    return [{"pixels": int(hole.sum()), "box": box_of(hole)} for hole in hole_masks(mask)]


def pieces(mask):
    labels, areas = components(mask)
    least = least_area(int(mask.sum()))
    kept = [index + 1 for index in numpy.argsort(-areas) if areas[index] >= least]
    return labels, kept, areas


def touching_sides(mask):
    sides = {"top": mask[0].any(), "bottom": mask[-1].any(), "left": mask[:, 0].any(), "right": mask[:, -1].any()}
    return [side for side, touched in sides.items() if touched]


def dilated(mask):
    grown = mask.copy()
    grown[1:] |= mask[:-1]
    grown[:-1] |= mask[1:]
    grown[:, 1:] |= mask[:, :-1]
    grown[:, :-1] |= mask[:, 1:]
    return grown


def iou(first, second):
    union = numpy.logical_or(first, second).sum()
    return float(numpy.logical_and(first, second).sum() / union) if union else 0.0
