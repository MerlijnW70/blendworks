import numpy

from .organic_records import ADD, BEHIND_STEPS, CUT, LOCK_RECORD, NEIGHBOUR_RECORD, OP_RECORD, REPORT_RECORD, ROUND_CONE, SHAPE_RECORD, SMOOTH

SMOOTH_RATE = 0.5
HELD = 0.5
CHUNK = 65536


def dot(a, b):
    return numpy.einsum("...i,...i->...", a, b)


def closest_on_triangle(p, a, b, c):
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = ap @ ab, ap @ ac
    bp = p - b
    d3, d4 = bp @ ab, bp @ ac
    cp = p - c
    d5, d6 = cp @ ab, cp @ ac
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    with numpy.errstate(divide="ignore", invalid="ignore"):
        total = va + vb + vc
        inner = a + ab * (vb / total)[:, None] + ac * (vc / total)[:, None]
        on_ab = a + ab * (d1 / (d1 - d3))[:, None]
        on_ac = a + ac * (d2 / (d2 - d6))[:, None]
        on_bc = b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6)))[:, None]
    result = inner
    cases = [((va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0), on_bc), ((vb <= 0) & (d2 >= 0) & (d6 <= 0), on_ac), ((d6 >= 0) & (d5 <= d6), numpy.broadcast_to(c, p.shape)),
             ((vc <= 0) & (d1 >= 0) & (d3 <= 0), on_ab), ((d3 >= 0) & (d4 <= d3), numpy.broadcast_to(b, p.shape)), ((d1 <= 0) & (d2 <= 0), numpy.broadcast_to(a, p.shape))]
    for mask, value in cases:
        result = numpy.where(mask[:, None], value, result)
    return result


def winding(points, a, b, c):
    ra, rb, rc = a - points, b - points, c - points
    la, lb, lc = [numpy.linalg.norm(r, axis=1) for r in (ra, rb, rc)]
    det = dot(ra, numpy.cross(rb, rc))
    below = la * lb * lc + dot(ra, rb) * lc + dot(ra, rc) * lb + dot(rb, rc) * la
    return 2.0 * numpy.arctan2(det, below)


def envelope_field(grid, vertices, triangles):
    points = grid.points().reshape(-1, 3)
    corners = numpy.asarray(vertices, dtype=numpy.float64)[numpy.asarray(triangles)]
    out = numpy.empty(len(points))
    for start in range(0, len(points), CHUNK):
        chunk = points[start:start + CHUNK]
        best = numpy.full(len(chunk), numpy.inf)
        angle = numpy.zeros(len(chunk))
        for a, b, c in corners:
            near = closest_on_triangle(chunk, a, b, c)
            best = numpy.minimum(best, dot(chunk - near, chunk - near))
            angle += winding(chunk, a, b, c)
        inside = angle / (4.0 * numpy.pi) > 0.5
        out[start:start + CHUNK] = numpy.where(inside, -numpy.sqrt(best), numpy.sqrt(best))
    return out.reshape(grid.shape)


def smin(a, b, blend):
    if blend <= 0.0:
        return numpy.minimum(a, b)
    h = numpy.maximum(blend - numpy.abs(a - b), 0.0) / blend
    return numpy.minimum(a, b) - h * h * blend * 0.25


def falloff(distance, radius):
    x = numpy.clip(distance / radius, 0.0, 1.0)
    return (1.0 - x * x) ** 3


def round_cone(p, a, b, r1, r2):
    ba = b - a
    l2 = float(ba @ ba)
    if l2 < 1e-24:
        return numpy.linalg.norm(p - a, axis=-1) - max(r1, r2)
    rr = r1 - r2
    a2 = l2 - rr * rr
    if a2 <= 0.0:
        return numpy.minimum(numpy.linalg.norm(p - a, axis=-1) - r1, numpy.linalg.norm(p - b, axis=-1) - r2)
    pa = p - a
    y = pa @ ba
    z = y - l2
    side = pa * l2 - y[..., None] * ba
    x2 = dot(side, side)
    y2, z2 = y * y * l2, z * z * l2
    k = numpy.sign(rr) * rr * rr * x2
    end = numpy.sqrt(x2 + z2) / l2 - r2
    start = numpy.sqrt(x2 + y2) / l2 - r1
    body = (numpy.sqrt(x2 * a2 / l2) + y * rr) / l2 - r1
    return numpy.where(numpy.sign(z) * a2 * z2 > k, end, numpy.where(numpy.sign(y) * a2 * y2 < k, start, body))


def ellipsoid_axes(record):
    first = record[9:12] / numpy.linalg.norm(record[9:12])
    along = record[12:15]
    second = along - first * (along @ first)
    second = second / numpy.linalg.norm(second)
    return numpy.array([first, second, numpy.cross(first, second)])


def ellipsoid(p, record):
    axes = ellipsoid_axes(record)
    radii = numpy.array([record[7], record[8], record[15]])
    q = (p - record[1:4]) @ axes.T
    k0 = numpy.linalg.norm(q / radii, axis=-1)
    k1 = numpy.linalg.norm(q / (radii * radii), axis=-1)
    with numpy.errstate(divide="ignore", invalid="ignore"):
        return numpy.where(k1 < 1e-30, -radii.min(), k0 * (k0 - 1.0) / k1)


def shape_bounds(record):
    if record[0] == ROUND_CONE:
        a, b, ra, rb = record[1:4], record[4:7], record[7], record[8]
        return numpy.minimum(a - ra, b - rb), numpy.maximum(a + ra, b + rb)
    reach = max(record[7], record[8], record[15])
    return record[1:4] - reach, record[1:4] + reach


def shape_distance(record, points):
    if record[0] == ROUND_CONE:
        return round_cone(points, record[1:4], record[4:7], record[7], record[8])
    return ellipsoid(points, record)


def op_shapes(op, shapes):
    first, count = int(op[2]), int(op[3])
    return shapes.reshape(-1, SHAPE_RECORD)[first:first + count]


def op_bounds(op, shapes, step):
    records = op_shapes(op, shapes)
    if len(records) == 0:
        reach = op[7] + step
        return op[4:7] - reach, op[4:7] + reach
    bounds = [shape_bounds(record) for record in records]
    grow = op[1] + 2.0 * step
    return numpy.min([low for low, _ in bounds], axis=0) - grow, numpy.max([high for _, high in bounds], axis=0) + grow


def region(span):
    return tuple(slice(span[axis][0], span[axis][1]) for axis in (2, 1, 0))


def smoothstep(x):
    t = numpy.clip(x, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def lock_weights(grid, locks, transition):
    weights = numpy.ones(grid.shape)
    for lock in numpy.asarray(locks, dtype=numpy.float64).reshape(-1, LOCK_RECORD):
        reach = lock[3] + transition
        span = grid.span(lock[:3] - reach, lock[:3] + reach)
        if span is None:
            continue
        gap = grid.points(span) - lock[:3]
        lateral = numpy.linalg.norm(gap, axis=-1) - lock[3]
        weight = smoothstep(lateral / transition) if transition > 0.0 else (lateral > 0.0).astype(float)
        if lock[4:7] @ lock[4:7] > 0.0:
            behind = -(gap @ lock[4:7]) - BEHIND_STEPS * grid.step
            weight = numpy.maximum(weight, smoothstep(behind / (BEHIND_STEPS * grid.step)))
        weights[region(span)] = numpy.minimum(weights[region(span)], weight)
    return weights


def splatted(grid, op, shapes, span):
    points = grid.points(span)
    scratch = numpy.full(points.shape[:3], numpy.inf)
    for record in op_shapes(op, shapes):
        low, high = shape_bounds(record)
        grow = op[1] + 2.0 * grid.step
        reach = grid.span(low - grow, high + grow)
        if reach is None:
            continue
        inner = [(max(reach[axis][0], span[axis][0]), min(reach[axis][1], span[axis][1])) for axis in range(3)]
        if any(first >= last for first, last in inner):
            continue
        local = tuple(slice(inner[axis][0] - span[axis][0], inner[axis][1] - span[axis][0]) for axis in (2, 1, 0))
        scratch[local] = numpy.minimum(scratch[local], shape_distance(record, points[local]))
    return scratch


def shifted_region(cut, axis, offset):
    moved = list(cut)
    moved[axis] = slice(cut[axis].start + offset, cut[axis].stop + offset)
    return tuple(moved)


def smoothed(grid, op, span, field):
    inner = [(max(span[axis][0], 1), min(span[axis][1], grid.size[axis] - 1)) for axis in range(3)]
    if any(first >= last for first, last in inner):
        return field
    cut = region(inner)
    weight = falloff(numpy.linalg.norm(grid.points(inner) - op[4:7], axis=-1), op[7])
    shifted = [shifted_region(cut, axis, offset) for axis in range(3) for offset in (-1, 1)]
    for _ in range(int(op[9])):
        around = sum(field[index] for index in shifted)
        field[cut] = field[cut] + weight * SMOOTH_RATE * (around / 6.0 - field[cut])
    return field


def tally(before, after, envelope, weights, room=None):
    row = numpy.zeros(REPORT_RECORD + (NEIGHBOUR_RECORD * room[2] if room is not None else 0))
    moved = before != after
    row[5] = moved.sum()
    added = moved & (before >= 0.0) & (after < 0.0)
    removed = moved & (before < 0.0) & (after >= 0.0)
    row[0], row[1] = added.sum(), removed.sum()
    row[2] = ((added | removed) & (weights < HELD)).sum()
    row[3] = envelope[added].max() if added.any() else 0.0
    row[4] = (-envelope[removed]).max() if removed.any() else 0.0
    row[3], row[4] = max(row[3], 0.0), max(row[4], 0.0)
    if room is not None:
        clipped = added & (room[0] < 0.0) & (envelope >= 0.0) & (weights >= HELD)
        for neighbour in range(room[2]):
            mine = clipped & (room[1] == neighbour)
            at = REPORT_RECORD + NEIGHBOUR_RECORD * neighbour
            row[at], row[at + 1] = mine.sum(), (-room[0][mine]).max() if mine.any() else 0.0
    return row


def applied(grid, op, shapes, envelope, weights, field, room=None):
    low, high = op_bounds(op, shapes, grid.step)
    span = grid.span(low, high)
    if span is None:
        return tally(field, field, envelope, weights, room)
    before = field.copy()
    if op[0] == SMOOTH:
        smoothed(grid, op, span, field)
        return tally(before, field, envelope, weights, room)
    cut = region(span)
    if op[0] in (ADD, CUT):
        shape = splatted(grid, op, shapes, span)
        field[cut] = smin(field[cut], shape, op[1]) if op[0] == ADD else -smin(-field[cut], shape, op[1])
    else:
        distance = numpy.linalg.norm(grid.points(span) - op[4:7], axis=-1)
        field[cut] = field[cut] - op[8] * numpy.where(distance < op[7], falloff(distance, op[7]), 0.0)
    return tally(before, field, envelope, weights, room)


def settle(grid, envelope, weights, limits, field, room=None):
    value = envelope + weights * (field - envelope)
    value = numpy.minimum(numpy.maximum(value, envelope - limits[0]), envelope + limits[1])
    if room is not None:
        value = numpy.maximum(value, numpy.minimum(envelope, -room[0]))
    for axis in range(3):
        for end in (0, -1):
            index = [slice(None)] * 3
            index[axis] = end
            value[tuple(index)] = numpy.maximum(value[tuple(index)], grid.step)
    return value


def finish_field(grid, envelope, work):
    weights = lock_weights(grid, work.locks, float(work.limits[2]))
    field = numpy.array(envelope, dtype=numpy.float64, copy=True)
    ops = numpy.asarray(work.ops, dtype=numpy.float64).reshape(-1, OP_RECORD)
    shapes = numpy.asarray(work.shapes, dtype=numpy.float64).reshape(-1)
    room = (numpy.asarray(work.room).reshape(grid.shape), numpy.asarray(work.nearest).reshape(grid.shape), work.neighbours) if work.room is not None else None
    report = numpy.array([applied(grid, op, shapes, envelope, weights, field, room) for op in ops]).reshape(-1, work.width)
    return settle(grid, envelope, weights, work.limits, field, room), report
