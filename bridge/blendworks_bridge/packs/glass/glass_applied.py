import math

import numpy

from .glass_cutting import side_point, thinnest_wall

APPLIED_KINDS = ("prunt", "raspberry", "trail")
EMBED_SHARE = 0.4
NUB_SHARE = 0.18
RING_POINTS = 16
APPLIED_SOURCES = {
    "prunt": "process: a gob of hot glass is dropped on the wall and fuses into its skin; it slumps into a dome about as high as a third of its width",
    "raspberry": "process: a raspberry prunt is a prunt pressed with a hollow-cut stamp (pincered), leaving a field of small raised bosses",
    "trail": "process: a thread is drawn from a gob and wound on the turning piece; it fuses half into the wall as a raised trail",
}


def ellipsoid(centre, axes, radii, rings=10, segments=RING_POINTS):
    verts = [centre - axes[2] * radii[2]]
    for ring in range(1, rings):
        polar = math.pi * ring / rings
        for k in range(segments):
            azimuth = 2.0 * math.pi * k / segments
            local = (radii[0] * math.sin(polar) * math.cos(azimuth), radii[1] * math.sin(polar) * math.sin(azimuth), -radii[2] * math.cos(polar))
            verts.append(centre + axes[0] * local[0] + axes[1] * local[1] + axes[2] * local[2])
    verts.append(centre + axes[2] * radii[2])
    faces = []
    for k in range(segments):
        faces.append((0, 1 + (k + 1) % segments, 1 + k))
    for ring in range(rings - 2):
        a, b = 1 + ring * segments, 1 + (ring + 1) * segments
        for k in range(segments):
            k1 = (k + 1) % segments
            faces.append((a + k, a + k1, b + k1, b + k))
    top, last = len(verts) - 1, 1 + (rings - 2) * segments
    for k in range(segments):
        faces.append((top, last + k, last + (k + 1) % segments))
    return numpy.array(verts), faces


def frame(normal):
    normal = numpy.asarray(normal, dtype=float)
    normal /= max(float(numpy.linalg.norm(normal)), 1e-12)
    up = numpy.array([0.0, 0.0, 1.0]) if abs(normal[2]) < 0.9 else numpy.array([1.0, 0.0, 0.0])
    first = numpy.cross(up, normal)
    first /= numpy.linalg.norm(first)
    return numpy.stack([first, numpy.cross(normal, first), normal])


def prunt_parts(piece, item, angle):
    point, normal = side_point(piece, item["at"], angle)
    axes = frame(normal)
    wall = thinnest_wall(piece, max(item["at"] - 0.02, 0.0), min(item["at"] + 0.02, 1.0))
    embed = EMBED_SHARE * wall
    radius = item["size"] / 2.0
    parts = [ellipsoid(point - axes[2] * embed, axes, (radius, radius, item["height"] + embed))]
    if item["kind"] == "raspberry":
        nub = NUB_SHARE * item["size"]
        for ring, count in ((0.0, 1), (0.45, 6), (0.8, 12)):
            for k in range(count):
                phi = 2.0 * math.pi * k / count
                x, y = ring * radius * math.cos(phi), ring * radius * math.sin(phi)
                z = item["height"] * math.sqrt(max(1.0 - ring ** 2, 0.0))
                parts.append(ellipsoid(point + axes[0] * x + axes[1] * y + axes[2] * (z - 0.3 * nub), axes, (nub, nub, nub), 6, 10))
    return parts


def trail_parts(piece, item):
    samples = max(24, int(item["turns"] * 48))
    radius = item["size"] / 2.0
    centres, tangents = [], []
    for index in range(samples + 1):
        share = index / samples
        height = item["from"] + (item["to"] - item["from"]) * share
        angle = math.radians(item["angle"]) + 2.0 * math.pi * item["turns"] * share
        point, normal = side_point(piece, height, angle)
        centres.append(point + numpy.asarray(normal) / max(float(numpy.linalg.norm(normal)), 1e-12) * radius * (1.0 - 2.0 * EMBED_SHARE))
    centres = numpy.array(centres)
    tangents = numpy.gradient(centres, axis=0)
    verts, faces = [], []
    for centre, tangent in zip(centres, tangents):
        axes = frame(tangent)
        for k in range(RING_POINTS):
            phi = 2.0 * math.pi * k / RING_POINTS
            verts.append(centre + radius * (axes[0] * math.cos(phi) + axes[1] * math.sin(phi)))
    for ring in range(len(centres) - 1):
        a, b = ring * RING_POINTS, (ring + 1) * RING_POINTS
        for k in range(RING_POINTS):
            k1 = (k + 1) % RING_POINTS
            faces.append((a + k, a + k1, b + k1, b + k))
    start, end = len(verts), len(verts) + 1
    verts.extend([centres[0], centres[-1]])
    last = (len(centres) - 1) * RING_POINTS
    for k in range(RING_POINTS):
        k1 = (k + 1) % RING_POINTS
        faces.append((start, k1, k))
        faces.append((end, last + k, last + k1))
    return [(numpy.array(verts), faces)]


def applied_parts(piece, item):
    if item["kind"] == "trail":
        return trail_parts(piece, item)
    parts = []
    for k in range(item["count"]):
        parts.extend(prunt_parts(piece, item, math.radians(item["angle"]) + 2.0 * math.pi * k / item["count"]))
    return parts


def applied(piece, item):
    if not piece.get("open"):
        raise ValueError("apply prunts and trails once the piece is opened and on the punty")
    piece.setdefault("applied", []).append(item)
    piece["history"].append(item["kind"])
    return piece, {"kind": item["kind"], "parts": len(applied_parts(piece, item))}
