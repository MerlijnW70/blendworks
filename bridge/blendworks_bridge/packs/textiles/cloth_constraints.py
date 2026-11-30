"""Stretch and shear of cloth as compliant distance constraints (XPBD), solved colour by colour without conflicts."""

import numpy

from .cloth_mesh import quad_areas, structural_edges


def colour_edges(edges, count):
    """Greedy colouring: no two edges of one colour share a vertex, so each colour is projected in one vector step."""
    used = [0] * count
    colours = numpy.zeros(len(edges), dtype=numpy.int64)
    for index, (a, b) in enumerate(edges.tolist()):
        taken = used[a] | used[b]
        colour = 0
        while taken >> colour & 1:
            colour += 1
        colours[index] = colour
        used[a] |= 1 << colour
        used[b] |= 1 << colour
    return colours


class Distances:
    """Quad sides carry the tensile stiffness, quad diagonals the shear stiffness: for a square cell two diagonal
    springs of stiffness G store the shear energy G gamma^2 / 2 per unit area, and a side spring of stiffness
    Et * A / l^2 stores the tensile energy of its share A of the sheet."""

    def __init__(self, pattern, tension, shear):
        sides, diagonals = structural_edges(pattern.quads)
        areas = quad_areas(pattern.rest, pattern.quads)
        rest = pattern.rest
        side_share = numpy.zeros(len(sides))
        lookup = {(int(a), int(b)): k for k, (a, b) in enumerate(sides)}
        for quad, area in zip(pattern.quads.tolist(), areas.tolist()):
            for k in range(4):
                a, b = quad[k], quad[(k + 1) % 4]
                side_share[lookup[(min(a, b), max(a, b))]] += area / 2.0
        side_length = numpy.linalg.norm(rest[sides[:, 1]] - rest[sides[:, 0]], axis=1)
        diagonal_length = numpy.linalg.norm(rest[diagonals[:, 1]] - rest[diagonals[:, 0]], axis=1)
        side_stiffness = tension * side_share / side_length ** 2
        diagonal_stiffness = shear * numpy.concatenate([areas, areas]) / (diagonal_length ** 2 / 2.0)
        self.edges = numpy.concatenate([sides, diagonals])
        self.length = numpy.concatenate([side_length, diagonal_length])
        self.compliance = 1.0 / numpy.concatenate([side_stiffness, diagonal_stiffness])
        self.sides = len(sides)
        colours = colour_edges(self.edges, pattern.count)
        self.groups = [numpy.nonzero(colours == colour)[0] for colour in range(int(colours.max()) + 1)]

    def project(self, points, inverse_mass, step):
        """One XPBD pass with the multipliers reset each substep (small steps): each constraint moves its two ends
        along the edge by -C / (w_a + w_b + alpha / dt^2), split by inverse mass."""
        scaled = self.compliance / (step * step)
        for group in self.groups:
            a, b = self.edges[group, 0], self.edges[group, 1]
            delta = points[b] - points[a]
            reach = numpy.sqrt((delta * delta).sum(axis=1))
            normal = delta / numpy.maximum(reach, 1e-12)[:, None]
            wa, wb = inverse_mass[a], inverse_mass[b]
            total = wa + wb + scaled[group]
            amount = (-(reach - self.length[group]) / numpy.maximum(total, 1e-30))[:, None]
            points[a] -= (wa[:, None] * amount) * normal
            points[b] += (wb[:, None] * amount) * normal

    def strain(self, points):
        """Largest relative stretch of a side edge."""
        a, b = self.edges[: self.sides, 0], self.edges[: self.sides, 1]
        reach = numpy.linalg.norm(points[b] - points[a], axis=1)
        return float(numpy.abs(reach / self.length[: self.sides] - 1.0).max())
