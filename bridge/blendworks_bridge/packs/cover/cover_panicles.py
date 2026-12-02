import math

import numpy

from .cover_grass_species import GRASS_SPECIES
from .cover_mesh import rotate_about, unit

HEAD_SLOT = 1
RACHIS_WIDTH = 0.0006
BRANCH_WIDTH = 0.0004
RACHIS_SEGMENTS = 2
BRANCH_REACH = (0.45, 0.08)
BRANCH_TAPER = 0.8
SPIKELET_ASPECT = (0.35, 0.14)
SPIKELET_SIDES = 4
SIDE_LEVELS = (4, 3, 2)
AWN_TRIANGLES = 2
SPIKELET_WIDEST = 0.4
SIZE_SPREAD = 0.15
PLACE_JITTER = 0.3
AWN_WIDTH = 0.0002
SPIKELET_ALONG = (0.35, 1.0)
CLUSTER_ALONG = (0.75, 1.0)
SPIKE_TILT = 15.0
SPIKELET_SPREAD = 20.0


def faces_round(sides):
    return sides if sides > 2 else 1


def spikelet_triangles(sides, awned):
    return 2 * faces_round(sides) + (AWN_TRIANGLES if awned else 0)


def head_triangles(name, sides=SPIKELET_SIDES):
    species = GRASS_SPECIES[name]
    rachis = 2 * RACHIS_SEGMENTS
    each = spikelet_triangles(sides, species.get("awn", 0.0) > 0.0)
    if species["head"] == "spike":
        return rachis + species["whorls"] * species["branches"] * each
    return rachis + species["whorls"] * species["branches"] * (2 + each * species["spikelets"])


def perpendicular(axis, angle):
    reference = numpy.array([1.0, 0.0, 0.0]) if abs(axis[0]) < 0.9 else numpy.array([0.0, 1.0, 0.0])
    side = unit(numpy.cross(axis, reference))
    return rotate_about(side, axis, angle)


def ribbon(mesh, start, direction, length, width, wind, phase, dry, segments=1, slot=0):
    side = perpendicular(direction, phase * 2.0 * math.pi)
    left, right, fractions = [], [], []
    for index in range(segments + 1):
        fraction = index / segments
        point = start + direction * length * fraction
        half = 0.5 * width * (1.0 - 0.6 * fraction)
        left.append(mesh.vertex(point - side * half, wind, phase, dry))
        right.append(mesh.vertex(point + side * half, wind, phase, dry))
        fractions.append(fraction)
    mesh.quad_strip(left, right, (0.0, 1.0), fractions, slot)


def spikelet(mesh, centre, direction, species, rng, wind, phase, dry, turn, sides=SPIKELET_SIDES):
    size = species["spikelet"] * max(0.5, rng.normal(1.0, SIZE_SPREAD))
    half = 0.5 * size
    base = mesh.vertex(centre - direction * half, wind, phase, dry)
    tip = mesh.vertex(centre + direction * half, wind, phase, dry)
    girth = centre + direction * size * (SPIKELET_WIDEST - 0.5)
    ring = [mesh.vertex(girth + perpendicular(direction, turn + 2.0 * math.pi * side / sides) * half * SPIKELET_ASPECT[side % 2], wind, phase, dry)
            for side in range(sides)]
    awn = species.get("awn", 0.0)
    if awn > 0.0:
        ribbon(mesh, centre + direction * size * (SPIKELET_WIDEST - 0.5), tilted(direction, 25.0, turn), awn * max(0.5, rng.normal(1.0, SIZE_SPREAD)), AWN_WIDTH, wind, phase, dry, slot=HEAD_SLOT)
    for side in range(faces_round(sides)):
        first, second = ring[side], ring[(side + 1) % sides]
        u0, u1 = side / sides, (side + 1) / sides
        mesh.face((base, second, first), ((0.5 * (u0 + u1), 0.0), (u1, SPIKELET_WIDEST), (u0, SPIKELET_WIDEST)), HEAD_SLOT)
        mesh.face((first, second, tip), ((u0, SPIKELET_WIDEST), (u1, SPIKELET_WIDEST), (0.5 * (u0 + u1), 1.0)), HEAD_SLOT)


def tilted(axis, angle, azimuth):
    away = perpendicular(axis, azimuth)
    radians = math.radians(angle)
    return unit(axis * math.cos(radians) + away * math.sin(radians))


def spike_head(mesh, base, axis, length, species, rng, wind, phase, dry, sides):
    count = species["whorls"] * species["branches"]
    for index in range(count):
        along = (index + 0.5 + rng.uniform(-PLACE_JITTER, PLACE_JITTER)) / count
        azimuth = rng.uniform(0.0, 2.0 * math.pi)
        centre = base + axis * length * along + perpendicular(axis, azimuth) * species["spikelet"] * 0.25
        direction = tilted(axis, SPIKE_TILT * rng.uniform(0.5, 1.5), azimuth)
        spikelet(mesh, centre, direction, species, rng, wind, phase, dry, azimuth, sides)


def branched_head(mesh, base, axis, length, species, rng, wind, phase, dry, sides):
    reach_share, least_share = BRANCH_REACH
    span = CLUSTER_ALONG if species["head"] == "clusters" else SPIKELET_ALONG
    for whorl in range(species["whorls"]):
        along = whorl / species["whorls"]
        node = base + axis * length * along
        reach = length * (reach_share * (1.0 - along) ** BRANCH_TAPER + least_share)
        start = rng.uniform(0.0, 2.0 * math.pi)
        for branch in range(species["branches"]):
            azimuth = start + 2.0 * math.pi * branch / species["branches"]
            direction = tilted(axis, species["spread"] * (1.0 - 0.5 * along) * rng.uniform(0.6, 1.2), azimuth)
            ribbon(mesh, node, direction, reach, BRANCH_WIDTH, wind, phase, dry)
            for index in range(species["spikelets"]):
                share = span[0] + (span[1] - span[0]) * (index + 0.5 + rng.uniform(-PLACE_JITTER, PLACE_JITTER)) / species["spikelets"]
                centre = node + direction * reach * share
                spikelet(mesh, centre, tilted(direction, SPIKELET_SPREAD * rng.uniform(0.3, 1.5), rng.uniform(0.0, 2.0 * math.pi)), species, rng, wind, phase, dry, rng.uniform(0.0, math.pi), sides)


def add_head(mesh, name, top, axis, rng, phase, dry, sides=SPIKELET_SIDES):
    species = GRASS_SPECIES[name]
    length = rng.uniform(*species["head_length"])
    wind = (1.0, phase, 1.0, 1.0)
    ribbon(mesh, top, axis, length, RACHIS_WIDTH, wind, phase, dry, RACHIS_SEGMENTS)
    if species["head"] == "spike":
        spike_head(mesh, top, axis, length, species, rng, wind, phase, dry, sides)
    else:
        branched_head(mesh, top, axis, length, species, rng, wind, phase, dry, sides)
    return length


def seen_width(species):
    spikelets = species["whorls"] * species["branches"] * (1 if species["head"] == "spike" else species["spikelets"])
    length = 0.5 * (species["head_length"][0] + species["head_length"][1])
    return spikelets * species["spikelet"] ** 2 * SPIKELET_ASPECT[0] / length


def add_simple_head(mesh, name, top, axis, rng, phase, dry):
    species = GRASS_SPECIES[name]
    length = rng.uniform(*species["head_length"])
    wind = (1.0, phase, 1.0, 1.0)
    for turn in (0.0, 0.25):
        ribbon(mesh, top, axis, length, seen_width(species), wind, phase + turn, dry, 1, HEAD_SLOT)
    return length


def simple_head_triangles():
    return 4
