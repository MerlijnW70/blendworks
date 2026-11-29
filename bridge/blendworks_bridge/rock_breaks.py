"""Break faces of rock: fresh fracture faces grouped into breaks, made hackly and hollowed; docs/research/rock-realism.md.

A break across a block is no clean cut: it runs along grain boundaries and cleavage and jumps between them, a hackly
surface: ridged noise of BREAK_ROUGHNESS of its feature size, which is BREAK_FEATURE or, on a coarser mesh, FEATURE_EDGES
edge lengths, so the mesh resolves it; on a small break at most SMALL_BREAK of its radius), and it is shallowly dished, a conchoidal hollow on fine-grained
brittle rock and shallow scallops on coarse rock, by the lithology's break_hollow share of the break's radius.
"""
import math

import numpy

from .noise_stack import stack_field

PATCH_ANGLE = 30.0
BREAK_ROUGHNESS = 0.15
BREAK_FEATURE = 0.08
FEATURE_EDGES = 2.5
SMALL_BREAK = 0.05
BREAK_FIELD = {"basis": "perlin", "scale": BREAK_FEATURE, "octaves": 4, "lacunarity": 2.0, "hurst": 0.55, "mode": "ridged", "ridge_offset": 1.0, "warp": 0.0, "warp_octaves": 1}


def neighbours_of(faces, chosen):
    by_edge = {}
    for index in chosen:
        for k, a in enumerate(faces[index]):
            b = faces[index][(k + 1) % len(faces[index])]
            by_edge.setdefault((min(a, b), max(a, b)), []).append(index)
    neighbours = {}
    for owners in by_edge.values():
        for one in owners:
            neighbours.setdefault(one, set()).update(other for other in owners if other != one)
    return neighbours


def break_patches(mesh, is_fresh):
    """The fresh faces grouped into break faces, each grown from its largest face over neighbours whose normals lie within
    PATCH_ANGLE of that face's. Returns the faces' vertex lists and (normal, vertices, faces) of each break face."""
    normals = numpy.zeros(len(mesh.polygons) * 3)
    mesh.polygons.foreach_get("normal", normals)
    normals = normals.reshape(-1, 3)
    areas = numpy.zeros(len(mesh.polygons))
    mesh.polygons.foreach_get("area", areas)
    faces = [list(polygon.vertices) for polygon in mesh.polygons]
    chosen = numpy.nonzero(is_fresh)[0].tolist()
    neighbours = neighbours_of(faces, chosen)
    limit = math.cos(math.radians(PATCH_ANGLE))
    taken, patches = set(), []
    for seed in sorted(chosen, key=lambda index: -areas[index]):
        if seed in taken:
            continue
        taken.add(seed)
        members, frontier = {seed}, [seed]
        while frontier:
            for other in neighbours.get(frontier.pop(), ()):
                if other not in taken and float(normals[other] @ normals[seed]) >= limit:
                    taken.add(other)
                    members.add(other)
                    frontier.append(other)
        patches.append((normals[seed], {vertex for index in members for vertex in faces[index]}, members))
    return faces, patches


def rough_breaks(points, mesh, is_fresh, depth_share, seed, edge_length=0.0):
    """Points of a mesh with each break face (break_patches) made rough, not a clean cut: its inner vertices move off its
    plane by a ridged noise (a hackly fracture surface), and sink as a dish by depth_share of its half width R (the largest
    distance of an inner vertex from the rim) times s (2 - s), s its own distance from the rim over R, so a long narrow
    break gets a shallow dish across it, not a trench along it; the rim, shared with other faces, stays."""
    if not is_fresh.any():
        return points
    faces, patches = break_patches(mesh, is_fresh)
    label = numpy.full(len(faces), -1, dtype=numpy.int64)
    for number, (_, _, owned) in enumerate(patches):
        label[list(owned)] = number
    corner_face = numpy.repeat(numpy.arange(len(faces)), [len(face) for face in faces])
    corner_vertex = numpy.concatenate([numpy.asarray(face, dtype=numpy.int64) for face in faces])
    lowest = numpy.full(len(points), len(patches), dtype=numpy.int64)
    highest = numpy.full(len(points), -2, dtype=numpy.int64)
    numpy.minimum.at(lowest, corner_vertex, label[corner_face])
    numpy.maximum.at(highest, corner_vertex, label[corner_face])
    moved = points.copy()
    for number, (normal, members, _) in enumerate(patches):
        vertices = numpy.array(sorted(members), dtype=numpy.int64)
        alone = (lowest[vertices] == number) & (highest[vertices] == number)
        inner, ring = vertices[alone], vertices[~alone]
        if len(inner) == 0 or len(ring) < 3:
            continue
        inset = numpy.min(numpy.linalg.norm(points[inner][:, None, :] - points[ring][None, :, :], axis=2), axis=1)
        radius = float(inset.max())
        share = inset / max(radius, 1e-9)
        taper = share * (2.0 - share)
        feature = max(BREAK_FEATURE, FEATURE_EDGES * edge_length)
        amplitude = min(BREAK_ROUGHNESS * feature, SMALL_BREAK * radius)
        hackly = amplitude * stack_field(points[inner], {**BREAK_FIELD, "scale": feature, "seed": seed})
        sink = depth_share * radius * taper + hackly * numpy.sqrt(taper)
        moved[inner] -= normal[None, :] * sink[:, None]
    return moved
