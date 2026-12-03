import math

import numpy

from .glass_tubes import unit_rows

WING_SAMPLES = 480
WING_SIDES = 16
CREST_FROM = 0.6
PINCER_SOURCE = "process: the wing is a hot cane wound into loops on the stem, its outer edge squeezed with pincers into crests (morise) while soft"


def figure_path(height, reach, loops):
    phi = numpy.linspace(0.0, 2.0 * math.pi * loops / 2.0, WING_SAMPLES)
    z = height / 2.0 * (1.0 + numpy.cos(phi / max(loops / 2.0, 1e-9)))
    x = reach / 4.0 + reach * numpy.sin(phi) * numpy.cos(phi / max(loops / 2.0, 1e-9)) / 2.0
    return numpy.stack([x, z], axis=1), phi


def wing_tube(path, radius, crests, crest_share):
    centre = numpy.stack([path[:, 0], numpy.zeros(len(path)), path[:, 1]], axis=1)
    tangent = unit_rows(numpy.gradient(centre, axis=0))
    across = numpy.tile(numpy.array([0.0, 1.0, 0.0]), (len(centre), 1))
    in_plane = unit_rows(numpy.cross(across, tangent))
    reach = numpy.clip(path[:, 0] / max(float(path[:, 0].max()), 1e-9), 0.0, 1.0)
    outward = numpy.clip((reach - CREST_FROM) / (1.0 - CREST_FROM), 0.0, 1.0) ** 2
    phase = numpy.cumsum(numpy.concatenate([[0.0], numpy.linalg.norm(numpy.diff(centre, axis=0), axis=1)]))
    pinch = numpy.sin(math.pi * crests * phase / max(float(phase[-1]), 1e-9)) ** 2 * outward * crest_share
    wide = radius * (1.0 + 1.2 * pinch)
    flat = radius * (1.0 - 0.5 * pinch)
    angles = numpy.arange(WING_SIDES) * (2.0 * math.pi / WING_SIDES)
    rings = (centre[:, None, :] + in_plane[:, None, :] * (wide[:, None] * numpy.cos(angles)[None, :])[:, :, None]
             + across[:, None, :] * (flat[:, None] * numpy.sin(angles)[None, :])[:, :, None])
    verts = rings.reshape(-1, 3)
    faces = []
    count = len(centre)
    for row in range(count - 1):
        for k in range(WING_SIDES):
            a, b = row * WING_SIDES + k, row * WING_SIDES + (k + 1) % WING_SIDES
            faces.append((a, b, b + WING_SIDES, a + WING_SIDES))
    start, end = len(verts), len(verts) + 1
    verts = numpy.vstack([verts, centre[:1], centre[-1:]])
    last = (count - 1) * WING_SIDES
    for k in range(WING_SIDES):
        faces.append((start, (k + 1) % WING_SIDES, k))
        faces.append((end, last + k, last + (k + 1) % WING_SIDES))
    return verts, faces


def wing_geometry(wing, stem_radius_at, batch):
    path, _ = figure_path(wing["height"], wing["reach"], wing["loops"])
    top = wing["top"]
    path = path + numpy.array([0.0, top - wing["height"]])
    path[:, 0] += numpy.array([stem_radius_at(z) for z in path[:, 1]]) - wing["radius"] * 0.5
    verts, faces = wing_tube(path, wing["radius"], wing["crests"], wing["crest_share"])
    for index in range(wing["count"]):
        angle = wing["phase"] + 2.0 * math.pi * index / wing["count"]
        rotation = numpy.array([[math.cos(angle), -math.sin(angle), 0.0], [math.sin(angle), math.cos(angle), 0.0], [0.0, 0.0, 1.0]])
        batch.add(verts @ rotation.T, faces)
