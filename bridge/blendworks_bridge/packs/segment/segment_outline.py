import numpy

from .limits_segment import (LEAST_EDGE_STRENGTH, LEAST_REACH, MATTE_LEVEL, MOST_SHIFT_DEVIATION, NETWORK_SIDE, NORMAL_SPAN, REACH_PER_NETWORK_PIXEL,
                             SHIFT_WINDOW)
from .segment_native import edge_refine, iso_outline


def start_pixel(mask):
    rows = numpy.flatnonzero(mask.any(axis=1))
    row = int(rows[0])
    return row, int(numpy.flatnonzero(mask[row])[0])


def traced(field, region):
    padded = numpy.pad(region, 1)
    edge = padded[1:-1, 1:-1] & ~(padded[:-2, 1:-1] & padded[2:, 1:-1] & padded[1:-1, :-2] & padded[1:-1, 2:])
    bounded = numpy.where(region, field, numpy.minimum(field, MATTE_LEVEL - 1e-6))
    return iso_outline(bounded, MATTE_LEVEL, start_pixel(region), int(8 * edge.sum() + 64))


def matte_outline(matte, mask):
    return traced(matte, mask)


def hole_outline(matte, hole):
    return traced(1.0 - matte, hole)


def signed_area(points):
    x, y = points[:, 0], points[:, 1]
    return 0.5 * float(numpy.dot(x, numpy.roll(y, -1)) - numpy.dot(numpy.roll(x, -1), y))


def outward_normals(points):
    tangent = numpy.roll(points, -NORMAL_SPAN, axis=0) - numpy.roll(points, NORMAL_SPAN, axis=0)
    length = numpy.linalg.norm(tangent, axis=1, keepdims=True)
    tangent = tangent / numpy.maximum(length, 1e-12)
    orientation = 1.0 if signed_area(points) > 0 else -1.0
    return numpy.stack([tangent[:, 1], -tangent[:, 0]], axis=1) * orientation


def rolling_median(values, window):
    half = window // 2
    stacked = numpy.stack([numpy.roll(values, offset) for offset in range(-half, half + 1)])
    return numpy.median(stacked, axis=0)


def reach_for(shape):
    return max(LEAST_REACH, REACH_PER_NETWORK_PIXEL * max(shape) / NETWORK_SIDE)


def refined_ring(gray, points, reach):
    normals = outward_normals(points)
    refined = edge_refine(gray, points, normals, reach, LEAST_EDGE_STRENGTH)
    shifts = refined[:, 2]
    expected = rolling_median(shifts, SHIFT_WINDOW)
    outliers = numpy.abs(shifts - expected) > MOST_SHIFT_DEVIATION
    shifts = numpy.where(outliers, expected, shifts)
    return points + normals * shifts[:, None], shifts, refined[:, 3], outliers


def refined_outline(gray, points, hole_rings=()):
    reach = reach_for(gray.shape)
    rings = [refined_ring(gray, ring, reach) for ring in (points, *hole_rings)]
    shifts = numpy.concatenate([ring[1] for ring in rings])
    strengths = numpy.concatenate([ring[2] for ring in rings])
    outliers = numpy.concatenate([ring[3] for ring in rings])
    strong = strengths >= LEAST_EDGE_STRENGTH
    report = {"reach_px": round(reach, 3), "points": int(len(shifts)), "snapped_share": round(float(strong.mean()), 4),
              "outliers_replaced": int(outliers.sum()), "mean_shift_px": round(float(numpy.abs(shifts).mean()), 4),
              "largest_shift_px": round(float(numpy.abs(shifts).max()), 4), "median_edge_strength": round(float(numpy.median(strengths)), 4)}
    return rings[0][0], [ring[0] for ring in rings[1:]], report
