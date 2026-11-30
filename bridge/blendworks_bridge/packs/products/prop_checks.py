"""Measurements of a built prop: rounded edges, joints that touch without interpenetrating, connected parts and even texel density."""

import math

import bmesh
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ..materials.texel import density
from ...core.topology import manifold_report

FLAT_ANGLE = math.radians(1.0)
SHARPEST_ANGLE = math.radians(35.0)
RADIUS_SLACK = 0.9
CONTACT = 0.0005
PENETRATION = 0.0003
STEP = 1e-6
DEGENERATE = 1e-7
DEGENERATE_AREA = 1e-9
RAYS = (Vector((0.5773, 0.5774, 0.5773)), Vector((-0.6, 0.0, 0.8)), Vector((0.1, -0.995, 0.0)))


def world_mesh(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.transform(obj.matrix_world)
    bm.normal_update()
    return bm


class Solid:
    def __init__(self, obj):
        self.name = obj.name
        self.bm = world_mesh(obj)
        self.tree = BVHTree.FromBMesh(self.bm)
        points = numpy.array([tuple(vert.co) for vert in self.bm.verts])
        self.points = points
        self.low, self.high = points.min(axis=0), points.max(axis=0)
        self.samples = numpy.concatenate([points, numpy.array([tuple((edge.verts[0].co + edge.verts[1].co) / 2.0) for edge in self.bm.edges])])

    def depth(self, point):
        """Signed distance from the surface: negative inside the closed mesh, by ray parity beyond the contact distance."""
        point = Vector(point)
        found = self.tree.find_nearest(point)
        if found[0] is None:
            return math.inf
        distance = found[3]
        if distance <= CONTACT:
            return distance
        return -distance if self.inside(point) else distance

    def inside(self, point):
        """Inside by the parity of surface crossings along three skew rays; a ray that lands again on the face it just
        left is not counted twice."""
        votes = 0
        for direction in RAYS:
            crossings, origin, last = 0, Vector(point), None
            while crossings < 64:
                location, _, index, _ = self.tree.ray_cast(origin, direction)
                if location is None:
                    break
                if index != last:
                    crossings += 1
                last = index
                origin = location + direction * STEP
            votes += crossings % 2
        return votes >= 2

    def free(self):
        self.bm.free()


def boxes_meet(a, b, margin):
    return bool(numpy.all(a.low - margin <= b.high) and numpy.all(b.low - margin <= a.high))


def face_reach(face, edge):
    a, b = edge.verts[0].co, edge.verts[1].co
    axis = (b - a)
    length = axis.length
    if length < 1e-12:
        return 0.0
    axis = axis / length
    return max(((vert.co - a) - axis * (vert.co - a).dot(axis)).length for vert in face.verts)


def edge_rounding(solid):
    """Each convex edge between two faces: its turn angle and the radius it rounds by, max(face reach) / (2 sin(angle / 2)).
    Edges of zero length or beside a face of no area, slivers a boolean leaves, have no direction to measure and are skipped."""
    rows = []
    for edge in solid.bm.edges:
        if len(edge.link_faces) != 2 or edge.calc_length() < DEGENERATE:
            continue
        if min(face.calc_area() for face in edge.link_faces) < DEGENERATE_AREA:
            continue
        first, second = edge.link_faces
        angle = first.normal.angle(second.normal, 0.0)
        if angle < FLAT_ANGLE or not edge.is_convex:
            continue
        reach = max(face_reach(first, edge), face_reach(second, edge))
        rows.append((edge, angle, reach / (2.0 * math.sin(angle / 2.0))))
    return rows


def hidden(point, solids, own):
    return any(other is not own and other.depth(point) <= CONTACT for other in solids)


def edge_report(solids, min_radius):
    checked, failures, smallest, sharpest = 0, [], math.inf, 0.0
    for solid in solids:
        for edge, angle, radius in edge_rounding(solid):
            checked += 1
            if angle <= SHARPEST_ANGLE and radius >= RADIUS_SLACK * min_radius:
                smallest, sharpest = min(smallest, radius), max(sharpest, angle)
                continue
            middle = (edge.verts[0].co + edge.verts[1].co) / 2.0
            if hidden(middle, solids, solid):
                continue
            smallest, sharpest = min(smallest, radius), max(sharpest, angle)
            failures.append({"part": solid.name, "at": [round(value, 4) for value in middle], "angle": round(math.degrees(angle), 2), "radius": round(radius, 6)})
    return {
        "checked": checked,
        "min_radius": min_radius,
        "smallest_radius": None if smallest == math.inf else round(smallest, 6),
        "sharpest_angle": round(math.degrees(sharpest), 2),
        "sharp": len(failures),
        "worst": sorted(failures, key=lambda row: row["radius"])[:8],
    }


def pair_fit(a, b):
    """Closest approach (gap) and deepest interpenetration of two parts, from their vertices and edge midpoints."""
    gap, deepest = math.inf, 0.0
    for first, second in ((a, b), (b, a)):
        inside = numpy.all((first.samples >= second.low - CONTACT) & (first.samples <= second.high + CONTACT), axis=1)
        for point in first.samples[inside]:
            signed = second.depth(point)
            gap = min(gap, max(signed, 0.0))
            deepest = max(deepest, -signed)
    if gap == math.inf:
        gap = None
    return gap, deepest


def joint_report(solids, plan, prop):
    by_name = {solid.name: solid for solid in solids}
    fits, touching = {}, set()
    for index, a in enumerate(solids):
        for b in solids[index + 1:]:
            if not boxes_meet(a, b, CONTACT):
                continue
            gap, deepest = pair_fit(a, b)
            fits[(a.name, b.name)] = (gap, deepest)
            if gap is not None and gap <= CONTACT:
                touching.add((a.name, b.name))
                touching.add((b.name, a.name))
    joints = []
    for joint in plan.joints:
        host, member = f"{prop}_{joint.host}", f"{prop}_{joint.member}"
        gap, deepest = fits.get((host, member)) or fits.get((member, host)) or (None, 0.0)
        joints.append({"kind": joint.kind, "host": joint.host, "member": joint.member, "gap": None if gap is None else round(gap, 6), "penetration": round(deepest, 6)})
    deepest_pair = max(fits.items(), key=lambda item: item[1][1], default=(None, (None, 0.0)))
    return joints, touching, {"pair": list(deepest_pair[0]) if deepest_pair[0] else None, "depth": round(deepest_pair[1][1], 6)}, by_name


def connected(names, touching):
    names = list(names)
    if not names:
        return []
    seen, stack = {names[0]}, [names[0]]
    while stack:
        current = stack.pop()
        for name in names:
            if name not in seen and (current, name) in touching:
                seen.add(name)
                stack.append(name)
    return sorted(set(names) - seen)


def texel_report(objects):
    means = []
    for obj in objects:
        layer = obj.data.uv_layers.active
        if layer is None:
            return {"uv": False}
        means.append(density(obj, layer, 1024)["mean"])
    return {"uv": True, "mean": round(sum(means) / len(means), 3), "spread": round(max(means) / max(min(means), 1e-9), 4)}


def inspect(ctx, prop, plan, objects, min_radius):
    ctx.view_layer.update()
    solids = [Solid(obj) for obj in objects.values()]
    try:
        manifold = {solid.name: manifold_report(solid.bm)["manifold"] for solid in solids}
        edges = edge_report(solids, min_radius)
        joints, touching, deepest, _ = joint_report(solids, plan, prop)
    finally:
        for solid in solids:
            solid.free()
    return {
        "manifold": all(manifold.values()),
        "open_parts": sorted(name for name, closed in manifold.items() if not closed),
        "edges": edges,
        "joints": joints,
        "deepest_penetration": deepest,
        "floating": connected([obj.name for obj in objects.values()], touching),
        "texel_density": texel_report(list(objects.values())),
    }
