import math

import numpy
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

from ....core.errors import bad_args
from ..wood_grain import transported_frames
from .plane2d import inside, signed_area

FACES = ("top", "bottom", "front", "back", "start", "end")
FACING = math.cos(math.radians(10.0))
SMOOTH = math.cos(math.radians(2.0))
FLAT_TOLERANCE = 0.0002
FLAT_SHARE = 0.6
WORLD_FRONT = numpy.array([0.0, -1.0, 0.0])


class Face:
    def __init__(self, name, origin, u, v, direction):
        self.name, self.origin, self.u, self.v, self.direction = name, origin, u, v, direction
        self.sign = 1.0 if numpy.dot(numpy.cross(u, v), direction) > 0.0 else -1.0
        self.normal, self.offset, self.faces, self.loops, self.surface = None, None, [], [], None

    def flat(self, point):
        relative = numpy.asarray(point, dtype=float) - self.origin
        return (float(relative @ self.u), float(relative @ self.v))

    def lift(self, point):
        base = self.origin + self.u * point[0] + self.v * point[1]
        normal, offset = self.surface.plane_under(point)
        height = (offset - float(normal @ base)) / float(normal @ self.direction)
        return base + self.direction * height

    def outward(self, polygon):
        return signed_area(polygon) * self.sign > 0.0

    def outer(self):
        return max(self.loops, key=lambda loop: abs(signed_area(loop)))

    def outers(self):
        return [loop for loop in self.loops if sum(inside(loop[0], other) for other in self.loops if other is not loop) % 2 == 0]

    def outer_around(self, point):
        return next((loop for loop in self.outers() if inside(point, loop)), self.outer())

    def holes(self):
        outers = self.outers()
        return [loop for loop in self.loops if not any(loop is outer for outer in outers)]


def face_axes(obj, frame, name):
    path = numpy.asarray(frame["path"], dtype=float)
    tangent, side, normal = transported_frames([path[0], path[-1]], frame["up"])[0]
    origin = (path[0] + path[-1]) / 2.0
    turn = numpy.array(obj.matrix_world.to_3x3())
    front = side if float((turn @ side) @ WORLD_FRONT) >= float((turn @ -side) @ WORLD_FRONT) else -side
    axes = {"top": (tangent, side, normal), "bottom": (tangent, side, -normal), "front": (tangent, normal, front), "back": (tangent, normal, -front),
            "start": (side, normal, -tangent), "end": (side, normal, tangent)}
    u, v, direction = axes[name]
    return Face(name, origin, u, v, direction)


def polygon_area(points):
    total = numpy.zeros(3)
    for index in range(1, len(points) - 1):
        total += numpy.cross(points[index] - points[0], points[index + 1] - points[0])
    return total / 2.0


def flat_faces(bm, face, part):
    facing, projected = {}, 0.0
    for polygon in bm.faces:
        area = polygon_area([numpy.array(vert.co) for vert in polygon.verts])
        size = float(numpy.linalg.norm(area))
        if size <= 0.0:
            continue
        along = float(area @ face.direction) / size
        if along > 0.0:
            projected += float(area @ face.direction)
        if along > FACING:
            facing[polygon] = area
    chosen, normal, offset = flat_sheet(facing)
    share = sum(polygon.calc_area() for polygon in chosen) / projected
    if share < FLAT_SHARE:
        raise bad_args(f"the {face.name} face of {part} is not flat: only {share * 100:.0f}% of it lies in one plane, {FLAT_SHARE * 100:.0f}% is needed "
                       f"(a turned, bent or carved face cannot be chip carved)")
    face.normal, face.offset, face.faces = normal, offset, chosen
    face.surface = Surface(chosen, face)
    face.loops = boundary_loops(chosen, face)
    return face


def sheets_of(facing):
    unit = {polygon: area / numpy.linalg.norm(area) for polygon, area in facing.items()}
    seen, sheets = set(), []
    for seed in sorted(facing, key=lambda polygon: -float(numpy.linalg.norm(facing[polygon]))):
        if seed in seen:
            continue
        seen.add(seed)
        sheet, queue = [], [seed]
        while queue:
            polygon = queue.pop()
            sheet.append(polygon)
            for edge in polygon.edges:
                for other in edge.link_faces:
                    if other in unit and other not in seen and float(unit[other] @ unit[seed]) >= SMOOTH:
                        seen.add(other)
                        queue.append(other)
        sheets.append(sheet)
    return sheets


def plane_of(polygons, facing):
    total = sum((facing[polygon] for polygon in polygons), numpy.zeros(3))
    normal = total / numpy.linalg.norm(total)
    weights = numpy.array([float(numpy.linalg.norm(facing[polygon])) for polygon in polygons])
    levels = numpy.array([float(normal @ numpy.array(polygon.calc_center_median())) for polygon in polygons])
    return normal, float(weights @ levels / weights.sum())


def flat_sheet(facing):
    if not facing:
        return [], None, None
    sheets = sheets_of(facing)
    main = max(sheets, key=lambda sheet: sum(float(numpy.linalg.norm(facing[polygon])) for polygon in sheet))
    normal, offset = plane_of(main, facing)
    chosen = list(main)
    for sheet in sheets:
        if sheet is not main and all(level(polygon, normal, offset, facing) for polygon in sheet):
            chosen += sheet
    return chosen, normal, offset


def level(polygon, normal, offset, facing):
    area = facing[polygon]
    return float(area @ normal) / float(numpy.linalg.norm(area)) >= SMOOTH and \
        all(abs(float(normal @ numpy.array(vert.co)) - offset) <= FLAT_TOLERANCE for vert in polygon.verts)


class Surface:
    def __init__(self, chosen, face):
        corners = []
        for polygon in chosen:
            points = [numpy.array(vert.co) for vert in polygon.verts]
            flat = [face.flat(point) for point in points]
            for triangle in tessellate_polygon([[Vector((x, y, 0.0)) for x, y in flat]]):
                corners.append([points[k] for k in triangle])
        self.corners = numpy.array(corners, dtype=float).reshape(-1, 3, 3)
        relative = self.corners - face.origin
        self.flat = numpy.stack([relative @ face.u, relative @ face.v], axis=-1)
        normals = numpy.cross(self.corners[:, 1] - self.corners[:, 0], self.corners[:, 2] - self.corners[:, 0])
        lengths = numpy.linalg.norm(normals, axis=1)
        keep = lengths > 0.0
        self.corners, self.flat = self.corners[keep], self.flat[keep]
        self.normals = normals[keep] / lengths[keep, None]
        self.offsets = numpy.einsum("ij,ij->i", self.normals, self.corners[:, 0])

    def plane_under(self, point):
        a, b, c = self.flat[:, 0], self.flat[:, 1], self.flat[:, 2]
        first, second, offset = b - a, c - a, numpy.asarray(point, dtype=float) - a
        determinant = first[:, 0] * second[:, 1] - first[:, 1] * second[:, 0]
        s = (offset[:, 0] * second[:, 1] - offset[:, 1] * second[:, 0]) / determinant
        t = (first[:, 0] * offset[:, 1] - first[:, 1] * offset[:, 0]) / determinant
        best = int(numpy.argmax(numpy.minimum(numpy.minimum(1.0 - s - t, s), t)))
        return self.normals[best], float(self.offsets[best])


def boundary_loops(chosen, face):
    members = set(chosen)
    following = {}
    for polygon in chosen:
        for loop in polygon.loops:
            edge = loop.edge
            if sum(1 for other in edge.link_faces if other in members) == 1:
                following[loop.vert] = loop.link_loop_next.vert
    loops = []
    while following:
        start = next(iter(following))
        loop, vert = [], start
        while vert in following:
            loop.append(face.flat(vert.co))
            vert = following.pop(vert)
        loops.append(loop)
    return loops
