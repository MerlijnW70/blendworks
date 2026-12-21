import numpy

OVERLAP_EPSILON = 1e-7
PAIRWISE_FROM = 8


def loop_cross(graph):
    loops = numpy.arange(len(graph.loop_vertex))
    first = graph.start[graph.face_of_loop]
    following = first + (loops - first + 1) % graph.total[graph.face_of_loop]
    points, shifted = graph.uv, graph.uv[following]
    return points[:, 0] * shifted[:, 1] - shifted[:, 0] * points[:, 1]


def face_half_cross(graph, faces):
    faces = numpy.asarray(faces, dtype=numpy.int64)
    halves = numpy.empty(len(faces))
    for index, face in enumerate(faces.tolist()):
        halves[index] = graph.signed_area((face,))
    return halves


def ordered_sum(start, values):
    return float(numpy.cumsum(numpy.concatenate(([start], values)))[-1])


class Islands:
    def __init__(self, graph):
        self.graph = graph
        faces = len(graph.start)
        cross = loop_cross(graph)
        halves = numpy.empty(faces)
        simple = graph.total < PAIRWISE_FROM
        if faces > 0:
            sums = numpy.add.reduceat(cross, graph.start) if len(cross) else numpy.zeros(faces)
            halves[:] = 0.5 * sums
        long_faces = numpy.nonzero(~simple)[0]
        if len(long_faces):
            halves[long_faces] = face_half_cross(graph, long_faces)
        self.half = halves
        order = numpy.argsort(graph.triangle_face, kind="stable")
        counts = numpy.bincount(graph.triangle_face, minlength=faces)
        starts = numpy.concatenate(([0], numpy.cumsum(counts)[:-1]))
        self.triangles_by_face = (order, starts, counts)
        self.areas = {}
        self.triangles = {}
        self.boxes = {}
        self.position = numpy.zeros(len(graph.loop_vertex), dtype=numpy.int64)

    def face_triangles(self, faces):
        order, starts, counts = self.triangles_by_face
        if not faces:
            return numpy.empty(0, dtype=numpy.int64)
        picked = numpy.asarray(faces, dtype=numpy.int64)
        lengths = counts[picked]
        offsets = numpy.repeat(starts[picked] - numpy.concatenate(([0], numpy.cumsum(lengths)[:-1])), lengths)
        return order[numpy.arange(int(lengths.sum())) + offsets]

    def signed_area(self, label, faces):
        if label not in self.areas:
            self.areas[label] = ordered_sum(0.0, self.half[numpy.asarray(faces, dtype=numpy.int64)])
        return self.areas[label]

    def triangles_of(self, label, faces):
        if label not in self.triangles:
            self.triangles[label] = self.face_triangles(faces)
        return self.triangles[label]

    def triangle_boxes(self, label, faces):
        if label not in self.boxes:
            self.boxes[label] = self.fresh_boxes(self.triangles_of(label, faces))
        return self.boxes[label]

    def fresh_boxes(self, triangles):
        corners = self.graph.uv[self.graph.triangle_loops[triangles]]
        return corners.min(axis=1), corners.max(axis=1)

    def near(self, label, faces, points):
        triangles = self.triangles_of(label, faces)
        if len(triangles) == 0:
            return numpy.empty((0, 3, 2))
        low, high = self.triangle_boxes(label, faces)
        least, most = points.min(axis=0), points.max(axis=0)
        close = (high > least + OVERLAP_EPSILON).all(axis=1) & (low < most - OVERLAP_EPSILON).all(axis=1)
        return self.graph.uv[self.graph.triangle_loops[triangles[close]]]

    def merge(self, small, small_faces, big, big_faces):
        moved_faces = numpy.asarray(small_faces, dtype=numpy.int64)
        self.half[moved_faces] = face_half_cross(self.graph, moved_faces) if numpy.any(self.graph.total[moved_faces] >= PAIRWISE_FROM) else self.fresh_halves(moved_faces)
        self.areas[big] = ordered_sum(self.signed_area(big, big_faces), self.half[moved_faces])
        small_triangles = self.triangles_of(small, small_faces)
        if big in self.boxes:
            big_low, big_high = self.boxes[big]
            small_low, small_high = self.fresh_boxes(small_triangles)
            self.boxes[big] = (numpy.concatenate((big_low, small_low)), numpy.concatenate((big_high, small_high)))
        self.triangles[big] = numpy.concatenate((self.triangles_of(big, big_faces), small_triangles))
        for cache in (self.areas, self.triangles, self.boxes):
            cache.pop(small, None)

    def fresh_halves(self, faces):
        graph = self.graph
        loops = graph.loops_of(faces)
        first = graph.start[graph.face_of_loop[loops]]
        following = first + (loops - first + 1) % graph.total[graph.face_of_loop[loops]]
        points, shifted = graph.uv[loops], graph.uv[following]
        cross = points[:, 0] * shifted[:, 1] - shifted[:, 0] * points[:, 1]
        bounds = numpy.concatenate(([0], numpy.cumsum(graph.total[faces])[:-1]))
        return 0.5 * numpy.add.reduceat(cross, bounds)
