"""Instanced tree crowns: a few leaf cluster prototypes placed as geometry-node instances, one transform per cluster.

The crown is one mesh object. Its faces are the prototypes (face attribute cluster_prototype names each one) and its
loose vertices are the clusters (cluster_point), each with its transform, prototype and tints as point attributes. A
geometry node group splits the prototypes into instances and places one on every cluster point, so the crown costs
the prototypes plus one point per cluster. The per-cluster tints become instance attributes that the leaf preset reads
with the Instancer attribute type; with the group's Realize input on they are added to the leaves' own attributes, so a
realized crown (exports, levels of detail) shades as the instanced one."""

import contextlib

import bpy
import numpy

from ..modelling.instance_nodes import get_input, named, set_input, socket_key, switch
from .tree_canopy import built_mesh, with_materials
from .tree_foliage import ATTRIBUTES, OUTER_VALUE, SHARED_SHARE, leaf_attributes, spray_matrix
from ..materials.tree_leaf_shader import INSTANCE_ATTRIBUTES
from .tree_sprays import Batch, Leaves, build_sprays
from ...core.util import link_object, require_free_name

GROUP_NAME = "Blendworks Tree Crown"
MODIFIER_NAME = "TreeCrown"
POINT = "cluster_point"
PROTOTYPE = "cluster_prototype"
VARIANT = "crown_variant"
TRANSFORM = "crown_transform"
AGE_SHIFT = 0.25
LEAF_FIELDS = ("blade", "shape", "curl", "fold", "origin", "axes")


class Prototypes:
    """The cluster prototypes of one crown: their meshes as one batch, their leaves and per-leaf attributes, and the
    first leaf of each prototype."""

    def __init__(self, parts):
        self.leaves = [leaves for _, leaves, _ in parts]
        self.counts = numpy.array([leaves.count for leaves in self.leaves])
        self.starts = numpy.concatenate([[0], numpy.cumsum(self.counts)[:-1]])
        self.triangles = numpy.array([len(batch.triangles) for batch, _, _ in parts])
        offsets = numpy.concatenate([[0], numpy.cumsum([len(batch.points) for batch, _, _ in parts])[:-1]])
        self.batch = Batch(
            numpy.vstack([batch.points for batch, _, _ in parts]),
            numpy.vstack([batch.triangles + offset for (batch, _, _), offset in zip(parts, offsets)]),
            numpy.vstack([batch.uvs for batch, _, _ in parts]),
            numpy.concatenate([batch.materials for batch, _, _ in parts]),
            numpy.concatenate([numpy.where(batch.leaf_of >= 0, batch.leaf_of + start, -1) for (batch, _, _), start in zip(parts, self.starts)]),
        )
        self.face_prototype = numpy.repeat(numpy.arange(len(parts)), self.triangles)
        self.attributes = {key: numpy.concatenate([own[key] for _, _, own in parts]) for key in ATTRIBUTES}


def build_prototypes(style, args, rng):
    """args["variants"] clusters built at the origin, each with its own leaves; the colour shared by a cluster's leaves
    is left to the instance tints, so a prototype carries only each leaf's own share."""
    parts = []
    for index in range(args["variants"]):
        batch, leaves = build_sprays(style, rng, numpy.identity(4)[None])
        own = leaf_attributes(numpy.random.default_rng([args["seed"], 13, index]), numpy.full(1, 0.5), leaves, args["variation"], args["shapes"], shared=0.0)
        parts.append((batch, leaves, own))
    return Prototypes(parts)


def instance_tints(rng, outer, variation, crown=None):
    """Per-cluster tints: the shared colour of a cluster's leaves, darker inside the crown, its age shifted by the season's
    young leaves, and how far it has coloured in autumn."""
    tone = rng.uniform(-1.0, 1.0, (len(outer), 4))
    young = 0.0 if crown is None else crown.young
    return {
        "crown_hue": variation["hue"] * SHARED_SHARE * tone[:, 0],
        "crown_saturation": variation["saturation"] * SHARED_SHARE * tone[:, 1],
        "crown_value": variation["value"] * (SHARED_SHARE * tone[:, 2] + OUTER_VALUE * (outer - 0.5)),
        "crown_age": variation["age"] * AGE_SHIFT * tone[:, 3] - young,
        "crown_autumn": numpy.zeros(len(outer)) if crown is None else crown.autumn,
    }


def point_attribute(mesh, name, data_type, values, field="value"):
    mesh.attributes.new(name, data_type, "POINT").data.foreach_set(field, numpy.ascontiguousarray(values).ravel())


def padded(values, before, shape=()):
    full = numpy.zeros((before + len(values),) + shape, dtype=values.dtype)
    full[before:] = values
    return full


def crown_mesh(name, prototypes, matrices, choice, tints):
    base = len(prototypes.batch.points)
    batch = prototypes.batch
    mesh = built_mesh(name, Batch(numpy.vstack([batch.points, matrices[:, :3, 3]]), batch.triangles, batch.uvs, batch.materials, batch.leaf_of), prototypes.attributes)
    mesh.attributes.new(PROTOTYPE, "INT", "FACE").data.foreach_set("value", prototypes.face_prototype.astype(numpy.int32))
    point_attribute(mesh, POINT, "BOOLEAN", padded(numpy.ones(len(matrices), dtype=bool), base))
    point_attribute(mesh, VARIANT, "INT", padded(choice.astype(numpy.int32), base))
    transforms = numpy.broadcast_to(numpy.identity(4, dtype=numpy.float32), (base + len(matrices), 4, 4)).copy()
    transforms[base:] = matrices
    point_attribute(mesh, TRANSFORM, "FLOAT4X4", transforms.transpose(0, 2, 1))
    for key, values in tints.items():
        point_attribute(mesh, key, "FLOAT", padded(values.astype(numpy.float32), base))
    return mesh


def math_node(tree, operation, first, second):
    node = tree.nodes.new("ShaderNodeMath")
    node.operation = operation
    tree.links.new(first, node.inputs[0])
    tree.links.new(second, node.inputs[1])
    return node.outputs["Value"]


def without(tree, geometry, pattern):
    node = tree.nodes.new("GeometryNodeRemoveAttribute")
    node.inputs["Pattern Mode"].default_value = "Wildcard"
    node.inputs["Name"].default_value = pattern
    tree.links.new(geometry, node.inputs["Geometry"])
    return node.outputs["Geometry"]


def realized_branch(tree, instances):
    """Realize the instances and fold each instance tint into its leaves' own attribute."""
    realize = tree.nodes.new("GeometryNodeRealizeInstances")
    tree.links.new(instances, realize.inputs["Geometry"])
    geometry = realize.outputs["Geometry"]
    for leaf, crown in INSTANCE_ATTRIBUTES.items():
        store = tree.nodes.new("GeometryNodeStoreNamedAttribute")
        store.data_type = "FLOAT"
        store.domain = "FACE"
        store.inputs["Name"].default_value = leaf
        tree.links.new(geometry, store.inputs["Geometry"])
        tree.links.new(math_node(tree, "ADD", named(tree, "FLOAT", leaf), named(tree, "FLOAT", crown)), store.inputs["Value"])
        geometry = store.outputs["Geometry"]
    return without(tree, without(tree, geometry, "crown_*"), "cluster_*")


def build_group():
    tree = bpy.data.node_groups.new(GROUP_NAME, "GeometryNodeTree")
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket("Realize", in_out="INPUT", socket_type="NodeSocketBool").default_value = False
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = tree.nodes, tree.links
    group_in = nodes.new("NodeGroupInput")
    group_out = nodes.new("NodeGroupOutput")
    separate = nodes.new("GeometryNodeSeparateGeometry")
    separate.domain = "POINT"
    links.new(group_in.outputs["Geometry"], separate.inputs["Geometry"])
    links.new(named(tree, "BOOLEAN", POINT), separate.inputs["Selection"])
    split = nodes.new("GeometryNodeSplitToInstances")
    split.domain = "FACE"
    links.new(without(tree, separate.outputs["Inverted"], "crown_*"), split.inputs["Geometry"])
    links.new(named(tree, "INT", PROTOTYPE), split.inputs["Group ID"])
    instancer = nodes.new("GeometryNodeInstanceOnPoints")
    instancer.inputs["Pick Instance"].default_value = True
    links.new(separate.outputs["Selection"], instancer.inputs["Points"])
    links.new(split.outputs["Instances"], instancer.inputs["Instance"])
    links.new(named(tree, "INT", VARIANT), instancer.inputs["Instance Index"])
    placed = nodes.new("GeometryNodeSetInstanceTransform")
    links.new(instancer.outputs["Instances"], placed.inputs["Instances"])
    links.new(named(tree, "FLOAT4X4", TRANSFORM), placed.inputs["Transform"])
    instances = placed.outputs["Instances"]
    links.new(switch(tree, "GEOMETRY", group_in.outputs["Realize"], instances, realized_branch(tree, instances)), group_out.inputs["Geometry"])
    return tree


def crown_group():
    tree = bpy.data.node_groups.get(GROUP_NAME)
    return tree if tree is not None else build_group()


def crown_modifier(obj):
    """The crown modifier of an instanced crown object, or None."""
    if obj.type != "MESH":
        return None
    modifier = obj.modifiers.get(MODIFIER_NAME)
    if modifier is None or modifier.type != "NODES" or modifier.node_group is None or not modifier.node_group.name.startswith(GROUP_NAME):
        return None
    try:
        socket_key(modifier, "Realize")
    except KeyError:
        return None
    return modifier


def set_realized(obj, value):
    """Switch an instanced crown between instances and one realized mesh; returns the previous state."""
    modifier = crown_modifier(obj)
    before = bool(get_input(modifier, "Realize"))
    set_input(modifier, "Realize", bool(value))
    obj.update_tag()
    return before


@contextlib.contextmanager
def crowns_realized(objects):
    """Realize the instanced crowns among objects for the duration, for tools that read evaluated meshes; yields their
    names."""
    saved = [(obj, set_realized(obj, True)) for obj in objects if crown_modifier(obj) is not None]
    try:
        yield [obj.name for obj, _ in saved]
    finally:
        for obj, before in saved:
            set_realized(obj, before)


def expanded_leaves(prototypes, choice):
    """The leaves of every cluster as the instances draw them, for the variation and leaf-area reports."""
    counts = prototypes.counts[choice]
    owner = numpy.repeat(numpy.arange(len(choice)), counts)
    within = numpy.arange(len(owner)) - numpy.repeat(numpy.cumsum(counts) - counts, counts)
    rows = prototypes.starts[choice][owner] + within
    leaves = Leaves(len(rows))
    leaves.spray = owner
    for field in LEAF_FIELDS:
        merged = numpy.concatenate([getattr(part, field) for part in prototypes.leaves])
        setattr(leaves, field, merged[rows])
    return leaves, rows


def instanced(ctx, name, style, args, sprays, leaf_material, twig_material, crown=None):
    """The crown object with its prototypes and cluster points, the drawn leaves, their attributes and the matrices."""
    require_free_name(name)
    rng = numpy.random.default_rng([args["seed"], 12])
    prototypes = build_prototypes(style, args, rng)
    choice = rng.integers(0, args["variants"], len(sprays))
    matrices = numpy.array([spray_matrix(spray) for spray in sprays], dtype=float).reshape(-1, 4, 4)
    outer = numpy.array([spray.outer for spray in sprays], dtype=float)
    tints = instance_tints(numpy.random.default_rng([args["seed"], 14]), outer, args["variation"], crown)
    mesh = crown_mesh(name, prototypes, matrices.astype(numpy.float32), choice, tints)
    with_materials(mesh, leaf_material, twig_material)
    obj = link_object(ctx, name, mesh)
    modifier = obj.modifiers.new(MODIFIER_NAME, "NODES")
    modifier.node_group = crown_group()
    leaves, rows = expanded_leaves(prototypes, choice)
    attributes = {key: prototypes.attributes[key][rows] for key in ATTRIBUTES}
    for leaf, crown in INSTANCE_ATTRIBUTES.items():
        attributes[leaf] = attributes[leaf] + tints[crown][leaves.spray]
    return obj, prototypes, choice, leaves, attributes, matrices
