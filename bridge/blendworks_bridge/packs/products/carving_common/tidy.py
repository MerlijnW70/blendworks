from collections import Counter

import bmesh
import numpy

SLIVER_AREA = 1e-11
SHORT_EDGE = 1e-6
VISIBLE_AREA = 1e-9
KEEP_TURN = 0.99985
UNSEEN_MOVE = 1e-5
PASSES = 64


def positions(mesh):
    points = numpy.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", points)
    return {tuple(point) for point in points.reshape(-1, 3).tolist()}


def fresh_verts(bm, before):
    return {vert for vert in bm.verts if tuple(vert.co) not in before}


def doubled(points):
    points = numpy.asarray(points, dtype=float)
    return numpy.cross(points[1:-1] - points[0], points[2:] - points[0]).sum(axis=0)


def corners_of(face, moved=None):
    moved = moved or {}
    return [tuple(moved.get(vert, vert.co)) for vert in face.verts]


def area(face):
    return float(numpy.linalg.norm(doubled(corners_of(face)))) / 2.0


def turned(before, after):
    return float(before @ after) / max(float(numpy.linalg.norm(before) * numpy.linalg.norm(after)), 1e-300)


def folds(faces, moved):
    unseen = all((point - vert.co).length <= UNSEEN_MOVE for vert, point in moved.items())
    for face in faces:
        before, after = doubled(corners_of(face)), doubled(corners_of(face, moved))
        size = float(numpy.linalg.norm(before)) / 2.0
        if size <= SLIVER_AREA:
            continue
        if float(numpy.linalg.norm(after)) / 2.0 <= SLIVER_AREA or float(before @ after) <= 0.0:
            return True
        if not unseen and size >= VISIBLE_AREA and turned(before, after) < KEEP_TURN:
            return True
    return False


def collapse_target(edge, fresh):
    a, b = edge.verts
    if (a not in fresh and b not in fresh) or len(edge.link_faces) != 2 or any(len(face.verts) != 3 for face in edge.link_faces):
        return None
    opposite = {vert for face in edge.link_faces for vert in face.verts} - {a, b}
    shared = {other.other_vert(a) for other in a.link_edges} & {other.other_vert(b) for other in b.link_edges}
    if shared != opposite or set(a.link_faces) & set(b.link_faces) != set(edge.link_faces):
        return None
    around = [face for vert in (a, b) for face in vert.link_faces if face not in edge.link_faces]
    for keep, gone in ((a, b), (b, a)):
        if gone in fresh and not folds(around, {gone: keep.co}):
            return keep, gone
    return None


def pinch_target(face, edge, fresh):
    if len(face.verts) != 3 or len(edge.link_faces) != 2:
        return None
    other = next(item for item in edge.link_faces if item is not face)
    if len(other.verts) != 3 or area(other) > SLIVER_AREA:
        return None
    p = next(vert for vert in face.verts if vert not in edge.verts)
    q = next(vert for vert in other.verts if vert not in edge.verts)
    if p is q or q in {item.other_vert(p) for item in p.link_edges}:
        return None
    if {item.other_vert(p) for item in p.link_edges} & {item.other_vert(q) for item in q.link_edges} != set(edge.verts) or set(p.link_faces) & set(q.link_faces):
        return None
    for keep, gone in ((q, p), (p, q)):
        around = [item for item in gone.link_faces if item not in (face, other)]
        if gone in fresh and not folds(around, {gone: keep.co}):
            return keep, gone, (edge, (face, other))
    return None


def flippable(edge):
    if len(edge.link_faces) != 2 or any(len(face.verts) != 3 for face in edge.link_faces):
        return False
    a, b = edge.verts
    c, d = (next(vert for vert in face.verts if vert not in (a, b)) for face in edge.link_faces)
    if c is d or d in {other.other_vert(c) for other in c.link_edges}:
        return False
    base = max((doubled(corners_of(face)) for face in edge.link_faces), key=lambda normal: float(numpy.linalg.norm(normal)))
    one, two = doubled([c.co, d.co, a.co]), doubled([c.co, d.co, b.co])
    if min(numpy.linalg.norm(one), numpy.linalg.norm(two)) <= 2.0 * SLIVER_AREA or float(one @ two) >= 0.0:
        return False
    return abs(turned(one, base)) >= KEEP_TURN and abs(turned(two, base)) >= KEEP_TURN


def slivers(faces):
    live = [face for face in faces if face.is_valid]
    triangles = [face for face in live if len(face.verts) == 3]
    small = set()
    if triangles:
        points = numpy.array([corners_of(face) for face in triangles], dtype=float)
        twice = numpy.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
        small = {face for face, size in zip(triangles, numpy.linalg.norm(twice, axis=1) / 2.0) if size <= SLIVER_AREA}
    return [face for face in live if (face in small if len(face.verts) == 3 else area(face) <= SLIVER_AREA)]


def ring(verts):
    return set(verts) | {edge.other_vert(vert) for vert in verts for edge in vert.link_edges}


class Batch:
    def __init__(self):
        self.locked, self.welds, self.flips, self.pinches = set(), {}, [], []

    def free(self, verts):
        return not (verts & self.locked)

    def collapse(self, edge, fresh):
        near = ring(edge.verts)
        if not self.free(near):
            return False
        pair = collapse_target(edge, fresh)
        if pair is None:
            return False
        self.welds[pair[1]] = pair[0]
        self.locked |= near
        return True

    def flip(self, edge):
        near = {vert for face in edge.link_faces for vert in face.verts}
        if not self.free(near) or not flippable(edge):
            return False
        self.flips.append(edge)
        self.locked |= near
        return True

    def pinch(self, face, fresh):
        for edge in face.edges:
            pair = pinch_target(face, edge, fresh)
            near = ring(edge.verts) | ring(face.verts) | (ring(pair[:2]) if pair else set())
            if pair is None or not self.free(near):
                continue
            self.welds[pair[1]] = pair[0]
            self.pinches.append(pair[2])
            self.locked |= near
            return True
        return False

    def apply(self, bm):
        for edge, faces in self.pinches:
            for face in faces:
                bm.faces.remove(face)
            bm.edges.remove(edge)
        for edge in self.flips:
            turn(bm, edge)
        if self.welds:
            bmesh.ops.weld_verts(bm, targetmap=self.welds)
        return bool(self.flips or self.welds or self.pinches)


def turn(bm, edge):
    first, second = edge.link_faces
    corners = list(first.verts)
    k = next(index for index, vert in enumerate(corners) if vert not in edge.verts)
    c, a, b = corners[k], corners[(k + 1) % 3], corners[(k + 2) % 3]
    d = next(vert for vert in second.verts if vert not in edge.verts)
    sources = {vert: loop for face in (second, first) for loop in face.loops for vert in [loop.vert]}
    for corners in ((a, d, c), (d, b, c)):
        made = bm.faces.new(corners, first)
        for loop in made.loops:
            loop.copy_from(sources[loop.vert])
    bm.faces.remove(first)
    bm.faces.remove(second)
    bm.edges.remove(edge)


def mend(batch, face, fresh):
    edges = sorted(face.edges, key=lambda edge: edge.calc_length())
    if flippable(edges[-1]):
        return batch.flip(edges[-1])
    for edge in edges:
        if collapse_target(edge, fresh) is not None:
            return batch.collapse(edge, fresh)
    return batch.pinch(face, fresh)


def local_faces(fresh):
    return sorted({face for vert in fresh if vert.is_valid for face in vert.link_faces}, key=lambda face: face.index)


def chords(face):
    corners = list(face.verts)
    beside = {vert: {corners[index - 1], corners[(index + 1) % len(corners)]} for index, vert in enumerate(corners)}
    return {frozenset((vert, edge.other_vert(vert))) for vert in corners for edge in vert.link_edges
            if edge.other_vert(vert) in beside and edge.other_vert(vert) not in beside[vert]}


def ear_clipped(face, forbidden):
    corners = list(face.verts)
    face.normal_update()
    normal = face.normal
    across = normal.orthogonal().normalized()
    other = normal.cross(across)
    flat = {vert: (vert.co.dot(across), vert.co.dot(other)) for vert in corners}
    left, triangles = list(corners), []
    while len(left) > 3:
        for index, vert in enumerate(left):
            before, after = left[index - 1], left[(index + 1) % len(left)]
            corner = (flat[before], flat[vert], flat[after])
            if frozenset((before, after)) in forbidden or turn_of(*corner) <= 0.0:
                continue
            if any(inside_triangle(flat[point], *corner) for point in left if point not in (before, vert, after)):
                continue
            triangles.append((before, vert, after))
            del left[index]
            break
        else:
            return None
    return triangles + [tuple(left)]


def turn_of(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def inside_triangle(point, a, b, c):
    return turn_of(a, b, point) >= 0.0 and turn_of(b, c, point) >= 0.0 and turn_of(c, a, point) >= 0.0


def split_clear_of(bm, face, forbidden):
    triangles = ear_clipped(face, forbidden)
    if triangles is None:
        return
    sources = {loop.vert: loop for loop in face.loops}
    for corners in triangles:
        made = bm.faces.new(corners, face)
        for loop in made.loops:
            loop.copy_from(sources[loop.vert])
    bm.faces.remove(face)


def triangulated(bm, faces):
    ngons = set(faces)
    careful = {face for face in faces if chords(face) or overlapping(face, ngons)}
    plain = [face for face in faces if face not in careful]
    for face in sorted(careful, key=lambda face: face.index):
        split_clear_of(bm, face, chords(face))
    bmesh.ops.triangulate(bm, faces=plain)


def overlapping(face, ngons):
    shared = Counter(other for vert in face.verts for other in vert.link_faces if other is not face and other in ngons)
    return any(count > 2 for count in shared.values())


def tidy(bm, before):
    fresh = fresh_verts(bm, before)
    bm.faces.index_update()
    triangulated(bm, [face for face in local_faces(fresh) if len(face.verts) > 3])
    for _ in range(PASSES):
        batch = Batch()
        bm.faces.index_update()
        bm.edges.index_update()
        faces = local_faces(fresh)
        short = {edge for face in faces for edge in face.edges if edge.calc_length() < SHORT_EDGE}
        for edge in sorted(short, key=lambda item: (item.calc_length(), item.index)):
            batch.collapse(edge, fresh)
        for face in slivers(faces):
            mend(batch, face, fresh)
        if not batch.apply(bm):
            break
        fresh = {vert for vert in fresh if vert.is_valid}
    bm.faces.index_update()
    return len(slivers(local_faces(fresh)))


def tidy_object(obj, before):
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        left = tidy(bm, before)
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    obj.data.update()
    return left
