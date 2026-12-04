import hashlib
import math

import bpy
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ENVELOPE_PROPERTY = "organic_envelope"
FINISH_PROPERTY = "organic_finish"
SHARP_ANGLE = 60.0
HASH_DIGITS = 7


def mesh_arrays(mesh):
    mesh.calc_loop_triangles()
    vertices = numpy.zeros(len(mesh.vertices) * 3, dtype=numpy.float64)
    mesh.vertices.foreach_get("co", vertices)
    triangles = numpy.zeros(len(mesh.loop_triangles) * 3, dtype=numpy.int32)
    mesh.loop_triangles.foreach_get("vertices", triangles)
    return vertices.reshape(-1, 3), triangles.reshape(-1, 3)


def envelope_mesh(obj):
    name = obj.get(ENVELOPE_PROPERTY)
    return bpy.data.meshes.get(name) if name else None


def kept_envelope(obj):
    found = envelope_mesh(obj)
    if found is not None:
        return found
    kept = obj.data.copy()
    kept.name = f"{obj.data.name}_envelope"
    kept.use_fake_user = True
    obj[ENVELOPE_PROPERTY] = kept.name
    return kept


def new_mesh(name, vertices, triangles):
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(vertices))
    mesh.vertices.foreach_set("co", numpy.ascontiguousarray(vertices, dtype=numpy.float32).reshape(-1))
    count = len(triangles)
    mesh.loops.add(count * 3)
    mesh.loops.foreach_set("vertex_index", numpy.ascontiguousarray(triangles, dtype=numpy.int32).reshape(-1))
    mesh.polygons.add(count)
    mesh.polygons.foreach_set("loop_start", numpy.arange(0, count * 3, 3, dtype=numpy.int32))
    mesh.update(calc_edges=True)
    return mesh


def decimated(ctx, mesh, budget):
    if len(mesh.polygons) <= budget:
        return mesh
    probe = bpy.data.objects.new(f"{mesh.name}_decimating", mesh)
    ctx.scene.collection.objects.link(probe)
    modifier = probe.modifiers.new("decimate", "DECIMATE")
    modifier.decimate_type = "COLLAPSE"
    modifier.ratio = budget / len(mesh.polygons)
    modifier.use_collapse_triangulate = True
    depsgraph = ctx.depsgraph()
    reduced = bpy.data.meshes.new_from_object(probe.evaluated_get(depsgraph))
    bpy.data.objects.remove(probe, do_unlink=True)
    bpy.data.meshes.remove(mesh)
    return reduced


def shells(triangles, count):
    labels = numpy.arange(count)
    while True:
        lowest = labels[triangles].min(axis=1)
        merged = labels.copy()
        for corner in range(3):
            numpy.minimum.at(merged, triangles[:, corner], lowest)
        while True:
            jumped = merged[merged]
            if numpy.array_equal(jumped, merged):
                break
            merged = jumped
        if numpy.array_equal(merged, labels):
            return labels
        labels = merged


def signed_volumes(vertices, triangles):
    a, b, c = (vertices[triangles[:, k]] for k in range(3))
    return numpy.einsum("ij,ij->i", a, numpy.cross(b, c)) / 6.0


def soundness(vertices, triangles):
    directed = numpy.concatenate([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]])
    undirected = numpy.sort(directed, axis=1)
    _, uses = numpy.unique(undirected, axis=0, return_counts=True)
    _, repeats = numpy.unique(directed, axis=0, return_counts=True)
    labels = shells(triangles, len(vertices))[triangles[:, 0]]
    volumes = signed_volumes(vertices, triangles)
    per_shell = {int(label): float(volumes[labels == label].sum()) for label in numpy.unique(labels)}
    return {"triangles": int(len(triangles)), "open_edges": int((uses == 1).sum()), "non_manifold_edges": int((uses > 2).sum()), "flipped_edges": int((repeats > 1).sum()),
            "shells": len(per_shell), "inverted_shells": sum(1 for volume in per_shell.values() if volume <= 0.0), "volume_cm3": round(float(volumes.sum()) * 1e6, 4),
            "closed": bool((uses == 2).all() and (repeats == 1).all())}


def largest_shell(vertices, triangles):
    labels = shells(triangles, len(vertices))[triangles[:, 0]]
    volumes = signed_volumes(vertices, triangles)
    found = numpy.unique(labels)
    if len(found) <= 1:
        return (vertices, triangles), []
    sizes = {int(label): float(volumes[labels == label].sum()) for label in found}
    keep = max(sizes, key=lambda label: sizes[label])
    dropped = [round(volume * 1e9, 3) for label, volume in sorted(sizes.items()) if label != keep]
    return compacted(vertices, triangles[labels == keep]), dropped


def compacted(vertices, triangles):
    used, inverse = numpy.unique(triangles.reshape(-1), return_inverse=True)
    return vertices[used], inverse.reshape(-1, 3).astype(numpy.int32)


def mesh_hash(vertices, triangles):
    digest = hashlib.sha256()
    digest.update(numpy.round(numpy.asarray(vertices, dtype=numpy.float64), HASH_DIGITS).tobytes())
    digest.update(numpy.ascontiguousarray(triangles, dtype=numpy.int64).tobytes())
    return digest.hexdigest()


def material_faces(envelope, mesh):
    if len(envelope.materials) <= 1 or not mesh.polygons:
        return
    vertices, triangles = mesh_arrays(envelope)
    tree = BVHTree.FromPolygons([Vector(point) for point in vertices], [tuple(int(i) for i in face) for face in triangles])
    source = [envelope.loop_triangles[index].material_index for index in range(len(envelope.loop_triangles))]
    indices = [source[tree.find_nearest(polygon.center)[2]] for polygon in mesh.polygons]
    mesh.polygons.foreach_set("material_index", numpy.array(indices, dtype=numpy.int32))


def replaced(ctx, obj, envelope, vertices, triangles, budget):
    old = obj.data
    mesh = decimated(ctx, new_mesh(f"{old.name}_finished", vertices, triangles), budget)
    for material in envelope.materials:
        mesh.materials.append(material)
    material_faces(envelope, mesh)
    mesh.polygons.foreach_set("use_smooth", numpy.ones(len(mesh.polygons), dtype=bool))
    mesh.set_sharp_from_angle(angle=math.radians(SHARP_ANGLE))
    name = old.name
    obj.data = mesh
    if old.users == 0 and old is not envelope:
        bpy.data.meshes.remove(old)
    mesh.name = name
    return mesh
