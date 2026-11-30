"""Cloth patterns: flat quad grids cut as rectangles, discs and sewn pillows, with their rest shape, UVs and groups."""

import math

import numpy


class Pattern:
    """A cloth pattern: rest positions in metres on the flat panel (u across the weft, v along the warp), quads,
    per-corner UVs along the weave, named vertex groups and the initial 3D positions in pattern space."""

    def __init__(self, rest, quads, uvs, groups, start=None, loops=None):
        self.rest = numpy.asarray(rest, dtype=numpy.float64)
        self.quads = numpy.asarray(quads, dtype=numpy.int64)
        self.uvs = numpy.asarray(uvs, dtype=numpy.float64)
        self.groups = {name: numpy.asarray(sorted(set(int(i) for i in values)), dtype=numpy.int64) for name, values in groups.items()}
        flat = numpy.column_stack([self.rest, numpy.zeros(len(self.rest))])
        self.start = flat if start is None else numpy.asarray(start, dtype=numpy.float64)
        self.loops = loops or {}

    @property
    def count(self):
        return len(self.rest)


def steps(size, spacing):
    return max(2, int(math.ceil(size / spacing - 1e-9)))


def grid(width, length, spacing):
    """Vertex positions and quads of a width x length grid centred on the origin, the cell no larger than spacing."""
    nu, nv = steps(width, spacing), steps(length, spacing)
    us = numpy.linspace(-width / 2.0, width / 2.0, nu + 1)
    vs = numpy.linspace(-length / 2.0, length / 2.0, nv + 1)
    uu, vv = numpy.meshgrid(us, vs, indexing="ij")
    rest = numpy.column_stack([uu.ravel(), vv.ravel()])
    index = numpy.arange((nu + 1) * (nv + 1)).reshape(nu + 1, nv + 1)
    quads = numpy.column_stack([index[:-1, :-1].ravel(), index[1:, :-1].ravel(), index[1:, 1:].ravel(), index[:-1, 1:].ravel()])
    return rest, quads, index


def corner_uvs(rest, quads, offset=(0.0, 0.0)):
    return rest[quads] + numpy.asarray(offset)


def border(rest, half_width, half_length, band):
    """Vertices within band of a rectangle's edge."""
    return numpy.nonzero((numpy.abs(rest[:, 0]) > half_width - band - 1e-9) | (numpy.abs(rest[:, 1]) > half_length - band - 1e-9))[0]


def rectangle(width, length, spacing, hem=0.0):
    rest, quads, index = grid(width, length, spacing)
    edge = numpy.concatenate([index[0, :], index[-1, :], index[:, 0], index[:, -1]])
    groups = {"boundary": edge, "hem": border(rest, width / 2.0, length / 2.0, hem) if hem > 0.0 else edge}
    return Pattern(rest, quads, corner_uvs(rest, quads), groups)


def disc(radius, spacing):
    """A disc cut from a grid: quads with every corner inside, and the outer vertices moved onto the circle."""
    rest, quads, _ = grid(2.0 * radius, 2.0 * radius, spacing)
    reach = numpy.hypot(rest[:, 0], rest[:, 1])
    kept = quads[(reach[quads] <= radius + 0.5 * spacing).all(axis=1)]
    used = numpy.unique(kept)
    remap = -numpy.ones(len(rest), dtype=numpy.int64)
    remap[used] = numpy.arange(len(used))
    rest, quads = rest[used].copy(), remap[kept]
    edges = numpy.sort(numpy.concatenate([quads[:, [0, 1]], quads[:, [1, 2]], quads[:, [2, 3]], quads[:, [3, 0]]]), axis=1)
    unique, counts = numpy.unique(edges, axis=0, return_counts=True)
    outer = numpy.unique(unique[counts == 1])
    reach = numpy.hypot(rest[outer, 0], rest[outer, 1])
    rest[outer] *= (radius / numpy.maximum(reach, 1e-12))[:, None]
    return Pattern(rest, quads, corner_uvs(rest, quads), {"boundary": outer, "hem": outer})


def pillow(width, length, spacing, loft):
    """Two panels sewn along their edges: the front at +loft/2 and the back at -loft/2, domed so the cover starts
    open; both share the boundary vertices of the seam. The back panel's UVs sit beside the front's."""
    rest, quads, index = grid(width, length, spacing)
    seam = numpy.concatenate([index[0, :], index[-1, :], index[:, 0], index[:, -1]])
    seam = numpy.unique(seam)
    inner = numpy.setdiff1d(numpy.arange(len(rest)), seam)
    back_index = numpy.arange(len(rest))
    back_index[inner] = len(rest) + numpy.arange(len(inner))
    back_quads = back_index[quads][:, ::-1]
    all_rest = numpy.concatenate([rest, rest[inner]])
    dome = (1.0 - (2.0 * rest[:, 0] / width) ** 2) * (1.0 - (2.0 * rest[:, 1] / length) ** 2)
    front = numpy.column_stack([rest, 0.5 * loft * dome])
    back = numpy.column_stack([rest[inner], -0.5 * loft * dome[inner]])
    start = numpy.concatenate([front, back])
    shift = (width + 0.02, 0.0)
    uvs = numpy.concatenate([corner_uvs(rest, quads), corner_uvs(rest, quads, shift)[:, ::-1]])
    groups = {"seam": seam, "front": numpy.arange(len(rest)), "back": numpy.concatenate([seam, back_index[inner]]), "hem": seam}
    loop = numpy.concatenate([index[0, :-1], index[:-1, -1], index[-1, :0:-1], index[:0:-1, 0]])
    return Pattern(all_rest, numpy.concatenate([quads, back_quads]), uvs, groups, start, {"seam": loop})


def structural_edges(quads):
    """Unique quad sides and both diagonals of every quad."""
    sides = numpy.sort(numpy.concatenate([quads[:, [0, 1]], quads[:, [1, 2]], quads[:, [2, 3]], quads[:, [3, 0]]]), axis=1)
    sides = numpy.unique(sides, axis=0)
    diagonals = numpy.concatenate([quads[:, [0, 2]], quads[:, [1, 3]]])
    return sides, diagonals


def triangles(quads):
    """Each quad split along alternating diagonals, so the bending stencils have no preferred direction."""
    flip = (numpy.arange(len(quads)) % 2).astype(bool)
    first = numpy.where(flip[:, None], quads[:, [0, 1, 3]], quads[:, [0, 1, 2]])
    second = numpy.where(flip[:, None], quads[:, [1, 2, 3]], quads[:, [0, 2, 3]])
    return numpy.concatenate([first, second])


def quad_areas(points, quads):
    a, b, c, d = (points[quads[:, k]] for k in range(4))
    first = numpy.cross(b - a, c - a)
    second = numpy.cross(c - a, d - a)
    if first.ndim == 1:
        return 0.5 * (numpy.abs(first) + numpy.abs(second))
    return 0.5 * (numpy.linalg.norm(first, axis=1) + numpy.linalg.norm(second, axis=1))


def lumped_masses(pattern, density):
    areas = quad_areas(pattern.rest, pattern.quads)
    masses = numpy.zeros(pattern.count)
    for k in range(4):
        numpy.add.at(masses, pattern.quads[:, k], areas * density / 4.0)
    return masses


RELAXATION_WAVES = 7
SHORTEST_WAVE = 0.12
LONGEST_WAVE = 0.6


def relaxation_field(points, seed):
    """A smooth field in [-1, 1] over the flat pattern: real cloth is never evenly woven, finished or shrunk, so its
    yarns are a little longer in some places than others; the sum of a few seeded plane waves 12 to 60 cm long."""
    rng = numpy.random.default_rng(seed + 7919)
    total = numpy.zeros(len(points))
    for _ in range(RELAXATION_WAVES):
        angle = rng.uniform(0.0, math.pi)
        wavelength = rng.uniform(SHORTEST_WAVE, LONGEST_WAVE)
        direction = numpy.array([math.cos(angle), math.sin(angle)])
        total += numpy.sin(points @ direction * (2.0 * math.pi / wavelength) + rng.uniform(0.0, 2.0 * math.pi))
    return total / math.sqrt(RELAXATION_WAVES / 2.0) / 2.0
