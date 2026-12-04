import numpy

from .measure_frame import row_extents
from .measure_sawn import simplified

MODES = ("none", "vertical_edges")
STRAIGHT_PX = 1.5
LEAST_RUN_SHARE = 0.35
LEAST_SHARED_SHARE = 0.5
NEAREST_HEIGHTS = 2.0
STEEPEST = numpy.tan(numpy.radians(20.0))
PARALLEL = numpy.tan(numpy.radians(0.15))
FAR_HEIGHTS = 200.0


def longest_straight(rows, columns):
    points = numpy.stack([rows.astype(float), columns], axis=1)
    kept = simplified(points, STRAIGHT_PX)
    best = None
    for a, b in zip(kept, kept[1:]):
        span = b[0] - a[0]
        if span <= 0:
            continue
        slope = (b[1] - a[1]) / span
        if abs(slope) <= STEEPEST and (best is None or span > best[2]):
            best = (slope, a[1] - slope * a[0], span, a[0], b[0])
    return best


def edge_lines(mask):
    rows, left, right = row_extents(mask)
    height = float(rows.max() - rows.min() + 1)
    found_left = longest_straight(rows, left)
    found_right = longest_straight(rows, right)
    if found_left is None or found_right is None or min(found_left[2], found_right[2]) < LEAST_RUN_SHARE * height:
        return None, height, rows
    shared = min(found_left[4], found_right[4]) - max(found_left[3], found_right[3])
    if shared < LEAST_SHARED_SHARE * min(found_left[2], found_right[2]):
        return None, height, rows
    return (found_left, found_right), height, rows


def vanishing(lines):
    (a1, b1, *_), (a2, b2, *_) = lines
    if abs(a1 - a2) < PARALLEL:
        return None
    y = (b2 - b1) / (a1 - a2)
    return numpy.array([a1 * y + b1, y])


def rectifying(point, middle_row):
    distance = point[1] - middle_row
    move = numpy.array([[1.0, 0.0, -point[0]], [0.0, 1.0, -middle_row], [0.0, 0.0, 1.0]])
    project = numpy.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, -1.0 / distance, 1.0]])
    back = numpy.array([[1.0, 0.0, point[0]], [0.0, 1.0, middle_row], [0.0, 0.0, 1.0]])
    return back @ project @ move


def estimated(mask, mode):
    lines, height, rows = edge_lines(mask)
    report = {"model": "orthographic at the object", "mode": mode, "corrected": False}
    if lines is None:
        report["note"] = "no long straight edges on both sides of the object; perspective was not estimated"
        return numpy.eye(3), report
    convergence = float(numpy.degrees(abs(numpy.arctan(lines[0][0]) - numpy.arctan(lines[1][0]))))
    report["edge_convergence_deg"] = round(convergence, 3)
    point = vanishing(lines)
    if point is None:
        report["note"] = "the object's straight side edges run parallel; no correction needed"
        return numpy.eye(3), report
    middle = (float(rows.min()) + float(rows.max())) / 2.0
    heights = (point[1] - middle) / height
    report["vanishing_point_heights"] = round(float(heights), 2)
    report["camera"] = "looking down" if heights > 0 else "looking up"
    if abs(heights) < NEAREST_HEIGHTS:
        report["note"] = "the side edges converge too strongly for a slight camera tilt; the object is tapered, so nothing was corrected"
        return numpy.eye(3), report
    if abs(heights) > FAR_HEIGHTS:
        report["note"] = "the edges converge too little to matter"
        return numpy.eye(3), report
    if mode != "vertical_edges":
        report["note"] = (f"the side edges converge by {convergence:.2f} degrees, as from a camera {report['camera']}; if they are parallel on the object, "
                          "measure again with perspective vertical_edges to correct it")
        return numpy.eye(3), report
    report["corrected"] = True
    report["note"] = "the converging side edges were made parallel (a vertical keystone correction) before measuring"
    return rectifying(point, middle), report
