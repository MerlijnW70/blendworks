"""Ground cover and meadow path kernels: the native kernel library when it is loaded, else the Python references, which compute
the same values with the same operations in the same order, so both give equal results to the bit."""

import heapq
import math

import numpy

from ...core import kernel_loader
from ...core.grid_steps import ROW_MAJOR
from ..terrain.terrain_kernels import chosen_kernels, threads_of


def points_of(values):
    return numpy.ascontiguousarray(numpy.asarray(values, dtype=numpy.float64).reshape(-1, 3))


def view_distances_reference(points, origins):
    return numpy.min([numpy.linalg.norm(points - origin, axis=1) for origin in origins], axis=0)


def triangle_gaps_reference(corners, origins):
    centres = corners.mean(axis=1)
    spans = numpy.linalg.norm(corners - centres[:, None, :], axis=2).max(axis=1)
    return view_distances_reference(centres, origins) - spans


def box_gaps_reference(points, lows, highs):
    gaps = numpy.full(len(points), numpy.inf)
    enclosed = numpy.zeros(len(points), dtype=bool)
    for low, high in zip(lows, highs):
        outside = numpy.maximum(numpy.maximum(low - points, points - high), 0.0)
        gap = numpy.linalg.norm(outside, axis=1)
        gaps = numpy.minimum(gaps, gap)
        enclosed |= gap == 0.0
    return gaps, enclosed


def view_distances(points, origins, threads=None, engine="auto"):
    """The distance of every point to the nearest origin."""
    points, origins = points_of(points), points_of(origins)
    core = chosen_kernels(engine)
    if core is None or not len(points):
        return view_distances_reference(points, origins)
    out = numpy.zeros(len(points))
    core.call("bw_view_distances", threads_of(threads), kernel_loader.describe(points), kernel_loader.describe(origins), kernel_loader.describe(out))
    return out


def triangle_gaps(corners, origins, threads=None, engine="auto"):
    """Per triangle (n, 3, 3), the distance from the nearest origin to its centre less its bounding sphere's radius."""
    corners = numpy.ascontiguousarray(numpy.asarray(corners, dtype=numpy.float64).reshape(-1, 3, 3))
    origins = points_of(origins)
    core = chosen_kernels(engine)
    if core is None or not len(corners):
        return triangle_gaps_reference(corners, origins)
    out = numpy.zeros(len(corners))
    core.call("bw_triangle_gaps", threads_of(threads), kernel_loader.describe(corners), kernel_loader.describe(origins), kernel_loader.describe(out))
    return out


def box_gaps(points, lows, highs, threads=None, engine="auto"):
    """Per point, the distance to the nearest box [low, high] and whether it lies in one."""
    points = points_of(points)
    lows, highs = points_of(lows), points_of(highs)
    core = chosen_kernels(engine)
    if core is None or not len(points):
        return box_gaps_reference(points, lows, highs)
    gaps = numpy.zeros(len(points))
    enclosed = numpy.zeros(len(points), dtype=numpy.int32)
    core.call("bw_box_gaps", threads_of(threads), kernel_loader.describe(points), kernel_loader.describe(lows), kernel_loader.describe(highs), kernel_loader.describe(gaps), kernel_loader.describe(enclosed))
    return gaps, enclosed.astype(bool)


def plane_points(values):
    return numpy.ascontiguousarray(numpy.asarray(values, dtype=numpy.float64).reshape(-1, 2))


def nearest_distances_reference(samples, points):
    from mathutils.kdtree import KDTree

    tree = KDTree(len(samples))
    for index, (x, y) in enumerate(samples.tolist()):
        tree.insert((x, y, 0.0), index)
    tree.balance()
    return numpy.array([tree.find((x, y, 0.0))[2] for x, y in points.tolist()], dtype=numpy.float64)


def nearest_distances(samples, points, threads=None, engine="auto"):
    """Per point (x, y), the horizontal distance to the nearest sample (x, y), equal to the bit to what a
    mathutils.kdtree.KDTree of the samples at z 0 finds: single-precision coordinates and distances."""
    samples, points = plane_points(samples), plane_points(points)
    if not len(samples):
        raise ValueError("nearest_distances needs at least one sample")
    core = chosen_kernels(engine)
    if core is None or not len(points):
        return nearest_distances_reference(samples, points)
    out = numpy.zeros(len(points))
    core.call("bw_nearest_distances", threads_of(threads), kernel_loader.describe(samples), kernel_loader.describe(points), kernel_loader.describe(out))
    return out


def triangle_distances_reference(coords, triangles, points):
    from mathutils.bvhtree import BVHTree

    tree = BVHTree.FromPolygons(coords.tolist(), triangles.tolist())
    return numpy.array([tree.find_nearest(point)[3] for point in points.tolist()], dtype=numpy.float64)


class TriangleTree:
    """A mesh's triangles (vertex indices into coords) searched for the nearest triangle of many points: the native kernel library
    builds its tree once and every distances call reuses it; without the core, Blender's BVHTree of the mesh."""

    def __init__(self, coords, triangles, engine="auto"):
        self.coords = points_of(coords)
        self.triangles = numpy.ascontiguousarray(numpy.asarray(triangles).reshape(-1, 3), dtype=numpy.int32)
        if not len(self.triangles):
            raise ValueError("a triangle tree needs at least one triangle")
        self.core = chosen_kernels(engine)
        if self.core is None:
            return
        room = 2 * len(self.triangles)
        self.bounds = numpy.zeros(6 * room)
        self.links = numpy.zeros(3 * room, dtype=numpy.int32)
        self.order = numpy.zeros(len(self.triangles), dtype=numpy.int32)
        nodes = kernel_loader.I64(0)
        self.core.call("bw_triangle_tree", kernel_loader.describe(self.coords), kernel_loader.describe(self.triangles), kernel_loader.describe(self.bounds),
                       kernel_loader.describe(self.links), kernel_loader.describe(self.order), nodes)
        self.nodes = int(nodes.value)

    def distances(self, points, threads=None):
        """Per point, the distance to the nearest triangle, equal to the bit to what
        mathutils.bvhtree.BVHTree.FromPolygons(coords, triangles).find_nearest gives: single-precision coordinates, the
        closest point by Blender's own region test and a single-precision distance."""
        points = points_of(points)
        if self.core is None or not len(points):
            return triangle_distances_reference(self.coords, self.triangles, points)
        out = numpy.zeros(len(points))
        self.core.call("bw_tree_distances", threads_of(threads), kernel_loader.describe(self.coords), kernel_loader.describe(self.triangles), kernel_loader.describe(self.bounds),
                       kernel_loader.describe(self.links), kernel_loader.describe(self.order), self.nodes, kernel_loader.describe(points), kernel_loader.describe(out))
        return out


    def blender_tree(self):
        """Blender's BVHTree of the same mesh, which the references cast through."""
        if getattr(self, "built", None) is None:
            from mathutils.bvhtree import BVHTree

            self.built = BVHTree.FromPolygons(self.coords.tolist(), self.triangles.tolist())
        return self.built

    def stored(self):
        return (kernel_loader.describe(self.coords), kernel_loader.describe(self.triangles), kernel_loader.describe(self.bounds), kernel_loader.describe(self.links),
                kernel_loader.describe(self.order), self.nodes)

    def rays(self, origins, directions, lengths=None, threads=None):
        """Per ray, the hit point BVHTree.ray_cast(origin, direction, length) returns, NaN where it misses, equal to the
        bit: Blender's leaf box and watertight triangle tests in single precision, the nearest hit kept."""
        origins, directions = points_of(origins), points_of(directions)
        if self.core is None or not len(origins):
            return ray_hits_reference(self.blender_tree(), origins, directions, lengths)
        reach = numpy.zeros(0) if lengths is None else numpy.ascontiguousarray(lengths, dtype=numpy.float64)
        out = numpy.zeros((len(origins), 3))
        self.core.call("bw_tree_rays", threads_of(threads), *self.stored(), kernel_loader.describe(origins), kernel_loader.describe(directions), kernel_loader.describe(reach),
                       kernel_loader.describe(out))
        return out

    def crossings(self, points, direction, step, limit, threads=None):
        """Per point, how many surfaces a ray along direction crosses, at most limit, each next ray starting step past
        the last hit as mathutils vectors compute hit + direction * step."""
        points = points_of(points)
        if self.core is None or not len(points):
            return crossings_reference(self.blender_tree(), points, direction, step, limit)
        walk = numpy.array([*direction, step], dtype=numpy.float64)
        out = numpy.zeros(len(points), dtype=numpy.int32)
        self.core.call("bw_tree_crossings", threads_of(threads), *self.stored(), kernel_loader.describe(points), kernel_loader.describe(walk), int(limit),
                       kernel_loader.describe(out))
        return out.astype(numpy.int64)


def ray_hits_reference(tree, origins, directions, lengths=None):
    missed = (numpy.nan, numpy.nan, numpy.nan)
    if lengths is None:
        casts = (tree.ray_cast(origin, direction) for origin, direction in zip(origins.tolist(), directions.tolist()))
    else:
        casts = (tree.ray_cast(origin, direction, length) for origin, direction, length in zip(origins.tolist(), directions.tolist(), numpy.asarray(lengths).tolist()))
    return numpy.array([missed if hit is None else hit[:] for hit, _, _, _ in casts], dtype=numpy.float64).reshape(-1, 3)


def crossings_reference(tree, points, direction, step, limit):
    from mathutils import Vector

    along = Vector(direction)
    counts = numpy.zeros(len(points), dtype=numpy.int64)
    for index, point in enumerate(points.tolist()):
        origin = Vector(point)
        for _ in range(limit):
            hit, _, _, _ = tree.ray_cast(origin, along)
            if hit is None:
                break
            counts[index] += 1
            origin = hit + along * step
    return counts


def triangle_distances(coords, triangles, points, threads=None, engine="auto"):
    """TriangleTree(coords, triangles).distances(points), for one set of points."""
    return TriangleTree(coords, triangles, engine).distances(points, threads)


class Walk:
    """Tobler's hiking function over grid cells of `cell` metres: steps steeper than `steepest` are closed and trodden
    cells are walked in trail_discount of the time."""

    def __init__(self, cell, steepest, trail_discount, speed, rate, offset):
        self.cell, self.steepest, self.trail_discount = cell, steepest, trail_discount
        self.speed, self.rate, self.offset = speed, rate, offset

    def values(self):
        return numpy.array([self.cell, self.steepest, self.trail_discount, self.speed, self.rate, self.offset])

    def step(self, rise, run):
        if abs(rise) / run > self.steepest:
            return math.inf
        speed = self.speed * math.exp(-self.rate * abs(rise / run + self.offset))
        return run / 1000.0 / speed


def walk_times_reference(heights, water, trodden, start, walk):
    rows, columns = heights.shape
    times = numpy.full((rows, columns), math.inf)
    previous = numpy.full((rows, columns, 2), -1, dtype=numpy.int64)
    times[start] = 0.0
    queue = [(0.0, start[0], start[1])]
    while queue:
        time, row, column = heapq.heappop(queue)
        if time > times[row, column]:
            continue
        for dr, dc in ROW_MAJOR:
            r, c = row + dr, column + dc
            if r < 0 or c < 0 or r >= rows or c >= columns or water[r, c]:
                continue
            step = walk.step(float(heights[r, c] - heights[row, column]), walk.cell * math.hypot(dr, dc))
            if trodden is not None and trodden[r, c]:
                step *= walk.trail_discount
            total = time + step
            if total < times[r, c]:
                times[r, c] = total
                previous[r, c] = (row, column)
                heapq.heappush(queue, (total, r, c))
    return times, previous


def walk_times(heights, water, trodden, start, walk, engine="auto"):
    """Least walking time from start to every cell (Dijkstra) and each cell's predecessor (row, column), -1 where none."""
    heights = numpy.ascontiguousarray(heights, dtype=numpy.float64)
    core = chosen_kernels(engine)
    if core is None:
        return walk_times_reference(heights, water, trodden, start, walk)
    rows, columns = heights.shape
    flags = numpy.ascontiguousarray(water, dtype=numpy.int32)
    worn = numpy.ascontiguousarray(trodden, dtype=numpy.int32) if trodden is not None else numpy.zeros(0, dtype=numpy.int32)
    times = numpy.zeros((rows, columns))
    previous = numpy.zeros((rows, columns, 2), dtype=numpy.int32)
    core.call("bw_walk_times", rows, columns, kernel_loader.describe(heights), kernel_loader.describe(flags), kernel_loader.describe(worn), int(start[0]), int(start[1]),
              kernel_loader.describe(walk.values()), kernel_loader.describe(times), kernel_loader.describe(previous))
    return times, previous.astype(numpy.int64)
