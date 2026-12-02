import numpy

ANALYSIS_WIDTH = 480
WINDOW = 16
DARK_LIGHTNESS = 10.0
L_BINS = numpy.linspace(0.0, 100.0, 11)
AB_BINS = numpy.linspace(-60.0, 60.0, 13)
WHITE_D65 = numpy.array([0.95047, 1.0, 1.08883])
SRGB_TO_XYZ = numpy.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
METRICS = ("local_contrast", "detail_energy", "dark_fraction", "mean_lightness", "mean_chroma")
BOUND_RATIO = 1.5


def linear_from_srgb(encoded):
    encoded = numpy.clip(encoded, 0.0, 1.0)
    return numpy.where(encoded <= 0.04045, encoded / 12.92, ((encoded + 0.055) / 1.055) ** 2.4)


def lab_from_srgb(encoded):
    xyz = linear_from_srgb(encoded) @ SRGB_TO_XYZ.T / WHITE_D65
    cube = numpy.where(xyz > (6.0 / 29.0) ** 3, numpy.cbrt(xyz), xyz / (3.0 * (6.0 / 29.0) ** 2) + 4.0 / 29.0)
    lightness = 116.0 * cube[..., 1] - 16.0
    a = 500.0 * (cube[..., 0] - cube[..., 1])
    b = 200.0 * (cube[..., 1] - cube[..., 2])
    return numpy.stack([lightness, a, b], axis=-1)


def lab_histogram(lab):
    flat = lab.reshape(-1, 3)
    clipped = numpy.column_stack([numpy.clip(flat[:, 0], 0.0, 99.999), numpy.clip(flat[:, 1], -59.999, 59.999), numpy.clip(flat[:, 2], -59.999, 59.999)])
    counts, _ = numpy.histogramdd(clipped, bins=(L_BINS, AB_BINS, AB_BINS))
    return counts / max(1.0, counts.sum())


def histogram_distance(first, second):
    overlap = numpy.sqrt(numpy.ravel(first).astype(float) * numpy.ravel(second).astype(float)).sum()
    return float(numpy.sqrt(max(0.0, 1.0 - overlap)))


def window_deviation(lightness):
    rows = lightness.shape[0] // WINDOW
    columns = lightness.shape[1] // WINDOW
    tiles = lightness[:rows * WINDOW, :columns * WINDOW].reshape(rows, WINDOW, columns, WINDOW)
    return float(tiles.std(axis=(1, 3)).mean())


def laplacian_ratio(lightness):
    laplacian = (lightness[1:-1, :-2] + lightness[1:-1, 2:] + lightness[:-2, 1:-1] + lightness[2:, 1:-1] - 4.0 * lightness[1:-1, 1:-1])
    variance = float(lightness.var())
    if variance <= 1e-9:
        return 0.0
    return float((laplacian ** 2).mean() / variance)


def measures(encoded):
    lab = lab_from_srgb(encoded)
    lightness = lab[..., 0]
    chroma = numpy.hypot(lab[..., 1], lab[..., 2])
    values = {
        "local_contrast": window_deviation(lightness),
        "detail_energy": laplacian_ratio(lightness),
        "dark_fraction": float((lightness < DARK_LIGHTNESS).mean()),
        "mean_lightness": float(lightness.mean()),
        "mean_chroma": float(chroma.mean()),
    }
    return {key: round(value, 5) for key, value in values.items()}, lab_histogram(lab)


def metric_bounds(values):
    low, high = min(values), max(values)
    return [round(low / BOUND_RATIO, 5), round(high * BOUND_RATIO, 5)]


def derived_bounds(references):
    histograms = [reference["histogram"] for reference in references]
    spread = [histogram_distance(histograms[i], histograms[j]) for i in range(len(histograms)) for j in range(i + 1, len(histograms))]
    return {"bound_ratio": BOUND_RATIO, "histogram_distance": round(max(spread) if spread else 0.0, 5),
            "metrics": {metric: metric_bounds([reference["measures"][metric] for reference in references]) for metric in METRICS}}


def judged(values, histogram, bounds, references):
    nearest = min(histogram_distance(histogram, reference["histogram"]) for reference in references)
    checks = {"histogram_distance": {"value": round(nearest, 5), "bound": [0.0, bounds["histogram_distance"]], "ok": nearest <= bounds["histogram_distance"]}}
    for metric, (low, high) in bounds["metrics"].items():
        checks[metric] = {"value": values[metric], "bound": [low, high], "ok": low <= values[metric] <= high}
    return checks
