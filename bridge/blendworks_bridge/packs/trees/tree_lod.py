"""Area-preserving detail for leafless crowns: the woody silhouette a coarser skeleton drops comes back as sibling twigs of its tips."""

import math

import numpy

LOD_PROPERTY = "blendworks_woody_lod"
SIBLING_TURN = (40.0, 140.0)
SMALLEST_SHOOT = 1e-6
SIBLING_RULE = ("a skeleton grown with fewer attraction points or branches stands for the same tree, so the shoots it leaves out are "
                "siblings of the ones it keeps: their projected woody area (2 r L per segment, the silhouette of a cylinder) is "
                "restored as copies of the kept terminal shoots turned about their parent axis")


def segment_silhouette(skeleton):
    shoots = (skeleton.parents >= 0) & (skeleton.kinds == 0)
    child = numpy.nonzero(shoots)[0]
    parent = skeleton.parents[child]
    shoots[child] &= skeleton.kinds[parent] == 0
    child = numpy.nonzero(shoots)[0]
    parent = skeleton.parents[child]
    lengths = numpy.linalg.norm(skeleton.positions[child] - skeleton.positions[parent], axis=1)
    return child, 2.0 * 0.5 * (skeleton.radii[child] + skeleton.radii[parent]) * lengths


def woody_silhouette(skeleton):
    return float(segment_silhouette(skeleton)[1].sum())


def terminal_chains(skeleton):
    count = len(skeleton.positions)
    children = numpy.bincount(skeleton.parents[skeleton.parents >= 0], minlength=count)
    chains = []
    for tip in numpy.nonzero((children == 0) & (skeleton.kinds == 0))[0].tolist():
        nodes = [tip]
        while skeleton.parents[nodes[-1]] >= 0 and children[skeleton.parents[nodes[-1]]] == 1 and skeleton.kinds[skeleton.parents[nodes[-1]]] == 0:
            nodes.append(int(skeleton.parents[nodes[-1]]))
        parent = int(skeleton.parents[nodes[-1]])
        if parent >= 0:
            nodes.append(parent)
        if len(nodes) >= 2:
            chains.append(nodes[::-1])
    return chains


def chain_silhouette(skeleton, nodes):
    centres = skeleton.positions[nodes]
    radii = skeleton.radii[nodes]
    lengths = numpy.linalg.norm(numpy.diff(centres, axis=0), axis=1)
    return float((2.0 * 0.5 * (radii[1:] + radii[:-1]) * lengths).sum())


def turned(points, base, axis, angle):
    axis = axis / max(float(numpy.linalg.norm(axis)), 1e-12)
    offset = points - base
    cosine, sine = math.cos(angle), math.sin(angle)
    return base + offset * cosine + numpy.cross(axis, offset) * sine + numpy.outer(offset @ axis, axis) * (1.0 - cosine)


def sibling_twigs(skeleton, dropped, seed):
    chains = terminal_chains(skeleton)
    if dropped <= 0.0 or not chains:
        return []
    rng = numpy.random.default_rng([seed, 47])
    areas = numpy.array([chain_silhouette(skeleton, nodes) for nodes in chains])
    chains = [nodes for nodes, area in zip(chains, areas) if area > SMALLEST_SHOOT]
    areas = areas[areas > SMALLEST_SHOOT]
    made, restored = [], 0.0
    while chains and restored < dropped:
        index = int(rng.integers(len(chains)))
        nodes = chains[index]
        base = skeleton.positions[nodes[0]]
        parent = skeleton.parents[nodes[0]]
        axis = base - skeleton.positions[parent] if parent >= 0 else skeleton.positions[nodes[1]] - base
        angle = math.radians(rng.uniform(*SIBLING_TURN)) * rng.choice((-1.0, 1.0))
        made.append((turned(skeleton.positions[nodes], base, axis, angle), skeleton.radii[nodes].astype(float)))
        restored += float(areas[index])
    return made


def lod_record(full, reduced):
    return {"full": woody_silhouette(full), "grown": woody_silhouette(reduced)}


def dropped_area(record):
    return max(0.0, record["full"] - record["grown"]) if record else 0.0
