"""The local frame of an opening (along the wall, up, into the room) and the parts joinery is built from in it."""

import math

from mathutils import Matrix, Vector

from . import interior_mesh, room_build
from ...core.errors import bad_args, not_found


class OpeningFrame:
    """Points given as (along, up, depth) in metres: along the wall from the opening's centre, up from its sill, and
    into the room from the wall's centre line."""

    def __init__(self, opening):
        self.opening = opening
        ux, uy = opening["direction"]
        nx, ny = opening["inward"]
        self.along = Vector((ux, uy, 0.0))
        self.inward = Vector((nx, ny, 0.0))
        self.up = Vector((0.0, 0.0, 1.0))
        self.origin = Vector((opening["centre"][0], opening["centre"][1], opening["sill"]))
        self.width = opening["width"]
        self.height = opening["height"]
        self.thickness = opening["thickness"]

    def world(self, point):
        a, u, d = point
        return tuple(self.origin + self.along * a + self.up * u + self.inward * d)

    def matrix(self):
        return Matrix((
            (self.along.x, 0.0, self.inward.x, self.origin.x),
            (self.along.y, 0.0, self.inward.y, self.origin.y),
            (0.0, 1.0, 0.0, self.origin.z),
            (0.0, 0.0, 0.0, 1.0),
        ))


class Parts:
    """A builder whose boxes, rings and cylinders are placed through a point mapping, one material slot per role."""

    def __init__(self, frame, roles, transform=None, builder=None):
        self.frame = frame
        self.builder = builder or interior_mesh.Builder()
        self.roles = list(roles)
        self.transform = transform or (lambda point: point)

    def place(self, point):
        return self.frame.world(self.transform(point))

    def quad(self, points, role):
        self.builder.face([self.place(point) for point in points], self.roles.index(role))

    def box(self, low, high, role):
        (a0, u0, d0), (a1, u1, d1) = low, high
        corners = [(a, u, d) for d in (d0, d1) for u in (u0, u1) for a in (a0, a1)]
        for a, b, c, d in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
            self.quad([corners[a], corners[b], corners[c], corners[d]], role)

    def frame_ring(self, outer, inner, depths, role):
        """A rectangular frame: the ring between an outer and an inner rectangle (along_min, up_min, along_max, up_max)."""
        o = [(outer[0], outer[1]), (outer[2], outer[1]), (outer[2], outer[3]), (outer[0], outer[3])]
        i = [(inner[0], inner[1]), (inner[2], inner[1]), (inner[2], inner[3]), (inner[0], inner[3])]
        d0, d1 = depths
        for index in range(4):
            j = (index + 1) % 4
            self.quad([(*o[index], d1), (*o[j], d1), (*i[j], d1), (*i[index], d1)], role)
            self.quad([(*i[index], d0), (*i[j], d0), (*o[j], d0), (*o[index], d0)], role)
            self.quad([(*o[index], d0), (*o[j], d0), (*o[j], d1), (*o[index], d1)], role)
            self.quad([(*i[j], d0), (*i[index], d0), (*i[index], d1), (*i[j], d1)], role)

    def pane(self, rectangle, depth, role):
        a0, u0, a1, u1 = rectangle
        corners = [(a0, u0, depth), (a1, u0, depth), (a1, u1, depth), (a0, u1, depth)]
        self.builder.face([self.place(point) for point in corners], self.roles.index(role), [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])

    def solid(self, corners, role):
        """A six-sided solid from eight corners: the four at the first depth, then the four at the second, each
        counter-clockwise seen from the first depth."""
        for a, b, c, d in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
            self.quad([corners[a], corners[b], corners[c], corners[d]], role)

    def slab(self, loop, depths, role):
        """A flat plate: the outline (along, up), counter-clockwise, extruded between two depths."""
        d0, d1 = depths
        self.builder.face([self.place((a, u, d1)) for a, u in loop], self.roles.index(role))
        self.builder.face([self.place((a, u, d0)) for a, u in reversed(loop)], self.roles.index(role))
        for index, (a, u) in enumerate(loop):
            b, v = loop[(index + 1) % len(loop)]
            self.quad([(a, u, d0), (b, v, d0), (b, v, d1), (a, u, d1)], role)

    def cylinder(self, centre, axis, radius, length, role, segments=16):
        """A closed cylinder along one local axis (0 along, 1 up, 2 depth) from the centre of its base."""
        others = [index for index in range(3) if index != axis]
        rings = []
        for offset in (0.0, length):
            ring = []
            for step in range(segments):
                angle = 2.0 * math.pi * step / segments
                point = list(centre)
                point[axis] += offset
                point[others[0]] += radius * math.cos(angle)
                point[others[1]] += radius * math.sin(angle)
                ring.append(tuple(point))
            rings.append(ring)
        self.builder.face([self.place(point) for point in rings[0]], self.roles.index(role))
        self.builder.face([self.place(point) for point in reversed(rings[1])], self.roles.index(role))
        for step in range(segments):
            j = (step + 1) % segments
            self.quad([rings[0][j], rings[0][step], rings[1][step], rings[1][j]], role)


def shell_of(scene, walls_name):
    walls = scene.objects.get(walls_name)
    record = interior_mesh.stored(walls, room_build.SHELL_PROPERTY)
    if record is None or "openings" not in record:
        raise not_found(f"{walls_name} is not a walls object made by the room command")
    return walls, record


def opening_of(scene, walls_name, name, kinds):
    walls, record = shell_of(scene, walls_name)
    opening = record["openings"].get(name)
    if opening is None:
        raise not_found(f"{walls_name} has no opening named {name}; it has {', '.join(sorted(record['openings'])) or 'none'}")
    if opening["kind"] not in kinds:
        raise bad_args(f"opening {name} is a {opening['kind']}, not a {' or '.join(kinds)}")
    return walls, record, opening
