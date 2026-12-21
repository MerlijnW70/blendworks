import numpy

from .organic_local import GUARD_STEPS

MOST_SPLIT_ROUNDS = 12
SEARCH_SAMPLES_PER_STEP = 1.0
DETAIL_SHARE = 0.5
MOVED_SHARE = 0.125
SEARCH_COARSE_SHARE = 0.5
STRETCH_SHARE = 1.5
LEAST_NORMAL = 1e-20
CHUNK = 65536


def sampled(grid, field, points):
    local = (numpy.asarray(points, dtype=float) - numpy.asarray(grid.origin)) / grid.step
    upper = numpy.array(grid.size, dtype=float) - 1.000001
    local = numpy.clip(local, 0.0, upper)
    base = numpy.floor(local).astype(numpy.int64)
    t = local - base
    value = numpy.zeros(len(local))
    for corner in range(8):
        step = numpy.array([corner & 1, corner >> 1 & 1, corner >> 2 & 1])
        weight = numpy.prod(numpy.where(step == 1, t, 1.0 - t), axis=1)
        x, y, z = (base + step).T
        value += weight * field[z, y, x]
    return value


def smoothstep(x):
    t = numpy.clip(x, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def block_weight(block, points):
    low = numpy.asarray(block.grid.origin)
    high = low + block.step * (numpy.asarray(block.grid.size) - 1)
    guard = GUARD_STEPS * block.step
    inside = numpy.minimum(points - (low + guard), (high - guard) - points).min(axis=1)
    return smoothstep(inside / block.seam)


def merged_field(coarse_grid, coarse, blocks, points):
    value = sampled(coarse_grid, coarse, points)
    for block in blocks:
        weight = block_weight(block, points)
        near = weight > 0.0
        if near.any():
            value[near] = value[near] + weight[near] * sampled(block.grid, block.detail, points[near])
    return value


def detail_gaps(coarse_grid, coarse, blocks, points):
    gaps = numpy.zeros(len(points))
    tolerance = numpy.full(len(points), numpy.inf)
    for block in blocks:
        weight = block_weight(block, points)
        near = weight > 0.0
        if near.any():
            gaps[near] = weight[near] * sampled(block.grid, block.detail, points[near])
            tolerance[near] = numpy.minimum(tolerance[near], DETAIL_SHARE * block.step)
    return gaps, tolerance


def edges_to_split(vertices, edges, coarse_grid, coarse, blocks):
    ends = vertices[edges[:, 0]], vertices[edges[:, 1]]
    lengths = numpy.linalg.norm(ends[1] - ends[0], axis=1)
    target = numpy.full(len(edges), numpy.inf)
    for block in blocks:
        near = block_weight(block, (ends[0] + ends[1]) / 2.0) > 0.0
        target[near] = numpy.minimum(target[near], block.step)
    split = numpy.zeros(len(edges), dtype=bool)
    long = numpy.flatnonzero(lengths > target)
    if len(long) == 0:
        return split
    samples = numpy.maximum(2, numpy.ceil(lengths[long] / target[long]).astype(numpy.int64) + 1)
    owner = numpy.repeat(numpy.arange(len(long)), samples)
    first = numpy.concatenate([[0], numpy.cumsum(samples)[:-1]])
    t = (numpy.arange(int(samples.sum())) - numpy.repeat(first, samples)) / numpy.repeat(samples - 1, samples)
    points = ends[0][long][owner] + t[:, None] * (ends[1][long][owner] - ends[0][long][owner])
    gaps, tolerance = detail_gaps(coarse_grid, coarse, blocks, points)
    detail = numpy.zeros(len(long), dtype=bool)
    numpy.logical_or.at(detail, owner, numpy.abs(gaps) > tolerance)
    split[long[detail]] = True
    return split


def vertex_normals(vertices, triangles):
    a, b, c = (vertices[triangles[:, k]] for k in range(3))
    faces = numpy.cross(b - a, c - a)
    normals = numpy.zeros_like(vertices)
    for corner in range(3):
        numpy.add.at(normals, triangles[:, corner], faces)
    size = numpy.linalg.norm(normals, axis=1, keepdims=True)
    return normals / numpy.maximum(size, LEAST_NORMAL)


def unit_rows(vectors):
    return vectors / numpy.maximum(numpy.linalg.norm(vectors, axis=1, keepdims=True), LEAST_NORMAL)


def split_patterns(a, b, c, m0, m1, m2):
    return {
        0b001: [(a, m0, c), (m0, b, c)],
        0b010: [(a, b, m1), (a, m1, c)],
        0b100: [(a, b, m2), (m2, b, c)],
        0b011: [(m0, b, m1), (a, m0, m1), (a, m1, c)],
        0b110: [(m2, m1, c), (a, b, m1), (a, m1, m2)],
        0b101: [(a, m0, m2), (m0, b, c), (m0, c, m2)],
        0b111: [(a, m0, m2), (m0, b, m1), (m2, m1, c), (m0, m1, m2)],
    }


def edge_table(triangles):
    corners = numpy.stack([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]], axis=1).reshape(-1, 2)
    edges, inverse = numpy.unique(numpy.sort(corners, axis=1), axis=0, return_inverse=True)
    return edges, inverse.reshape(-1, 3)


def split_round(vertices, normals, triangles, chooser):
    edges, inverse = edge_table(triangles)
    split = chooser(edges)
    if not split.any():
        return None
    new_index = numpy.full(len(edges), -1, dtype=numpy.int64)
    new_index[split] = len(vertices) + numpy.arange(int(split.sum()))
    vertices = numpy.vstack([vertices, (vertices[edges[split, 0]] + vertices[edges[split, 1]]) / 2.0])
    normals = numpy.vstack([normals, unit_rows(normals[edges[split, 0]] + normals[edges[split, 1]])])
    marks = split[inverse]
    pattern = marks[:, 0] * 1 + marks[:, 1] * 2 + marks[:, 2] * 4
    pieces = [triangles[pattern == 0]]
    for code in range(1, 8):
        chosen = pattern == code
        if not chosen.any():
            continue
        t = triangles[chosen]
        mids = new_index[inverse[chosen]]
        layout = split_patterns(t[:, 0], t[:, 1], t[:, 2], mids[:, 0], mids[:, 1], mids[:, 2])[code]
        pieces.extend(numpy.stack(triangle, axis=1) for triangle in layout)
    return vertices, normals, numpy.concatenate(pieces).astype(numpy.int64)


def refined(vertices, triangles, coarse_grid, coarse, blocks):
    vertices = numpy.asarray(vertices, dtype=float)
    triangles = numpy.asarray(triangles, dtype=numpy.int64)
    normals = vertex_normals(vertices, triangles)
    for _ in range(MOST_SPLIT_ROUNDS):
        step = split_round(vertices, normals, triangles, lambda edges, vertices=vertices: edges_to_split(vertices, edges, coarse_grid, coarse, blocks))
        if step is None:
            break
        vertices, normals, triangles = step
    return vertices, normals, triangles


def crossing(values, offsets):
    signs = values > 0.0
    change = signs[:, 1:] != signs[:, :-1]
    t = values[:, :-1] / numpy.where(change, values[:, :-1] - values[:, 1:], 1.0)
    at = offsets[:-1] + t * (offsets[1:] - offsets[:-1])
    distance = numpy.where(change, numpy.abs(at), numpy.inf)
    best = numpy.argmin(distance, axis=1)
    rows = numpy.arange(len(values))
    return numpy.where(numpy.isfinite(distance[rows, best]), at[rows, best], 0.0)


def offsets_of(vertices, normals, coarse_grid, coarse, blocks, first=0):
    found = numpy.zeros(len(vertices) - first)
    for block in blocks:
        gaps, tolerance = detail_gaps(coarse_grid, coarse, [block], vertices[first:])
        near = first + numpy.flatnonzero(numpy.abs(gaps) > MOVED_SHARE * tolerance)
        reach = block.reach + SEARCH_COARSE_SHARE * coarse_grid.step
        count = int(numpy.ceil(2.0 * reach / block.step * SEARCH_SAMPLES_PER_STEP)) + 1
        line = numpy.linspace(-reach, reach, count)
        for start in range(0, len(near), CHUNK // count + 1):
            rows = near[start:start + CHUNK // count + 1]
            points = vertices[rows][:, None, :] + line[None, :, None] * normals[rows][:, None, :]
            values = merged_field(coarse_grid, coarse, blocks, points.reshape(-1, 3)).reshape(len(rows), count)
            found[rows - first] = crossing(values, line)
    return found


def stretched(base, normals, offsets, edges, blocks):
    moved = base + offsets[:, None] * normals
    lengths = numpy.linalg.norm(moved[edges[:, 0]] - moved[edges[:, 1]], axis=1)
    target = numpy.full(len(edges), numpy.inf)
    middle = (moved[edges[:, 0]] + moved[edges[:, 1]]) / 2.0
    for block in blocks:
        near = block_weight(block, middle) > 0.0
        target[near] = numpy.minimum(target[near], block.step)
    shifted = (offsets[edges[:, 0]] != 0.0) | (offsets[edges[:, 1]] != 0.0)
    return shifted & (lengths > STRETCH_SHARE * target)


def detailed(vertices, triangles, coarse_grid, coarse, blocks):
    if not blocks:
        return vertices, triangles
    base, normals, triangles = refined(vertices, triangles, coarse_grid, coarse, blocks)
    offsets = offsets_of(base, normals, coarse_grid, coarse, blocks)
    for _ in range(MOST_SPLIT_ROUNDS):
        step = split_round(base, normals, triangles, lambda edges, base=base, normals=normals, offsets=offsets: stretched(base, normals, offsets, edges, blocks))
        if step is None:
            break
        first = len(base)
        base, normals, triangles = step
        offsets = numpy.concatenate([offsets, offsets_of(base, normals, coarse_grid, coarse, blocks, first)])
    return base + offsets[:, None] * normals, triangles.astype(numpy.int32)
