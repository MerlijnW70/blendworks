import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

import bpy
import numpy

from blendworks_bridge.packs.vegetation.commands import tree_leaves as leaves_command
from blendworks_bridge.packs.vegetation.tree_instances import set_realized
from blendworks_bridge.core.limits import CLUSTER_INSTANCE_BYTES, MAX_MESH_VERTICES, MAX_SCENE_MEMORY
from blendworks_bridge.packs.vegetation.tree_foliage import place_sprays
from blendworks_bridge.packs.vegetation.tree_skeleton import from_property
from blendworks_bridge.packs.vegetation.tree_species import foliage_settings, form_of
from blendworks_bridge.packs.vegetation.tree_sprays import SprayStyle, vertex_bound
from blendworks_bridge.core.workers import peak_memory
from crown_helpers import crown_instances, grow, point_values

OAK = dict(preset="gnarled_oak", seed=7, points=4000, limit=0, height=18.0, trunk_height=3.2, crown_radius=11.0)
OAK_SKELETON_NODES = 4000
PROTOTYPE_VERTICES = 50_000
MEMORY_SLACK = 512 * 1024**2
TINTS = ("crown_hue", "crown_saturation", "crown_value", "crown_age")


def test_an_18_m_oak_with_a_full_skeleton_gets_its_whole_crown_under_the_memory_budget(bridge):
    bridge.ok("grow_tree", name="Oak", **OAK)
    skeleton = from_property(bpy.data.objects["Oak"])
    assert len(skeleton.positions) >= OAK_SKELETON_NODES
    settings = {"name": "Oak", "seed": 7, **foliage_settings("oak", {}, form_of(bpy.data.objects["Oak"]))}
    sprays = place_sprays(skeleton, settings)
    assert vertex_bound(SprayStyle(settings), len(sprays)) > MAX_MESH_VERTICES
    before = peak_memory()
    reply = bridge.ok("tree_leaves", name="Oak", leaves_name="Crown", species="oak", seed=7)
    grown = peak_memory() - before
    assert not reply["realized"] and reply["clusters"] == len(sprays)
    assert reply["triangles"] > reply["prototype_triangles"] * 100
    crown = bpy.data.objects["Crown"]
    assert len(crown.data.vertices) - reply["clusters"] < PROTOTYPE_VERTICES
    assert len(crown_instances(crown)) == reply["clusters"]
    assert grown < min(reply["clusters"] * CLUSTER_INSTANCE_BYTES + MEMORY_SLACK, MAX_SCENE_MEMORY.plain()), grown


def test_every_cluster_turns_scales_and_tints_its_prototype_through_instance_attributes(bridge):
    grow(bridge)
    reply = bridge.ok("tree_leaves", name="Grown", leaves_name="Crown", variants=6, seed=3)
    crown = bpy.data.objects["Crown"]
    assert reply["prototypes"] == 6
    instances = crown_instances(crown)
    scales = numpy.array([matrix.to_scale()[0] for _, matrix in instances])
    axes = numpy.array([list(matrix.col[0].xyz.normalized()) for _, matrix in instances])
    assert scales.std() / scales.mean() > 0.05
    assert numpy.linalg.norm(axes.mean(axis=0)) < 0.9
    assert len({mesh for mesh, _ in instances}) == 6
    for key in TINTS:
        assert point_values(crown, key).std() > 1e-3, key
    assert reply["variation"]["hue_spread"] > 0.0 and reply["variation"]["age_spread"] > 0.0


def test_the_crown_cap_counts_instances_and_the_realized_crown_keeps_the_vertex_cap(bridge):
    grow(bridge)
    reply = bridge.ok("tree_leaves", name="Grown", leaves_name="Crown")
    kept = leaves_command.MAX_LEAF_CLUSTERS
    leaves_command.MAX_LEAF_CLUSTERS = reply["clusters"] - 1
    try:
        message = bridge.refuse("tree_leaves", "bad_args", name="Grown", leaves_name="Over")
        assert "leaf_clusters" in message
        realized = bridge.ok("tree_leaves", name="Grown", leaves_name="Realized", realize=True)
        assert realized["realized"] and realized["clusters"] == reply["clusters"]
    finally:
        leaves_command.MAX_LEAF_CLUSTERS = kept
    assert len(bpy.data.objects["Realized"].data.polygons) == realized["triangles"]


def test_the_realized_switch_folds_the_tints_into_the_leaves(bridge):
    grow(bridge)
    bridge.ok("tree_leaves", name="Grown", leaves_name="Crown", seed=5, variants=1, variation={"hue": 0.1})
    crown = bpy.data.objects["Crown"]
    prototype = numpy.zeros(len(crown.data.polygons), dtype=numpy.float32)
    crown.data.attributes["leaf_hue"].data.foreach_get("value", prototype)
    set_realized(crown, True)
    mesh = crown.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    folded = numpy.zeros(len(mesh.polygons), dtype=numpy.float32)
    mesh.attributes["leaf_hue"].data.foreach_get("value", folded)
    per_cluster = len(prototype)
    shifts = folded.reshape(-1, per_cluster) - prototype[None]
    leafy = numpy.abs(prototype) > 0
    numpy.testing.assert_allclose(shifts[:, leafy].std(axis=1), 0.0, atol=1e-5)
    numpy.testing.assert_allclose(numpy.sort(shifts[:, leafy][:, 0]), numpy.sort(point_values(crown, "crown_hue")), atol=1e-5)
    assert not any(attribute.name.startswith(("crown_", "cluster_")) for attribute in mesh.attributes)
    set_realized(crown, False)


run(globals())
