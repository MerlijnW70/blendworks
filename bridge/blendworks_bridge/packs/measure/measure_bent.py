import numpy

from .measure_native import distance_field
from .measure_turned import tilt_of
from .measure_walk import gaussian, median_filter, sample

STEP = 1.5
FUSED = 1.35
PULL = 0.25
LEAST_REACH = 6.0
LOST_STEPS = 6
SETTLE_STEPS = 8
OUTPUT_POINTS = 64
STALL_STEPS = 12


def runs_across(mask, centre, normal, reach):
    offsets = numpy.arange(-reach, reach + 1.0)
    hits = sample(mask, centre[None, :] + normal[None, :] * offsets[:, None])
    if not hits.any():
        return None
    nearest = int(numpy.argmin(numpy.where(hits, numpy.abs(offsets), numpy.inf)))
    low = nearest
    while low > 0 and hits[low - 1]:
        low -= 1
    high = nearest
    while high < len(hits) - 1 and hits[high + 1]:
        high += 1
    return offsets[low] - 0.5, offsets[high] + 0.5


def centre_offset(edges, reference):
    low, high = edges
    width = high - low
    if reference is None or width <= FUSED * 2.0 * reference:
        return (low + high) / 2.0, width / 2.0, False
    candidates = numpy.array([low + reference, high - reference])
    return float(candidates[numpy.argmin(numpy.abs(candidates))]), reference, True


def next_target(position, guide, index, reach):
    while index < len(guide) - 1:
        towards = guide[index] - position
        if numpy.hypot(*towards) > reach:
            break
        index += 1
    return index


def tracked(mask, guide):
    guide = numpy.asarray(guide, dtype=float)
    position = guide[0].copy()
    direction = guide[1] - guide[0]
    direction /= numpy.linalg.norm(direction)
    index, lost, reference = 1, 0, None
    closest, stalled = numpy.inf, 0
    widths, centres, radii, fused = [], [], [], []
    total = sum(float(numpy.hypot(*(b - a))) for a, b in zip(guide, guide[1:]))
    for _ in range(int(total * 2.0 / STEP) + 10):
        normal = numpy.array([-direction[1], direction[0]])
        reach = max(LEAST_REACH, 3.0 * (reference or 20.0))
        edges = runs_across(mask, position, normal, reach)
        if edges is None:
            lost += 1
            if lost > LOST_STEPS:
                break
        else:
            lost = 0
            offset, radius, was_fused = centre_offset(edges, reference)
            position = position + normal * offset
            centres.append(position.copy())
            radii.append(radius)
            fused.append(was_fused)
            if not was_fused:
                widths.append(radius)
                if len(widths) >= SETTLE_STEPS:
                    reference = float(numpy.median(widths[-40:]))
        index = next_target(position, guide, index, max(2.0 * (reference or 4.0), 6.0))
        towards = guide[index] - position
        distance = float(numpy.hypot(*towards))
        if index == len(guide) - 1:
            if distance < max(STEP, 0.5 * (reference or 0.0)) or numpy.dot(towards, guide[-1] - guide[-2]) <= 0.0:
                break
            closest, stalled = (distance, 0) if distance < closest - 0.5 else (closest, stalled + 1)
            if stalled > STALL_STEPS:
                break
        if len(centres) > 2:
            heading = centres[-1] - centres[-3]
            heading = heading / max(numpy.linalg.norm(heading), 1e-9)
        else:
            heading = direction
        blended = (1.0 - PULL) * heading + PULL * towards / max(distance, 1e-9)
        direction = blended / numpy.linalg.norm(blended)
        position = position + direction * STEP
    if len(centres) < 8:
        raise ValueError(f"the guide points do not follow the part: the tracker lost it near pixel {[round(float(v)) for v in position]}; put the first point on the member's centre line inside the crop and one point in each bend, then read the overlay")
    return numpy.array(centres), numpy.array(radii), numpy.array(fused)


def arc_lengths(points):
    return numpy.concatenate([[0.0], numpy.cumsum(numpy.linalg.norm(numpy.diff(points, axis=0), axis=1))])


def resampled(points, values, count):
    along = arc_lengths(points)
    targets = numpy.linspace(0.0, along[-1], count)
    xs = numpy.interp(targets, along, points[:, 0])
    ys = numpy.interp(targets, along, points[:, 1])
    return numpy.stack([xs, ys], axis=1), numpy.interp(targets, along, values), targets / max(along[-1], 1e-9)


def measured_tube(mask, guide):
    guide = numpy.asarray(guide, dtype=float)
    centres, radii, fused = tracked(mask, guide)
    field = distance_field(mask)
    rows = numpy.clip(numpy.rint(centres[:, 1]).astype(int), 0, mask.shape[0] - 1)
    columns = numpy.clip(numpy.rint(centres[:, 0]).astype(int), 0, mask.shape[1] - 1)
    radii = numpy.where(fused, radii, numpy.minimum(radii, field[rows, columns] + 0.5))
    smooth = numpy.stack([gaussian(centres[:, 0], 4.0), gaussian(centres[:, 1], 4.0)], axis=1)
    radius = gaussian(median_filter(radii, 9), 3.0)
    clean = ~fused
    noise = float(numpy.median(numpy.abs(radii - radius)[clean])) if clean.any() else 0.0
    typical = float(numpy.median(radius[clean])) if clean.any() else float(numpy.median(radius))
    chord = smooth[-1] - smooth[0]
    return {
        "centres": smooth, "radius": radius, "fused": fused, "typical_radius": typical, "length_px": float(arc_lengths(smooth)[-1]),
        "confidence": {
            "axis_tilt_deg": tilt_of(chord),
            "asymmetry": round(float(numpy.std(radius[clean]) / typical) if clean.any() and typical > 0 else 1.0, 3),
            "occluded_share": round(float(fused.mean()), 3),
            "edge_noise": round(noise / typical, 4) if typical > 0 else 1.0,
            "coverage": round(min(1.0, float(arc_lengths(smooth)[-1]) / max(sum(float(numpy.hypot(*(b - a))) for a, b in zip(guide, guide[1:])), 1e-9)), 3),
        },
    }


def bent_output(tube, scale, count=OUTPUT_POINTS):
    points, radius, share = resampled(tube["centres"], tube["radius"], count)
    origin = points[0]
    form = [[round(float((x - origin[0]) * scale), 5), 0.0, round(float((origin[1] - y) * scale), 5)] for x, y in points]
    widths = [[round(float(s), 4), round(float(2.0 * r * scale), 5)] for s, r in zip(share, radius)]
    return form, widths, points
