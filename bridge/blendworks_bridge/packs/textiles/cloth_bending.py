"""Quadratic bending of nearly inextensible cloth: the cotangent Laplacian of the rest pattern, constant over the run."""

import numpy


def scatter(index, values, count):
    """Sum rows of values into count rows by index; numpy.bincount per column is much faster than numpy.add.at."""
    return numpy.column_stack([numpy.bincount(index, weights=values[:, axis], minlength=count) for axis in range(values.shape[1])])


def cot(u, v):
    cross = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    return (u * v).sum(axis=1) / numpy.maximum(numpy.abs(cross), 1e-12)


def cotangent_edges(triangles, rest):
    """Every triangle side with half the cotangent of its opposite angle, and the triangle areas."""
    a, b, c = (rest[triangles[:, k]] for k in range(3))
    edges = numpy.concatenate([triangles[:, [1, 2]], triangles[:, [2, 0]], triangles[:, [0, 1]]])
    weights = 0.5 * numpy.concatenate([cot(b - a, c - a), cot(c - b, a - b), cot(a - c, b - c)])
    areas = 0.5 * numpy.abs((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0])
    return edges, weights, areas


def directional(edges, rest, warp, weft):
    """The rigidity felt along each edge: an edge along the warp (v) curves the warp yarns."""
    direction = rest[edges[:, 1]] - rest[edges[:, 0]]
    direction = direction / numpy.maximum(numpy.linalg.norm(direction, axis=1), 1e-12)[:, None]
    return warp * direction[:, 1] ** 2 + weft * direction[:, 0] ** 2


class Bending:
    """Energy (1/2) sum_i |(L x)_i|^2 / A_i over the vertices off the free edges and seams, where L is the cotangent
    Laplacian with each edge weight scaled by the square root of the rigidity along it. (L x)_i is A_i times the mean
    curvature normal, so a sheet bent to curvature k stores (B / 2) k^2 per unit area, whatever the mesh direction."""

    def __init__(self, triangles, rest, warp, weft, hinges=(), curved=None):
        edges, weights, areas = cotangent_edges(triangles, rest)
        self.count = len(rest)
        self.edges = edges
        self.weights = weights * numpy.sqrt(directional(edges, rest, warp, weft))
        vertex_area = numpy.bincount(triangles.ravel(), weights=numpy.repeat(areas / 3.0, 3), minlength=self.count)
        active = numpy.ones(self.count, dtype=bool)
        active[numpy.asarray(list(hinges), dtype=numpy.int64)] = False
        self.inverse_area = numpy.where(active & (vertex_area > 0.0), 1.0 / numpy.maximum(vertex_area, 1e-18), 0.0)
        self.curved = None if curved is None else self.laplacian(curved)

    def laplacian(self, points):
        difference = (points[self.edges[:, 1]] - points[self.edges[:, 0]]) * self.weights[:, None]
        return scatter(self.edges[:, 0], difference, self.count) - scatter(self.edges[:, 1], difference, self.count)

    def curvature(self, points):
        values = self.laplacian(points)
        return values if self.curved is None else values - self.curved

    def stiffness(self, values):
        """K v = L^T A^-1 L v, the bending stiffness matrix applied to a field of vectors."""
        scaled = self.laplacian(values) * self.inverse_area[:, None]
        difference = (scaled[self.edges[:, 1]] - scaled[self.edges[:, 0]]) * self.weights[:, None]
        return scatter(self.edges[:, 0], difference, self.count) - scatter(self.edges[:, 1], difference, self.count)

    def forces(self, points):
        """Minus the gradient: -L^T A^-1 (L x - L x_rest)."""
        scaled = self.curvature(points) * self.inverse_area[:, None]
        difference = (scaled[self.edges[:, 1]] - scaled[self.edges[:, 0]]) * self.weights[:, None]
        return -(scatter(self.edges[:, 0], difference, self.count) - scatter(self.edges[:, 1], difference, self.count))

    def energy(self, points):
        values = self.curvature(points)
        return 0.5 * float(((values * values).sum(axis=1) * self.inverse_area).sum())

    def diagonal(self):
        """The diagonal of K: L_ii^2 / A_i plus L_ji^2 / A_j over the neighbours j."""
        a, b, w = self.edges[:, 0], self.edges[:, 1], self.weights
        own = numpy.bincount(a, weights=w, minlength=self.count) + numpy.bincount(b, weights=w, minlength=self.count)
        squares = w * w
        neighbours = numpy.bincount(a, weights=squares * self.inverse_area[b], minlength=self.count) + numpy.bincount(b, weights=squares * self.inverse_area[a], minlength=self.count)
        return own * own * self.inverse_area + neighbours
