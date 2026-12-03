import math

import numpy
from mathutils import Vector

from ...core.meshdata import MeshData
from .prop_shapes import closed_tube
from .wood_grain import transported_frames
from .wood_rush_shader import strand_tones

FOUR_CORNER_SOURCE = ("rush and Danish cord seats are worked round all four corners: each round wraps the front rail and a side rail at every corner, "
                      "so the cords build four triangles that meet in diagonal seams; when the side rails are full the middle of the front and back rails "
                      "is filled front to back (rush seating practice; Popular Woodworking, paper-cord weaving; Fine Woodworking, Danish cord)")
CROWN = 0.006
CROWN_SOURCE = "a rush or cord seat stands highest in the middle, where the layers cross and the stuffing sits (estimate)"
PLY_LAY = 3.2
PLY_RIDGE = 0.14
PLY_SOURCE = "three-ply twisted cord: the plies wind round the axis with a lay of about three diameters, leaving ridges (estimate from laced paper cord)"
SIDES = 10
STEP = 0.0015
WRAP_STEPS = 9


def unit(vector):
    return vector / max(numpy.linalg.norm(vector), 1e-12)


def meet(a, da, b, db):
    matrix = numpy.array([[da[0], -db[0]], [da[1], -db[1]]])
    if abs(numpy.linalg.det(matrix)) < 1e-9:
        return (a + b) / 2.0
    t, _ = numpy.linalg.solve(matrix, b[:2] - a[:2])
    return a + da * t


def inward(rail_dir, centre, point):
    normal = numpy.array([-rail_dir[1], rail_dir[0], 0.0])
    return normal if normal[:2] @ (centre[:2] - point[:2]) > 0 else -normal


def corners(frame):
    front, right, back, left = frame.front, frame.right, frame.back, frame.left
    return [(front["ends"][0], unit(front["ends"][1] - front["ends"][0]), front, left["ends"][0], unit(left["ends"][1] - left["ends"][0]), left),
            (front["ends"][1], unit(front["ends"][0] - front["ends"][1]), front, right["ends"][0], unit(right["ends"][1] - right["ends"][0]), right),
            (back["ends"][1], unit(back["ends"][0] - back["ends"][1]), back, right["ends"][1], unit(right["ends"][0] - right["ends"][1]), right),
            (back["ends"][0], unit(back["ends"][1] - back["ends"][0]), back, left["ends"][1], unit(left["ends"][0] - left["ends"][1]), left)]


class Surface:
    def __init__(self, frame, radius, sag):
        self.frame, self.radius, self.sag = frame, radius, sag
        ends = [end for rail in (frame.front, frame.back) for end in rail["ends"]]
        self.centre = numpy.mean(ends, axis=0)
        self.reach = max(float(numpy.linalg.norm(end[:2] - self.centre[:2])) for end in ends)
        self.top = max(frame.front["top"], frame.back["top"], frame.left["top"], frame.right["top"])
        self.rail = max(frame.front["radius"], frame.left["radius"])

    def height(self, point, side):
        r = min(float(numpy.linalg.norm(point[:2] - self.centre[:2])) / self.reach, 1.0)
        dome = (CROWN - self.sag) * (1.0 - r * r)
        return self.top + self.radius + dome if side > 0 else self.top - 2.0 * self.rail - self.radius - dome * 0.5


def wrap(rail, point, towards, surface, entering):
    centre = point.copy()
    centre[2] = rail["top"] - rail["radius"]
    reach = rail["radius"] + surface.radius
    angles = numpy.linspace(-0.5 * math.pi, 0.5 * math.pi, WRAP_STEPS)
    out = [centre + reach * (math.cos(a) * -towards + math.sin(a) * numpy.array([0.0, 0.0, 1.0])) for a in angles]
    return out if entering else list(reversed(out))


def lane(a, b, surface, side):
    count = max(2, int(numpy.linalg.norm(b[:2] - a[:2]) / (STEP * 4)))
    out = []
    for t in numpy.linspace(0.0, 1.0, count)[1:-1]:
        point = a + (b - a) * t
        point[2] = surface.height(point, side)
        out.append(point)
    return out


def corner_path(corner, d, surface):
    origin_a, along_a, rail_a, origin_b, along_b, rail_b = corner
    a = origin_a + along_a * d
    b = origin_b + along_b * d
    in_a, in_b = inward(along_a, surface.centre, a), inward(along_b, surface.centre, b)
    middle = meet(a, in_a, b, in_b)
    top_m, bottom_m = middle.copy(), middle.copy()
    top_m[2], bottom_m[2] = surface.height(middle, 1), surface.height(middle, -1)
    path = lane(bottom_m, a, surface, -1)
    path += wrap(rail_a, a, in_a, surface, False)[::-1]
    path += lane(a, top_m, surface, 1) + [top_m] + lane(top_m, b, surface, 1)
    path += wrap(rail_b, b, in_b, surface, False)
    path += lane(b, bottom_m, surface, -1)
    return path


def middle_path(frame, u, surface):
    a = frame.front_at(u)
    b = frame.back_at(u)
    towards = unit(numpy.array([b[0] - a[0], b[1] - a[1], 0.0]))
    path = wrap(frame.front, a, towards, surface, True)
    path += lane(a, b, surface, 1)
    path += wrap(frame.back, b, -towards, surface, False)
    path += lane(b, a, surface, -1)
    return path


def four_corner_paths(frame, strand, sag):
    surface = Surface(frame, strand["width"] / 2.0, sag)
    pitch = strand["width"] * 1.02
    side = min(float(numpy.linalg.norm(frame.left["ends"][1] - frame.left["ends"][0])), float(numpy.linalg.norm(frame.right["ends"][1] - frame.right["ends"][0])))
    front = float(numpy.linalg.norm(frame.front["ends"][1] - frame.front["ends"][0]))
    rounds = int(min(side, front) / 2.0 / pitch)
    groups = []
    for corner in corners(frame):
        groups.append([corner_path(corner, (k + 0.5) * pitch, surface) for k in range(rounds)])
    filled = rounds * pitch
    middle = []
    if front - 2.0 * filled > pitch:
        count = int((front - 2.0 * filled) / pitch)
        for k in range(count):
            u = (filled + (k + 0.5) * pitch) / front
            middle.append(middle_path(frame, u, surface))
    return groups, middle, rounds


def densified(path):
    points = [numpy.asarray(p, dtype=float) for p in path]
    dense = [points[0]]
    for a, b in zip(points, points[1:]):
        count = max(1, int(numpy.linalg.norm(b - a) / STEP))
        dense += [a + (b - a) * (k / count) for k in range(1, count + 1)]
    travelled = numpy.concatenate([[0.0], numpy.cumsum([numpy.linalg.norm(b - a) for a, b in zip(dense, dense[1:])])])
    return dense, travelled


def twisted(path, radius, lay=PLY_LAY):
    dense, travelled = densified(path)
    frames = transported_frames(dense, (0.0, 0.0, 1.0))
    frames.append(frames[-1])
    rings = []
    for point, distance, (_, side, normal) in zip(dense, travelled, frames):
        phase = math.tau * distance / (lay * 2.0 * radius)
        ring = []
        for k in range(SIDES):
            angle = math.tau * k / SIDES
            r = radius * (1.0 + PLY_RIDGE * math.cos(3.0 * angle - phase))
            ring.append(Vector(point + side * math.cos(angle) * r + normal * math.sin(angle) * r))
        rings.append(ring)
    return closed_tube(rings)


def cord_mesh(paths, radius, seed=0):
    data = MeshData()
    data.tones = []
    for index, path in enumerate(paths):
        data.append(twisted(path, radius))
        data.tones.extend(numpy.repeat(strand_tones(densified(path)[1], seed * 7919 + index), SIDES))
    return data
