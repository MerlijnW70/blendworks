import bpy
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ..wood_joinery_records import entries_of, parsed
from ..wood_seat import board_matrix
from .layout import contains

REACH = 1.0


class Board:
    def __init__(self, obj, frame):
        self.obj = obj
        self.matrix = board_matrix(frame)
        self.inverse = self.matrix.inverted()
        self.thickness = frame["section"].get("thickness", frame["thickness"])
        mesh = obj.data
        points = numpy.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", points)
        local = numpy.c_[points.reshape(-1, 3), numpy.ones(len(mesh.vertices))]
        self.points = (local @ numpy.array(self.inverse).T)[:, :3]
        mesh.calc_loop_triangles()
        triangles = numpy.empty(len(mesh.loop_triangles) * 3, dtype=numpy.int64)
        mesh.loop_triangles.foreach_get("vertices", triangles)
        self.triangles = triangles.reshape(-1, 3)
        self.tree = BVHTree.FromPolygons([Vector(point) for point in self.points], [tuple(map(int, triangle)) for triangle in self.triangles])

    def surface(self, points):
        top, bottom = [], []
        for x, y in points:
            hit = self.tree.ray_cast(Vector((float(x), float(y), REACH)), Vector((0.0, 0.0, -1.0)), 2.0 * REACH)[0]
            low = self.tree.ray_cast(Vector((float(x), float(y), -REACH)), Vector((0.0, 0.0, 1.0)), 2.0 * REACH)[0]
            top.append(hit.z if hit is not None else self.thickness / 2.0)
            bottom.append(low.z if low is not None else -self.thickness / 2.0)
        return numpy.array(top), numpy.array(bottom)

    def slice_loops(self):
        above = self.points[:, 2] >= 0.0
        crossing = {}
        links = {}
        for triangle in self.triangles:
            cut = []
            for a, b in ((triangle[0], triangle[1]), (triangle[1], triangle[2]), (triangle[2], triangle[0])):
                if above[a] != above[b]:
                    key = (min(a, b), max(a, b))
                    if key not in crossing:
                        p, q = self.points[key[0]], self.points[key[1]]
                        share = p[2] / (p[2] - q[2])
                        crossing[key] = (p + (q - p) * share)[:2]
                    cut.append(key)
            if len(cut) == 2:
                links.setdefault(cut[0], []).append(cut[1])
                links.setdefault(cut[1], []).append(cut[0])
        loops, seen = [], set()
        for start in sorted(links):
            if start in seen:
                continue
            loop, previous, current = [], None, start
            while current not in seen:
                seen.add(current)
                loop.append(crossing[current])
                following = [key for key in links[current] if key != previous and key not in seen]
                if not following:
                    break
                previous, current = current, following[0]
            if len(loop) >= 3:
                loops.append(numpy.array(loop))
        return loops

    def outline_and_holes(self):
        loops = self.slice_loops()
        areas = [abs(float(numpy.sum(loop[:, 0] * numpy.roll(loop[:, 1], -1) - numpy.roll(loop[:, 0], -1) * loop[:, 1]))) / 2.0 for loop in loops]
        order = sorted(range(len(loops)), key=lambda k: -areas[k])
        outer = loops[order[0]]
        return outer, [{"name": f"an existing opening {k}", "polygon": loops[index]} for k, index in enumerate(order[1:])]

    def face_points(self, world):
        local = numpy.c_[world, numpy.ones(len(world))] @ numpy.array(self.inverse @ self.obj.matrix_world.inverted()).T
        return local[:, :3]

    def joints(self, outer):
        found = []
        for entry in entries_of(self.obj):
            joint = parsed(entry)
            other = bpy.data.objects.get(joint["member"] if joint["host"] == self.obj.name else joint["host"])
            name = f"the {joint['kind']} joint with {other.name if other is not None else joint['member']}"
            mouth = self.face_points(numpy.array([joint["mouth"]]))[0]
            points = [mouth[:2] + joint["radius"] * numpy.array([numpy.cos(a), numpy.sin(a)]) for a in numpy.linspace(0.0, numpy.pi * 2.0, 24, endpoint=False)]
            points.append(mouth[:2])
            if other is not None and other.type == "MESH":
                points += list(self.member_points(other))
            points = numpy.array(points)
            points = points[contains(outer, points)]
            if len(points):
                found.append({"name": name, "points": points})
        return found

    def member_points(self, other):
        mesh = other.data
        world = numpy.array([tuple(other.matrix_world @ vertex.co) for vertex in mesh.vertices])
        face = self.face_points(world)
        half = self.thickness / 2.0
        edges = numpy.array([tuple(edge.vertices) for edge in mesh.edges], dtype=numpy.int64).reshape(-1, 2)
        a, b = face[edges[:, 0]], face[edges[:, 1]]
        kept = []
        for share in numpy.linspace(0.0, 1.0, 9):
            point = a + (b - a) * share
            kept.append(point[numpy.abs(point[:, 2]) <= half][:, :2])
        for level in (-half, half):
            span = b[:, 2] - a[:, 2]
            share = numpy.where(numpy.abs(span) > 1e-12, (level - a[:, 2]) / numpy.where(numpy.abs(span) > 1e-12, span, 1.0), -1.0)
            hit = (share >= 0.0) & (share <= 1.0)
            kept.append((a + (b - a) * share[:, None])[hit][:, :2])
        return numpy.concatenate(kept) if kept else numpy.zeros((0, 2))
