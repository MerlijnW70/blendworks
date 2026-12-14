import math

import numpy

from ....core.errors import bad_args
from ..wood_grain import transported_frames
from .plane2d import signed_area

FACES = ("top", "bottom", "front", "back", "start", "end")
FACING = math.cos(math.radians(10.0))
COPLANAR = 1e-6
PARALLEL = 1e-5
FLAT_SHARE = 0.6
WORLD_FRONT = numpy.array([0.0, -1.0, 0.0])


class Face:
    def __init__(self, name, origin, u, v, direction):
        self.name, self.origin, self.u, self.v, self.direction = name, origin, u, v, direction
        self.sign = 1.0 if numpy.dot(numpy.cross(u, v), direction) > 0.0 else -1.0
        self.normal, self.offset, self.faces, self.loops = None, None, [], []

    def flat(self, point):
        relative = numpy.asarray(point, dtype=float) - self.origin
        return (float(relative @ self.u), float(relative @ self.v))

    def lift(self, point):
        base = self.origin + self.u * point[0] + self.v * point[1]
        height = (self.offset - float(self.normal @ base)) / float(self.normal @ self.direction)
        return base + self.direction * height

    def outward(self, polygon):
        return signed_area(polygon) * self.sign > 0.0

    def outer(self):
        return max(self.loops, key=lambda loop: abs(signed_area(loop)))

    def holes(self):
        outer = self.outer()
        return [loop for loop in self.loops if loop is not outer]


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
    facing, projected = [], 0.0
    for polygon in bm.faces:
        area = polygon_area([numpy.array(vert.co) for vert in polygon.verts])
        size = float(numpy.linalg.norm(area))
        if size <= 0.0:
            continue
        along = float(area @ face.direction) / size
        if along > 0.0:
            projected += float(area @ face.direction)
        if along > FACING:
            facing.append((size, polygon, area / size))
    facing.sort(key=lambda entry: -entry[0])
    chosen, normal, offset = coplanar(facing)
    share = sum(polygon.calc_area() for polygon in chosen) / projected
    if share < FLAT_SHARE:
        raise bad_args(f"the {face.name} face of {part} is not flat: only {share * 100:.0f}% of it lies in one plane, {FLAT_SHARE * 100:.0f}% is needed "
                       f"(a turned, bent or carved face cannot be chip carved)")
    face.normal, face.offset, face.faces = normal, offset, chosen
    face.loops = boundary_loops(chosen, face)
    return face


def coplanar(facing):
    if not facing:
        return [], None, None
    _, widest, normal = facing[0]
    offset = float(normal @ numpy.array(widest.verts[0].co))
    chosen = [polygon for _, polygon, own in facing if float(own @ normal) > 1.0 - PARALLEL
              and all(abs(float(normal @ numpy.array(vert.co)) - offset) < COPLANAR for vert in polygon.verts)]
    return chosen, normal, offset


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
