import numpy

ONE_SIDED = 0.12
RANSAC_TRIES = 400
REFINES = 4


def frame(start, end):
    start, end = numpy.asarray(start, dtype=float), numpy.asarray(end, dtype=float)
    length = float(numpy.hypot(*(end - start)))
    if length < 2.0:
        raise ValueError("the two axis points must lie at least 2 px apart")
    along = (end - start) / length
    return start, end, length, along, numpy.array([-along[1], along[0]])


def sample(mask, points):
    rows, columns = mask.shape
    x = numpy.rint(points[..., 0]).astype(int)
    y = numpy.rint(points[..., 1]).astype(int)
    inside = (x >= 0) & (x < columns) & (y >= 0) & (y < rows)
    out = numpy.zeros(x.shape, dtype=bool)
    out[inside] = mask[y[inside], x[inside]]
    return out


def run_length(hits):
    blocked = ~hits
    first = numpy.where(blocked.any(axis=1), blocked.argmax(axis=1), hits.shape[1])
    return first.astype(float)


def walk(mask, start, end, reach=None):
    start, end, length, along, normal = frame(start, end)
    ts = numpy.arange(0.0, numpy.floor(length) + 1.0)
    centres = start[None, :] + along[None, :] * ts[:, None]
    reach = int(reach or max(8.0, 0.45 * length))
    steps = numpy.arange(1, reach + 1, dtype=float)
    left = centres[:, None, :] - normal[None, None, :] * steps[None, :, None]
    right = centres[:, None, :] + normal[None, None, :] * steps[None, :, None]
    on_axis = sample(mask, centres)
    return {
        "t": ts, "length": length, "start": start, "along": along, "normal": normal, "valid": on_axis,
        "left": run_length(sample(mask, left)) + 0.5, "right": run_length(sample(mask, right)) + 0.5,
    }


def robust_line(ts, offsets, tolerance, seed=0):
    rng = numpy.random.default_rng(seed)
    best, slope, intercept = -1, 0.0, float(numpy.median(offsets))
    span = ts.max() - ts.min()
    for _ in range(RANSAC_TRIES):
        i, j = rng.choice(len(ts), 2, replace=False)
        if abs(ts[i] - ts[j]) < 0.2 * span:
            continue
        k = (offsets[j] - offsets[i]) / (ts[j] - ts[i])
        c = offsets[i] - k * ts[i]
        count = int(numpy.sum(numpy.abs(offsets - (k * ts + c)) < tolerance))
        if count > best:
            best, slope, intercept = count, k, c
    keep = numpy.abs(offsets - (slope * ts + intercept)) < tolerance
    if keep.sum() > 10:
        slope, intercept = numpy.polyfit(ts[keep], offsets[keep], 1)
    return float(slope), float(intercept), float(keep.mean())


def refined_axis(mask, start, end):
    start, end = numpy.asarray(start, dtype=float), numpy.asarray(end, dtype=float)
    given = (start.copy(), end.copy())
    agreement = 0.0
    for _ in range(REFINES):
        walked = walk(mask, start, end)
        valid = walked["valid"]
        if valid.sum() < 12:
            raise ValueError("the axis points do not run along the part: fewer than 12 px of the axis lie on it")
        ts = walked["t"][valid]
        offsets = (walked["right"][valid] - walked["left"][valid]) / 2.0
        tolerance = max(1.5, 0.04 * float(numpy.median(walked["left"][valid] + walked["right"][valid])))
        slope, intercept, agreement = robust_line(ts, offsets, tolerance)
        normal = walked["normal"]
        start, end = start + normal * intercept, end + normal * (intercept + slope * walked["length"])
    shift = max(float(numpy.hypot(*(start - given[0]))), float(numpy.hypot(*(end - given[1])))) / float(numpy.hypot(*(given[1] - given[0])))
    return start, end, agreement, shift


def narrower_side(left, right):
    mean = (left + right) / 2.0
    disagree = numpy.abs(left - right) / numpy.maximum(mean, 1.0)
    one_sided = disagree > ONE_SIDED
    return numpy.where(one_sided, numpy.minimum(left, right), mean), one_sided, disagree


def median_filter(values, size):
    half = size // 2
    padded = numpy.pad(values, half, mode="edge")
    windows = numpy.lib.stride_tricks.sliding_window_view(padded, size)
    return numpy.median(windows, axis=1)


def gaussian(values, sigma):
    if sigma <= 0 or len(values) < 3:
        return values.copy()
    half = int(3 * sigma) + 1
    kernel = numpy.exp(-0.5 * (numpy.arange(-half, half + 1) / sigma) ** 2)
    kernel /= kernel.sum()
    return numpy.convolve(numpy.pad(values, half, mode="edge"), kernel, mode="valid")
