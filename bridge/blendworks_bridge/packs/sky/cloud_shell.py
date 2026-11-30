"""Curved cloud shells: the Earth's curvature under a layer and the ring domains that carry its volumes to the horizon.

A layer is split into a disc around the observer and rings that double in radius out to where the layer meets the
horizon or fades into the haze. Each part is its own volume object with its own ray-marching step, which grows with
distance so every part is sampled at about the same angle as seen from the observer: near clouds finely, far ones
coarsely, and the far undersides keep their shape at the size they appear.
"""

import math

import bpy

from ...core.edge_order import canonical_edges

EARTH_RADIUS = 6_371_000.0
SEGMENTS = 128
RADIAL_STEP = 4000.0
RING_GROWTH = 2.0
NEAR_STEP = 80.0
ANGULAR_STEP = 0.004
CYCLES_STEP_SHARE = 0.1
SEAM = 1.0


def drop(distance):
    """How far the Earth's surface falls below the observer's horizontal plane at a distance, in metres."""
    return distance * distance / (2.0 * EARTH_RADIUS)


def horizon(height):
    """Distance to the horizon from a height above the ground, in metres."""
    return math.sqrt(2.0 * EARTH_RADIUS * max(height, 0.0))


def curved(graph, position, observer):
    """A world position raised by the curvature drop from the observer, so heights are measured above the curved Earth."""
    x, y, z = graph.separate(position)
    dx = graph.sub(x, observer[0])
    dy = graph.sub(y, observer[1])
    squared = graph.add(graph.mul(dx, dx), graph.mul(dy, dy))
    return graph.combine(x, y, graph.add(z, graph.mul(squared, 1.0 / (2.0 * EARTH_RADIUS))))


def rings(inner, outer):
    """Radii [start, end) of the disc and the rings out to outer; each ring is RING_GROWTH times wider than the last."""
    parts = [(0.0, min(inner, outer))]
    while parts[-1][1] < outer:
        start = parts[-1][1]
        parts.append((start, min(start * RING_GROWTH, outer)))
    return parts


def step_size(start):
    """Ray-marching step in metres for a part starting at a distance: a constant angle seen from the observer."""
    return max(NEAR_STEP, ANGULAR_STEP * start)


def step_rate(step, low, high):
    """Cycles marches a procedural volume in steps of CYCLES_STEP_SHARE of its mean bounds size times the step rate."""
    mean = sum(high[axis] - low[axis] for axis in range(3)) / 3.0
    return step / (CYCLES_STEP_SHARE * mean)


def radii(start, end):
    count = max(1, math.ceil((end - start) / RADIAL_STEP))
    return [start + (end - start) * index / count for index in range(count + 1)]


def surface(centre, rings_of, height, angles):
    return [(centre[0] + radius * cos, centre[1] + radius * sin, height - drop(radius)) for radius in rings_of for cos, sin in angles]


def shell_mesh(name, centre, start, end, low, high):
    """A closed curved slab between the heights low and high above the curved Earth, from radius start to end;
    a disc when start is zero. Faces point out of the slab. Neighbouring parts keep a SEAM of a metre between their
    walls: coincident walls let a ray miss the exit of one part, and Cycles would then march it as inside both."""
    angles = [(math.cos(2.0 * math.pi * index / SEGMENTS), math.sin(2.0 * math.pi * index / SEGMENTS)) for index in range(SEGMENTS)]
    inner = start + SEAM / 2.0 if start > 0.0 else 0.0
    ring_radii = [radius for radius in radii(inner, end - SEAM / 2.0) if radius > 0.0]
    count = len(ring_radii)
    vertices = surface(centre, ring_radii, low, angles) + surface(centre, ring_radii, high, angles)
    top = count * SEGMENTS
    faces = []
    for ring in range(count - 1):
        for index in range(SEGMENTS):
            a, b = ring * SEGMENTS + index, ring * SEGMENTS + (index + 1) % SEGMENTS
            c, d = b + SEGMENTS, a + SEGMENTS
            faces.append((a, b, c, d))
            faces.append((top + a, top + d, top + c, top + b))
    outer = (count - 1) * SEGMENTS
    for index in range(SEGMENTS):
        following = (index + 1) % SEGMENTS
        faces.append((outer + index, outer + following, top + outer + following, top + outer + index))
        if start > 0.0:
            faces.append((index, top + index, top + following, following))
    if start <= 0.0:
        vertices.extend([(centre[0], centre[1], low), (centre[0], centre[1], high)])
        bottom_centre, top_centre = len(vertices) - 2, len(vertices) - 1
        for index in range(SEGMENTS):
            following = (index + 1) % SEGMENTS
            faces.append((bottom_centre, following, index))
            faces.append((top_centre, top + index, top + following))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    canonical_edges(mesh)
    mesh.update()
    return mesh
