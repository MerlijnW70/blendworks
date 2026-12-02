import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

import numpy

from blendworks_bridge.packs.cover import cover_kernels as kernels
from blendworks_bridge.core import kernel_loader

THREADS = (1, 4)


def kernels_loaded():
    assert kernel_loader.kernels() is not None, "the native kernel library is not loaded; build it with npm run build:kernels"


def points(rng, count, scale=40.0):
    return rng.normal(0.0, scale, (count, 3))


def test_view_distances_equal_the_reference_to_the_bit(bridge):
    kernels_loaded()
    rng = numpy.random.default_rng(3)
    for count, origins in ((1, 1), (1000, 1), (50_001, 3)):
        given, centres = points(rng, count), points(rng, origins, 10.0)
        expected = kernels.view_distances(given, centres, engine="python")
        for threads in THREADS:
            assert numpy.array_equal(kernels.view_distances(given, centres, threads, "kernels"), expected), (count, origins, threads)


def test_triangle_gaps_equal_the_reference_to_the_bit(bridge):
    kernels_loaded()
    rng = numpy.random.default_rng(5)
    corners = points(rng, 3 * 40_000).reshape(-1, 3, 3)
    corners[::7] = corners[::7, :1]
    centres = points(rng, 2, 15.0)
    expected = kernels.triangle_gaps(corners, centres, engine="python")
    for threads in THREADS:
        assert numpy.array_equal(kernels.triangle_gaps(corners, centres, threads, "kernels"), expected), threads


def test_box_gaps_equal_the_reference_to_the_bit(bridge):
    kernels_loaded()
    rng = numpy.random.default_rng(7)
    given = points(rng, 30_000, 5.0)
    lows = points(rng, 4, 3.0)
    highs = lows + rng.uniform(0.5, 4.0, (4, 3))
    gaps, enclosed = kernels.box_gaps(given, lows, highs, engine="python")
    assert enclosed.any() and (~enclosed).any()
    for threads in THREADS:
        found_gaps, found_enclosed = kernels.box_gaps(given, lows, highs, threads, "kernels")
        assert numpy.array_equal(found_gaps, gaps) and numpy.array_equal(found_enclosed, enclosed), threads


def test_nearest_distances_equal_a_kdtree_to_the_bit(bridge):
    kernels_loaded()
    rng = numpy.random.default_rng(13)
    samples = numpy.concatenate([rng.normal(0.0, 30.0, (5000, 2)), rng.uniform(-200.0, -150.0, (50, 2))])
    queries = numpy.concatenate([rng.normal(0.0, 60.0, (40_000, 2)), rng.uniform(500.0, 900.0, (200, 2)), samples[:100]])
    expected = kernels.nearest_distances(samples, queries, engine="python")
    for threads in THREADS:
        assert numpy.array_equal(kernels.nearest_distances(samples, queries, threads, "kernels"), expected), threads
    one = kernels.nearest_distances(samples[:1], queries[:500], 2, "kernels")
    assert numpy.array_equal(one, kernels.nearest_distances(samples[:1], queries[:500], engine="python"))


def terrain_and_soup(rng):
    rows = columns = 60
    row, column = numpy.mgrid[0:rows, 0:columns].astype(float)
    grid = numpy.column_stack([column.ravel() * 0.37 + 120.0, row.ravel() * 0.41 - 80.0, numpy.sin(row.ravel() / 5.0) + 0.1 * rng.normal(size=rows * columns)])
    corner = (row[:-1, :-1] * columns + column[:-1, :-1]).astype(int).ravel()
    quads = numpy.stack([corner, corner + 1, corner + columns + 1, corner + columns], axis=1)
    triangles = numpy.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])
    soup = rng.normal(0.0, 4.0, (900, 3)) + [128.0, -70.0, 2.0]
    coords = numpy.concatenate([grid, soup]).astype(numpy.float32).astype(numpy.float64)
    return coords, numpy.concatenate([triangles, len(grid) + numpy.arange(900).reshape(-1, 3)]), len(grid)


def closed_ball(centre, radius, rings=24, segments=40):
    polar = numpy.linspace(0.0, numpy.pi, rings + 1)[1:-1]
    around = numpy.linspace(0.0, 2.0 * numpy.pi, segments, endpoint=False)
    ring = numpy.stack([numpy.outer(numpy.sin(polar), numpy.cos(around)), numpy.outer(numpy.sin(polar), numpy.sin(around)), numpy.repeat(numpy.cos(polar)[:, None], segments, axis=1)], axis=2).reshape(-1, 3)
    coords = numpy.concatenate([[[0.0, 0.0, 1.0]], ring, [[0.0, 0.0, -1.0]]]) * radius + centre
    faces, last = [], len(coords) - 1
    for step in range(segments):
        nxt = (step + 1) % segments
        faces.append([0, 1 + step, 1 + nxt])
        faces.append([last, 1 + (rings - 2) * segments + nxt, 1 + (rings - 2) * segments + step])
        for band in range(rings - 2):
            a, b = 1 + band * segments + step, 1 + band * segments + nxt
            faces.extend([[a, a + segments, b + segments], [a, b + segments, b]])
    return coords.astype(numpy.float32).astype(numpy.float64), numpy.array(faces)


def test_triangle_distances_equal_a_bvh_tree_to_the_bit(bridge):
    kernels_loaded()
    rng = numpy.random.default_rng(17)
    coords, triangles, _ = terrain_and_soup(rng)
    queries = numpy.concatenate([coords[rng.integers(0, len(coords), 3000)] + rng.normal(0.0, 0.05, (3000, 3)), coords[:500], rng.uniform([110.0, -90.0, -5.0], [150.0, -50.0, 8.0], (20_000, 3)), [[400.0, 300.0, 50.0]]])
    expected = kernels.triangle_distances(coords, triangles, queries, engine="python")
    tree = kernels.TriangleTree(coords, triangles, "kernels")
    for threads in THREADS:
        for found in (kernels.triangle_distances(coords, triangles, queries, threads, "kernels"), tree.distances(queries, threads), tree.distances(queries[::-1], threads)[::-1]):
            assert numpy.array_equal(found, expected), (threads, int(numpy.count_nonzero(found != expected)))


def test_ray_hits_equal_a_bvh_tree_to_the_bit(bridge):
    kernels_loaded()
    rng = numpy.random.default_rng(23)
    coords, triangles, grid = terrain_and_soup(rng)
    vertices = coords[:grid] + [0.0, 0.0, 3.0]
    edges = 0.5 * (coords[:grid - 61] + coords[61:grid]) + [0.0, 0.0, 3.0]
    scattered = rng.uniform([110.0, -90.0, -6.0], [150.0, -50.0, 9.0], (12_000, 3))
    origins = numpy.concatenate([vertices, edges, scattered, [[400.0, 300.0, 50.0]]])
    down = numpy.tile([0.0, 0.0, -1.0], (len(vertices) + len(edges), 1))
    tilted = down[: len(vertices)] + rng.normal(0.0, 0.2, (len(vertices), 3))
    wild = rng.normal(0.0, 1.0, (len(scattered) + 1, 3))
    tree = kernels.TriangleTree(coords, triangles, "kernels")
    reference = kernels.TriangleTree(coords, triangles, "python")
    cases = ((numpy.concatenate([down, wild]), None), (numpy.concatenate([tilted, -down[len(vertices):], wild]), rng.uniform(0.0, 8.0, len(origins))))
    for directions, lengths in cases:
        expected = reference.rays(origins, directions, lengths)
        assert len(origins) // 4 < numpy.isfinite(expected[:, 0]).sum() < len(origins)
        for threads in THREADS:
            found = tree.rays(origins, directions, lengths, threads)
            assert numpy.array_equal(found, expected, equal_nan=True), (threads, int(numpy.count_nonzero(~((found == expected) | (numpy.isnan(found) & numpy.isnan(expected))))))


def test_crossings_equal_a_bvh_tree_to_the_bit(bridge):
    kernels_loaded()
    rng = numpy.random.default_rng(29)
    ball, faces = closed_ball(numpy.array([3.0, -2.0, 1.5]), 2.5)
    other, more = closed_ball(numpy.array([3.4, -1.8, 1.2]), 1.0, 12, 20)
    coords = numpy.concatenate([ball, other])
    triangles = numpy.concatenate([faces, len(ball) + more])
    points = numpy.concatenate([rng.uniform(-0.5, 6.5, (6000, 3)) + [0.0, -5.0, -2.0], ball[:200], ball[:200] - [0.0, 0.0, 1e-6], [[3.0, -2.0, 1.5]]])
    tree = kernels.TriangleTree(coords, triangles, "kernels")
    expected = kernels.TriangleTree(coords, triangles, "python").crossings(points, (0.0, 0.0, 1.0), 1e-5, 64)
    assert set(numpy.unique(expected).tolist()) >= {0, 1, 2, 3}
    for threads in THREADS:
        assert numpy.array_equal(tree.crossings(points, (0.0, 0.0, 1.0), 1e-5, 64, threads), expected), threads


def test_walk_times_and_paths_equal_the_reference_to_the_bit(bridge):
    kernels_loaded()
    rng = numpy.random.default_rng(11)
    rows, columns = 90, 70
    row, column = numpy.mgrid[0:rows, 0:columns].astype(float)
    heights = 0.4 * numpy.sin(row / 9.0) * 6.0 + 0.3 * column + rng.normal(0.0, 0.2, (rows, columns))
    water = numpy.zeros((rows, columns), dtype=bool)
    water[40:50, 10:35] = True
    trodden = rng.uniform(size=(rows, columns)) < 0.1
    walk = kernels.Walk(4.0, 1.0, 0.5, 6.0, 3.5, 0.05)
    for worn in (None, trodden):
        times, previous = kernels.walk_times(heights, water, worn, (5, 7), walk, "python")
        found_times, found_previous = kernels.walk_times(heights, water, worn, (5, 7), walk, "kernels")
        assert numpy.isinf(times).any() and numpy.isfinite(times).sum() > rows * columns // 2
        assert numpy.array_equal(found_times, times) and numpy.array_equal(found_previous, previous)


run(globals())
