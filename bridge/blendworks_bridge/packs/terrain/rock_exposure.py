"""How far weathering has rounded each part of a block: corners most, exposed upper edges more than the base, fresh breaks least.

Spheroidal weathering attacks a corner from three sides and an edge from two, so corners round first and furthest
(Ollier 1971); here an edge keeps EDGE_SHARE of the radius and the rounding rises to all of it within CORNER_REACH radii of
a corner. Rain, frost and sun work on the exposed upper part of a boulder, so edges at its base stay sharper: the share
rises from BASE_SHARE at the bottom to one at EXPOSED_FROM of the height. A recent break has had no time to weather, so
its edges keep FRESH_SHARE. A smooth field varies the rounding along each edge by up to SPREAD, as joints weather unevenly.
The rounded block of the full radius (rock_rounding) is moved back towards the sharp block along each point's normal by
one less the share, at most WAY_LIMIT radii (the way from a ball of the radius out to a square corner of the block is
0.41 of it along a face's diagonal, 0.73 at a cube's corner; a longer way runs along a face and would raise a spike), the
share smoothed over neighbours SMOOTHING times first, so that where a fresh break meets a weathered edge the surface
does not step or fold.
"""
import numpy

from ...core.noise_stack import stack_field

EDGE_SHARE = 0.55
CORNER_REACH = 3.0
BASE_SHARE = 0.3
EXPOSED_FROM = 0.6
FRESH_SHARE = 0.15
SPREAD = 0.3
SPREAD_CELLS = 3.0
SMOOTHING = 12
WAY_LIMIT = 1.0


def smoothstep(low, high, value):
    t = numpy.clip((value - low) / (high - low), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def shares(points, corners, radius, fresh, seed):
    """The share of the radius each point is rounded by: corner, height, freshness and the uneven field together."""
    nearest = numpy.min(numpy.linalg.norm(points[:, None, :] - corners[None, :, :], axis=2), axis=1)
    corner = 1.0 - smoothstep(radius, CORNER_REACH * radius, nearest)
    share = EDGE_SHARE + (1.0 - EDGE_SHARE) * corner
    low, high = points[:, 2].min(), points[:, 2].max()
    height = (points[:, 2] - low) / max(high - low, 1e-12)
    share *= BASE_SHARE + (1.0 - BASE_SHARE) * smoothstep(0.0, EXPOSED_FROM, height)
    extent = float(numpy.ptp(points, axis=0).max())
    params = {"seed": seed, "basis": "perlin", "scale": extent / SPREAD_CELLS, "octaves": 2, "lacunarity": 2.0, "hurst": 0.6, "mode": "fbm", "ridge_offset": 1.0, "warp": 0.0, "warp_octaves": 1}
    share *= numpy.clip(1.0 + 2.0 * SPREAD * stack_field(points, params), 1.0 - SPREAD, 1.0 + SPREAD)
    return numpy.clip(numpy.where(fresh, numpy.minimum(share, FRESH_SHARE), share), 0.0, 1.0)


def sharpened(points, normals, triangles, solid, share, radius):
    """Points of the fully rounded block moved along their normals towards the sharp block, by one less their share of the
    way: on a face the sharp block is at the point already; on an edge or corner the way is the distance along the normal
    to the nearest face plane ahead."""
    planes = solid.planes()
    poles = numpy.array([normal for normal, _ in planes])
    offsets = numpy.array([float(normal @ origin) for normal, origin in planes])
    facing = normals @ poles.T
    gap = offsets[None, :] - points @ poles.T
    ahead = numpy.where(facing > 1e-6, gap / numpy.maximum(facing, 1e-6), numpy.inf)
    way = numpy.min(numpy.where(ahead >= -1e-9, ahead, numpy.inf), axis=1)
    way = numpy.where(numpy.isfinite(way), way, 0.0)
    pairs = numpy.concatenate([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]])
    degree = numpy.maximum(numpy.bincount(pairs[:, 0], minlength=len(points)), 1)
    for _ in range(SMOOTHING):
        share = 0.5 * share + 0.5 * numpy.bincount(pairs[:, 0], weights=share[pairs[:, 1]], minlength=len(points)) / degree
    lift = (1.0 - share) * numpy.clip(way, 0.0, WAY_LIMIT * radius)
    return points + lift[:, None] * normals
