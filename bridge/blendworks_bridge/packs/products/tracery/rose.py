import math

import numpy

from .curves import CHORD_ERROR, angle_of, arc, at, circle_circle, counter_clockwise, crossings, line, turn
from .sources import FLANK_STEP, LIGHT_SHARE, MOUCHETTE_FLANK


def circle(centre, radius):
    return {"kind": "arc", "centre": numpy.asarray(centre, dtype=float), "radius": float(radius)}


def unit(vector):
    return vector / numpy.linalg.norm(vector)


class Light:
    def __init__(self, centre, angle, foot, head, width):
        self.origin = centre
        self.axis = numpy.array([math.cos(angle), math.sin(angle)])
        self.across = numpy.array([-self.axis[1], self.axis[0]])
        self.foot, self.head, self.width = foot, head, width

    def at(self, along, across):
        return self.origin + self.axis * along + self.across * across

    def nearest_on_axis(self, point):
        along = float(numpy.dot(point - self.origin, self.axis))
        return self.at(min(max(along, self.foot), self.head), 0.0)

    def clearance(self, point, bar):
        return float(numpy.linalg.norm(point - self.nearest_on_axis(point))) - self.width / 2.0 - bar

    def outline(self, cusp):
        w = self.width
        right, top, left = (circle(self.at(self.head, -w / 4.0), w / 4.0), circle(self.at(self.head + w / 4.0, 0.0), w / 4.0),
                            circle(self.at(self.head, w / 4.0), w / 4.0))
        loop = [line(self.at(self.foot, -w / 2.0), self.at(self.head, -w / 2.0))]
        start = self.at(self.head, -w / 2.0)
        for first, second in ((right, top), (top, left)):
            meeting = max(circle_circle(first, second), key=lambda candidate: float(numpy.linalg.norm(candidate - self.at(self.head, 0.0))))
            if cusp > 0.0:
                grown = circle_circle(circle(first["centre"], first["radius"] + cusp), circle(second["centre"], second["radius"] + cusp))
                centre = max(grown, key=lambda candidate: float(numpy.linalg.norm(candidate - self.at(self.head, 0.0))))
                touch = [c["centre"] + unit(centre - c["centre"]) * c["radius"] for c in (first, second)]
                loop.append(arc(first["centre"], first["radius"], start, touch[0], 1.0))
                loop.append(arc(centre, cusp, touch[0], touch[1], -1.0))
                start = touch[1]
            else:
                loop.append(arc(first["centre"], first["radius"], start, meeting, 1.0))
                start = meeting
        loop.append(arc(left["centre"], left["radius"], start, self.at(self.head, w / 2.0), 1.0))
        loop.append(line(self.at(self.head, w / 2.0), self.at(self.foot, w / 2.0)))
        loop.append(arc(self.at(self.foot, 0.0), w / 2.0, self.at(self.foot, w / 2.0), self.at(self.foot, -w / 2.0), 1.0))
        return counter_clockwise(loop)


def solve(function, low, high):
    for _ in range(80):
        middle = (low + high) / 2.0
        low, high = (middle, high) if function(middle) < 0.0 else (low, middle)
    return (low + high) / 2.0


def touch_point(light, point, bar):
    base = light.nearest_on_axis(point)
    return base + unit(point - base) * (light.width / 2.0 + bar)


def stadium(light, reach):
    return [line(light.at(light.foot, -reach), light.at(light.head, -reach)), arc(light.at(light.head, 0.0), reach, light.at(light.head, -reach), light.at(light.head, reach), 1.0),
            line(light.at(light.head, reach), light.at(light.foot, reach)), arc(light.at(light.foot, 0.0), reach, light.at(light.foot, reach), light.at(light.foot, -reach), 1.0)]


def share_of(piece, found):
    if piece["kind"] == "line":
        direction = piece["end"] - piece["start"]
        return float(numpy.dot(found - piece["start"], direction) / numpy.dot(direction, direction))
    return turn(piece["start"], angle_of(piece["centre"], found), 1.0) / abs(piece["sweep"])


def backwards(piece, high, low):
    if piece["kind"] == "line":
        return line(at(piece, high), at(piece, low))
    return arc(piece["centre"], piece["radius"], at(piece, high), at(piece, low), -1.0)


def tail_and_flank(light, flank, touch, bar):
    pieces = stadium(light, light.width / 2.0 + bar)
    index = min(range(len(pieces)), key=lambda k: abs(float(numpy.linalg.norm(at(pieces[k], min(max(share_of(pieces[k], touch), 0.0), 1.0)) - touch))))
    high = min(max(share_of(pieces[index], touch), 0.0), 1.0)
    walked = []
    for _ in range(len(pieces) + 1):
        piece = pieces[index]
        shares = [share_of(piece, found) for found in crossings(piece, flank)]
        inside = [share for share in shares if -1e-9 <= share < high - 1e-9]
        if inside:
            low = max(inside)
            walked.append(backwards(piece, high, low))
            return at(piece, low), [part for part in walked if float(numpy.linalg.norm(at(part, 0.0) - at(part, 1.0))) > 1e-9]
        walked.append(backwards(piece, high, 0.0))
        index, high = (index - 1) % len(pieces), 1.0
    raise ValueError("the spandrel is too small for a mouchette")


def spandrel(centre, bound, lights, k, bar):
    first, second = lights[k], lights[(k + 1) % len(lights)]
    middle = unit(first.axis + second.axis)
    headroom = solve(lambda x: first.clearance(centre + middle * x, bar) - (bound - x), first.foot, bound)
    head = centre + middle * headroom
    radius = bound - headroom
    if radius <= 2.0 * CHORD_ERROR:
        raise ValueError(f"{len(lights)} lights leave no room for the mouchettes between them within a circle of {bound:.3f} m")
    near, far = touch_point(first, head, bar), touch_point(second, head, bar)
    normal = unit(head - near)
    share = MOUCHETTE_FLANK["value"]
    while True:
        flank = circle(near + normal * radius * share, radius * share)
        try:
            tail, return_pieces = tail_and_flank(second, flank, far, bar)
            break
        except ValueError:
            share -= FLANK_STEP
            if share <= 1.0:
                raise
    loop = [arc(flank["centre"], flank["radius"], tail, near, 1.0), arc(head, radius, near, far, 1.0)] + return_pieces
    return counter_clockwise(loop)


def rose_lights(centre, bound, middle, bar, foils, cusp, phase):
    pitch = math.tau / foils
    half = math.sin(pitch / 2.0)
    head = bound / (1.0 + LIGHT_SHARE["value"] * half)
    width = LIGHT_SHARE["value"] * 2.0 * head * half
    foot = max(middle + bar + width / 2.0, (width + bar) / (2.0 * half))
    if foot > head:
        raise ValueError(f"{foils} lights leave no room between a centre of {middle:.3f} m and a circle of {bound:.3f} m")
    lights = [Light(centre, phase + pitch * k, foot, head, width) for k in range(foils)]
    made = [(f"light {k}", light.outline(cusp)) for k, light in enumerate(lights)]
    made += [(f"spandrel {k}", spandrel(centre, bound, lights, k, bar)) for k in range(foils)]
    return made
