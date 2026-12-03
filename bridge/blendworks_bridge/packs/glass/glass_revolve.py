import math

import numpy

AXIS = 1e-9


def ring_angles(segments):
    return numpy.arange(segments) * (2.0 * math.pi / segments)


def arc_fraction(points):
    steps = numpy.hypot(*numpy.diff(points, axis=0).T)
    along = numpy.concatenate([[0.0], numpy.cumsum(steps)])
    return along / max(along[-1], 1e-12)


def signed_area(points):
    r, z = points[:, 0], points[:, 1]
    return 0.5 * float(numpy.sum(r * numpy.roll(z, -1) - numpy.roll(r, -1) * z))


def outward(points, tags=None):
    if signed_area(points) >= 0.0:
        return points, tags
    return points[::-1].copy(), None if tags is None else tags[::-1].copy()


def revolve(points, segments, displaced=None):
    angles = ring_angles(segments)
    cos, sin = numpy.cos(angles), numpy.sin(angles)
    v = arc_fraction(points)
    verts, rows, attribute_rows = [], [], []
    for index, (r, z) in enumerate(points):
        if r <= AXIS:
            rows.append([len(verts)])
            verts.append((0.0, 0.0, z))
            attribute_rows.append([index])
            continue
        along_r, along_z = displaced(index, angles) if displaced is not None else (numpy.zeros(segments), numpy.zeros(segments))
        reach = numpy.maximum(r + along_r, 0.0)
        start = len(verts)
        verts.extend(zip(reach * cos, reach * sin, z + along_z))
        rows.append(list(range(start, start + segments)))
        attribute_rows.append([index] * segments)
    faces, uvs = [], []
    for row in range(len(rows) - 1):
        a, b = rows[row], rows[row + 1]
        for k in range(segments):
            k1 = (k + 1) % segments
            u0, u1 = k / segments, (k + 1) / segments
            if len(a) == 1 and len(b) == 1:
                continue
            if len(a) == 1:
                faces.append((a[0], b[k1], b[k]))
                uvs.append((((u0 + u1) / 2.0, v[row]), (u1, v[row + 1]), (u0, v[row + 1])))
            elif len(b) == 1:
                faces.append((a[k], a[k1], b[0]))
                uvs.append(((u0, v[row]), (u1, v[row]), ((u0 + u1) / 2.0, v[row + 1])))
            else:
                faces.append((a[k], a[k1], b[k1], b[k]))
                uvs.append(((u0, v[row]), (u1, v[row]), (u1, v[row + 1]), (u0, v[row + 1])))
    sources = numpy.array([index for row in attribute_rows for index in row])
    return numpy.array(verts), faces, uvs, sources
