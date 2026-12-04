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
    neighbours = settings.pop("neighbours", ())
    work = Finish(vertices, triangles, operations, {"resolution": resolution, "lock_margin": settings.pop("lock_margin", 0.002), "engine": engine, **settings})
    result = work.run(locks, neighbours)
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


def lathe(profile, segments):
    profile = numpy.asarray(profile, dtype=float)
    angles = 2.0 * math.pi * numpy.arange(segments) / segments
    first, last = profile[0], profile[-1]
    rings = profile[1:-1]
    vertices = [(0.0, 0.0, first[1])]
    for radius, height in rings:
        vertices += [(radius * math.cos(angle), radius * math.sin(angle), height) for angle in angles]
    vertices.append((0.0, 0.0, last[1]))
    triangles = [(0, 1 + (k + 1) % segments, 1 + k) for k in range(segments)]
    for ring in range(len(rings) - 1):
        a, b = 1 + ring * segments, 1 + (ring + 1) * segments
        for k in range(segments):
            n = (k + 1) % segments
            triangles += [(a + k, a + n, b + n), (a + k, b + n, b + k)]
    top = len(vertices) - 1
    base = 1 + (len(rings) - 1) * segments
    triangles += [(top, base + k, base + (k + 1) % segments) for k in range(segments)]
    vertices, triangles = numpy.array(vertices), numpy.array(triangles, dtype=numpy.int32)
    if volume(vertices, triangles) < 0.0:
        triangles = triangles[:, ::-1].copy()
    return vertices, triangles


def dome_shell(outer=0.05, inner=0.046, rim=60.0, segments=128, rings=64):
    angles = numpy.radians(numpy.linspace(0.0, rim, rings + 1))
    profile = [(outer * math.sin(a), outer * math.cos(a)) for a in angles] + [(inner * math.sin(a), inner * math.cos(a)) for a in angles[::-1]]
    return lathe(profile, segments)


def long_capsule(radius, length, segments=96):
    angles = numpy.radians(numpy.linspace(0.0, 90.0, segments // 4 + 1))
    half = length / 2.0 - radius
    profile = [(radius * math.sin(a), half + radius * math.cos(a)) for a in angles] + [(radius * math.cos(a), -half - radius * math.sin(a)) for a in angles]
    return lathe(profile, segments)


def radial(vertices):
    return numpy.linalg.norm(numpy.asarray(vertices, dtype=float), axis=1)


def torus(major, minor, segments=96, sides=48):
    vertices = []
    for i in range(segments):
        u = 2.0 * math.pi * i / segments
        for j in range(sides):
            v = 2.0 * math.pi * j / sides
            ring = major + minor * math.cos(v)
            vertices.append((ring * math.cos(u), ring * math.sin(u), minor * math.sin(v)))
    triangles = []
    for i in range(segments):
        for j in range(sides):
            a, b = i * sides + j, i * sides + (j + 1) % sides
            c, d = ((i + 1) % segments) * sides + j, ((i + 1) % segments) * sides + (j + 1) % sides
            triangles += [(a, c, d), (a, d, b)]
    vertices, triangles = numpy.array(vertices), numpy.array(triangles, dtype=numpy.int32)
    if volume(vertices, triangles) < 0.0:
        triangles = triangles[:, ::-1].copy()
    return vertices, triangles


def prism(outline, height, fan_from=0):
    outline = numpy.asarray(outline, dtype=float)
    count = len(outline)
    vertices = numpy.vstack([numpy.c_[outline, numpy.zeros(count)], numpy.c_[outline, numpy.full(count, height)]])
    triangles = []
    for k in range(count):
        n = (k + 1) % count
        triangles += [(k, n, count + n), (k, count + n, count + k)]
    for k in range(1, count - 1):
        a, b = (fan_from + k) % count, (fan_from + k + 1) % count
        triangles += [(fan_from, b, a), (count + fan_from, count + a, count + b)]
    vertices, triangles = numpy.array(vertices), numpy.array(triangles, dtype=numpy.int32)
    if volume(vertices, triangles) < 0.0:
        triangles = triangles[:, ::-1].copy()
    return vertices, triangles
