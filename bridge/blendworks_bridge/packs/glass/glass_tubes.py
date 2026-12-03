import math

import numpy

TUBE_SIDES = 8
SEED_RINGS = 6
SEED_SIDES = 10


def unit_rows(vectors):
    return vectors / numpy.maximum(numpy.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)


def tube_frames(centre, wall_normal):
    tangent = unit_rows(numpy.gradient(centre, axis=0))
    depth = unit_rows(wall_normal - tangent * numpy.sum(wall_normal * tangent, axis=1, keepdims=True))
    width = unit_rows(numpy.cross(tangent, depth))
    return depth, width


def tube(centre, wall_normal, depth_axis, width_axis, sides=TUBE_SIDES):
    depth, width = tube_frames(centre, wall_normal)
    angles = numpy.arange(sides) * (2.0 * math.pi / sides)
    depth_axis = numpy.broadcast_to(numpy.asarray(depth_axis, dtype=float), (len(centre),))
    width_axis = numpy.broadcast_to(numpy.asarray(width_axis, dtype=float), (len(centre),))
    rings = (centre[:, None, :]
             + depth[:, None, :] * (depth_axis[:, None] * numpy.sin(angles)[None, :])[:, :, None]
             + width[:, None, :] * (width_axis[:, None] * numpy.cos(angles)[None, :])[:, :, None])
    verts = rings.reshape(-1, 3)
    count = len(centre)
    faces = []
    for row in range(count - 1):
        for k in range(sides):
            a, b = row * sides + k, row * sides + (k + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    start, end = len(verts), len(verts) + 1
    verts = numpy.vstack([verts, centre[:1], centre[-1:]])
    for k in range(sides):
        faces.append((start, (k + 1) % sides, k))
        last = (count - 1) * sides
        faces.append((end, last + k, last + (k + 1) % sides))
    return verts, faces


def ellipsoid(centre, axes, radii):
    rings = []
    for ring in range(1, SEED_RINGS):
        polar = math.pi * ring / SEED_RINGS
        for side in range(SEED_SIDES):
            azimuth = 2.0 * math.pi * side / SEED_SIDES
            local = numpy.array([math.sin(polar) * math.cos(azimuth) * radii[0], math.sin(polar) * math.sin(azimuth) * radii[1], math.cos(polar) * radii[2]])
            rings.append(centre + axes.T @ local)
    top, bottom = centre + axes[2] * radii[2], centre - axes[2] * radii[2]
    verts = numpy.vstack([numpy.array(rings), top, bottom])
    faces = []
    count = SEED_RINGS - 1
    for ring in range(count - 1):
        for side in range(SEED_SIDES):
            a, b = ring * SEED_SIDES + side, ring * SEED_SIDES + (side + 1) % SEED_SIDES
            faces.append((a, b, b + SEED_SIDES, a + SEED_SIDES))
    top_index, bottom_index = count * SEED_SIDES, count * SEED_SIDES + 1
    last = (count - 1) * SEED_SIDES
    for side in range(SEED_SIDES):
        faces.append((top_index, (side + 1) % SEED_SIDES, side))
        faces.append((bottom_index, last + side, last + (side + 1) % SEED_SIDES))
    return verts, faces


class Batch:
    def __init__(self):
        self.verts = []
        self.faces = []
        self.count = 0

    def add(self, verts, faces):
        self.verts.append(numpy.asarray(verts, dtype=float))
        self.faces.extend(tuple(index + self.count for index in face) for face in faces)
        self.count += len(verts)

    def arrays(self):
        return (numpy.vstack(self.verts) if self.verts else numpy.zeros((0, 3))), self.faces
