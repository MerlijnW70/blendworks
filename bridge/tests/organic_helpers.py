import math

import bmesh
import bpy
import numpy

from blendworks_bridge.packs.organic.organic_field import Finish
from blendworks_bridge.packs.organic.organic_mesh_io import signed_volumes, soundness

RADIUS = 0.02


def triangulated(bm):
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    vertices = numpy.array([vertex.co[:] for vertex in bm.verts])
    triangles = numpy.array([[vertex.index for vertex in face.verts] for face in bm.faces], dtype=numpy.int32)
    bm.free()
    return vertices, triangles


def sphere(radius=RADIUS):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=radius)
    return triangulated(bm)


def capsule(radius=0.012, half=0.02):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=15, radius=radius)
    for vertex in bm.verts:
        vertex.co.z += half if vertex.co.z > 0.0 else -half
    return triangulated(bm)


def loft(levels=((0.0, 0.016), (0.02, 0.012), (0.04, 0.014), (0.06, 0.008)), sides=4):
    ring = []
    for k in range(sides * 8):
        angle = 2 * math.pi * k / (sides * 8)
        ring.append((math.cos(angle), math.sin(angle)))
    sections = []
    for z, half in levels:
        section = []
        for x, y in ring:
            scale = half / max(abs(x), abs(y))
            section.append((x * scale, y * scale, z))
        sections.append(section)
    vertices = [point for section in sections for point in section] + [(0.0, 0.0, levels[0][0]), (0.0, 0.0, levels[-1][0])]
    count = len(ring)
    triangles = []
    for level in range(len(sections) - 1):
        for k in range(count):
            a, b = level * count + k, level * count + (k + 1) % count
            triangles += [(a, b, b + count), (a, b + count, a + count)]
    bottom, top = len(vertices) - 2, len(vertices) - 1
    last = (len(sections) - 1) * count
    for k in range(count):
        triangles.append((bottom, (k + 1) % count, k))
        triangles.append((top, last + k, last + (k + 1) % count))
    return numpy.array(vertices, dtype=float), numpy.array(triangles, dtype=numpy.int32)


def box_mesh(low, high):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for vertex in bm.verts:
        vertex.co = [low[k] + (vertex.co[k] + 0.5) * (high[k] - low[k]) for k in range(3)]
    return triangulated(bm)


def finished(envelope, operations, resolution=96, engine="kernels", locks=(), **settings):
    vertices, triangles = envelope
    work = Finish(vertices, triangles, operations, {"resolution": resolution, "lock_margin": settings.pop("lock_margin", 0.002), "engine": engine, **settings})
    result = work.run(locks)
    result["engine"] = work.engine
    return result


def volume(vertices, triangles):
    return float(signed_volumes(numpy.asarray(vertices, dtype=float), numpy.asarray(triangles)).sum())


def sound(result):
    return soundness(result["vertices"], result["triangles"])


def step(result):
    return result["grid"].step


def mesh_object(name, envelope):
    vertices, triangles = envelope
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(vertex) for vertex in vertices], [], [tuple(int(i) for i in face) for face in triangles])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj
