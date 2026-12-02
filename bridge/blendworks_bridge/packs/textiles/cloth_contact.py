"""Cloth contact with collision meshes and analytic shapes: cached contact planes, a thickness offset and friction."""

import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from .cloth_bending import scatter
from .cloth_parts import Parts, inside

SLIDE = 0.002
LIFT_STEP = 0.004
FRICTION_DEPTH = 0.002
CORNER_REACH = 3.0
CORNER_TURN = 0.5
PRESS_REACH = 3.0
EDGE_SAMPLING = 0.3
PRESS_PASSES = 32
PRESS_SHARE = 0.25
PRESS_LIMIT = 3.0
ACROSS_REACH = 0.05
RECORD = 15


def push_out(points, previous, inside, depth, normal, friction, carried):
    """Move points out along normal by depth. The contact passes of a step push without friction and add their depth
    to carried; the last call takes friction off the tangential motion of the whole step by the depth carried so far
    (Coulomb in position form: motion shorter than friction * depth stops, longer motion loses that much)."""
    index = numpy.nonzero(inside)[0]
    if len(index):
        n = normal[index] if normal.ndim == 2 else normal
        d = depth[index]
        points[index] += d[:, None] * n
        carried[index] += d
    if friction <= 0.0:
        return
    index = numpy.nonzero(carried > 0.0)[0]
    if len(index):
        n = normal[index] if normal.ndim == 2 else numpy.broadcast_to(normal, (len(index), 3))
        motion = points[index] - previous[index]
        tangent = motion - (motion * n).sum(axis=1)[:, None] * n
        size = numpy.linalg.norm(tangent, axis=1)
        keep = numpy.clip(1.0 - friction * numpy.minimum(carried[index], FRICTION_DEPTH) / numpy.maximum(size, 1e-12), 0.0, 1.0)
        points[index] -= (1.0 - keep)[:, None] * tangent
    carried[:] = 0.0


class Carried:
    """The contact depth each vertex has been pushed out by in this step's passes, for the step's friction."""

    def carried(self, count):
        if getattr(self, "_carried", None) is None or len(self._carried) != count:
            self._carried = numpy.zeros(count)
        return self._carried


class Sphere(Carried):
    def __init__(self, centre, radius):
        self.centre = numpy.asarray(centre, dtype=numpy.float64)
        self.radius = float(radius)

    def resolve(self, points, previous, thickness, friction):
        offset = points - self.centre
        reach = numpy.linalg.norm(offset, axis=1)
        normal = offset / numpy.maximum(reach, 1e-12)[:, None]
        depth = self.radius + thickness - reach
        push_out(points, previous, depth > 0.0, depth, normal, friction, self.carried(len(points)))


class Pedestal(Carried):
    """A vertical cylinder from its top face down, like the support disc of a drape tester: a point inside leaves by the
    nearer of the top face and the side."""

    def __init__(self, centre, radius):
        self.centre = numpy.asarray(centre, dtype=numpy.float64)
        self.radius = float(radius)

    def resolve(self, points, previous, thickness, friction):
        offset = points[:, :2] - self.centre[:2]
        reach = numpy.linalg.norm(offset, axis=1)
        side = self.radius + thickness - reach
        top = self.centre[2] + thickness - points[:, 2]
        inside = (side > 0.0) & (top > 0.0)
        radial = numpy.column_stack([offset / numpy.maximum(reach, 1e-12)[:, None], numpy.zeros(len(points))])
        upward = numpy.tile([0.0, 0.0, 1.0], (len(points), 1))
        by_side = side < top
        normal = numpy.where(by_side[:, None], radial, upward)
        depth = numpy.where(by_side, side, top)
        push_out(points, previous, inside, depth, normal, friction, self.carried(len(points)))


class Meshes(Carried):
    """Collision meshes joined in one BVH tree. Each cloth vertex keeps the contact plane of its last nearest-point
    query and asks again only after moving far enough that the plane may be stale: half its clearance, or SLIDE when
    touching."""

    def __init__(self, parts, count, reach, samples=None):
        self.tree = Parts(parts) if parts else None
        self.reach = float(reach)
        self.vertices = count
        self.samples = [numpy.asarray(group) for group in (samples or ()) if len(group)]
        self.collider_points = self.tree.points if self.tree is not None else numpy.zeros((0, 3))
        self.anchor = numpy.full((count, 3), numpy.inf)
        self.clear = numpy.zeros(count)
        self.plane_point = numpy.zeros((count, 3))
        self.plane_normal = numpy.zeros((count, 3))
        self.has_plane = numpy.zeros(count, dtype=numpy.int32)
        self.corner_point = numpy.zeros((count, 3))
        self.corner_normal = numpy.zeros((count, 3))
        self.has_corner = numpy.zeros(count, dtype=numpy.int32)
        self.queries = 0

    def refresh(self, points, thickness):
        moved = numpy.linalg.norm(points - self.anchor, axis=1)
        stale = numpy.nonzero(moved > numpy.maximum(0.5 * (self.clear - thickness), SLIDE))[0]
        if len(stale):
            positions = points[stale]
            self.store(stale, positions, self.query(positions, thickness))

    def query(self, positions, thickness):
        records = numpy.zeros((len(positions), RECORD))
        for row, point in enumerate(positions):
            position = Vector(point)
            found = self.tree.nearest(point, self.reach)
            self.queries += 1
            if found is None:
                records[row, 1] = self.reach
                continue
            location, face_normal, value = found
            distance = abs(value)
            normal = (position - location) / distance if value > 1e-9 else face_normal
            records[row, 0:2] = (1.0, distance)
            records[row, 2:5] = location
            records[row, 5:8] = normal
            if distance < CORNER_REACH * thickness:
                corner = self.second_face(position, location, face_normal, distance + thickness, thickness)
                if corner is not None:
                    records[row, 8] = 1.0
                    records[row, 9:12] = corner[0]
                    records[row, 12:15] = corner[1]
        return records

    def store(self, indices, positions, records):
        self.anchor[indices] = positions
        self.clear[indices] = records[:, 1]
        found = records[:, 0] != 0.0
        self.has_plane[indices] = found
        hit = indices[found]
        self.plane_point[hit] = records[found, 2:5]
        self.plane_normal[hit] = records[found, 5:8]
        self.has_corner[hit] = records[found, 8] != 0.0
        cornered = found & (records[:, 8] != 0.0)
        self.corner_point[indices[cornered]] = records[cornered, 9:12]
        self.corner_normal[indices[cornered]] = records[cornered, 12:15]

    def second_face(self, position, first_location, first_normal, reach, thickness):
        """In a concave corner (a seat meeting a back) one nearest plane is not enough: the vertex would flip between
        the two faces. Keep the nearby face whose normal differs most from the first as a second plane, if the vertex
        is in front of it and the face rises in front of the first one; at a convex edge the other face falls away behind
        the first, and must not push."""
        best = None
        for location, normal in self.tree.around(position, reach):
            turn = normal.dot(first_normal)
            facing = (position - location).dot(normal) > -1e-9
            rising = (location - first_location).dot(first_normal) > 0.5 * thickness
            if facing and rising and turn < CORNER_TURN and (best is None or turn < best[0]):
                best = (turn, location, normal)
        return None if best is None else best[1:]

    def resolve(self, points, previous, thickness, friction):
        if self.tree is None:
            return
        count = self.vertices
        self.refresh(points, thickness)
        carried = self.carried(count)
        if self.has_corner.any():
            side = ((points - self.corner_point) * self.corner_normal).sum(axis=1)
            corner_depth = thickness - side
            push_out(points, previous, (self.has_corner != 0) & (corner_depth > 0.0), corner_depth, self.corner_normal, 0.0, carried)
        side = ((points - self.plane_point[:count]) * self.plane_normal[:count]).sum(axis=1)
        depth = thickness - side
        push_out(points, previous, (self.has_plane[:count] != 0) & (depth > 0.0), depth, self.plane_normal[:count], friction, carried)

    def lift(self, points, thickness, passes=8):
        """After settling, keep the middles of the faces and edges off the colliders too: a chord between two corners
        that clear a collider's rounded edge can still cut it. Each pass moves the corners of a cutting face or edge
        out by its middle's depth, at most LIFT_STEP."""
        if self.tree is None:
            return points
        groups = [numpy.arange(len(points))[:, None], *self.samples]
        for _ in range(passes):
            moved = False
            for group in groups:
                points, cut = self.lift_group(points, group, thickness)
                moved = moved or cut
            if not moved:
                break
        return points

    def nearby_corners(self, points, reach, step=None):
        """Collider vertices within reach of the cloth's bounding box, with their outward normals, and with step points
        along the colliders' edges as well."""
        low, high = points.min(axis=0) - reach, points.max(axis=0) + reach
        inside = ((self.collider_points >= low) & (self.collider_points <= high)).all(axis=1)
        corners, normals = self.collider_points[inside], self.tree.normals[inside]
        if step is None:
            return corners, normals
        along, along_normals = self.tree.edge_samples(step, low, high)
        return numpy.concatenate([corners, along]), numpy.concatenate([normals, along_normals])

    def press_out(self, points, quads, thickness, spacing, passes=PRESS_PASSES):
        """Keep the colliders' own corners out of the cloth: a sharp corner of a chair or a sill can poke between the
        cloth's vertices, or right through. Each pass finds, for every collider vertex near the cloth, the nearest point
        of the cloth's middle surface; where it lies less than thickness out along the corner's outward normal, that face
        moves out along the normal, at most a quarter of the spacing a pass and the larger of that and three times the thickness in all, so a face the corner went through comes back over it."""
        corners, outward = self.nearby_corners(points, PRESS_REACH * thickness, EDGE_SAMPLING * spacing)
        if not len(corners):
            return points
        tris = numpy.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])
        travelled = numpy.zeros(len(points))
        for _ in range(passes):
            tree = BVHTree.FromPolygons([Vector(p) for p in points.tolist()], tris.tolist())
            moves = numpy.zeros_like(points)
            shares = numpy.zeros(len(points))
            for corner, normal in zip(corners.tolist(), outward.tolist()):
                found = tree.find_nearest(Vector(corner), PRESS_REACH * thickness)
                if found[0] is None:
                    continue
                location, _, index, _ = found
                height = float(numpy.dot(numpy.array(location) - corner, normal))
                if height >= thickness or self.across(corner, location):
                    continue
                step = min(thickness - height, max(LIFT_STEP, PRESS_SHARE * spacing))
                for vertex in tris[index]:
                    moves[vertex] += numpy.array(normal) * step
                    shares[vertex] += 1.0
            if not shares.any():
                break
            step = moves / numpy.maximum(shares, 1.0)[:, None]
            room = numpy.maximum(max(PRESS_LIMIT * thickness, PRESS_SHARE * spacing) - travelled, 0.0)
            length = numpy.linalg.norm(step, axis=1)
            step *= numpy.minimum(1.0, room / numpy.maximum(length, 1e-12))[:, None]
            travelled += numpy.linalg.norm(step, axis=1)
            points = points + step
        return points

    def across(self, corner, location):
        """True when the cloth point lies beyond the far side of the part from the corner: it is outside every part,
        yet the straight path to it runs through one, as across a thin slat. That cloth belongs to the other face. A
        cloth point inside the part is the corner poking through, and is pushed."""
        reach = ACROSS_REACH
        at_cloth = self.tree.nearest(numpy.asarray(location), reach)
        if at_cloth is not None and at_cloth[2] < 0.0:
            return False
        middle = (numpy.asarray(corner) + numpy.asarray(location)) / 2.0
        found = self.tree.nearest(middle, reach)
        return found is not None and found[2] < 0.0

    def collider_gap(self, shell_points, shell_polygons, reach, spacing):
        """The smallest gap between a collider vertex, or a point along a collider edge, and the finished cloth shell:
        negative (the depth) when the point lies inside the closed shell, by counting ray crossings. None when nothing
        comes within reach."""
        corners, _ = self.nearby_corners(shell_points, reach, EDGE_SAMPLING * spacing)
        if not len(corners):
            return None
        tree = BVHTree.FromPolygons([Vector(p) for p in shell_points.tolist()], shell_polygons)
        gaps = []
        for corner in corners.tolist():
            position = Vector(corner)
            location, _, _, distance = tree.find_nearest(position, reach)
            if location is not None:
                gaps.append(-distance if inside(tree, position) else distance)
        return min(gaps) if gaps else None

    def lift_group(self, points, group, thickness):
        count = self.vertices
        centres = points[group].mean(axis=1)
        depth = numpy.zeros(len(centres))
        normals = numpy.zeros_like(centres)
        for index, centre in enumerate(centres.tolist()):
            found = self.tree.nearest(centre, self.reach)
            if found is None:
                continue
            location, face_normal, value = found
            normals[index] = (Vector(centre) - location) / value if value > 1e-9 else face_normal
            depth[index] = min(thickness - value, LIFT_STEP)
        hit = numpy.nonzero(depth > 0.0)[0]
        if not len(hit):
            return points, False
        corners = group[hit]
        moves = numpy.repeat(depth[hit, None] * normals[hit], corners.shape[1], axis=0)
        shares = numpy.bincount(corners.ravel(), minlength=count)
        return points + scatter(corners.ravel(), moves, count) / numpy.maximum(shares, 1)[:, None], True

    def clearance(self, points):
        """Signed distance of every point from the meshes (negative inside, by the nearest face's normal)."""
        result = numpy.full(len(points), numpy.inf)
        if self.tree is None or not len(points):
            return result
        for index, point in enumerate(points.tolist()):
            result[index] = self.tree.nearest(point)[2]
        return result
