"""Batched scene rays meet what scene.ray_cast meets, at the same distance, on random rays through objects and instances."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np
from mathutils import Vector

from harness import run

from blendworks_bridge.packs.render.camera_rays import SceneRays

RAYS = 3000
DISTANCE_TOLERANCE = 1e-4


def scene(bridge):
    bridge.ok("add_primitive", type="plane", name="Floor", size=40.0)
    bridge.ok("add_primitive", type="sphere", name="Ball", radius=1.5, location=[3.0, 2.0, 1.5])
    bridge.ok("add_primitive", type="cube", name="Block", size=2.0, location=[-4.0, -3.0, 1.0], rotation=[0.0, 0.0, 30.0])
    bridge.ok("add_primitive", type="torus", name="Ring", radius=2.0, minor_radius=0.4, location=[0.0, 6.0, 2.0], rotation=[90.0, 0.0, 0.0])
    bridge.ok("add_primitive", type="cone", name="Spike", radius=0.6, depth=2.0, location=[0.0, 0.0, 1.0])
    bridge.ok("instances", source="Spike", circle={"centre": [0.0, 0.0, 1.0], "radius": 8.0, "count": 12}, name="Spikes")
    bpy.context.view_layer.update()


def reference(depsgraph, origins, directions, lengths):
    names, distances = [], []
    for origin, direction, length in zip(origins.tolist(), directions.tolist(), lengths.tolist()):
        hit, location, _, _, obj, _ = bpy.context.scene.ray_cast(depsgraph, Vector(origin), Vector(direction), distance=length)
        names.append(obj.original.name if hit else None)
        distances.append((location - Vector(origin)).length if hit else np.inf)
    return names, np.array(distances)


def check(engine):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    generator = np.random.default_rng(7)
    origins = generator.uniform([-12.0, -12.0, 0.2], [12.0, 12.0, 6.0], (RAYS, 3))
    directions = generator.normal(size=(RAYS, 3))
    directions /= np.linalg.norm(directions, axis=1, keepdims=True)
    lengths = generator.uniform(2.0, 30.0, RAYS)
    rays = SceneRays(depsgraph, engine=engine)
    distances, owners = rays.cast(origins, directions, lengths)
    names = [rays.labels[owner] if owner >= 0 else None for owner in owners.tolist()]
    expected_names, expected = reference(depsgraph, origins, directions, lengths)
    assert sum(1 for name in names if name is not None) > RAYS // 4
    assert names == expected_names, [(index, a, b) for index, (a, b) in enumerate(zip(names, expected_names)) if a != b][:5]
    hit = np.isfinite(expected)
    assert np.abs(distances[hit] - expected[hit]).max() < DISTANCE_TOLERANCE
    assert not np.isfinite(distances[~hit]).any()


def test_native_scene_rays_match_scene_ray_cast(bridge):
    scene(bridge)
    check("kernels")


def test_python_scene_rays_match_scene_ray_cast(bridge):
    scene(bridge)
    check("python")


run(globals())
