import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "judge"))

from harness import run

from mathutils.bvhtree import BVHTree

import judge_native
from judge_rays import fixed_directions
from judge_surface import RayCaster
from blendworks_bridge.core import kernel_loader

CUBE_FACES = ((0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6), (0, 4, 5), (0, 5, 1), (1, 5, 6), (1, 6, 2), (2, 6, 7), (2, 7, 3), (3, 7, 4), (3, 4, 0))


def cube(vertices, triangles, centre, size):
    first = len(vertices)
    for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        vertices.append((centre[0] + x * size, centre[1] + y * size, centre[2] - size))
    for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        vertices.append((centre[0] + x * size, centre[1] + y * size, centre[2] + size))
    triangles.extend(tuple(first + corner for corner in face) for face in CUBE_FACES)


def crowded_cubes(seed):
    rng = random.Random(seed)
    vertices, triangles = [], []
    for _ in range(40):
        centre = (rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3))
        size = rng.choice((0.0001, 0.02, 0.1))
        cube(vertices, triangles, centre, size)
        if rng.random() < 0.4:
            cube(vertices, triangles, centre, size)
        if rng.random() < 0.3:
            cube(vertices, triangles, centre, size * 0.5)
    return vertices, triangles


def triangle_soup(seed):
    rng = random.Random(seed)
    vertices, triangles = [], []
    for _ in range(600):
        anchor = (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))
        first = len(vertices)
        for _ in range(3):
            vertices.append(tuple(value + rng.gauss(0, 0.2) for value in anchor))
        triangles.append((first, first + 1, first + 2))
    return vertices, triangles


def python_flags(vertices, triangles, faces, epsilon, tolerance):
    caster = RayCaster(BVHTree.FromPolygons(vertices, triangles, all_triangles=True), faces, fixed_directions(), epsilon, tolerance)
    return [caster.visible([vertices[vertex] for vertex in triangle], faces[index]) for index, triangle in enumerate(triangles)]


def kernel_loaded():
    judge_native.use(str(kernel_loader.configured_path()))
    assert judge_native.available(), f"the native kernel library did not load: {judge_native.STATE['reason']}"


def test_native_visibility_gives_the_python_ray_caster_verdict_for_every_triangle(bridge):
    kernel_loaded()
    verdicts = []
    for build, seed in ((crowded_cubes, 1), (crowded_cubes, 2), (triangle_soup, 3)):
        vertices, triangles = build(seed)
        faces = [index // 2 for index in range(len(triangles))]
        epsilon, tolerance = 2.0**-21, 1e-5
        expected = python_flags(vertices, triangles, faces, epsilon, tolerance)
        found = judge_native.visible_flags(vertices, triangles, faces, fixed_directions(), epsilon, tolerance, list(range(len(triangles))))
        assert found == expected, (build.__name__, seed, sum(1 for a, b in zip(found, expected) if a != b))
        verdicts.extend(expected)
    assert any(verdicts) and not all(verdicts)


def test_a_missing_kernel_library_leaves_the_python_ray_caster_in_charge(bridge):
    judge_native.use("")
    assert not judge_native.available() and judge_native.engine() == "python"
    judge_native.use(os.path.join(os.path.dirname(os.path.abspath(__file__)), "no-such-library"))
    assert not judge_native.available() and "no kernel library" in judge_native.STATE["reason"]


run(globals())
