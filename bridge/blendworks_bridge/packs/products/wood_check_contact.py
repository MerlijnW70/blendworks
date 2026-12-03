import math

import numpy

from .wood_check_surface import boxes_meet

MEET_REACH = 0.002
OPEN_REACH = 0.012
TOUCH = 0.0005
COINCIDENT = 0.00002
LEAST_OPEN_FACE = 1e-4
SAME_PLANE = math.cos(math.radians(5.0))
PLANE_OFFSET = 0.00025
FACING = math.cos(math.radians(20.0))
BEARING = math.cos(math.radians(10.0))
OPPOSED = -math.cos(math.radians(45.0))
RESTING = math.cos(math.radians(45.0))
MOST_NORMALS = 400
TOLERANCES_SOURCE = ("two faces are meant to bear on each other where they touch within 0.5 mm and face each other within 10 degrees; where such a face "
                     "leaves the other part's plane it is followed 12 mm out, so a shoulder open at one end shows its whole gap; faces within 2 mm that "
                     "never touch count as a gap once they are over 1 cm2; touching is within 0.5 mm, the tolerance of a hand-fitted glued joint "
                     "(Hoadley, Understanding Wood, 2000: glue lines of 0.1-0.2 mm); parts interlock when their touching faces push both ways")


class Side:
    def __init__(self, own, other):
        samples = own.samples_near(other.low, other.high, OPEN_REACH)
        points = samples.points
        self.points = points
        self.normals = samples.normals
        self.faces = samples.faces
        self.weights = samples.weights
        self.distance, other_normals, found = other.nearest(points)
        self.other_normals, self.found = other_normals, found
        self.touching = self.distance <= TOUCH
        toward = (found - points) / numpy.maximum(self.distance, 1e-12)[:, None]
        self.opposed = numpy.einsum("nk,nk->n", self.normals, other_normals) < -FACING
        ahead = numpy.einsum("nk,nk->n", self.normals, toward) > FACING
        self.facing = (self.distance <= COINCIDENT) | self.opposed & ahead
        self.outside = numpy.ones(len(points), dtype=bool)
        near = numpy.flatnonzero(~self.touching & (self.distance <= OPEN_REACH))
        self.outside[near] = ~other.encloses(points[near])

    def uncovered(self, mask, others):
        rows = numpy.flatnonzero(mask)
        for other in others:
            if not len(rows):
                break
            distance, _, _ = other.nearest(self.points[rows])
            rows = rows[distance > numpy.maximum(self.distance[rows], TOUCH)]
        kept = numpy.zeros(len(mask), dtype=bool)
        kept[rows] = True
        return kept

    def bearing(self, rows):
        bearing = self.touching & self.opposed
        square = numpy.einsum("nk,nk->n", self.normals, self.other_normals) < -BEARING
        kept = numpy.zeros(len(rows), dtype=bool)
        for face in numpy.unique(self.faces[rows]):
            touching = numpy.flatnonzero(bearing & (self.faces == face))
            touching = touching[:: max(1, int(math.ceil(len(touching) / MOST_NORMALS)))]
            normals, places = self.other_normals[touching], self.found[touching]
            if not len(normals):
                continue
            on = numpy.flatnonzero(self.faces[rows] == face)
            open_normals, open_places = self.other_normals[rows[on]], self.found[rows[on]]
            parallel = open_normals @ normals.T >= SAME_PLANE
            offset = numpy.abs(numpy.einsum("mk,mnk->mn", open_normals, places[None, :, :] - open_places[:, None, :])) <= PLANE_OFFSET
            kept[on] = (parallel & offset).any(axis=1) & square[rows[on]]
        return kept

    def open_gap(self, others):
        candidates = self.uncovered(self.facing & self.outside & (self.distance > TOUCH) & (self.distance <= OPEN_REACH), others)
        rows = numpy.flatnonzero(candidates)
        bearing = rows[self.bearing(rows)]
        gaps = [float(self.distance[bearing].max())] if self.weights[bearing].sum() >= LEAST_OPEN_FACE else []
        for face in numpy.unique(self.faces[rows]):
            near = candidates & (self.faces == face) & (self.distance <= MEET_REACH)
            if self.weights[near].sum() >= LEAST_OPEN_FACE:
                gaps.append(float(self.distance[near].max()))
        return float(max(gaps)) if gaps else None

    def penetration(self):
        inside = ~self.outside
        return float(self.distance[inside].max()) if inside.any() else 0.0

    def nearest(self):
        return float(self.distance[self.outside].min()) if self.outside.any() else math.inf

    def area(self, mask):
        return float(self.weights[mask].sum())

    def bearing_area(self):
        return self.area(self.touching & self.opposed)

    def resting_area(self):
        return self.area(self.touching & self.opposed & (self.normals[:, 2] < -RESTING))

    def contact_normals(self):
        normals = self.normals[self.touching & self.opposed]
        if len(normals) > MOST_NORMALS:
            normals = normals[:: int(math.ceil(len(normals) / MOST_NORMALS))]
        return normals


def interlocked(normals):
    if len(normals) < 2:
        return False
    return bool((normals @ normals.T).min() < OPPOSED)


def neighbours(a, b, surfaces):
    return [surface for surface in surfaces if surface is not a and surface is not b and boxes_meet(surface, a, OPEN_REACH) and boxes_meet(surface, b, OPEN_REACH)]


def contact(a, b, surfaces=()):
    first, second = Side(a, b), Side(b, a)
    around = neighbours(a, b, surfaces)
    gaps = [gap for gap in (first.open_gap(around), second.open_gap(around)) if gap is not None]
    normals = numpy.concatenate([first.contact_normals(), -second.contact_normals()])
    return {
        "gap": max(gaps) if gaps else None,
        "nearest": min(first.nearest(), second.nearest()),
        "penetration": max(first.penetration(), second.penetration()),
        "touching": bool(first.touching.any() or second.touching.any()),
        "bearing_area": first.bearing_area() + second.bearing_area(),
        "interlocked": interlocked(normals),
        "rests": {a.name: first.resting_area(), b.name: second.resting_area()},
    }
