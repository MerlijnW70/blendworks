"""The reflected-light meter: a weighted log-average of zone luminances, each zone an unbiased mean of many path samples."""

import math

import numpy

from .camera_exposure import LOG_FLOOR, LUMINANCE, metering_weights

ZONES = (2, 4, 8)
MATRIX_SPAN = 2.0
CONVERGED_STOPS = 1.0 / 12.0
MOST_SAMPLES = 256
FAR_DEPTH = 1e9
DARK_BACKGROUND_RATIO = 0.01
SOURCES = {
    "key": "Reinhard, Stark, Shirley and Ferwerda 2002, Photographic tone reproduction for digital images: the log-average luminance as the key",
    "calibration": "ISO 2720:1974 reflected-light meter calibration constant K = 12.5 cd s m-2",
    "zones": "a zone mean of a path-traced image is an unbiased estimate of its luminance; pixels that drew no light pull a zone mean down only by their share, never to the log floor. two renders with independent seeds give each zone its Monte Carlo standard error; the finest zones (ZONES pixels square) whose weighted standard error and log bias (half the weighted squared relative error) stay under CONVERGED_STOPS with no zone dark are used, doubling the samples up to MOST_SAMPLES",
    "matrix": "zone log-luminances limited to MATRIX_SPAN stops about their median before averaging, so a sun or a black hole in the frame cannot carry the reading",
}


def zones(height, width, zone):
    rows = numpy.minimum(numpy.arange(height) // zone, max(1, height // zone) - 1) if height >= zone else numpy.zeros(height, dtype=int)
    columns = numpy.minimum(numpy.arange(width) // zone, max(1, width // zone) - 1) if width >= zone else numpy.zeros(width, dtype=int)
    count = int(columns.max()) + 1
    return (rows[:, None] * count + columns[None, :]), (int(rows.max()) + 1) * count


def zone_means(luminance, weights, zone):
    labels, count = zones(*luminance.shape, zone)
    labels = labels.ravel()
    pixels = numpy.maximum(numpy.bincount(labels, minlength=count).astype(float), 1.0)
    weight = numpy.bincount(labels, weights.ravel(), minlength=count)
    return numpy.bincount(labels, luminance.ravel(), minlength=count) / pixels, weight


def frame_coverage(rgba, depth, transparent, mode):
    rgba = numpy.asarray(rgba, dtype=numpy.float64)
    coverage = numpy.clip(rgba[..., 3], 0.0, 1.0) if transparent else numpy.ones(rgba.shape[:2], dtype=numpy.float64)
    if depth is None:
        return coverage
    is_fg = numpy.asarray(depth, dtype=numpy.float64) < FAR_DEPTH
    if not is_fg.any():
        return coverage
    if mode == "foreground":
        return numpy.where(is_fg, coverage, 0.0)
    luminance = numpy.maximum(rgba[..., :3] @ LUMINANCE, 0.0)
    fg_lum = float(numpy.median(luminance[is_fg]))
    if fg_lum <= LOG_FLOOR:
        return coverage
    dark_bg = (~is_fg) & (luminance <= max(LOG_FLOOR, fg_lum * DARK_BACKGROUND_RATIO))
    return numpy.where(dark_bg, 0.0, coverage)


def luminance_and_weights(rgb, mode, coverage):
    luminance = numpy.maximum(numpy.asarray(rgb, dtype=numpy.float64)[..., :3] @ LUMINANCE, 0.0)
    weights = metering_weights(luminance.shape[0], luminance.shape[1], mode)
    if coverage is not None:
        covered = weights * numpy.clip(numpy.asarray(coverage, dtype=numpy.float64), 0.0, 1.0)
        if covered.sum() > 0.0:
            weights = covered / covered.sum()
    return luminance, weights


def zone_key(passes, weights, mode, zone):
    found = [zone_means(luminance, weights, zone) for luminance in passes]
    weight = found[0][1]
    keep = weight > 0.0
    weight = weight[keep] / weight[keep].sum()
    means = numpy.array([mean[keep] for mean, _ in found])
    mean = means.mean(axis=0)
    error = means.std(axis=0, ddof=1) / math.sqrt(len(passes)) if len(passes) > 1 else numpy.zeros_like(mean)
    logs = numpy.log(LOG_FLOOR + mean)
    if mode == "matrix":
        middle = float(numpy.median(logs))
        logs = numpy.clip(logs, middle - MATRIX_SPAN * math.log(2.0), middle + MATRIX_SPAN * math.log(2.0))
    relative = error / numpy.maximum(mean, LOG_FLOOR)
    spread = math.sqrt(float(numpy.sum((weight * relative) ** 2)))
    bias = 0.5 * float(numpy.sum(weight * relative ** 2))
    dark = bool(numpy.any(mean <= 0.0))
    return float(numpy.exp(numpy.sum(weight * logs))), max(spread, bias) / math.log(2.0), dark, zone


def key(rgb, mode, coverage=None, others=()):
    luminance, weights = luminance_and_weights(rgb, mode, coverage)
    passes = [luminance] + [luminance_and_weights(other, mode, coverage)[0] for other in others]
    found = [zone_key(passes, weights, mode, zone) for zone in ZONES]
    return next((entry for entry in found if converged(entry[1], entry[2])), found[-1])


def converged(uncertainty, dark):
    return uncertainty <= CONVERGED_STOPS and not dark


def reading(render, mode, coverage_of, samples):
    while True:
        first, second = render(samples, 0), render(samples, 1)
        found, uncertainty, dark, zone = key(first[..., :3], mode, coverage_of(first), [second[..., :3]])
        if converged(uncertainty, dark) or samples >= MOST_SAMPLES:
            return found, {"samples": 2 * samples, "zone_pixels": zone, "uncertainty_stops": round(uncertainty, 4), "converged": converged(uncertainty, dark)}
        samples = min(2 * samples, MOST_SAMPLES)
