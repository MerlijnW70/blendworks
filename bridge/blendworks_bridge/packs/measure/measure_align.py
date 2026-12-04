import numpy

from .measure_silhouette import rasterized

COARSE_SIDE = 360
WORKING_SIDE = 900
COARSE_ANGLES = numpy.arange(-4.0, 4.01, 1.0)
FINE_ANGLES = numpy.arange(-0.75, 0.76, 0.25)
NEIGHBOURS = [(dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx]
MOST_CLIMB = 400


def reduced(mask, factor):
    if factor == 1:
        return mask
    rows, columns = (mask.shape[0] // factor) * factor, (mask.shape[1] // factor) * factor
    blocks = mask[:rows, :columns].reshape(rows // factor, factor, columns // factor, factor)
    return blocks.mean(axis=(1, 3)) > 0.5


def turned(triangles, degrees, centre):
    angle = numpy.radians(degrees)
    cos, sin = numpy.cos(angle), numpy.sin(angle)
    offset = triangles - centre
    return numpy.stack([centre[0] + cos * offset[..., 0] - sin * offset[..., 1], centre[1] + sin * offset[..., 0] + cos * offset[..., 1]], axis=-1)


def overlap(photo, rows, columns, shift):
    y, x = rows + shift[0], columns + shift[1]
    inside = (y >= 0) & (y < photo.shape[0]) & (x >= 0) & (x < photo.shape[1])
    return int(photo[y[inside], x[inside]].sum())


def iou_at(photo, photo_count, rows, columns, shift):
    shared = overlap(photo, rows, columns, shift)
    union = photo_count + len(rows) - shared
    return shared / union if union else 0.0


def climbed(photo, model, start):
    rows, columns = numpy.nonzero(model)
    count = int(photo.sum())
    best = (int(start[0]), int(start[1]))
    score = iou_at(photo, count, rows, columns, best)
    for _ in range(MOST_CLIMB):
        trials = [((best[0] + dy, best[1] + dx)) for dy, dx in NEIGHBOURS]
        scores = [iou_at(photo, count, rows, columns, trial) for trial in trials]
        top = int(numpy.argmax(scores))
        if scores[top] <= score:
            break
        best, score = trials[top], scores[top]
    return best, score


def centroid_shift(photo, model):
    if not model.any():
        return (0, 0)
    a = numpy.argwhere(photo).mean(axis=0)
    b = numpy.argwhere(model).mean(axis=0)
    return tuple(numpy.rint(a - b).astype(int))


def searched(photo, triangles, angles, centre, start=None, factor=1):
    best = None
    for degrees in angles:
        model = rasterized(turned(triangles, degrees, centre) / factor, photo.shape)
        first = centroid_shift(photo, model) if start is None else start
        shift, score = climbed(photo, model, first)
        if best is None or score > best[2]:
            best = (float(degrees), shift, score)
    return best


def factor_for(photo, side):
    return max(1, int(round(max(photo.shape) / side)))


def aligned(photo, triangles, rotate):
    centre = triangles.reshape(-1, 2).mean(axis=0)
    coarse = factor_for(photo, COARSE_SIDE)
    degrees, shift, _ = searched(reduced(photo, coarse), triangles, COARSE_ANGLES if rotate else [0.0], centre, factor=coarse)
    working = factor_for(photo, WORKING_SIDE)
    start = (round(shift[0] * coarse / working), round(shift[1] * coarse / working))
    degrees, shift, _ = searched(reduced(photo, working), triangles, degrees + FINE_ANGLES if rotate else [0.0], centre, start=start, factor=working)
    model = rasterized(turned(triangles, degrees, centre), photo.shape)
    shift, score = climbed(photo, model, (shift[0] * working, shift[1] * working))
    return {"degrees": float(degrees), "shift": shift, "iou": score, "centre": centre}


def placed(triangles, alignment):
    moved = turned(triangles, alignment["degrees"], alignment["centre"])
    return moved + numpy.array([alignment["shift"][1], alignment["shift"][0]], dtype=float)
