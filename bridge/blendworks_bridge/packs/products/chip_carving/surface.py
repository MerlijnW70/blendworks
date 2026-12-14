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
            edges += [(index_of[ring[k - 1]], index_of[ring[k]]) for k in range(len(ring))]
        centre = numpy.mean(numpy.array(flat), axis=0)
        coords = [Vector((x - centre[0], y - centre[1])) for x, y in flat]
        result = delaunay_2d_cdt(coords, sorted({tuple(sorted(edge)) for edge in edges}), [], HULL_TRIANGLES, EPSILON, True)
        out_coords, _, triangles, sources = result[0], result[1], result[2], result[3]
        if len(out_coords) != len(coords) or any(len(source) != 1 for source in sources):
            raise failed("the chip outlines cross the face's own edges; the face could not be rebuilt around them")
        remap = [source[0] for source in sources]
        kept = []
        for triangle in triangles:
            ids = [remap[k] for k in triangle]
            middle = tuple(sum(flat[k][axis] for k in ids) / 3.0 for axis in (0, 1))
            owner = self.patch.owner(middle)
            if owner is None or cut_away_strictly(middle, self.chips, self.boxes):
                continue
            kept.append((ids, owner))
        return verts, flat, kept, chip_verts


def cut_away_strictly(point, made_chips, boxes):
    return any(box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3] and inside(point, made["outline"]) for made, box in zip(made_chips, boxes))
