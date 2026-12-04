import numpy

EDGE_SLACK = 0.001
TETRAHEDRA = ((0, 1, 3, 7), (0, 1, 5, 7), (0, 2, 3, 7), (0, 2, 6, 7), (0, 4, 5, 7), (0, 4, 6, 7))


def offset(bits):
    return numpy.array([bits & 1, (bits >> 1) & 1, (bits >> 2) & 1], dtype=float)


def oriented(edges, bits, outward):
    points = [(offset(bits[i]) + offset(bits[j])) / 2.0 for i, j in edges]
    normal = numpy.cross(points[1] - points[0], points[2] - points[0])
    return tuple(edges) if normal @ outward >= 0.0 else (edges[0], edges[2], edges[1])


def case_triangles(bits, case):
    inside = [k for k in range(4) if case >> k & 1]
    outside = [k for k in range(4) if not case >> k & 1]
    corner = [offset(value) for value in bits]
    if len(inside) in (1, 3):
        lone, others, sign = (inside[0], outside, 1.0) if len(inside) == 1 else (outside[0], inside, -1.0)
        outward = sign * (sum(corner[k] for k in others) / 3.0 - corner[lone])
        return [oriented([(lone, others[k]) for k in range(3)], bits, outward)]
    if len(inside) == 2:
        ring = [(inside[0], outside[0]), (inside[0], outside[1]), (inside[1], outside[1]), (inside[1], outside[0])]
        outward = corner[outside[0]] + corner[outside[1]] - corner[inside[0]] - corner[inside[1]]
        return [oriented([ring[0], ring[1], ring[2]], bits, outward), oriented([ring[0], ring[2], ring[3]], bits, outward)]
    return []


TABLES = [[case_triangles(bits, case) for case in range(16)] for bits in TETRAHEDRA]


def iso_mesh(grid, field):
    nx, ny, nz = grid.size
    field = numpy.asarray(field, dtype=numpy.float64).reshape(nz, ny, nx)
    cubes = numpy.stack(numpy.meshgrid(numpy.arange(nz - 1), numpy.arange(ny - 1), numpy.arange(nx - 1), indexing="ij"), axis=-1).reshape(-1, 3)[:, ::-1]
    keys, lows, highs, triangles = [], [], [], []
    for bits, table in zip(TETRAHEDRA, TABLES):
        steps = numpy.array([offset(value) for value in bits], dtype=int)
        corners = cubes[:, None, :] + steps[None, :, :]
        values = field[corners[..., 2], corners[..., 1], corners[..., 0]]
        case = ((values < 0.0) * (1 << numpy.arange(4))).sum(axis=1)
        for code in range(1, 15):
            chosen = numpy.nonzero(case == code)[0]
            for triangle in table[code]:
                ids = []
                for i, j in triangle:
                    low, high = (i, j) if bits[i] < bits[j] else (j, i)
                    start = corners[chosen, low]
                    vertex = (start[:, 2] * ny + start[:, 1]) * nx + start[:, 0]
                    keys.append(vertex * 8 + (bits[high] - bits[low]))
                    lows.append(corners[chosen, low])
                    highs.append(corners[chosen, high])
                    ids.append(len(keys) - 1)
                triangles.append(ids)
    if not keys:
        return numpy.zeros((0, 3)), numpy.zeros((0, 3), dtype=numpy.int32)
    sizes = [len(key) for key in keys]
    starts = numpy.concatenate([[0], numpy.cumsum(sizes)])
    _, first, inverse = numpy.unique(numpy.concatenate(keys), return_index=True, return_inverse=True)
    low = numpy.concatenate(lows)[first]
    high = numpy.concatenate(highs)[first]
    a = field[low[:, 2], low[:, 1], low[:, 0]]
    b = field[high[:, 2], high[:, 1], high[:, 0]]
    along = numpy.clip(a / (a - b), EDGE_SLACK, 1.0 - EDGE_SLACK)
    origin = numpy.asarray(grid.origin, dtype=float)
    positions = origin + grid.step * (low + (high - low) * along[:, None])
    faces = [numpy.stack([inverse[starts[index]:starts[index + 1]] for index in ids], axis=1) for ids in triangles]
    return positions, numpy.concatenate(faces).astype(numpy.int32)
