"""Ground cover sampling: view, candidate points, usable areas and barycentric draws."""

import numpy
from mathutils.bvhtree import BVHTree

from .cover_kernels import TriangleTree, triangle_gaps, view_distances
from .cover_lod import far_fade
from .cover_pieces import view_pieces
from ..render import pixel_footprint
from ..modelling.scatter_surface import DEGENERATE_AREA

PERSPECTIVE = (1.0, 0.0)
CLUMP_REACH = 4.0
SNAP_SIDEWAYS = 0.5
MAX_RELIEF = 3.0


class View:
    def __init__(self, origins, near, far, footprints=None):
        self.footprints = list(footprints) if footprints else [PERSPECTIVE]
        self.origins = None if origins is None else numpy.asarray(origins, dtype=float).reshape(-1, 3)
        self.origin = None if origins is None else self.origins[0]
        self.near = near
        self.far = far
        self.gaps = {}

    def distances(self, points):
        if self.origin is None:
            return numpy.zeros(len(points))
        return view_distances(points, self.origins)

    def falloff(self, distances, factor):
        if self.origin is None:
            return numpy.full(len(distances), factor)
        reach = factor * self.near
        detail = numpy.max([pixel_footprint.detail_ratio(footprint, reach, numpy.maximum(distances, 1e-9)) for footprint in self.footprints], axis=0)
        values = numpy.minimum(1.0, detail**2)
        return values * far_fade(distances, self.far)


class Candidates:
    def __init__(self, points, triangle, weights, bound):
        self.points = points
        self.triangle = triangle
        self.weights = weights
        self.bound = bound

    def __len__(self):
        return len(self.points)

    def subset(self, keep):
        return Candidates(self.points[keep], self.triangle[keep], self.weights[keep], self.bound[keep])


def view_gaps(surface, view):
    """Per triangle, the distance from the view to the triangle's bounding sphere, before any margin; it depends only on
    the surface and the view, so it is measured once per pair and every reach after it only rescales it."""
    cached = view.gaps.get(id(surface))
    if cached is not None and cached[0] is surface:
        return cached[1]
    gaps = triangle_gaps(surface.corners, view.origins)
    view.gaps[id(surface)] = (surface, gaps)
    return gaps


def triangle_reach(surface, view, factor, margin=0.0):
    if view.origin is None:
        return numpy.full(len(surface.areas), factor)
    nearest = numpy.maximum(0.0, view_gaps(surface, view) - margin)
    return view.falloff(nearest, factor)


def pieces_of(surface, view):
    key = ("pieces", id(surface))
    cached = view.gaps.get(key)
    if cached is not None and cached[0] is surface:
        return cached[1]
    pieces = view_pieces(surface, view.origins, view_gaps(surface, view))
    view.gaps[key] = (surface, pieces)
    return pieces


def piece_reach(surface, view, factor, margin=0.0):
    pieces = pieces_of(surface, view)
    return pieces, view.falloff(numpy.maximum(0.0, pieces.gaps - margin), factor) * pieces.seen


def usable_areas(surface):
    return numpy.where(surface.areas > DEGENERATE_AREA, surface.areas, 0.0)


def expected_count(surface, view, factor, density, margin=0.0, share=None):
    """Elements expected at the bound: density times area times the falloff, and times share, an upper bound of the
    population's masks per triangle, when one is known."""
    if view.origin is None:
        weights = usable_areas(surface) * triangle_reach(surface, view, factor, margin)
        return float(density * numpy.sum(weights if share is None else weights * share))
    pieces, reach = piece_reach(surface, view, factor, margin)
    weights = pieces.areas * reach
    if share is not None:
        weights = weights * share[pieces.parent]
    return float(density * numpy.sum(weights))


def sampling_reach(surface, view, factor, margin=0.0):
    if view.origin is None:
        return numpy.arange(len(surface.areas)), None, triangle_reach(surface, view, factor, margin), usable_areas(surface)
    pieces, reach = piece_reach(surface, view, factor, margin)
    return pieces.parent, pieces, reach, pieces.areas


def piece_points(rng, pieces, piece, count):
    inside = barycentric_draws(rng, count)
    return inside if pieces is None else pieces.parent_weights(piece, inside)


def barycentric_draws(rng, count):
    root = numpy.sqrt(rng.uniform(size=count))
    second = rng.uniform(size=count)
    return numpy.column_stack([1.0 - root, root * (1.0 - second), root * second])


def weighted_triangles(rng, weights, count):
    cumulative = numpy.cumsum(weights)
    picks = numpy.searchsorted(cumulative, rng.uniform(size=count) * cumulative[-1], side="right")
    return numpy.minimum(picks, len(weights) - 1)


def uniform_candidates(surface, rng, density, view, factor, share=None):
    parent, pieces, reach, areas = sampling_reach(surface, view, factor)
    if share is not None:
        reach = reach * share[parent]
    expected = density * areas * reach
    total = float(expected.sum())
    count = int(rng.poisson(total)) if total > 0 else 0
    if count == 0:
        return empty_candidates()
    piece = weighted_triangles(rng, expected, count)
    triangle = parent[piece]
    weights = piece_points(rng, pieces, piece, count)
    return Candidates(surface.positions(triangle, weights), triangle, weights, reach[piece])


def empty_candidates():
    return Candidates(numpy.zeros((0, 3)), numpy.zeros(0, dtype=numpy.int64), numpy.zeros((0, 3)), numpy.zeros(0))


def surface_tree(surface):
    """Blender's tree of the surface triangles, built from each vertex once: the triangles, their order and their
    coordinates are those of the corners, so every query finds what a tree of the corners would."""
    _, first, inverse = numpy.unique(surface.vertex_ids.ravel(), return_index=True, return_inverse=True)
    coords = surface.corners.reshape(-1, 3)[first]
    return BVHTree.FromPolygons(coords.tolist(), inverse.reshape(-1, 3).tolist())


def surface_triangles(surface):
    """The surface triangles' own tree for ray casts, built once per surface; its hits equal those of surface_tree."""
    cached = getattr(surface, "ray_triangles", None)
    if cached is None:
        cached = TriangleTree(surface.corners.reshape(-1, 3), numpy.arange(3 * len(surface.corners)).reshape(-1, 3))
        surface.ray_triangles = cached
    return cached


def tangent_frames(normals):
    other = numpy.where((numpy.abs(normals[:, 0]) < 0.9)[:, None], numpy.array([1.0, 0.0, 0.0]), numpy.array([0.0, 1.0, 0.0]))
    first = other - normals * numpy.einsum("ij,ij->i", other, normals)[:, None]
    first /= numpy.linalg.norm(first, axis=1)[:, None]
    return first, numpy.cross(normals, first)


def barycentric_of(points, corners):
    a, b, c = corners[:, 0], corners[:, 1], corners[:, 2]
    v0, v1, v2 = b - a, c - a, points - a
    d00 = numpy.einsum("ij,ij->i", v0, v0)
    d01 = numpy.einsum("ij,ij->i", v0, v1)
    d11 = numpy.einsum("ij,ij->i", v1, v1)
    d20 = numpy.einsum("ij,ij->i", v2, v0)
    d21 = numpy.einsum("ij,ij->i", v2, v1)
    denominator = numpy.where(numpy.abs(d00 * d11 - d01 * d01) > 1e-30, d00 * d11 - d01 * d01, 1e-30)
    second = (d11 * d20 - d01 * d21) / denominator
    third = (d00 * d21 - d01 * d20) / denominator
    weights = numpy.column_stack([1.0 - second - third, second, third])
    weights = numpy.clip(weights, 0.0, 1.0)
    return weights / weights.sum(axis=1)[:, None]


def nearest_on_surface(tree, points):
    """Blender's nearest surface point and face for every point, (0, 0, 0) and -1 where there is none."""
    locations, faces = [], []
    nearest = tree.find_nearest
    for point in points.tolist():
        location, _, face, _ = nearest(point)
        if location is None:
            locations.append((0.0, 0.0, 0.0))
            faces.append(-1)
        else:
            locations.append(location[:])
            faces.append(face)
    return numpy.array(locations, dtype=numpy.float64).reshape(-1, 3), numpy.array(faces, dtype=numpy.int64)


def clumped_candidates(surface, tree, rng, density, clumping, view, factor):
    sigma = 0.5 * clumping["radius"]
    per_clump = clumping["per_clump"]
    parent, pieces, reach, areas = sampling_reach(surface, view, factor, CLUMP_REACH * sigma)
    expected = density / per_clump * areas * reach
    total = float(expected.sum())
    parents = int(rng.poisson(total)) if total > 0 else 0
    if parents == 0:
        return empty_candidates()
    piece = weighted_triangles(rng, expected, parents)
    triangle = parent[piece]
    centres = surface.positions(triangle, piece_points(rng, pieces, piece, parents))
    sizes = rng.poisson(per_clump, parents)
    owner = numpy.repeat(numpy.arange(parents), sizes)
    first, second = tangent_frames(surface.normals[triangle[owner]])
    offsets = rng.normal(0.0, sigma, (len(owner), 2))
    wanted = centres[owner] + first * offsets[:, :1] + second * offsets[:, 1:]
    found, faces = nearest_on_surface(tree, wanted)
    away = wanted - found
    normals = surface.normals[triangle[owner]]
    relief = numpy.einsum("ij,ij->i", away, normals)
    sideways = numpy.linalg.norm(away - normals * relief[:, None], axis=1)
    keep = numpy.nonzero((faces >= 0) & (sideways <= SNAP_SIDEWAYS * sigma + 1e-4) & (numpy.abs(relief) <= MAX_RELIEF * sigma + 1e-4))[0]
    if not len(keep):
        return empty_candidates()
    points, triangles = found[keep], faces[keep]
    weights = barycentric_of(points, surface.corners[triangles])
    return Candidates(surface.positions(triangles, weights), triangles, weights, reach[piece[owner[keep]]])
