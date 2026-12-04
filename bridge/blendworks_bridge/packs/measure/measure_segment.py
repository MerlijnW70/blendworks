import numpy

from .measure_native import grid_cut, label_regions

PAD = 12
COMPONENTS = 5
CUT_ROUNDS = 5
SMOOTHNESS = 50.0
CERTAIN = 1e9
CLEAR_SEPARATION = 0.8
PLAIN_BORDER = 0.85
SMALL_HOLE = 0.05
LUMA = numpy.array([0.2126, 0.7152, 0.0722])
METHODS = ("auto", "cut", "dark", "light")
SEED_RADIUS = 2
LEAST_SEEDS = 50
PIECE_SHARE = 0.05
UNLIKE_SHARE = 0.3
GROW_COLOUR = 0.08


def window_of(shape, crop):
    height, width = shape[:2]
    x0, y0, x1, y1 = crop
    return max(0, x0 - PAD), max(0, y0 - PAD), min(width, x1 + PAD), min(height, y1 + PAD)


def otsu(values):
    counts, edges = numpy.histogram(values, bins=256, range=(0.0, 1.0))
    centres = (edges[:-1] + edges[1:]) / 2.0
    share = counts / max(counts.sum(), 1)
    below = numpy.cumsum(share)
    first = numpy.cumsum(share * centres)
    mean = first[-1]
    between = (mean * below - first) ** 2 / numpy.maximum(below * (1.0 - below), 1e-12)
    best = int(numpy.argmax(between))
    total = float(numpy.sum(share * (centres - mean) ** 2))
    return float(centres[best]), float(between[best] / total) if total > 0 else 0.0


def inside(shape, rect):
    rows, columns = shape
    x0, y0, x1, y1 = rect
    box = numpy.zeros((rows, columns), dtype=bool)
    box[y0:y1, x0:x1] = True
    if x0 == 0 and y0 == 0 and x1 == columns and y1 == rows:
        box[:2, :] = box[-2:, :] = box[:, :2] = box[:, -2:] = False
    return box


def border_share(mask, rect):
    x0, y0, x1, y1 = rect
    ring = numpy.concatenate([mask[y0, x0:x1], mask[y1 - 1, x0:x1], mask[y0:y1, x0], mask[y0:y1, x1 - 1]])
    return float(ring.mean())


def threshold(window, rect, method):
    gray = window @ LUMA
    level, separation = otsu(gray[rect[1]:rect[3], rect[0]:rect[2]].ravel())
    dark = gray < level
    if method == "auto":
        method = "dark" if border_share(dark, rect) < 0.5 else "light"
    mask = dark if method == "dark" else ~dark
    return mask & inside(gray.shape, rect), separation, 1.0 - border_share(mask, rect)


def fitted_mixture(colours, count=COMPONENTS, seed=0):
    rng = numpy.random.default_rng(seed)
    count = max(1, min(count, len(colours) // 20))
    centres = colours[rng.choice(len(colours), count, replace=False)]
    for _ in range(6):
        nearest = numpy.argmin(((colours[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2), axis=1)
        centres = numpy.array([colours[nearest == k].mean(axis=0) if numpy.any(nearest == k) else centres[k] for k in range(count)])
    return refit(colours, nearest, count)


def refit(colours, members, count):
    mixture = []
    for k in range(count):
        chosen = colours[members == k]
        if len(chosen) < 4:
            continue
        covariance = numpy.cov(chosen.T) + numpy.eye(3) * 1e-4
        mixture.append((len(chosen) / len(colours), chosen.mean(axis=0), numpy.linalg.inv(covariance), numpy.linalg.slogdet(covariance)[1]))
    return mixture


def component_costs(colours, mixture):
    costs = []
    for weight, mean, inverse, log_det in mixture:
        offset = colours - mean
        costs.append(-numpy.log(weight) + 0.5 * log_det + 0.5 * numpy.einsum("ij,jk,ik->i", offset, inverse, offset))
    return numpy.stack(costs, axis=1)


def cost_of(colours, mixture):
    costs = component_costs(colours, mixture)
    least = costs.min(axis=1)
    return least - numpy.log(numpy.exp(-(costs - least[:, None])).sum(axis=1))


def relearned(colours, mixture):
    members = numpy.argmin(component_costs(colours, mixture), axis=1)
    return refit(colours, members, len(mixture)) or mixture


def neighbour_weights(window):
    right = ((window[:, 1:] - window[:, :-1]) ** 2).sum(axis=2)
    down = ((window[1:, :] - window[:-1, :]) ** 2).sum(axis=2)
    beta = 1.0 / (2.0 * max(float(numpy.concatenate([right.ravel(), down.ravel()]).mean()), 1e-9))
    right_full = numpy.zeros(window.shape[:2])
    down_full = numpy.zeros(window.shape[:2])
    right_full[:, :-1] = SMOOTHNESS * numpy.exp(-beta * right)
    down_full[:-1, :] = SMOOTHNESS * numpy.exp(-beta * down)
    return right_full, down_full


def seeded(shape, guide, offset, box):
    seeds = numpy.zeros(shape, dtype=bool)
    if guide is None or len(guide) < 2:
        return seeds
    points = numpy.asarray(guide, dtype=float) - offset
    rows, columns = shape
    for a, b in zip(points, points[1:]):
        for t in numpy.linspace(0.0, 1.0, max(2, int(numpy.hypot(*(b - a)) * 2.0))):
            x, y = a + (b - a) * t
            seeds[max(0, int(y) - SEED_RADIUS):min(rows, int(y) + SEED_RADIUS + 1), max(0, int(x) - SEED_RADIUS):min(columns, int(x) + SEED_RADIUS + 1)] = True
    return seeds & box


def unlike_background(colours, foreground, back):
    inside_box = numpy.flatnonzero(foreground)
    costs = cost_of(colours[inside_box], back)
    chosen = inside_box[costs >= numpy.quantile(costs, 1.0 - UNLIKE_SHARE)]
    picked = numpy.zeros(len(colours), dtype=bool)
    picked[chosen] = True
    return picked


def cut(window, rect, seeds):
    box = inside(window.shape[:2], rect)
    colours = window.reshape(-1, 3)
    known_background = ~box.ravel()
    if known_background.sum() < 20:
        known_background = ~inside(window.shape[:2], (rect[0] + 3, rect[1] + 3, rect[2] - 3, rect[3] - 3)).ravel()
    foreground = box.ravel() & ~known_background
    if seeds.sum() >= LEAST_SEEDS:
        fore = fitted_mixture(colours[seeds.ravel()], seed=1)
        back = fitted_mixture(colours[~seeds.ravel()], seed=2)
    else:
        back = fitted_mixture(colours[known_background], seed=2)
        fore = fitted_mixture(colours[unlike_background(colours, foreground, back)], seed=1)
    right, down = neighbour_weights(window)
    mask = foreground.reshape(box.shape)
    for _ in range(CUT_ROUNDS):
        terminal = (cost_of(colours, back) - cost_of(colours, fore)).reshape(box.shape)
        terminal[known_background.reshape(box.shape)] = -CERTAIN
        mask = grid_cut(terminal, right, down)
        if mask.sum() < 20 or (~mask).sum() < 20:
            break
        fore = relearned(colours[mask.ravel()], fore)
        back = relearned(colours[~mask.ravel()], back)
    return mask


def disk(radius):
    span = numpy.arange(-radius, radius + 1)
    return [(dy, dx) for dy in span for dx in span if dy * dy + dx * dx <= radius * radius]


def shifted_any(mask, offsets):
    out = numpy.zeros_like(mask)
    rows, columns = mask.shape
    for dy, dx in offsets:
        out[max(0, dy):rows + min(0, dy), max(0, dx):columns + min(0, dx)] |= mask[max(0, -dy):rows + min(0, -dy), max(0, -dx):columns + min(0, -dx)]
    return out


def opened(mask, radius):
    offsets = disk(radius)
    return shifted_any(~shifted_any(~mask, offsets), offsets)


def closed(mask, radius):
    offsets = disk(radius)
    return ~shifted_any(~shifted_any(mask, offsets), offsets)


def largest(mask, seeds=None):
    labels, count = label_regions(mask, diagonal=True)
    if count < 1:
        return mask
    sizes = numpy.bincount(labels.ravel(), minlength=count + 1)
    sizes[0] = 0
    if seeds is None or not seeds.any():
        return labels == int(numpy.argmax(sizes))
    touched = numpy.unique(labels[seeds & mask])
    touched = touched[(touched > 0) & (sizes[touched] >= PIECE_SHARE * sizes[touched].sum())] if len(touched) else touched
    if not len(touched):
        return labels == int(numpy.argmax(sizes))
    return numpy.isin(labels, touched)


def filled(mask, most_share=SMALL_HOLE):
    labels, count = label_regions(~mask, diagonal=False)
    if count < 1:
        return mask, 0
    edge = numpy.unique(numpy.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    sizes = numpy.bincount(labels.ravel(), minlength=count + 1)
    small = sizes <= most_share * max(int(mask.sum()), 1)
    small[edge] = False
    small[0] = False
    return mask | small[labels], int(small.sum())


def grown(window, at, box):
    rows, columns = window.shape[:2]
    x, y = int(at[0]), int(at[1])
    if not (0 <= x < columns and 0 <= y < rows):
        return numpy.zeros((rows, columns), dtype=bool)
    patch = window[max(0, y - 2):y + 3, max(0, x - 2):x + 3].reshape(-1, 3)
    similar = (numpy.linalg.norm(window - numpy.median(patch, axis=0), axis=2) < GROW_COLOUR) & box
    labels, _ = label_regions(similar, diagonal=False)
    return (labels == labels[y, x]) & similar


def segment(photo, crop, method="auto", guide=None, point=None):
    if method not in METHODS:
        raise ValueError(f"segmentation must be one of {', '.join(METHODS)}")
    wx0, wy0, wx1, wy1 = window_of(photo.shape, crop)
    window = photo[wy0:wy1, wx0:wx1]
    rect = (crop[0] - wx0, crop[1] - wy0, crop[2] - wx0, crop[3] - wy0)
    report = {}
    seeds = seeded(window.shape[:2], guide, numpy.array([wx0, wy0]), inside(window.shape[:2], rect))
    if point is not None:
        seeds |= grown(window, (point[0] - wx0, point[1] - wy0), inside(window.shape[:2], rect))
    if method in ("auto", "dark", "light"):
        mask, separation, plain = threshold(window, rect, method)
        report.update(separation=round(separation, 3), plain_border=round(plain, 3))
        chosen = method if method != "auto" else "threshold" if separation >= CLEAR_SEPARATION and plain >= PLAIN_BORDER else "cut"
    else:
        chosen = "cut"
    if chosen == "cut":
        mask = cut(window, rect, seeds)
    mask = closed(opened(mask, 2), 2)
    mask = largest(mask, seeds)
    mask, holes = filled(mask)
    full = numpy.zeros(photo.shape[:2], dtype=bool)
    full[wy0:wy1, wx0:wx1] = mask
    report.update(method=chosen, holes_filled=holes, pixels=int(mask.sum()))
    return full, report
