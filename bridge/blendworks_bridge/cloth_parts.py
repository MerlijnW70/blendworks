"""Collision parts for cloth: one BVH tree per collider mesh, so faces hidden inside overlapping parts never pass for surface."""

import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def world_parts(objects, depsgraph):
    """(vertices in world space, polygons) of the evaluated mesh of every object."""
    parts = []
    for item in objects:
        evaluated = item.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            matrix = numpy.array(item.matrix_world)
            local = numpy.empty(len(mesh.vertices) * 3)
            mesh.vertices.foreach_get("co", local)
            points = local.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
            polygons = [list(polygon.vertices) for polygon in mesh.polygons]
        finally:
            evaluated.to_mesh_clear()
        if polygons:
            parts.append((points, polygons))
    return parts


def signed(position, location, normal, distance, orientation=1.0):
    """Distance from the surface, negative behind the face (inside the part). orientation is -1 for a part whose faces
    point inwards and 0 for an open sheet, which has no inside."""
    behind = (position - location).dot(normal) * orientation < 0.0
    return -distance if behind else distance


RAY = Vector((0.0, 0.0, 1.0))
RAY_STEP = 1e-6
MOST_CROSSINGS = 64


def inside(tree, position):
    """Whether a point lies inside a closed part: an odd number of crossings along a ray. The nearest face's normal
    alone misleads near a corner, where a point outside can lie behind one of the corner's faces."""
    crossings = 0
    start = position.copy()
    for _ in range(MOST_CROSSINGS):
        hit = tree.ray_cast(start, RAY)
        if hit[0] is None:
            break
        crossings += 1
        start = hit[0] + RAY * RAY_STEP
    return crossings % 2 == 1


def vertex_normals(points, polygons):
    """Outward direction at every vertex: the area-weighted sum of its faces' normals."""
    normals = numpy.zeros_like(points)
    for polygon in polygons:
        a = points[polygon[0]]
        area = numpy.zeros(3)
        for k in range(1, len(polygon) - 1):
            area += numpy.cross(points[polygon[k]] - a, points[polygon[k + 1]] - a)
        normals[polygon] += area
    return normals / numpy.maximum(numpy.linalg.norm(normals, axis=1), 1e-12)[:, None]


def orientation(points, polygons):
    """+1 when a part's faces point outwards (positive enclosed volume), -1 inwards, 0 for an open or flat part."""
    volume = 0.0
    for polygon in polygons:
        a = points[polygon[0]]
        for k in range(1, len(polygon) - 1):
            volume += float(numpy.dot(a, numpy.cross(points[polygon[k]], points[polygon[k + 1]])))
    span = points.max(axis=0) - points.min(axis=0)
    if abs(volume) / 6.0 < 1e-9 + 1e-6 * float(numpy.prod(numpy.maximum(span, 1e-6))):
        return 0.0
    return 1.0 if volume > 0.0 else -1.0


def better(value, best):
    """The smallest signed distance wins: inside a part, the part the point is deepest in; outside every part, the
    nearest."""
    return best is None or value < best


class Parts:
    """Prop parts overlap where they are joined (a rail's top inside a seat): in one joined tree a point inside the
    seat would find the rail's top as the nearest surface and be pushed further in. Each part has its own tree; a
    point takes the part it is deepest inside, or else the nearest."""

    def __init__(self, parts):
        self.trees = [BVHTree.FromPolygons([Vector(p) for p in points.tolist()], polygons) for points, polygons in parts]
        self.low = numpy.array([points.min(axis=0) for points, _ in parts]).reshape(-1, 3)
        self.high = numpy.array([points.max(axis=0) for points, _ in parts]).reshape(-1, 3)
        self.points = numpy.concatenate([points for points, _ in parts]) if parts else numpy.zeros((0, 3))
        self.orientations = [orientation(points - points.mean(axis=0), polygons) for points, polygons in parts]
        self.parts = parts
        self.normals = numpy.concatenate([vertex_normals(points, polygons) * (sign or 1.0) for (points, polygons), sign in zip(parts, self.orientations)]) if parts else numpy.zeros((0, 3))

    def __bool__(self):
        return bool(self.trees)

    def near(self, point, reach):
        if reach is None:
            return list(range(len(self.trees)))
        return numpy.nonzero(((point >= self.low - reach) & (point <= self.high + reach)).all(axis=1))[0].tolist()

    def nearest(self, point, reach=None):
        """(location, face normal, signed distance) from the part that answers for the point, or None within reach."""
        position = Vector(point)
        best = None
        for index in self.near(numpy.asarray(point), reach):
            tree = self.trees[index]
            found = tree.find_nearest(position) if reach is None else tree.find_nearest(position, reach)
            if found[0] is None:
                continue
            location, normal, _, distance = found
            value = signed(position, location, normal, distance, self.orientations[index])
            if value < 0.0 and not inside(tree, position):
                value = distance
            if self.orientations[index] < 0.0:
                normal = -normal
            if better(value, None if best is None else best[2]):
                best = (location, normal, value)
        return best

    def around(self, point, reach):
        """Every face of every part within reach: (location, normal)."""
        position = Vector(point)
        for index in self.near(numpy.asarray(point), reach):
            for location, normal, _, _ in self.trees[index].find_nearest_range(position, reach):
                yield location, normal

    def edge_samples(self, step, low, high):
        """Points every step along the edges of every part inside the box low..high, with outward normals blended from
        the edge's ends: a collider edge can cut through a cloth face between the cloth's vertices and its own corners."""
        points, normals, offset = [], [], 0
        for (vertices, polygons), sign in zip(self.parts, self.orientations):
            vertex_normal = self.normals[offset:offset + len(vertices)]
            offset += len(vertices)
            if ((vertices.max(axis=0) < low) | (vertices.min(axis=0) > high)).any():
                continue
            edges = {(min(a, b), max(a, b)) for polygon in polygons for a, b in zip(polygon, polygon[1:] + polygon[:1])}
            for a, b in edges:
                length = float(numpy.linalg.norm(vertices[b] - vertices[a]))
                count = int(length / step)
                if count < 1:
                    continue
                share = (numpy.arange(1, count + 1) / (count + 1))[:, None]
                points.append(vertices[a] * (1.0 - share) + vertices[b] * share)
                blend = vertex_normal[a] * (1.0 - share) + vertex_normal[b] * share
                normals.append(blend / numpy.maximum(numpy.linalg.norm(blend, axis=1), 1e-12)[:, None])
        if not points:
            return numpy.zeros((0, 3)), numpy.zeros((0, 3))
        points, normals = numpy.concatenate(points), numpy.concatenate(normals)
        inside = ((points >= low) & (points <= high)).all(axis=1)
        return points[inside], normals[inside]
