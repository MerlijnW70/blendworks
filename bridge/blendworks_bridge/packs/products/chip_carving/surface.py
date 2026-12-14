import numpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

from ....core.errors import failed
from .checks import MARGIN
from .plane2d import bounds, inside, segment_distance
from .transfer import Patch

HULL_TRIANGLES = 0
EPSILON = 1e-12
KEY = 1e-9


def key_of(point):
    return (round(point[0] / KEY), round(point[1] / KEY))


def affected_faces(face, made_chips):
    boxes = numpy.array([bounds(made["outline"], MARGIN * 2.0) for made in made_chips])
    chosen = []
    for polygon in face.faces:
        low_x, low_y, high_x, high_y = bounds([face.flat(vert.co) for vert in polygon.verts])
        if numpy.any((boxes[:, 0] <= high_x) & (low_x <= boxes[:, 2]) & (boxes[:, 1] <= high_y) & (low_y <= boxes[:, 3])):
            chosen.append(polygon)
    return chosen


def cut_away(point, made_chips, boxes):
    for made, box in zip(made_chips, boxes):
        if box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]:
            outline = made["outline"]
            if inside(point, outline) or min(segment_distance(point, outline[k - 1], outline[k]) for k in range(len(outline))) < MARGIN:
                return True
    return False


class Rebuild:
    def __init__(self, bm, face, made_chips):
        self.bm, self.face, self.chips = bm, face, made_chips
        self.region = affected_faces(face, made_chips)
        self.patch = Patch(bm, face, self.region)
        self.boxes = [bounds(made["outline"], MARGIN * 2.0) for made in made_chips]
        self.rim = {}

    def rim_vert(self, point, co):
        key = key_of(point)
        if key not in self.rim:
            self.rim[key] = self.bm.verts.new(Vector(co))
        return self.rim[key]

    def run(self):
        members = set(self.region)
        index_of = {}
        edges = []
        for polygon in self.region:
            for loop in polygon.loops:
                outside = sum(1 for other in loop.edge.link_faces if other in members) == 1
                for vert in (loop.vert, loop.link_loop_next.vert):
                    if vert not in index_of and (outside or not cut_away(self.face.flat(vert.co), self.chips, self.boxes) or any(
                            other not in members for other in vert.link_faces)):
                        index_of[vert] = len(index_of)
                if outside:
                    edges.append((index_of[loop.vert], index_of[loop.link_loop_next.vert]))
        verts = list(index_of)
        flat = [self.face.flat(vert.co) for vert in verts]
        chip_verts = []
        for made in self.chips:
            ring = []
            for point, co in zip(made["outline"], made["rim"]):
                vert = self.rim_vert(point, co)
                if vert not in index_of:
                    index_of[vert] = len(verts)
                    verts.append(vert)
                    flat.append(point)
                ring.append(vert)
            chip_verts.append(ring)
            edges += [(index_of[ring[k]], index_of[ring[k - 1]]) for k in range(len(ring))]
        centre = numpy.mean(numpy.array(flat), axis=0)
        coords = [Vector((x - centre[0], y - centre[1])) for x, y in flat]
        constraints = [edge for edge in edges if edge[0] != edge[1]]
        result = delaunay_2d_cdt(coords, constraints, [], HULL_TRIANGLES, EPSILON, True)
        out_coords, out_edges, triangles, sources, edge_sources = result[0], result[1], result[2], result[3], result[4]
        if len(out_coords) != len(coords) or any(len(source) != 1 for source in sources):
            raise failed("the chip outlines cross the face's own edges; the face could not be rebuilt around them")
        remap = [source[0] for source in sources]
        crossing = {}
        for edge, source in zip(out_edges, edge_sources):
            for index in source:
                start, end = constraints[index]
                crossing.setdefault(tuple(sorted(edge)), []).append((start, end))
        triangles = [[remap[k] for k in triangle] for triangle in triangles]
        kept = []
        for ids, winding in zip(triangles, windings(triangles, crossing)):
            if winding == 0:
                continue
            middle = tuple(sum(flat[k][axis] for k in ids) / 3.0 for axis in (0, 1))
            kept.append((ids, self.patch.nearest(middle)))
        return verts, flat, kept, chip_verts


def turn(triangle, directed):
    start, end = directed
    return sum(1 if (triangle[k - 1], triangle[k]) == (start, end) else -1 if (triangle[k - 1], triangle[k]) == (end, start) else 0 for k in range(3))


def windings(triangles, crossing):
    sides = {}
    for index, triangle in enumerate(triangles):
        for k in range(3):
            sides.setdefault(tuple(sorted((triangle[k - 1], triangle[k]))), []).append(index)
    state = [None] * len(triangles)
    queue = []
    for edge, owners in sides.items():
        if len(owners) == 1 and state[owners[0]] is None:
            state[owners[0]] = sum(turn(triangles[owners[0]], directed) for directed in crossing.get(edge, ()))
            queue.append(owners[0])
    while queue:
        index = queue.pop()
        for k in range(3):
            edge = tuple(sorted((triangles[index][k - 1], triangles[index][k])))
            for other in sides[edge]:
                if state[other] is None:
                    state[other] = state[index] + sum(turn(triangles[other], directed) for directed in crossing.get(edge, ()))
                    queue.append(other)
    return state
