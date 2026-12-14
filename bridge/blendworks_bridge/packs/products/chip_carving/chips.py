import math
import random

import numpy

from .plane2d import incentre, signed_area

LEAST_AREA = 1e-10


def tilted(angle, hand, seed, element, index):
    rng = random.Random(f"chip:{seed}:{element}:{index}")
    return angle + hand * rng.uniform(-1.0, 1.0)


def solid(chip, face, angle):
    if chip["arcs"] is None:
        return straight_solid(chip, face, angle)
    return curved_solid(chip, face, angle)


def straight_solid(chip, face, angle):
    outline = chip["outline"] if face.outward(chip["outline"]) else list(reversed(chip["outline"]))
    rim = [face.lift(point) for point in outline]
    centre, perimeter = incentre(*rim)
    area = float(numpy.linalg.norm(numpy.cross(rim[1] - rim[0], rim[2] - rim[0]))) / 2.0
    depth = 2.0 * area / perimeter * math.tan(math.radians(angle))
    apex = numpy.asarray(centre) - face.normal * depth
    walls = [(("rim", k), ("rim", (k + 1) % 3), ("inner", 0)) for k in range(3)]
    middle, _ = incentre(*outline)
    return {"outline": outline, "rim": rim, "inner": [apex], "walls": walls, "depth": depth, "deepest": tuple(middle), "angle": angle,
            "area": abs(signed_area(outline))}


def curved_solid(chip, face, angle):
    first, second = chip["arcs"]
    if not face.outward(chip["outline"]):
        first, second = second, first
    outline = first + list(reversed(second))[1:-1]
    last = len(first) - 1
    slope = math.tan(math.radians(angle))
    inner = [face.lift(point) - face.normal * distance * slope for point, distance in chip["bottom"]]
    widest = max(range(len(chip["bottom"])), key=lambda k: chip["bottom"][k][1])

    def on_first(k):
        return ("rim", k)

    def on_second(k):
        return ("rim", 0) if k == 0 else ("rim", last) if k == last else ("rim", 2 * last - k)

    def bottom(k):
        return ("rim", 0) if k == 0 else ("rim", last) if k == last else ("inner", k - 1)

    walls = []
    for k in range(last):
        walls += split((on_first(k), on_first(k + 1), bottom(k + 1), bottom(k)))
        walls += split((on_second(k + 1), on_second(k), bottom(k), bottom(k + 1)))
    return {"outline": outline, "rim": [face.lift(point) for point in outline], "inner": inner, "walls": walls, "depth": chip["bottom"][widest][1] * slope,
            "deepest": chip["bottom"][widest][0], "angle": angle, "area": abs(signed_area(outline))}


def split(quad):
    triangles = [(quad[0], quad[1], quad[2]), (quad[0], quad[2], quad[3])]
    return [triangle for triangle in triangles if len(set(triangle)) == 3]


def point_of(made, ref):
    kind, index = ref
    return made["rim"][index] if kind == "rim" else made["inner"][index]


def wall_triangles(made):
    return [[point_of(made, ref) for ref in wall] for wall in made["walls"]]


def is_degenerate(made):
    return made["area"] < LEAST_AREA or made["depth"] <= 0.0
