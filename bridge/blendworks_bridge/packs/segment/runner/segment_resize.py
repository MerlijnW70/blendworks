import numpy

MEAN = numpy.array([0.485, 0.456, 0.406], numpy.float32)
STD = numpy.array([0.229, 0.224, 0.225], numpy.float32)
DEEPEST_GRID = 256


def axis_weights(source, target):
    position = (numpy.arange(target, dtype=numpy.float64) + 0.5) * (source / target) - 0.5
    position = numpy.clip(position, 0.0, source - 1)
    low = numpy.floor(position).astype(numpy.int64)
    high = numpy.minimum(low + 1, source - 1)
    return low, high, (position - low).astype(numpy.float32)


def resized(image, height, width):
    low, high, share = axis_weights(image.shape[0], height)
    shape = (-1,) + (1,) * (image.ndim - 1)
    rows = image[low] * (1 - share).reshape(shape) + image[high] * share.reshape(shape)
    low, high, share = axis_weights(image.shape[1], width)
    shape = (1, -1) + (1,) * (image.ndim - 2)
    return rows[:, low] * (1 - share).reshape(shape) + rows[:, high] * share.reshape(shape)


def network_input(rgb, side):
    scaled = resized(rgb.astype(numpy.float32) / 255.0, side, side)
    return numpy.ascontiguousarray(((scaled - MEAN) / STD).transpose(2, 0, 1)[None], dtype=numpy.float32)


def box_of(mask):
    rows = numpy.flatnonzero(mask.any(axis=1))
    columns = numpy.flatnonzero(mask.any(axis=0))
    if rows.size == 0:
        return None
    return [float(columns[0]), float(rows[0]), float(columns[-1] + 1), float(rows[-1] + 1)]


def eroded(mask):
    inner = mask.copy()
    inner[1:] &= mask[:-1]
    inner[:-1] &= mask[1:]
    inner[:, 1:] &= mask[:, :-1]
    inner[:, :-1] &= mask[:, 1:]
    inner[0] = inner[-1] = False
    inner[:, 0] = inner[:, -1] = False
    return inner


def deepest_point(mask):
    height, width = mask.shape
    scale = DEEPEST_GRID / max(height, width)
    small = resized(mask.astype(numpy.float32), max(1, round(height * scale)), max(1, round(width * scale))) > 0.5
    if not small.any():
        return None
    while True:
        inner = eroded(small)
        if not inner.any():
            break
        small = inner
    rows, columns = numpy.nonzero(small)
    middle = len(rows) // 2
    return [(float(columns[middle]) + 0.5) / scale, (float(rows[middle]) + 0.5) / scale]
