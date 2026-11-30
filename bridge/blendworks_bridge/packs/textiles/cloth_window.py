"""Hanging rules for curtains at a wall: the rod's bracket projection clears sills and frames, and the drop ends at the sill, below it or at the floor."""

import numpy
from mathutils import Vector

from .cloth_parts import Parts, world_parts
from ...core.errors import bad_args

SOURCE = "curtain_hanging"
PROJECTION = 0.1
CLEARANCE = 0.02
SILL_GAP = 0.01
APRON_BELOW = 0.1
FLOOR_GAP = 0.01
SIDE_REACH = 0.1
DEPTH_REACH = 0.6
SILL_PROBE = 0.02
LEAST_FALL = 0.3
RAYS = 9
STEP_DOWN = 0.05
HEIGHTS = 60
DOWN = Vector((0.0, 0.0, -1.0))
LENGTHS = ("sill", "apron", "floor")


def wall_face(wall, point):
    """The face of the wall nearest the rod: its point and its normal, turned towards the rod."""
    found = wall.nearest(point)
    if found is None:
        raise bad_args("the wall object has no faces")
    location, normal, _ = found
    normal = numpy.array(normal)
    if numpy.dot(numpy.asarray(point) - numpy.array(location), normal) < 0.0:
        normal = -normal
    return numpy.array(location), normal / numpy.linalg.norm(normal)


def protrusion(parts, origin, normal, start, end, top):
    """How far in front of the wall anything under the rod stands (sills, frames, radiators, furniture): rays cast
    back towards the wall from DEPTH_REACH out, over a grid across the rod's span and down to the floor."""
    if not parts:
        return 0.0
    deepest = 0.0
    towards = Vector((-normal).tolist())
    for share in numpy.linspace(-SIDE_REACH / max(float(numpy.linalg.norm(end - start)), 1e-6), 1.0 + SIDE_REACH / max(float(numpy.linalg.norm(end - start)), 1e-6), RAYS):
        base = start + (end - start) * share
        for height in numpy.arange(top - STEP_DOWN, top - STEP_DOWN * HEIGHTS, -STEP_DOWN):
            point = base.copy()
            point[2] = height
            point = point - ((point - origin) @ normal) * normal + DEPTH_REACH * normal
            for tree in parts.trees:
                location = tree.ray_cast(Vector(point.tolist()), towards, DEPTH_REACH)[0]
                if location is not None:
                    deepest = max(deepest, float((numpy.array(location) - origin) @ normal))
    return deepest


def surface_below(parts, start, end, height):
    """The highest surface under a line, by rays cast down from it at RAYS points: the median of their hits."""
    hits = []
    for share in numpy.linspace(0.05, 0.95, RAYS):
        origin = Vector((start + (end - start) * share).tolist())
        origin.z = height
        best = None
        for tree in parts.trees:
            location = tree.ray_cast(origin, DOWN)[0]
            if location is not None and (best is None or location.z > best):
                best = location.z
        if best is not None:
            hits.append(best)
    return float(numpy.median(hits)) if hits else None


def hang(spec, depsgraph, objects, ripple):
    """Where the rod goes and how long the curtain falls. The rod stands off the wall by the bracket projection, or
    further, so the folds (ripple deep) clear whatever stands in front of the wall under it by CLEARANCE. The drop
    ends SILL_GAP above the sill, APRON_BELOW below it, or FLOOR_GAP above the floor."""
    start, end = numpy.asarray(spec["start"], float), numpy.asarray(spec["end"], float)
    wall = Parts(world_parts([objects[spec["wall"]]], depsgraph))
    others = [item for name, item in objects.items() if name != spec["wall"]]
    parts = Parts(world_parts(others, depsgraph)) if others else Parts([])
    origin, normal = wall_face(wall, (start + end) / 2.0)
    standoff = max(spec.get("projection", PROJECTION), protrusion(parts, origin, normal, start, end, start[2]) + ripple + CLEARANCE)
    start = start - ((start - origin) @ normal) * normal + standoff * normal
    end = end - ((end - origin) @ normal) * normal + standoff * normal
    kind = spec.get("drop", "floor")
    if kind not in LENGTHS:
        return start, end, None, standoff
    if kind == "floor":
        target = surface_below(parts, start, end, start[2])
        if target is None:
            raise bad_args("no floor under the curtain: name it among the colliders")
        return start, end, start[2] - target - FLOOR_GAP, standoff
    back = (standoff - SILL_PROBE) * normal
    sill = surface_below(parts, start - back, end - back, start[2] - LEAST_FALL)
    if sill is None:
        raise bad_args("no sill under the rod near the wall: name it among the colliders, or hang the curtain to the floor")
    target = sill + SILL_GAP if kind == "sill" else sill - APRON_BELOW
    return start, end, start[2] - target, standoff
